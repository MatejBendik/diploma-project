"""Discover a conservative Compose launch from submitted files without executing them."""
from pathlib import PurePosixPath
import json
import re

import yaml

from .compose_policy import FILE_LIMIT

BASE_NAMES = ('compose.yaml', 'compose.yml', 'docker-compose.yml', 'docker-compose.yaml')
BACKENDS = {'backend', 'api', 'server', 'app', 'mais'}
DATABASES = {'db', 'database', 'postgres', 'postgresql', 'mysql', 'mariadb'}
FRONTENDS = {'frontend', 'web', 'ui'}
HTTP_CHECK = re.compile(r'https?://(?P<host>127\.0\.0\.1|localhost):(?P<port>[0-9]{1,5})(?P<path>/[-a-zA-Z0-9_/.]+)(?=[\s\x27\x22;,]|$)')
TCP_HTTP_CHECK = re.compile(
    r'\bexec[ \t]+(?P<fd>[0-9]+)<>/dev/tcp/(?:127\.0\.0\.1|localhost)/(?P<port>[0-9]{1,5})'
    r'[ \t]*(?:\r?\n|;|&&(?:\r?\n)?)[ \t]*printf[ \t]+(?P<quote>[\x27\x22])(?:GET|HEAD) '
    r'(?P<path>/[-a-zA-Z0-9_/.]+) HTTP/1\.[01]\\r\\n'
    r'(?:(?!(?P=quote))[^\r\n])*(?P=quote)[ \t]*>&(?P=fd)(?=[\s;]|$)'
)


def add_reviewed_contract(adapter, registry, project_path, commit):
    """Apply operator-reviewed checks only to the exact submitted revision."""
    data = json.loads(registry.read_bytes())
    entry = data.get(project_path) if isinstance(data, dict) else None
    if not isinstance(entry, dict) or entry.get('commit') != commit or not adapter.get('readiness'):
        return
    fields = ('scenario_id', 'login', 'read')
    if any(field not in entry for field in fields):
        raise ValueError('Overený testovací kontrakt nemá všetky povinné polia.')
    adapter.update({field: entry[field] for field in fields})


def local_path(directory, value):
    if not isinstance(value, str) or '$' in value:
        return None
    result = directory / value
    if result.is_absolute() or '..' in result.parts:
        return None
    return result


def startup_adapter(discovery, read_file):
    candidates = [PurePosixPath(name) for name in discovery['compose_files']
                  if PurePosixPath(name).name in BASE_NAMES]
    if not candidates:
        return None, 'Chýba hlavný Compose súbor pre lokálne spustenie.'
    depth = min(len(path.parts) for path in candidates)
    candidates = [path for path in candidates if len(path.parts) == depth]
    if len({path.parent for path in candidates}) != 1:
        return None, 'Projekt má viac hlavných Compose súborov. Vyber konfiguráciu.'
    compose = min(candidates, key=lambda path: BASE_NAMES.index(path.name))
    try:
        model = yaml.safe_load(read_file(compose.as_posix(), FILE_LIMIT))
        services = model.get('services') if isinstance(model, dict) else None
        if (not isinstance(services, dict) or not services or
                any(not isinstance(name, str) or not isinstance(service, dict) for name, service in services.items())):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError, yaml.YAMLError):
        return None, 'Hlavný Compose súbor sa nepodarilo spracovať.'
    if 'include' in model:
        return None, 'Compose používa include, ktorý vyžaduje samostatné posúdenie.'
    defaults = {name: service for name, service in services.items() if not service.get('profiles')}
    cfg, issue = service_adapter(discovery, read_file, compose, defaults)
    if cfg or issue:
        return cfg, issue
    # Only opt into the literal backend profile, never wildcard or development profiles.
    profiled = {name: service for name, service in services.items()
                if isinstance(service.get('profiles'), list) and 'backend' in service['profiles']}
    if any(name.lower() in BACKENDS for name in profiled):
        cfg, issue = service_adapter(discovery, read_file, compose, defaults | profiled)
        if cfg:
            cfg['compose']['profile'] = 'backend'
        if cfg or issue:
            return cfg, issue
    return None, 'Z predvolených služieb sa nedá jednoznačne určiť backend.'


