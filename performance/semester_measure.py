"""Reuse Docker telemetry and k6 aggregation without altering historical protocols."""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

from .core import Collector, atomic_json, parse_k6, summarize_resource
from .semester_compose import ComposeFailure, execute
from .semester_config import HERE, OWNER_LABEL
from .semester_progress import generator_started, load_seconds, readiness_phases


def counters(path):
    totals = {}
    if Path(path).is_file():
        for line in Path(path).read_text().splitlines():
            point = json.loads(line)
            if point.get('type') == 'Point':
                name, data = point['metric'], point['data']
                phase = data.get('tags', {}).get('scenario', 'setup')
                totals[(phase, name)] = totals.get((phase, name), 0) + data['value']
    return totals


def functional_result(path, accounts):
    values = counters(path)
    total = lambda name: sum(value for (phase, metric), value in values.items() if metric == name)
    return {'accounts_expected': accounts,
            **{name: total(name) for name in ('login_attempts', 'login_passes', 'preflight_read_attempts',
                                              'preflight_read_passes', 'setup_http_429', 'setup_timeouts')},
            'login_ok': total('login_passes') == accounts,
            'read_ok': total('preflight_read_passes') == accounts}


def summarize(phases, metrics_path, rows, roles, protocol):
    metrics = parse_k6(metrics_path, phases)
    values = counters(metrics_path)
    resources = []
    for phase in metrics:
        phase['requests'] = phase['operations']
        reasons = []
        if phase['status'] == 'limited':
            reasons.append('missing_operations_start_or_dropped_iterations')
        for name in ('http_429', 'http_5xx', 'content_errors', 'other_http_errors'):
            phase[name] = values.get((phase['phase'], name), 0)
        start = phase['phase_start_epoch']
        end = start + phase['duration_seconds'] if start is not None else None
        for role in roles:
            samples = [r for r in rows if r['role'] == role and start is not None and start <= r['epoch'] <= end]
            summary = summarize_resource(samples)
            resources.append({'phase': phase['phase'], 'role': role, **summary})
            expected = phase['duration_seconds'] / protocol['sample_seconds']
            if (summary['sample_count'] < max(1, expected * .8) or summary['telemetry_errors'] or
                    summary.get('cpu_percent_mean') is None or summary.get('memory_bytes_mean') is None):
                reasons.append('incomplete_telemetry:' + role)
            if role == 'generator' and (summary.get('cpu_percent_mean') or 0) > 90:
                reasons.append('generator_cpu_saturated')
        host = [r.get('host_cpu_percent') for r in rows if r['role'] == 'host' and start is not None
                and start <= r['epoch'] <= end and r.get('host_cpu_percent') is not None]
        if not host:
            reasons.append('missing_host_telemetry')
        elif statistics.mean(host) > 85:
            reasons.append('host_cpu_saturated')
        phase['quality_reasons'] = reasons
        phase['status'] = 'invalid' if reasons else 'completed'
    for phase in ('idle', 'recovery'):
        for role in roles:
            samples = [r for r in rows if r['role'] == role and r['phase'] == phase]
            if samples:
                resources.append({'phase': phase, 'role': role, **summarize_resource(samples)})
    for role in roles:
        idle = next((r for r in resources if r['phase'] == 'idle' and r['role'] == role), {})
        recovery = next((r for r in resources if r['phase'] == 'recovery' and r['role'] == role), {})
        if idle.get('working_set_bytes_mean') is not None and recovery.get('working_set_bytes_mean') is not None:
            recovery['working_set_vs_idle_bytes'] = recovery['working_set_bytes_mean'] - idle['working_set_bytes_mean']
    return metrics, resources


