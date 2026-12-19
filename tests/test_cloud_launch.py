"""Regression cases for automatic local Compose launches."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analysis.cloud.auto_prepare import startup_adapter
from analysis.cloud.compose_policy import check_compose
from analysis.performance.semester_build_proxy import proxy_dockerfile
from analysis.performance.semester_compose import writable_sqlite_data
from analysis.performance.semester_config import UnsupportedSubmission


def discover(files):
    discovery = {'compose_files': [name for name in files if 'compose' in name],
                 'env_examples': [name for name in files if name.endswith('.example')]}
    cfg, issue = startup_adapter(discovery, lambda name, limit: files[name].encode())
    if issue:
        raise AssertionError(issue)
    return cfg['compose']


class LocalLaunchTests(unittest.TestCase):
    def test_select_complete_local_stack_but_not_partial_overlay(self):
        files = {'compose.yaml': 'services: {api: {image: prod}}',
                 'compose.local.yaml': 'services: {api: {ports: ["80:80"]}}',
                 'Dockerfile': 'FROM node'}
        self.assertEqual(discover(files)['files'], ['compose.yaml'])
        files['.env.example'] = 'COMPOSE_FILE=compose.yaml:compose.local.yaml'
        self.assertEqual(discover(files)['files'], ['compose.yaml', 'compose.local.yaml'])
        files['compose.local.yaml'] = 'services: {api: {build: .}, db: {image: postgres}}'
        self.assertEqual(discover(files)['files'], ['compose.local.yaml'])

    def test_root_context_for_nested_copy(self):
        files = {'docker-compose.yml': 'services: {backend: {build: ./backend}}',
                 'docker-compose.yaml': 'services: {api: {build: {context: ., dockerfile: backend/Dockerfile}}}',
                 'backend/Dockerfile': 'FROM node\nCOPY package.json ./backend/'}
        self.assertEqual(discover(files)['files'], ['docker-compose.yml'])
        files['backend/Dockerfile'] = 'FROM node\nCOPY backend/package.json ./backend/'
        self.assertEqual(discover(files)['files'], ['docker-compose.yaml'])

    def test_only_selected_services_and_literal_env(self):
        files = {'compose.yaml': 'services: {api: {image: api}, cas: {profiles: [cas], image: cas}, '
                 'tools: {profiles: [test], image: tools}}', '.env.example': 'COMPOSE_PROFILES=cas'}
        cfg = discover(files)
        self.assertEqual(cfg['profile'], 'cas')
        self.assertEqual(set(cfg['roles']), {'api', 'cas'})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = root / '.env'
            compose = root / 'compose.yaml'
            compose.write_text(files['compose.yaml'])
            env.write_text('COMPOSE_PROJECT_NAME=demo\nCOMPOSE_PROFILES=cas\nCOMPOSE_FILE=compose.yaml')
            check_compose(root, root, [compose], env, 'cas')
            for invalid in ['COMPOSE_FILE=../compose.yaml', 'COMPOSE_PROFILES=*', 'DOCKER_HOST=tcp://host',
                            'COMPOSE_PROFILES=test', 'COMPOSE_FILE=compose.yaml:extra.yml']:
                env.write_text(invalid)
                with self.assertRaises(UnsupportedSubmission):
                    check_compose(root, root, [compose], env, 'cas')

    def test_local_demo_does_not_activate_tests(self):
        cfg = discover({'compose.yaml': 'services: {db: {image: db}, api: {profiles: [local-demo], image: api}, '
                        'tests: {profiles: [test], image: tests}}'})
        self.assertEqual(cfg['profile'], 'local-demo')
        self.assertNotIn('tests', cfg['roles'])

    def test_inline_config_only(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            compose = root / 'compose.yaml'
            compose.write_text('configs: {sample: {content: "local"}}')
            check_compose(root, root, [compose], root / '.env')
            for key in ('configs', 'secrets'):
                compose.write_text(key + ': {sample: {content: "local", external: true}}')
                with self.assertRaises(UnsupportedSubmission):
                    check_compose(root, root, [compose], root / '.env')

    def test_sqlite_permissions_only_for_writable_data_directory(self):
        with TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            seed = data / 'seed.db'
            seed.write_bytes(b'other')
            bind = {'target': '/data'}
            self.assertFalse(writable_sqlite_data(data, bind))
            seed.write_bytes(b'SQLite format 3\x00')
            self.assertFalse(writable_sqlite_data(data, dict(bind, read_only=True)))
            self.assertFalse(writable_sqlite_data(data, {'target': '/app'}))
            self.assertTrue(writable_sqlite_data(data, bind))
            self.assertTrue(seed.stat().st_mode & 2)

    def test_gradle_and_maven_launcher_variants(self):
        for command in ('FROM eclipse-temurin:21-jdk-alpine\nRUN sh ./gradlew bootJar',
                        'FROM gradle:9.8.1-jdk25 AS build\nRUN --mount=type=cache,target=/cache ' + chr(92) + '\n    gradle bootJar',
                        "FROM eclipse-temurin:21-jdk\nRUN sed -i 's/\\r$//' mvnw && chmod +x mvnw && ./mvnw package"):
            updated, settings = proxy_dockerfile(command)
            self.assertTrue(settings)
            self.assertIn('JAVA_TOOL_OPTIONS', updated)
            if 'mvnw' in command:
                self.assertIn('./mvnw --global-settings', updated)

    def test_native_node_headers_are_build_only(self):
        source = 'FROM node:22-slim\nRUN npm install --prefix backend --omit=dev\nFROM custom\nRUN npm install --prefix ui .'
        updated, _ = proxy_dockerfile(source)
        self.assertEqual(updated.count('npm_config_nodedir=/usr/local'), 1)
        self.assertTrue(updated.endswith('RUN npm install --prefix ui .'))

    def test_worker_reuses_scoped_image_in_either_order(self):
        from analysis.performance.semester_compose import isolate_model
        from analysis.performance.semester_config import protocol_config

        with TemporaryDirectory() as tmp:
            services = {'worker': {'image': 'api:local', 'command': ['node', 'worker.js']},
                        'api': {'image': 'api:local', 'build': {'context': tmp}}}
            for order in (services, dict(reversed(list(services.items())))):
                model = isolate_model({'services': order}, Path(tmp), 'owned', {}, protocol_config())
                worker = model['services']['worker']
                self.assertEqual(worker['image'], 'psi-semester/owned:api')
                self.assertEqual(worker['pull_policy'], 'never')
                self.assertEqual(worker['command'], services['worker']['command'])

    def test_completed_initializer_ignores_inherited_http_health(self):
        from unittest.mock import patch
        from analysis.performance.semester_compose import ComposeFailure, ComposeProject
        from analysis.performance.semester_config import protocol_config

        cfg = {'compose': {'roles': {'init': 'initializer', 'api': 'backend'}}}
        project = ComposeProject(None, cfg, protocol_config(), '.', '.', 'owner')
        project.model = {'services': cfg['compose']['roles']}
        project.containers = {'init': '1', 'api': '2'}
        init = {'Running': False, 'ExitCode': 0, 'Health': {'Status': 'starting'}}
        project.states = lambda: {'init': init, 'api': {'Running': True}}
        with patch('analysis.performance.semester_compose.time') as clock:
            clock.monotonic.side_effect = range(100)
            project.wait_for_startup()
        init['ExitCode'] = 1
        with self.assertRaises(ComposeFailure):
            project.wait_for_startup()


class ReadinessDiscoveryTests(unittest.TestCase):
    def config(self, dockerfile, extra='', docs=''):
        files = {'compose.yaml': f"""services:
  backend:
    build: .
    depends_on: [store]
    {extra}
  store: {{image: postgres:17}}
  archive: {{image: mariadb}}
