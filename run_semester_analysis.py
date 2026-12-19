"""Evaluate submitted Compose projects independently of the historical HTTP inventory."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import platform
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from .paths import OUTPUT_ROOT, WORK_ROOT
from .performance.core import DockerAPI, atomic_json, utc
from .performance.semester_config import (UnsupportedSubmission, code_digest, digest, load_adapter,
                                          load_manifest, protocol_config, snapshot)
from .performance.semester_compose import ComposeFailure, ComposeProject, cleanup_owned, execute
from .performance.semester_measure import automatic_measurement, generate, measure
from .performance.semester_progress import Progress, load_phases
from .performance.semester_report import MINIMUM, SUPPLEMENTARY, criterion, export_reports


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, help='JSON project list; paths are relative to this file')
    parser.add_argument('--output', type=Path, default=OUTPUT_ROOT / 'semester_pilot')
    parser.add_argument('--protocol', type=Path)
    parser.add_argument('--quick', action='store_true', help='Short technical pilot, not grading evidence')
    parser.add_argument('--prepare-only', action='store_true', help='Clean start, functional checks and database readiness only')
    parser.add_argument('--automatic', action='store_true', help='Measure resources and declared HTTP readiness without test accounts')
    parser.add_argument('--validate-only', action='store_true', help='Validate inputs and generate unmeasured cards without Docker')
    parser.add_argument('--report-only', action='store_true', help='Rebuild cards from saved checkpoints without Docker')
    return parser.parse_args()


def environment(protocol, startup_only=False):
    import psutil
    api = DockerAPI()
    info, version = api.get('/info'), api.get('/version')
    result = {'python': platform.python_version(), 'psutil': psutil.__version__,
              'platform': platform.platform(), 'architecture': info['Architecture'],
              'docker_cpus': info['NCPU'], 'docker_memory_bytes': info['MemTotal'],
              'docker_version': version['Version'], 'cgroup_version': info.get('CgroupVersion'),
              'compose_version': execute(['docker', 'compose', 'version', '--short']).stdout.strip(),
              'host_usage': 'monitored; no other containers automatically paused'}
    images = ('curlimages/curl:8.12.1',) if startup_only else (protocol['k6_image'], 'curlimages/curl:8.12.1')
    for image in images:
        try:
            identity = api.get('/images/' + image + '/json')
        except RuntimeError:
            execute(['docker', 'pull', image], 600)
            identity = api.get('/images/' + image + '/json')
        result[image] = identity['Id']
    return api, result


def initial_record(project, cfg, source_info, error, fingerprint, quick):
    record = {**project, 'schema_version': 1, 'status': 'pending', 'criteria': {
        key: criterion() for key in (*MINIMUM, *SUPPLEMENTARY)}, 'runs': [], 'snapshot': source_info,
        'fingerprint': fingerprint, 'quick': quick, 'created_at': utc(), 'processing_seconds': 0}
    if cfg and cfg.get('mode') in ('startup', 'automatic'):
        for key in ('automatic_data', 'readiness_http', 'readiness_database', *SUPPLEMENTARY):
            record['criteria'][key] = criterion('not_verified', 'Toto kritérium vyžaduje samostatný funkčný test.')
        if not cfg.get('readiness'):
            record['criteria']['readiness_http'] = criterion('not_verified', 'V Compose, Dockerfile ani README sa nepodarilo určiť jednoznačný HTTP endpoint a interný port.')
    elif cfg:
        record.update(scenario_id=cfg['scenario_id'], fixture_description=cfg['read']['fixture_description'],
                      expected_count=cfg['read']['expected_count'], account_count=len(cfg['login']['users']))
    if error:
        record['status'] = 'blocked'
        record['input_error'] = error
        for key in record['criteria']:
            record['criteria'][key] = criterion('not_verified', error)
    return record


def set_check(record, key, status, reason, evidence):
    record['criteria'][key] = criterion(status, reason, evidence)


def apply_functional(record, f, evidence):
    for key, passed, attempted in (('login', f['login_passes'], f['login_attempts']),
                                   ('read', f['preflight_read_passes'], f['preflight_read_attempts'])):
        status = 'passed' if passed == f['accounts_expected'] else 'failed' if passed < attempted else 'not_verified'
        set_check(record, key, status,
                  f"Úspešných kontrol {passed}/{f['accounts_expected']}; vykonaných {attempted}. "
                  f"Príprava obsahovala {f['setup_http_429']} HTTP 429 a {f['setup_timeouts']} timeoutov.", evidence)
    if f['status'] == 'invalid':
        for key in ('login', 'read'):
            set_check(record, key, 'invalid', 'Zlyhal merací nástroj; výsledok nie je dôkaz chyby projektu.', evidence)
    if f['status'] == 'passed':
        set_check(record, 'automatic_data', 'passed',
                  'V nových volumes fungovalo prihlásenie a očakávané dáta bez exec, vlastného seedu alebo opravy schémy. '
                  'Overuje použiteľný čistý stav, nie interný algoritmus tvorby tabuliek.', evidence)


def apply_preflight(record, result, evidence):
    f = result['functional']
    apply_functional(record, f, evidence)
    if f['status'] == 'passed':
        if record['snapshot']['snapshot_mode'] == 'git_head':
            set_check(record, 'clean_start', 'passed', 'Funkčný štart zo sledovaných súborov HEAD iba cez dodaný Compose.', evidence)
        else:
            set_check(record, 'clean_start', 'not_verified', 'Adresárový pilot funguje; čistý klon nemožno potvrdiť bez Git HEAD.', evidence)
        if result['local_env_present']:
            set_check(record, 'local_configuration', 'passed', 'Funkčný štart s kópiou .env.example, bez zdedených aplikačných premenných a externej runtime siete.', evidence)
    if not result['local_env_present']:
        set_check(record, 'local_configuration', 'failed', 'Chýba požadovaná .env.example alebo jej deklarovaná lokálna kópia.', evidence)


def run_automatic_checks(record, project, output):
    progress = project.progress
    work = project.run_dir
    functional = 'login' in project.cfg
    if functional:
        if progress:
            progress.stage('functional')
        validation = generate(project, [], 'validation', work / 'validation')
        apply_functional(record, validation, [str((work / 'validation/functional.json').relative_to(output))])
    else:
        for key in ('automatic_data', 'login', 'read'):
            set_check(record, key, 'not_verified', 'Pre tento commit chýba overený testovací kontrakt.', [])
    result = automatic_measurement(project)
    status = result.get('stability')
    if status:
        reason = {
            'passed': 'Počas platného merania sa pri sledovaných službách nezaznamenal pád ani OOM.',
            'failed': 'Počas merania sa zastavila služba alebo jej došla pamäť.',
            'not_verified': 'Meranie neposkytlo dostatočné pokrytie stavu všetkých služieb.',
        }[status]
        set_check(record, 'stability', status, reason, [str((work / 'stability.json').relative_to(output))])
    if status == 'failed':
        result['status'] = 'failed'
    if result['status'] == 'completed' and result['phases'] and functional:
        if progress:
            progress.stage('recovery_check')
        recovery = generate(project, [], 'validation', work / 'recovery')
        reason = 'Po záťaži sa overilo prihlásenie aj obsah čítacej operácie.'
        if recovery['status'] != 'passed':
            reason = 'Po záťaži zlyhala kontrola prihlásenia, dát alebo meracieho nástroja.'
        set_check(record, 'recovery', recovery['status'], reason,
                  [str((work / 'recovery/functional.json').relative_to(output))])
    elif functional:
        set_check(record, 'recovery', 'not_verified', 'Chýba platná záťaž pre opakovanie funkčnej kontroly.', [])
    else:
        set_check(record, 'recovery', 'not_verified', 'Pre tento commit chýba overená funkčná kontrola po záťaži.', [])
    if not status:
        set_check(record, 'stability', 'not_verified', 'Bez platnej HTTP záťaže nemožno potvrdiť stabilitu.', [])
    if not project.cfg.get('readiness'):
        set_check(record, 'readiness_database', 'not_verified', 'Bez potvrdeného endpointu sa databáza neodstavuje.', [])
    elif not project.cfg['readiness'].get('database_service'):
        set_check(record, 'readiness_database', 'not_verified', 'Nenašla sa jednoznačná samostatná databázová služba. Vstavanú databázu nemožno odstaviť samostatne.', [])
    else:
        if progress:
            progress.stage('database_probe')
        probe = project.database_probe(restore=True)
        set_check(record, 'readiness_database', probe['status'], probe['reason'],
                  [str((work / 'database-readiness.json').relative_to(output))])
    return result


def execute_task(record, cfg, protocol, api, snapshot_dir, output, task, attempt, progress=None):
    owner = 'psi-sem-' + uuid.uuid4().hex[:20]
    directory = output / 'runs' / record['key'] / f'{task}-{attempt}-{owner}'
    directory.mkdir(parents=True)
    record['active_run'] = {'owner': owner, 'task': task, 'directory': str(directory.relative_to(output))}
    checkpoint = output / 'checkpoints' / (record['key'] + '.json')
    atomic_json(checkpoint, record)
    project = ComposeProject(api, cfg, protocol, snapshot_dir, directory, owner)
    project.progress = progress
    started = time.monotonic()
    measurement_started = None
    result = {'task': task, 'attempt': attempt, 'started_at': utc(), 'status': 'invalid',
              'directory': str(directory.relative_to(output)), 'phases': [], 'resources': []}
    evidence = [str((directory / 'containers.json').relative_to(output)),
                str((directory / 'readiness.json').relative_to(output))]
    try:
        if progress:
            progress.task, progress.attempt = task, attempt
            progress.stage('configuration')
        project.prepare()
        project.start()
        if progress:
            progress.stage('readiness')
        if cfg.get('mode') in ('startup', 'automatic'):
            project.wait_for_startup()
            evidence = evidence[:1]
            verified = record['snapshot']['snapshot_mode'] == 'git_head'
            set_check(record, 'clean_start', 'passed' if verified else 'not_verified',
                      'Predvolené služby sa zostavili a zostali spustené. Deklarované Docker healthchecky prešli.', evidence)
            if project.local_env_present:
                set_check(record, 'local_configuration', 'passed',
                          'Predvolené služby sa spustili s dodanou ukážkovou konfiguráciou.', evidence)
            if cfg.get('readiness', {}).get('documented'):
                attempts = [project.readiness()]
                while len(attempts) < 3 and attempts[-1]['status'] in (0, 503) and project.remaining() > 2:
                    time.sleep(1)
                    attempts.append(project.readiness())
                atomic_json(directory / 'readiness.json', attempts)
                if not attempts[-1]['ready']:
                    set_check(record, 'readiness_http', 'not_verified',
                              'Cesta z README nevrátila rozpoznateľné potvrdenie pripravenosti. Záťaž sa nespustila.',
                              [str((directory / 'readiness.json').relative_to(output))])
                    project.cfg = {k: v for k, v in cfg.items() if k != 'readiness'}
            elif 'readiness' in cfg:
                project.wait_ready()
            if 'readiness' in project.cfg:
                set_check(record, 'readiness_http', 'passed', 'Deklarovaný readiness endpoint vrátil HTTP 200.', [
                    str((directory / 'readiness.json').relative_to(output)),
                ])
            result['status'] = 'completed'
            if cfg['mode'] == 'automatic':
                measurement_started = time.monotonic()
                result.update(run_automatic_checks(record, project, output))
            return result
        project.wait_ready()
        measurement_started = time.monotonic()
        if task == 'preflight':
            if progress:
                progress.stage('functional')
            set_check(record, 'readiness_http', 'passed', 'Endpoint vrátil očakávaný HTTP status a deklarované obsahové podmienky.', evidence)
            result['functional'] = generate(project, [], 'validation', directory / 'validation')
            result['local_env_present'] = project.local_env_present
            evidence.append(str((directory / 'validation/functional.json').relative_to(output)))
            apply_preflight(record, result, evidence)
            if result['functional']['status'] == 'passed':
                probe = project.database_probe()
                probe_evidence = [str((directory / 'database-readiness.json').relative_to(output))] if cfg['readiness'].get('database_service') else evidence
                set_check(record, 'readiness_database', probe['status'], probe['reason'], probe_evidence)
                result['database_readiness'] = probe
            result['status'] = 'completed' if result['functional']['status'] == 'passed' else result['functional']['status']
        else:
            phases = load_phases(protocol, task)
            result.update(measure(project, phases, recovery=task == 'soak'))
            if result.get('recovery'):
                r = result['recovery']
                set_check(record, 'recovery', r['status'],
                          f"Funkčná kontrola po {protocol['recovery_seconds']} s zotavenia; príprava/relogin mohli spotrebovať limit požiadaviek.",
                          [str((directory / 'recovery/functional.json').relative_to(output))])
    except UnsupportedSubmission as error:
        result.update(status='unsupported', reason=str(error))
    except (ValueError, FileNotFoundError) as error:
        result.update(status='blocked', reason=str(error))
    except ComposeFailure as error:
        result.update(status='failed', reason=str(error), failure_stage=error.stage)
        log = directory / {'build': 'build.log', 'startup': 'startup.log', 'readiness': 'readiness.json'}.get(error.stage, 'compose-config.log')
        if task == 'preflight' and error.stage != 'measurement':
            key = 'readiness_http' if error.stage == 'readiness' else 'clean_start'
            set_check(record, key, 'failed', f'{error.stage}: {error}',
                      [str((log if log.exists() else directory / 'result.json').relative_to(output))])
        if error.stage == 'measurement':
            set_check(record, 'stability', 'failed', str(error), [str((directory / 'result.json').relative_to(output))])
    except (OSError, RuntimeError, TimeoutError, json.JSONDecodeError) as error:
        result.update(status='invalid', reason=f'{type(error).__name__}: {error}')
    except KeyboardInterrupt:
        result.update(status='interrupted', reason='Prerušené; pri obnove sa začne s čistým stavom.')
        raise
    finally:
        if measurement_started is not None:
            result['measurement_seconds'] = time.monotonic() - measurement_started
        for key in ('build_seconds', 'startup_seconds'):
            value = getattr(project, key, None)
            if value is not None:
                result[key] = value
        try:
            if progress and result['status'] == 'completed':
                progress.stage('cleanup')
            project.finish()
            record.pop('active_run', None)
        except Exception as error:
            result.update(status='invalid', cleanup_error=f'{type(error).__name__}: {error}')
            # Retain owner so a resumed controller can finish scoped cleanup.
        result.update(completed_at=utc(), elapsed_seconds=time.monotonic() - started)
        record['processing_seconds'] += result['elapsed_seconds']
        record['runs'].append(result)
        record['status'] = 'running' if result['status'] == 'completed' else result['status']
        atomic_json(directory / 'result.json', result)
        atomic_json(checkpoint, record)
        export_reports(output)
        if progress:
            progress.trial(result['status'], result.get('failure_stage'))
    return result


def run_project(record, cfg, protocol, api, source, output, prepare_only, progress=None):
    checkpoint = output / 'checkpoints' / (record['key'] + '.json')
    if record.get('active_run'):
        cleanup_owned(api, record['active_run']['owner'])
        record.pop('active_run')
        atomic_json(checkpoint, record)
    tasks = ['preflight']
    if not prepare_only:
        tasks += [f'stages-{i + 1}' for i in range(protocol['repetitions'])] + ['soak']
    for task in tasks:
        previous = [r for r in record['runs'] if r['task'] == task and r['status'] != 'interrupted']
        if previous and previous[-1]['status'] == 'completed':
            continue
        if previous and (previous[-1]['status'] != 'invalid' or len(previous) >= 2):
            record['status'] = previous[-1]['status']
            break
        for attempt in range(len(previous) + 1, 3):
            print(f"[{record['key']}] {task}, pokus {attempt}", flush=True)
            telemetry = {'progress': progress} if progress else {}
            result = execute_task(record, cfg, protocol, api, source, output, task, attempt, **telemetry)
            if result['status'] != 'invalid' or record.get('active_run'):
                break
        if result['status'] != 'completed':
            break
    else:
        record['status'] = 'prepared' if prepare_only else 'completed'
        if not prepare_only:
            set_check(record, 'stability', 'passed', 'V dokončených opakovaniach a dlhom behu sa nepozoroval pád ani OOM. Neznamená to bezchybnosť všetkých odpovedí.',
                      [r['directory'] + '/result.json' for r in record['runs'] if r['status'] == 'completed' and r['task'] != 'preflight'])
    if record['status'] in ('invalid', 'blocked', 'unsupported'):
        reason = next((r.get('reason', r.get('cleanup_error', 'Meranie je neplatné.')) for r in reversed(record['runs']) if r['status'] != 'completed'), 'Neoverené.')
        for key, item in record['criteria'].items():
            if item['status'] == 'not_verified':
                record['criteria'][key] = criterion('invalid' if record['status'] == 'invalid' else 'not_verified', reason,
                                                     [record['runs'][-1]['directory'] + '/result.json'])
    atomic_json(checkpoint, record)
    export_reports(output)


def main_run(args):
    output = args.output.expanduser().resolve()
    if args.report_only:
        if not (output / 'semester_metadata.json').is_file():
            raise ValueError('Not a semester output directory')
        export_reports(output)
        return
    if not args.manifest:
        raise ValueError('--manifest is required unless --report-only is used')
    cohort, projects = load_manifest(args.manifest)
    protocol = protocol_config(args.protocol, args.quick)
    automatic = getattr(args, 'automatic', False)
    if automatic:
        protocol.update(rates=[1, 5, 10], repetitions=1, idle_seconds=15, stage_seconds=20,
                        recovery_seconds=15, drain_seconds=5, vus=20)
        if args.quick:
            protocol.update(idle_seconds=4, stage_seconds=5, recovery_seconds=4, drain_seconds=2)
    for project in projects:
        source = Path(project['source'])
        if output.is_relative_to(source) or source.is_relative_to(output):
            raise ValueError('Output and project sources must not contain each other')
    metadata_path = output / 'semester_metadata.json'
    if output.exists() and any(output.iterdir()) and not metadata_path.exists():
        raise ValueError('Refusing to reuse an unrelated nonempty output directory')
    with tempfile.TemporaryDirectory(prefix='psi-semester-inputs-') as temporary:
        evaluated = []
        for project in projects:
            cfg, source_info, error = None, {}, None
            staged = Path(temporary) / project['key']
            try:
                source = Path(project['source'])
                git_head = project['submission_kind'] != 'fixture' or (source / '.git').exists()
                source_info = snapshot(source, staged, git_head=git_head)
                if not project.get('adapter'):
                    raise ValueError('Chýba pripravený adaptér API; nejde o nesplnenie novej požiadavky na dokumentáciu.')
                cfg = load_adapter(project['adapter'])
                if (cfg.get('mode') == 'automatic') != automatic:
                    raise ValueError('Automatic mode requires the automatically discovered configuration.')
            except (ValueError, OSError, subprocess.SubprocessError) as problem:
                error = f'{type(problem).__name__}: {problem}'
            evaluated.append((project, cfg, source_info, error, staged))
        readiness = any(cfg and cfg.get('readiness') and not error for _, cfg, _, error, _ in evaluated)
        progress = Progress.from_env(protocol, args.prepare_only or automatic, automatic, readiness)
        progress = progress if progress.path else None
        if progress:
            progress.stage('preflight')
        api, env_error = None, None
        if args.validate_only:
            env = {'mode': 'input_validation_only'}
        else:
            try:
                startup_only = (automatic and not readiness) or all(
                    cfg is None or cfg.get('mode') == 'startup' for _, cfg, _, _, _ in evaluated)
                api, env = environment(protocol, startup_only)
            except Exception as error:
                env_error = f'{type(error).__name__}: {error}'
                env = {'instrument_error': env_error}
        inputs = [{'project': p, 'adapter': c, 'snapshot': s, 'error': e} for p, c, s, e, _ in evaluated]
        fingerprint = digest({'schema_version': 1, 'cohort': cohort, 'inputs': inputs, 'protocol': protocol,
                              'quick': args.quick, 'environment': env, 'code': code_digest()})
        if metadata_path.exists() and json.loads(metadata_path.read_text())['fingerprint'] != fingerprint:
            raise ValueError('Source, adapter, protocol, instrument or environment changed. Use a new output directory; previous results were preserved.')
        output.mkdir(parents=True, exist_ok=True)
        if not metadata_path.exists():
            atomic_json(metadata_path, {'schema_version': 1, 'cohort': cohort, 'fingerprint': fingerprint,
                                       'created_at': utc(), 'protocol': protocol, 'quick': args.quick,
                                       'environment': env, 'code_digest': code_digest(), 'automatic_grades': False})
        for project, cfg, source_info, error, staged in evaluated:
            checkpoint = output / 'checkpoints' / (project['key'] + '.json')
            record = json.loads(checkpoint.read_text()) if checkpoint.exists() else initial_record(project, cfg, source_info, error, fingerprint, args.quick)
            if cfg:
                atomic_json(output / 'configurations' / (project['key'] + '.json'), cfg)
            if env_error and not error:
                record['status'] = 'invalid'
                record['criteria'] = {k: criterion('invalid', 'Meracie prostredie nie je dostupné: ' + env_error) for k in record['criteria']}
            elif args.validate_only and not error:
                record['status'] = 'ready_for_pilot'
            atomic_json(checkpoint, record)
            export_reports(output)
            if not error and not env_error and not args.validate_only:
                prepare_only = args.prepare_only or cfg.get('mode') in ('startup', 'automatic')
                run_project(record, cfg, protocol, api, staged, output, prepare_only, progress)
                if progress and record['status'] in {'prepared', 'completed'}:
                    progress.task, progress.attempt = None, None
                    progress.stage('collecting')
        print(f'Karty a súhrn: {output / "REPORT_SEMESTER_SK.md"}', flush=True)


def main():
    args = parse_args()
    lock_dir = Path(os.environ.get('PSI_SEMESTER_LOCK_DIR', WORK_ROOT))
    lock_dir.mkdir(parents=True, exist_ok=True)
    with (lock_dir / 'performance.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another performance measurement is active')
        try:
            main_run(args)
        except (ValueError, OSError) as error:
            raise SystemExit(str(error)) from error
        except KeyboardInterrupt:
            raise SystemExit('Interrupted. Finalized evidence is preserved; resume starts a clean run.')


if __name__ == '__main__':
    main()
