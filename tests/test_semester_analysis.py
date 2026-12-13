"""Contracts, scoring evidence, instrument validity and resumability of semester pilots."""
import copy
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from analysis.paths import PROJECT_ROOT
from analysis.performance.core import atomic_json
from analysis.performance.semester_config import (UnsupportedSubmission, inside, load_adapter,
                                                  load_manifest, protocol_config, snapshot)
from analysis.performance.semester_compose import (ComposeProject, cleanup_owned, isolate_model,
                                                   docker_environment)
from analysis.performance.semester_measure import functional_result, summarize
from analysis.performance.semester_report import MINIMUM, SUPPLEMENTARY, compliance, criterion, export_reports
from analysis.run_semester_analysis import main_run, run_project, apply_preflight


ADAPTER = PROJECT_ROOT / 'examples/semester/adapter.example.json'


class InputTests(unittest.TestCase):
    def test_backend_profile_is_resolved_before_isolation(self):
        cfg = {'mode': 'automatic', 'compose': {'profile': 'backend', 'files': ['compose.yaml'],
               'roles': {'web': 'frontend', 'api': 'backend'}, 'env_files': []}}
        model = {'services': {'web': {'image': 'web'}, 'api': {'image': 'api', 'profiles': ['backend']},
                              'tools': {'image': 'debug', 'profiles': ['debug']}}}
        with tempfile.TemporaryDirectory() as tmp, patch('analysis.performance.semester_compose.execute') as execute:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src/compose.yaml').write_text('services: {}')
            execute.return_value.stdout = json.dumps(model)
            project = ComposeProject(None, cfg, protocol_config(), root / 'src', root, 'psi-sem-12345678901234567890')
            project.prepare()
            args = execute.call_args.args[0]
            self.assertEqual(args[args.index('--profile') + 1], 'backend')
            self.assertEqual(set(project.model['services']), {'api', 'web'})
            self.assertNotIn('profiles', project.model['services']['api'])

    def test_adapter_accepts_bearer_and_cookie_but_not_unknown_auth(self):
        cfg = load_adapter(ADAPTER)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'adapter.json'
            cfg['login'].update(mode='cookie', cookie_names=['session'])
            atomic_json(path, cfg)
            self.assertEqual(load_adapter(path)['login']['mode'], 'cookie')
            cfg['login']['mode'] = 'oauth-browser'
            atomic_json(path, cfg)
            with self.assertRaises(UnsupportedSubmission):
                load_adapter(path)

    def test_paths_protocols_and_diagnostic_variants_are_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                inside(root, '../escape')
            protocol = root / 'protocol.json'
            for value in ({'rates': [0]}, {'repetitions': 1.5}, {'unknown': 1}, {'rates': [1, 1]}, {'backend_memory': 'invalid'}):
                atomic_json(protocol, value)
                with self.assertRaises(ValueError):
                    protocol_config(protocol)
            manifest = root / 'manifest.json'
            atomic_json(manifest, {'schema_version': 1, 'projects': [{'project_id': 'student', 'source': '.',
                       'preparation': {'interventions': ['repaired schema']}}]})
            with self.assertRaises(ValueError):
                load_manifest(manifest)

    def test_git_snapshot_uses_head_not_uncommitted_files_and_keeps_env_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'source'; source.mkdir()
            subprocess.run(['git', 'init', '-q', str(source)], check=True)
            (source / 'app.py').write_text('committed')
            (source / 'theme' / 'login').mkdir(parents=True)
            (source / 'theme' / 'login' / 'template.ftl').write_text('tracked template')
            (source / '.env').write_text('PRIVATE=secret')
            (source / '.env.example').write_text('LOCAL=example')
            subprocess.run(['git', '-C', str(source), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(source), '-c', 'user.name=Test', '-c', 'user.email=test@invalid',
                            'commit', '-qm', 'fixture'], check=True)
            (source / 'app.py').write_text('uncommitted')
            (source / 'untracked').write_text('must not appear')
            previous_umask = os.umask(0o077)
            try:
                info = snapshot(source, root / 'copy')
            finally:
                os.umask(previous_umask)
            self.assertEqual((root / 'copy').stat().st_mode & 0o777, 0o700)
            self.assertEqual((root / 'copy/theme/login').stat().st_mode & 0o005, 0o005)
            self.assertTrue(info['source_dirty'])
            self.assertEqual((root / 'copy/app.py').read_text(), 'committed')
            self.assertTrue((root / 'copy/.env.example').exists())
            self.assertFalse((root / 'copy/.env').exists())
            self.assertFalse((root / 'copy/untracked').exists())


