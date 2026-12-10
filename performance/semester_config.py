"""Reviewed inputs and immutable submission snapshots for semester pilots."""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

from .core import DEFAULT_PROTOCOL

SCHEMA_VERSION = 1
OWNER_LABEL = 'psi.semester.owner'
HERE = Path(__file__).resolve().parent
ID = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')
PROTOCOL = {**DEFAULT_PROTOCOL, 'ready_seconds': 90, 'request_seconds': 8,
            'database_probe_seconds': 10, 'drain_seconds': 10}


class UnsupportedSubmission(ValueError):
    """The runner cannot safely or faithfully execute this submission."""


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def inside(root, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError('Expected a nonempty relative project path')
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Project path escapes its source directory')
    return path


def load_manifest(path):
    path = path.expanduser().resolve()
    manifest = json.loads(path.read_text())
    if manifest.get('schema_version') != SCHEMA_VERSION or not isinstance(manifest.get('projects'), list):
        raise ValueError('Manifest requires schema_version=1 and projects=[]')
    seen = set()
    projects = []
    for entry in manifest['projects']:
        item = dict(entry)
        pid = item.get('project_id', '')
        variant = item.get('variant', 'submitted')
        key = pid + '--' + variant
        if not ID.fullmatch(pid) or variant not in ('submitted', 'diagnostic') or key in seen:
            raise ValueError('Invalid or duplicate project_id/variant')
        seen.add(key)
        item.update(key=key, variant=variant)
        item.setdefault('submission_kind', 'current')
        if item['submission_kind'] not in ('current', 'historical', 'fixture'):
            raise ValueError('submission_kind must be current, historical or fixture')
        preparation = item.setdefault('preparation', {})
        if not isinstance(preparation, dict) or not isinstance(preparation.get('interventions', []), list):
            raise ValueError('preparation.interventions must be a list')
        minutes = preparation.get('minutes')
        if minutes is not None and (not isinstance(minutes, (int, float)) or not math.isfinite(minutes) or minutes < 0):
            raise ValueError('preparation.minutes must be nonnegative or null')
        if variant == 'submitted' and preparation.get('interventions'):
            raise ValueError('Interventions require a separate diagnostic variant')
        if not item.get('source'):
            raise ValueError('Every project requires source')
        item['source'] = str((path.parent / item['source']).resolve())
        if item.get('adapter'):
            item['adapter'] = str((path.parent / item['adapter']).resolve())
        projects.append(item)
    return manifest.get('cohort', 'unspecified'), projects


def load_adapter(path):
    cfg = json.loads(Path(path).read_text())
    if cfg.get('schema_version') != SCHEMA_VERSION:
        raise ValueError('Adapter requires schema_version=1')
    compose = cfg.get('compose', {})
    if not compose.get('files') or not isinstance(compose['files'], list):
        raise ValueError('compose.files must name the submitted Compose files')
    if not isinstance(compose.get('roles'), dict) or list(compose['roles'].values()).count('backend') != 1:
        raise ValueError('compose.roles must identify exactly one backend')
    if any(role not in ('backend', 'database', 'frontend', 'initializer', 'auxiliary') for role in compose['roles'].values()):
        raise ValueError('Unsupported service role')
    for relative in [compose.get('directory', '.'), *compose['files']]:
        inside(Path('/adapter-project'), relative)
    env_files = compose.get('env_files', [{'example': '.env.example', 'target': '.env'}])
    if not isinstance(env_files, list):
        raise ValueError('compose.env_files must be a list of example/target mappings')
    for mapping in env_files:
        if not isinstance(mapping, dict) or not mapping.get('example') or not mapping.get('target'):
            raise ValueError('Environment mappings require example and target')
        inside(Path('/adapter-project'), mapping['example'])
        inside(Path('/adapter-project'), mapping['target'])
    startup = cfg.get('mode') in ('startup', 'automatic')
    functional = not startup or (cfg.get('mode') == 'automatic' and ('login' in cfg or 'read' in cfg))
    if functional or 'readiness' in cfg:
        if not isinstance(cfg.get('port'), int) or not 1 <= cfg['port'] <= 65535:
            raise ValueError('port must be an integer between 1 and 65535')
    endpoints = ('readiness',) if 'readiness' in cfg else ()
    for name in ('readiness', 'login', 'read') if functional else endpoints:
        section = cfg.get(name, {})
        route = section.get('path', '')
        if not isinstance(route, str) or not route.startswith('/') or route.startswith('//') or '\n' in route:
            raise ValueError(f'{name}.path must be an HTTP path')
        status = section.get('status')
        if not isinstance(status, int) or not 200 <= status < 300:
            raise ValueError(f'{name}.status must be a successful HTTP status')
    readiness = cfg.get('readiness', {})
    if 'host' in readiness and readiness['host'] not in ('127.0.0.1', 'localhost'):
        raise ValueError('Readiness host must match a loopback name from the declared healthcheck')
    for assertion in readiness.get('assertions', []):
        if not isinstance(assertion, dict) or 'path' not in assertion or 'equals' not in assertion:
            raise ValueError('Readiness assertions require path and equals')
    if readiness.get('database_service') and compose['roles'].get(readiness['database_service']) != 'database':
        raise ValueError('readiness.database_service must identify a database role')
    if not functional:
        return cfg
    login = cfg['login']
    if login.get('mode', 'bearer') not in ('bearer', 'cookie'):
        raise UnsupportedSubmission('Only reviewed bearer-token and cookie authentication is supported')
    if not isinstance(login.get('users'), list) or not login['users'] or not all(isinstance(u, dict) for u in login['users']):
        raise ValueError('login.users must contain synthetic test account bodies')
    if login.get('mode', 'bearer') == 'bearer' and (not isinstance(login.get('token_path'), str) or not login['token_path']):
        raise ValueError('Bearer authentication requires login.token_path')
    if login.get('mode') == 'cookie':
        names = login.get('cookie_names')
        if not isinstance(names, list) or not names or not all(isinstance(name, str) and name for name in names):
            raise ValueError('Cookie authentication requires expected cookie_names')
    read = cfg['read']
    if not isinstance(read.get('expected_count'), int) or read['expected_count'] < 1:
        raise ValueError('read.expected_count must describe a nonempty known fixture')
    if (not isinstance(read.get('required_fields'), list) or not read['required_fields'] or
            not all(isinstance(field, str) and field for field in read['required_fields'])):
        raise ValueError('read.required_fields is required')
    if not isinstance(read.get('array_path', ''), str):
        raise ValueError('read.array_path must be a dotted JSON path')
    if read.get('marker_field') and (not isinstance(read['marker_field'], str) or not isinstance(read.get('marker_prefix', ''), str)):
        raise ValueError('Marker field and prefix must be strings')
    if not isinstance(read.get('expected_items', []), list) or not all(isinstance(item, dict) for item in read.get('expected_items', [])):
        raise ValueError('read.expected_items must be a list of field/value objects')
    if not cfg.get('scenario_id') or not read.get('fixture_description'):
        raise ValueError('scenario_id and read.fixture_description are required for interpretation')
    return cfg


def protocol_config(path=None, quick=False):
    protocol = dict(PROTOCOL)
    if path:
        overrides = json.loads(Path(path).read_text())
        if set(overrides) - protocol.keys():
            raise ValueError('Unknown protocol override')
        protocol.update(overrides)
    if quick:
        protocol.update(idle_seconds=3, warmup_seconds=3, stage_seconds=5,
                        repetitions=1, soak_seconds=10, recovery_seconds=3, drain_seconds=2)
    for key, value in protocol.items():
        if key not in ('rates', 'k6_image', 'backend_memory', 'database_memory', 'generator_memory'):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f'Invalid positive protocol parameter: {key}')
    if not isinstance(protocol['rates'], list) or not protocol['rates'] or any(isinstance(r, bool) or not isinstance(r, int) or r <= 0 for r in protocol['rates']):
        raise ValueError('rates must contain positive integer arrival rates')
    if len(set(protocol['rates'])) != len(protocol['rates']):
        raise ValueError('Duplicate arrival rates')
    if any(not isinstance(protocol[k], int) for k in ('repetitions', 'vus', 'stage_seconds', 'warmup_seconds', 'soak_seconds', 'drain_seconds')):
        raise ValueError('Repetitions, VUs and k6 phase durations must be integers')
    for name in ('backend_memory', 'database_memory', 'generator_memory'):
        if not isinstance(protocol[name], str) or not re.fullmatch(r'[1-9][0-9]*[bkmgBKMG]?', protocol[name]):
            raise ValueError(f'{name} must be a positive Docker byte/memory string, e.g. 1g')
    if not isinstance(protocol['k6_image'], str) or not protocol['k6_image'] or protocol['k6_image'].startswith('-'):
        raise ValueError('k6_image must name a Docker image')
    return protocol


