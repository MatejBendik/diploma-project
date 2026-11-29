import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analysis.performance.followup_report import funnels, paired_memory, backend_rows, experiment_groups
from analysis.performance.followup_experiment import (configure, expected_worker_operations,
    ip_evidence, merge_workers, PROTOCOL, choose_subnet)
from analysis.performance.core import read_csv
from analysis.paths import RESULTS_ROOT
from analysis.run_performance_followup import make_cases, execute_cases


class FollowupTests(unittest.TestCase):
    def test_experiment_groups_use_medians_and_exclude_invalid_attempts(self):
        rows=[]
        for p95,rate in [(1,1),(10,2),(1000,30)]:
            rows.append({'student_id':'x','rate':20,'variant':'original','ip_count':1,
                         'status':'completed','p95_ms':p95,'successful_rps':rate,
                         'error_rate':0,'operations':10,'successes':10})
        rows.append({**rows[-1],'status':'failed','p95_ms':9000,'operations':999})
        group=experiment_groups(rows)[0]
        self.assertEqual(group['repetitions'],3)
        self.assertEqual(group['p95_ms_median'],10)
        self.assertEqual(group['successful_rps_median'],2)
        self.assertEqual(group['operations_total'],30)
        self.assertIsNone(group['first_429_seconds_median'])

    def test_completed_checkpoint_skips_execution_without_duplicates(self):
        case=make_cases()[0];fingerprint=hashlib.sha256(('global'+json.dumps(case,sort_keys=True)).encode()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);(out/'checkpoints').mkdir()
            cp=out/'checkpoints'/(case['case_id']+'.json')
            cp.write_text(json.dumps({'case':case,'fingerprint':fingerprint,'attempts':[{'attempt':1,'result':{'status':'completed'}}]}))
            with patch('analysis.run_performance_followup.FollowupExperiment',side_effect=AssertionError('must not start Docker')):
                for _ in range(2):
                    self.assertTrue(execute_cases(out,[case],{},PROTOCOL,{},None,Path(tmp),'global',lambda *x:None))
            self.assertEqual(len(json.loads(cp.read_text())['attempts']),1)
            with self.assertRaisesRegex(RuntimeError,'fingerprint mismatch'):
                execute_cases(out,[case],{},PROTOCOL,{},None,Path(tmp),'changed',lambda *x:None)

    def test_networks_without_ipam_and_overlapping_subnets(self):
        class API:
            def get(self,path):return [{'IPAM':{'Config':None}},{'IPAM':None},
                                      {'IPAM':{'Config':[{'Subnet':'172.30.0.0/16'}]}}]
        self.assertTrue(choose_subnet(API()).startswith('172.31.'))

    def test_real_funnels_are_nested_and_match_cohort_counts(self):
        rows=read_csv(RESULTS_ROOT/'tool_assisted/raw/tool_validation_units.csv')
        result=funnels(rows)
        sums={stage:sum(x['units'] for x in result if x['stage']==stage) for stage in
              ['detected','supported','image','start_attempted','alive','http']}
        self.assertEqual(list(sums.values()),[237,198,120,79,37,19])
        with self.assertRaises(ValueError):funnels(rows+[rows[0]])
        bad=[{'unit_id':'x','ecosystem':'node','eligible':'no','build_status':'success','runtime_status':'http_reachable'}]
        with self.assertRaises(ValueError):funnels(bad)

    def test_reviewed_backend_is_not_original_marker(self):
        rows=backend_rows(RESULTS_ROOT/'performance',read_csv(RESULTS_ROOT/'tool_assisted/raw/tool_validation_units.csv'))
        gvrnb=next(r for r in rows if r['student_id']=='gvrnb')
        self.assertEqual(gvrnb['original_ecosystem'],'node')
        self.assertEqual(gvrnb['backend_ecosystem'],'java')
        measured=[x for x in rows if x['measurement_status']=='measured']
        self.assertEqual(len(measured),13)
        self.assertEqual(sum(x['backend_ecosystem']=='java' for x in measured),4)

    def test_memory_is_paired_by_run_and_role_before_aggregation(self):
        rows=[]
        for run,quiet,active in [('a',1,10),('b',100,102),('c',101,200)]:
            base={'student_id':'x','run_id':run,'repetition':run,'role':'backend'}
            rows += [{**base,'phase':'idle','working_set_bytes_mean':str(quiet*2**20)},
                     {**base,'phase':'load_20','working_set_bytes_mean':str(active*2**20)}]
        out=paired_memory(rows)
        self.assertEqual([x['paired_delta_mib'] for x in out],[9,2,99])
        self.assertEqual(sorted(x['paired_delta_mib'] for x in out)[1],9)
        unmatched=paired_memory([rows[1]])
        self.assertIsNone(unmatched[0]['paired_delta_mib'])

    def test_global_arrivals_are_split_not_multiplied(self):
        for rate in [5,20]:
            self.assertEqual(sum(expected_worker_operations(rate,180,i) for i in range(10)),rate*180)
        self.assertEqual(sum(expected_worker_operations(1,30,i) for i in range(10)),30)
        self.assertEqual(len(make_cases()),48)
        self.assertEqual(len({r['case_id'] for r in make_cases()}),48)
        self.assertEqual(len(make_cases(True)),8)

    def test_control_configuration_does_not_mutate_original(self):
        cfg={'student_id':'mkxup','environment':{'SERVER_PORT':'8080'}};old=copy.deepcopy(cfg)
        self.assertEqual(configure(cfg,'control')['environment']['APP_RATE_LIMIT_ENABLED'],'false')
        self.assertEqual(cfg,old)
        cfg={'student_id':'ziggv','environment':{}}
        self.assertEqual(configure(cfg,'control')['environment']['RATE_LIMIT_MAX'],'1000000')

    def test_real_peer_addresses_are_verified_from_tcp_metadata(self):
        text='1.000 IP 172.30.240.10.12345 > 172.30.240.2.8080: Flags [S]\n'
        text+='2.000 IP 172.30.240.11.12345 > 172.30.240.2.8080: Flags [S]\n'
        text+='X-Forwarded-For: 192.0.2.55\n'
        proof=ip_evidence(text,['172.30.240.10','172.30.240.11'])
        self.assertEqual(proof['observed'],proof['expected'])
        self.assertNotIn('192.0.2.55',proof['observed'])

    def test_pooled_percentile_and_http_content_errors_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def point(metric,value,worker,phase='load',**tags):
                return json.dumps({'type':'Point','metric':metric,'data':{'value':value,'tags':{'worker':str(worker),'phase':phase,**tags}}})
            for worker,latencies in [(0,[1]),(1,[100,100,100])]:
                data=[point('followup_success_latency_ms',v,worker) for v in latencies]
                data += [point('followup_total',len(latencies),worker),point('followup_success',len(latencies),worker)]
                if worker==1:
                    data += [point('followup_total',2,worker),point('followup_error',2,worker),
                             point('followup_content_error',1,worker),point('followup_http_status',1,worker,status='200'),
                             point('followup_http_status',1,worker,status='429'),point('followup_429_epoch',110,worker)]
                (root/f'worker-{worker}.jsonl').write_text('\n'.join(data)+'\n')
            result=merge_workers(root,PROTOCOL,100)
            self.assertEqual(result['phases']['load']['p95_ms'],100)
            self.assertEqual(result['phases']['load']['content_errors'],1)
            self.assertEqual(result['phases']['load']['http_429'],1)
            self.assertEqual(result['phases']['load']['first_429_seconds'],10)
            self.assertEqual(result['phases']['load']['operations'],6)


if __name__=='__main__':unittest.main()