""", 'Dockerfile': dockerfile, 'README.md': docs}
        cfg, issue = startup_adapter({'compose_files': ['compose.yaml'], 'env_examples': []},
                                     lambda name, limit: files[name].encode())
        self.assertIsNone(issue)
        return cfg

    def test_final_stage_and_compose_override(self):
        check = 'FROM node\nHEALTHCHECK CMD curl http://localhost:3000/api/health'
        cfg = self.config(check)
        self.assertEqual(cfg['readiness']['database_service'], 'store')
        self.assertEqual(cfg['port'], 3000)
        self.assertNotIn('readiness', self.config(check + '\nFROM nginx'))
        self.assertNotIn('readiness', self.config(check, 'healthcheck: {disable: true}'))
        self.assertNotIn('readiness', self.config(check + '\nHEALTHCHECK NONE', 'ports: [3000]', '/health'))
        cfg = self.config(check, 'healthcheck: {test: [CMD, curl, "http://localhost:4000/readyz"]}')
        self.assertEqual(cfg['port'], 4000)

    def test_documented_hint_needs_unique_port_and_path(self):
        source = 'FROM node\nEXPOSE 8000'
        cfg = self.config(source, docs='GET /health/ready and /health')
        self.assertTrue(cfg['readiness']['documented'])
        self.assertEqual(cfg['readiness']['path'], '/health/ready')
        self.assertNotIn('readiness', self.config(source, docs='GET /health/delete'))
        self.assertNotIn('readiness', self.config(source, docs='/readyz or /ready'))
        self.assertNotIn('readiness', self.config(source, 'ports: [80, 90]', '/health'))

    def test_documented_response_requires_positive_evidence(self):
        from analysis.performance.semester_compose import healthy_response
        for body in ('ok', '{"status":"UP"}', '{"ready":true}'):
            self.assertTrue(healthy_response(body))
        for body in ('<html>ok</html>', '{}', '{"status":"ok","ready":false}', 'down'):
            self.assertFalse(healthy_response(body))
