"""Compose execution in a disposable copy, with explicitly owned Docker resources."""
from __future__ import annotations

import json
import os
import re
import select
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

from .core import atomic_json
from .semester_config import OWNER_LABEL, UnsupportedSubmission, inside
from .semester_build_proxy import PROXY_VARIABLES, build_proxy_config


class ComposeFailure(RuntimeError):
    def __init__(self, stage, detail):
        self.stage = stage
        super().__init__(detail)


def docker_environment():
    # Do not interpolate the evaluator's application secrets into a submission.
    allowed = ('PATH', 'HOME', 'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG',
               'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH', 'TMPDIR', 'SSH_AUTH_SOCK')
    return {key: os.environ[key] for key in allowed if key in os.environ}


def execute(args, timeout=60, log=None, check=True):
    try:
        result = subprocess.run(args, capture_output=True, text=True, env=docker_environment(), timeout=timeout)
    except subprocess.TimeoutExpired as error:
        if log:
            Path(log).parent.mkdir(parents=True, exist_ok=True)
            Path(log).write_text('Command timed out.\n')
        raise TimeoutError('Docker command exceeded its time budget') from error
    if log:
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        Path(log).write_text(result.stdout + result.stderr)
    if result.returncode and check:
        raise ComposeFailure('docker_command', f'Docker exit {result.returncode}; see local command log')
    return result


def stream_build(args, timeout, log, progress):
    deadline = time.monotonic() + timeout
    with log.open('wb') as output, subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=docker_environment(),
    ) as process:
        pending = b''
        discarded = False
        try:
            while True:
                ready, _, _ = select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))
                if not ready or time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(args, timeout)
                chunk = os.read(process.stdout.fileno(), 16 * 1024)
                if not chunk:
                    break
                output.write(chunk[:max(0, 8 * 1024**2 - output.tell())])
                parts = re.split(rb'[\r\n]', chunk)
                if len(parts) > 1:
                    if not discarded:
                        progress.build_line(pending + parts[0])
                    for line in parts[1:-1]:
                        progress.build_line(line)
                    pending, discarded = b'', False
                if not discarded:
                    pending += parts[-1]
                    if len(pending) > 4096:
                        pending, discarded = b'', True
            if pending:
                progress.build_line(pending)
            code = process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            progress.diagnostic('build_timeout')
            raise TimeoutError('Docker command exceeded its time budget') from error
        finally:
            if process.poll() is None:
                process.kill()
    progress.diagnostic('build_exit', code)
    if code:
        raise ComposeFailure('docker_command', f'Docker exit {code}; see local command log')


def healthy_response(body):
    """Reject SPA fallbacks, login pages and negative status payloads."""
    positive = {'ok', 'up', 'ready', 'healthy', 'true'}
    if body.strip().lower() in positive:
        return True
    try:
        value = json.loads(body)
    except (ValueError, RecursionError):
        return False
    if not isinstance(value, dict):
        return False
    signals = [str(value[key]).lower() for key in ('status', 'ready', 'healthy', 'ok') if key in value]
    return bool(signals) and all(signal in positive for signal in signals)


def writable_sqlite_data(source, volume):
    """Allow a non-root container to journal a tracked SQLite seed in a private copy."""
    if (volume.get('read_only') or not source.is_dir() or source.name != 'data'
            or volume.get('target') != '/data'):
        return False
    files = list(source.iterdir())
    if not files or any(p.is_symlink() or not p.is_file() or p.suffix not in {'.db', '.sqlite', '.sqlite3'}
                        for p in files):
        return False
    for path in files:
        with path.open('rb') as stream:
            if stream.read(16) != b'SQLite format 3\x00':
                return False
    # The enclosing run directory remains private to the runner account.
    for path in files:
        path.chmod(0o666)
    source.chmod(0o777)
    return True


