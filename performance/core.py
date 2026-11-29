from __future__ import annotations

import csv
import hashlib
import http.client
import json
import math
import os
import platform
import shutil
import socket
import statistics
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from ..paths import DEFAULT_DATA_ROOT, OUTPUT_ROOT, PROJECT_ROOT

ROOT = DEFAULT_DATA_ROOT
HERE = Path(__file__).resolve().parent
INVENTORY = OUTPUT_ROOT / 'tool_assisted_full_cohort_merged/raw/tool_validation_units.csv'
IGNORED = {'.git', 'node_modules', 'target', 'dist', 'build', 'bin', 'obj', '__pycache__', '.venv'}
DEFAULT_PROTOCOL = {'rates': [1, 5, 10, 20], 'stage_seconds': 60, 'idle_seconds': 30,
    'warmup_seconds': 30, 'repetitions': 3, 'soak_seconds': 900,
    'recovery_seconds': 120, 'sample_seconds': 1, 'vus': 100,
    'backend_cpus': 2, 'backend_memory': '1g', 'database_cpus': 1,
    'database_memory': '1g', 'generator_cpus': 1, 'generator_memory': '512m',
    'k6_image': 'grafana/k6:1.3.0', 'setup_seconds': 1800}


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(dict.fromkeys(k for row in rows for k in row))
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def candidates(inventory: Path = INVENTORY) -> dict[str, list[dict]]:
    if not inventory.is_file():
        raise FileNotFoundError(f"Missing validation inventory: {inventory}. Pass --inventory.")
    result = {}
    for row in read_csv(inventory):
        if row['runtime_status'] == 'http_reachable':
            result.setdefault(row['student_id'], []).append(row)
    return result


def eligible_files(root: Path):
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root)
        if p.is_file() and not p.is_symlink() and not any(x in IGNORED for x in rel.parts) and not p.name.startswith('.env'):
            yield p, rel


def source_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p, rel in eligible_files(root):
        h.update(str(rel).encode()); h.update(b'\0'); h.update(p.read_bytes()); h.update(b'\0')
    return h.hexdigest()


def fingerprint(config: dict, protocol: dict, source_hash: str, environment: dict) -> str:
    payload = {'config': config, 'protocol': protocol, 'source': source_hash,
        'script': hashlib.sha256((HERE / 'load.js').read_bytes()).hexdigest(),
        'core': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'runner': hashlib.sha256((PROJECT_ROOT / 'run_performance_analysis.py').read_bytes()).hexdigest(),
        'seed': source_digest(HERE / 'seeds'), 'environment': environment}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    a = sorted(values); index = (len(a) - 1) * p
    lo, hi = math.floor(index), math.ceil(index)
    return a[lo] + (a[hi] - a[lo]) * (index - lo)


def delta(current: float, previous: float) -> float | None:
    return current - previous if current >= previous else None


class CommandError(RuntimeError):
    pass


def command(args: list[str], timeout: float = 60, log: Path | None = None, check: bool = True) -> str:
    if timeout <= 0:
        raise TimeoutError('Preparation time budget exhausted')
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise TimeoutError('Command exceeded time budget') from e
    output = result.stdout + result.stderr
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(output, encoding='utf-8')
    if result.returncode and check:
        raise CommandError(f'{args[0]} {args[1]} failed; see command log')
    return result.stdout


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__('localhost', timeout=3)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class DockerAPI:
    def __init__(self):
        endpoint = os.environ.get('DOCKER_HOST')
        if not endpoint:
            context = json.loads(command(['docker', 'context', 'inspect']))[0]
            endpoint = context['Endpoints']['docker']['Host']
        if not endpoint.startswith('unix://'):
            raise ValueError('This runner requires a local Unix Docker socket')
        self.path = endpoint[7:]

    def get(self, path: str):
        conn = UnixHTTP(self.path)
        try:
            conn.request('GET', path)
            resp = conn.getresponse(); body = resp.read()
            if resp.status != 200:
                raise RuntimeError(f'Docker API returned {resp.status}')
            return json.loads(body)
        finally:
            conn.close()


