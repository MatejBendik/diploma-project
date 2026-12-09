"""Persist group submissions and cancel only jobs admitted by that batch."""
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import defer

from .course_portal import bind_course_project, enqueue_analysis
from .db import GroupBatch, GroupBatchJob, Preparation, RUN_OCCUPIES_SLOT, Run
from .jobs import cancel_preparation

ACTIVE_PREPARATIONS = ('queued_auto', 'preparing_auto')
ACTIVE_RUNS = ('queued', *RUN_OCCUPIES_SLOT)


def active_in_batch(item, run):
    return run.state in ACTIVE_RUNS if run else item.state in ACTIVE_PREPARATIONS


def batch_jobs(db, batch_id):
    return db.execute(
        select(Preparation, Run).options(defer(Run.result), defer(Run.result_digest))
        .join(GroupBatchJob, GroupBatchJob.preparation_id == Preparation.id)
        .outerjoin(Run, Run.preparation_id == Preparation.id)
        .where(GroupBatchJob.batch_id == batch_id)
        .order_by(Preparation.created_at, Preparation.id)
    ).all()


def active_batch(db, group_id):
    batch = db.scalar(select(GroupBatch).where(GroupBatch.group_id == group_id)
                      .order_by(GroupBatch.created_at.desc(), GroupBatch.id.desc()).limit(1))
    if not batch:
        return None
    jobs = batch_jobs(db, batch.id)
    remaining = sum(active_in_batch(item, run) for item, run in jobs)
    if not remaining:
        return None
    return {'id': batch.id, 'state': 'cancelling' if batch.cancel_requested else 'running',
            'started_at': batch.created_at, 'total': len(jobs), 'remaining': remaining}


def enqueue_group(db, course, group_id, account, artifacts, commits):
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'), {'key': f'course-group:{group_id}'})
    if active_batch(db, group_id):
        raise HTTPException(409, 'Analýza tejto skupiny už prebieha.')
    batch = None
    admitted = {}
    for artifact in sorted(artifacts, key=lambda row: row.id):
        commit = commits[artifact.id]
        row = {'gitlab_id': artifact.id, 'state': commit['state']}
        if commit['main']:
            bound = bind_course_project(db, course, artifact)
            if bound:
                sha = commit['main']['sha']
                preparation_id, created = enqueue_analysis(db, artifact, bound, account, sha)
                row.update(id=preparation_id, state='queued' if created else 'already_active')
                if created:
                    if batch is None:
                        batch = GroupBatch(group_id=group_id)
                        db.add(batch)
                        db.flush()
                    db.add(GroupBatchJob(batch_id=batch.id, preparation_id=preparation_id))
                    row['sha'] = sha
            else:
                row['state'] = 'history_pending'
        admitted[artifact.id] = row
    return {'batch_id': batch.id if batch else None, 'projects': [admitted[row.id] for row in artifacts]}


def cancel_batch(db, group_id, batch_id):
    batch = db.get(GroupBatch, batch_id, with_for_update=True)
    if not batch or batch.group_id != group_id:
        raise HTTPException(404, 'Skupinová analýza sa nenašla.')
    jobs = batch_jobs(db, batch_id)
    active = [(item, run) for item, run in jobs if active_in_batch(item, run)]
    if not active and not batch.cancel_requested:
        raise HTTPException(409, 'Skupinová analýza už skončila.')
    batch.cancel_requested = True
    # Remove pending work first. A runner that claims a job concurrently still receives cancellation.
    active.sort(key=lambda pair: bool(pair[1] and pair[1].state in RUN_OCCUPIES_SLOT))
    cancelling = False
    for item, _ in active:
        try:
            cancelling |= cancel_preparation(db, item.id) == 'cancelling'
        except HTTPException as error:
            if error.status_code != 409:
                raise
    return {'state': 'cancelling' if cancelling else 'cancelled'}
