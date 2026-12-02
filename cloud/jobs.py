"""Transactions shared by automatic and manually confirmed preparation."""
from sqlalchemy import select, text

from .contracts import encode_adapter
from .db import AdapterVersion, Project, Run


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