def normalize_stats(stats: dict) -> dict:
    cpu = stats.get('cpu_stats', {}); prev = stats.get('precpu_stats', {})
    usage = cpu.get('cpu_usage', {}).get('total_usage')
    prior = prev.get('cpu_usage', {}).get('total_usage')
    system = cpu.get('system_cpu_usage'); previous_system = prev.get('system_cpu_usage')
    cores = cpu.get('online_cpus') or len(cpu.get('cpu_usage', {}).get('percpu_usage', []))
    cpu_pct = None
    if all(x is not None for x in (usage, prior, system, previous_system)) and cores and system > previous_system and usage >= prior:
        cpu_pct = (usage - prior) / (system - previous_system) * cores * 100
    memory = stats.get('memory_stats', {}); mem = memory.get('usage')
    cached = memory.get('stats', {})
    key = 'total_inactive_file' if 'total_inactive_file' in cached else 'inactive_file'
    working = max(0, mem - cached[key]) if mem is not None and key in cached else None
    networks = stats.get('networks')
    return {'cpu_seconds_total': usage / 1e9 if usage is not None else None,
        'cpu_percent': cpu_pct, 'memory_bytes': mem, 'working_set_bytes': working,
        'working_set_definition': key if working is not None else 'unavailable',
        'memory_limit_bytes': memory.get('limit'),
        'rx_bytes_total': sum(x['rx_bytes'] for x in networks.values()) if networks is not None else None,
        'tx_bytes_total': sum(x['tx_bytes'] for x in networks.values()) if networks is not None else None}


def summarize_resource(rows: list[dict]) -> dict:
    if not rows:
        return {'sample_count': 0, 'telemetry_errors': 0}
    good = [x for x in rows if not x.get('telemetry_error')]
    out = {'sample_count': len(good), 'telemetry_errors': len(rows) - len(good)}
    for name in ('cpu_percent', 'memory_bytes', 'working_set_bytes'):
        a = [r[name] for r in good if r.get(name) is not None]
        out[name + '_mean'] = statistics.mean(a) if a else None
        out[name + '_max'] = max(a) if a else None
    for name in ('cpu_seconds_total', 'rx_bytes_total', 'tx_bytes_total'):
        a = [r[name] for r in good if r.get(name) is not None]
        differences = [delta(b, a) for a, b in zip(a, a[1:])]
        out[name.replace('_total', '_delta')] = sum(differences) if differences and all(x is not None for x in differences) else None
        out[name + '_reset'] = any(x is None for x in differences)
    a = [(r['epoch'], r['working_set_bytes']) for r in good if r.get('working_set_bytes') is not None]
    out['working_set_change_bytes'] = a[-1][1] - a[0][1] if len(a) > 1 else None
    out['observed_seconds'] = rows[-1]['epoch'] - rows[0]['epoch']
    return out


def parse_k6(path: Path, phases: list[dict]) -> list[dict]:
    metrics = {p['name']: {} for p in phases}
    starts = {}
    with path.open(encoding='utf-8') as f:
        for line in f:
            obj = json.loads(line)
            if obj.get('type') != 'Point':
                continue
            data = obj['data']; phase = data.get('tags', {}).get('scenario')
            if phase not in metrics:
                continue
            metric = obj['metric']; value = data['value']
            metrics[phase].setdefault(metric, []).append(value)
            if metric == 'phase_start_epoch':
                starts[phase] = value
    result = []
    for p in phases:
        m = metrics[p['name']]
        count = sum(m.get('operation_total', [])); ok = sum(m.get('success_total', []))
        dropped = sum(m.get('dropped_iterations', []))
        result.append({'phase': p['name'], 'requested_rps': p['rate'], 'duration_seconds': p['seconds'],
            'phase_start_epoch': starts.get(p['name']), 'operations': count, 'successes': ok,
            'errors': sum(m.get('error_total', [])), 'timeouts': sum(m.get('timeout_total', [])),
            'dropped_iterations': dropped, 'achieved_rps': count / p['seconds'],
            'successful_rps': ok / p['seconds'], 'error_rate': (count - ok) / count if count else None,
            'latency_median_ms': percentile(m.get('success_latency_ms', []), .5),
            'latency_p95_ms': percentile(m.get('success_latency_ms', []), .95),
            'http_received_bytes': sum(m.get('data_received', [])),
            'http_sent_bytes': sum(m.get('data_sent', [])),
            'http_received_bytes_per_success': sum(m.get('data_received', [])) / ok if ok and count == ok else None,
            'http_sent_bytes_per_success': sum(m.get('data_sent', [])) / ok if ok and count == ok else None,
            'status': 'limited' if dropped or count == 0 or p['name'] not in starts else 'completed'})
    return result