def isolate_model(model, work, owner, roles, protocol):
    """Preserve application commands/configuration; scope infrastructure and limit resources."""
    model = json.loads(json.dumps(model))
    services = model.get('services', {})
    if not services or set(roles) - services.keys():
        raise ValueError('Adapter roles do not match Compose services')
    unsupported = ('privileged', 'network_mode', 'pid', 'ipc', 'devices', 'volumes_from',
                   'external_links', 'develop', 'provider', 'use_api_socket', 'gpus', 'cap_add',
                   'post_start', 'pre_stop', 'extra_hosts', 'links')
    # Image-only workers can reuse another service's locally built tag.
    # Resolve before rewriting producers, independent of declaration order.
    producers = {}
    for name, service in services.items():
        if service.get('build') and service.get('image'):
            producers.setdefault(service['image'], []).append(name)
    data_volumes = {}
    for name, service in services.items():
        if service.get('profiles') or any(service.get(key) for key in unsupported):
            raise UnsupportedSubmission(f'{name}: unsupported host coupling, profiles or privileged service')
        if service.get('extends') or service.get('scale', 1) != 1 or service.get('deploy', {}).get('replicas', 1) != 1:
            raise UnsupportedSubmission(f'{name}: extended or replicated services need review')
        for volume in service.get('volumes', []):
            if volume['type'] not in ('bind', 'volume', 'tmpfs'):
                raise UnsupportedSubmission('Unsupported mount type')
            if volume['type'] == 'bind':
                source = Path(volume['source']).resolve()
                if not source.is_relative_to(work.resolve()):
                    raise UnsupportedSubmission('Bind mount outside disposable project copy')
                if not source.exists():
                    # A clean checkout omits empty data directories. Use Docker-managed
                    # storage so a non-root service inherits the image directory's owner.
                    if (volume.get('read_only') or source.suffix or not source.parent.is_dir()
                            or volume.get('bind', {}).get('create_host_path') is False
                            or set(volume.get('bind', {})) - {'create_host_path'}):
                        raise UnsupportedSubmission('Missing bind source requires a local file or explicit setup')
                    volumes = model.setdefault('volumes', {})
                    if source not in data_volumes:
                        key = f'psi-data-{len(volumes)}'
                        while key in volumes:
                            key += '-local'
                        volumes[key] = {}
                        data_volumes[source] = key
                    volume.pop('bind', None)
                    volume.update(type='volume', source=data_volumes[source])
        build = service.get('build')
        if build:
            if not isinstance(build, dict):
                raise UnsupportedSubmission('Expected normalized local build context')
            context = Path(build.get('context', '')).resolve()
            if not context.is_relative_to(work.resolve()) or not context.is_dir():
                raise UnsupportedSubmission('Build context must be local to the submitted project')
            if build.get('additional_contexts') or build.get('ssh') or build.get('entitlements') or build.get('network') == 'host':
                raise UnsupportedSubmission('Additional build contexts, SSH or host build access require review')
            dockerfile = (context / build.get('dockerfile', 'Dockerfile')).resolve()
            if not dockerfile.is_relative_to(work.resolve()):
                raise UnsupportedSubmission('Dockerfile outside project copy')
            # Do not publish or overwrite a student's image tag.
            service['image'] = f'psi-semester/{owner}:{name}'
            service.pop('pull_policy', None)
        elif service.get('image') in producers:
            candidates = producers[service['image']]
            if len(candidates) != 1:
                raise UnsupportedSubmission('Shared image has multiple build definitions')
            service['image'] = f'psi-semester/{owner}:{candidates[0]}'
            service['pull_policy'] = 'never'
        service.pop('container_name', None)
        service.pop('ports', None)
        service.pop('restart', None)
        service.pop('deploy', None)
        service.pop('links', None)
        role = roles.get(name, 'auxiliary')
        prefix = 'database' if role == 'database' else 'backend'
        service.update(cpus=protocol[prefix + '_cpus'], mem_limit=protocol[prefix + '_memory'],
                       memswap_limit=protocol[prefix + '_memory'], restart='no')
        labels = service.setdefault('labels', {})
        labels[OWNER_LABEL] = owner
    for kind in ('networks', 'volumes', 'secrets', 'configs'):
        for name, resource in model.get(kind, {}).items():
            if resource.get('external'):
                raise UnsupportedSubmission('External Compose resources are not a clean local submission')
            if kind in ('networks', 'volumes'):
                if resource.get('driver', 'bridge' if kind == 'networks' else 'local') != ('bridge' if kind == 'networks' else 'local') or resource.get('driver_opts'):
                    raise UnsupportedSubmission('Custom resource drivers require review')
                resource['name'] = f'{owner}-{kind}-{name}'
                resource.setdefault('labels', {})[OWNER_LABEL] = owner
                if kind == 'networks':
                    if resource.get('ipam'):
                        raise UnsupportedSubmission('Fixed network addressing requires a separate adapter')
                    resource['internal'] = True
            elif kind == 'configs' and isinstance(resource.get('content'), str) and set(resource) <= {'name', 'content'}:
                resource['name'] = f'{owner}-configs-{name}'
            elif resource.get('file'):
                if not Path(resource['file']).resolve().is_relative_to(work.resolve()):
                    raise UnsupportedSubmission('Config or secret file outside project copy')
            else:
                raise UnsupportedSubmission('Non-file Compose secrets/configs require review')
    model['name'] = owner
    return model


