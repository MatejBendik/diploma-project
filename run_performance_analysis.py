"""Checkpointed PSI quality measurements, separate from previous validation outputs."""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path
from .paths import OUTPUT_ROOT, WORK_ROOT, add_data_root, data_root
from .performance.core import (INVENTORY, HERE, DEFAULT_PROTOCOL, DockerAPI, Experiment,
    aggregate, atomic_json, candidates, command, fingerprint, source_digest, utc)


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    add_data_root(p)
    p.add_argument('--inventory', type=Path, default=INVENTORY)
    p.add_argument('--output', type=Path, default=OUTPUT_ROOT / 'performance_full_cohort')
    p.add_argument('--config-dir', type=Path, default=HERE / 'scenarios')
    p.add_argument('--students', default='', help='Comma-separated candidate IDs; default all 16')
    p.add_argument('--prepare-only', action='store_true')
    p.add_argument('--quick', action='store_true', help='Short integration pilot, never a full benchmark')
    p.add_argument('--no-resume', action='store_true', help='Archive checkpoint and repeat this configuration')
    p.add_argument('--protocol', type=Path, help='JSON overrides; saved and fingerprinted')
    return p.parse_args()


def _main(args=None):
    args = args if args is not None else parse_args(); output = args.output.expanduser().resolve()
    source_root = data_root(getattr(args, 'data_root', None))
    protocol = dict(DEFAULT_PROTOCOL)
    if args.protocol:
        protocol.update(json.loads(args.protocol.read_text()))
    if args.quick:
        protocol.update({'stage_seconds': 3, 'idle_seconds': 2, 'warmup_seconds': 2,
            'repetitions': 1, 'soak_seconds': 10, 'recovery_seconds': 3, 'vus': 30})
    if protocol['repetitions'] < 1 or any(protocol[k] <= 0 for k in ('stage_seconds','soak_seconds','sample_seconds','setup_seconds','vus')) or not protocol['rates'] or any(r <= 0 for r in protocol['rates']):
        raise SystemExit('Invalid protocol: positive durations, rates and repetition count required')
    inventory = candidates(Path(getattr(args, 'inventory', INVENTORY)).expanduser().resolve())
    output.mkdir(parents=True, exist_ok=True)
    selected = args.students.split(',') if args.students else sorted(inventory)
    if set(selected) - inventory.keys():
        raise SystemExit('Unknown candidate ID')
    api = DockerAPI(); info = api.get('/info'); version = api.get('/version')
    try:
        import psutil
    except ImportError:
        raise SystemExit("Install the performance extra: pip install -e '.[performance]'")
    environment = {'python_version': platform.python_version(), 'psutil_version': psutil.__version__, 'docker_version': version['Version'], 'docker_api_version': version['ApiVersion'],
        'architecture': info['Architecture'], 'docker_cpus': info['NCPU'], 'docker_memory_bytes': info['MemTotal'],
        'os': info['OperatingSystem'], 'kernel': info['KernelVersion'], 'cgroup_version': info.get('CgroupVersion'),
        'host_platform': platform.platform(), 'host_machine': platform.machine(),
        'host_usage': 'concurrent_use_uncontrolled'}
    # Resolve immutable tool image identities before checkpoint comparison.
    for image in (protocol['k6_image'], 'curlimages/curl:8.12.1'):
        try:
            image_info = api.get('/images/' + image + '/json')
        except RuntimeError:
            command(['docker', 'pull', image], timeout=600)
            image_info = api.get('/images/' + image + '/json')
        environment[image + '_id'] = image_info['Id']
    evaluated={}
    for sid in selected:
        path=args.config_dir/(sid+'.json')
        cfg=json.loads(path.read_text()) if path.exists() else {'student_id':sid,'unit_id':'','scenario_id':'','assessment':'missing_configuration','reason':'No reviewed backend scenario adapter available'}
        if cfg['student_id']!=sid: raise SystemExit('Scenario student_id mismatch')
        source_hash=source_digest(source_root/cfg['source']) if cfg.get('source') else ''
        fp=fingerprint(cfg,protocol,source_hash,environment)
        evaluated[sid]=(cfg,source_hash,fp)
        cp=output/'checkpoints'/(sid+'.json')
        if cp.exists() and not args.no_resume and json.loads(cp.read_text())['assessment']['fingerprint']!=fp:
            raise SystemExit(f'{sid}: checkpoint configuration changed. Use a new output directory or --no-resume.')
    for sid,(cfg,source_hash,fp) in evaluated.items():
        cp=output/'checkpoints'/(sid+'.json')
        if cp.exists() and args.no_resume:
            atomic_json(output/'history'/(sid+'-'+str(time.time_ns())+'.json'),json.loads(cp.read_text()))
            cp.unlink()
        if not cp.exists():
            atomic_json(cp,{'generation':str(time.time_ns()),'assessment':{'student_id':sid,'unit_id':cfg.get('unit_id',''),'scenario_id':cfg.get('scenario_id',''),
                'source_hash':source_hash,'fingerprint':fp,'status':cfg.get('assessment','pending'),'reason':cfg.get('reason','')},'runs':[]})
    atomic_json(output / 'performance_metadata.json', {'started_at': utc(), 'protocol': protocol,
        'environment': environment, 'selected_students': selected, 'all_candidate_count': len(inventory),
        'quick_pilot': args.quick, 'interpretation': 'Availability-selected sample, not representative of the full cohort'})
    for sid in selected:
        path=args.config_dir / (sid+'.json')
        if path.exists():
            atomic_json(output / 'configurations' / (sid+'.json'),json.loads(path.read_text()))
    aggregate(output)
    for student in selected:
        atomic_json(output / 'active_run.json',{'student_id':student,'phase':'preparation','updated_at':utc()})
        print(f'[{student}] assess / prepare', flush=True)
        cfg,source_hash,fp=evaluated[student]
        cp=output/'checkpoints'/(student+'.json')
        record=json.loads(cp.read_text())
        assessment = record['assessment']
        if cfg.get('assessment'):
            atomic_json(cp, record); aggregate(output); continue
        experiment = Experiment(cfg, protocol, output, api, time.monotonic() + protocol['setup_seconds'], data_root=source_root)
        if assessment['status'] != 'prepared' and assessment['status'] != 'measured':
            try:
                if source_digest(experiment.source)!=source_hash:
                    raise SystemExit(f'{student}: source changed during batch preparation')
                image_info = experiment.build()
                architecture = image_info['image_architecture']
                native = {'aarch64':'arm64','x86_64':'amd64'}.get(environment['architecture'],environment['architecture'])
                assessment.update(image_info); assessment['emulated'] = architecture != native
                prep = experiment.run(output / 'runs' / student / (fp[:12] + '-' + record['generation'] + '-preflight'),
                    [{'name':'preflight','rate':1,'seconds':1}], prepare=True)
                if prep['status'] == 'failed':
                    assessment.update(status='application_or_scenario_error', reason=prep['failure_category'])
                else:
                    assessment.update(status='prepared', reason='', prepared_at=utc())
            except Exception as e:
                logs = []
                for role,name in experiment.roles.items():
                    log_path=output / 'reports' / student / (role+'-startup.log')
                    command(['docker','logs',name], check=False, log=log_path)
                    logs.append(log_path.read_text())
                build_log = output / 'reports' / student / 'build.log'
                if build_log.exists(): logs.append(build_log.read_text())
                from .performance.core import classify_failure
                assessment.update(status=classify_failure('\n'.join(logs),e),
                    reason=f'{type(e).__name__}: {e}')
                experiment.cleanup()
            atomic_json(cp, record); aggregate(output)
        if assessment['status'] not in ('prepared','measured') or args.prepare_only:
            print(f'[{student}] {assessment["status"]}: {assessment.get("reason","")}',flush=True)
            continue
        # Image may have been removed between sessions. Recreate before continuing.
        try:
            existing_image=api.get('/images/' + experiment.image + '/json')
            if existing_image['Id'] != assessment.get('image_id'):
                raise SystemExit(f'{student}: image identity changed; repeat in a new output directory')
        except RuntimeError:
            image_info = experiment.build()
            if image_info['image_id'] != assessment.get('image_id'):
                raise SystemExit(f'{student}: rebuilt image differs; repeat in a new output directory')
        tasks = [('stages', i + 1) for i in range(protocol['repetitions'])] + [('soak',1)]
        for kind, repetition in tasks:
            previous = [r for r in record['runs'] if r['kind']==kind and r['repetition']==repetition]
            if previous and (previous[-1]['status']=='completed' or len(previous)>=2):
                continue
            for attempt in range(len(previous) + 1, 3):
                run_id = f'{student}-{fp[:12]}-{record["generation"]}-{kind}-{repetition}-{attempt}'
                phases = ([{'name':'warmup','rate':1,'seconds':protocol['warmup_seconds']}] +
                    [{'name':f'load_{rate}','rate':rate,'seconds':protocol['stage_seconds']} for rate in protocol['rates']]) if kind=='stages' else [{'name':'soak','rate':1,'seconds':protocol['soak_seconds']}]
                atomic_json(output / 'active_run.json',{'student_id':student,'run_id':run_id,'phase':'measurement','updated_at':utc()})
                started = utc(); print(f'[{student}] {kind} {repetition}, attempt {attempt}',flush=True)
                try:
                    result = experiment.run(output / 'runs' / student / run_id, phases, recovery=kind=='soak')
                except Exception as e:
                    state_path=output / 'runs' / student / run_id / 'container_states.json'
                    states=json.loads(state_path.read_text()) if state_path.exists() else {}
                    category='oom_killed' if any(v.get('OOMKilled') for k,v in states.items() if k in ('backend','database')) else 'application_crash' if any(not v.get('Running',True) for k,v in states.items() if k in ('backend','database')) else type(e).__name__
                    result = {'status':'failed','failure_category':category,'failure_detail':str(e), 'phases':[], 'resources':[], 'container_states':states}
                    experiment.cleanup()
                run = {'student_id':student,'unit_id':cfg['unit_id'],'scenario_id':cfg['scenario_id'],
                    'run_id':run_id,'repetition':repetition,'attempt':attempt,'kind':kind,'fingerprint':fp,
                    'started_at':started,'completed_at':utc(),**result}
                atomic_json(output / 'runs' / student / run_id / 'result.json', run)
                record['runs'].append(run); atomic_json(cp,record); aggregate(output)
                if result['status'] != 'limited':
                    break
            if record['runs'][-1]['status']=='failed':
                break
        assessment['status'] = 'measured' if any(r['status'] in ('completed','limited') for r in record['runs']) else 'measurement_failed'
        atomic_json(cp,record); aggregate(output)
        print(f'[{student}] {assessment["status"]}',flush=True)
    aggregate(output)
    from .generate_performance_charts import generate
    generate(output)
    atomic_json(output / 'active_run.json',{'phase':'completed','updated_at':utc()})
    print(f'Outputs: {output}', flush=True)


def main():
    args = parse_args()
    import fcntl
    lock_path = WORK_ROOT / 'performance.lock'
    lock_path.parent.mkdir(exist_ok=True)
    with lock_path.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another performance runner is active; only one project may run at a time.')
        try:
            _main(args)
        except KeyboardInterrupt:
            names=command(['docker','ps','-a','--filter','label=psi.performance=true','--format','{{.Names}}'],check=False).splitlines()
            if names: command(['docker','rm','-f','-v',*names],check=False)
            print('Interrupted. Finalized checkpoints remain resumable.',flush=True)
            raise SystemExit(130)


if __name__ == '__main__':
    main()
