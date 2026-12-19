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
HTTP_CHECK = re.compile(r'http://(?P<host>127\.0\.0\.1|localhost):(?P<port>[0-9]{1,5})(?P<path>/[-a-zA-Z0-9_/.]+)(?=[\s\x27\x22;,]|$)')
TCP_HTTP_CHECK = re.compile(
    r'\bexec[ \t]+(?P<fd>[0-9]+)<>/dev/tcp/(?:127\.0\.0\.1|localhost)/(?P<port>[0-9]{1,5})'
    r'[ \t]*(?:\r?\n|;|&&(?:\r?\n)?)[ \t]*printf[ \t]+(?P<quote>[\x27\x22])(?:GET|HEAD) '
    r'(?P<path>/[-a-zA-Z0-9_/.]+) HTTP/1\.[01]\\r\\n'
    r'(?:(?!(?P=quote))[^\r\n])*(?P=quote)[ \t]*>&(?P=fd)(?=[\s;]|$)'
)


HEALTH_PATHS = {
    '/health/ready', '/api/health/ready', '/api/v1/health/ready', '/readyz', '/ready',
    '/health', '/health/', '/api/health', '/healthz', '/api/v1/zdravie', '/api/v1/health', '/api/healthz',
    '/actuator/health/readiness', '/api/actuator/health/readiness', '/actuator/health',
}


def database_candidates(roles, backend):
    databases = [name for name, role in roles.items() if role == 'database']
    dependencies = backend.get('depends_on') or []
    if len(databases) > 1 and isinstance(dependencies, (dict, list)):
        return [name for name in databases if name in dependencies]
    return databases


def dockerfile_health(source):
    """Use only the last stage's explicit check, never execute a Dockerfile here."""
    if b'<<' in source or re.search(rb'^\s*#\s*escape\s*=', source, re.I | re.M):
        return None
    check = None
    for line in re.sub(rb'\\\r?\n', b' ', source).decode(errors='replace').splitlines():
        if re.match(r'^\s*FROM\s', line, re.I):
            check = None
        elif re.match(r'^\s*HEALTHCHECK\s', line, re.I):
            check = {'test': line} if re.search(r'\bCMD\s', line, re.I) else {'disable': True}
    return check


def documented_readiness(service, source, directory, read_file):
    """Treat documentation as a hint only. The runner must confirm the response."""
    ports = set()
    entries = service.get('ports', [])
    if not isinstance(entries, list):
        return None
    for entry in entries:
        if isinstance(entry, dict) and entry.get('protocol', 'tcp') != 'tcp':
            continue
        target = entry.get('target') if isinstance(entry, dict) else str(entry).split(':')[-1]
        if re.fullmatch(r'[0-9]{1,5}(?:/tcp)?', str(target)):
            ports.add(int(str(target).split('/')[0]))
    if not ports and source:
        stage = re.split(rb'^\s*FROM\s+', source, flags=re.M | re.I)[-1]
        ports.update(int(value) for value in re.findall(rb'^\s*EXPOSE[ \t]+([0-9]{1,5})(?:/tcp)?[ \t]*$', stage, re.M | re.I))
    if len(ports) != 1 or not 1 <= (port := ports.pop()) <= 65535:
        return None
    try:
        text = read_file((directory / 'README.md').as_posix(), FILE_LIMIT).decode()
    except (ValueError, KeyError, FileNotFoundError):
        return None
    paths = {path for path in HEALTH_PATHS
             if re.search(r'(?<![a-zA-Z_/.-])' + re.escape(path) + r'(?![a-zA-Z0-9_/?#.-])', text)}
    specific = {path for path in paths if 'ready' in path or 'readiness' in path}
    candidates = specific or paths
    if len(candidates) == 1:
        return port, candidates.pop()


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


