"""PostgreSQL schema and transactions shared by the web and preparation services."""
from datetime import datetime, timedelta, timezone
import sys
from uuid import uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, create_engine, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import Settings


def now():
    return datetime.now(timezone.utc)


def new_id():
    return uuid4().hex


class Base(DeclarativeBase):
    pass


class TeacherSession(Base):
    __tablename__ = 'cloud_teacher_sessions'

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class LoginAttempt(Base):
    __tablename__ = 'cloud_login_attempts'

    client: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int]
    resets_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GitLabSession(Base):
    __tablename__ = 'cloud_gitlab_sessions'

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    username: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(255))
    encrypted_grant: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class OAuthRequest(Base):
    __tablename__ = 'cloud_gitlab_oauth_requests'

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser: Mapped[str] = mapped_column(String(64))
    verifier: Mapped[str] = mapped_column(String(128))
    session_digest: Mapped[str | None] = mapped_column(String(64))
    project_id: Mapped[int | None] = mapped_column(BigInteger)
    group_id: Mapped[int | None] = mapped_column(BigInteger)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Project(Base):
    __tablename__ = 'cloud_projects'

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    url: Mapped[str] = mapped_column(String(1024), unique=True)
    path: Mapped[str] = mapped_column(String(800))
    student_name: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GitLabProject(Base):
    __tablename__ = 'cloud_gitlab_projects'

    gitlab_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    project_id: Mapped[str] = mapped_column(ForeignKey(Project.id), unique=True)


class Preparation(Base):
    __tablename__ = 'cloud_preparations'

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    url: Mapped[str] = mapped_column(String(1024))
    path: Mapped[str] = mapped_column(String(800))
    student_name: Mapped[str] = mapped_column(String(160))
    state: Mapped[str] = mapped_column(String(20), default='queued', index=True)
    fixture: Mapped[bool]
    commit: Mapped[str | None] = mapped_column(String(64))
    discovery: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GitLabPreparation(Base):
    __tablename__ = 'cloud_gitlab_preparations'

    preparation_id: Mapped[str] = mapped_column(ForeignKey(Preparation.id, ondelete='CASCADE'), primary_key=True)
    gitlab_id: Mapped[int] = mapped_column(ForeignKey(GitLabProject.gitlab_id))
    session_digest: Mapped[str] = mapped_column(String(64))


class GroupBatch(Base):
    __tablename__ = 'cloud_group_batches'

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    group_id: Mapped[int] = mapped_column(BigInteger, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    cancel_requested: Mapped[bool] = mapped_column(default=False)


class GroupBatchJob(Base):
    __tablename__ = 'cloud_group_batch_jobs'

    preparation_id: Mapped[str] = mapped_column(ForeignKey(Preparation.id, ondelete='CASCADE'), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey(GroupBatch.id, ondelete='CASCADE'), index=True)


class AdapterVersion(Base):
    __tablename__ = 'cloud_adapter_versions'

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey(Project.id), index=True)
    encrypted_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Run(Base):
    __tablename__ = 'cloud_runs'

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey(Project.id), index=True)
    preparation_id: Mapped[str] = mapped_column(ForeignKey(Preparation.id), unique=True)
    adapter_id: Mapped[str] = mapped_column(ForeignKey(AdapterVersion.id))
    commit: Mapped[str] = mapped_column(String(64))
    profile: Mapped[str] = mapped_column(String(20))
    preparation_minutes: Mapped[float | None]
    state: Mapped[str] = mapped_column(String(24), default='queued', index=True)
    phase: Mapped[str | None] = mapped_column(String(32))
    outcome: Mapped[str | None] = mapped_column(String(24))
    attempt: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSONB)
    result_digest: Mapped[str | None] = mapped_column(String(64))


class RunProgress(Base):
    __tablename__ = 'cloud_run_progress'

    run_id: Mapped[str] = mapped_column(ForeignKey(Run.id, ondelete='CASCADE'), primary_key=True)
    last_seq: Mapped[int] = mapped_column(default=0)
    protocol: Mapped[str | None] = mapped_column(String(64))
    planned_seconds: Mapped[float | None]
    latest: Mapped[dict | None] = mapped_column(JSONB)
    percent_floor: Mapped[int] = mapped_column(default=0)


class RunEvent(Base):
    __tablename__ = 'cloud_run_events'

    run_id: Mapped[str] = mapped_column(ForeignKey(Run.id, ondelete='CASCADE'), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)


class RunDiagnostic(Base):
    __tablename__ = 'cloud_run_diagnostics'

    run_id: Mapped[str] = mapped_column(ForeignKey(Run.id, ondelete='CASCADE'), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    data: Mapped[dict] = mapped_column(JSONB)


class RunnerState(Base):
    __tablename__ = 'cloud_runner_state'

    id: Mapped[int] = mapped_column(primary_key=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    free_bytes: Mapped[int | None] = mapped_column(BigInteger)


def connect(settings):
    engine = create_engine(settings.database, pool_pre_ping=True, hide_parameters=True)
    return engine, sessionmaker(engine, expire_on_commit=False)


def migrate(engine):
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql('ALTER TABLE cloud_gitlab_oauth_requests ADD COLUMN IF NOT EXISTS group_id BIGINT')
        connection.exec_driver_sql(
            'INSERT INTO cloud_runner_state (id) VALUES (1) ON CONFLICT DO NOTHING'
        )


RUN_OCCUPIES_SLOT = ('running', 'cancelling')


def expire_leases(db):
    stamp = now()
    db.execute(
        update(Run).where(Run.state == 'running', Run.lease_until <= stamp).values(
            state='interrupted', finished_at=stamp,
            error='Spojenie s runnerom sa prerušilo. V histórii môžeš pripraviť nový beh.',
        )
    )
    db.execute(
        update(Run).where(Run.state == 'cancelling', Run.lease_until <= stamp).values(
            state='cancelled', finished_at=stamp,
            error='Spojenie s runnerom sa pri rušení prerušilo.',
        )
    )


def queue_summary(db):
    state = db.get(RunnerState, 1)
    first = db.scalar(select(Run.created_at).where(Run.state == 'queued').order_by(Run.created_at).limit(1))
    return {
        'runner_online': bool(state and state.last_seen and now() - state.last_seen < timedelta(seconds=60)),
        'last_seen': state.last_seen if state else None,
        'runner_free_bytes': state.free_bytes if state else None,
        'oldest_queued_at': first,
    }


if __name__ == '__main__':
    if sys.argv[1:] != ['migrate']:
        raise SystemExit('Usage: python -m analysis.cloud.db migrate')
    engine, _ = connect(Settings.from_env())
    migrate(engine)
