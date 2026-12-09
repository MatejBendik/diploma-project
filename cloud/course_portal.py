"""Role-scoped course views and admission to the existing analysis queue."""
from fastapi import HTTPException
from sqlalchemy import select, text

from .db import GitLabPreparation, GitLabProject, Preparation, Project, Run, now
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


def section_roster(db, artifacts):
    ids = [artifact.id for artifact in artifacts]
    recent = db.execute(
        select(GitLabPreparation.gitlab_id, Preparation, Run)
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
        progress = progress_data(db, run, now())['percent'] if state == 'running' else None
        activity[gitlab_id] = {'id': item.id, 'run_id': run.id if run else None, 'state': state,
                               'phase': run.phase if run else None, 'percent': progress}
    completed = db.execute(
        select(GitLabProject.gitlab_id, Run.id, Run.outcome, Run.profile)
        .join(Run, Run.project_id == GitLabProject.project_id)
        .where(GitLabProject.gitlab_id.in_(ids), Run.state == 'finished', Run.result.is_not(None))
        .distinct(GitLabProject.gitlab_id)
        .order_by(GitLabProject.gitlab_id, Run.created_at.desc(), Run.id.desc())
    )
    results = {gitlab_id: {'id': run_id, 'state': 'finished', 'outcome': outcome, 'profile': profile}
               for gitlab_id, run_id, outcome, profile in completed}
    return [{**artifact.data(), 'activity': activity.get(artifact.id), 'latest_result': results.get(artifact.id)}
            for artifact in artifacts]


def bind_project(sessions, course, artifact):
    # The existing URL lock also serializes legacy projects with the same canonical URL.
    with sessions.begin() as db:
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
        db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))'), {'key': f'gitlab:{artifact.id}'})
        # Repeated submissions in this session can reuse the same active preparation.
        active = db.scalar(select(Preparation).join(GitLabPreparation)
                           .outerjoin(Run, Run.preparation_id == Preparation.id)
                           .where(GitLabPreparation.gitlab_id == artifact.id,
                                  GitLabPreparation.session_digest == session.digest,
                                  Preparation.commit == sha,
                                  (Preparation.state.in_(('queued_auto', 'preparing_auto')))
                                  | (Run.state.in_(('queued', 'running')))).limit(1))
        if active:
            return active.id
        if not project_id:
            raise HTTPException(409, 'História tohto projektu potrebuje preverenie správcom.')
        item = Preparation(url=artifact.url, path=artifact.path, student_name=artifact.student_name,
                           fixture=False, state='queued_auto', commit=sha)
        db.add(item)
        db.flush()
        db.add(GitLabPreparation(preparation_id=item.id, gitlab_id=artifact.id, session_digest=session.digest))
        return item.id