def service_adapter(discovery, read_file, compose, services):
    """Return (None, None) only when no backend candidate exists."""
    backend_builds = []
    directory = compose.parent
    for name, service in services.items():
        build = service.get('build')
        if not build:
            continue
        context, dockerfile = (build, 'Dockerfile') if isinstance(build, str) else (
            (build.get('context', '.'), build.get('dockerfile', 'Dockerfile')) if isinstance(build, dict) else (None, None)
        )
        context = local_path(directory, context)
        path = local_path(context, dockerfile) if context is not None else None
        if path is None:
            return None, 'Compose odkazuje na nejednoznačný alebo nelokálny Docker build.'
        if path.parent.name.lower() in BACKENDS:
            backend_builds.append(name)
        filename = path.as_posix()
        label = f'«{name}»' if re.fullmatch(r'[A-Za-z0-9_.-]{1,60}', name) else 'v predvolenej konfigurácii'
        dockerfile = f'Dockerfile «{filename}»' if len(filename) <= 150 and filename.isprintable() else 'Dockerfile'
        try:
            source = read_file(filename, FILE_LIMIT)
        except (ValueError, KeyError):
            return None, f'Služba {label} odkazuje na chýbajúci alebo nečitateľný {dockerfile}.'
        if not re.search(rb'^\s*FROM\s', source, re.I | re.M):
            return None, f'Služba {label} má neúplný {dockerfile} bez inštrukcie FROM.'
    initializers = {
        dependency for service in services.values() if isinstance(service.get('depends_on'), dict)
        for dependency, spec in service['depends_on'].items()
        if isinstance(spec, dict) and spec.get('condition') == 'service_completed_successfully'
    }
    backend = [name for name in services if name not in initializers and name.lower() in BACKENDS]
    if not backend:
        backend = [name for name in backend_builds if name not in initializers]
    if not backend:
        return None, None
    if len(backend) != 1:
        return None, 'Z predvolených služieb sa nedá jednoznačne určiť backend.'
    backend = backend[0]
    roles = {name: 'initializer' if name in initializers else 'database' if name.lower() in DATABASES
             else 'frontend' if name.lower() in FRONTENDS else 'auxiliary' for name in services}
    roles[backend] = 'backend'
    env_mappings = [{'example': path, 'target': path.removesuffix('.example')} for path in discovery['env_examples']
                    if PurePosixPath(path).name == '.env.example' and PurePosixPath(path).parent in {directory, *directory.parents}]
    cfg = {'schema_version': 1, 'mode': 'startup', 'compose': {
        'directory': directory.as_posix(), 'files': [compose.as_posix()], 'env_files': env_mappings, 'roles': roles,
    }}
    health = services[backend].get('healthcheck')
    if isinstance(health, dict) and not health.get('disable'):
        check = health.get('test')
        command = ' '.join(map(str, check)) if isinstance(check, list) else str(check)
        http_probes = list(HTTP_CHECK.finditer(command))
        endpoints = [match.group('port', 'path') for match in http_probes]
        endpoints.extend(match.group('port', 'path') for match in TCP_HTTP_CHECK.finditer(command))
        paths = {(int(port), path) for port, path in endpoints
                 if 1 <= int(port) <= 65535 and path in {'/health/ready', '/api/health/ready', '/readyz', '/health', '/health/'}}
        if len(paths) == 1:
            port, path = paths.pop()
            cfg.update(port=port, readiness={'path': path, 'status': 200, 'assertions': []})
            hosts = {match['host'] for match in http_probes if int(match['port']) == port and match['path'] == path}
            if len(hosts) == 1:
                cfg['readiness']['host'] = hosts.pop()
            databases = [name for name, role in roles.items() if role == 'database']
            if len(databases) == 1:
                cfg['readiness']['database_service'] = databases[0]
    return cfg, None
