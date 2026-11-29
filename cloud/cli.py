"""Priprav a spusti dynamickú analýzu MAiS z terminálu."""
import argparse
from datetime import datetime, timezone
from getpass import getpass
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from uuid import uuid4

from ..paths import OUTPUT_ROOT, PROJECT_ROOT
from ..performance.core import DockerAPI, atomic_json
from ..performance.semester_config import load_adapter
from .config import build_proxy_available, rootless_with_limits
from .contracts import project_url, validate_discovered_files
from .git_source import checkout_bundle, git, git_environment, head_commit, prepare_bundle

EXAMPLE = PROJECT_ROOT / 'examples/semester/adapter.example.json'
FIXTURE = PROJECT_ROOT / 'tests/fixtures/semester'
PROFILES = ('functional', 'full')


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('url', nargs='?', help='HTTPS odkaz na koreň GitLab projektu')
    source.add_argument('--fixture', action='store_true', help='použi vstavaný vzorový projekt')
    source.add_argument('--resume', type=Path, metavar='PRIEČINOK', help='pokračuj z pripraveného priečinka')
    parser.add_argument('--git-host', default=os.getenv('CLOUD_GIT_HOST'), help='povolený GitLab hostiteľ')
    parser.add_argument('--git-group', default=os.getenv('CLOUD_GIT_GROUP', ''), help='voliteľná povolená skupina')
    parser.add_argument('--git-user', default=os.getenv('CLOUD_GIT_USER'), help='používateľ GitLab tokenu')
    parser.add_argument('--git-token-file', type=Path, default=os.getenv('CLOUD_GIT_TOKEN_FILE'),
                        help='súkromný súbor s GitLab tokenom na čítanie')
    parser.add_argument('--adapter', type=Path, help='už pripravený JSON adaptér')
    parser.add_argument('--profile', choices=PROFILES, help='funkčné overenie alebo plná záťažová analýza')
    parser.add_argument('--quick', action='store_true', help='skrátený technický beh, iba pre vzorový projekt')
    parser.add_argument('--prepare', action='store_true', help='priprav zdroj a adaptér bez spustenia Dockeru')
    parser.add_argument('--output', type=Path, default=OUTPUT_ROOT / 'semester_cli', help='koreň priečinkov behov')
    args = parser.parse_args(argv)
    if args.resume and (args.prepare or args.adapter):
        parser.error('--resume sa používa s adaptérom uloženým v pripravenom priečinku')
    if args.quick and not (args.fixture or args.resume):
        parser.error('--quick je dostupné iba pre vzorový projekt')
    return args


def credentials(args, interactive):
    username = args.git_user
    if not username and interactive:
        username = input('Používateľ GitLab tokenu (Enter pre verejný projekt): ').strip()
    if args.git_token_file:
        return {'username': username, 'secret': args.git_token_file.expanduser().read_text().strip()}
    if not username:
        return {}
    if not interactive:
        raise ValueError('Pri spustení mimo terminálu použi --git-token-file.')
    return {'username': username, 'secret': getpass('GitLab token na čítanie: ').strip()}


def draft_adapter(discovery):
    adapter = json.loads(EXAMPLE.read_text())
    first = Path(discovery['compose_files'][0])
    env_example = (first.parent / '.env.example').as_posix()
    adapter['compose'].update(
        files=[first.as_posix()], directory=first.parent.as_posix(),
        env_files=([{'example': env_example, 'target': str(Path(env_example).with_name('.env'))}]
                   if env_example in discovery['env_examples'] else []),
    )
    adapter['readiness'] = {'path': '/health/ready', 'status': 200, 'assertions': []}
    adapter['login']['users'] = []
    adapter['read'].update(expected_count=0, expected_items=[], fixture_description='')
    for field in ('marker_field', 'marker_prefix'):
        adapter['read'].pop(field, None)
    adapter.pop('rate_limit_notes', None)
    return adapter


def read_adapter(path, discovery):
    try:
        adapter = load_adapter(path)
        validate_discovered_files(adapter, discovery)
    except (ValueError, KeyError, AttributeError, TypeError) as error:
        raise ValueError(f'Skontroluj adaptér {path}. {error}') from error
    return adapter


