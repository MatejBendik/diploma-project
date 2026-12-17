"""Role-scoped course views and admission to the existing analysis queue."""
from fastapi import HTTPException
from sqlalchemy import exists, select, text
from sqlalchemy.orm import defer

from .db import GitLabPreparation, GitLabProject, Preparation, Project, RUN_OCCUPIES_SLOT, Run, now
from .progress import progress_data


def require_teacher(course, artifact):
    if not artifact or not course.teaches(course.group(artifact.section)):
        raise HTTPException(404, 'Projekt sa nenašiel.')
    return artifact


def project_access(course, gitlab_id, *, teacher_only=False):
    artifact = course.project(gitlab_id)
    if artifact and course.teaches(course.group(artifact.section)):
        return 'teacher'
    if artifact and not teacher_only:
        own, _ = course.own_project()
        if own and own.id == artifact.id:
            return 'student'
    raise HTTPException(404, 'Projekt sa nenašiel.')


def analysis_activity(db, ids):
    recent = db.execute(
        select(GitLabPreparation.gitlab_id, Preparation, Run)
        .options(defer(Run.result), defer(Run.result_digest))
        .join(Preparation, Preparation.id == GitLabPreparation.preparation_id)
        .outerjoin(Run, Run.preparation_id == Preparation.id)
        .where(GitLabPreparation.gitlab_id.in_(ids)).distinct(GitLabPreparation.gitlab_id)
        .order_by(GitLabPreparation.gitlab_id, Preparation.created_at.desc(), Preparation.id.desc())
    )
    activity = {}
    for gitlab_id, item, run in recent:
        if run and run.state == 'finished':
            continue
        state = run.state if run else item.state.removesuffix('_auto')
        if not run and state == 'failed':
            state = 'preparation_failed'
        progress = progress_data(db, run, now())['percent'] if state == 'running' else None
        issue = (item.discovery or {}).get('auto_issue') if state in ('ready', 'expired') else None
        activity[gitlab_id] = {'issue': issue, 'id': item.id, 'run_id': run.id if run else None, 'state': state,
                               'phase': run.phase if run else None, 'percent': progress}
    return activity


def finished_results(ids):
    return (
        select(GitLabProject.gitlab_id, Run.id, Run.outcome, Run.profile, Run.finished_at)
        .join(Run, Run.project_id == GitLabProject.project_id)
        .where(GitLabProject.gitlab_id.in_(ids), Run.state == 'finished', Run.result.is_not(None))
    )


def latest_results(db, ids):
    completed = db.execute(
        finished_results(ids)
        .distinct(GitLabProject.gitlab_id)
        .order_by(GitLabProject.gitlab_id, Run.created_at.desc(), Run.id.desc())
    )
    return {gitlab_id: {'id': run_id, 'state': 'finished', 'outcome': outcome, 'profile': profile}
            for gitlab_id, run_id, outcome, profile, _ in completed}


def course_summary(db, rosters):
    students = {a.id: (group['name'], a.student_name) for group, artifacts in rosters for a in artifacts}
    if not students:
        return {'total': 0, 'measured': 0, 'recent': [], 'groups': [
            {'id': g['id'], 'name': g['name'], 'total': 0, 'measured': 0} for g, _ in rosters]}
    ids = list(students)
    measured = {key for key, result in latest_results(db, ids).items()
                if result['outcome'] == 'completed' or
                (result['profile'] == 'automatic' and result['outcome'] == 'prepared')}
    groups = []
    for group, artifacts in rosters:
        members = {a.id for a in artifacts}
        groups.append({'id': group['id'], 'name': group['name'], 'total': len(members),
                       'measured': len(measured & members)})
    groups.sort(key=lambda g: (-g['measured'], g['name']))
    recent = db.execute(finished_results(ids).where(Run.finished_at.is_not(None))
                        .order_by(Run.finished_at.desc(), Run.id.desc()).limit(5))
    return {'total': len(students), 'measured': len(measured), 'groups': groups,
            'recent': [{'id': run_id, 'state': 'finished', 'profile': profile, 'outcome': outcome,
                        'finished_at': stamp, 'group': students[key][0], 'student': students[key][1]}
                       for key, run_id, outcome, profile, stamp in recent]}


def section_roster(db, artifacts):
    ids = [artifact.id for artifact in artifacts]
    activity = analysis_activity(db, ids)
    results = latest_results(db, ids)
    unverified = set(db.execute(select(Project.url, Project.path).where(
        Project.url.in_([artifact.url for artifact in artifacts]),
        exists().where(Run.project_id == Project.id),
        ~exists().where(GitLabProject.project_id == Project.id),
    )))
    return [{**artifact.data(), 'activity': activity.get(artifact.id), 'latest_result': results.get(artifact.id),
             'history_pending': (artifact.url, artifact.path) in unverified} for artifact in artifacts]


def bind_project(sessions, course, artifact):
    with sessions.begin() as db:
        return bind_course_project(db, course, artifact)


def bind_course_project(db, course, artifact):
    # The existing URL lock also serializes legacy projects with the same canonical URL.
    db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:url))'), {'url': artifact.url})
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'), {'key': f'gitlab:{artifact.id}'})
    binding = db.get(GitLabProject, artifact.id)
    if binding:
        return binding.project_id
    existing = db.scalar(select(Project).where(Project.url == artifact.url, Project.path == artifact.path))
    if existing:
        bound = db.scalar(select(GitLabProject.gitlab_id).where(GitLabProject.project_id == existing.id))
        previous = db.scalar(select(Run.commit).where(Run.project_id == existing.id)
                             .order_by(Run.created_at.desc(), Run.id.desc()).limit(1))
        if bound or not previous or not course.has_commit(artifact, previous):
            return None
        project = existing
    else:
        project = Project(url=artifact.url, path=artifact.path, student_name=artifact.student_name)
        db.add(project)
        db.flush()
    db.add(GitLabProject(gitlab_id=artifact.id, project_id=project.id))
    return project.id


def start_analysis(sessions, artifact, project_id, session, sha):
    with sessions.begin() as db:
        return enqueue_analysis(db, artifact, project_id, session, sha)


def enqueue_analysis(db, artifact, project_id, session, sha):
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'), {'key': f'gitlab:{artifact.id}'})
    # One unfinished analysis per project, even across teachers or overlapping batches.
    active = db.scalar(select(Preparation).join(GitLabPreparation)
                       .outerjoin(Run, Run.preparation_id == Preparation.id)
                       .where(GitLabPreparation.gitlab_id == artifact.id,
                              (Preparation.state.in_(('queued_auto', 'preparing_auto')))
                              | (Run.state.in_(('queued', *RUN_OCCUPIES_SLOT)))).limit(1))
    if active:
        return active.id, False
    if not project_id:
        raise HTTPException(409, 'História tohto projektu potrebuje preverenie správcom.')
    item = Preparation(url=artifact.url, path=artifact.path, student_name=artifact.student_name,
                       fixture=False, state='queued_auto', commit=sha)
    db.add(item)
    db.flush()
    db.add(GitLabPreparation(preparation_id=item.id, gitlab_id=artifact.id, session_digest=session.digest))
    return item.id, True