def cleanup_owned(api, owner):
    """Never use global prune or an unscoped compose down."""
    if not owner.startswith('psi-sem-') or len(owner) < 20:
        raise ValueError('Invalid ownership namespace')
    failures = []
    for kind, endpoint, remove in (('container', 'containers', ['docker', 'rm', '-f', '-v']),
                                    ('network', 'networks', ['docker', 'network', 'rm']),
                                    ('volume', 'volumes', ['docker', 'volume', 'rm'])):
        command = ['docker', 'ps', '-aq'] if kind == 'container' else ['docker', kind, 'ls', '-q']
        result = execute([*command, '--filter', f'label={OWNER_LABEL}={owner}'], check=False)
        if result.returncode:
            failures.append(kind + ': listing failed')
        for identifier in result.stdout.splitlines():
            suffix = '/json' if kind == 'container' else ''
            info = api.get(f'/{endpoint}/{quote(identifier, safe="")}{suffix}')
            labels = info.get('Config', {}).get('Labels', {}) if kind == 'container' else info.get('Labels', {})
            if labels.get(OWNER_LABEL) != owner:
                raise RuntimeError('Resource ownership changed; refusing cleanup')
            if execute([*remove, identifier], check=False).returncode:
                failures.append(kind + ': removal failed')
    if failures:
        raise RuntimeError('; '.join(failures))


def at(value, path):
    for key in path.split('.') if path else []:
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