class Collector:
    def __init__(self, api: DockerAPI, roles: dict[str, str], path: Path, sample_seconds: float):
        self.api, self.roles, self.path, self.interval = api, roles, path, sample_seconds
        self.stop = threading.Event(); self.crashed = threading.Event()
        self.phase = 'idle'; self.rows = []; self.states = {}; self.previous = {}
        self.thread = threading.Thread(target=self.collect, daemon=True)
        try:
            import psutil
            self.psutil = psutil
            psutil.cpu_percent()
        except ImportError:
            self.psutil = None

    def sample(self, role: str, name: str) -> dict:
        row = {'epoch': time.time(), 'timestamp': utc(), 'phase': self.phase, 'role': role}
        try:
            q = quote(name, safe='')
            raw = self.api.get(f'/containers/{q}/stats?stream=false&one-shot=true')
            row.update(normalize_stats(raw))
            usage = raw.get('cpu_stats', {}).get('cpu_usage', {}).get('total_usage')
            system = raw.get('cpu_stats', {}).get('system_cpu_usage')
            cores = raw.get('cpu_stats', {}).get('online_cpus')
            previous = self.previous.get(role)
            row['cpu_percent'] = None
            if previous and usage is not None and system is not None and cores and system > previous[1] and usage >= previous[0]:
                row['cpu_percent'] = (usage - previous[0]) / (system - previous[1]) * cores * 100
            if usage is not None and system is not None:
                self.previous[role] = (usage, system)
            state = self.api.get(f'/containers/{q}/json')['State']
            row.update({'running': state['Running'], 'oom_killed': state['OOMKilled'], 'exit_code': state['ExitCode']})
            self.states[role] = state
            if role in ('backend', 'database') and not state['Running']:
                self.crashed.set()
        except Exception as e:
            row['telemetry_error'] = type(e).__name__
        return row

    def collect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('w', encoding='utf-8') as f, ThreadPoolExecutor(max_workers=4) as pool:
            while not self.stop.is_set():
                started = time.monotonic()
                rows = list(pool.map(lambda item: self.sample(*item), list(self.roles.items())))
                host = {'epoch': time.time(), 'timestamp': utc(), 'phase': self.phase, 'role': 'host',
                    'host_load_1m': os.getloadavg()[0], 'host_logical_cpus': os.cpu_count()}
                if self.psutil:
                    host.update({'host_cpu_percent': self.psutil.cpu_percent(),
                        'host_memory_percent': self.psutil.virtual_memory().percent})
                rows.append(host)
                self.rows.extend(rows)
                for row in rows:
                    f.write(json.dumps(row) + '\n')
                f.flush()
                self.stop.wait(max(0, self.interval - (time.monotonic() - started)))

    def start(self):
        self.thread.start()

    def wait(self, seconds: float):
        if self.crashed.wait(seconds):
            raise RuntimeError('Application container stopped or was OOM-killed')

    def close(self):
        self.stop.set(); self.thread.join(timeout=10)


