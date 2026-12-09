"""One-time browser authorization requests and server-side GitLab sessions."""
from base64 import urlsafe_b64encode
from datetime import timedelta
from hashlib import sha256
from hmac import compare_digest
import json
import secrets
from urllib.parse import urlencode

from sqlalchemy import delete

from .db import GitLabSession, OAuthRequest, now
from .gitlab import GitLabError

CALLBACK = '/api/auth/gitlab/callback'
LOGIN_SCOPES = ('read_api',)
REPOSITORY_SCOPES = (*LOGIN_SCOPES, 'read_repository')
REQUEST_TIME = timedelta(minutes=10)
SESSION_TIME = timedelta(hours=12)


def digest(value):
    return sha256(value.encode()).hexdigest()


class OAuthSessions:
    def __init__(self, settings, sessions):
        self.settings, self.sessions = settings, sessions
        self.secure = settings.origin.startswith('https://')
        prefix = '__Host-' if self.secure else ''
        self.cookie = prefix + 'mais_gitlab_session'
        self.browser_cookie = prefix + 'mais_gitlab_request'

    def seal(self, grant):
        return self.settings.oauth.cipher.encrypt(json.dumps(grant).encode()).decode()

    def unpack(self, session):
        return json.loads(self.settings.oauth.cipher.decrypt(session.encrypted_grant))

    def session(self, key):
        with self.sessions() as db:
            session = db.get(GitLabSession, digest(key)) if key and len(key) < 100 else None
        if not session or session.expires_at <= now():
            raise GitLabError(401, 'Prihlás sa do portálu cez KPI FEI TUKE SSO.')
        return session

    def grant(self, gitlab, session):
        with self.sessions.begin() as db:
            current = db.get(GitLabSession, session.digest, with_for_update=True)
            if not current or current.expires_at <= now():
                raise GitLabError(401, 'Prihlás sa do portálu cez KPI FEI TUKE SSO.')
            grant = self.unpack(current)
            if grant['expires_at'] <= now().timestamp() + 15:
                grant = gitlab.token(grant['scopes'], grant_type='refresh_token', refresh_token=grant['refresh_token'])
                current.encrypted_grant = self.seal(grant)
            return grant

    def begin(self, response, session=None, *, project_id=None, group_id=None):
        state = secrets.token_urlsafe(32)
        browser = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip('=')
        with self.sessions.begin() as db:
            db.add(OAuthRequest(digest=digest(state), browser=digest(browser), verifier=verifier,
                                session_digest=session.digest if session else None, project_id=project_id, group_id=group_id,
                                expires_at=now() + REQUEST_TIME))
        response.set_cookie(self.browser_cookie, browser, max_age=int(REQUEST_TIME.total_seconds()),
                            secure=self.secure, httponly=True, samesite='lax', path='/')
        query = urlencode({
            'client_id': self.settings.oauth.client_id, 'redirect_uri': self.settings.origin + CALLBACK,
            'response_type': 'code', 'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256',
            'scope': ' '.join(REPOSITORY_SCOPES if session else LOGIN_SCOPES),
        })
        return 'https://' + self.settings.git_host + '/oauth/authorize?' + query

    def consume(self, state, browser):
        if not state or not browser or len(state) > 100 or len(browser) > 100:
            return None
        with self.sessions.begin() as db:
            attempt = db.get(OAuthRequest, digest(state), with_for_update=True)
            if not attempt or attempt.expires_at <= now() or not compare_digest(attempt.browser, digest(browser)):
                return None
            db.delete(attempt)
        return attempt

    def complete(self, gitlab, attempt, code, prior_cookie, response):
        scopes = REPOSITORY_SCOPES if attempt.session_digest else LOGIN_SCOPES
        grant = gitlab.token(scopes, grant_type='authorization_code', code=code, code_verifier=attempt.verifier)
        user = gitlab.get(grant['access_token'], '/user')
        if user.get('state') != 'active' or user.get('bot') or user.get('locked'):
            raise GitLabError(403, 'Tento účet GitLabu sa nemôže prihlásiť.')
        with self.sessions.begin() as db:
            if attempt.session_digest:
                current = db.get(GitLabSession, attempt.session_digest, with_for_update=True)
                if not current or current.expires_at <= now() or current.user_id != user['id']:
                    raise GitLabError(403, 'Autorizuj prístup pod tým istým účtom GitLabu.')
                current.encrypted_grant = self.seal(grant)
                return
            if prior_cookie and len(prior_cookie) < 100:
                db.execute(delete(GitLabSession).where(GitLabSession.digest == digest(prior_cookie)))
            key = secrets.token_urlsafe(32)
            db.add(GitLabSession(digest=digest(key), user_id=user['id'], username=user['username'],
                                 name=user['name'], encrypted_grant=self.seal(grant), expires_at=now() + SESSION_TIME))
        response.set_cookie(self.cookie, key, max_age=int(SESSION_TIME.total_seconds()),
                            secure=self.secure, httponly=True, samesite='lax', path='/')

    def logout(self, key, response):
        if key and len(key) < 100:
            with self.sessions.begin() as db:
                db.execute(delete(GitLabSession).where(GitLabSession.digest == digest(key)))
        response.delete_cookie(self.cookie, secure=self.secure, httponly=True, samesite='lax', path='/')
