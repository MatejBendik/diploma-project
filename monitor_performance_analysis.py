"""Read-only snapshot of candidate preparation and completed performance runs."""
import argparse
import collections
import json
from pathlib import Path
from .performance.core import read_csv
from .paths import OUTPUT_ROOT


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input-dir',type=Path,default=OUTPUT_ROOT / 'performance_full_cohort')
    a=p.parse_args();raw=a.input_dir/'raw'
    meta=a.input_dir/'performance_metadata.json'
    if meta.exists():
        m=json.loads(meta.read_text());print('Mode:', 'SHORT PILOT' if m.get('quick_pilot') else 'FULL PROTOCOL')
    print('Candidates:',dict(collections.Counter(r['status'] for r in read_csv(raw/'performance_candidates.csv'))))
    runs=read_csv(raw/'performance_runs.csv');print('Finalized runs:',len(runs),dict(collections.Counter(r['status'] for r in runs)))
    for r in read_csv(raw/'performance_candidates.csv'):
        print(r['student_id'],r['status'],r.get('reason',''))
    active=a.input_dir/'active_run.json'
    if active.exists():print('Last runner activity:',json.loads(active.read_text()))

if __name__=='__main__':main()
