"""Opt-in real Docker verification: PSI_SEMESTER_DOCKER=1 python -m unittest tests.test_semester_docker."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from analysis.paths import PROJECT_ROOT
from analysis.performance.core import atomic_json


@unittest.skipUnless(os.environ.get('PSI_SEMESTER_DOCKER') == '1', 'requires explicit Docker integration run')
class SemesterDockerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='semester-docker-tests-')
        cls.root = Path(cls.temporary.name).resolve()

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_case(self, mode, full=False, initialization_failure=False, automatic=False):
        root = self.root / mode; root.mkdir()
        source = root / 'source'
        shutil.copytree(PROJECT_ROOT / 'tests/fixtures/semester', source,
                        ignore=shutil.ignore_patterns('__pycache__'))
        env = source / '.env.example'
        env.write_text(env.read_text().replace('FIXTURE_MODE=normal', 'FIXTURE_MODE=' + mode))
        if initialization_failure:
            compose = source / 'compose.yaml'
            compose.write_text(compose.read_text().replace('  database:\n    build: .',
                "  database:\n    build: .\n    command: [python, -c, 'raise SystemExit(9)']"))
        adapter = json.loads((PROJECT_ROOT / 'examples/semester/adapter.example.json').read_text())
        if automatic:
            adapter['mode'] = 'automatic'
            adapter['readiness']['documented'] = True
        if mode == 'cookie':
            adapter['login'].update(mode='cookie', cookie_names=['fixture_session'])
        atomic_json(root / 'adapter.json', adapter)
        atomic_json(root / 'manifest.json', {'schema_version': 1, 'cohort': 'synthetic-verification',
                    'projects': [{'project_id': mode, 'source': 'source', 'adapter': 'adapter.json', 'submission_kind': 'fixture'}]})
        atomic_json(root / 'protocol.json', {'database_probe_seconds': 2, 'ready_seconds': 15})
        command = [sys.executable, '-m', 'analysis.run_semester_analysis', '--manifest', str(root / 'manifest.json'),
                   '--protocol', str(root / 'protocol.json'), '--quick', '--output', str(root / 'output')]
        if automatic:
            command.append('--automatic')
        if not full:
            command.append('--prepare-only')
        result = subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        card = json.loads((root / f'output/cards/{mode}--submitted.json').read_text())
        self.assertNotIn('active_run', json.loads((root / f'output/checkpoints/{mode}--submitted.json').read_text()))
        # Verify no active containers, networks or volumes from any run remain.
        for run in card['runs']:
            owner = Path(run['directory']).name.split('psi-sem-', 1)[1]
            for listing in (['docker', 'ps', '-aq'], ['docker', 'network', 'ls', '-q'], ['docker', 'volume', 'ls', '-q']):
                remaining = subprocess.check_output([*listing, '--filter', f'label=psi.semester.owner=psi-sem-{owner}'], text=True)
                self.assertEqual(remaining.strip(), '')
        return root, command, card

    def test_automatic_contract_and_database_recovery(self):
        _, _, card = self.run_case('automatic', automatic=True)
        self.assertEqual(card['status'], 'prepared')
        for key in ('automatic_data', 'login', 'read', 'readiness_http', 'readiness_database', 'stability', 'recovery'):
            self.assertEqual(card['criteria'][key]['status'], 'passed', key)

    def test_normal_load_recovery_and_resume(self):
        root, command, card = self.run_case('normal', full=True)
        self.assertEqual(card['status'], 'completed')
        self.assertEqual(card['criteria']['readiness_database']['status'], 'passed')
        self.assertEqual(card['criteria']['recovery']['status'], 'passed')
        phases = [phase for run in card['runs'] for phase in run['phases']]
        self.assertTrue(phases)
        self.assertTrue(all(phase['status'] == 'completed' and phase['successes'] > 0 for phase in phases))
        before = (root / 'output/raw/metrics.csv').read_bytes()
        subprocess.run(command, cwd=PROJECT_ROOT, check=True, capture_output=True, timeout=60)
        after = json.loads((root / 'output/cards/normal--submitted.json').read_text())
        self.assertEqual(len(card['runs']), len(after['runs']))
        self.assertEqual(before, (root / 'output/raw/metrics.csv').read_bytes())

    def test_broken_initialization_stops_before_load(self):
        _, _, card = self.run_case('init-failure', initialization_failure=True)
        self.assertEqual(card['status'], 'failed')
        self.assertEqual(card['criteria']['clean_start']['status'], 'failed')
        self.assertEqual(len(card['runs']), 1)

    def test_bad_login_and_http_200_with_wrong_data_fail_functional_gate(self):
        for mode, key in (('bad-login', 'login'), ('bad-data', 'read')):
            with self.subTest(mode=mode):
                _, _, card = self.run_case(mode)
                self.assertEqual(card['status'], 'failed')
                self.assertEqual(card['criteria'][key]['status'], 'failed')
                self.assertEqual(len(card['runs']), 1)

    def test_readiness_which_lies_about_database_is_detected(self):
        _, _, card = self.run_case('lying-ready')
        self.assertEqual(card['criteria']['readiness_http']['status'], 'passed')
        self.assertEqual(card['criteria']['readiness_database']['status'], 'failed')

    def test_cookie_authentication_without_json_token(self):
        _, _, card = self.run_case('cookie')
        self.assertEqual(card['status'], 'prepared')
        self.assertEqual(card['criteria']['login']['status'], 'passed')

    def test_rate_limit_is_a_separate_observation_not_a_crash(self):
        _, _, card = self.run_case('rate-limit', full=True)
        self.assertEqual(card['status'], 'completed')
        phases = [p for r in card['runs'] for p in r['phases']]
        self.assertGreater(sum(p['http_429'] for p in phases), 0)
        self.assertEqual(sum(p['http_5xx'] for p in phases), 0)
        self.assertEqual(card['criteria']['stability']['status'], 'passed')

    def test_crash_is_preserved_as_application_failure(self):
        _, _, card = self.run_case('crash', full=True)
        self.assertEqual(card['status'], 'failed')
        self.assertEqual(card['criteria']['stability']['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
