"""Prepare an immutable repository artifact without checking out submitted code."""
import os
from pathlib import Path
import resource
import shutil
import subprocess

from .config import BUNDLE_LIMIT
from .contracts import SHA

ASKPASS = """#!/bin/sh
case "$1" in
  *Username*) printf '%s\\n' "$CLOUD_GIT_USER" ;;
  *Password*) printf '%s\\n' "$CLOUD_GIT_SECRET" ;;
  *) exit 1 ;;
esac
"""


def git_environment():
    return {
        'PATH': os.environ['PATH'], 'HOME': os.environ.get('HOME', '/'),
        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
        'GIT_TERMINAL_PROMPT': '0', 'GIT_LFS_SKIP_SMUDGE': '1', 'LC_ALL': 'C',
    }


def limit_file_size():
    _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    maximum = min(hard, BUNDLE_LIMIT) if hard != resource.RLIM_INFINITY else BUNDLE_LIMIT
    resource.setrlimit(resource.RLIMIT_FSIZE, (maximum, maximum))


def git(*args, env=None, timeout=120, max_file=True, file_protocol=False):
    return subprocess.run(
        ['git', '-c', 'protocol.allow=never', '-c', 'protocol.https.allow=always',
         '-c', 'protocol.file.allow=' + ('always' if file_protocol else 'never'),
         '-c', 'http.followRedirects=false', '-c', 'core.hooksPath=/dev/null', *map(str, args)],
        env=env or git_environment(), check=True, capture_output=True, timeout=timeout,
        preexec_fn=limit_file_size if max_file else None,
    ).stdout


def discover(repo, commit):
    items = git('-C', repo, 'ls-tree', '-r', '-l', '-z', commit)
    compose_files, env_examples, total = [], [], 0
    for entry in items.split(b'\0'):
        if not entry:
            continue
        meta, _, name = entry.partition(b'\t')
        mode, _, _, size = meta.split()
        if mode == b'160000':
            raise ValueError('Repozitár používa Git submoduly, ktoré vyžadujú samostatnú prípravu.')
        if mode == b'120000':
            raise ValueError('Repozitár obsahuje symbolický odkaz, ktorý runner nevie spracovať.')
        total += int(size)
        if total > BUNDLE_LIMIT:
            raise ValueError('Zdroj pripnutého commitu presahuje 100 MiB.')
        path = name.decode('utf-8')
        if len(path) > 512 or not path.isprintable():
            continue
        leaf = Path(path).name
        if leaf.endswith(('.yml', '.yaml')) and ('compose' in leaf.lower()):
            compose_files.append(path)
        if leaf.startswith('.env') and leaf.endswith('.example'):
            env_examples.append(path)
    if not compose_files:
        raise ValueError('V tomto commite sa nenašiel súbor Docker Compose.')
    if len(compose_files) > 60 or len(env_examples) > 100:
        raise ValueError('Repozitár obsahuje priveľa kandidátov na konfiguračné súbory.')
    return {'compose_files': sorted(compose_files, key=lambda p: (p.count('/'), p)),
            'env_examples': sorted(env_examples, key=lambda p: (p.count('/'), p))}


def prepare_bundle(work, url, fixture_source=None, username=None, secret=None, expected_commit=None):
    repo = work / 'repo'
    if fixture_source is None:
        env = git_environment()
        if username is not None or secret is not None:
            if not username or not secret:
                raise ValueError('Klonovanie súkromného projektu vyžaduje používateľa aj GitLab token.')
            askpass = work / 'askpass'
            askpass.write_text(ASKPASS)
            askpass.chmod(0o700)
            env.update(GIT_ASKPASS=str(askpass), CLOUD_GIT_USER=username, CLOUD_GIT_SECRET=secret)
        branch = ['--branch', 'main'] if expected_commit else []
        git('clone', '--template=', '--bare', '--single-branch', '--no-tags', *branch, '--', url, repo, env=env)
    else:
        shutil.copytree(fixture_source, repo, ignore=shutil.ignore_patterns('__pycache__', '.git'))
        git('init', '--template=', repo)
        git('-C', repo, 'add', '--all')
        env = git_environment() | {
            'GIT_AUTHOR_DATE': '2026-01-01T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-01-01T00:00:00Z',
        }
        git('-C', repo, '-c', 'user.name=MAiS Fixture', '-c', 'user.email=fixture@example.invalid',
            'commit', '-m', 'MAiS synthetic project', env=env)
    commit = git('-C', repo, 'rev-parse', 'HEAD').decode().strip()
    if expected_commit and SHA.fullmatch(expected_commit) and expected_commit != commit:
        try:
            git('-C', repo, 'merge-base', '--is-ancestor', expected_commit, commit)
        except subprocess.CalledProcessError:
            raise ValueError('Pripnutý commit už nie je dostupný na vetve main. Obnov detail projektu.') from None
        commit = expected_commit
    if expected_commit and expected_commit != commit:
        raise ValueError('Pripravený zdroj nezodpovedá pripnutému commitu.')
    matches = discover(repo, commit)
    git('-C', repo, 'update-ref', 'refs/heads/analysis-submission', commit)
    bundle = work / 'submission.bundle'
    git('-C', repo, 'bundle', 'create', bundle, 'refs/heads/analysis-submission')
    if bundle.stat().st_size > BUNDLE_LIMIT:
        raise ValueError('Git balík presahuje limit 100 MiB.')
    return commit, matches, bundle


def read_submission_file(repo, commit, path, limit):
    ref = f'{commit}:{path}'
    try:
        kind = git('-C', repo, 'cat-file', '-t', ref)
        size = int(git('-C', repo, 'cat-file', '-s', ref))
    except subprocess.CalledProcessError as error:
        raise KeyError(path) from error
    if kind.strip() != b'blob' or size > limit:
        raise ValueError('Submitted configuration is too large or is not a regular file')
    return git('-C', repo, 'cat-file', 'blob', ref)


def checkout_bundle(bundle, source, commit):
    git('clone', '--template=', '--branch', 'analysis-submission', '--single-branch',
        '--no-tags', '--', bundle, source, max_file=False, file_protocol=True)
    git('-C', source, 'checkout', '--detach', commit, max_file=False)
    if head_commit(source) != commit:
        raise ValueError('Klon nezodpovedá pripnutému commitu.')
    git('-C', source, 'remote', 'remove', 'origin', max_file=False)


def head_commit(repo):
    return git('-C', repo, 'rev-parse', 'HEAD', max_file=False).decode().strip()
