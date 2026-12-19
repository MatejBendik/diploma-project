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
GRADLE_JDK = re.compile(r'^FROM\s+(?:docker\.io/library/)?gradle:[^\s@]+-jdk[0-9]+(?=[@\s]|$)', re.I)
NODE_IMAGE = re.compile(r'^FROM\s+(?:docker\.io/library/)?node:[a-z0-9_.-]+(?=[@\s]|$)', re.I)
MAVEN_RUN = re.compile(r'^RUN[ \t]+(?P<mounts>(?:--mount=\S+[ \t]+)*)(?P<command>.*)', re.I)
WRAPPER_RUN = re.compile(r"^(?:sed[ \t]+-i[ \t]+'s/\\r\$//'[ \t]+mvnw[ \t]*&&[ \t]*)?"
                         r"(?:chmod[ \t]+\+x[ \t]+(?:\./)?mvnw[ \t]*&&[ \t]*)?\./mvnw(?=[ \t\n]|$)")
GLOBAL_SETTINGS = re.compile(r'(?<!\S)(?:-gs|--global-settings)(?=[\s=]|$)')
NODE_TOOLS = re.compile(r'(?<![\w.-])(?:pnpm|corepack)(?=[\s;&]|$)', re.I)
NODE_PROXY = re.compile(r'^\s*(?:ARG|ENV)\s+NODE_USE_ENV_PROXY(?:\s|=|$)', re.I | re.M)
TURBO_BUILD = re.compile(r'(?<![\w.-])turbo[ \t]+run[ \t]+build(?=[\s;&]|$)')
PROXY_VARIABLES = ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy')


GRADLE_CACHE = Path('/opt/mais-gradle')
GRADLE_CONTEXT = 'mais-runner-gradle'
GRADLE_RUN = re.compile(r'(?:^|&&[ \t]*)(?:sh[ \t]+)?\./gradlew(?=[ \t\n]|$)')
GRADLE_URL = re.compile(
    rb'^distributionUrl=https\\?://(?:services|downloads)\.gradle\.org/distributions/'
    rb'(gradle-[0-9]+(?:\.[0-9]+){1,2}-(?:bin|all)\.zip)(?=\r?$)', re.M)
JAVA_MOUNT = f'--mount=type=bind,from={CONTEXT},source=java-proxy,target=/run/mais-java-proxy'
JAVA_PREFIX = 'export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} $(cat /run/mais-java-proxy)" && '


def cached_gradle(context):
    """Match only the submitted version and retain any wrapper checksum."""
    props = context.resolve() / 'gradle/wrapper/gradle-wrapper.properties'
    if props.resolve() != props.absolute() or not props.is_file() or props.stat().st_size > FILE_LIMIT:
        return None
    original = props.read_bytes()
    matches = GRADLE_URL.findall(original)
    if len(matches) != 1:
        return None
    archive = matches[0].decode('ascii')
    if not (GRADLE_CACHE / archive).is_file():
        return None
    return archive, props, (original, GRADLE_URL.sub(rb'distributionUrl=file:///run/\1', original), False)


def instructions(source):
    pending = []
    for line in source.splitlines(keepends=True):
        pending.append(line)
        if not line.rstrip().endswith('\\'):
            yield ''.join(pending)
            pending.clear()
    if pending:
        yield ''.join(pending)


def runtime_pnpm(source, manifest):
    # A fresh runtime stage inherits the shims but not the cache of a sibling build stage.
    if not manifest.is_file() or manifest.stat().st_size > FILE_LIMIT:
        return None
    try:
        package = json.loads(manifest.read_bytes())
    except (ValueError, RecursionError):
        return None
    pin = package.get('packageManager') if isinstance(package, dict) else None
    if not isinstance(pin, str) or not re.fullmatch(r'pnpm@[0-9]+\.[0-9]+\.[0-9]+(?:\+sha(?:224|256|384|512)\.[a-f0-9]+)?', pin):
        return None
    enabled = set()
    stage = None
    use_corepack = False
    for block in instructions(source):
        line = block.strip()
        if re.match(r'^FROM\s', line, re.I):
            match = re.fullmatch(r'FROM\s+(\S+)(?:\s+AS\s+(\S+))?', line, re.I)
            stage = match[2] if match else None
            use_corepack = bool(match and match[1] in enabled)
        elif re.fullmatch(r'RUN\s+corepack\s+enable', line, re.I):
            use_corepack = True
        if stage and use_corepack:
            enabled.add(stage)
    return pin if use_corepack else None