def prepare(args, interactive):
    access = {}
    if args.fixture:
        url, project = 'fixture:mais-demo', 'mais-demo'
    else:
        raw = args.url or (input('HTTPS odkaz na GitLab projekt: ').strip() if interactive else '')
        host = args.git_host or (input('Povolený hostiteľ školského GitLabu: ').strip() if interactive else '')
        if not host:
            raise ValueError('Nastav CLOUD_GIT_HOST alebo použi --git-host.')
        url, project = project_url(raw, host.lower(), args.git_group.strip('/'))
        access = credentials(args, interactive)
    adapter_path = args.adapter.expanduser().resolve(strict=True) if args.adapter else None
    output = args.output.expanduser().resolve()
    output.mkdir(parents=True, mode=0o700, exist_ok=True)
    print(f'Pripravujem {project}…', flush=True)
    with TemporaryDirectory(prefix='.git-', dir=output) as scratch:
        try:
            commit, discovery, bundle = prepare_bundle(
                Path(scratch), url, FIXTURE if args.fixture else None, **access
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise ValueError('GitLab zdroj sa nepodarilo pripraviť. Over odkaz, prístup k TUKE sieti a token.') from error
        finally:
            access.clear()
        if adapter_path:
            adapter = read_adapter(adapter_path, discovery)
        elif args.fixture:
            adapter = json.loads(EXAMPLE.read_text())
        else:
            adapter = draft_adapter(discovery)
        prefix = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-')
        run = Path(mkdtemp(prefix=prefix, dir=output))
        checkout_bundle(bundle, run / 'source', commit)
    info = {
        'commit': commit, 'project': project, 'url': url, 'fixture': args.fixture,
        'project_id': 'mais-demo' if args.fixture else uuid4().hex,
        'discovery': discovery, 'profile': args.profile, 'quick': args.quick,
    }
    adapter_file = run / 'adapter.json'
    atomic_json(adapter_file, adapter)
    atomic_json(run / 'preparation.json', info)
    atomic_json(run / 'manifest.json', {
        'schema_version': 1, 'cohort': 'MAiS CLI',
        'projects': [{
            'project_id': info['project_id'], 'source': 'source', 'adapter': 'adapter.json',
            'submission_kind': 'fixture' if args.fixture else 'current', 'variant': 'submitted',
        }],
    })
    print(f'Commit {commit}\nPriečinok {run}\nCompose súbory', flush=True)
    for path in discovery['compose_files']:
        print(f'  {path}')
    if discovery['env_examples']:
        print('Ukážkové premenné prostredia')
        for path in discovery['env_examples']:
            print(f'  {path}')
    return run, info


def continuation(run):
    entry = os.getenv('MAIS_CLI_COMMAND')
    command = [entry] if entry else [sys.executable, '-m', 'analysis.cloud.cli']
    return shlex.join([*command, '--resume', str(run)])


def choose_profile(info, args, interactive, already_started):
    if already_started and args.profile and args.profile != info['profile']:
        raise ValueError('Na iný profil priprav nový beh.')
    profile = args.profile or info['profile']
    if not profile and interactive:
        value = input('Profil [1] funkčné overenie (Enter), [2] plná analýza: ').strip()
        if value not in ('', '1', '2'):
            raise ValueError('Vyber 1 alebo 2.')
        profile = 'full' if value == '2' else 'functional'
    return profile or 'functional'


def run_analysis(run, info, args, interactive):
    source = run / 'source'
    if head_commit(source) != info['commit'] or git('-C', source, 'status', '--porcelain', max_file=False):
        raise ValueError('Zdrojový klon musí mať pripravený commit a čistý pracovný strom.')
    adapter_file = run / 'adapter.json'
    if interactive and not (args.resume or args.adapter or info['fixture']):
        print(f'Doplň údaje o API a syntetické účty v {adapter_file}.')
        value = input('Enter otvorí editor, [p] uloží prípravu na neskôr: ').strip().lower()
        if value == 'p':
            print(continuation(run))
            return 0
        editor = os.getenv('VISUAL') or os.getenv('EDITOR') or ('nano' if shutil.which('nano') else 'vi')
        subprocess.run([*shlex.split(editor), str(adapter_file)], check=True)
    try:
        read_adapter(adapter_file, info['discovery'])
    except ValueError as error:
        raise ValueError(f'{error}\nPokračovanie: {continuation(run)}') from error
    report = run / 'results'
    already_started = (report / 'semester_metadata.json').exists()
    profile = choose_profile(info, args, interactive, already_started)
    quick = info['quick'] or args.quick
    if quick and (not info['fixture'] or (already_started and not info['quick'])):
        raise ValueError('Skrátený profil je dostupný pri novom behu vzorového projektu.')
    if not info['fixture']:
        if not build_proxy_available() or os.getenv('CLOUD_RUNNER_ISOLATED') != '1':
            raise ValueError('Pre študentský projekt nastav a over sieťové obmedzenia Docker runnera.')
        if not rootless_with_limits(DockerAPI().get('/info')):
            raise ValueError('Študentské projekty spúšťaj pod rootless Dockerom s cgroup v2 a systemd.')
    info.update(profile=profile, quick=quick)
    atomic_json(run / 'preparation.json', info)
    label = 'plnú analýzu' if profile == 'full' else 'funkčné overenie'
    print(f'Spúšťam {label} · {info["commit"]}', flush=True)
    cmd = [sys.executable, '-m', 'analysis.run_semester_analysis',
           '--manifest', str(run / 'manifest.json'), '--output', str(report)]
    if profile == 'functional':
        cmd.append('--prepare-only')
    if quick:
        cmd.append('--quick')
    environment = git_environment() | {
        key: os.environ[key] for key in (
            'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG', 'XDG_RUNTIME_DIR',
            'PSI_CLOUD_BUILD_PROXY', 'PSI_SEMESTER_LOCK_DIR',
        ) if key in os.environ
    }
    environment.update(PSI_CLOUD_RUNNER='1', PYTHONUNBUFFERED='1')
    completed = subprocess.run(cmd, env=environment)
    card_path = report / 'cards' / (info['project_id'] + '--submitted.json')
    if card_path.is_file():
        card = json.loads(card_path.read_text())
        print(f'Výsledok {card["status"]}\nKarta {card_path.with_suffix(".md")}')
        if completed.returncode == 0 and card['status'] in ('prepared', 'completed'):
            return 0
    if completed.returncode:
        print(f'Pokračovanie po prerušení: {continuation(run)}', file=sys.stderr)
    return completed.returncode or 1


def main(argv=None):
    args = parse_args(argv)
    interactive = sys.stdin.isatty()
    previous_umask = os.umask(0o077)
    try:
        if args.resume:
            run = args.resume.expanduser().resolve()
            info = json.loads((run / 'preparation.json').read_text())
        else:
            run, info = prepare(args, interactive)
        if args.prepare:
            print(f'Adaptér {run / "adapter.json"}\nPokračovanie: {continuation(run)}')
            return 0
        return run_analysis(run, info, args, interactive)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, EOFError) as error:
        print(f'Chyba: {error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('\nBeh bol prerušený.', file=sys.stderr)
        return 130
    finally:
        os.umask(previous_umask)


if __name__ == '__main__':
    raise SystemExit(main())
