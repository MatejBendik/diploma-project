"""GitLab OAuth and course permissions, evaluated as the signed-in user."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import httpx

from .contracts import SHA, project_url

REPORTER = 20
MAINTAINER = 40


class GitLabError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class GitLab:
    def __init__(self, settings):
        self.settings = settings
        self.http = httpx.Client(base_url='https://' + settings.git_host, timeout=8)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.http.close()

    def request(self, method, path, *, missing=False, **kwargs):
        try:
            response = self.http.request(method, path, **kwargs)
        except httpx.RequestError:
            raise GitLabError(503, 'Školský GitLab je dočasne nedostupný.') from None
        if response.status_code in {403, 404} and missing:
            return None
        if response.status_code in {400, 401, 403} and path == '/oauth/token':
            raise GitLabError(401, 'Platnosť autorizácie GitLabu vypršala. Prihlás sa znova.')
        if response.status_code == 401:
            raise GitLabError(401, 'Školský GitLab odmietol reláciu. Prihlás sa znova.')
        if response.status_code in {403, 404}:
            raise GitLabError(404, 'GitLab záznam nie je dostupný.')
        if response.status_code == 429:
            raise GitLabError(503, 'GitLab dočasne obmedzil počet požiadaviek. Skús to znova.')
        if not response.is_success:
            raise GitLabError(503, 'Školský GitLab nedokončil požiadavku.')
        return response

    def token(self, required_scopes, **data):
        oauth = self.settings.oauth
        response = self.request('POST', '/oauth/token', auth=(oauth.client_id, oauth.client_secret),
                                data={'redirect_uri': self.settings.origin + '/api/auth/gitlab/callback', **data})
        try:
            value = response.json()
            scopes = value['scope'].split()
            access, refresh = value['access_token'], value['refresh_token']
            lifetime = int(value['expires_in'])
            if not set(required_scopes).issubset(scopes) or not access or not refresh or lifetime <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError):
            raise GitLabError(502, 'GitLab neposkytol požadovaný prístup.') from None
        return {'access_token': access, 'refresh_token': refresh, 'scopes': scopes,
                'expires_at': (datetime.now(timezone.utc) + timedelta(seconds=lifetime)).timestamp()}

    def get(self, token, path, *, missing=False, params=None):
        response = self.request('GET', '/api/v4' + path, missing=missing, params=params,
                                headers={'Authorization': 'Bearer ' + token})
        return response.json() if response is not None else None

    def pages(self, token, path, *, missing=False, **params):
        page = 1
        while True:
            response = self.request('GET', '/api/v4' + path, missing=missing,
                                    params={**params, 'page': page, 'per_page': 100},
                                    headers={'Authorization': 'Bearer ' + token})
            if response is None:
                return
            rows = response.json()
            yield from rows
            if len(rows) < 100 and not response.headers.get('X-Next-Page'):
                return
            page += 1


def active(member):
    if not member or member.get('state') != 'active' or member.get('membership_state', 'active') != 'active':
        return False
    expires = member.get('expires_at')
    return not expires or expires > date.today().isoformat()


@dataclass(frozen=True)
class Artifact:
    id: int
    path: str
    student_name: str
    section: str
    url: str
    web_url: str

    def data(self):
        return {'gitlab_id': self.id, 'path': self.path, 'student_name': self.student_name, 'web_url': self.web_url}


class Course:
    def __init__(self, gitlab, token, user_id):
        self.gitlab, self.token, self.user_id = gitlab, token, user_id
        self.root = gitlab.settings.git_group.split('/')

    def group(self, group_id):
        group = self.gitlab.get(self.token, '/groups/' + quote(str(group_id), safe=''), missing=True,
                                params={'with_projects': 'false'})
        if group and group['full_path'].split('/')[:-1] == self.root:
            return group
        return None

    def teaches(self, group):
        if not group:
            return False
        member = self.gitlab.get(self.token, f"/groups/{group['id']}/members/all/{self.user_id}", missing=True)
        return bool(active(member) and member['id'] == self.user_id and member['access_level'] >= REPORTER)

    def teaching_groups(self):
        groups = self.gitlab.pages(self.token, '/groups', min_access_level=REPORTER)
        return [group for group in groups
                if group['full_path'].split('/')[:-1] == self.root and self.teaches(group)]

    def sections(self):
        return [{'id': group['id'], 'name': group['name']} for group in self.teaching_groups()]

    def teaching_rosters(self):
        groups = self.teaching_groups()
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(zip(groups, pool.map(lambda group: list(self.roster(group)), groups)))

    def artifact(self, data):
        if not data:
            return None
        path = data['path_with_namespace']
        parts = path.split('/')
        if parts[:-3] != self.root or parts[-1] != 'artifacts':
            return None
        namespace = data['namespace']
        if namespace['full_path'] != '/'.join(parts[:-1]):
            return None
        url, _ = project_url(f'https://{self.gitlab.settings.git_host}/{path}', self.gitlab.settings.git_host,
                             self.gitlab.settings.git_group)
        return Artifact(data['id'], path, namespace['name'], '/'.join(parts[:-2]), url, url.removesuffix('.git'))

    def project(self, project_id):
        return self.artifact(self.gitlab.get(self.token, f'/projects/{project_id}', missing=True))

    def roster(self, group):
        for row in self.gitlab.pages(self.token, f"/groups/{group['id']}/projects",
                                     include_subgroups='true', with_shared='false'):
            artifact = self.artifact(row)
            if artifact and artifact.section == group['full_path']:
                yield artifact

    def own_project(self):
        owned = {}
        for row in self.gitlab.pages(self.token, '/projects', membership='true', min_access_level=MAINTAINER,
                                     search='artifacts'):
            artifact = self.artifact(row)
            if not artifact:
                continue
            # A visible or inherited role is insufficient to identify the student.
            member = self.gitlab.get(self.token, f'/projects/{artifact.id}/members/{self.user_id}', missing=True)
            if not active(member) or member['id'] != self.user_id or member['access_level'] != MAINTAINER:
                continue
            maintainers = {row['id'] for row in self.gitlab.pages(self.token, f'/projects/{artifact.id}/members')
                           if active(row) and row['access_level'] == MAINTAINER}
            owned[artifact.id] = artifact
            if len(owned) > 1 or maintainers != {self.user_id}:
                return None, True
        return next(iter(owned.values()), None), False

    def main(self, artifact):
        branch = self.gitlab.get(self.token, f'/projects/{artifact.id}/repository/branches/main', missing=True)
        if not branch:
            return None
        commit = branch['commit']
        sha = commit['id']
        if not SHA.fullmatch(sha):
            raise GitLabError(502, 'GitLab vrátil neplatný commit.')
        return {'sha': sha, 'title': commit['title'], 'date': commit['committed_date'],
                'web_url': f'{artifact.web_url}/-/commit/{sha}'}

    def main_commits(self, artifacts):
        def resolve(artifact):
            try:
                main = self.main(artifact)
            except GitLabError as error:
                if error.status == 401:
                    raise
                return artifact.id, {'state': 'unavailable', 'main': None}
            return artifact.id, {'state': 'available' if main else 'no_main', 'main': main}

        with ThreadPoolExecutor(max_workers=5) as pool:
            return dict(pool.map(resolve, artifacts))

    def has_commit(self, artifact, sha):
        if not SHA.fullmatch(sha):
            return False
        commit = self.gitlab.get(self.token, f'/projects/{artifact.id}/repository/commits/{sha}', missing=True)
        return bool(commit and commit['id'] == sha)