def proxy_dockerfile(source, manifest=None, gradle_archive=None):
    # Heredoc contents may contain lines that look like Dockerfile instructions.
    if GRADLE_CONTEXT in source.lower() or CONTEXT in source.lower() or '<<' in source or re.search(r'^\s*#\s*escape\s*=\s*`', source, re.I | re.M):
        return source, False
    result = []
    maven_stage = jdk_stage = gradle_stage = node_stage = java_changed = False
    enable_node = not NODE_PROXY.search(source) and bool(NODE_TOOLS.search(source))
    for block in instructions(source):
        instruction = block.lstrip()
        if re.match(r'^FROM\s', instruction, re.I):
            gradle_stage = bool(GRADLE_JDK.match(instruction))
            node_stage = bool(NODE_IMAGE.match(instruction))
            maven_stage = bool(MAVEN_IMAGE.match(instruction))
            jdk_stage = bool(TEMURIN_JDK.match(instruction))
            result.append(block)
            if enable_node and block.endswith('\n') and not block.rstrip().endswith('\\'):
                result.append('ARG NODE_USE_ENV_PROXY=1\n')
            continue
        # Official Node images already ship matching headers. Use them for
        # native addons when prebuilt binaries are unavailable behind Squid.
        if (node_stage and 'npm_config_nodedir' not in source and 'node-gyp' not in source
                and re.match(r'^RUN[ \t]+npm[ \t]+install[ \t]+--prefix[ \t]+[\w.-]+[ \t]', instruction)):
            block = re.sub(r'^(\s*RUN[ \t]+)', r'\1npm_config_nodedir=/usr/local ', block, count=1, flags=re.I)
        run = MAVEN_RUN.match(instruction)
        if run and not GLOBAL_SETTINGS.search(instruction):
            command = run['command']
            shell = instruction[run.start('command'):].replace('\\\n', ' ').lstrip()
            wrapper = WRAPPER_RUN.match(command) if maven_stage or jdk_stage else None
            direct = re.match(r'^mvn(?=[ \t]|$)', command) if maven_stage else None
            gradle_wrapper = (jdk_stage or gradle_stage) and GRADLE_RUN.search(shell)
            if gradle_wrapper or (gradle_stage and re.match(r'^gradle[ \t]', shell)):
                mount = JAVA_MOUNT
                if gradle_wrapper and gradle_archive:
                    mount += f' --mount=type=bind,from={GRADLE_CONTEXT},source={gradle_archive},target=/run/{gradle_archive}'
                start = len(block) - len(instruction)
                insert = start + run.start('mounts')
                command_start = start + run.start('command')
                block = f'{block[:insert]}{mount} {block[insert:command_start]}{JAVA_PREFIX}{block[command_start:]}'
                java_changed = True
            elif match := wrapper or direct:
                mount = f'--mount=type=bind,from={CONTEXT},source=settings.xml,target={SETTINGS}'
                start = len(block) - len(instruction)
                end = start + run.start('command') + match.end()
                insert = start + run.start('mounts')
                prefix = ''
                if wrapper:
                    # mvnw may use Java to fetch Maven before Maven can read settings.xml.
                    mount += ' ' + JAVA_MOUNT
                    prefix = JAVA_PREFIX
                command_start = start + run.start('command')
                block = (f'{block[:insert]}{mount} {block[insert:command_start]}{prefix}'
                         f'{block[command_start:end]} --global-settings {SETTINGS}{block[end:]}')
                java_changed = True
        result.append(block)
    if manifest and 'corepack enable' in source and (pin := runtime_pnpm(source, manifest)):
        # Newer pnpm launchers also fetch a platform binary on the first invocation.
        result.append(f'\nRUN corepack prepare {pin} && corepack {pin} --version\n')
        if re.search(r'^RUN .*\b(?:prisma generate|db:generate)\b', source, re.M):
            # The runtime may use a different OpenSSL ABI than the build stage.
            # Resolve the installed Prisma CLI's engine there, without touching a DB.
            result.append('RUN for cli in ./node_modules/prisma/build/index.js '
                          './node_modules/.pnpm/prisma@*/node_modules/prisma/build/index.js; do '
                          'if [ -f "$cli" ]; then node "$cli" version || exit 1; fi; done\n')
    return ''.join(result), java_changed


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
    java_builds = []
    cached_builds = set()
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
            cached = cached_gradle(build_context) if './gradlew' in source else None
            updated, needs_settings = proxy_dockerfile(source, build_context / 'package.json', cached[0] if cached else None)
            if cached and f'from={GRADLE_CONTEXT},' in updated and updated != source:
                changes[cached[1]] = cached[2]
                cached_builds.add(dockerfile)
            if updated != source:
                changes[dockerfile] = original, updated.encode('utf-8'), needs_settings
            turbo_config = build_context / 'turbo.json'
            if turbo_config not in changes and TURBO_BUILD.search(source):
                if turbo_change := turbo_proxy_config(turbo_config):
                    changes[turbo_config] = turbo_change
        if dockerfile in changes and changes[dockerfile][2]:
            java_builds.append((build, dockerfile in cached_builds))
    if not changes:
        yield None
        return

    with ExitStack() as stack:
        for path, (original, updated, _) in changes.items():
            stack.callback(path.write_bytes, original)
            path.write_bytes(updated)
        if not java_builds:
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
        # The temporary parent is private. These credential-free files
        # must also be readable by the Gradle image's unprivileged user.
        for filename in ('settings.xml', 'java-proxy'):
            (context / filename).chmod(0o644)
        for build, use_cache in java_builds:
            build['additional_contexts'] = {CONTEXT: str(context)}
            if use_cache:
                build['additional_contexts'][GRADLE_CONTEXT] = str(GRADLE_CACHE)
        config = temporary / 'compose.json'
        atomic_json(config, build_model)
        yield config
