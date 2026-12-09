"""Single-job runner for the dedicated Docker VM."""
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from threading import Event, Thread
from urllib.parse import urlsplit

import httpx

from ..performance.core import DockerAPI, atomic_json
from ..performance.semester_compose import cleanup_owned, execute
from .config import LEASE_SECONDS, MIN_FREE_BYTES, RESULT_LIMIT, build_proxy_available, rootless_with_limits
from .contracts import Environment, Measurement, Resource, Result, SHA, Trial
from .git_source import checkout_bundle, git_environment

LOG = logging.getLogger(__name__)
OWNED = re.compile(r'psi-sem-[a-f0-9]{20}\Z')
JOB_ID = re.compile(r'[a-f0-9]{32}\Z')
HEARTBEAT_SECONDS = 8
TIMEOUTS = {'startup': 55 * 60, 'automatic': 60 * 60, 'functional': 55 * 60, 'full': 5 * 60 * 60}

EVIDENCE = {
    'containers.json': 'Stav služieb a limity prostriedkov',
    'readiness.json': 'Odpoveď readiness endpointu',
    'functional.json': 'Súhrn funkčných kontrol',
    'database-readiness.json': 'Skúška nedostupnej databázy',
    'stability.json': 'Záznam o stabilite služieb počas merania',
    'result.json': 'Výsledok pokusu',
    'compose-config.log': 'Vyhodnotenie Docker Compose',
    'build.log': 'Zostavenie obrazu',
    'startup.log': 'Spustenie služieb',
}

stopping = False


def stop(_signum, _frame):
    global stopping
    stopping = True


def write_json(path, data):
    atomic_json(path, data)
    path.chmod(0o600)


def cleanup(work):
    output = work / 'output'
    owners = set()
    for folder in output.glob('runs/*/*'):
        name = folder.name[folder.name.find('psi-sem-'):]
        if OWNED.fullmatch(name):
            owners.add(name)
    for checkpoint in output.glob('checkpoints/*.json'):
        name = json.loads(checkpoint.read_text()).get('active_run', {}).get('owner', '')
        if OWNED.fullmatch(name):
            owners.add(name)
    for owner in sorted(owners):
        cleanup_owned(DockerAPI(), owner)
        tags = execute(['docker', 'image', 'ls', '--format', '{{.Repository}}:{{.Tag}}',
                        f'psi-semester/{owner}']).stdout.splitlines()
        for tag in tags:
            if tag.startswith(f'psi-semester/{owner}:'):
                execute(['docker', 'image', 'rm', tag])


def download(client, base, job, work, cancelled):
    destination = work / 'submission.bundle'
    size = 0
    with client.stream('GET', base + '/source') as response:
        response.raise_for_status()
        with destination.open('wb') as handle:
            for chunk in response.iter_bytes():
                if stopping or cancelled.is_set():
                    raise InterruptedError
                size += len(chunk)
                if size > job['bundle_limit']:
                    raise ValueError('Source archive over size limit')
                handle.write(chunk)
    checkout_bundle(destination, work / 'source', job['commit'])
    destination.unlink()


def keepalive(client, base, work, done, phase=None, cancelled=None):
    while not done.wait(HEARTBEAT_SECONDS):
        try:
            reply = touch(client, base, phase, shutil.disk_usage(work).free)
            if cancelled is not None and reply.get('cancel_requested'):
                cancelled.set()
        except httpx.HTTPStatusError as error:
            if error.response.status_code < 500:
                return
        except httpx.RequestError:
            pass


class CancellationRequested(Exception):
    pass


class Journal:
    def __init__(self, path):
        self.path = path
        self.offset = 0

    def send(self, client, base, free):
        events = []
        end = self.offset
        if self.path.is_file():
            with self.path.open('rb') as journal:
                journal.seek(self.offset)
                for _ in range(40):
                    line = journal.readline()
                    if not line.endswith(b'\n'):
                        break
                    events.append(json.loads(line))
                    end = journal.tell()
        reply = touch(client, base, None, free, events)
        if reply.get('cancel_requested'):
            raise CancellationRequested
        cursor = reply.get('cursor')
        if events:
            if cursor is None or cursor < events[-1]['seq']:
                raise RuntimeError('Portal did not acknowledge the analysis journal')
            self.offset = end
        return len(events) == 40


