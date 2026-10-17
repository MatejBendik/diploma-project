"""Portable paths and explicit publication protect source data and existing results."""
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis.export_results import export, portable_markdown, selection
from analysis.paths import PROJECT_ROOT, RESULTS_ROOT
from analysis.run_technical_docker_batch import selected_students
from analysis.performance.core import candidates, Experiment


class ProjectWorkflowTests(unittest.TestCase):
    def test_pipeline_from_other_directory_preserves_docs_and_results(self):
        protected = [*PROJECT_ROOT.glob('docs/**/*.md'), *RESULTS_ROOT.rglob('*')]
        before = {p: hashlib.sha256(p.read_bytes()).digest() for p in protected if p.is_file()}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data = root / 'dataset'
            app = data / 'anonymized_repos/abcde/artifacts'
            app.mkdir(parents=True)
            (app / 'main.py').write_text('print("fixture")\n')
            for name in ('GenAI SE Data Anonymized.csv', 'GenAI in SE Data Testing.csv'):
                (data / name).write_text('Meno\nabcde\n')
            out = root / 'export'
            env = dict(os.environ, PSI_TECH_EXECUTION='0', PSI_TECH_DOCKER='0')
            subprocess.run([sys.executable, '-m', 'analysis.run_pipeline', '--data-root', str(data),
                            '--output', str(out)], cwd=root, env=env, check=True, capture_output=True)
            from analysis.localization import CSV_SCHEMAS
            for name in CSV_SCHEMAS:
                path = out / 'en' / name
                if path.exists():
                    with path.open(newline='') as stream:
                        self.assertEqual(next(csv.reader(stream)), CSV_SCHEMAS[name])
            self.assertTrue((out / 'README_ANALYSIS.md').is_file())
            self.assertTrue((out / 'en/dataset_manifest.csv').is_file())
            with (out / 'en/repo_metrics.csv').open(newline='') as stream:
                self.assertEqual(next(csv.DictReader(stream))['student_id'], 'abcde')
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).digest() for p in before})

    def test_missing_export_input_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); out = root/'results';out.mkdir()
            (out/'manifest.json').write_text('{}')
            (out/'previous.csv').write_text('unchanged')
            with self.assertRaises(FileNotFoundError):
                export(root/'absent', out)
            self.assertEqual((out/'previous.csv').read_text(), 'unchanged')

    def test_export_does_not_replace_arbitrary_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); source=root/'source';source.write_text('a,b\n1,2\n')
            dest=root/'dest';dest.mkdir();(dest/'notes').write_text('keep')
            with patch('analysis.export_results.selection', return_value={source:Path('raw/data.csv')}):
                with self.assertRaises(ValueError): export(root/'outputs',dest)
            self.assertEqual((dest/'notes').read_text(),'keep')

    def test_export_preserves_measurements_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();outputs=root/'outputs';outputs.mkdir()
            source=outputs/'data.csv';source.write_bytes(b'a,b\r\n1,2\r\n')
            dest=root/'results'
            with patch('analysis.export_results.selection', return_value={source:Path('raw/data.csv')}):
                first=export(outputs,dest);second=export(outputs,dest)
            self.assertEqual(first,second)
            self.assertEqual(source.read_bytes(),(dest/'raw/data.csv').read_bytes())
            self.assertEqual(first['files'][0]['source_sha256'],first['files'][0]['sha256'])

    def test_missing_inventory_is_explicit_and_custom_inventory_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'inventory.csv'
            with self.assertRaises(FileNotFoundError):candidates(path)
            path.write_text('student_id,runtime_status\nabcde,http_reachable\nother,failed\n')
            self.assertEqual(list(candidates(path)),['abcde'])

    def test_experiment_uses_explicit_dataset_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp).resolve()
            exp=Experiment({'student_id':'abcde','source':'anonymized_repos/abcde/artifacts'},
                           {},data/'out',None,0,data_root=data)
            self.assertEqual(exp.source,data/'anonymized_repos/abcde/artifacts')

    def test_export_links_are_relative_and_omitted_evidence_is_labelled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();outputs=root/'outputs';source=outputs/'run/report.md'
            dest=root/'results';target=Path('performance/report.md');data=outputs/'run/raw/data.csv'
            text=f'[Data]({data}) [Samples]({outputs}/run/runs/samples.csv)'
            actual=portable_markdown(text,source,target,{data:Path('performance/raw/data.csv')},dest,outputs)
            self.assertIn('[Data](raw/data.csv)',actual)
            self.assertIn('Samples (lokálny podklad',actual)
            self.assertNotIn(str(root),actual)

    def test_checkpoint_selection_uses_explicit_output(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();data=root/'data';(data/'anonymized_repos/abcde').mkdir(parents=True)
            out=root/'outputs';out.mkdir()
            (out/'docker_batch_metadata.json').write_text(json.dumps({'selected_students':['abcde']}))
            args=SimpleNamespace(from_checkpoint=True,output=out)
            self.assertEqual(selected_students(data,args),('abcde',))