def _private_env(path):
    return path.name.startswith('.env') and not path.name.endswith('.example')


def snapshot(source, destination, git_head=True):
    """Use tracked HEAD bytes for repositories; directories are explicitly non-clone pilots."""
    source, destination = Path(source).resolve(), Path(destination)
    if not source.is_dir():
        raise FileNotFoundError('Project source directory is missing')
    destination.mkdir(parents=True, exist_ok=False)
    probe = subprocess.run(['git', '-C', str(source), 'rev-parse', '--show-toplevel'], capture_output=True, text=True)
    commit = None
    dirty = None
    if probe.returncode == 0 and git_head:
        top = Path(probe.stdout.strip()).resolve()
        commit = subprocess.check_output(['git', '-C', str(top), 'rev-parse', 'HEAD'], text=True).strip()
        dirty = bool(subprocess.check_output(['git', '-C', str(top), 'status', '--porcelain'], text=True).strip())
        prefix = source.relative_to(top).as_posix()
        tree = commit if prefix == '.' else f'{commit}:{prefix}'
        entries = subprocess.check_output(['git', '-C', str(top), 'ls-tree', '-r', tree], text=True)
        if any(line.startswith('160000 ') for line in entries.splitlines()):
            raise UnsupportedSubmission('Git submodules need a separately reviewed snapshot')
        archive = subprocess.check_output(['git', '-C', str(top), 'archive', '--format=tar', tree])
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar:
                rel = Path(member.name)
                if _private_env(rel):
                    continue
                target = inside(destination, str(rel))
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    # Match the tracked files so unprivileged services can traverse directories in Docker.
                    target.chmod(member.mode & 0o777)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(member).read())
                    target.chmod(member.mode & 0o777)
                else:
                    raise UnsupportedSubmission('Symlinks, submodules and special files require manual review')
    else:
        excluded = {'.git', '.venv', 'node_modules', '__pycache__', 'dist', 'build', 'target', 'bin', 'obj'}
        def copy_tree(src, dst):
            for child in sorted(src.iterdir()):
                if child.name in excluded or _private_env(child):
                    continue
                if child.is_symlink():
                    raise UnsupportedSubmission('Symlink in directory submission requires review')
                target = dst / child.name
                if child.is_dir():
                    target.mkdir(); copy_tree(child, target)
                elif child.is_file():
                    shutil.copy2(child, target)
        copy_tree(source, destination)
    files = [(str(p.relative_to(destination)), hashlib.sha256(p.read_bytes()).hexdigest())
             for p in sorted(destination.rglob('*')) if p.is_file()]
    return {'commit': commit, 'source_dirty': dirty, 'snapshot_mode': 'git_head' if commit else 'directory',
            'source_hash': digest(files), 'files': len(files),
            'private_env_policy': 'Exclude private .env files; copy only reviewed .env.example files'}


def code_digest():
    files = [*HERE.glob('semester_*.py'), HERE / 'semester_load.js', HERE / 'core.py',
             HERE.parent / 'run_semester_analysis.py']
    return digest([(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(files)])