def result_payload(work, analyzer_version):
    folder = work / 'output'
    source = json.loads((folder / 'cards' / (work.name + '--submitted.json')).read_text())
    metadata = json.loads((folder / 'semester_metadata.json').read_text())
    if metadata.get('environment', {}).get('instrument_error'):
        raise RuntimeError('Analyzer could not initialize its instruments')
    criteria = {}
    for name, item in source['criteria'].items():
        evidence = [EVIDENCE[Path(path).name] for path in item['evidence'] if Path(path).name in EVIDENCE]
        reason = ' '.join(item['reason'].replace(str(work), '<pracovný priečinok>').split())[:500]
        criteria[name] = {'status': item['status'], 'reason': reason, 'evidence': list(dict.fromkeys(evidence))}
    trials = []
    for item in source['runs']:
        trial = {name: item[name] for name in Trial.model_fields if name in item}
        for key, model in [('phases', Measurement), ('resources', Resource)]:
            trial[key] = [{k: value for k, value in row.items() if k in model.model_fields} for row in trial[key]]
        trials.append(trial)
    card = Result(
        schema_version=1, commit=source['snapshot']['commit'], analyzer_version=analyzer_version,
        fingerprint=source['fingerprint'], outcome=source['status'], quick=source['quick'],
        processing_seconds=source['processing_seconds'], criteria=criteria, trials=trials,
        environment={k: v for k, v in metadata['environment'].items() if k in Environment.model_fields},
    )
    payload = card.model_dump_json().encode()
    if len(payload) > RESULT_LIMIT:
        raise ValueError('Result exceeds the accepted card size')
    return payload


def halt(process):
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGINT)
    try:
        process.wait(timeout=16)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=8)


def measure(client, base, job, work, version, quick, journal):
    write_json(work / 'adapter.json', job['adapter'])
    write_json(work / 'manifest.json', {
        'schema_version': 1, 'cohort': 'MAiS cloud pilot', 'projects': [{
            'project_id': work.name, 'source': str(work / 'source'), 'adapter': str(work / 'adapter.json'),
            'submission_kind': 'current', 'variant': 'submitted',
            'preparation': {'minutes': job.get('preparation_minutes'), 'interventions': []},
        }],
    })
    environment = git_environment() | {
        key: os.environ[key] for key in ('DOCKER_HOST', 'DOCKER_CONFIG', 'DOCKER_CONTEXT', 'XDG_RUNTIME_DIR', 'PSI_CLOUD_BUILD_PROXY')
        if key in os.environ
    }
    scratch = work / 'tmp'
    scratch.mkdir()
    environment.update(
        PSI_CLOUD_RUNNER='1', PSI_SEMESTER_LOCK_DIR=str(work.parent),
        PSI_SEMESTER_PROGRESS=str(journal.path),
        TMPDIR=str(scratch), PYTHONUNBUFFERED='1',
    )
    args = [sys.executable, '-m', 'analysis.run_semester_analysis',
            '--manifest', str(work / 'manifest.json'), '--output', str(work / 'output')]
    if job['profile'] in {'startup', 'functional'}:
        args.append('--prepare-only')
    if job['profile'] == 'automatic':
        args.append('--automatic')
    if quick:
        args.append('--quick')
    with (work / 'analyzer.log').open('w') as log:
        process = subprocess.Popen(args, env=environment, stdout=log, stderr=log, start_new_session=True)
        deadline = time.monotonic() + TIMEOUTS[job['profile']]
        last_seen = time.monotonic()
        try:
            while process.poll() is None:
                if stopping:
                    return 'interrupted', None
                if time.monotonic() >= deadline:
                    return 'timeout', None
                free = shutil.disk_usage(work).free
                if free < MIN_FREE_BYTES:
                    return 'disk', None
                try:
                    journal.send(client, base, free)
                    last_seen = time.monotonic()
                except CancellationRequested:
                    return 'interrupted', None
                except httpx.HTTPStatusError as error:
                    if error.response.status_code == 409:
                        return 'interrupted', None
                    if error.response.status_code < 500:
                        raise
                except httpx.RequestError:
                    pass
                if time.monotonic() - last_seen > LEASE_SECONDS - 16:
                    return 'interrupted', None
                try:
                    process.wait(timeout=HEARTBEAT_SECONDS)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            halt(process)
    if process.returncode:
        return 'runner', None
    return None, result_payload(work, version)


def touch(client, base, phase, free, events=()):
    reply = client.post(base + '/heartbeat', json={'phase': phase, 'free_bytes': free, 'events': list(events)})
    reply.raise_for_status()
    return reply.json()