class Experiment:
    def __init__(self, config: dict, protocol: dict, output: Path, api: DockerAPI, deadline: float, data_root: Path = ROOT):
        self.cfg, self.protocol, self.output, self.api, self.deadline = config, protocol, output, api, deadline
        self.name = 'psi-perf-' + config['student_id']
        self.network = self.name + '-net'; self.backend = self.name + '-backend'; self.database = self.name + '-db'
        self.image = 'psi-performance/' + config['student_id'] + ':experiment'
        self.source = (data_root / config['source']).resolve()
        self.work = output / 'work' / config['student_id']
        self.roles = {'backend': self.backend}
        if config.get('database'):
            self.roles['database'] = self.database

    def remaining(self):
        return max(0, self.deadline - time.monotonic())

    def build(self):
        if self.work.exists():
            shutil.rmtree(self.work)
        self.work.mkdir(parents=True)
        for p, rel in eligible_files(self.source):
            dest = self.work / rel; dest.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, dest)
        (self.work / 'Dockerfile.performance').write_text(self.cfg['dockerfile'], encoding='utf-8')
        command(['docker', 'build', '-f', str(self.work / 'Dockerfile.performance'), '-t', self.image, str(self.work)],
            timeout=self.remaining(), log=self.output / 'reports' / self.cfg['student_id'] / 'build.log')
        info = self.api.get('/images/' + quote(self.image, safe='') + '/json')
        return {'image_id': info['Id'], 'image_architecture': info['Architecture'], 'image_os': info['Os']}

    def cleanup(self):
        for name in (self.name + '-k6', self.name + '-ready', self.backend, self.database):
            command(['docker', 'rm', '-f', '-v', name], check=False)
        command(['docker', 'network', 'rm', self.network], check=False)

    def create_network(self):
        command(['docker', 'network', 'create', '--internal', self.network])

    def start(self, run_dir: Path):
        self.cleanup()
        self.create_network()
        env = self.cfg.get('environment', {})
        if self.cfg.get('database'):
            db = self.cfg['database']
            args = ['docker', 'run', '-d', '--name', self.database, '--network', self.network,
                '--label', 'psi.performance=true', '--network-alias', 'database', '--cpus', str(self.protocol['database_cpus']),
                '--memory', self.protocol['database_memory'], '--memory-swap', self.protocol['database_memory']]
            for key, value in db['environment'].items():
                args += ['-e', f'{key}={value}']
            args += ['--mount', f'type=bind,source={HERE / "seeds"},target=/experiment-seeds,readonly']
            args += ['--entrypoint', db.get('entrypoint','docker-entrypoint.sh'), db['image']] + db.get('command', ['postgres'])
            command(args, timeout=max(60, self.remaining()))
            ready = False
            for _ in range(60):
                try:
                    command(['docker', 'exec', self.database, *db['ready']], timeout=5)
                    ready = True; break
                except CommandError:
                    time.sleep(1)
            if not ready:
                raise CommandError('Database not ready')
        args = ['docker', 'run', '-d', '--name', self.backend, '--network', self.network,
            '--label', 'psi.performance=true', '--network-alias', 'backend', '--cpus', str(self.protocol['backend_cpus']),
            '--memory', self.protocol['backend_memory'], '--memory-swap', self.protocol['backend_memory']]
        for key, value in env.items():
            args += ['-e', f'{key}={value}']
        args += ['--mount', f'type=bind,source={HERE / "seeds"},target=/experiment-seeds,readonly', '--entrypoint', 'sh', self.image,
            '-c', self.cfg['start']]
        command(args, timeout=60)
        # Only connection readiness here. Authenticated body validation is k6 setup's gate.
        ready = False
        for _ in range(90):
            state = self.api.get('/containers/' + self.backend + '/json')['State']
            if not state['Running']:
                raise CommandError('Backend exited during initialization')
            try:
                command(['docker', 'run', '--rm', '--name', self.name + '-ready', '--network', self.network,
                    'curlimages/curl:8.12.1', '-s', '-o', '/dev/null', '--max-time', '2',
                    f'http://backend:{self.cfg["port"]}/'], timeout=10)
                ready = True; break
            except CommandError:
                time.sleep(1)
        if not ready:
            raise CommandError('Backend HTTP readiness timeout')
        for fixture in self.cfg.get('post_ready', []):
            target = self.roles[fixture['role']]
            command(['docker', 'exec', target, *fixture['command']], timeout=60, log=run_dir / ('fixture-' + fixture['role'] + '.log'))
        atomic_json(run_dir / 'containers.json', {role: {
            'id': (info := self.api.get('/containers/' + name + '/json'))['Id'],
            'image_id': info['Image'], 'limits': {k: info['HostConfig'].get(k) for k in ('NanoCpus', 'Memory', 'MemorySwap')}}
            for role, name in self.roles.items()})

    def run(self, run_dir: Path, phases: list[dict], recovery: bool = False, prepare: bool = False) -> dict:
        run_dir.mkdir(parents=True, exist_ok=True)
        atomic_json(run_dir / 'scenario.json', self.cfg)
        self.start(run_dir)
        collector = Collector(self.api, dict(self.roles), run_dir / 'resources.jsonl', self.protocol['sample_seconds'])
        result = {'phases': [], 'resources': [], 'status': 'failed', 'failure_category': 'application_error'}
        try:
            collector.start()
            collector.wait(0 if prepare else self.protocol['idle_seconds'])
            collector.phase = 'active'
            name = self.name + '-k6'
            run_protocol = {'phases': phases, 'vus': self.protocol['vus']}
            args = ['docker', 'run', '-d', '--name', name, '--network', self.network,
                '--label', 'psi.performance=true', '--cpus', str(self.protocol['generator_cpus']), '--memory', self.protocol['generator_memory'],
                '--memory-swap', self.protocol['generator_memory'], '--user', '0',
                '--mount', f'type=bind,source={run_dir.resolve()},target=/input',
                '--mount', f'type=bind,source={HERE / "load.js"},target=/load.js,readonly',
                '-e', 'PROTOCOL=' + json.dumps(run_protocol), self.protocol['k6_image'],
                'run', '--out', 'json=/input/metrics.jsonl', '/load.js']
            command(args)
            collector.roles['generator'] = name
            limit = time.monotonic() + sum(p['seconds'] + 10 for p in phases) + 150
            while time.monotonic() < limit:
                state = self.api.get('/containers/' + name + '/json')['State']
                if not state['Running']:
                    break
                collector.wait(1)
            else:
                raise TimeoutError('Load generator exceeded run deadline')
            collector.roles.pop('generator', None)
            command(['docker', 'logs', name], log=run_dir / 'k6.log', check=False)
            if state['ExitCode'] != 0:
                result['failure_category'] = 'functional_validation_or_generator_error'
                return result
            if recovery:
                collector.phase = 'recovery'; collector.wait(self.protocol['recovery_seconds'])
            collector.close()
            result['phases'] = parse_k6(run_dir / 'metrics.jsonl', phases)
            for phase in result['phases']:
                start = phase['phase_start_epoch']
                for role in (*self.roles, 'generator'):
                    rows = [r for r in collector.rows if r['role'] == role and start is not None and start <= r['epoch'] <= start + phase['duration_seconds']]
                    summary = summarize_resource(rows)
                    expected = phase['duration_seconds'] / self.protocol['sample_seconds']
                    if summary['sample_count'] < max(1, expected * .8) or summary.get('telemetry_errors') or summary.get('memory_bytes_mean') is None or summary.get('cpu_percent_mean') is None:
                        phase['status'] = 'limited'
                    if role=='generator' and (summary.get('cpu_percent_mean') or 0)>90:
                        phase['status']='limited'
                        phase['quality_reason']='generator_cpu_saturated'
                    host=[r for r in collector.rows if r['role']=='host' and start is not None and start<=r['epoch']<=start+phase['duration_seconds'] and r.get('host_cpu_percent') is not None]
                    if host and statistics.mean(r['host_cpu_percent'] for r in host)>85:
                        phase['status']='limited'
                        phase['quality_reason']='host_cpu_saturated'
                    received=summary.get('rx_bytes_delta');sent=summary.get('tx_bytes_delta')
                    if phase['successes'] and phase['errors']==0:
                        summary['rx_bytes_per_success']=received/phase['successes'] if received is not None else None
                        summary['tx_bytes_per_success']=sent/phase['successes'] if sent is not None else None
                    result['resources'].append({'phase': phase['phase'], 'role': role, **summary})
            for phase in ('idle', 'recovery'):
                for role in self.roles:
                    rows = [r for r in collector.rows if r['role'] == role and r['phase'] == phase]
                    if rows:
                        result['resources'].append({'phase': phase, 'role': role, **summarize_resource(rows)})
            result['status'] = 'limited' if any(p['status'] == 'limited' for p in result['phases']) else 'completed'
            result['failure_category'] = ''
            by_role = {(r['phase'],r['role']):r for r in result['resources']}
            for role in self.roles:
                idle = by_role.get(('idle',role),{}).get('working_set_bytes_mean')
                recovered = by_role.get(('recovery',role),{}).get('working_set_bytes_mean')
                if idle is not None and recovered is not None:
                    by_role[('recovery',role)]['working_set_vs_idle_bytes'] = recovered-idle
            result['host_interference'] = 'uncontrolled_concurrent_use'
            return result
        finally:
            collector.close()
            result['container_states'] = collector.states
            for role, name in self.roles.items():
                command(['docker', 'logs', name], log=run_dir / (role + '.log'), check=False)
            command(['docker', 'logs', self.name + '-k6'], log=run_dir / 'k6.log', check=False)
            atomic_json(run_dir / 'container_states.json', collector.states)
            self.cleanup()


