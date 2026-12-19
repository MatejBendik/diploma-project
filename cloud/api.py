"""Same-origin teacher API and separately authenticated runner API."""
from datetime import timedelta
from hashlib import sha256
from hmac import compare_digest
import json
import re
import secrets
import shutil
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, func, select, text
from sqlalchemy.orm import defer

from ..paths import PROJECT_ROOT
from .config import BUNDLE_LIMIT, DRAFT_HOURS, LEASE_SECONDS, MIN_FREE_BYTES, Settings
from .contracts import (
    SHA, Claim, Heartbeat, Result, WorkerFailure, adapter_for_form, decode_adapter,
    project_url, validate_adapter,
)
from .db import (
    AdapterVersion, GitLabPreparation, GitLabProject, LoginAttempt, Preparation, Project, RUN_OCCUPIES_SLOT, Run, RunnerState, TeacherSession,
    connect, expire_leases, new_id, now, queue_summary,
)
from .progress import journal_page, progress_data, record_events
from .jobs import cancel_preparation, cancel_run, enqueue_run, finish_cancellation, lock_project
from .course_portal import analysis_activity, bind_project, course_summary, project_access, require_teacher, section_roster, start_analysis
from .gitlab import Course, GitLab, GitLabError
from .group_export import group_csv
from .group_batches import cancel_batch, enqueue_group, group_progress
from .oauth import OAuthSessions

PASSWORDS = PasswordHasher()
LOGIN_WINDOW = timedelta(minutes=15)
SESSION_TIME = timedelta(hours=12)
WORKER_ERRORS = {
    'source': 'Runner nedokázal overiť alebo rozbaliť zdroj pripnutého commitu.',
    'interrupted': 'Runner bol zastavený. V histórii môžeš pripraviť nový beh.',
    'runner': 'Analytický nástroj alebo jeho prostredie zlyhalo.',
    'timeout': 'Beh prekročil časový limit.',
    'disk': 'Runner má málo voľného miesta.',
}


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=512)


class Prepare(BaseModel):
    url: str = Field(default='', max_length=1024)
    student_name: str = Field(default='', max_length=160)
    fixture: bool = False
    automatic: bool = False


class Start(BaseModel):
    profile: Literal['functional', 'full'] = 'full'
    adapter: dict
    reuse_accounts_from: str | None = Field(default=None, max_length=32)
    preparation_minutes: float | None = Field(default=None, ge=0, le=1440, allow_inf_nan=False)


class StartMain(BaseModel):
    sha: str = Field(pattern=SHA.pattern.replace(r'\Z', '$'))


def digest(value):
    return sha256(value.encode()).hexdigest()


def preparation_data(item):
    return {
        'id': item.id, 'url': item.url, 'path': item.path, 'student_name': item.student_name,
        'state': item.state.removesuffix('_auto'), 'fixture': item.fixture, 'commit': item.commit,
        'discovery': item.discovery, 'error': item.error,
    }


def run_data(run, detail=False):
    fields = ('id', 'project_id', 'commit', 'profile', 'state', 'phase', 'outcome',
              'created_at', 'started_at', 'finished_at', 'error')
    data = {key: getattr(run, key) for key in fields}
    if detail:
        data.update(result=run.result, preparation_minutes=run.preparation_minutes)
    return data


def project_data(project):
    return {key: getattr(project, key) for key in ('id', 'url', 'path', 'student_name')}


