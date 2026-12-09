"""Prepare immutable repository bundles for the analysis runner."""
from datetime import timedelta
from functools import partial
import logging
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from sqlalchemy import case, delete, exists, select, text, update

from ..paths import PROJECT_ROOT
from .auto_prepare import add_reviewed_contract, startup_adapter
from .config import DRAFT_HOURS, MIN_FREE_BYTES, Settings
from .contracts import validate_adapter
from .db import (GitLabPreparation, GitLabProject, GitLabSession, LoginAttempt, OAuthRequest,
                 Preparation, Project, Run, RunDiagnostic, TeacherSession, connect, now)
from .gitlab import Course, GitLab, GitLabError
from .git_source import prepare_bundle, read_submission_file
from .jobs import enqueue_run, lock_project
from .oauth import OAuthSessions
from .progress import RETENTION

LOG = logging.getLogger(__name__)


def claim(sessions):
    with sessions.begin() as db:
        item = db.scalar(select(Preparation).where(Preparation.state.in_(('queued', 'queued_auto')))
                         .order_by(Preparation.created_at, Preparation.id).limit(1).with_for_update())
        if item:
            item.state = 'preparing_auto' if item.state == 'queued_auto' else 'preparing'
        return item


def git_credentials(settings, url):
    if settings.local_loopback and os.getenv('CLOUD_LOCAL_GIT_HELPER') == '1':
        response = subprocess.run(
            ['git', 'credential', 'fill'], input=f'url={url}\n\n', text=True, capture_output=True,
            env=os.environ | {'GIT_TERMINAL_PROMPT': '0', 'GIT_ASKPASS': '/usr/bin/false'},
            timeout=10,
        )
        values = dict(line.split('=', 1) for line in response.stdout.splitlines() if '=' in line)
        if (response.returncode or values.get('host') != settings.git_host
                or not values.get('username') or not values.get('password')):
            raise ValueError('V lokálnom správcovi prihlásení chýba prístup ku školskému GitLabu.')
        return {'username': values['username'], 'secret': values['password']}
    default = Path(os.environ.get('CREDENTIALS_DIRECTORY', '/run/credentials')) / 'git-token'
    token_path = Path(os.environ.get('CLOUD_GIT_TOKEN_FILE', default))
    return {'username': os.environ['CLOUD_GIT_USER'], 'secret': token_path.read_text().strip()}


def delegated_source(settings, sessions, item):
    with sessions() as db:
        admission = db.get(GitLabPreparation, item.id)
        session = db.get(GitLabSession, admission.session_digest) if admission else None
    if not session or not item.commit:
        raise ValueError('Relácia učiteľa už nie je dostupná. Spusť analýzu po prihlásení znova.')
    with GitLab(settings) as gitlab:
        grant = OAuthSessions(settings, sessions).grant(gitlab, session)
        course = Course(gitlab, grant['access_token'], session.user_id)
        artifact = course.project(admission.gitlab_id)
        if (not artifact or artifact.url != item.url or 'read_repository' not in grant['scopes']
                or not course.teaches(course.group(artifact.section))):
            raise ValueError('Prístup k projektu Artifacts sa zmenil. Obnov prehľad a spusti analýzu znova.')
    return admission, {'username': 'oauth2', 'secret': grant['access_token'], 'expected_commit': item.commit}


