"""Technology reanalysis and independently supervised, checkpointed IP experiments."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import copy
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import random
import shutil
import signal
import subprocess
import sys
import time
import traceback
from urllib.parse import quote

from .paths import PROJECT_ROOT, OUTPUT_ROOT, RESULTS_ROOT, WORK_ROOT, add_data_root
from .performance.core import DockerAPI, atomic_json, command, read_csv, source_digest, utc
from .performance.followup_experiment import (CONTROL_ENV, NETWORK_IMAGE, PROTOCOL,
        FollowupExperiment, choose_subnet, configure, experiment_fingerprint)
from .performance.followup_report import generate, publish


def arguments():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--report-only',action='store_true')
    group.add_argument('--pilot',action='store_true')
    group.add_argument('--run-rate-limit-experiments',action='store_true')
    group.add_argument('--status',action='store_true')
    parser.add_argument('--background',action='store_true',help='Detach controller; logs, PID and checkpoint state are persistent')
    parser.add_argument('--output',type=Path,default=OUTPUT_ROOT/'performance_followup')
    parser.add_argument('--publish',type=Path,default=RESULTS_ROOT/'performance_followup')
    add_data_root(parser)
    return parser.parse_args()


def make_cases(pilot=False):
    product=itertools.product(['mkxup','ziggv'],['original','control'],[1,10],[20] if pilot else [5,20],[1] if pilot else [1,2,3])
    rows=[]
    for sid,variant,ips,rate,rep in product:
        rows.append({'case_id':f'{sid}-{variant}-ip{ips}-r{rate}-rep{rep}','student_id':sid,
                     'variant':variant,'ip_count':ips,'rate':rate,'repetition':rep})
    if not pilot:random.Random(20261028).shuffle(rows)
    return rows


def status(output):
    import psutil
    path=output/'active_run.json';value=json.loads(path.read_text()) if path.exists() else {'status':'not_started'}
    try:
        pid=int((output/'runner.pid').read_text());proc=psutil.Process(pid)
        value['controller_running']=any('analysis.run_performance_followup' in x for x in proc.cmdline())
        value['controller_pid']=pid
    except (OSError,ValueError,psutil.Error):value['controller_running']=False
    return value


def detach(args):
    args.output.mkdir(parents=True,exist_ok=True)
    if status(args.output)['controller_running']:raise SystemExit('A follow-up controller is already running for this output')
    mode='--run-rate-limit-experiments' if args.run_rate_limit_experiments else '--pilot'
    argv=[sys.executable,'-u','-m','analysis.run_performance_followup',mode,
          '--output',str(args.output.resolve()),'--publish',str(args.publish.resolve()),'--data-root',str(args.data_root.resolve())]
    with (args.output/'runner.log').open('a',buffering=1) as log:
        proc=subprocess.Popen(argv,cwd=PROJECT_ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              start_new_session=True,close_fds=True)
    (args.output/'runner.pid').write_text(str(proc.pid)+'\n')
    print(json.dumps({'pid':proc.pid,'log':str(args.output/'runner.log'),'status_command':
        f'{sys.executable} -m analysis.run_performance_followup --status --output {args.output}'},ensure_ascii=False),flush=True)


@contextmanager
def quiet_benchmark():
    """Pause only this chat's known LaTeX watcher; never stop unrelated containers."""
    paused=None;caffeine=None
    try:
        result=subprocess.run(['docker','inspect','dp-thesis-watch'],capture_output=True,text=True)
        if result.returncode==0:
            info=json.loads(result.stdout)[0]
            expected=str(PROJECT_ROOT.parents[1]/'thesis')
            owned=any(m.get('Source')==expected and m.get('Destination')=='/thesis' for m in info['Mounts'])
            if owned and info['State']['Running'] and not info['State']['Paused'] and 'latexmk' in info['Config']['Cmd']:
                command(['docker','pause',info['Id']]);paused=info['Id']
        if sys.platform=='darwin' and shutil.which('caffeinate'):
            caffeine=subprocess.Popen(['caffeinate','-i','-w',str(os.getpid())],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        yield {'paused_latex_container':paused,'sleep_inhibition':caffeine is not None}
    finally:
        if paused:command(['docker','unpause',paused],check=False)
        if caffeine is not None:caffeine.terminate();caffeine.wait(timeout=10)


def ensure_images(api,configs,protocol,output,data_root):
    images={};baseline={r['student_id']:r for r in read_csv(RESULTS_ROOT/'performance/raw/performance_candidates.csv')}
    for image in [protocol['k6_image'],'alpine:3.20','curlimages/curl:8.12.1','postgres:16-bookworm']:
        try:info=api.get('/images/'+quote(image,safe='')+'/json')
        except RuntimeError:
            command(['docker','pull',image],timeout=600);info=api.get('/images/'+quote(image,safe='')+'/json')
        images[image]=info['Id']
    try:info=api.get('/images/'+quote(NETWORK_IMAGE,safe='')+'/json')
    except RuntimeError:
        command(['docker','build','-f',str(PROJECT_ROOT/'performance/network-tools.Dockerfile'),'-t',NETWORK_IMAGE,str(PROJECT_ROOT/'performance')],timeout=600,log=output/'network-tools-build.log')
        info=api.get('/images/'+quote(NETWORK_IMAGE,safe='')+'/json')
    images[NETWORK_IMAGE]=info['Id']
    for sid,cfg in configs.items():
        original=baseline[sid]
        if source_digest(data_root/cfg['source'])!=original['source_hash']:
            raise RuntimeError(f'{sid}: student source differs from the reviewed baseline')
        try:info=api.get('/images/'+quote(original['image_id'],safe='')+'/json')
        except RuntimeError:
            experiment=FollowupExperiment(cfg,protocol,output,api,time.monotonic()+protocol['setup_seconds'],data_root=data_root)
            built=experiment.build();info=api.get('/images/'+quote(built['image_id'],safe='')+'/json')
        images[sid]=info['Id']
    return images


def execute_cases(output,cases,configs,protocol,images,api,data_root,fingerprint,progress,stop_on_failure=False):
    cp_dir=output/'checkpoints';cp_dir.mkdir(parents=True,exist_ok=True)
    completed=0
    for case in cases:
        case_fingerprint=hashlib.sha256((fingerprint+json.dumps(case,sort_keys=True)).encode()).hexdigest()
        path=cp_dir/(case['case_id']+'.json')
        cp=json.loads(path.read_text()) if path.exists() else {'case':case,'fingerprint':case_fingerprint,'attempts':[]}
        if cp['fingerprint']!=case_fingerprint:raise RuntimeError('Checkpoint fingerprint mismatch; choose a new output directory')
        attempts=cp['attempts']
        if attempts and attempts[-1]['result']['status']=='completed':completed+=1;continue
        for attempt in range(len(attempts)+1,3):
            run_dir=output/'runs'/case['case_id']/(f'attempt-{attempt}-{time.time_ns()}')
            cfg=configure(configs[case['student_id']],case['variant'])
            if cfg.get('database'):
                cfg['database']['image']=images[cfg['database']['image']]
            experiment=FollowupExperiment(cfg,protocol,output,api,time.monotonic()+protocol['setup_seconds'],data_root=data_root)
            experiment.image=images[case['student_id']]
            experiment.runtime_images=images
            print(f'[{utc()}] {case["case_id"]} attempt {attempt}',flush=True)
            progress('starting',case)
            result=experiment.run_followup(run_dir,case,progress)
            cp['attempts'].append({'attempt':attempt,'run_directory':str(run_dir.relative_to(output)),
                                   'completed_at':utc(),'result':result})
            atomic_json(path,cp)
            print(f'[{utc()}] {case["case_id"]}: {result["status"]}; {result.get("quality_reasons",[])} {result.get("failure_reason","")}',flush=True)
            if result['status']=='completed':completed+=1;break
        if not attempts or attempts[-1]['result']['status']!='completed':
            if stop_on_failure:return False
        progress('case_finished',case)
    return completed==len(cases)


def run(args):
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=True)
    pid_path=output/'runner.pid';pid_path.write_text(str(os.getpid())+'\n')
    metadata_path=output/'followup_metadata.json'
    stored=json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    meta={**stored,'status':'preparing','started_at':stored.get('started_at',utc()),
          'controller_started_at':utc(),'controller_pid':os.getpid(),'planned_cases':48,
          'protocol':dict(PROTOCOL),'host_usage':'not declared; background activity monitored, absence of interference not assumed'}
    meta.pop('failure_reason',None)
    last_update=0
    def progress(phase,case=None):
        nonlocal last_update
        if time.monotonic()-last_update<3 and phase not in ('starting','case_finished'):return
        atomic_json(output/'active_run.json',{'status':meta['status'],'phase':phase,'case':case,
                    'controller_pid':os.getpid(),'updated_at':utc()});last_update=time.monotonic()
    def refresh():
        atomic_json(output/'followup_metadata.json',meta);generate(output);publish(output,args.publish.resolve())
    try:
        progress('preparing')
        api=DockerAPI();info=api.get('/info')
        configs={sid:json.loads((PROJECT_ROOT/'performance/scenarios'/f'{sid}.json').read_text()) for sid in ['mkxup','ziggv']}
        old_path=output/'followup_metadata.json';old=json.loads(old_path.read_text()) if old_path.exists() else {}
        protocol=dict(PROTOCOL);protocol['subnet']=old.get('protocol',{}).get('subnet') or choose_subnet(api)
        images=ensure_images(api,configs,protocol,output,args.data_root.resolve())
        environment={'data_root':str(args.data_root.resolve()),'host':platform.platform(),'architecture':platform.machine(),
                     'docker_version':info.get('ServerVersion'),'docker_cpus':info.get('NCPU'),
                     'docker_memory_bytes':info.get('MemTotal'),'cgroup_version':info.get('CgroupVersion')}
        fingerprint,payload=experiment_fingerprint(configs,protocol,images,environment)
        if any((output/'checkpoints').glob('*.json')) and old.get('fingerprint')!=fingerprint:
            raise RuntimeError('Follow-up protocol/source/environment changed; use a new --output directory')
        meta.update(protocol=protocol,images=images,environment=environment,fingerprint=fingerprint,fingerprint_payload=payload)
        (output/'configurations').mkdir(exist_ok=True)
        for sid,cfg in configs.items():
            for variant in ('original','control'):atomic_json(output/'configurations'/f'{sid}-{variant}.json',configure(cfg,variant))
        refresh()
        with quiet_benchmark() as controls:
            meta.update(controls);pilot_protocol=dict(protocol,idle_seconds=10,warmup_seconds=10,measure_seconds=20,start_lead_seconds=60)
            pilot_key=hashlib.sha256((fingerprint+json.dumps(pilot_protocol,sort_keys=True)).encode()).hexdigest()
            pilot_output=output/'pilot'/pilot_key[:16];pilot_output.mkdir(parents=True,exist_ok=True)
            meta['status']='pilot_running';progress('pilot');atomic_json(output/'followup_metadata.json',meta)
            passed=execute_cases(pilot_output,make_cases(True),configs,pilot_protocol,images,api,args.data_root.resolve(),pilot_key,progress,True)
            atomic_json(pilot_output/'pilot_result.json',{'fingerprint':pilot_key,'passed':passed,'completed_at':utc(),'protocol':pilot_protocol})
            if not passed:raise RuntimeError(f'Pilot did not pass; full matrix not started. Inspect {pilot_output}')
            meta['pilot']={'passed':True,'directory':str(pilot_output.relative_to(output)),'fingerprint':pilot_key}
            if args.pilot:
                meta['status']='pilot_completed';refresh();progress('complete');return
            meta['status']='running';refresh()
            cases=make_cases()
            for case in cases:
                current,_=experiment_fingerprint(configs,protocol,images,environment)
                if current!=fingerprint:raise RuntimeError('Measurement code or student sources changed during the batch')
                execute_cases(output,[case],configs,protocol,images,api,args.data_root.resolve(),fingerprint,progress)
                refresh()
            valid=all(json.loads((output/'checkpoints'/(c['case_id']+'.json')).read_text())['attempts'][-1]['result']['status']=='completed' for c in cases)
            meta['status']='completed' if valid else 'completed_with_limits';meta['completed_at']=utc();refresh();progress('complete')
    except BaseException as error:
        meta['status']='interrupted' if isinstance(error,KeyboardInterrupt) else 'failed';meta['failure_reason']=f'{type(error).__name__}: {error}'
        traceback.print_exc();refresh();progress('stopped')
        if not isinstance(error,KeyboardInterrupt):raise
    finally:
        if pid_path.exists() and pid_path.read_text().strip()==str(os.getpid()):pid_path.unlink()


def main():
    args=arguments();args.output=args.output.resolve();args.publish=args.publish.resolve()
    if args.status:print(json.dumps(status(args.output),ensure_ascii=False,indent=2));return
    if not args.pilot and not args.run_rate_limit_experiments:
        generate(args.output);publish(args.output,args.publish);print(args.output/'REPORT_FOLLOWUP_SK.md');return
    if args.background:detach(args);return
    WORK_ROOT.mkdir(exist_ok=True)
    with (WORK_ROOT/'performance.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('Another performance benchmark owns the global lock')
        def halt(signum,frame):raise KeyboardInterrupt
        signal.signal(signal.SIGTERM,halt)
        run(args)


if __name__=='__main__':main()
