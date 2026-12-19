"""Cloud regression tests. Persistent flow requires CLOUD_TEST_DATABASE_URL."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
from dataclasses import replace
from datetime import datetime, timedelta
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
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
    def test_expired_source_retains_the_automatic_preparation_issue(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from analysis.cloud.course_portal import analysis_activity

        db = Mock()
        item = SimpleNamespace(id='p', state='expired', discovery={'auto_issue': 'Missing FROM'})
        db.execute.return_value = [(7, item, None)]
        activity = analysis_activity(db, [7])[7]
        self.assertEqual(activity['state'], 'expired')
        self.assertEqual(activity['issue'], 'Missing FROM')

    def test_group_export_refreshes_only_changed_results(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from analysis.cloud.group_export import group_csv

        group = {'id': 42, 'name': 'Streda'}
        projects = [dict(student_name='Žiak, Ján', gitlab_id=i, path=str(i), web_url='', history_pending=False,
                         activity=None, latest_result={'id': str(i)}) for i in (1, 2)]

        def run(identifier, result):
            return SimpleNamespace(id=identifier, profile='automatic', commit='a' * 40, outcome='prepared',
                                   created_at=None, started_at=None, finished_at=None, result=result)

        first = run('1', {'processing_seconds': 5})
        second = run('2', {'trials': [{'phases': [{'phase': 'load', 'latency_p95_ms': 0.0}]}]})
        db = Mock()
        db.scalars.return_value = [first, second]
        before = list(csv.DictReader(StringIO(group_csv(db, group, projects))))
        self.assertEqual(before[0]['student_name'], 'Žiak, Ján')
        self.assertEqual(before[1]['trials[0].phases[0].latency_p95_ms'], '0.0')
        projects[0]['latest_result'] = {'id': '3'}
        db.scalars.return_value = [run('3', {'processing_seconds': 2, 'criteria': {'a': {'reason': '=1+2'}}}), second]
        after = list(csv.DictReader(StringIO(group_csv(db, group, projects))))
        self.assertEqual(after[0]['processing_seconds'], '2')
        self.assertEqual(after[0]['criteria.a.reason'], "'=1+2")
        self.assertEqual({key: after[1][key] for key in before[1]}, before[1])

    def test_reviewed_contract_is_pinned_and_cannot_override_compose(self):
        from analysis.cloud.auto_prepare import add_reviewed_contract

        with TemporaryDirectory() as tmp:
            registry = Path(tmp) / 'contracts.json'
            path, commit = 'group/project', 'a' * 40
            contract = {'scenario_id': 'reviewed', 'login': {'users': []}, 'read': {'path': '/course'}}
            registry.write_text(json.dumps({path: contract | {'commit': commit, 'port': 9999}}))
            launch = {'port': 8080, 'readiness': {'path': '/health/ready'}}
            add_reviewed_contract(launch, registry, path, 'b' * 40)
            self.assertNotIn('login', launch)
            add_reviewed_contract(launch, registry, path, commit)
            self.assertEqual(launch['scenario_id'], 'reviewed')
            self.assertEqual(launch['read'], contract['read'])
            self.assertEqual(launch['port'], 8080)

    def test_auto_compose_follows_default_filename_order_only_in_same_directory(self):
        from analysis.cloud.auto_prepare import startup_adapter

        names = ['docker-compose.yaml', 'docker-compose.yml', 'compose.yml', 'compose.yaml']
        while names:
            files = {'compose_files': names, 'env_examples': []}
            cfg, issue = startup_adapter(files, lambda *_: b'services: {api: {image: example}}')
            self.assertIsNone(issue)
            self.assertEqual(cfg['compose']['files'], [names.pop()])
        files['compose_files'] = ['a/compose.yaml', 'b/docker-compose.yml']
        self.assertIsNone(startup_adapter(files, lambda *_: self.fail())[0])

    def test_auto_compose_infers_only_unique_non_initializer_backend_build(self):
        from analysis.cloud.auto_prepare import startup_adapter

        build = b'{build: {context: ., dockerfile: backend/Dockerfile}}'
        files = {'compose_files': ['compose.yaml'], 'env_examples': []}
        for name in (b'web', b'ais'):
            source = b'services:\n  ' + name + b':\n    build: ./backend\n    depends_on: {init: {condition: service_completed_successfully}}\n  init: ' + build
            def read(path, limit):
                return source if path == 'compose.yaml' else b'FROM python'
            cfg, issue = startup_adapter(files, read)
            self.assertIsNone(issue)
            self.assertEqual(cfg['compose']['roles'], {name.decode(): 'backend', 'init': 'initializer'})
            source += b'\n  another: ' + build
            self.assertIsNone(startup_adapter(files, read)[0])
        source = b'services: {web: {build: ./frontend}}'
        self.assertIsNone(startup_adapter(files, read)[0])

    def test_auto_compose_selects_backend_profile_only_when_needed(self):
        from analysis.cloud.auto_prepare import startup_adapter

        source = b"""
services:
  frontend: {image: web}
  db: {image: postgres, profiles: [backend]}
  api: {image: api, profiles: [backend]}
  tools: {image: debug, profiles: [debug]}
