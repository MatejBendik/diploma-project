"""Mount Maven proxy settings for supported Docker build instructions."""
from contextlib import ExitStack, contextmanager
from copy import deepcopy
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
MAVEN_RUN = re.compile(r'^(?P<instruction>RUN[ \t]+)mvn(?=[ \t]|$)', re.I)
GLOBAL_SETTINGS = re.compile(r'(?<!\S)(?:-gs|--global-settings)(?=[\s=]|$)')


def proxy_dockerfile(source):
    # Leave Dockerfiles with a custom escape character or heredocs to their own configuration.
    if CONTEXT in source.lower() or '<<' in source or re.search(r'^\s*#\s*escape\s*=\s*`', source, re.I | re.M):
        return source
    result = []
    maven_stage = continued = False
    for line in source.splitlines(keepends=True):
        instruction = line.lstrip()
        continues = instruction.rstrip().endswith('\\')
        if not continued and re.match(r'^FROM\s', instruction, re.I):
            maven_stage = bool(MAVEN_IMAGE.match(instruction))
        if maven_stage and not continued and not continues and not GLOBAL_SETTINGS.search(instruction):
            match = MAVEN_RUN.match(instruction)
            if match:
                indent = line[:len(line) - len(instruction)]
                mount = f'--mount=type=bind,from={CONTEXT},source=settings.xml,target={SETTINGS}'
                line = f'{indent}{match["instruction"]}{mount} mvn --global-settings {SETTINGS}{instruction[match.end():]}'
        result.append(line)
        continued = continues
    return ''.join(result)


@contextmanager
def maven_build_config(model, run_dir, proxy):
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
        dockerfile = (Path(build['context']) / build.get('dockerfile', 'Dockerfile')).resolve()
        if dockerfile not in changes:
            if not dockerfile.is_file() or dockerfile.stat().st_size > FILE_LIMIT:
                continue
            original = dockerfile.read_bytes()
            try:
                source = original.decode('utf-8')
            except UnicodeDecodeError:
                continue
            updated = proxy_dockerfile(source)
            if updated != source:
                changes[dockerfile] = original, updated.encode('utf-8')
        if dockerfile in changes:
            maven_builds.append(build)
    if not changes:
        yield None
        return

    address = urlsplit(proxy)
    with ExitStack() as stack:
        temporary = Path(stack.enter_context(TemporaryDirectory(prefix='maven-proxy-', dir=run_dir)))
        context = temporary / 'context'
        context.mkdir()
        settings = ElementTree.Element('settings')
        entry = ElementTree.SubElement(ElementTree.SubElement(settings, 'proxies'), 'proxy')
        for key, value in {'id': CONTEXT, 'active': 'true', 'protocol': 'http',
                           'host': address.hostname, 'port': str(address.port or 80)}.items():
            ElementTree.SubElement(entry, key).text = value
        ElementTree.ElementTree(settings).write(context / 'settings.xml', encoding='utf-8')
        for build in maven_builds:
            build['additional_contexts'] = {CONTEXT: str(context)}
        config = temporary / 'compose.json'
        atomic_json(config, build_model)
        for dockerfile, (original, updated) in changes.items():
            stack.callback(dockerfile.write_bytes, original)
            dockerfile.write_bytes(updated)
        yield config