def deliver(client, base, work, error, payload, journal):
    for attempt in range(4):
        try:
            try:
                while journal.send(client, base, shutil.disk_usage(work).free):
                    pass
            except CancellationRequested:
                error = 'interrupted'
            if error:
                sent = client.post(base + '/failure', json={'code': error})
            else:
                sent = client.post(base + '/result', content=payload, headers={'Content-Type': 'application/json'})
            if sent.status_code == 409:
                return
            if sent.status_code == 422 and not error:
                client.post(base + '/failure', json={'code': 'runner'}).raise_for_status()
                return
            sent.raise_for_status()
            return
        except httpx.HTTPStatusError as transfer:
            if transfer.response.status_code == 409:
                return
            if transfer.response.status_code < 500:
                raise
        except httpx.RequestError:
            pass
        time.sleep(attempt + 1)
    LOG.warning('Final status could not be sent for %s', work.name)


def handle(client, job, root, version, fixture_quick, trusted_docker):
    if not JOB_ID.fullmatch(job['id']) or not JOB_ID.fullmatch(job['attempt']) or not SHA.fullmatch(job['commit']):
        raise ValueError('Invalid job identity from portal')
    base = '/api/runner/runs/' + job['id']
    client.headers['X-Attempt'] = job['attempt']
    work = root / job['id']
    work.mkdir(mode=0o700)
    journal = Journal(work / 'journal.jsonl')
    error, payload = 'runner', None
    try:
        if not job['fixture'] and not trusted_docker:
            raise RuntimeError('Real submissions require the isolated runner configuration')
        done = Event()
        cancelled = Event()
        heartbeat = Thread(target=keepalive, args=(client, base, work, done, 'source', cancelled), daemon=True)
        heartbeat.start()
        try:
            try:
                download(client, base, job, work, cancelled)
            finally:
                done.set()
                heartbeat.join()
        except InterruptedError:
            error = 'interrupted'
        except (OSError, ValueError, subprocess.SubprocessError, httpx.HTTPError) as problem:
            error = 'source'
            LOG.warning('Source preparation failed for %s (%s)', work.name, type(problem).__name__)
        else:
            if touch(client, base, 'source', shutil.disk_usage(work).free).get('cancel_requested'):
                error = 'interrupted'
            else:
                error, payload = measure(client, base, job, work, version, fixture_quick and job['fixture'], journal)
    except (OSError, ValueError, RuntimeError, httpx.HTTPError) as problem:
        LOG.warning('Execution failed for %s (%s)', work.name, type(problem).__name__)
    # Cleanup failure leaves this workspace for the service restart to recover first.
    done = Event()
    heartbeat = Thread(target=keepalive, args=(client, base, work, done), daemon=True)
    heartbeat.start()
    try:
        cleanup(work)
    finally:
        done.set()
        heartbeat.join()
    try:
        deliver(client, base, work, error, payload, journal)
    finally:
        shutil.rmtree(work)
        client.headers.pop('X-Attempt', None)


def main():
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    root = Path(os.environ['CLOUD_RUNNER_WORK']).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    origin = os.environ['CLOUD_ORIGIN'].rstrip('/')
    address = urlsplit(origin)
    if address.scheme != 'https' and not (address.scheme == 'http' and address.hostname in {'localhost', '127.0.0.1'}):
        raise ValueError('Runner requires HTTPS or a local fixture')
    info = DockerAPI().get('/info')
    isolated = (build_proxy_available() and rootless_with_limits(info)
                and address.scheme == 'https' and os.environ.get('CLOUD_RUNNER_ISOLATED') == '1')
    version = os.environ['CLOUD_ANALYZER_VERSION']
    default = Path(os.environ.get('CREDENTIALS_DIRECTORY', '/run/credentials')) / 'runner-token'
    token = Path(os.environ.get('CLOUD_RUNNER_TOKEN_FILE', default)).read_text().strip()
    with (root / '.lock').open('a') as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        for work in root.iterdir():
            if work.is_dir() and JOB_ID.fullmatch(work.name):
                cleanup(work)
                shutil.rmtree(work)
        with httpx.Client(base_url=origin, headers={'Authorization': f'Bearer {token}'},
                          timeout=httpx.Timeout(12, connect=5), trust_env=False) as client:
            LOG.info('Runner ready, isolated mode %s', isolated)
            while not stopping:
                try:
                    response = client.post('/api/runner/claim', json={'free_bytes': shutil.disk_usage(root).free})
                    response.raise_for_status()
                    job = response.json()
                    if job:
                        handle(client, job, root, version, os.getenv('CLOUD_RUNNER_FIXTURE_QUICK') == '1', isolated)
                        continue
                except httpx.HTTPError as problem:
                    LOG.warning('Could not reach the portal (%s)', type(problem).__name__)
                time.sleep(4)


if __name__ == '__main__':
    main()