def generate(project, phases, mode, directory, collector=None):
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    cfg = {**project.cfg, 'base_url': project.base_url}
    if mode == 'readiness':
        cfg = {key: cfg[key] for key in ('base_url', 'readiness', 'port')}
    atomic_json(directory / 'scenario.json', cfg)
    protocol = {**project.protocol, 'mode': mode, 'phases': phases}
    progress = getattr(project, 'progress', None)
    if progress and phases:
        progress.stage('generator')
    name = project.owner + '-k6'
    args = ['docker', 'run', '-d', '--name', name, '--network', project.network,
            '--label', f'{OWNER_LABEL}={project.owner}', '--user', '0',
            '--cpus', str(protocol['generator_cpus']), '--memory', protocol['generator_memory'],
            '--memory-swap', protocol['generator_memory'],
            '--mount', f'type=bind,source={directory.resolve()},target=/input',
            '--mount', f'type=bind,source={HERE / "semester_load.js"},target=/load.js,readonly',
            '-e', 'PROTOCOL=' + json.dumps(protocol), protocol['k6_image'],
            'run', '--out', 'json=/input/metrics.jsonl', '/load.js']
    execute(args, 60)
    if collector:
        collector.roles['generator'] = name
    accounts = len(cfg.get('login', {}).get('users', []))
    deadline = time.monotonic() + load_seconds(protocol, phases) + max(
        120, accounts * protocol['request_seconds'] * 2 + 20) + 30
    metrics = directory / 'metrics.jsonl'
    timed = bool(progress and phases)
    offset = 0
    try:
        while time.monotonic() < deadline:
            state = project.api.get(f'/containers/{name}/json')['State']
            if timed:
                offset, started = generator_started(metrics, offset, phases[0]['name'])
                if started:
                    progress.stage('soak' if phases[0]['name'] == 'soak' else 'load')
                    timed = False
            if not state['Running']:
                break
            reason = project.crash_reason()
            if reason:
                raise ComposeFailure('measurement', reason)
            time.sleep(min(1, protocol['sample_seconds']))
        else:
            raise TimeoutError('Load generator deadline exceeded')
    finally:
        if collector:
            collector.roles.pop('generator', None)
        execute(['docker', 'logs', name], check=False, log=directory / 'k6.log')
        # This exact helper name is scoped to the active, recorded owner.
        execute(['docker', 'rm', '-f', '-v', name], check=False)
    result = functional_result(metrics, accounts)
    result['generator_exit_code'] = state['ExitCode']
    if progress:
        progress.diagnostic('k6_exit', state['ExitCode'])
        for field in ('setup_http_429', 'setup_timeouts'):
            if result[field]:
                progress.diagnostic('k6_' + field, int(result[field]))
    result['status'] = 'passed' if result['login_ok'] and result['read_ok'] and state['ExitCode'] == 0 else 'failed'
    # OOM/executable failure is an instrument failure, not a failed student login.
    if state.get('OOMKilled') or state['ExitCode'] not in (0, 107):
        result['status'] = 'invalid'
    atomic_json(directory / 'functional.json', result)
    return result


