import json
import tempfile
import unittest
from pathlib import Path
from analysis.paths import RESULTS_ROOT
from analysis.performance.core import (normalize_stats, summarize_resource, percentile, parse_k6,
    fingerprint, aggregate, atomic_json, candidates)


class PerformanceTests(unittest.TestCase):
    def test_percentile_interpolates_and_missing_is_null(self):
        self.assertEqual(percentile([40,10,30,20],.5),25)
        self.assertAlmostEqual(percentile([10,20,30,40],.95),38.5)
        self.assertIsNone(percentile([],.95))

    def test_memory_definitions_and_multiple_interfaces(self):
        x=normalize_stats({'memory_stats':{'usage':100,'stats':{'inactive_file':30}},
            'networks':{'eth0':{'rx_bytes':20,'tx_bytes':5},'eth1':{'rx_bytes':3,'tx_bytes':7}}})
        self.assertEqual(x['working_set_bytes'],70)
        self.assertEqual(x['rx_bytes_total'],23)
        y=normalize_stats({'memory_stats':{'usage':100,'stats':{'total_inactive_file':40,'inactive_file':20}}})
        self.assertEqual(y['working_set_bytes'],60)
        self.assertIsNone(normalize_stats({})['memory_bytes'])
        self.assertIsNone(normalize_stats({'memory_stats':{'usage':100}})['working_set_bytes'])

    def test_counter_reset_is_not_negative_transfer(self):
        rows=[{'epoch':0,'cpu_seconds_total':10,'rx_bytes_total':100,'tx_bytes_total':10},
              {'epoch':1,'cpu_seconds_total':11,'rx_bytes_total':150,'tx_bytes_total':20}]
        x=summarize_resource(rows)
        self.assertEqual(x['rx_bytes_delta'],50)
        self.assertEqual(x['cpu_seconds_delta'],1)
        rows.append({'epoch':2,'cpu_seconds_total':0,'rx_bytes_total':3,'tx_bytes_total':0})
        x=summarize_resource(rows)
        self.assertIsNone(x['rx_bytes_delta'])
        self.assertTrue(x['rx_bytes_total_reset'])

    def test_k6_success_latency_excludes_fast_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'metrics.jsonl'
            points=[('operation_total',1),('operation_total',1),('success_total',1),
                ('error_total',1),('timeout_total',1),('success_latency_ms',80),
                ('http_req_duration',1),('dropped_iterations',2),('phase_start_epoch',100)]
            p.write_text('\n'.join(json.dumps({'type':'Point','metric':k,'data':{'value':v,'tags':{'scenario':'load_1'}}}) for k,v in points))
            x=parse_k6(p,[{'name':'load_1','rate':1,'seconds':2}])[0]
            self.assertEqual(x['latency_p95_ms'],80)
            self.assertEqual(x['error_rate'],.5)
            self.assertEqual(x['timeouts'],1)
            self.assertEqual(x['successful_rps'],.5)
            self.assertEqual(x['status'],'limited')
            self.assertIsNone(x['http_received_bytes_per_success'])

    def test_no_points_cannot_be_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'empty';p.write_text('')
            x=parse_k6(p,[{'name':'load_1','rate':1,'seconds':1}])[0]
            self.assertIsNone(x['latency_p95_ms'])
            self.assertEqual(x['status'],'limited')

    def test_fingerprint_separates_source_protocol_and_environment(self):
        a=fingerprint({'x':1},{'rate':1},'source1',{'arch':'arm64'})
        self.assertNotEqual(a,fingerprint({'x':1},{'rate':2},'source1',{'arch':'arm64'}))
        self.assertNotEqual(a,fingerprint({'x':1},{'rate':1},'source2',{'arch':'arm64'}))
        self.assertNotEqual(a,fingerprint({'x':1},{'rate':1},'source1',{'arch':'amd64'}))

    def test_reaggregation_has_no_duplicate_runs_or_zero_placeholder_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            atomic_json(p/'checkpoints/abcde.json',{'assessment':{'student_id':'abcde','status':'missing_configuration'},'runs':[]})
            aggregate(p); first=(p/'raw/performance_metrics.csv').read_text();aggregate(p)
            self.assertEqual(first,(p/'raw/performance_metrics.csv').read_text())
            self.assertEqual(len(first.splitlines()),1)
            self.assertNotIn('0.0',first)

    def test_inventory_has_16_students_not_19_independent_students(self):
        x=candidates(RESULTS_ROOT / "tool_assisted/raw/tool_validation_units.csv")
        self.assertEqual(len(x),16)
        self.assertEqual(sum(map(len,x.values())),19)


if __name__=='__main__':unittest.main()

class RunnerResumeTests(unittest.TestCase):
    def run_review_only(self, output, configs):
        from unittest.mock import patch
        from types import SimpleNamespace
        from analysis.run_performance_analysis import _main
        class API:
            def get(self,path):
                if path=='/info':return {'Architecture':'aarch64','NCPU':8,'MemTotal':8*1024**3,'OperatingSystem':'test','KernelVersion':'test'}
                if path=='/version':return {'Version':'test','ApiVersion':'1.52'}
                return {'Id':'sha256:test-tool-image'}
        args=SimpleNamespace(inventory=RESULTS_ROOT / 'tool_assisted/raw/tool_validation_units.csv',output=output,config_dir=configs,students='hmdbd',prepare_only=True,quick=False,no_resume=False,protocol=None)
        with patch('analysis.run_performance_analysis.parse_args',return_value=args),patch('analysis.run_performance_analysis.DockerAPI',API),patch('analysis.generate_performance_charts.generate'):
            _main()

    def test_resume_does_not_duplicate_review_or_modify_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); configs=root/'configs';configs.mkdir()
            atomic_json(configs/'hmdbd.json',{'student_id':'hmdbd','unit_id':'test','assessment':'no_suitable_scenario','reason':'test review'})
            out=root/'output';self.run_review_only(out,configs)
            before=(out/'raw/performance_candidates.csv').read_text()
            self.run_review_only(out,configs)
            self.assertEqual(before,(out/'raw/performance_candidates.csv').read_text())
            self.assertEqual(len((out/'raw/performance_runs.csv').read_text().splitlines()),1)

    def test_mismatch_rejected_before_overwriting_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);configs=root/'configs';configs.mkdir()
            cfg={'student_id':'hmdbd','unit_id':'test','assessment':'no_suitable_scenario','reason':'original review'}
            atomic_json(configs/'hmdbd.json',cfg);out=root/'output';self.run_review_only(out,configs)
            before=(out/'performance_metadata.json').read_bytes()
            cfg['reason']='changed review';atomic_json(configs/'hmdbd.json',cfg)
            with self.assertRaises(SystemExit):self.run_review_only(out,configs)
            self.assertEqual(before,(out/'performance_metadata.json').read_bytes())
