"""Additional Compose restrictions for submissions executed by the cloud worker."""
from collections.abc import Mapping
import re

import yaml

from ..performance.semester_config import UnsupportedSubmission, inside

RESERVED_ENV = re.compile(r'^\s*(?:export\s+)?(?:COMPOSE_|DOCKER_|BUILDKIT_)[A-Za-z0-9_]*\s*=', re.M)
FILE_LIMIT = 512 * 1024


def local_file(work, directory, entry):
    path = entry.get('path') if isinstance(entry, Mapping) else entry
    if not isinstance(path, str) or '$' in path or path.startswith('/'):
        raise UnsupportedSubmission('Compose configuration requires literal local file paths.')
    try:
        return inside(work, (directory.resolve().relative_to(work.resolve()) / path).as_posix())
    except ValueError as error:
        raise UnsupportedSubmission('Compose configuration references a file outside the project.') from error


def check_env(path, paths=(), profile=None):
    if not path.exists():
        return
    if not path.is_file() or path.stat().st_size > FILE_LIMIT:
        raise UnsupportedSubmission('Compose environment file is too large or not a regular file.')
    content = path.read_text(errors='replace')
    if paths:
        # Explicit -p and -f arguments retain control. Only accept literal
        # declarations matching files already selected and checked by us.
        allowed = {'COMPOSE_PATH_SEPARATOR=:'}
        if all(item.parent == path.parent for item in paths):
            allowed.add('COMPOSE_FILE=' + ':'.join(item.name for item in paths))
        if profile and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', profile):
            allowed.add('COMPOSE_PROFILES=' + profile)
        content = '\n'.join(line for line in content.split('\n') if line not in allowed
                            and not re.fullmatch(r'COMPOSE_PROJECT_NAME=[a-z0-9][a-z0-9_-]*', line))
    if RESERVED_ENV.search(content):
        raise UnsupportedSubmission('Compose environment files must not override Docker or Compose settings.')


def check_compose(work, directory, paths, interpolation, profile=None):
    check_env(interpolation, paths, profile)
    for path in paths:
        if path.stat().st_size > FILE_LIMIT:
            raise UnsupportedSubmission('Compose file exceeds the pilot size limit.')
        try:
            documents = list(yaml.safe_load_all(path.read_text()))
        except (yaml.YAMLError, RecursionError) as error:
            raise UnsupportedSubmission('Compose YAML could not be checked for local use.') from error
        if len(documents) != 1 or not isinstance(documents[0], dict):
            raise UnsupportedSubmission('A single Compose mapping is required.')
        model = documents[0]
        if 'include' in model:
            raise UnsupportedSubmission('Compose include requires a separately reviewed launch.')
        for kind in ('configs', 'secrets'):
            definitions = model.get(kind) or {}
            if not isinstance(definitions, dict):
                raise UnsupportedSubmission('Compose configs and secrets must be local file mappings.')
            for definition in definitions.values():
                if (kind == 'configs' and isinstance(definition, dict) and set(definition) == {'content'}
                        and isinstance(definition['content'], str)):
                    continue
                if not isinstance(definition, dict) or not definition.get('file'):
                    raise UnsupportedSubmission('Compose configs and secrets require local files.')
                local_file(work, directory, definition['file'])
        services = model.get('services', {})
        if not isinstance(services, dict):
            raise UnsupportedSubmission('Compose services must be a mapping.')
        for service in services.values():
            if not isinstance(service, dict) or any(key in service for key in ('extends', 'label_file')):
                raise UnsupportedSubmission('Compose extends or label_file requires a separately reviewed launch.')
            env_files = service.get('env_file', [])
            for entry in env_files if isinstance(env_files, list) else [env_files]:
                env = local_file(work, directory, entry)
                if env != interpolation:
                    check_env(env)


def restrict_model(model):
    services = model['services']
    if len(services) > 12:
        raise UnsupportedSubmission('Cloud pilot supports at most 12 Compose services.')
    for service in services.values():
        if any(key in service for key in (
            'cgroup', 'cgroup_parent', 'runtime', 'security_opt', 'userns_mode', 'sysctls',
            'devices', 'device_cgroup_rules', 'env_file', 'label_file', 'volumes_from',
            'dns', 'dns_search', 'dns_opt', 'credential_spec', 'uts',
        )):
            raise UnsupportedSubmission('Compose service requests a host or runtime override.')
        build = service.get('build') or {}
        if any(key in build for key in (
            'secrets', 'cache_from', 'cache_to', 'extra_hosts', 'dockerfile_inline', 'privileged',
        )):
            raise UnsupportedSubmission('Compose build requires a separately reviewed build configuration.')
        service['pids_limit'] = 512
        service['logging'] = {'driver': 'local', 'options': {'max-size': '10m', 'max-file': '2'}}