"""
        files = {'compose_files': ['compose.yaml'], 'env_examples': []}
        cfg, issue = startup_adapter(files, lambda *_: source)
        self.assertIsNone(issue)
        self.assertEqual(cfg['compose']['profile'], 'backend')
        self.assertEqual(set(cfg['compose']['roles']), {'frontend', 'api', 'db'})
        cfg, _ = startup_adapter(files, lambda *_: source.replace(b'[backend]', b'[debug]'))
        self.assertIsNone(cfg)
        cfg, _ = startup_adapter(files, lambda *_: source + b'  server: {image: default}\n')
        self.assertNotIn('profile', cfg['compose'])
        self.assertEqual(set(cfg['compose']['roles']), {'frontend', 'server'})

    def test_auto_compose_selects_base_and_evidence_without_credentials(self):
        from analysis.cloud.auto_prepare import startup_adapter

        base = b'''
services:
  backend:
    build: ./backend
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8080/health/ready"]
  db: {image: postgres}
  optional:
    profiles: [test]
    build: ./missing
'''
        files = {'compose.yaml': base, 'backend/Dockerfile': b'FROM python:3.12\n'}
        discovery = {'compose_files': ['compose.yaml', 'compose.override.yaml', 'compose.paas.yaml'],
                     'env_examples': ['.env.example']}
        adapter, issue = startup_adapter(discovery, lambda path, limit: files[path])
        self.assertIsNone(issue)
        self.assertEqual(adapter['compose']['files'], ['compose.yaml'])
        self.assertEqual(adapter['compose']['roles'], {'backend': 'backend', 'db': 'database'})
        self.assertEqual(adapter['readiness']['path'], '/health/ready')
        self.assertEqual(adapter['port'], 8080)
        self.assertEqual(adapter['readiness']['host'], 'localhost')
        self.assertNotIn('login', adapter)

        files['backend/Dockerfile'] = b'# Not implemented'
        adapter, issue = startup_adapter(discovery, lambda path, limit: files[path])
        self.assertIsNone(adapter)
        self.assertIn('FROM', issue)
        self.assertIn('backend/Dockerfile', issue)
        self.assertIn('backend', issue)

    def test_auto_compose_accepts_declared_health_path_without_matching_a_prefix(self):
        from analysis.cloud.auto_prepare import startup_adapter

        files = {'compose_files': ['compose.yaml'], 'env_examples': []}
        for path, expected in (('/health/', 8000), ('/health', 8000), ('/health/reset', None)):
            source = f"services:\n  api:\n    healthcheck:\n      test: curl http://127.0.0.1:8000{path}"
            cfg, issue = startup_adapter(files, lambda *_: source.encode())
            self.assertIsNone(issue)
            self.assertEqual(cfg.get('port'), expected)
            if expected:
                self.assertEqual(cfg['readiness']['path'], path)

    def test_auto_compose_reads_a_bash_http_probe_on_its_local_descriptor(self):
        import yaml
        from analysis.cloud.auto_prepare import startup_adapter

        probe = ('exec 3<>/dev/tcp/127.0.0.1/8080\n'
                 "printf 'HEAD /health/ready HTTP/1.0\\r\\nHost: localhost\\r\\n\\r\\n' >&3\n"
                 'IFS= read -r status <&3\n')
        discovery = {'compose_files': ['compose.yaml'], 'env_examples': []}
        for script, expected_port in (
            (probe, 8080),
            (probe.replace('8080\n', '8080 && '), 8080),
            (probe.replace('8080\n', '8080 &&\n    '), 8080),
            (probe.replace('8080\n', '8080 || '), None),
            (probe.replace('>&3', '>&4'), None),
            (probe.replace('127.0.0.1', 'example.org'), None),
            (probe + 'curl -f http://localhost:9000/readyz\n', None),
        ):
            with self.subTest(script=script):
                document = {'services': {
                    'backend': {'healthcheck': {'test': ['CMD', '/bin/bash', '-ec', script]}},
                    'database': {'image': 'postgres:17'},
                }}
                source = yaml.safe_dump(document).encode()
                adapter, issue = startup_adapter(discovery, lambda path, limit: source)
                self.assertIsNone(issue)
                self.assertEqual(adapter.get('port'), expected_port)
                if expected_port:
                    self.assertEqual(adapter['readiness']['path'], '/health/ready')
                    self.assertEqual(adapter['readiness']['database_service'], 'database')

    def test_build_output_is_projected_before_process_exit(self):
        from threading import Event, Thread
        from analysis.performance.semester_compose import ComposeFailure, stream_build
        from analysis.performance.semester_config import protocol_config
        from analysis.performance.semester_progress import Progress

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            progress = Progress(root / 'journal.jsonl', protocol_config(quick=True), True)
            progress.task, progress.attempt = 'preflight', 1
            progress.stage('build')
            noticed = Event()
            build_line = progress.build_line

            def observe(line):
                build_line(line)
                if line.startswith(b'#12 DONE'):
                    noticed.set()

            progress.build_line = observe
            release = root / 'release'
            code = (
                'import sys,time,pathlib; '
                'print("#12 DONE password=sentinel-secret", flush=True)\n'
                'while not pathlib.Path(sys.argv[1]).exists(): time.sleep(0.02)\n'
                'print("#13 ERROR token=sentinel-secret", flush=True); sys.exit(7)'
            )
            failures = []

            def build():
                try:
                    stream_build([sys.executable, '-c', code, str(release)], 8, root / 'build.log', progress)
                except ComposeFailure as error:
                    failures.append(error)

            thread = Thread(target=build)
            thread.start()
            try:
                self.assertTrue(noticed.wait(5))
                self.assertTrue(thread.is_alive())
                self.assertIn('build_done', progress.path.read_text())
            finally:
                release.touch()
                thread.join()
            self.assertEqual(len(failures), 1)
            journal = progress.path.read_text()
            self.assertIn('"code":"build_exit","value":7', journal)
            self.assertNotIn('sentinel-secret', journal)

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

    def test_oauth_source_uses_the_confirmed_main_commit(self):
        from analysis.cloud.git_source import checkout_bundle, git, prepare_bundle

        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            first, _, _ = prepare_bundle(work, 'fixture:mais-demo', FIXTURE)
            original = work / 'repo'
            git('-C', original, 'branch', '-M', 'main')
            (original / 'later.txt').write_text('later commit')
            git('-C', original, 'add', 'later.txt')
            git('-C', original, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'Later')

            def local_git(*args, **kwargs):
                if args[0] == 'clone':
                    self.assertIn('--branch', args)
                    self.assertEqual(args[args.index('--branch') + 1], 'main')
                    return git(*args[:-2], original.as_uri(), args[-1], **kwargs, file_protocol=True)
                return git(*args, **kwargs)

            staging = work / 'remote-prep'
            staging.mkdir()
            with patch('analysis.cloud.git_source.git', side_effect=local_git):
                commit, _, bundle = prepare_bundle(staging, 'https://git.example.test/artifacts', expected_commit=first)
                invalid = work / 'unavailable'
                invalid.mkdir()
                with self.assertRaisesRegex(ValueError, 'Pripnutý commit'):
                    prepare_bundle(invalid, 'https://git.example.test/artifacts', expected_commit='d' * 40)
            checked_out = work / 'checkout'
            checkout_bundle(bundle, checked_out, commit)
            self.assertEqual(commit, first)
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

    def test_automatic_preparation_enqueues_startup_without_manual_adapter(self):
        from analysis.cloud.api import create_app
        from fastapi.testclient import TestClient

        self.login()
        draft = self.prepare(automatic=True)
        self.assertEqual(draft['state'], 'used')
        self.assertTrue(draft['discovery']['automatic'])
        pause = self.root / 'pause-claims'
        pause.touch()
        self.assertIsNone(self.claim())
        pause.unlink()
        job = self.claim()
        self.assertEqual(job['id'], draft['run_id'])
        self.assertEqual(job['commit'], draft['commit'])
        self.assertEqual(job['profile'], 'automatic')
        self.assertEqual(job['adapter']['mode'], 'automatic')
        self.assertNotIn('login', job['adapter'])

        # A saved Docker launch configuration never populates the optional full-analysis form.
        manual = self.prepare()
        self.assertNotIn('saved_adapter_id', manual)
        self.assertIn('login', manual['adapter'])

        with TestClient(create_app(replace(self.settings, fixture_only=False)), base_url=self.settings.origin) as client:
            client.cookies.update(self.client.cookies)
            client.headers['Origin'] = self.settings.origin
            queued = client.post('/api/preparations', json={
                'url': 'https://git.example.test/teaching/mais/group/test-student/artifacts', 'automatic': True,
            })
            self.assertEqual(queued.status_code, 202)
            self.assertEqual(queued.json()['student_name'], 'test student')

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

    def test_gitlab_roles_and_pinned_run_share_only_finished_results(self):
        from urllib.parse import parse_qs, unquote, urlsplit

        from cryptography.fernet import Fernet
        from fastapi.testclient import TestClient
        from httpx import Response

        from analysis.cloud.api import create_app
        from analysis.cloud.config import GitLabOAuth
        from analysis.cloud.db import GitLabSession, OAuthRequest, Run, now
        from analysis.cloud.gitlab import GitLab
        from analysis.cloud.preparer import claim, handle
        from analysis.performance.semester_report import MINIMUM, SUPPLEMENTARY

        settings = replace(self.settings, fixture_only=False, oauth=GitLabOAuth(
            'client-id', 'client-secret', Fernet(Fernet.generate_key()),
        ))
        app = create_app(settings)
        sha = 'a' * 40
        second_sha = 'b' * 40
        roles = {(10, 1): 20, (20, 2): 50, (20, 3): 20}
        groups = {10: {'id': 10, 'name': 'Section A', 'full_path': 'teaching/mais/a'},
                  20: {'id': 20, 'name': 'Section B', 'full_path': 'teaching/mais/b'}}
        artifact = {'id': 300, 'path_with_namespace': 'teaching/mais/a/student/artifacts',
                    'namespace': {'full_path': 'teaching/mais/a/student', 'name': 'Student'}}
        student_members = [{'id': 4, 'state': 'active', 'access_level': 40}]
        group_roster = [artifact]

        def upstream(_gitlab, method, path, *, missing=False, **kwargs):
            if path == '/oauth/token':
                body = kwargs['data']
                code = body.get('code')
                self.assertEqual(method, 'POST')
                self.assertEqual(kwargs['auth'], ('client-id', 'client-secret'))
                if code:
                    self.assertGreater(len(body['code_verifier']), 40)
                    user_id, access = code.split('-')
                else:
                    user_id, access = body['refresh_token'].split('-')
                return Response(200, json={
                    'scope': 'read_api read_repository' if access == 'repo' else 'read_api',
                    'access_token': user_id + '-' + access, 'refresh_token': user_id + '-' + access,
                    'expires_in': 7200,
                })
            user_id = int(kwargs['headers']['Authorization'].split()[1].split('-')[0])
            route = path.removeprefix('/api/v4').strip('/').split('/')
            if route == ['user']:
                return Response(200, json={'id': user_id, 'username': 'tester', 'name': 'Tester', 'state': 'active'})
            if route == ['groups']:
                return Response(200, json=list(groups.values()))
            if route[0] == 'groups' and route[1].isdigit():
                group = groups[int(route[1])]
                role = roles.get((group['id'], user_id))
                if len(route) == 2:
                    return Response(200, json=group)
                if route[2] == 'members':
                    return Response(200, json={'id': user_id, 'state': 'active', 'access_level': role}) if role else None
                if route[2] == 'projects' and role:
                    return Response(200, json=group_roster if group['id'] == 10 else [])
            if route[0] == 'groups':
                group = next(group for group in groups.values() if group['full_path'] == unquote(route[1]))
                return Response(200, json=group)
            if route == ['projects']:
                return Response(200, json=[artifact] if user_id in (1, 4) else [])
            if route == ['projects', '300'] and user_id in (1, 4):
                return Response(200, json=artifact)
            if route == ['projects', '300', 'members', '4'] and user_id == 4:
                return Response(200, json=student_members[0])
            if route == ['projects', '300', 'members']:
                return Response(200, json=student_members)
            if route == ['projects', '300', 'repository', 'branches', 'main'] and user_id in (1, 7):
                return Response(200, json={'commit': {'id': sha, 'title': 'Submission', 'committed_date': '2026-12-05T10:00:00Z'}}) if sha else None
            if route == ['projects', '301', 'repository', 'branches', 'main'] and user_id in (1, 7):
                return Response(200, json={'commit': {'id': second_sha, 'title': 'Second submission',
                                                      'committed_date': '2026-12-05T10:00:00Z'}})
            if missing:
                return None
            self.fail(f'Unexpected GitLab request: {route}')

        def client():
            browser = self.enterContext(TestClient(app, base_url=settings.origin, follow_redirects=False))
            browser.headers['Origin'] = settings.origin
            return browser

        def callback(browser, location, user, scope='read'):
            params = parse_qs(urlsplit(location).query)
            self.assertEqual(params['code_challenge_method'], ['S256'])
            response = browser.get('/api/auth/gitlab/callback', params={'state': params['state'][0], 'code': f'{user}-{scope}'})
            self.assertNotIn('auth=failed', response.headers['location'])
            return params['state'][0]

        self.enterContext(patch.object(GitLab, 'request', upstream))
        reviewer = client()
        begin = reviewer.get('/api/auth/gitlab/start')
        self.assertIn('HttpOnly', begin.headers['set-cookie'])
        state = callback(reviewer, begin.headers['location'], 1)
        self.assertIn('auth=failed', reviewer.get('/api/auth/gitlab/callback',
                                               params={'state': state, 'code': '5-read'}).headers['location'])
        expired = client()
        state = parse_qs(urlsplit(expired.get('/api/auth/gitlab/start').headers['location']).query)['state'][0]
        with self.sessions.begin() as db:
            db.query(OAuthRequest).one().expires_at = now() - timedelta(seconds=1)
        self.assertIn('auth=failed', expired.get('/api/auth/gitlab/callback',
                                               params={'state': state, 'code': '1-read'}).headers['location'])
        self.assertEqual(reviewer.get('/api/course').json()['groups'], [{'id': 10, 'name': 'Section A'}])
        self.assertEqual(reviewer.get('/api/course/groups/10').json()['projects'][0]['gitlab_id'], 300)
        group_path = '/api/course/groups/10'
        roster_row = reviewer.get(group_path).json()['projects'][0]
        self.assertIsNone(roster_row['activity'])
        self.assertIsNone(roster_row['latest_result'])
        self.assertEqual(reviewer.get(group_path + '/commits').json()['commits']['300']['main']['sha'], sha)
        self.assertEqual(reviewer.get('/api/course/groups/20/commits').status_code, 404)
        self.assertEqual(reviewer.get('/api/course/groups/20').status_code, 404)
        for user, authorized in ((2, [20]), (3, [20]), (5, [])):
            browser = client()
            callback(browser, browser.get('/api/auth/gitlab/start').headers['location'], user)
            self.assertEqual([row['id'] for row in browser.get('/api/course').json()['groups']], authorized)
            self.assertEqual(browser.get('/api/course/projects/300').status_code, 404)
        student = client()
        callback(student, student.get('/api/auth/gitlab/start').headers['location'], 4)
        own = student.get('/api/course/me').json()
        self.assertEqual(own['project']['gitlab_id'], 300)
        self.assertEqual(own['project']['runs'], [])
        student_members.append({'id': 6, 'state': 'active', 'access_level': 40})
        self.assertEqual(student.get('/api/course/me').json(), {'project': None, 'ambiguous': True})
        student_members.pop()
        endpoint = '/api/course/projects/300/runs'
        self.assertEqual(student.post(endpoint, json={'sha': sha}).status_code, 404)
        self.assertEqual(reviewer.post(endpoint, json={'sha': 'b' * 40}).status_code, 409)
        self.assertEqual(reviewer.post(endpoint, json={'sha': sha}).status_code, 403)
        permission = reviewer.post('/api/auth/gitlab/repository/300').json()
        state = parse_qs(urlsplit(permission['authorize_url']).query)['state'][0]
        denied = reviewer.get('/api/auth/gitlab/callback', params={'state': state, 'error': 'access_denied'})
        self.assertIn('auth=failed', denied.headers['location'])
        self.assertFalse(reviewer.get('/api/course/projects/300').json()['can_clone'])
        self.assertEqual(reviewer.post(group_path + '/runs').status_code, 403)
        self.assertEqual(student.post(group_path + '/runs').status_code, 404)
        group_consent = reviewer.post(group_path + '/repository').json()
        group_state = parse_qs(urlsplit(group_consent['authorize_url']).query)['state'][0]
        denied_group = reviewer.get('/api/auth/gitlab/callback', params={'state': group_state, 'error': 'access_denied'})
        self.assertEqual(denied_group.headers['location'], '/?auth=failed#/course/groups/10')
        permission = reviewer.post('/api/auth/gitlab/repository/300').json()
        callback(reviewer, permission['authorize_url'], 1, 'repo')
        with self.sessions.begin() as db:
            session = db.query(GitLabSession).filter_by(user_id=1).one()
            self.assertNotIn('1-repo', session.encrypted_grant)
        self.assertTrue(reviewer.get('/api/course/projects/300').json()['can_clone'])
        admitted = reviewer.post(endpoint, json={'sha': sha})
        self.assertEqual(admitted.status_code, 202)
        self.assertEqual(admitted.json(), reviewer.post(endpoint, json={'sha': sha}).json())
        self.assertEqual(reviewer.get(group_path).json()['projects'][0]['activity']['state'], 'queued')
        project_activity = reviewer.get('/api/course/projects/300').json()['activity']
        self.assertEqual((project_activity['state'], project_activity['id']), ('queued', admitted.json()['id']))
        preexisting = reviewer.get(group_path).json()['batch']
        self.assertEqual((preexisting['id'], preexisting['remaining']), (None, 1))
        self.assertIsNone(preexisting['eta'])

        def prepare(work, _url, fixture_source, *, expected_commit, username, secret):
            self.assertEqual((expected_commit, username, secret), (sha, 'oauth2', '1-repo'))
            self.assertIsNone(fixture_source)
            bundle = work / 'submission.bundle'
            bundle.write_bytes(b'fake bundle')
            return sha, {'compose_files': ['compose.yaml'], 'env_examples': []}, bundle

        with patch('analysis.cloud.preparer.prepare_bundle', side_effect=prepare), patch(
            'analysis.cloud.preparer.read_submission_file', side_effect=lambda _repo, _commit, path, _limit: (FIXTURE / path).read_bytes(),
        ):
            handle(settings, self.sessions, claim(self.sessions))
        draft = reviewer.get('/api/preparations/' + admitted.json()['id']).json()
        self.assertEqual(draft['state'], 'used', draft.get('error'))
        run_path = '/api/runs/' + draft['run_id']
        self.assertEqual(student.get(run_path).status_code, 404)
        self.assertEqual(student.get('/api/preparations/' + admitted.json()['id']).status_code, 404)
        self.assertEqual(student.get(run_path + '/journal').status_code, 404)
        self.assertEqual(student.post(run_path + '/cancel').status_code, 404)
        self.assertEqual(student.post('/api/preparations/' + admitted.json()['id'] + '/cancel').status_code, 404)
        job = self.claim()
        self.assertEqual(job['commit'], sha)
        headers = self.headers | {'X-Attempt': job['attempt']}
        card = {'schema_version': 1, 'commit': sha, 'analyzer_version': 'test', 'fingerprint': 'test',
                'quick': False, 'processing_seconds': 1, 'outcome': 'prepared', 'trials': [], 'environment': {},
                'criteria': {key: {'status': 'passed', 'reason': 'fixture verification'}
                             for key in MINIMUM | SUPPLEMENTARY}}
        self.assertEqual(self.client.post('/api/runner/runs/' + job['id'] + '/result', headers=headers, json=card).status_code, 200)
        roster_row = reviewer.get(group_path).json()['projects'][0]
        self.assertIsNone(roster_row['activity'])
        self.assertEqual(roster_row['latest_result']['id'], job['id'])
        student_result = student.get(run_path).json()
        self.assertEqual(student_result['viewer'], 'student')
        self.assertIsNone(student_result['progress'])
        self.assertEqual(student_result['result'], reviewer.get(run_path).json()['result'])
        secondary = {**artifact, 'id': 301, 'path_with_namespace': 'teaching/mais/a/second/artifacts',
                     'namespace': {'full_path': 'teaching/mais/a/second', 'name': 'Second'}}
        missing_main = {**artifact, 'id': 302, 'path_with_namespace': 'teaching/mais/a/third/artifacts',
                        'namespace': {'full_path': 'teaching/mais/a/third', 'name': 'Third'}}
        summary = reviewer.get('/api/course/summary').json()
        self.assertEqual(summary['groups'], [{'id': 10, 'name': 'Section A', 'total': 1, 'measured': 1}])
        self.assertEqual(summary['measured'], 1)
        self.assertEqual(summary['recent'][0]['id'], job['id'])
        self.assertTrue(summary['recent'][0]['finished_at'])
        self.assertEqual(student.get('/api/course/summary').json()['recent'], [])
        group_roster.extend([secondary, missing_main])
        self.assertEqual(reviewer.get('/api/course/summary').json()['total'], 3)
        export_path = group_path + '/results.csv'
        self.assertEqual(student.get(export_path).status_code, 404)
        self.assertEqual(reviewer.get('/api/course/groups/20/results.csv').status_code, 404)
        export = reviewer.get(export_path)
        self.assertIn('attachment', export.headers['content-disposition'])
        rows = list(csv.DictReader(StringIO(export.text)))
        self.assertEqual([row['gitlab_id'] for row in rows], ['300', '301', '302'])
        self.assertEqual(rows[0]['run_id'], job['id'])
        self.assertEqual(rows[0][f'criteria.{next(iter(MINIMUM))}.status'], 'passed')
        self.assertEqual(rows[1]['run_id'], '')
        self.assertEqual(rows[2]['outcome'], '')
        self.login()
        for _ in range(3):
            historic = self.prepare(automatic=True)
            historic_job = self.claim()
            self.assertEqual(historic_job['id'], historic['run_id'])
            historic_headers = self.headers | {'X-Attempt': historic_job['attempt']}
            self.assertEqual(self.client.post(f"/api/runner/runs/{historic_job['id']}/result", headers=historic_headers,
                                             json=card | {'commit': historic['commit'], 'quick': True}).status_code, 200)
            with self.sessions.begin() as db:
                sample = db.get(Run, historic_job['id'])
                sample.started_at = sample.finished_at - timedelta(seconds=120)
        earlier = self.prepare(automatic=True)
        batch = reviewer.post(group_path + '/runs')
        self.assertEqual(batch.status_code, 202)
        first, second, skipped = batch.json()['projects']
        self.assertEqual((first['gitlab_id'], first['state'], first['sha']), (300, 'queued', sha))
        self.assertEqual((second['gitlab_id'], second['state'], second['sha']), (301, 'queued', second_sha))
        self.assertEqual((skipped['gitlab_id'], skipped['state']), (302, 'no_main'))
        roles[10, 7] = 50
        owner = client()
        callback(owner, owner.get('/api/auth/gitlab/start').headers['location'], 7)
        consent = owner.post(group_path + '/repository').json()
        callback(owner, consent['authorize_url'], 7, 'repo')
        second_sha = 'c' * 40
        batch_id = batch.json()['batch_id']
        summary = owner.get(group_path).json()['batch']
        self.assertEqual((summary['id'], summary['state'], summary['remaining'], summary['total']),
                         (batch_id, 'running', 2, 2))
        self.assertIsNotNone(summary['started_at'])
        self.assertEqual(datetime.fromisoformat(summary['eta']) - datetime.fromisoformat(summary['observed_at']),
                         timedelta(minutes=6))
        self.assertEqual(owner.post(group_path + '/runs').status_code, 409)
        cancel = group_path + f'/runs/{batch_id}/cancel'
        self.assertEqual(student.post(cancel).status_code, 404)
        other_teacher = client()
        callback(other_teacher, other_teacher.get('/api/auth/gitlab/start').headers['location'], 2)
        self.assertEqual(other_teacher.post(cancel).status_code, 404)
        self.assertEqual(other_teacher.post(f'/api/course/groups/20/runs/{batch_id}/cancel').status_code, 404)
        self.assertEqual(owner.post(cancel, headers={'Origin': 'https://other.example'}).status_code, 403)
        self.assertEqual(owner.post(cancel).json()['state'], 'cancelled')
        self.assertEqual(owner.post(cancel).json()['state'], 'cancelled')
        self.assertIsNone(owner.get(group_path).json()['batch'])
        states = [row['activity']['state'] for row in owner.get(group_path).json()['projects'][:2]]
        self.assertEqual(states, ['cancelled', 'cancelled'])
        unrelated = self.claim()
        self.assertEqual(unrelated['id'], earlier['run_id'])
        unrelated_headers = self.headers | {'X-Attempt': unrelated['attempt']}
        self.assertEqual(self.client.post(f"/api/runner/runs/{unrelated['id']}/result", headers=unrelated_headers,
                                         json=card | {'commit': earlier['commit'], 'quick': True}).status_code, 200)
        fresh_batch = reviewer.post(group_path + '/runs').json()
        with patch('analysis.cloud.preparer.prepare_bundle', side_effect=prepare), patch(
            'analysis.cloud.preparer.read_submission_file', side_effect=lambda _repo, _commit, path, _limit: (FIXTURE / path).read_bytes(),
        ):
            handle(settings, self.sessions, claim(self.sessions))
        active_job = self.claim()
        self.assertEqual(active_job['commit'], sha)
        active_cancel = group_path + f"/runs/{fresh_batch['batch_id']}/cancel"
        self.assertEqual(reviewer.post(active_cancel).json()['state'], 'cancelling')
        self.assertEqual(reviewer.get(group_path).json()['batch']['state'], 'cancelling')
        self.assertIsNone(self.claim())
        active_headers = self.headers | {'X-Attempt': active_job['attempt']}
        heartbeat = self.client.post(f"/api/runner/runs/{active_job['id']}/heartbeat", headers=active_headers,
                                     json={'free_bytes': 10 * 1024**3})
        self.assertTrue(heartbeat.json()['cancel_requested'])
        self.assertEqual(self.client.post(f"/api/runner/runs/{active_job['id']}/failure", headers=active_headers,
                                         json={'code': 'interrupted'}).status_code, 200)
        self.assertIsNone(reviewer.get(group_path).json()['batch'])
        confirmed_sha, sha = sha, None
        self.assertIsNone(reviewer.get('/api/course/projects/300').json()['main'])
        self.assertEqual(reviewer.post(endpoint, json={'sha': confirmed_sha}).status_code, 409)
        roles.pop((10, 1))
        self.assertEqual(reviewer.get(run_path).status_code, 404)
        self.assertEqual(reviewer.post('/api/logout').status_code, 200)
        self.assertEqual(reviewer.get('/api/course').status_code, 401)

    def test_run_cancellation_holds_the_runner_slot_until_acknowledged(self):
        from concurrent.futures import ThreadPoolExecutor

        self.login()
        draft = self.prepare()
        first = self.schedule(draft).json()['id']
        second = self.schedule(self.prepare(), adapter=draft['adapter']).json()['id']
        third = self.schedule(self.prepare(), adapter=draft['adapter']).json()['id']
        with ThreadPoolExecutor(max_workers=2) as workers:
            claims = [job for job in workers.map(lambda _: self.claim(), range(2)) if job]
        self.assertEqual([job['id'] for job in claims], [first])
        job = claims[0]

        self.assertEqual(self.client.post(f'/api/runs/{second}/cancel').json()['state'], 'cancelled')
        self.assertEqual(self.client.post(f'/api/runs/{first}/cancel', headers={'Origin': 'https://other.example'}).status_code, 403)
        self.assertEqual(self.client.post(f'/api/runs/{first}/cancel').json()['state'], 'cancelling')
        self.assertIsNone(self.claim())
        route = f'/api/runner/runs/{first}'
        headers = self.headers | {'X-Attempt': job['attempt']}
        heartbeat = self.client.post(route + '/heartbeat', headers=headers, json={'free_bytes': 10 * 1024**3})
        self.assertEqual(heartbeat.status_code, 200)
        self.assertTrue(heartbeat.json()['cancel_requested'])
        self.assertIsNone(self.claim())
        self.assertEqual(self.client.post(route + '/failure', headers=headers, json={'code': 'interrupted'}).status_code, 200)
        self.assertEqual(self.client.get(f'/api/runs/{first}').json()['state'], 'cancelled')
        self.assertEqual(self.client.post(f'/api/runs/{first}/cancel').json()['state'], 'cancelled')
        self.assertEqual(self.claim()['id'], third)

    def test_cancelling_preparation_prevents_a_runner_job_from_being_published(self):
        from analysis.cloud.git_source import prepare_bundle
        from analysis.cloud.preparer import claim, handle

        self.login()
        pending = self.client.post('/api/preparations', json={'fixture': True, 'automatic': True}).json()
        endpoint = f"/api/preparations/{pending['id']}"
        source = claim(self.sessions)

        def prepare_then_cancel(*args, **kwargs):
            bundle = prepare_bundle(*args, **kwargs)
            self.assertEqual(self.client.post(endpoint + '/cancel').json()['state'], 'cancelled')
            return bundle

        with patch('analysis.cloud.preparer.prepare_bundle', side_effect=prepare_then_cancel):
            handle(self.settings, self.sessions, source)
        self.assertEqual(self.client.get(endpoint).json()['state'], 'cancelled')
        self.assertIsNone(self.claim())
        later = self.client.post('/api/preparations', json={'fixture': True, 'automatic': True}).json()
        self.assertEqual(self.client.post(f"/api/preparations/{later['id']}/cancel").json()['state'], 'cancelled')
        self.assertIsNone(claim(self.sessions))

    @unittest.skipUnless(os.getenv('PSI_SEMESTER_DOCKER') == '1', 'requires explicit Docker integration run')
    def test_runner_stops_and_cleans_live_docker_services_on_cancellation(self):
        from concurrent.futures import ThreadPoolExecutor
        import time

        from fastapi.testclient import TestClient

        from analysis.cloud.api import create_app
        from analysis.cloud.runner import handle

        self.login()
        draft = self.prepare()
        first = self.schedule(draft).json()['id']
        second = self.schedule(self.prepare(), adapter=draft['adapter']).json()['id']
        job = self.claim()
        self.assertEqual(job['id'], first)
        worker_root = self.root / 'worker'
        worker_root.mkdir()
        worker = self.enterContext(TestClient(create_app(self.settings), base_url=self.settings.origin, headers=self.headers))
        docker = ['docker', 'ps', '-q']

        def resources(command, label):
            output = subprocess.check_output([*command, '--filter', 'label=' + label], text=True, timeout=10)
            return set(output.splitlines())

        before = resources(docker, 'psi.semester.owner')
        with ThreadPoolExecutor(max_workers=1) as executor:
            running = executor.submit(handle, worker, job, worker_root, 'test', True, False)
            deadline = time.monotonic() + 120
            owners = set()
            try:
                while time.monotonic() < deadline and not running.done():
                    for container in resources(docker, 'psi.semester.owner') - before:
                        owner = subprocess.check_output(['docker', 'inspect', '--format',
                                                         '{{index .Config.Labels \"psi.semester.owner\"}}', container], text=True, timeout=10).strip()
                        if owner and any((worker_root / first / 'output').glob(f'runs/*/*{owner}')):
                            owners.add(owner)
                    if owners:
                        break
                    time.sleep(0.25)
                self.assertTrue(owners, f"No live test containers: {self.client.get(f'/api/runs/{first}').json()['state']}")
                self.assertEqual(self.client.post(f'/api/runs/{first}/cancel').json()['state'], 'cancelling')
                self.assertIsNone(self.claim())
            finally:
                if not running.done():
                    self.client.post(f'/api/runs/{first}/cancel')
                running.result(timeout=45)
        self.assertEqual(self.client.get(f'/api/runs/{first}').json()['state'], 'cancelled')
        for owner in owners:
            for command in (['docker', 'ps', '-aq'], ['docker', 'network', 'ls', '-q'], ['docker', 'volume', 'ls', '-q']):
                self.assertFalse(resources(command, 'psi.semester.owner=' + owner))
        self.assertEqual(self.claim()['id'], second)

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

    def test_journal_retries_gaps_progress_auth_and_retention(self):
        from fastapi.testclient import TestClient
        from sqlalchemy import func, select
        from analysis.cloud.db import Run, RunDiagnostic, now
        from analysis.cloud.preparer import maintenance

        self.login()
        run = self.schedule(self.prepare()).json()
        job = self.claim()
        headers = self.headers | {'X-Attempt': job['attempt']}
        endpoint = '/api/runner/runs/' + run['id'] + '/heartbeat'
        detail = '/api/runs/' + run['id']
        stamp = now().isoformat()
        plan = {'seq': 1, 'kind': 'plan', 'at': stamp, 'protocol': '1' * 64, 'planned_seconds': 100}
        step = {'seq': 2, 'kind': 'stage', 'at': stamp, 'phase': 'load', 'task': 'stages-1', 'attempt': 1,
                'percent': 40, 'next_percent': 50, 'duration_seconds': 60, 'planned_before': 10}
        diagnostic = {'seq': 3, 'kind': 'diagnostic', 'at': stamp, 'phase': 'load', 'task': 'stages-1',
                      'attempt': 1, 'code': 'k6_http_5xx', 'value': 2}

        def send(*events, identity=headers):
            return self.client.post(endpoint, headers=identity, json={'free_bytes': 10 * 1024**3, 'events': events})

        self.assertEqual(send(diagnostic).status_code, 422)
        self.assertEqual(send(plan, identity=self.headers | {'X-Attempt': 'wrong'}).status_code, 409)
        for _ in range(2):
            self.assertEqual(send(plan, step, diagnostic).json()['cursor'], 3)
        self.assertEqual(send(diagnostic | {'seq': 4, 'text': 'password=sentinel'}).status_code, 422)
        self.assertEqual(send(diagnostic | {'seq': 4, 'code': 'raw-secret'}).status_code, 422)
        status = self.client.get(detail).json()
        self.assertEqual(status['phase'], 'load')
        self.assertEqual(status['progress']['percent'], 40)
        self.assertIsNone(status['progress']['eta'])
        self.assertIsNotNone(status['progress']['phase_eta'])
        with TestClient(self.client.app, base_url=self.settings.origin) as guest:
            self.assertEqual(guest.get(detail + '/journal').status_code, 401)
        self.assertEqual([row['seq'] for row in self.client.get(detail + '/journal').json()['events']], [2, 3])
        incremental = self.client.get(detail + '/journal?after=2').json()
        self.assertEqual((incremental['cursor'], [row['code'] for row in incremental['events']]), (3, ['k6_http_5xx']))

        with self.sessions.begin() as db:
            db.get(RunDiagnostic, (run['id'], 3)).received_at = now() - timedelta(days=31)
            db.get(Run, run['id']).lease_until = now() - timedelta(seconds=1)
        ended = self.client.get(detail).json()
        self.assertEqual((ended['state'], ended['phase']), ('interrupted', 'load'))
        self.assertIsNone(ended['progress']['phase_eta'])
        page = self.client.get(detail + '/journal').json()
        self.assertFalse(page['active'])
        self.assertEqual([row['seq'] for row in page['events']], [2])
        maintenance(self.settings, self.sessions)
        with self.sessions.begin() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(RunDiagnostic)), 0)

    def test_eta_requires_three_matching_successes_and_hides_an_expired_estimate(self):
        from analysis.cloud.db import Run, RunProgress, now

        self.login()
        first = self.schedule(self.prepare(), profile='functional').json()
        stamp = now()
        protocol = '2' * 64
        for index in range(3):
            run = first
            if index:
                draft = self.prepare()
                run = self.schedule(draft, profile='functional', reuse_accounts_from=draft['saved_adapter_id']).json()
            with self.sessions.begin() as db:
                item = db.get(Run, run['id'])
                item.state, item.outcome = 'finished', 'prepared'
                item.started_at, item.finished_at = stamp - timedelta(seconds=140), stamp - timedelta(seconds=20)
                db.add(RunProgress(run_id=item.id, protocol=protocol, planned_seconds=0))
        draft = self.prepare()
        run = self.schedule(draft, profile='functional', reuse_accounts_from=draft['saved_adapter_id']).json()
        job = self.claim()
        stamp = now()
        plan = {'seq': 1, 'kind': 'plan', 'at': stamp.isoformat(), 'protocol': protocol, 'planned_seconds': 0}
        step = {'seq': 2, 'kind': 'stage', 'at': stamp.isoformat(), 'phase': 'build', 'task': 'preflight',
                'attempt': 1, 'percent': 20, 'next_percent': 30, 'duration_seconds': None, 'planned_before': 0}
        accepted = self.client.post('/api/runner/runs/' + run['id'] + '/heartbeat',
                                    headers=self.headers | {'X-Attempt': job['attempt']},
                                    json={'free_bytes': 10 * 1024**3, 'events': [plan, step]})
        self.assertEqual(accepted.status_code, 200)
        detail = '/api/runs/' + run['id']
        self.assertIsNotNone(self.client.get(detail).json()['progress']['eta'])
        with self.sessions.begin() as db:
            db.get(RunProgress, first['id']).protocol = '3' * 64
        self.assertIsNone(self.client.get(detail).json()['progress']['eta'])
        with self.sessions.begin() as db:
            db.get(RunProgress, first['id']).protocol = protocol
            db.get(Run, run['id']).started_at = now() - timedelta(seconds=180)
        self.assertIsNone(self.client.get(detail).json()['progress']['eta'])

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
