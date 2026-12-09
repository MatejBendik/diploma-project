"""Persist group submissions and cancel only jobs admitted by that batch."""
from collections import defaultdict
from datetime import timedelta
from statistics import median

from fastapi import HTTPException
from sqlalchemy import or_, select, text
from sqlalchemy.orm import defer

from .course_portal import bind_course_project, enqueue_analysis
from .db import GitLabPreparation, GroupBatch, GroupBatchJob, Preparation, RUN_OCCUPIES_SLOT, Run, now
from .jobs import cancel_preparation
from .progress import SUCCESS, progress_data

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
    active = [(item, run) for item, run in jobs if active_in_batch(item, run)]
    return (batch, len(jobs), active) if active else None


def estimate_group_end(db, jobs, stamp):
    outstanding_preparations = sum(run is None for _, run in jobs)
    last_queued = max(((run.created_at, run.id) for _, run in jobs if run and run.state == 'queued'), default=None)
    queue = db.execute(select(Run).options(defer(Run.result), defer(Run.result_digest))
                       .where(Run.state.in_(ACTIVE_RUNS))).scalars()
    ahead = [run for run in queue if run.state in RUN_OCCUPIES_SLOT or outstanding_preparations
             or (last_queued is not None and (run.created_at, run.id) <= last_queued)]
    samples = defaultdict(list)
    for profile, started, finished in db.execute(
        select(Run.profile, Run.started_at, Run.finished_at)
        .where(Run.state == 'finished', Run.outcome.in_(SUCCESS), Run.started_at < Run.finished_at)
        .order_by(Run.finished_at.desc()).limit(100)
    ):
        samples[profile].append((finished - started).total_seconds())
    typical = {profile: median(values) for profile, values in samples.items() if len(values) >= 3}
    if outstanding_preparations and 'automatic' not in typical:
        return None
    remaining = outstanding_preparations * typical.get('automatic', 0)
    for run in ahead:
        expected = typical.get(run.profile)
        if run.state == 'cancelling':
            return None
        if run.state == 'running':
            progress = progress_data(db, run, stamp)
            if progress['eta']:
                expected = (progress['eta'] - stamp).total_seconds()
            elif expected is not None:
                elapsed = (stamp - run.started_at).total_seconds()
                expected -= elapsed
                if expected <= 0 and progress['percent'] > 0:
                    expected = elapsed * (100 / progress['percent'] - 1)
        if expected is None or expected <= 0:
            return None
        remaining += expected
    return stamp + timedelta(seconds=remaining) if remaining else None


def group_progress(db, group_id, artifact_ids):
    tracked = active_batch(db, group_id)
    if tracked:
        batch, total, jobs = tracked
        batch_id, started = batch.id, batch.created_at
        status = 'cancelling' if batch.cancel_requested else 'running'
    else:
        # Previously admitted jobs have no trustworthy batch identity and keep their individual controls.
        jobs = db.execute(
            select(Preparation, Run).options(defer(Run.result), defer(Run.result_digest))
            .join(GitLabPreparation, GitLabPreparation.preparation_id == Preparation.id)
            .outerjoin(GroupBatchJob, GroupBatchJob.preparation_id == Preparation.id)
            .outerjoin(Run, Run.preparation_id == Preparation.id)
            .where(GitLabPreparation.gitlab_id.in_(artifact_ids), GroupBatchJob.preparation_id.is_(None),
                   or_(Preparation.state.in_(ACTIVE_PREPARATIONS), Run.state.in_(ACTIVE_RUNS)))
        ).all()
        if not jobs:
            return None
        batch_id, total, status = None, None, 'running'
        started = min(item.created_at for item, _ in jobs)
    stamp = now()
    return {'id': batch_id, 'state': status, 'started_at': started, 'total': total, 'remaining': len(jobs),
            'observed_at': stamp, 'eta': estimate_group_end(db, jobs, stamp) if status == 'running' else None}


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
