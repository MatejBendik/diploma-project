"""Durable preparation worker. Only this service reads the GitLab credential."""
from datetime import timedelta
import logging
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from sqlalchemy import delete, exists, select, text, update

from ..paths import PROJECT_ROOT
from .config import DRAFT_HOURS, MIN_FREE_BYTES, Settings
from .db import LoginAttempt, Preparation, Run, RunDiagnostic, TeacherSession, connect, now
from .git_source import prepare_bundle
from .progress import RETENTION

LOG = logging.getLogger(__name__)


def claim(sessions):
    with sessions.begin() as db:
        item = db.scalar(select(Preparation).where(Preparation.state == 'queued')
                         .order_by(Preparation.created_at, Preparation.id).limit(1).with_for_update())
        if item:
            item.state = 'preparing'
        return item


def handle(settings, sessions, item):
    try:
        if shutil.disk_usage(settings.storage).free < MIN_FREE_BYTES:
            raise ValueError('Portál má málo voľného miesta na prípravu zdroja.')
        credentials = {}
        if not item.fixture:
            default = Path(os.environ.get('CREDENTIALS_DIRECTORY', '/run/credentials')) / 'git-token'
            token_path = Path(os.environ.get('CLOUD_GIT_TOKEN_FILE', default))
            credentials = {'username': os.environ['CLOUD_GIT_USER'], 'secret': token_path.read_text().strip()}
        with TemporaryDirectory(prefix='prep-', dir=settings.storage) as temporary:
            fixture = PROJECT_ROOT / 'tests/fixtures/semester' if item.fixture else None
            commit, discovery, bundle = prepare_bundle(Path(temporary), item.url, fixture, **credentials)
            bundle.chmod(0o600)
            bundle.replace(settings.bundle(item.id))
            with sessions.begin() as db:
                saved = db.get(Preparation, item.id)
                saved.commit, saved.discovery, saved.ready_at = commit, discovery, now()
                saved.state = 'ready'
        return
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        error = 'GitLab projekt sa nepodarilo načítať. Skontroluj odkaz a prístup skupinového tokenu.'
    except (OSError, KeyError, UnicodeError):
        error = 'Služba prípravy nemá k dispozícii potrebnú konfiguráciu alebo úložisko.'
    except ValueError as problem:
        error = str(problem)
    with sessions.begin() as db:
        saved = db.get(Preparation, item.id)
        saved.state, saved.error = 'failed', error


def maintenance(settings, sessions):
    stamp = now()
    with sessions.begin() as db:
        db.execute(delete(TeacherSession).where(TeacherSession.expires_at <= stamp))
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
            (Preparation.state.in_(['expired', 'failed']))
            | (Run.state.in_(['finished', 'infrastructure_error', 'interrupted']))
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
            db.execute(update(Preparation).where(Preparation.state == 'preparing').values(state='queued'))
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
