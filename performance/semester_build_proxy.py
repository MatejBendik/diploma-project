"""Apply package-manager proxy configuration to a disposable Docker build only."""
from contextlib import ExitStack, contextmanager
from copy import deepcopy
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from xml.etree import ElementTree

from ..cloud.compose_policy import FILE_LIMIT
from .core import atomic_json

CONTEXT = 'mais-runner-maven-proxy'
SETTINGS = '/run/mais-maven-settings.xml'
MAVEN_IMAGE = re.compile(r'^FROM\s+(?:--platform=\S+\s+)?(?:(?:docker\.io/)?library/|docker\.io/)?'
                         r'maven(?=[:@\s]|$)', re.I)
TEMURIN_JDK = re.compile(r'^FROM\s+(?:--platform=\S+\s+)?(?:(?:docker\.io/)?library/|docker\.io/)?'
                         r'eclipse-temurin:[^\s@]+-jdk(?:-[^\s@]+)?(?=[@\s]|$)', re.I)
MAVEN_RUN = re.compile(r'^RUN[ \t]+(?P<mounts>(?:--mount=\S+[ \t]+)*)(?P<command>.*)', re.I)
WRAPPER_RUN = re.compile(r'^(?:chmod[ \t]+\+x[ \t]+(?:\./)?mvnw[ \t]*&&[ \t]*)?\./mvnw(?=[ \t\n]|$)')
GLOBAL_SETTINGS = re.compile(r'(?<!\S)(?:-gs|--global-settings)(?=[\s=]|$)')
NODE_TOOLS = re.compile(r'(?<![\w.-])(?:pnpm|corepack)(?=[\s;&]|$)', re.I)
NODE_PROXY = re.compile(r'^\s*(?:ARG|ENV)\s+NODE_USE_ENV_PROXY(?:\s|=|$)', re.I | re.M)
TURBO_BUILD = re.compile(r'(?<![\w.-])turbo[ \t]+run[ \t]+build(?=[\s;&]|$)')
PROXY_VARIABLES = ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy')


def instructions(source):
    pending = []
    for line in source.splitlines(keepends=True):
        pending.append(line)
        if not line.rstrip().endswith('\\'):
            yield ''.join(pending)
            pending.clear()
    if pending:
        yield ''.join(pending)


def proxy_dockerfile(source):
    # Heredoc contents may contain lines that look like Dockerfile instructions.
    if CONTEXT in source.lower() or '<<' in source or re.search(r'^\s*#\s*escape\s*=\s*`', source, re.I | re.M):
        return source, False
    result = []
    maven_stage = jdk_stage = maven_changed = False
    enable_node = not NODE_PROXY.search(source) and bool(NODE_TOOLS.search(source))
    for block in instructions(source):
        instruction = block.lstrip()
        if re.match(r'^FROM\s', instruction, re.I):
            maven_stage = bool(MAVEN_IMAGE.match(instruction))
            jdk_stage = bool(TEMURIN_JDK.match(instruction))
            result.append(block)
            if enable_node and block.endswith('\n') and not block.rstrip().endswith('\\'):
                result.append('ARG NODE_USE_ENV_PROXY=1\n')
            continue
        run = MAVEN_RUN.match(instruction)
        if run and not GLOBAL_SETTINGS.search(instruction):
            command = run['command']
            wrapper = WRAPPER_RUN.match(command) if maven_stage or jdk_stage else None
            direct = re.match(r'^mvn(?=[ \t]|$)', command) if maven_stage else None
            if match := wrapper or direct:
                mount = f'--mount=type=bind,from={CONTEXT},source=settings.xml,target={SETTINGS}'
                start = len(block) - len(instruction)
                end = start + run.start('command') + match.end()
                insert = start + run.start('mounts')
                prefix = ''
                if wrapper:
                    # mvnw may use Java to fetch Maven before Maven can read settings.xml.
                    mount += f' --mount=type=bind,from={CONTEXT},source=java-proxy,target=/run/mais-java-proxy'
                    prefix = 'export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} $(cat /run/mais-java-proxy)" && '
                command_start = start + run.start('command')
                block = (f'{block[:insert]}{mount} {block[insert:command_start]}{prefix}'
                         f'{block[command_start:end]} --global-settings {SETTINGS}{block[end:]}')
                maven_changed = True
        result.append(block)
    return ''.join(result), maven_changed


def turbo_proxy_config(path):
    if not path.is_file() or path.stat().st_size > FILE_LIMIT:
        return None
    original = path.read_bytes()
    try:
        config = json.loads(original)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(config, dict):
        return None
    existing = config.get('globalPassThroughEnv', [])
    if not isinstance(existing, list) or not all(isinstance(item, str) for item in existing):
        return None
    variables = [*existing, *(key for key in (*PROXY_VARIABLES, 'NODE_USE_ENV_PROXY') if key not in existing)]
    if variables == existing:
        return None
    config['globalPassThroughEnv'] = variables
    return original, (json.dumps(config, ensure_ascii=False, indent=2) + '\n').encode('utf-8'), False


@contextmanager
def build_proxy_config(model, run_dir, proxy):
    if not proxy:
        yield None
        return

    build_model = deepcopy(model)
    changes = {}
    maven_builds = []
    for service in build_model['services'].values():
        build = service.get('build')
        if not build:
            continue
        build_context = Path(build['context'])
        dockerfile = (build_context / build.get('dockerfile', 'Dockerfile')).resolve()
        if dockerfile not in changes:
            if not dockerfile.is_file() or dockerfile.stat().st_size > FILE_LIMIT:
                continue
            original = dockerfile.read_bytes()
            try:
                source = original.decode('utf-8')
            except UnicodeDecodeError:
                continue
            updated, needs_settings = proxy_dockerfile(source)
            if updated != source:
                changes[dockerfile] = original, updated.encode('utf-8'), needs_settings
            turbo_config = build_context / 'turbo.json'
            if turbo_config not in changes and TURBO_BUILD.search(source):
                if turbo_change := turbo_proxy_config(turbo_config):
                    changes[turbo_config] = turbo_change
        if dockerfile in changes and changes[dockerfile][2]:
            maven_builds.append(build)
    if not changes:
        yield None
        return

    with ExitStack() as stack:
        for path, (original, updated, _) in changes.items():
            stack.callback(path.write_bytes, original)
            path.write_bytes(updated)
        if not maven_builds:
            yield None
            return
        address = urlsplit(proxy)
        temporary = Path(stack.enter_context(TemporaryDirectory(prefix='maven-proxy-', dir=run_dir)))
        context = temporary / 'context'
        context.mkdir()
        settings = ElementTree.Element('settings')
        entry = ElementTree.SubElement(ElementTree.SubElement(settings, 'proxies'), 'proxy')
        for key, value in {'id': CONTEXT, 'active': 'true', 'protocol': 'http',
                           'host': address.hostname, 'port': str(address.port or 80)}.items():
            ElementTree.SubElement(entry, key).text = value
        ElementTree.ElementTree(settings).write(context / 'settings.xml', encoding='utf-8')
        (context / 'java-proxy').write_text(' '.join(
            f'-D{scheme}.proxyHost={address.hostname} -D{scheme}.proxyPort={address.port or 80}'
            for scheme in ('http', 'https')
        ))
        for build in maven_builds:
            build['additional_contexts'] = {CONTEXT: str(context)}
        config = temporary / 'compose.json'
        atomic_json(config, build_model)
        yield config