class ComposeProject:
    def __init__(self, api, cfg, protocol, snapshot, run_dir, owner):
        self.api, self.cfg, self.protocol = api, cfg, protocol
        self.snapshot, self.run_dir, self.owner = Path(snapshot), Path(run_dir), owner
        self.work = self.run_dir / 'work'
        self.model = None
        self.containers = {}
        self.network = None
        self.local_env_present = False
        self.build_seconds = None
        self.startup_seconds = None
        self.progress = None
        self.deadline = time.monotonic() + protocol['setup_seconds']

    def remaining(self):
        return max(.01, self.deadline - time.monotonic())

    def prepare(self):
        shutil.copytree(self.snapshot, self.work)
        compose = self.cfg['compose']
        directory = inside(self.work, compose.get('directory', '.'))
        env_files = compose.get('env_files', [{'example': '.env.example', 'target': '.env'}])
        self.local_env_present = bool(env_files) and all(inside(self.work, e['example']).is_file() for e in env_files)
        for mapping in env_files:
            example, target = inside(self.work, mapping['example']), inside(self.work, mapping['target'])
            if not example.name.endswith('.example') or not target.name.startswith('.env'):
                raise ValueError('Only example-to-.env copies are allowed')
            if example.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(example, target)
        args = ['docker', 'compose', '--project-directory', str(directory), '-p', self.owner]
        # Explicit env file plus scrubbed subprocess environment prevents inherited cloud credentials.
        interpolation = directory / '.env'
        if not interpolation.is_file():
            interpolation = self.run_dir / 'empty.env'; interpolation.write_text('')
        args += ['--env-file', str(interpolation)]
        paths = []
        for file in compose['files']:
            file_path = inside(self.work, file)
            if not file_path.is_file():
                raise FileNotFoundError('Submitted Compose file is missing')
            args += ['-f', str(file_path)]
            paths.append(file_path)
        automatic = self.cfg.get('mode') in ('startup', 'automatic')
        profile = compose.get('profile') if automatic else None
        if profile:
            if not isinstance(profile, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', profile):
                raise UnsupportedSubmission('Expected one literal Compose profile')
            args += ['--profile', profile]
        cloud = os.environ.get('PSI_CLOUD_RUNNER') == '1'
        if cloud:
            from ..cloud.compose_policy import check_compose, restrict_model
            check_compose(self.work, directory, paths, interpolation, profile)
        try:
            result = execute([*args, 'config', '--format', 'json'], self.remaining(), self.run_dir / 'compose-config.log')
        except ComposeFailure as error:
            log = self.run_dir / 'compose-config.log'
            if log.is_file() and 'required variable ' in log.read_text(errors='replace'):
                raise ComposeFailure('configuration', 'V odovzdanej lokálnej konfigurácii chýba hodnota povinnej '
                                     'premennej. Skontroluj .env.example a vybraný Compose súbor.') from error
            raise ComposeFailure('configuration', 'Docker Compose nedokázal vyhodnotiť konfiguráciu projektu.') from error
        original = json.loads(result.stdout)
        if automatic:
            # The isolated model is launched without profiles. Keep only the selected services.
            for name, service in list(original['services'].items()):
                profiles = service.pop('profiles', [])
                if profiles and not (profile and profile in profiles):
                    del original['services'][name]
        self.model = isolate_model(original, self.work, self.owner, compose['roles'], self.protocol)
        sqlite_mounts = []
        if cloud:
            restrict_model(self.model)
            for name, service in self.model['services'].items():
                for volume in service.get('volumes', []):
                    if volume['type'] == 'bind' and writable_sqlite_data(Path(volume['source']), volume):
                        sqlite_mounts.append(name)
        atomic_json(self.run_dir / 'compose.resolved.json', self.model)
        self.args = ['docker', 'compose', '--project-directory', str(directory), '-p', self.owner,
                     '-f', str(self.run_dir / 'compose.resolved.json')]
        atomic_json(self.run_dir / 'infrastructure-policy.json', {
            'sqlite_data_permissions': sqlite_mounts, 'application_commands_preserved': True, 'env_copied_from_examples': env_files,
            'runtime_network': 'internal', 'host_ports': 'removed', 'container_names': 'scoped',
            'volumes': 'fresh, scoped', 'restart': 'disabled to observe crashes',
            'limits': {k: v for k, v in self.protocol.items() if k.endswith(('_cpus', '_memory'))}})

    def start(self):
        build_args = []
        proxy = os.environ.get('PSI_CLOUD_BUILD_PROXY') if os.environ.get('PSI_CLOUD_RUNNER') == '1' else None
        if proxy:
            for name in PROXY_VARIABLES:
                build_args += ['--build-arg', f'{name}={proxy}']
        started = time.monotonic()
        try:
            with build_proxy_config(self.model, self.run_dir, proxy) as config:
                args = [*self.args[:-1], str(config)] if config else self.args
                if self.progress:
                    self.progress.stage('build')
                    stream_build([*args, '--progress', 'plain', 'build', *build_args],
                                 self.remaining(), self.run_dir / 'build.log', self.progress)
                else:
                    execute([*args, 'build', *build_args], self.remaining(), self.run_dir / 'build.log')
        except ComposeFailure as error:
            raise ComposeFailure('build', str(error)) from error
        finally:
            self.build_seconds = time.monotonic() - started
        started = time.monotonic()
        if self.progress:
            self.progress.stage('startup')
        try:
            execute([*self.args, 'up', '-d', '--no-build'], self.remaining(), self.run_dir / 'startup.log')
        except ComposeFailure as error:
            log = self.run_dir / 'startup.log'
            if log.is_file() and re.search(r'exec: [^\n]+: permission denied', log.read_text(errors='replace')):
                raise ComposeFailure('startup', 'Spúšťací súbor nemá oprávnenie na spustenie. '
                                     'Skontroluj práva v Gite a či pripojený adresár neprekrýva súbor z obrazu.') from error
            raise ComposeFailure('startup', str(error)) from error
        finally:
            self.startup_seconds = time.monotonic() - started
        ids = execute([*self.args, 'ps', '-aq'], self.remaining()).stdout.splitlines()
        evidence = {}
        for cid in ids:
            info = self.api.get(f'/containers/{cid}/json')
            labels = info['Config']['Labels']
            if labels.get(OWNER_LABEL) != self.owner:
                raise RuntimeError('Unowned container returned by Compose')
            service = labels['com.docker.compose.service']
            self.containers[service] = cid
            evidence[service] = {'container_id': cid, 'image_id': info['Image'],
                                 'limits': {k: info['HostConfig'].get(k) for k in ('NanoCpus', 'Memory', 'MemorySwap')}}
        backend = next(name for name, role in self.cfg['compose']['roles'].items() if role == 'backend')
        if backend not in self.containers:
            raise ComposeFailure('startup', 'Backend container was not created')
        info = self.api.get(f'/containers/{self.containers[backend]}/json')
        networks = info['NetworkSettings']['Networks']
        if not networks:
            raise UnsupportedSubmission('Backend requires a normal Compose network')
        self.network = sorted(networks)[0]
        if 'port' in self.cfg:
            self.base_url = f'http://{backend}:{self.cfg["port"]}'
        atomic_json(self.run_dir / 'containers.json', evidence)

    def roles(self):
        roles = self.cfg['compose']['roles']
        return {('backend' if roles.get(service) == 'backend' else f'{roles.get(service, "auxiliary")}:{service}'): cid
                for service, cid in self.containers.items() if roles.get(service) != 'initializer'}

    def states(self):
        return {service: self.api.get(f'/containers/{cid}/json')['State'] for service, cid in self.containers.items()}

    def crash_reason(self):
        for service, state in self.states().items():
            initializer = self.cfg['compose']['roles'].get(service) == 'initializer'
            if state.get('OOMKilled'):
                return 'oom_killed'
            if not state['Running'] and not (initializer and state['ExitCode'] == 0):
                return 'application_crash'
        return None

    def readiness(self):
        config = self.cfg['readiness']
        headers = ['-H', f"Host: {config['host']}:{self.cfg['port']}"] if 'host' in config else []
        result = execute(['docker', 'run', '--rm', '--name', self.owner + '-probe',
                          '--label', f'{OWNER_LABEL}={self.owner}', '--network', self.network,
                          'curlimages/curl:8.12.1', '-sS', '--max-time', str(self.protocol['request_seconds']),
                          '-w', '\n%{http_code}', *headers, self.base_url + config['path']],
                         self.protocol['request_seconds'] + 15, check=False)
        try:
            body, status = result.stdout.rsplit('\n', 1)
            status = int(status)
        except ValueError:
            body, status = '', 0
        assertions = []
        if config.get('documented'):
            assertions.append(healthy_response(body))
        if config.get('assertions'):
            try:
                payload = json.loads(body)
                assertions.extend(at(payload, item['path']) == item['equals'] for item in config['assertions'])
            except (ValueError, TypeError):
                assertions = [False]
        return {'status': status, 'transport_ok': result.returncode == 0 and status != 0,
                'assertions': assertions,
                'ready': result.returncode == 0 and status == config['status'] and all(assertions)}

    def wait_ready(self, log_name='readiness.json'):
        deadline = time.monotonic() + min(self.protocol['ready_seconds'], self.remaining())
        attempts = []
        while time.monotonic() < deadline:
            reason = self.crash_reason()
            if reason:
                raise ComposeFailure('startup', reason)
            probe = self.readiness(); attempts.append(probe)
            atomic_json(self.run_dir / log_name, attempts)
            if probe['ready']:
                return probe
            time.sleep(1)
        raise ComposeFailure('readiness', 'Readiness endpoint did not confirm the expected contract')

    def wait_for_startup(self):
        deadline = time.monotonic() + min(self.protocol['ready_seconds'], self.remaining())
        if set(self.model['services']) != self.containers.keys():
            raise ComposeFailure('startup', 'Niektorá predvolená služba nevytvorila kontajner.')
        stable_since = None
        while time.monotonic() < deadline:
            states = self.states()
            for name, state in states.items():
                initializer = self.cfg['compose']['roles'].get(name) == 'initializer'
                if state.get('OOMKilled') or (not state['Running'] and not (initializer and state['ExitCode'] == 0)):
                    raise ComposeFailure('startup', 'A required Compose service exited or ran out of memory.')
            # A one-shot initializer can inherit its app image's HTTP check.
            # Its successful exit is definitive, even when Health stays starting.
            healthy = all(not state['Running'] if self.cfg['compose']['roles'].get(name) == 'initializer'
                          else state.get('Health', {}).get('Status', 'none') in {'none', 'healthy'}
                          for name, state in states.items())
            stamp = time.monotonic()
            stable_since = (stable_since or stamp) if healthy else None
            if stable_since is not None and stamp - stable_since >= 5:
                return
            time.sleep(1)
        raise ComposeFailure('startup', 'The Compose service health checks did not settle before the deadline.')

    def database_probe(self, restore=False):
        database = self.cfg['readiness'].get('database_service')
        if not database:
            return {'status': 'not_verified', 'reason': 'Bez samostatnej DB služby nemožno vykonať test jej nedostupnosti.'}
        execute([*self.args, 'stop', '-t', '2', database], 30, self.run_dir / 'database-stop.log')
        deadline = time.monotonic() + self.protocol['database_probe_seconds']
        probes = []
        while time.monotonic() < deadline:
            probe = self.readiness(); probes.append(probe)
            # A dead backend or timeout is not a correct readiness rejection.
            if probe['transport_ok'] and not probe['ready'] and probe['status'] == 503:
                result = {'status': 'passed', 'reason': 'Endpoint po odstavení DB odpovedal nepripravenosťou.', 'probes': probes}
                break
            time.sleep(1)
        else:
            result = {'status': 'failed' if probes and all(p['ready'] for p in probes) else 'not_verified',
                      'reason': 'Endpoint aj bez DB hlásil pripravenosť.' if probes and all(p['ready'] for p in probes)
                      else 'Po odstavení DB chýbala interpretovateľná HTTP odpoveď pripravenosti.', 'probes': probes}
        if restore:
            try:
                execute([*self.args, 'start', database], 30)
                self.wait_ready(log_name='database-restored.json')
                result['restored'] = True
                if result['status'] == 'passed':
                    result['reason'] = 'Po odstavení DB endpoint vrátil HTTP 503. Po jej spustení vrátil HTTP 200.'
            except (ComposeFailure, TimeoutError):
                result.update(status='failed', restored=False, reason='Po opätovnom spustení DB sa pripravenosť neobnovila.')
        atomic_json(self.run_dir / 'database-readiness.json', result)
        return result

    def finish(self):
        for service, cid in self.containers.items():
            args = ['docker', 'logs']
            if self.progress:
                args += ['--tail', '40']
            logs = execute([*args, cid], check=False, log=self.run_dir / f'{service}.log')
            if self.progress:
                self.progress.service_log(logs.stdout + logs.stderr)
        if self.containers:
            states = self.states()
            atomic_json(self.run_dir / 'container-states.json', states)
            for state in states.values() if self.progress else ():
                if state.get('OOMKilled'):
                    self.progress.diagnostic('service_oom')
                if state.get('ExitCode'):
                    self.progress.diagnostic('service_exit', state['ExitCode'])
        cleanup_owned(self.api, self.owner)
