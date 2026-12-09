"""Transactions shared by automatic and manually confirmed preparation."""
from fastapi import HTTPException
from sqlalchemy import select, text

from .contracts import encode_adapter
from .db import AdapterVersion, Preparation, Project, Run, now


def lock_project(db, item):
    db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:url))'), {'url': item.url})
    return db.scalar(select(Project).where(Project.url == item.url))


def enqueue_run(db, settings, item, project, adapter, profile, minutes=None):
    if not project:
        project = Project(url=item.url, path=item.path, student_name=item.student_name)
        db.add(project)
        db.flush()
    saved = AdapterVersion(project_id=project.id, encrypted_json=encode_adapter(settings, adapter))
    db.add(saved)
    db.flush()
    run = Run(project_id=project.id, preparation_id=item.id, adapter_id=saved.id,
              commit=item.commit, profile=profile, preparation_minutes=minutes)
    db.add(run)
    item.state = 'used'
    db.flush()
    return run


def finish_cancellation(run):
    run.state, run.finished_at = 'cancelled', now()


def cancel_run(db, run_id):
    run = db.get(Run, run_id, with_for_update=True, populate_existing=True)
    if run.state == 'queued':
        finish_cancellation(run)
    elif run.state == 'running':
        run.state = 'cancelling'
    elif run.state not in ('cancelling', 'cancelled'):
        raise HTTPException(409, 'Analýza už skončila.')
    return run.state


def cancel_preparation(db, preparation_id):
    item = db.get(Preparation, preparation_id, with_for_update=True, populate_existing=True)
    if item.state == 'used':
        run_id = db.scalar(select(Run.id).where(Run.preparation_id == item.id))
        return cancel_run(db, run_id)
    if item.state in ('queued', 'queued_auto', 'preparing', 'preparing_auto'):
        item.state = 'cancelled'
    if item.state != 'cancelled':
        raise HTTPException(409, 'Príprava už skončila.')
    return item.state