def aggregate(output: Path):
    export_configurations(output)
    assessments, runs, metrics, resources = [], [], [], []
    for path in sorted((output / 'checkpoints').glob('*.json')):
        record = json.loads(path.read_text())
        assessments.append(record['assessment'])
        for run in record.get('runs', []):
            common = {k: run[k] for k in ('student_id', 'unit_id', 'scenario_id', 'run_id', 'repetition', 'attempt', 'kind')}
            runs.append({**common, **{k: v for k, v in run.items() if k not in common and k not in ('phases', 'resources', 'container_states')}})
            metrics.extend({**common, **r} for r in run.get('phases', []))
            resources.extend({**common, **r} for r in run.get('resources', []))
    write_csv(output / 'raw/performance_candidates.csv', assessments, ['student_id', 'unit_id', 'scenario_id', 'status', 'reason', 'source_hash', 'fingerprint', 'image_id', 'image_architecture', 'emulated', 'prepared_at'])
    write_csv(output / 'raw/performance_runs.csv', runs, list(dict.fromkeys(['student_id','unit_id','scenario_id','run_id','repetition','attempt','kind','status','failure_category','fingerprint','started_at','completed_at','host_interference'] + [k for r in runs for k in r])))
    write_csv(output / 'raw/performance_metrics.csv', metrics, list(dict.fromkeys(['student_id','unit_id','scenario_id','run_id','repetition','attempt','kind','phase','requested_rps','duration_seconds','operations','successes','errors','timeouts','dropped_iterations','achieved_rps','successful_rps','error_rate','latency_median_ms','latency_p95_ms','status'] + [k for r in metrics for k in r])))
    write_csv(output / 'raw/performance_resources.csv', resources, list(dict.fromkeys(['student_id','unit_id','scenario_id','run_id','repetition','attempt','kind','phase','role','sample_count'] + [k for r in resources for k in r])))

    sample_fields = ['student_id','unit_id','scenario_id','run_id','epoch','timestamp','phase','role',
        'cpu_seconds_total','cpu_percent','memory_bytes','working_set_bytes','working_set_definition',
        'memory_limit_bytes','rx_bytes_total','tx_bytes_total','running','oom_killed','exit_code',
        'telemetry_error','host_load_1m','host_logical_cpus','host_cpu_percent','host_memory_percent']
    dest = output / 'raw/performance_samples.csv'
    temporary = dest.with_suffix('.tmp')
    with temporary.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=sample_fields,extrasaction='ignore'); writer.writeheader()
        for path in sorted((output / 'checkpoints').glob('*.json')):
            record=json.loads(path.read_text())
            for run in record.get('runs',[]):
                raw=output / 'runs' / run['student_id'] / run['run_id'] / 'resources.jsonl'
                if not raw.exists(): continue
                common={k:run[k] for k in ('student_id','unit_id','scenario_id','run_id')}
                with raw.open() as source:
                    for line in source:
                        try: row=json.loads(line)
                        except json.JSONDecodeError: continue
                        for phase in run.get('phases',[]):
                            start=phase.get('phase_start_epoch')
                            if start is not None and start<=row['epoch']<=start+phase['duration_seconds']:
                                row['phase']=phase['phase']; break
                        writer.writerow({**common,**row})
    temporary.replace(dest)


