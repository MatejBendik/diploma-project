import json
from pathlib import Path
import tempfile
import unittest

from analysis.performance.followup_timing import summarize, write_timing, local_time


class FollowupTimingTests(unittest.TestCase):
    def attempt(self, root, case, attempt, start, end=None, status='completed'):
        relative = f'runs/{case}/attempt-{attempt}-{start*1_000_000_000}'
        directory = root/relative
        directory.mkdir(parents=True)
        (directory/'protocol.json').write_text(json.dumps({'measure_seconds':180,'idle_seconds':30,'warmup_seconds':30,'drain_seconds':10}))
        if end is None:
            return
        from datetime import datetime, timezone
        cp_path = root/'checkpoints'/f'{case}.json'
        cp_path.parent.mkdir(exist_ok=True)
        cp = json.loads(cp_path.read_text()) if cp_path.exists() else {'case':{'case_id':case},'attempts':[]}
        cp['attempts'].append({'attempt':attempt,'run_directory':relative,
                               'completed_at':datetime.fromtimestamp(end,timezone.utc).isoformat(),
                               'result':{'status':status}})
        cp_path.write_text(json.dumps(cp))

    def test_retry_time_is_separate_and_eta_credits_active_attempt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'followup_metadata.json').write_text(json.dumps({'status':'running','planned_cases':3}))
            (root/'active_run.json').write_text(json.dumps({'case':{'case_id':'b'},'phase':'load'}))
            self.attempt(root,'a',1,100,400,'failed')
            self.attempt(root,'a',2,410,720)
            self.attempt(root,'b',1,730)
            summary, rows = summarize(root,now=830)
            self.assertEqual(summary['case_status_counts'],{'completed':1})
            self.assertEqual(summary['finalized_cases'],1)
            self.assertEqual(summary['failed_or_limited_attempts_wall_seconds'],300)
            self.assertEqual(summary['completed_attempt_duration_median_seconds'],310)
            self.assertEqual(summary['estimated_remaining_seconds'],520)
            self.assertEqual(summary['valid_load_protocol_seconds'],180)
            self.assertEqual(len(rows),3)
            self.assertIsNone(next(r for r in rows if r['case_id']=='b')['completed_at_utc'])

    def test_final_time_freezes_and_report_section_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)/'output';root.mkdir()
            destination = Path(temporary)/'published'
            (root/'followup_metadata.json').write_text(json.dumps({'status':'completed','planned_cases':1,
                'controller_started_at':'1970-01-01T00:01:30+00:00','completed_at':'1970-01-01T00:07:00+00:00'}))
            (root/'REPORT_FOLLOWUP_SK.md').write_text('# Report\n\nPôvodné publikované merania zostávajú nezmenené.\n')
            self.attempt(root,'a',1,100,410)
            for now in [500,600]:
                summary=write_timing(root,destination,now=now)
                self.assertEqual(summary['main_elapsed_seconds'],320)
                self.assertEqual(summary['controller_elapsed_seconds'],330)
                self.assertIsNone(summary['estimated_completion_utc'])
            self.assertEqual((root/'REPORT_FOLLOWUP_SK.md').read_text().count('## 7. Časový priebeh'),1)
            self.assertTrue((destination/'raw/experiment_timing.csv').exists())
            self.assertTrue((destination/'REPORT_TRVANIE_SK.md').exists())

    def test_display_uses_bratislava_dst_and_missing_times_remain_missing(self):
        self.assertEqual(local_time('2026-10-28T21:00:00+00:00'),'28. 10. 2026 22:00:00 CET')
        self.assertEqual(local_time('2026-07-28T21:00:00+00:00'),'28. 07. 2026 23:00:00 CEST')
        self.assertEqual(local_time(None),'—')
        with tempfile.TemporaryDirectory() as temporary:
            summary,rows=summarize(Path(temporary),now=100)
            self.assertIsNone(summary['main_started_at_utc'])
            self.assertIsNone(summary['estimated_completion_utc'])
            self.assertEqual(rows,[])


if __name__=='__main__':
    unittest.main()
