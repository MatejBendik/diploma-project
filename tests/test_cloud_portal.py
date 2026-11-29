"""Cloud regression tests. Persistent flow requires CLOUD_TEST_DATABASE_URL."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

CLOUD_DEPS = all(importlib.util.find_spec(module) for module in (
    'argon2', 'cryptography', 'fastapi', 'httpx', 'psycopg', 'sqlalchemy', 'yaml',
))
DATABASE = os.getenv('CLOUD_TEST_DATABASE_URL')
ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'tests/fixtures/semester'
ADAPTER = ROOT / 'examples/semester/adapter.example.json'


@unittest.skipUnless(CLOUD_DEPS, 'requires [cloud-portal,cloud-runner]')
class SourceTests(unittest.TestCase):
    def test_canonical_url_matches_only_allowed_https_project(self):
        from analysis.cloud.contracts import project_url

        def convert(url):
            return project_url(url, 'git.example.test', 'teaching/mais')

        self.assertEqual(convert('https://GIT.example.test/teaching/mais/student/project.git/'),
                         ('https://git.example.test/teaching/mais/student/project.git', 'teaching/mais/student/project'))
        for url in (
            'http://git.example.test/teaching/mais/proj', 'https://other.example/teaching/mais/proj',
            'https://git.example.test/teaching/mais-other/proj', 'https://git.example.test/teaching/mais',
            'https://git.example.test/teaching/mais/%2e%2e/proj', 'https://git.example.test/teaching/mais/proj?token=x',
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                convert(url)

    def test_bundle_pins_head_even_if_original_repo_advances(self):
        from analysis.cloud.git_source import checkout_bundle, git, prepare_bundle

        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            commit, discovery, bundle = prepare_bundle(work, 'fixture:mais-demo', FIXTURE)
            original = work / 'repo'
            (original / 'later.txt').write_text('new commit')
            git('-C', original, 'add', 'later.txt')
            git('-C', original, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'Later')
            new_commit = git('-C', original, 'rev-parse', 'HEAD').decode().strip()
            self.assertNotEqual(commit, new_commit)
            checked_out = work / 'checkout'
            checkout_bundle(bundle, checked_out, commit)
            self.assertEqual(git('-C', checked_out, 'rev-parse', 'HEAD').decode().strip(), commit)
            self.assertEqual(git('-C', checked_out, 'remote').decode().strip(), '')
            self.assertEqual(discovery, {'compose_files': ['compose.yaml'], 'env_examples': ['.env.example']})
            self.assertFalse((checked_out / 'later.txt').exists())

    def test_cli_prepares_without_docker_and_rejects_modified_source_on_resume(self):
        from analysis.cloud.cli import main

        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as error:
            self.assertEqual(main(['--fixture', '--prepare', '--output', tmp]), 0)
            run, = Path(tmp).iterdir()
            self.assertTrue((run / 'adapter.json').is_file())
            self.assertFalse((run / 'results').exists())
            self.assertEqual(run.stat().st_mode & 0o077, 0)
            (run / 'source' / 'local-change.txt').write_text('not part of the prepared commit')
            self.assertEqual(main(['--resume', str(run)]), 1)
            self.assertIn('čistý pracovný strom', error.getvalue())

    def test_cloud_compose_rejects_unsupported_configuration_before_resolution(self):
        from analysis.cloud.compose_policy import check_compose
        from analysis.performance.semester_config import UnsupportedSubmission

        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            compose = root / 'compose.yaml'
            env = root / '.env'
            for document in (
                'include: [supplemental.yaml]\nservices: {}',
                'x-shared: &shared {include: [supplemental.yaml]}\n<<: *shared\nservices: {}',
                'services: {backend: {env_file: ../../other.env}}',
                'configs: {site: {file: /outside/config}}\nservices: {}',
            ):
                with self.subTest(document=document):
                    compose.write_text(document)
                    with self.assertRaises(UnsupportedSubmission):
                        check_compose(root, root, [compose], env)


@unittest.skipUnless(CLOUD_DEPS and DATABASE, 'requires optional cloud packages and a PostgreSQL test URL')
class PersistentFlowTests(unittest.TestCase):
    def setUp(self):
        from argon2 import PasswordHasher
        from cryptography.fernet import Fernet
        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine
        from sqlalchemy.engine import make_url

        from analysis.cloud.api import create_app
        from analysis.cloud.config import Settings
        from analysis.cloud.db import connect, migrate

        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.schema = 'test_cloud_' + uuid4().hex
        self.admin = create_engine(DATABASE)
        self.addCleanup(self.admin.dispose)
        self.addCleanup(self.drop_schema)
        with self.admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA {self.schema}')
        url = make_url(DATABASE).update_query_dict({'options': '-csearch_path=' + self.schema})
        self.settings = Settings(
            url, self.root, 'https://portal.example.test', PasswordHasher().hash('fixture-password'),
            'runner-token-for-private-regression-testing', Fernet(Fernet.generate_key()),
            True, 'git.example.test', 'teaching/mais',
        )
        self.engine, self.sessions = connect(self.settings)
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        self.client = TestClient(create_app(self.settings), base_url=self.settings.origin)
        self.client.headers['Origin'] = self.settings.origin
        self.addCleanup(self.client.close)
        self.headers = {'Authorization': 'Bearer ' + self.settings.runner_token}

    def drop_schema(self):
        with self.admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA {self.schema} CASCADE')

    def login(self):
        self.assertEqual(self.client.get('/api/dashboard').status_code, 401)
        self.assertEqual(self.client.post('/api/login', json={'password': 'wrong'}).status_code, 401)
        accepted = self.client.post('/api/login', json={'password': 'fixture-password'})
        self.assertEqual(accepted.status_code, 200)
        self.assertIn('HttpOnly', accepted.headers['set-cookie'])
        self.assertIn('Secure', accepted.headers['set-cookie'])

    def prepare(self, fixture=True, client=None, **kwargs):
        from analysis.cloud.preparer import claim, handle

        client = client or self.client
        result = client.post('/api/preparations', json={'fixture': fixture, **kwargs})
        self.assertEqual(result.status_code, 202)
        preparation = claim(self.sessions)
        self.assertEqual(preparation.id, result.json()['id'])
        handle(self.settings, self.sessions, preparation)
        return client.get('/api/preparations/' + preparation.id).json()

    def schedule(self, draft, adapter=None, **kwargs):
        return self.client.post('/api/preparations/' + draft['id'] + '/runs',
                                json={'adapter': adapter or draft['adapter'], **kwargs})

    def claim(self):
        response = self.client.post('/api/runner/claim', headers=self.headers, json={'free_bytes': 10 * 1024**3})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_portal_history_claim_commit_and_idempotent_completion(self):
        from analysis.performance.semester_report import MINIMUM, SUPPLEMENTARY

        self.login()
        self.assertEqual(self.client.post('/api/preparations', headers={'Origin': 'https://elsewhere.example'},
                                          json={'fixture': True}).status_code, 403)
        draft = self.prepare()
        self.assertEqual(draft['state'], 'ready')
        invalid = deepcopy(draft['adapter'])
        invalid['port'] = 99999
        self.assertEqual(self.schedule(draft, invalid).status_code, 422)
        created = self.schedule(draft, profile='functional')
        self.assertEqual(created.status_code, 201)
        run = created.json()
        self.assertEqual(run['commit'], draft['commit'])
        used = self.client.get('/api/preparations/' + draft['id']).json()
        self.assertEqual((used['state'], used['run_id']), ('used', run['id']))
        self.assertEqual(self.schedule(draft).json()['id'], run['id'])
        self.assertEqual(self.client.post('/api/runner/claim', json={'free_bytes': 10 * 1024**3}).status_code, 401)
        job = self.claim()
        self.assertIsNone(self.claim())
        self.assertEqual(job['id'], run['id'])
        headers = self.headers | {'X-Attempt': job['attempt']}
        endpoint = '/api/runner/runs/' + job['id']
        self.assertGreater(len(self.client.get(endpoint + '/source', headers=headers).content), 0)
        self.assertEqual(self.client.post(endpoint + '/heartbeat', headers=headers,
                                         json={'free_bytes': 10 * 1024**3, 'phase': 'functional'}).status_code, 200)
        self.assertEqual(self.client.get('/api/runs/' + job['id']).json()['phase'], 'functional')
        card = {
            'schema_version': 1, 'commit': draft['commit'], 'analyzer_version': 'test',
            'fingerprint': 'test-fingerprint', 'quick': True, 'processing_seconds': 1,
            'outcome': 'prepared', 'trials': [], 'environment': {},
            'criteria': {key: {'status': 'passed', 'reason': 'fixture verification'}
                         for key in MINIMUM | SUPPLEMENTARY},
        }
        wrong = self.client.post(endpoint + '/result', headers=headers, json=card | {'commit': 'a' * 40})
        self.assertEqual(wrong.status_code, 422)
        for _ in range(2):
            self.assertEqual(self.client.post(endpoint + '/result', headers=headers, json=card).status_code, 200)
        result = self.client.get('/api/runs/' + run['id']).json()
        self.assertEqual(result['outcome'], 'prepared')
        self.assertEqual(result['result']['commit'], draft['commit'])
        self.assertEqual(len(self.client.get('/api/projects/' + run['project_id']).json()['runs']), 1)
        next_draft = self.prepare()
        self.assertEqual(next_draft['adapter']['login']['users'], [])
        saved = next_draft['saved_adapter_id']
        self.assertEqual(self.schedule(next_draft, reuse_accounts_from=saved).status_code, 201)
        self.assertEqual(len(self.client.get('/api/projects/' + run['project_id']).json()['runs']), 2)
        self.assertEqual(self.client.post('/api/logout').status_code, 200)
        self.assertEqual(self.client.get('/api/dashboard').status_code, 401)

    def test_expired_runner_lease_finishes_as_interrupted(self):
        from analysis.cloud.db import Run, now

        self.login()
        draft = self.prepare()
        run = self.schedule(draft).json()
        job = self.claim()
        with self.sessions.begin() as db:
            db.get(Run, run['id']).lease_until = now() - timedelta(seconds=1)
        result = self.client.get('/api/runs/' + run['id']).json()
        self.assertEqual(result['state'], 'interrupted')
        rejected = self.client.get('/api/runner/runs/' + run['id'] + '/source',
                                   headers=self.headers | {'X-Attempt': job['attempt']})
        self.assertEqual(rejected.status_code, 409)

    def test_disallowed_and_inaccessible_private_projects(self):
        from fastapi.testclient import TestClient

        from analysis.cloud.api import create_app

        self.login()
        real = replace(self.settings, fixture_only=False)
        with TestClient(create_app(real), base_url=real.origin) as client:
            client.cookies.update(self.client.cookies)
            client.headers['Origin'] = real.origin
            foreign = client.post('/api/preparations', json={
                'url': 'https://other.example/teaching/mais/project', 'student_name': 'Testovací študent',
            })
            self.assertEqual(foreign.status_code, 422)
            token = self.root / 'git-token'
            token.write_text('fixture-token')
            with patch.dict(os.environ, CLOUD_GIT_USER='fixture-account', CLOUD_GIT_TOKEN_FILE=str(token)), \
                    patch('analysis.cloud.preparer.prepare_bundle', side_effect=subprocess.CalledProcessError(128, 'git')):
                draft = self.prepare(False, client, url='https://git.example.test/teaching/mais/project',
                                     student_name='Testovací študent')
            self.assertEqual(draft['state'], 'failed')
            self.assertNotIn('fixture-token', draft['error'])