def local_launch(compose, discovery, read_file):
    """Distinguish a self-contained local stack from a ports-only override."""
    local = compose.with_suffix('.local' + compose.suffix)
    if local.as_posix() in discovery['compose_files']:
        try:
            services = yaml.safe_load(read_file(local.as_posix(), FILE_LIMIT))['services']
            if (isinstance(services, dict) and all(isinstance(s, dict) and (s.get('image') or s.get('build'))
                                                   for s in services.values())
                    and any(name in BACKENDS and service.get('build') for name, service in services.items())
                    and any(name in DATABASES for name in services)):
                return local
        except (ValueError, KeyError, TypeError, RecursionError, yaml.YAMLError):
            pass
    # Some repositories retain a stale .yml with ./backend as context even
    # though its Dockerfile copies backend/... from the repository root.
    alternate = compose.with_suffix('.yaml')
    if compose.suffix == '.yml' and alternate.as_posix() in discovery['compose_files']:
        try:
            defaults = yaml.safe_load(read_file(compose.as_posix(), FILE_LIMIT))['services']
            other = yaml.safe_load(read_file(alternate.as_posix(), FILE_LIMIT))['services']
            if (isinstance(other, dict) and defaults['backend']['build'] in ('backend', './backend')
                    and any(isinstance(service, dict) and isinstance(service.get('build'), dict)
                            and service['build'].get('context', '.') in ('.', './')
                            and service['build'].get('dockerfile') == 'backend/Dockerfile'
                            for service in other.values())):
                source = read_file((compose.parent / 'backend/Dockerfile').as_posix(), FILE_LIMIT)
                if re.search(rb'^COPY[ \t]+backend/[a-zA-Z0-9._-]+[ \t]', source, re.I | re.M):
                    return alternate
        except (ValueError, KeyError, TypeError, RecursionError, yaml.YAMLError):
            pass
    return compose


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
    compose = local_launch(compose, discovery, read_file)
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
    # A submitted local example may explicitly activate a single named
    # service. Do not enable wildcard or unrelated development profiles.
    example = (compose.parent / '.env.example').as_posix()
    if example in discovery['env_examples'] and len(defaults) < len(services):
        try:
            lines = read_file(example, FILE_LIMIT).decode().splitlines()
        except (ValueError, KeyError):
            lines = []
        for name, service in services.items():
            if (service.get('profiles') == [name] and f'COMPOSE_PROFILES={name}' in lines
                    and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', name)):
                selected = {key: value for key, value in services.items()
                            if isinstance(value.get('profiles'), list) and name in value['profiles']}
                cfg, issue = service_adapter(discovery, read_file, compose, defaults | selected)
                if cfg:
                    cfg['compose']['profile'] = name
                    return cfg, issue
    cfg, issue = service_adapter(discovery, read_file, compose, defaults)
    if cfg or issue:
        return cfg, issue
    for profile in ('backend', 'local-demo'):
        profiled = {name: service for name, service in services.items()
                    if isinstance(service.get('profiles'), list) and profile in service['profiles']}
        if any(name.lower() in BACKENDS for name in profiled):
            cfg, issue = service_adapter(discovery, read_file, compose, defaults | profiled)
            if cfg:
                cfg['compose']['profile'] = profile
            if cfg or issue:
                return cfg, issue
    return None, 'Z predvolených služieb sa nedá jednoznačne určiť backend.'


def service_adapter(discovery, read_file, compose, services):
    """Return (None, None) only when no backend candidate exists."""
    backend_builds = []
    dockerfiles = {}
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
        if (path.parent.name.lower() in BACKENDS
                or (name.lower().endswith(('_api', '-api')) and path.parent.name == name)
                or (name == 'web' and context == directory and any(key in DATABASES for key in services)
                    and service.get('env_file'))):
            backend_builds.append(name)
        filename = path.as_posix()
        label = f'«{name}»' if re.fullmatch(r'[A-Za-z0-9_.-]{1,60}', name) else 'v predvolenej konfigurácii'
        dockerfile = f'Dockerfile «{filename}»' if len(filename) <= 150 and filename.isprintable() else 'Dockerfile'
        try:
            source = read_file(filename, FILE_LIMIT)
        except (ValueError, KeyError):
            return None, f'Služba {label} odkazuje na chýbajúci alebo nečitateľný {dockerfile}.'
        dockerfiles[name] = source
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
    for name, service in services.items():
        image = str(service.get('image', '')).split('/')[-1].split(':')[0].split('@')[0]
        if roles[name] == 'auxiliary' and image in {'postgres', 'mysql', 'mariadb', 'pgvector', 'postgis'}:
            roles[name] = 'database'
    env_mappings = [{'example': path, 'target': path.removesuffix('.example')} for path in discovery['env_examples']
                    if PurePosixPath(path).name == '.env.example' and PurePosixPath(path).parent in {directory, *directory.parents}]
    cfg = {'schema_version': 1, 'mode': 'startup', 'compose': {
        'directory': directory.as_posix(), 'files': [compose.as_posix()], 'env_files': env_mappings, 'roles': roles,
    }}
    overlay = compose.with_suffix('.local' + compose.suffix)
    example = (directory / '.env.example').as_posix()
    if overlay.as_posix() in discovery['compose_files'] and example in discovery['env_examples']:
        try:
            env = read_file(example, FILE_LIMIT).decode().splitlines()
            if f'COMPOSE_FILE={compose.name}:{overlay.name}' in env:
                cfg['compose']['files'].append(overlay.as_posix())
        except (ValueError, KeyError):
            pass
    health = services[backend].get('healthcheck')
    if health is None and backend in dockerfiles:
        build = services[backend]['build']
        if not isinstance(build, dict) or not build.get('target'):
            health = dockerfile_health(dockerfiles[backend])
    if isinstance(health, dict) and not health.get('disable'):
        check = health.get('test')
        command = ' '.join(map(str, check)) if isinstance(check, list) else str(check)
        http_probes = list(HTTP_CHECK.finditer(command))
        endpoints = [match.group('port', 'path') for match in http_probes]
        endpoints.extend(match.group('port', 'path') for match in TCP_HTTP_CHECK.finditer(command))
        paths = {(int(port), path) for port, path in endpoints
                 if 1 <= int(port) <= 65535 and path in HEALTH_PATHS}
        if len(paths) == 1:
            port, path = paths.pop()
            cfg.update(port=port, readiness={'path': path, 'status': 200, 'assertions': []})
            hosts = {match['host'] for match in http_probes if int(match['port']) == port and match['path'] == path}
            if len(hosts) == 1:
                cfg['readiness']['host'] = hosts.pop()
    elif health is None:
        hint = documented_readiness(services[backend], dockerfiles.get(backend), directory, read_file)
        if hint:
            port, path = hint
            cfg.update(port=port, readiness={'path': path, 'status': 200, 'assertions': [], 'documented': True})
    if 'readiness' in cfg:
        databases = database_candidates(roles, services[backend])
        if len(databases) == 1:
            cfg['readiness']['database_service'] = databases[0]
    return cfg, None