class IsolationTests(unittest.TestCase):
    def model(self, root):
        return {'services': {'api': {'build': {'context': str(root)}, 'ports': [{'target': 80, 'published': '80'}],
                                    'container_name': 'student-api', 'command': ['python', 'app.py']}},
                'networks': {'default': {}}, 'volumes': {'data': {'name': 'shared-student-data'}}}

    def test_only_infrastructure_is_scoped_and_student_command_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); original = self.model(root)
            model = isolate_model(original, root, 'psi-sem-12345678901234567890', {'api': 'backend'}, protocol_config())
            self.assertEqual(model['services']['api']['command'], ['python', 'app.py'])
            self.assertNotIn('ports', model['services']['api'])
            self.assertNotIn('container_name', model['services']['api'])
            self.assertEqual(original['services']['api']['container_name'], 'student-api')
            self.assertTrue(model['networks']['default']['internal'])
            self.assertNotEqual(model['volumes']['data']['name'], 'shared-student-data')

    def test_startup_error_explains_mount_permissions_without_exposing_logs(self):
        from analysis.performance.semester_compose import ComposeFailure
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = ComposeProject(None, {}, protocol_config(), root, root, 'psi-sem-12345678901234567890')
            project.model = {'services': {}}
            project.args = ['docker', 'compose']
            (root / 'startup.log').write_text('OCI runtime create failed: exec: "./private.sh": permission denied')
            with patch('analysis.performance.semester_compose.execute',
                       side_effect=[None, ComposeFailure('docker_command', 'Docker exit 1')]):
                with self.assertRaises(ComposeFailure) as failure:
                    project.start()
            self.assertIn('oprávnenie', str(failure.exception))
            self.assertNotIn('private.sh', str(failure.exception))

    def test_missing_local_data_directory_uses_shared_owned_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = self.model(root)
            mount = {'type': 'bind', 'source': str(root / 'var'), 'target': '/app/var'}
            model['services']['api']['volumes'] = [mount, dict(mount, target='/second')]
            owner = 'psi-sem-12345678901234567890'
            scoped = isolate_model(model, root, owner, {'api': 'backend'}, protocol_config())
            first, second = scoped['services']['api']['volumes']
            self.assertEqual(first['type'], 'volume')
            self.assertEqual(first['source'], second['source'])
            self.assertIn(owner, scoped['volumes'][first['source']]['labels'].values())
            self.assertFalse((root / 'var').exists())
            for override in ({'read_only': True}, {'source': str(root / 'config.json')},
                             {'bind': {'create_host_path': False}}, {'source': str(root.parent / 'outside')}):
                model['services']['api']['volumes'] = [mount | override]
                with self.assertRaises(UnsupportedSubmission):
                    isolate_model(model, root, owner, {'api': 'backend'}, protocol_config())

    def test_external_resources_and_host_binds_are_unsupported_not_student_build_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for mutate in (lambda m: m['volumes']['data'].update(external=True),
                           lambda m: m['services']['api'].update(volumes=[{'type': 'bind', 'source': '/tmp', 'target': '/host'}]),
                           lambda m: m['services']['api'].update(network_mode='host')):
                model = self.model(root); mutate(model)
                with self.assertRaises(UnsupportedSubmission):
                    isolate_model(model, root, 'psi-sem-12345678901234567890', {'api': 'backend'}, protocol_config())

    def test_cleanup_rechecks_owner_and_never_removes_foreign_resources(self):
        from analysis.performance.semester_config import OWNER_LABEL
        api = Mock()
        api.get.return_value = {'Config': {'Labels': {OWNER_LABEL: 'foreign'}}}
        with patch('analysis.performance.semester_compose.execute', return_value=SimpleNamespace(returncode=0, stdout='container-id\n')) as execute:
            with self.assertRaises(RuntimeError):
                cleanup_owned(api, 'psi-sem-12345678901234567890')
            self.assertEqual(execute.call_count, 1)
            self.assertNotIn('prune', execute.call_args.args[0])

    def test_evaluator_application_environment_is_not_inherited(self):
        with patch.dict('os.environ', {'DATABASE_URL': 'private', 'TEST_PASSWORD': 'private'}):
            self.assertNotIn('DATABASE_URL', docker_environment())
            self.assertNotIn('TEST_PASSWORD', docker_environment())

    def test_gradle_uses_only_cached_official_distribution_during_build(self):
        from analysis.performance import semester_build_proxy as proxy
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / 'cache'
            cache.mkdir()
            context = root / 'backend'
            props = context / 'gradle/wrapper/gradle-wrapper.properties'
            props.parent.mkdir(parents=True)
            model = {'services': {'api': {'build': {'context': str(context)}}}}
            dockerfile = context / 'Dockerfile'
            source = ('FROM eclipse-temurin:21-jdk-noble AS build\n'
                      'RUN chmod +x gradlew && ./gradlew dependencies\n'
                      'RUN ./gradlew --no-daemon bootJar\n'
                      'FROM eclipse-temurin:21-jre\nRUN ./gradlew verify\n')
            dockerfile.write_text(source)
            archive = 'gradle-9.0.0-bin.zip'
            (cache / archive).write_bytes(b'test')
            for host in ('services.gradle.org', 'untrusted.invalid'):
                original = f'distributionUrl=https\\://{host}/distributions/{archive}\ndistributionSha256Sum=abc\n'
                props.write_text(original)
                with patch.object(proxy, 'GRADLE_CACHE', cache), proxy.build_proxy_config(
                        model, root, 'http://192.0.2.10:3128') as config:
                    self.assertEqual(dockerfile.read_text().count('JAVA_TOOL_OPTIONS='), 2)
                    self.assertNotIn('--global-settings', dockerfile.read_text())
                    self.assertIn('distributionSha256Sum=abc', props.read_text())
                    if host == 'services.gradle.org':
                        self.assertIn(f'file:///run/{archive}', props.read_text())
                        self.assertEqual(dockerfile.read_text().count(f'target=/run/{archive}'), 2)
                        self.assertIn(str(cache), config.read_text())
                    else:
                        self.assertEqual(props.read_text(), original)
                        self.assertNotIn(str(cache), config.read_text())
                self.assertEqual(props.read_text(), original)
                self.assertEqual(dockerfile.read_text(), source)

    def test_corepack_is_prefetched_for_offline_runtime_only_with_a_pinned_manager(self):
        from analysis.performance.semester_build_proxy import build_proxy_config
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = {'services': {'api': {'build': {'context': tmp}}}}
            dockerfile = root / 'Dockerfile'
            source = ('FROM node:22-slim AS base\nRUN corepack enable\nFROM base AS deps\n'
                      'RUN pnpm install --ignore-scripts\nRUN pnpm --filter api db:generate\nFROM base AS runtime\nCOPY --from=deps /app /app\n'
                      'ENTRYPOINT ["start.sh"]\n')
            for version in ('pnpm@12.11.2', 'pnpm@latest', 'pnpm@1.2.3; echo invalid', None):
                atomic_json(root / 'package.json', {'packageManager': version})
                dockerfile.write_text(source)
                with build_proxy_config(model, root, 'http://192.0.2.10:3128'):
                    actual = dockerfile.read_text()
                    self.assertEqual('RUN corepack prepare pnpm@12.11.2 && corepack pnpm@12.11.2 --version' in actual, version == 'pnpm@12.11.2')
                    self.assertEqual('node "$cli" version' in actual, version == 'pnpm@12.11.2')
                    self.assertNotIn('echo invalid', actual)
                self.assertEqual(dockerfile.read_text(), source)
            atomic_json(root / 'package.json', {'packageManager': 'pnpm@12.11.2'})
            dockerfile.write_text(source.replace('FROM base AS runtime', 'FROM nginx AS runtime'))
            with build_proxy_config(model, root, 'http://192.0.2.10:3128'):
                self.assertNotIn('corepack prepare', dockerfile.read_text())

    def test_cloud_build_mounts_maven_proxy_only_for_build(self):
        from xml.etree import ElementTree

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            backend = root / 'backend'
            backend.mkdir()
            dockerfile = backend / 'Dockerfile'
            source = ('FROM maven:3.9-eclipse-temurin-25 AS build\n'
                      'RUN mvn -B dependency:go-offline\n'
                      'RUN mvn --global-settings project-settings.xml verify\n'
                      'FROM eclipse-temurin:25-jre\nRUN echo ready\n')
            dockerfile.write_text(source)
            frontend = root / 'frontend'
            frontend.mkdir()
            node_image = frontend / 'Dockerfile'
            node_source = ('ARG NODE_IMAGE=node:24-alpine\nFROM ${NODE_IMAGE} AS base\nRUN corepack enable\n'
                           'FROM base AS build\nRUN pnpm install --frozen-lockfile\n'
                           'RUN pnpm turbo run build --filter=frontend\n')
            node_image.write_text(node_source)
            turbo_config = frontend / 'turbo.json'
            turbo_source = '{"globalPassThroughEnv":["KEEP","HTTP_PROXY"],"tasks":{"build":{}}}\n'
            turbo_config.write_text(turbo_source)
            wrapper = root / 'wrapper'
            wrapper.mkdir()
            wrapper_file = wrapper / 'Dockerfile'
            wrapper_source = ('FROM eclipse-temurin:21-jdk AS build\n'
                              'RUN chmod +x mvnw && ./mvnw -B dependency:go-offline\n'
                              'RUN --mount=type=cache,target=/root/.m2 ./mvnw -B package \\\n'
                              '    -DskipTests\n'
                              'FROM eclipse-temurin:21-jre\nRUN ./mvnw verify\n')
            wrapper_file.write_text(wrapper_source)
            owner = 'psi-sem-12345678901234567890'
            api = Mock()
            api.get.return_value = {
                'Config': {'Labels': {'psi.semester.owner': owner, 'com.docker.compose.service': 'backend'}},
                'Image': 'image', 'HostConfig': {}, 'NetworkSettings': {'Networks': {'internal': {}}},
            }
            project = ComposeProject(api, {'compose': {'roles': {'backend': 'backend'}}}, protocol_config(),
                                     root, root, owner)
            project.model = {'services': {
                'backend': {'build': {'context': str(backend)}},
                'frontend': {'build': {'context': str(frontend)}},
                'wrapper': {'build': {'context': str(wrapper)}},
            }}
            config = root / 'compose.resolved.json'
            atomic_json(config, project.model)
            project.args = ['docker', 'compose', '-f', str(config)]

            def execute(args, *unused):
                if 'build' in args:
                    build_model = json.loads(Path(args[3]).read_text())
                    contexts = build_model['services']['backend']['build']['additional_contexts']
                    self.assertNotIn('additional_contexts', build_model['services']['frontend']['build'])
                    self.assertEqual(len(contexts), 1)
                    settings = ElementTree.parse(Path(next(iter(contexts.values()))) / 'settings.xml')
                    self.assertEqual(settings.findtext('./proxies/proxy/host'), '192.0.2.10')
                    actual = dockerfile.read_text()
                    self.assertIn('RUN --mount=type=bind,from=', actual)
                    self.assertIn('mvn --global-settings /run/mais-maven-settings.xml -B dependency:go-offline', actual)
                    self.assertIn('RUN mvn --global-settings project-settings.xml verify', actual)
                    self.assertIn('FROM eclipse-temurin:25-jre\nRUN echo ready\n', actual)
                    self.assertEqual(node_image.read_text().count('ARG NODE_USE_ENV_PROXY=1'), 2)
                    self.assertNotIn('ENV NODE_USE_ENV_PROXY', node_image.read_text())
                    self.assertEqual(json.loads(turbo_config.read_text()), {
                        'globalPassThroughEnv': ['KEEP', 'HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy',
                                                 'https_proxy', 'NODE_USE_ENV_PROXY'],
                        'tasks': {'build': {}},
                    })
                    self.assertEqual(wrapper_file.read_text().count('./mvnw --global-settings /run/mais-maven-settings.xml'), 2)
                    self.assertEqual(wrapper_file.read_text().count('JAVA_TOOL_OPTIONS='), 2)
                    self.assertNotIn('JAVA_TOOL_OPTIONS', actual)
                    options = (Path(next(iter(contexts.values()))) / 'java-proxy').read_text()
                    self.assertIn('-Dhttps.proxyHost=192.0.2.10 -Dhttps.proxyPort=3128', options)
                    self.assertIn('FROM eclipse-temurin:21-jre\nRUN ./mvnw verify', wrapper_file.read_text())
                    self.assertIn('additional_contexts', build_model['services']['wrapper']['build'])
                else:
                    self.assertEqual(Path(args[3]), config)
                    self.assertEqual(dockerfile.read_text(), source)
                    self.assertEqual(wrapper_file.read_text(), wrapper_source)
                    self.assertEqual(node_image.read_text(), node_source)
                    self.assertEqual(turbo_config.read_text(), turbo_source)
                return SimpleNamespace(stdout='container-id\n' if 'ps' in args else '')

            env = {'PSI_CLOUD_RUNNER': '1', 'PSI_CLOUD_BUILD_PROXY': 'http://192.0.2.10:3128'}
            with patch.dict('os.environ', env), patch('analysis.performance.semester_compose.execute', side_effect=execute):
                project.start()
            self.assertEqual(project.containers, {'backend': 'container-id'})

    def test_readiness_keeps_the_declared_host_on_the_internal_service_route(self):
        cfg = load_adapter(ADAPTER)
        cfg['readiness'].update(host='127.0.0.1', assertions=[])
        project = ComposeProject(Mock(), cfg, protocol_config(), Path('.'), Path('.'), 'psi-sem-12345678901234567890')
        project.base_url = f"http://backend:{cfg['port']}"
        project.network = 'private-test-network'
        with patch('analysis.performance.semester_compose.execute', return_value=SimpleNamespace(stdout='\n200', returncode=0)) as command:
            self.assertTrue(project.readiness()['ready'])
        args = command.call_args.args[0]
        self.assertIn(f"Host: 127.0.0.1:{cfg['port']}", args)
        self.assertEqual(args[-1], project.base_url + cfg['readiness']['path'])

    def test_ready_200_during_database_outage_is_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_adapter(ADAPTER)
            project = ComposeProject(Mock(), cfg, {**protocol_config(), 'database_probe_seconds': .001},
                                     Path(tmp), Path(tmp), 'psi-sem-12345678901234567890')
            project.args = ['docker', 'compose']
            project.readiness = Mock(return_value={'ready': True, 'transport_ok': True, 'status': 200})
            with patch('analysis.performance.semester_compose.execute'), patch('analysis.performance.semester_compose.time.sleep'):
                result = project.database_probe()
            self.assertEqual(result['status'], 'failed')

    def test_database_probe_restores_the_service_and_verifies_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = ComposeProject(Mock(), load_adapter(ADAPTER), protocol_config(),
                                     Path(tmp), Path(tmp), 'psi-sem-12345678901234567890')
            project.args = ['docker', 'compose']
            project.readiness = Mock(return_value={'ready': False, 'transport_ok': True, 'status': 503})
            project.wait_ready = Mock(return_value={'ready': True, 'status': 200})
            with patch('analysis.performance.semester_compose.execute') as command:
                report = project.database_probe(restore=True)
            self.assertEqual(report['status'], 'passed')
            self.assertTrue(report['restored'])
            self.assertEqual([call.args[0][2] for call in command.call_args_list], ['stop', 'start'])
            project.wait_ready.assert_called_once_with(log_name='database-restored.json')

    def test_malformed_200_during_outage_is_not_a_successful_readiness_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_adapter(ADAPTER)
            project = ComposeProject(Mock(), cfg, {**protocol_config(), 'database_probe_seconds': .001},
                                     Path(tmp), Path(tmp), 'psi-sem-12345678901234567890')
            project.args = ['docker', 'compose']
            project.readiness = Mock(return_value={'ready': False, 'transport_ok': True, 'status': 200})
            with patch('analysis.performance.semester_compose.execute'), patch('analysis.performance.semester_compose.time.sleep'):
                result = project.database_probe()
            self.assertEqual(result['status'], 'not_verified')