def classify_failure(logs: str, error: Exception) -> str:
    lower=logs.lower()
    if isinstance(error,TimeoutError): return 'preparation_time_exceeded'
    if any(x in lower for x in ('no matching manifest','exec format error','unsupported architecture')): return 'unsupported_environment'
    if any(x in lower for x in ('missing required environment','environment variable','connection refused','econnrefused','password authentication failed','connection string','database does not exist')): return 'missing_configuration'
    if any(x in lower for x in ('syntaxerror','cannot find module','error ts','compilation failure','error cs','typeerror','prisma schema validation')): return 'application_error'
    return 'preparation_failed'


def export_configurations(output: Path):
    rows=[]
    for p in sorted((output/'configurations').glob('*.json')):
        c=json.loads(p.read_text())
        rows.append({'student_id':c['student_id'],'unit_id':c.get('unit_id',''),'scenario_id':c.get('scenario_id',''),
            'source':c.get('source',''),'login_path':c.get('login',{}).get('path',''),
            'read_path':c.get('read',{}).get('path',''),'expected_items':c.get('read',{}).get('expected_count',''),
            'test_accounts':len(c.get('login',{}).get('users',[])) if c.get('login') else '',
            'database_image':c.get('database',{}).get('image','embedded_or_unavailable'),
            'notes':c.get('notes',c.get('reason',''))})
    write_csv(output/'raw/performance_configurations.csv',rows)