def handle(settings, sessions, item):
    admission = None
    with sessions() as db:
        if db.get(Preparation, item.id).state == 'cancelled':
            return
    try:
        if shutil.disk_usage(settings.storage).free < MIN_FREE_BYTES:
            raise ValueError('Portál má málo voľného miesta na prípravu zdroja.')
        credentials = {}
        if settings.oauth:
            admission, credentials = delegated_source(settings, sessions, item)
        elif not item.fixture:
            credentials = git_credentials(settings, item.url)
        with TemporaryDirectory(prefix='prep-', dir=settings.storage) as temporary:
            work = Path(temporary)
            fixture = PROJECT_ROOT / 'tests/fixtures/semester' if item.fixture else None
            commit, discovery, bundle = prepare_bundle(work, item.url, fixture, **credentials)
            adapter = None
            if item.state == 'preparing_auto':
                inspect = partial(read_submission_file, work / 'repo', commit)
                adapter, issue = startup_adapter(discovery, inspect)
                discovery.update(automatic=True, auto_issue=issue)
                if adapter:
                    adapter['mode'] = 'automatic'
                    registry = os.getenv('CLOUD_REVIEWED_CONTRACTS_FILE')
                    if registry:
                        add_reviewed_contract(adapter, Path(registry), item.path, commit)
                    adapter = validate_adapter(adapter, discovery, work)
            bundle.chmod(0o600)
            with sessions.begin() as db:
                saved = db.get(Preparation, item.id, with_for_update=True)
                if saved.state == 'cancelled':
                    return
                bundle.replace(settings.bundle(item.id))
                saved.commit, saved.discovery, saved.ready_at = commit, discovery, now()
                saved.state = 'ready'
                if adapter:
                    if admission:
                        binding = db.get(GitLabProject, admission.gitlab_id)
                        project = db.get(Project, binding.project_id)
                    else:
                        project = lock_project(db, saved)
                    enqueue_run(db, settings, saved, project, adapter, 'automatic')
        return
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        error = ('Pripnutý zdroj z vetvy main sa nepodarilo načítať. Skontroluj prístup k projektu a obnov detail.'
                 if settings.oauth else 'GitLab projekt sa nepodarilo načítať. Skontroluj odkaz a prístup skupinového tokenu.')
    except (OSError, KeyError, UnicodeError):
        error = 'Služba prípravy nemá k dispozícii potrebnú konfiguráciu alebo úložisko.'
    except (ValueError, GitLabError) as problem:
        error = str(problem)
    with sessions.begin() as db:
        saved = db.get(Preparation, item.id, with_for_update=True)
        if saved.state != 'cancelled':
            saved.state, saved.error = 'failed', error


def maintenance(settings, sessions):
    stamp = now()
    with sessions.begin() as db:
        db.execute(delete(TeacherSession).where(TeacherSession.expires_at <= stamp))
        db.execute(delete(GitLabSession).where(GitLabSession.expires_at <= stamp))
        db.execute(delete(OAuthRequest).where(OAuthRequest.expires_at <= stamp))
        db.execute(delete(LoginAttempt).where(LoginAttempt.resets_at <= stamp))
        db.execute(delete(RunDiagnostic).where(RunDiagnostic.received_at <= stamp - RETENTION))
        expired = db.scalars(
            select(Preparation).where(
                Preparation.state == 'ready',
                Preparation.ready_at <= stamp - timedelta(hours=DRAFT_HOURS),
                ~exists().where(Run.preparation_id == Preparation.id),
            ).with_for_update()
        )
        for item in expired:
            item.state, item.error = 'expired', 'Pripravený zdroj vypršal. Priprav commit znova.'
        stale = db.scalars(select(Preparation.id).outerjoin(Run).where(
            (Preparation.state.in_(['expired', 'failed', 'cancelled']))
            | (Run.state.in_(['finished', 'infrastructure_error', 'interrupted', 'cancelled']))
        ))
        for preparation_id in stale:
            settings.bundle(preparation_id).unlink(missing_ok=True)


def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    settings.storage.mkdir(parents=True, exist_ok=True, mode=0o700)
    engine, sessions = connect(settings)
    with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as lock:
        if not lock.scalar(text('SELECT pg_try_advisory_lock(2916601501)')):
            raise SystemExit('A repository preparation service is already running')
        with sessions.begin() as db:
            db.execute(update(Preparation).where(Preparation.state.in_(('preparing', 'preparing_auto'))).values(
                state=case((Preparation.state == 'preparing_auto', 'queued_auto'), else_='queued'),
            ))
        for staging in settings.storage.glob('prep-*'):
            if staging.is_dir():
                shutil.rmtree(staging)
        LOG.info('Repository preparation service started')
        last_maintenance = 0
        while True:
            # A broken dedicated connection drops the advisory lock. Restart and reacquire it.
            lock.scalar(text('SELECT 1'))
            if time.monotonic() - last_maintenance >= 30:
                maintenance(settings, sessions)
                last_maintenance = time.monotonic()
            item = claim(sessions)
            if item:
                handle(settings, sessions, item)
            else:
                time.sleep(2)


if __name__ == '__main__':
    main()