def create_app(settings=None):
    settings = settings or Settings.from_env()
    _, sessions = connect(settings)
    secure = settings.origin.startswith('https://')
    cookie = '__Host-mais_session' if secure else ('mais_local_session' if settings.local_loopback else 'mais_fixture_session')
    oauth = OAuthSessions(settings, sessions) if settings.oauth else None
    app = FastAPI(title='MAiS dynamická analýza', docs_url=None, redoc_url=None, openapi_url=None)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _error):
        return JSONResponse({'detail': 'Požiadavka nemá očakávaný formát.'}, status_code=422)

    @app.exception_handler(GitLabError)
    def gitlab_error(_request, error):
        return JSONResponse({'detail': str(error)}, status_code=error.status)

    @app.middleware('http')
    async def private_responses(request, call_next):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response

    def require_origin(request: Request):
        origins = {settings.origin}
        if settings.local_loopback:
            alternate = '127.0.0.1' if 'localhost' in settings.origin else 'localhost'
            origins.add(re.sub(r'^http://(?:localhost|127\.0\.0\.1)', f'http://{alternate}', settings.origin))
        if request.headers.get('origin') not in origins:
            raise HTTPException(403, 'Požiadavka musí pochádzať z portálu.')

    def teacher(request: Request):
        if oauth:
            raise HTTPException(404, 'Použi prihlásenie cez KPI FEI TUKE SSO.')
        key = request.cookies.get(cookie)
        if key and len(key) < 100:
            with sessions() as db:
                session = db.get(TeacherSession, digest(key))
                if session and session.expires_at > now():
                    return session.digest
        raise HTTPException(401, 'Prihlás sa do portálu.')

    def teacher_write(_origin=Depends(require_origin), session=Depends(teacher)):
        return session

    def sso_session(request):
        if not oauth:
            raise HTTPException(404, 'GitLab SSO nie je zapnuté.')
        return oauth.session(request.cookies.get(oauth.cookie))

    def course_user(request: Request):
        account = sso_session(request)
        with GitLab(settings) as gitlab:
            grant = oauth.grant(gitlab, account)
            course = Course(gitlab, grant['access_token'], account.user_id)
            yield course, account, grant

    def browser_access(request: Request):
        if oauth:
            yield from course_user(request)
        else:
            teacher(request)
            yield None

    def bound_id(db, project_id):
        gitlab_id = db.scalar(select(GitLabProject.gitlab_id).where(GitLabProject.project_id == project_id))
        if gitlab_id is None:
            raise HTTPException(404, 'Projekt sa nenašiel.')
        return gitlab_id

    def course_history(course, artifact, role):
        project_id = bind_project(sessions, course, artifact)
        with sessions.begin() as db:
            query = select(Run).options(defer(Run.result), defer(Run.result_digest)).where(Run.project_id == project_id)
            if role == 'student':
                query = query.where(Run.state == 'finished', Run.result.is_not(None))
            else:
                expire_leases(db)
            runs = [run_data(row) for row in db.scalars(query.order_by(desc(Run.created_at), desc(Run.id)))]
            activity = analysis_activity(db, [artifact.id]).get(artifact.id) if role == 'teacher' else None
        data = {**artifact.data(), 'runs': runs, 'history_pending': project_id is None}
        if role == 'teacher':
            data['activity'] = activity
        return data

    def runner(authorization: str = Header(default='')):
        scheme, _, token = authorization.partition(' ')
        if scheme != 'Bearer' or not compare_digest(token.encode(), settings.runner_token.encode()):
            raise HTTPException(401, 'Runner vyžaduje overenie.')

    def get_attempt(db, run_id, attempt, lock=False):
        query = select(Run).where(Run.id == run_id)
        run = db.scalar(query.with_for_update() if lock else query)
        if not run or not run.attempt or not compare_digest(run.attempt, attempt):
            raise HTTPException(409, 'Pokus už runner nevlastní.')
        return run

    def require_live(run, states=('running',)):
        if run.state not in states or run.lease_until <= now():
            raise HTTPException(409, 'Pokus už runner nevlastní.')

    @app.get('/api/health')
    def health():
        with sessions() as db:
            db.execute(text('SELECT 1 FROM cloud_runner_state WHERE id = 1'))
        return {'ok': True}

    @app.post('/api/login', dependencies=[Depends(require_origin)])
    def login(body: Login, request: Request, response: Response):
        if oauth:
            raise HTTPException(404, 'Použi prihlásenie cez KPI FEI TUKE SSO.')
        stamp = now()
        client = digest(request.client.host if request.client else 'unknown')
        key = secrets.token_urlsafe(32)
        with sessions.begin() as db:
            # Serialize first attempts for a client as well as updates to its counter.
            db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:client))'), {'client': client})
            item = db.get(LoginAttempt, client)
            if item and item.resets_at > stamp and item.count >= 8:
                raise HTTPException(429, 'Príliš veľa pokusov. Skús to o 15 minút.')
            try:
                PASSWORDS.verify(settings.password_hash, body.password)
                accepted = True
            except (VerificationError, InvalidHashError):
                accepted = False
            if accepted:
                previous = request.cookies.get(cookie)
                if previous:
                    db.execute(delete(TeacherSession).where(TeacherSession.digest == digest(previous)))
                if item:
                    db.delete(item)
                db.add(TeacherSession(digest=digest(key), expires_at=stamp + SESSION_TIME))
            elif item and item.resets_at > stamp:
                item.count += 1
            elif item:
                item.count, item.resets_at = 1, stamp + LOGIN_WINDOW
            else:
                db.add(LoginAttempt(client=client, count=1, resets_at=stamp + LOGIN_WINDOW))
        if not accepted:
            raise HTTPException(401, 'Nesprávne heslo.')
        response.set_cookie(
            cookie, key, max_age=int(SESSION_TIME.total_seconds()), secure=secure, httponly=True,
            samesite='strict', path='/',
        )
        return {'fixture_only': settings.fixture_only}

    @app.get('/api/auth/config')
    def auth_config():
        return {'gitlab': bool(oauth)}

    @app.get('/api/auth/gitlab/start')
    def oauth_start():
        if not oauth:
            raise HTTPException(404, 'GitLab SSO nie je zapnuté.')
        response = RedirectResponse('/', status_code=303)
        response.headers['Location'] = oauth.begin(response)
        return response

    @app.get('/api/auth/gitlab/callback')
    def oauth_callback(request: Request, state: str = '', code: str = '', error: str = ''):
        if not oauth:
            raise HTTPException(404, 'GitLab SSO nie je zapnuté.')
        attempt = oauth.consume(state, request.cookies.get(oauth.browser_cookie))
        fragment = '#/'
        if attempt and attempt.group_id:
            fragment = f'#/course/groups/{attempt.group_id}'
        elif attempt and attempt.project_id:
            fragment = f'#/course/projects/{attempt.project_id}'
        response = RedirectResponse('/?auth=failed' + fragment, status_code=303,
                                    headers={'Referrer-Policy': 'no-referrer'})
        if attempt:
            response.delete_cookie(oauth.browser_cookie, secure=oauth.secure, httponly=True, samesite='lax', path='/')
        if not attempt or not code or error:
            return response
        try:
            with GitLab(settings) as gitlab:
                oauth.complete(gitlab, attempt, code, request.cookies.get(oauth.cookie), response)
        except GitLabError:
            return response
        response.headers['Location'] = '/' + fragment
        return response

    @app.post('/api/auth/gitlab/repository/{project_id}', dependencies=[Depends(require_origin)])
    def oauth_repository(project_id: int, response: Response, access=Depends(course_user)):
        course, account, _ = access
        require_teacher(course, course.project(project_id))
        return {'authorize_url': oauth.begin(response, account, project_id=project_id)}

    @app.post('/api/logout', dependencies=[Depends(require_origin)])
    def logout(request: Request, response: Response):
        if oauth:
            oauth.logout(request.cookies.get(oauth.cookie), response)
            return {'ok': True}
        session = teacher(request)
        with sessions.begin() as db:
            db.execute(delete(TeacherSession).where(TeacherSession.digest == session))
        response.delete_cookie(cookie, path='/', secure=secure, httponly=True, samesite='strict')
        return {'ok': True}

    @app.get('/api/session')
    def session(request: Request):
        if oauth:
            account = sso_session(request)
            return {'fixture_only': False, 'gitlab': {'name': account.name, 'username': account.username}}
        teacher(request)
        return {'fixture_only': settings.fixture_only}

    @app.get('/api/course')
    def course_sections(access=Depends(course_user)):
        course, _, _ = access
        return {'groups': course.sections()}

    @app.get('/api/course/summary')
    def teacher_summary(access=Depends(course_user)):
        course, _, _ = access
        rosters = course.teaching_rosters()
        with sessions.begin() as db:
            return course_summary(db, rosters)

    def require_course_group(course, group_id):
        group = course.group(group_id)
        if not course.teaches(group):
            raise HTTPException(404, 'Cvičebná skupina sa nenašla.')
        return group

    @app.get('/api/course/groups/{group_id}')
    def course_group(group_id: int, access=Depends(course_user)):
        course, _, grant = access
        group = require_course_group(course, group_id)
        artifacts = list(course.roster(group))
        with sessions.begin() as db:
            expire_leases(db)
            projects = section_roster(db, artifacts)
            batch = group_progress(db, group_id, [artifact.id for artifact in artifacts])
        return {'name': group['name'], 'projects': projects, 'can_clone': 'read_repository' in grant['scopes'],
                'batch': batch}

    @app.get('/api/course/groups/{group_id}/results.csv')
    def export_group_results(group_id: int, access=Depends(course_user)):
        course, _, _ = access
        group = require_course_group(course, group_id)
        artifacts = list(course.roster(group))
        with sessions.begin() as db:
            expire_leases(db)
            content = group_csv(db, group, section_roster(db, artifacts))
        return Response(content, media_type='text/csv', headers={
            'Content-Disposition': f'attachment; filename="mais-{group_id}.csv"',
        })

    @app.get('/api/course/groups/{group_id}/commits')
    def course_group_commits(group_id: int, access=Depends(course_user)):
        course, _, _ = access
        group = require_course_group(course, group_id)
        return {'commits': course.main_commits(list(course.roster(group)))}

    @app.post('/api/course/groups/{group_id}/repository', dependencies=[Depends(require_origin)])
    def course_group_repository(group_id: int, response: Response, access=Depends(course_user)):
        course, account, _ = access
        require_course_group(course, group_id)
        return {'authorize_url': oauth.begin(response, account, group_id=group_id)}

    @app.post('/api/course/groups/{group_id}/runs', status_code=202, dependencies=[Depends(require_origin)])
    def course_group_start(group_id: int, access=Depends(course_user)):
        course, account, grant = access
        group = require_course_group(course, group_id)
        if 'read_repository' not in grant['scopes']:
            raise HTTPException(403, 'Na spustenie analýzy povoľ čítanie repozitára v GitLabe.')
        artifacts = list(course.roster(group))
        commits = course.main_commits(artifacts)
        with sessions.begin() as db:
            return enqueue_group(db, course, group_id, account, artifacts, commits)

    @app.post('/api/course/groups/{group_id}/runs/{batch_id}/cancel', dependencies=[Depends(require_origin)])
    def course_group_cancel(group_id: int, batch_id: str, access=Depends(course_user)):
        course, _, _ = access
        require_course_group(course, group_id)
        with sessions.begin() as db:
            return cancel_batch(db, group_id, batch_id)

    @app.get('/api/course/me')
    def course_student(access=Depends(course_user)):
        course, _, _ = access
        artifact, ambiguous = course.own_project()
        return {'project': course_history(course, artifact, 'student') if artifact else None, 'ambiguous': ambiguous}

    @app.get('/api/course/projects/{project_id}')
    def course_project(project_id: int, access=Depends(course_user)):
        course, _, grant = access
        artifact = require_teacher(course, course.project(project_id))
        group = course.group(artifact.section)
        return {**course_history(course, artifact, 'teacher'), 'main': course.main(artifact),
                'group': {'id': group['id'], 'name': group['name']}, 'can_clone': 'read_repository' in grant['scopes']}

    @app.post('/api/course/projects/{project_id}/runs', status_code=202, dependencies=[Depends(require_origin)])
    def course_start(project_id: int, body: StartMain, access=Depends(course_user)):
        course, account, grant = access
        artifact = require_teacher(course, course.project(project_id))
        latest = course.main(artifact)
        if not latest or latest['sha'] != body.sha:
            raise HTTPException(409, 'Commit na vetve main sa zmenil alebo už nie je dostupný. Skontroluj aktuálny stav.')
        if 'read_repository' not in grant['scopes']:
            raise HTTPException(403, 'Na spustenie analýzy povoľ čítanie repozitára v GitLabe.')
        bound = bind_project(sessions, course, artifact)
        preparation_id, _ = start_analysis(sessions, artifact, bound, account, body.sha)
        return {'id': preparation_id}

    @app.post('/api/preparations', status_code=202, dependencies=[Depends(teacher_write)])
    def prepare(body: Prepare):
        if body.fixture != settings.fixture_only:
            raise HTTPException(422, 'Tento portál je nastavený na iný typ projektov.')
        if body.fixture:
            url, path = 'fixture:mais-demo', 'mais-demo'
        else:
            try:
                url, path = project_url(body.url, settings.git_host, settings.git_group)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
        with sessions.begin() as db:
            project = db.scalar(select(Project).where(Project.url == url))
            student = project.student_name if project else body.student_name.strip()
            if body.fixture:
                student = 'Vzorový projekt'
            if not student:
                segments = path.split('/')
                label = segments[-2] if segments[-1] == 'artifacts' else segments[-1]
                student = re.sub(r'[._-]+', ' ', label).strip()[:160] or label[:160]
            item = Preparation(url=url, path=path, student_name=student, fixture=body.fixture,
                               state='queued_auto' if body.automatic else 'queued')
            db.add(item)
            db.flush()
            return preparation_data(item)

    @app.get('/api/preparations/{preparation_id}')
    def get_preparation(preparation_id: str, access=Depends(browser_access)):
        with sessions() as db:
            item = db.get(Preparation, preparation_id)
            if not item:
                raise HTTPException(404, 'Príprava sa nenašla.')
            if access:
                admission = db.get(GitLabPreparation, item.id)
                if not admission:
                    raise HTTPException(404, 'Príprava sa nenašla.')
                project_access(access[0], admission.gitlab_id, teacher_only=True)
                data = preparation_data(item)
                data['gitlab_id'] = admission.gitlab_id
                if item.state == 'used':
                    data['run_id'] = db.scalar(select(Run.id).where(Run.preparation_id == item.id))
                return data
            data = preparation_data(item)
            if item.state == 'used':
                data['run_id'] = db.scalar(select(Run.id).where(Run.preparation_id == item.id))
            if item.state != 'ready':
                return data
            previous = db.scalar(
                select(AdapterVersion).join(Project).join(Run, Run.adapter_id == AdapterVersion.id)
                .where(Project.url == item.url, Run.profile.in_(('functional', 'full')))
                .order_by(desc(AdapterVersion.created_at), desc(AdapterVersion.id)).limit(1)
            )
            if previous:
                data.update(adapter=adapter_for_form(decode_adapter(settings, previous.encrypted_json)),
                            saved_adapter_id=previous.id)
            elif item.fixture:
                example = PROJECT_ROOT / 'examples/semester/adapter.example.json'
                data['adapter'] = json.loads(example.read_text())
            return data

    @app.post('/api/preparations/{preparation_id}/cancel', dependencies=[Depends(require_origin)])
    def request_preparation_cancellation(preparation_id: str, access=Depends(browser_access)):
        with sessions.begin() as db:
            if not db.get(Preparation, preparation_id):
                raise HTTPException(404, 'Príprava sa nenašla.')
            if access:
                admission = db.get(GitLabPreparation, preparation_id)
                if not admission:
                    raise HTTPException(404, 'Príprava sa nenašla.')
                project_access(access[0], admission.gitlab_id, teacher_only=True)
            return {'state': cancel_preparation(db, preparation_id)}

    @app.post('/api/preparations/{preparation_id}/runs', status_code=201, dependencies=[Depends(teacher_write)])
    def start(preparation_id: str, body: Start):
        with sessions.begin() as db:
            item = db.scalar(select(Preparation).where(Preparation.id == preparation_id).with_for_update())
            if not item:
                raise HTTPException(404, 'Príprava sa nenašla.')
            previous = db.scalar(select(Run).where(Run.preparation_id == item.id))
            if previous:
                return run_data(previous)
            if item.state != 'ready' or item.ready_at < now() - timedelta(hours=DRAFT_HOURS):
                raise HTTPException(409, 'Priprav aktuálny commit projektu znova.')
            project = lock_project(db, item)
            if body.adapter.get('mode') in ('startup', 'automatic'):
                raise HTTPException(422, 'Automatické meranie sa pripravuje z odkazu.')
            if body.reuse_accounts_from:
                saved = db.get(AdapterVersion, body.reuse_accounts_from)
                if not project or not saved or saved.project_id != project.id:
                    raise HTTPException(422, 'Uložené testovacie účty sa nenašli.')
                if isinstance(body.adapter.get('login'), dict):
                    users = decode_adapter(settings, saved.encrypted_json).get('login', {}).get('users')
                    if not users:
                        raise HTTPException(422, 'Uložené testovacie účty sa nenašli.')
                    body.adapter['login']['users'] = users
            try:
                adapter = validate_adapter(body.adapter, item.discovery, settings.storage)
            except (ValueError, AttributeError, KeyError, TypeError) as error:
                hint = str(error) if type(error) is ValueError and len(str(error)) < 180 else ''
                raise HTTPException(422, hint or 'Skontroluj formát a povinné polia adaptéra.') from error
            run = enqueue_run(db, settings, item, project, adapter, body.profile, body.preparation_minutes)
            return run_data(run)

    @app.get('/api/dashboard', dependencies=[Depends(teacher)])
    def dashboard():
        with sessions.begin() as db:
            expire_leases(db)
            latest = select(Run.id).where(Run.project_id == Project.id).correlate(Project).order_by(
                desc(Run.created_at), desc(Run.id)).limit(1).scalar_subquery()
            projects = db.execute(
                select(Project, Run).options(defer(Run.result), defer(Run.result_digest))
                .outerjoin(Run, Run.id == latest).order_by(desc(Run.created_at))
            ).all()
            queued, running, finished = (
                db.scalar(select(func.count()).select_from(Run).where(Run.state.in_(states)))
                for states in (('queued',), RUN_OCCUPIES_SLOT, ('finished',))
            )
            return {
                'projects': [{**project_data(project), 'latest_run': run_data(run) if run else None}
                             for project, run in projects],
                'counts': {'queued': queued, 'running': running, 'finished': finished},
                'operations': {**queue_summary(db), 'portal_free_bytes': shutil.disk_usage(settings.storage).free},
            }

    @app.get('/api/projects/{project_id}', dependencies=[Depends(teacher)])
    def get_project(project_id: str):
        with sessions.begin() as db:
            expire_leases(db)
            project = db.get(Project, project_id)
            if not project:
                raise HTTPException(404, 'Projekt sa nenašiel.')
            runs = db.scalars(select(Run).options(defer(Run.result), defer(Run.result_digest))
                              .where(Run.project_id == project_id)
                              .order_by(desc(Run.created_at), desc(Run.id)))
            return {**project_data(project), 'runs': [run_data(run) for run in runs]}

    @app.get('/api/runs/{run_id}')
    def get_run(run_id: str, access=Depends(browser_access)):
        with sessions.begin() as db:
            expire_leases(db)
            run = db.get(Run, run_id)
            if not run:
                raise HTTPException(404, 'Beh sa nenašiel.')
            data = {**run_data(run, detail=True), 'project': project_data(db.get(Project, run.project_id))}
            if access:
                gitlab_id = bound_id(db, run.project_id)
                role = project_access(access[0], gitlab_id)
                data.update(gitlab_id=gitlab_id, viewer=role)
                if role == 'student':
                    if run.state != 'finished' or not run.result:
                        raise HTTPException(404, 'Výsledok analýzy sa nenašiel.')
                    data.update(preparation_minutes=None, error=None, progress=None)
                    return data
            data['progress'] = progress_data(db, run, now())
            return data

    @app.post('/api/runs/{run_id}/cancel', dependencies=[Depends(require_origin)])
    def request_run_cancellation(run_id: str, access=Depends(browser_access)):
        with sessions.begin() as db:
            run = db.get(Run, run_id)
            if not run:
                raise HTTPException(404, 'Beh sa nenašiel.')
            if access:
                project_access(access[0], bound_id(db, run.project_id), teacher_only=True)
            return {'state': cancel_run(db, run_id)}

    @app.get('/api/runs/{run_id}/journal')
    def get_journal(run_id: str, after: int = Query(default=0, ge=0, le=10_000), access=Depends(browser_access)):
        with sessions.begin() as db:
            expire_leases(db)
            run = db.get(Run, run_id)
            if not run:
                raise HTTPException(404, 'Beh sa nenašiel.')
            if access:
                project_access(access[0], bound_id(db, run.project_id), teacher_only=True)
            return {**journal_page(db, run_id, after, now()), 'active': run.state in ('queued', *RUN_OCCUPIES_SLOT)}

    @app.post('/api/runner/claim', dependencies=[Depends(runner)])
    def claim(body: Claim):
        with sessions.begin() as db:
            state = db.get(RunnerState, 1, with_for_update=True)
            state.last_seen, state.free_bytes = now(), body.free_bytes
            expire_leases(db)
            # Drain at a job boundary while keeping heartbeats and delivery live.
            if (settings.storage / 'pause-claims').exists():
                return None
            if body.free_bytes < MIN_FREE_BYTES or db.scalar(select(Run.id).where(Run.state.in_(RUN_OCCUPIES_SLOT)).limit(1)):
                return None
            run = db.scalar(select(Run).where(Run.state == 'queued')
                            .order_by(Run.created_at, Run.id).limit(1).with_for_update())
            if not run:
                return None
            run.state, run.phase, run.attempt, run.started_at = 'running', 'source', new_id(), now()
            run.lease_until = run.started_at + timedelta(seconds=LEASE_SECONDS)
            prep = db.get(Preparation, run.preparation_id)
            saved = db.get(AdapterVersion, run.adapter_id)
            return {
                'id': run.id, 'attempt': run.attempt, 'commit': run.commit, 'fixture': prep.fixture,
                'profile': run.profile, 'bundle_limit': BUNDLE_LIMIT,
                'adapter': decode_adapter(settings, saved.encrypted_json),
                'preparation_minutes': run.preparation_minutes,
            }

    @app.get('/api/runner/runs/{run_id}/source', dependencies=[Depends(runner)])
    def get_source(run_id: str, x_attempt: str = Header()):
        with sessions() as db:
            run = get_attempt(db, run_id, x_attempt)
            require_live(run)
            path = settings.bundle(run.preparation_id)
            if not path.is_file():
                raise HTTPException(404, 'Pripravený zdroj sa nenašiel.')
            return FileResponse(path, media_type='application/octet-stream', filename='submission.bundle')

    @app.post('/api/runner/runs/{run_id}/heartbeat', dependencies=[Depends(runner)])
    def heartbeat(run_id: str, body: Heartbeat, x_attempt: str = Header()):
        with sessions.begin() as db:
            state = db.get(RunnerState, 1, with_for_update=True)
            run = get_attempt(db, run_id, x_attempt, lock=True)
            require_live(run, RUN_OCCUPIES_SLOT)
            state.last_seen, state.free_bytes = now(), body.free_bytes
            run.lease_until = state.last_seen + timedelta(seconds=LEASE_SECONDS)
            if run.state == 'cancelling':
                return {'ok': True, 'cancel_requested': True}
            try:
                cursor = record_events(db, run, body, state.last_seen)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
        return {'ok': True, 'cursor': cursor}

    @app.post('/api/runner/runs/{run_id}/result', dependencies=[Depends(runner)])
    def result(run_id: str, body: Result, x_attempt: str = Header()):
        checksum = digest(json.dumps(body.model_dump(mode='json'), sort_keys=True, ensure_ascii=False))
        with sessions.begin() as db:
            run = get_attempt(db, run_id, x_attempt, lock=True)
            if run.state == 'cancelled' or (run.state == 'finished' and run.result_digest == checksum):
                return {'ok': True}
            require_live(run, RUN_OCCUPIES_SLOT)
            if run.state == 'cancelling':
                finish_cancellation(run)
                return {'ok': True}
            prep = db.get(Preparation, run.preparation_id)
            if (body.commit != run.commit or (body.quick and not prep.fixture)
                    or (body.outcome == 'prepared' and run.profile not in {'functional', 'startup', 'automatic'})
                    or (body.outcome == 'completed' and run.profile != 'full')):
                raise HTTPException(422, 'Karta nezodpovedá zadanému behu.')
            try:
                run.result = body.for_storage(prep.fixture or run.profile in {'startup', 'automatic'})
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            run.state, run.outcome = 'finished', body.outcome
            run.finished_at, run.result_digest = now(), checksum
        return {'ok': True}

    @app.post('/api/runner/runs/{run_id}/failure', dependencies=[Depends(runner)])
    def failure(run_id: str, body: WorkerFailure, x_attempt: str = Header()):
        with sessions.begin() as db:
            run = get_attempt(db, run_id, x_attempt, lock=True)
            if run.state in ('infrastructure_error', 'interrupted', 'cancelled'):
                return {'ok': True}
            require_live(run, RUN_OCCUPIES_SLOT)
            if run.state == 'cancelling':
                finish_cancellation(run)
                return {'ok': True}
            run.state = 'interrupted' if body.code == 'interrupted' else 'infrastructure_error'
            run.finished_at, run.error = now(), WORKER_ERRORS[body.code]
        return {'ok': True}

    return app
