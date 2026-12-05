"""Configuration for the portal and its repository preparation service."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

BUNDLE_LIMIT = 100 * 1024**2
RESULT_LIMIT = 4 * 1024**2
LEASE_SECONDS = 60
DRAFT_HOURS = 24
MIN_FREE_BYTES = 5 * 1024**3


def build_proxy_available():
    value = os.getenv('PSI_CLOUD_BUILD_PROXY', '')
    if not value:
        return False
    address = urlsplit(value)
    if (address.scheme != 'http' or not address.hostname or address.username is not None
            or address.password is not None or address.path not in ('', '/')
            or address.query or address.fragment):
        raise ValueError('Build proxy musí byť lokálna HTTP adresa bez prihlasovacích údajov.')
    return True


def rootless_with_limits(info):
    return ('name=rootless' in info.get('SecurityOptions', [])
            and str(info.get('CgroupVersion')) == '2' and info.get('CgroupDriver') == 'systemd')


@dataclass(frozen=True)
class GitLabOAuth:
    client_id: str
    client_secret: str
    cipher: Fernet


@dataclass(frozen=True)
class Settings:
    database: str
    storage: Path
    origin: str
    password_hash: str
    runner_token: str
    adapter_cipher: Fernet
    fixture_only: bool
    git_host: str
    git_group: str
    local_loopback: bool = False
    oauth: GitLabOAuth | None = None

    @classmethod
    def from_env(cls):
        fixture = os.getenv('CLOUD_FIXTURE_ONLY', '0') == '1'
        origin = os.environ['CLOUD_ORIGIN'].rstrip('/')
        address = urlsplit(origin)
        local = os.getenv('CLOUD_LOCAL_LOOPBACK') == '1'
        loopback = address.scheme == 'http' and address.hostname in {'localhost', '127.0.0.1'}
        if local and not loopback:
            raise ValueError('CLOUD_LOCAL_LOOPBACK requires an HTTP loopback origin')
        if address.scheme != 'https' and not (
            (fixture or local) and loopback
        ):
            raise ValueError('CLOUD_ORIGIN must use HTTPS outside a local fixture')
        if not address.hostname or address.path or address.query or address.fragment or address.username is not None or address.password is not None:
            raise ValueError('CLOUD_ORIGIN must be an origin without a path')
        git_host = os.getenv('CLOUD_GIT_HOST', '').lower()
        git_group = os.getenv('CLOUD_GIT_GROUP', '').strip('/')
        if not fixture and (not git_host or not git_group):
            raise ValueError('Configure CLOUD_GIT_HOST and CLOUD_GIT_GROUP for real projects')
        client_id = os.getenv('CLOUD_GITLAB_CLIENT_ID')
        client_secret = os.getenv('CLOUD_GITLAB_CLIENT_SECRET')
        oauth = None
        if client_id or client_secret:
            if fixture or not client_id or not client_secret or not re.fullmatch(r'[a-z0-9.-]+', git_host):
                raise ValueError('GitLab OAuth requires both credentials, a GitLab host and real projects')
            oauth = GitLabOAuth(client_id, client_secret, Fernet(os.environ['CLOUD_GITLAB_TOKEN_KEY'].encode()))
        password_hash = os.getenv('CLOUD_PASSWORD_HASH', '')
        token = os.environ['CLOUD_RUNNER_TOKEN']
        if len(token) < 32 or (not oauth and not password_hash.startswith('$argon2id$')):
            raise ValueError('Configure a random runner token and either GitLab OAuth or an Argon2id password hash')
        return cls(
            os.environ['CLOUD_DATABASE_URL'], Path(os.environ['CLOUD_STORAGE']).resolve(),
            origin, password_hash, token, Fernet(os.environ['CLOUD_ADAPTER_KEY'].encode()),
            fixture, git_host, git_group, local, oauth,
        )

    def bundle(self, preparation_id):
        return self.storage / f'{preparation_id}.bundle'