def automatic_measurement(project):
    protocol = project.protocol
    roles = project.roles()
    collector = Collector(project.api, roles.copy(), project.run_dir / 'resources.jsonl', protocol['sample_seconds'])
    progress = project.progress
    phases = readiness_phases(protocol) if project.cfg.get('readiness') else []
    result = {'status': 'completed', 'phases': [], 'resources': [],
              'load_target': project.cfg['readiness']['path'] if phases else None}
    try:
        collector.start()
        if progress:
            progress.stage('idle')
        collector.wait(protocol['idle_seconds'])
        if phases:
            collector.phase = 'active'
            generator = generate(project, phases, 'readiness', project.run_dir / 'load', collector)
            if generator['generator_exit_code'] != 0:
                result.update(status='invalid', load_issue='Generátor readiness záťaže zlyhal.')
            else:
                collector.phase = 'recovery'
                if progress:
                    progress.stage('recovery')
                collector.wait(protocol['recovery_seconds'])
                collector.close()
                metrics, resources = summarize(phases, project.run_dir / 'load/metrics.jsonl',
                                                 collector.rows, [*roles, 'generator'], protocol)
                result.update(phases=metrics, resources=resources)
                if any(phase['status'] != 'completed' for phase in metrics):
                    result.update(status='invalid', load_issue='Meranie záťaže nemá dostatok spoľahlivých vzoriek.')
        else:
            result['load_issue'] = 'Z Compose sa nedal bezpečne určiť HTTP readiness endpoint.'
    except RuntimeError as error:
        reason = project.crash_reason()
        if reason:
            raise ComposeFailure('measurement', reason) from error
        raise
    finally:
        collector.close()
    if not result['resources']:
        result['resources'] = [
            {'phase': 'idle', 'role': role, **summarize_resource(
                [row for row in collector.rows if row['role'] == role and row['phase'] == 'idle'])}
            for role in roles
        ]
    if any(not row['sample_count'] or row.get('cpu_percent_mean') is None or row.get('working_set_bytes_mean') is None
           for row in result['resources'] if row['phase'] == 'idle'):
        result.update(status='invalid', load_issue='Chýbajú spoľahlivé vzorky CPU alebo pamäte.')
    problem = project.crash_reason()
    if problem:
        raise ComposeFailure('measurement', problem)
    if phases:
        samples = [row for row in collector.rows if row['role'] in roles]
        stopped = any(row.get('running') is False or row.get('oom_killed') for row in samples)
        coverage = result['status'] == 'completed' and all(
            sum(row['role'] == role and row['phase'] == phase and row.get('running') is True for row in samples)
            >= max(1, protocol[f'{phase}_seconds'] / protocol['sample_seconds'] * .8)
            for role in roles for phase in ('idle', 'recovery')
        )
        status = 'failed' if stopped else 'passed' if coverage else 'not_verified'
        result['stability'] = status
        atomic_json(project.run_dir / 'stability.json', {'status': status, 'services': sorted(roles),
                    'observed_samples': len(samples), 'load_phases': len(phases)})
    return result


def measure(project, phases, recovery=False):
    collector = Collector(project.api, project.roles(), project.run_dir / 'resources.jsonl', project.protocol['sample_seconds'])
    progress = getattr(project, 'progress', None)
    def wait(seconds):
        try:
            collector.wait(seconds)
        except RuntimeError as error:
            reason = project.crash_reason()
            if reason:
                raise ComposeFailure('measurement', reason) from error
            raise
    try:
        collector.start()
        if progress:
            progress.stage('idle')
        wait(project.protocol['idle_seconds'])
        collector.phase = 'active'
        functional = generate(project, phases, 'load', project.run_dir / 'load', collector)
        result = {'functional': functional, 'phases': [], 'resources': [],
                  'status': 'invalid' if functional['status'] == 'invalid' else 'failed'}
        if functional['status'] != 'passed':
            result['reason'] = (f"Functional gate: login {functional['login_passes']}/{functional['accounts_expected']}, "
                                f"read {functional['preflight_read_passes']}/{functional['accounts_expected']}, "
                                f"generator exit {functional['generator_exit_code']}, setup HTTP 429 {functional['setup_http_429']}.")
            return result
        if recovery:
            collector.phase = 'recovery'
            if progress:
                progress.stage('recovery')
            wait(project.protocol['recovery_seconds'])
            if progress:
                progress.stage('recovery_check')
            result['recovery'] = generate(project, [], 'validation', project.run_dir / 'recovery')
        reason = project.crash_reason()
        if reason:
            raise ComposeFailure('measurement', reason)
        collector.close()
        result['phases'], result['resources'] = summarize(phases, project.run_dir / 'load/metrics.jsonl',
                                                          collector.rows, [*project.roles(), 'generator'], project.protocol)
        if progress:
            for field in ('http_429', 'http_5xx', 'timeouts'):
                total = sum(row.get(field) or 0 for row in result['phases'])
                if total:
                    progress.diagnostic('k6_' + field, int(total))
        result['status'] = 'invalid' if any(p['status'] == 'invalid' for p in result['phases']) else 'completed'
        if result['status'] == 'invalid':
            result['reason'] = '; '.join(sorted({reason for phase in result['phases'] for reason in phase['quality_reasons']}))
        return result
    finally:
        collector.close()