class EvidenceTests(unittest.TestCase):
    def test_backend_oom_during_idle_is_application_failure_not_invalid_telemetry(self):
        from analysis.performance.semester_measure import measure
        from analysis.performance.semester_compose import ComposeFailure
        with tempfile.TemporaryDirectory() as tmp:
            project = Mock()
            project.run_dir = Path(tmp)
            project.protocol = protocol_config()
            project.roles.return_value = {'backend': 'container-id'}
            project.crash_reason.return_value = 'oom_killed'
            with patch('analysis.performance.semester_measure.Collector') as collector:
                collector.return_value.wait.side_effect = RuntimeError('Container stopped')
                with self.assertRaises(ComposeFailure) as error:
                    measure(project, [])
                self.assertEqual(error.exception.stage, 'measurement')
                self.assertEqual(str(error.exception), 'oom_killed')
                collector.return_value.close.assert_called_once()

    def points(self, path, points):
        path.write_text('\n'.join(json.dumps({'type': 'Point', 'metric': name,
                                            'data': {'value': value, 'tags': {'scenario': phase}}})
                                 for phase, name, value in points))

    def test_percentages_distinguish_unknown_from_failure_and_disable_historical_grading(self):
        criteria = {k: criterion() for k in MINIMUM}
        criteria['clean_start'] = criterion('passed')
        criteria['local_configuration'] = criterion('failed')
        criteria['automatic_data'] = criterion('invalid')
        result = compliance(criteria)
        self.assertEqual(result['confirmed_percent'], 20)
        self.assertEqual(result['possible_percent'], 80)
        self.assertEqual(result['verification_percent'], 40)
        self.assertIsNone(compliance(criteria, eligible=False)['confirmed_percent'])
        self.assertIsNone(compliance({k: criterion() for k in MINIMUM})['passed_among_verified_percent'])

    def test_429_5xx_content_and_instrument_failures_remain_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'metrics.jsonl'
            points = [('load_1', k, v) for k, v in [('operation_total', 4), ('success_total', 1),
                       ('error_total', 3), ('http_429', 1), ('http_5xx', 1), ('content_errors', 1),
                       ('success_latency_ms', 30), ('phase_start_epoch', 100)]]
            self.points(path, points)
            metrics, _ = summarize([{'name': 'load_1', 'rate': 1, 'seconds': 4}], path, [], ['backend'], protocol_config())
            phase = metrics[0]
            self.assertEqual(phase['status'], 'invalid')
            self.assertEqual(phase['http_429'], 1)
            self.assertEqual(phase['http_5xx'], 1)
            self.assertEqual(phase['content_errors'], 1)
            self.assertEqual(phase['latency_p95_ms'], 30)

    def test_read_failure_does_not_claim_unattempted_logins_failed(self):
        record = {'criteria': {k: criterion() for k in (*MINIMUM, *SUPPLEMENTARY)}}
        result = {'functional': {'accounts_expected': 2, 'login_attempts': 1, 'login_passes': 1,
                   'preflight_read_attempts': 1, 'preflight_read_passes': 0,
                   'setup_http_429': 0, 'setup_timeouts': 0, 'status': 'failed'}, 'local_env_present': True}
        apply_preflight(record, result, ['evidence.json'])
        self.assertEqual(record['criteria']['login']['status'], 'not_verified')
        self.assertEqual(record['criteria']['read']['status'], 'failed')
        self.assertEqual(record['criteria']['automatic_data']['status'], 'not_verified')

    def test_resume_skips_completed_tasks_and_restarts_interrupted_run_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            record = {'key': 'student--submitted', 'status': 'running', 'criteria': {},
                      'runs': [{'task': 'preflight', 'attempt': 1, 'status': 'completed'},
                               {'task': 'stages-1', 'attempt': 1, 'status': 'interrupted'}],
                      'active_run': {'owner': 'psi-sem-12345678901234567890'}}
            def completed(record, cfg, protocol, api, source, output, task, attempt):
                result = {'task': task, 'attempt': attempt, 'status': 'completed', 'directory': 'evidence'}
                record['runs'].append(result)
                return result
            with patch('analysis.run_semester_analysis.cleanup_owned') as cleanup, \
                    patch('analysis.run_semester_analysis.execute_task', side_effect=completed) as execute, \
                    patch('analysis.run_semester_analysis.export_reports'):
                run_project(record, {}, {**protocol_config(), 'repetitions': 1}, Mock(), output, output, False)
            cleanup.assert_called_once()
            self.assertEqual([call.args[-2] for call in execute.call_args_list], ['stages-1', 'soak'])
            self.assertEqual(record['status'], 'completed')

    def test_invalid_measurement_retried_once_and_not_marked_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            record = {'key': 'student--submitted', 'status': 'running',
                      'criteria': {k: criterion() for k in (*MINIMUM, *SUPPLEMENTARY)}, 'runs': []}
            def invalid(record, cfg, protocol, api, source, output, task, attempt):
                result = {'task': task, 'attempt': attempt, 'status': 'invalid', 'reason': 'telemetry', 'directory': 'evidence'}
                record['runs'].append(result); record['status'] = 'invalid'
                return result
            with patch('analysis.run_semester_analysis.execute_task', side_effect=invalid) as execute, \
                    patch('analysis.run_semester_analysis.export_reports'):
                run_project(record, {}, protocol_config(), Mock(), output, output, False)
            self.assertEqual(execute.call_count, 2)
            self.assertEqual(record['criteria']['login']['status'], 'invalid')

    def test_missing_adapter_still_creates_card_and_changed_input_preserves_old_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'source'; source.mkdir()
            (source / 'README.md').write_text('No adapter yet')
            manifest = root / 'manifest.json'
            atomic_json(manifest, {'schema_version': 1, 'projects': [{'project_id': 'student', 'source': 'source'}]})
            args = SimpleNamespace(output=root / 'output', manifest=manifest, report_only=False,
                                   validate_only=True, prepare_only=False, quick=True, protocol=None)
            main_run(args)
            card = json.loads((root / 'output/cards/student--submitted.json').read_text())
            self.assertEqual(card['status'], 'blocked')
            self.assertEqual(card['compliance']['confirmed_percent'], 0)
            self.assertEqual(card['compliance']['possible_percent'], 100)
            before = (root / 'output/semester_metadata.json').read_bytes()
            main_run(args)
            (source / 'README.md').write_text('Changed')
            with self.assertRaises(ValueError):
                main_run(args)
            self.assertEqual(before, (root / 'output/semester_metadata.json').read_bytes())


if __name__ == '__main__':
    unittest.main()
