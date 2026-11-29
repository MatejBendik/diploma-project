"""Matched source-IP experiments. Student application sources are never edited."""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
import hashlib
import ipaddress
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import time

from .core import (Collector, Experiment, HERE, atomic_json, command, percentile,
                   source_digest, summarize_resource, utc)

NETWORK_IMAGE='psi-followup/network-tools:1'
CONTROL_ENV={'mkxup':{'APP_RATE_LIMIT_ENABLED':'false'},
             'ziggv':{'RATE_LIMIT_MAX':'1000000','LOGIN_RATE_LIMIT_MAX':'1000000'}}
PROTOCOL={'idle_seconds':30,'warmup_seconds':30,'measure_seconds':180,'drain_seconds':10,
          'sample_seconds':1,'start_lead_seconds':90,'generator_cpus':1,'generator_memory':'1g',
          'worker_count':10,'vus_per_worker':10,'request_timeout_seconds':8,
          'backend_cpus':2,'backend_memory':'1g','database_cpus':1,'database_memory':'1g',
          'k6_image':'grafana/k6:1.3.0','setup_seconds':1800,'rates':[5,20],'repetitions':3}


def container_logs(name):
    result=subprocess.run(['docker','logs',name],capture_output=True,text=True)
    return result.stdout+result.stderr


def expected_worker_operations(rate, seconds, worker):
    return max(0,math.ceil((seconds-worker/rate)*rate/10-1e-9))


def configure(original, variant):
    cfg=copy.deepcopy(original)
    if variant=='control':cfg['environment'].update(CONTROL_ENV[cfg['student_id']])
    elif variant!='original':raise ValueError('Unknown limiter variant')
    return cfg


def choose_subnet(api):
    used=[ipaddress.ip_network(c['Subnet']) for n in api.get('/networks')
          for c in ((n.get('IPAM') or {}).get('Config') or []) if c.get('Subnet')]
    for prefix in ['172.30','172.31','10.241','10.242']:
        for index in range(240,255):
            candidate=ipaddress.ip_network(f'{prefix}.{index}.0/24')
            if not any(candidate.version==x.version and candidate.overlaps(x) for x in used):return str(candidate)
    raise RuntimeError('No non-overlapping private Docker subnet available')


def points(path):
    if not path.exists():return
    with path.open() as f:
        for line in f:
            try:obj=json.loads(line)
            except json.JSONDecodeError:continue
            if obj.get('type')=='Point':yield obj


def ready_workers(run_dir):
    return {int(obj['data']['tags']['worker']) for p in run_dir.glob('worker-*.jsonl')
            for obj in points(p) if obj['metric']=='followup_ready' and obj['data']['value']>=1}


def merge_workers(run_dir, protocol, load_start):
    groups=defaultdict(lambda:defaultdict(list));status=Counter();headers=[]
    for path in sorted(run_dir.glob('worker-*.jsonl')):
        worker=int(path.stem.split('-')[1])
        for obj in points(path):
            data=obj['data'];tags=data.get('tags',{});metric=obj['metric']
            phase=tags.get('phase') or ('load' if tags.get('scenario')=='load' else None)
            if phase not in ('login','preflight','warmup','load'):continue
            groups[(worker,phase)][metric].append(data['value'])
            if metric=='followup_http_status':status[(worker,phase,tags['status'])]+=data['value']
            if metric=='followup_limit_header':headers.append({'worker':worker,'phase':phase,'header':tags['header'],'value':data['value']})
    worker_rows=[];all_phases={}
    for phase in ('login','preflight','warmup','load'):
        pooled=defaultdict(list)
        for worker in range(10):
            metrics=groups[(worker,phase)]
            for name,values in metrics.items():pooled[name].extend(values)
            duration=protocol['measure_seconds'] if phase=='load' else protocol['warmup_seconds'] if phase=='warmup' else None
            row=summarize_metrics(metrics,duration,load_start if phase=='load' else None)
            worker_rows.append({'worker':worker,'phase':phase,**row})
        duration=protocol['measure_seconds'] if phase=='load' else protocol['warmup_seconds'] if phase=='warmup' else None
        all_phases[phase]=summarize_metrics(pooled,duration,load_start if phase=='load' else None)
    header_groups=defaultdict(list)
    for row in headers:header_groups[(row['worker'],row['phase'],row['header'])].append(row['value'])
    compact_headers=[{'worker':key[0],'phase':key[1],'header':key[2],'samples':len(values),
                     'first':values[0],'last':values[-1],'min':min(values),'max':max(values)}
                    for key,values in sorted(header_groups.items())]
    return {'phases':all_phases,'workers':worker_rows,
            'status_counts':[{'worker':k[0],'phase':k[1],'http_status':k[2],'operations':v} for k,v in sorted(status.items())],
            'limit_headers':compact_headers}


def summarize_metrics(metrics, duration, load_start):
    def count(name):return int(sum(metrics.get('followup_'+name,[])))
    operations=count('total');successes=count('success');rejections=metrics.get('followup_429_epoch',[])
    values=metrics.get('followup_success_latency_ms',[])
    return {'operations':operations,'successes':successes,'errors':count('error'),
            'content_errors':count('content_error'),'timeouts':count('timeout'),
            'dropped_iterations':int(sum(metrics.get('dropped_iterations',[]))),
            'successful_rps':successes/duration if duration else None,
            'achieved_rps':operations/duration if duration else None,
            'error_rate':(operations-successes)/operations if operations else None,
            'p95_ms':percentile(values,.95),'latency_median_ms':percentile(values,.5),
            'http_429':len(rejections),
            'first_429_seconds':max(0,min(rejections)-load_start) if rejections and load_start is not None else None}


def ip_evidence(text, expected):
    counts=Counter()
    for line in text.splitlines():
        match=re.search(r'\bIP (\d+\.\d+\.\d+\.\d+)\.\d+ > ',line)
        if match and match.group(1) in expected:counts[match.group(1)]+=1
    return {'expected':sorted(set(expected)),'observed':sorted(counts),'connections':dict(counts)}


def experiment_fingerprint(configs, protocol, images, environment):
    code={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in
          ['followup_load.js','followup_experiment.py','core.py','network-tools.Dockerfile']}
    runner=HERE.parent/'run_performance_followup.py'
    code['runner']=hashlib.sha256(runner.read_bytes()).hexdigest()
    sources={sid:source_digest(Path(environment['data_root'])/cfg['source']) for sid,cfg in configs.items()}
    payload={'configs':configs,'protocol':protocol,'images':images,'environment':environment,'code':code,'sources':sources,'seeds':source_digest(HERE/'seeds')}
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),payload


class FollowupExperiment(Experiment):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.name='psi-followup-'+self.cfg['student_id']
        self.network=self.name+'-net';self.backend=self.name+'-backend';self.database=self.name+'-db'
        self.observer=self.name+'-observer';self.generator=self.name+'-k6';self.helper=self.name+'-addresses'
        self.roles={'backend':self.backend}
        if self.cfg.get('database'):self.roles['database']=self.database

    def create_network(self):
        net=ipaddress.ip_network(self.protocol['subnet']);self.addresses=[str(net.network_address+i) for i in range(10,20)]
        args=['docker','network','create','--internal','--label','psi.followup=true','--subnet',str(net)]
        for i,ip in enumerate(self.addresses[1:]):args+=['--aux-address',f'worker{i+1}={ip}']
        command(args+[self.network])

    def cleanup(self):
        for name in (self.observer,self.helper,self.generator):command(['docker','rm','-f','-v',name],check=False)
        super().cleanup()

    def run_followup(self, run_dir, case, progress=None):
        run_dir.mkdir(parents=True,exist_ok=True);p=dict(self.protocol,rate=case['rate'])
        atomic_json(run_dir/'scenario.json',self.cfg);atomic_json(run_dir/'protocol.json',p)
        collector=None;result={'status':'failed','quality_reasons':[]}
        try:
            self.start(run_dir)
            start_epoch=time.time()+p['start_lead_seconds'];load_start=start_epoch+p['warmup_seconds']
            mapping=[self.addresses[i] if case['ip_count']==10 else self.addresses[0] for i in range(10)]
            atomic_json(run_dir/'schedule.json',{'warmup_start_epoch':start_epoch,'load_start_epoch':load_start,
                        'workers':[{'worker':i,'source_ip':mapping[i],'account_index':i,'expected_load_operations':expected_worker_operations(p['rate'],p['measure_seconds'],i)} for i in range(10)]})
            shell=['pids=""','while [ ! -f /input/go ]; do sleep 0.1; done']
            for i,ip in enumerate(mapping):
                shell.append(f'(if WORKER_ID={i} START_EPOCH={start_epoch:.6f} k6 --address=127.0.0.1:{6565+i} run --local-ips={ip} --out json=/input/worker-{i}.jsonl /scripts/followup_load.js > /input/worker-{i}.log 2>&1; then code=0; else code=$?; fi; echo "$code" > /input/worker-{i}.exit; exit "$code") &')
                shell.append('pids="$pids $!"')
                # Authentication is preparation, not a concurrent-login benchmark.
                shell.append(f'until grep -q \'"metric":"followup_ready".*"value":1\' /input/worker-{i}.jsonl 2>/dev/null; do')
                shell.append(f'  if [ -f /input/worker-{i}.exit ]; then for oldpid in $pids; do kill "$oldpid" 2>/dev/null || true; done; exit 1; fi')
                shell.append('  sleep 0.1')
                shell.append('done')
            shell+=['result=0','i=0','for pid in $pids; do','  if wait "$pid"; then code=0; else code=$?; result=1; fi',
                    '  echo "$code" > "/input/worker-$i.exit"','  i=$((i+1))','done','exit "$result"']
            (run_dir/'workers.sh').write_text('\n'.join(shell)+'\n')
            command(['docker','run','-d','--name',self.generator,'--network',self.network,'--ip',self.addresses[0],
                     '--label','psi.followup=true','--cpus',str(p['generator_cpus']),'--memory',p['generator_memory'],
                     '--memory-swap',p['generator_memory'],'--user','0','--mount',f'type=bind,source={run_dir.resolve()},target=/input',
                     '--mount',f'type=bind,source={HERE},target=/scripts,readonly','--entrypoint','sh',self.runtime_images[p['k6_image']],'/input/workers.sh'])
            aliases='; '.join(f'ip addr add {ip}/24 dev eth0' for ip in self.addresses[1:])
            command(['docker','run','--rm','--name',self.helper,'--network','container:'+self.generator,'--cap-add','NET_ADMIN',
                     '--label','psi.followup=true',self.runtime_images['alpine:3.20'],'sh','-ec',aliases],timeout=30)
            command(['docker','exec',self.generator,'ip','address','show','dev','eth0'],log=run_dir/'configured-addresses.log')
            command(['docker','run','-d','--name',self.observer,'--network','container:'+self.backend,
                     '--cap-drop','ALL','--cap-add','NET_RAW','--label','psi.followup=true',
                     '--cpus','0.2','--memory','64m','--entrypoint','tcpdump',self.runtime_images[NETWORK_IMAGE],
                     '-l','-nn','-tt','-p','-i','eth0',f'tcp dst port {self.cfg["port"]} and (tcp[tcpflags] & tcp-syn != 0)'])
            for _ in range(30):
                if 'listening on' in container_logs(self.observer):break
                time.sleep(.1)
            if not self.api.get('/containers/'+self.observer+'/json')['State']['Running']:raise RuntimeError('TCP observer failed')
            roles={**self.roles,'generator':self.generator,'observer':self.observer}
            atomic_json(run_dir/'containers.json',{role:self.api.get('/containers/'+name+'/json')['Id'] for role,name in roles.items()})
            collector=Collector(self.api,roles,run_dir/'resources.jsonl',p['sample_seconds']);collector.phase='preparation';collector.start()
            (run_dir/'go').touch();deadline=load_start+p['measure_seconds']+p['drain_seconds']+45
            while time.time()<deadline:
                now=time.time()
                if now>=start_epoch-p['idle_seconds']:
                    if ready_workers(run_dir)!=set(range(10)):raise RuntimeError('Workers not ready before idle baseline')
                    collector.phase='idle' if now<start_epoch else 'warmup' if now<load_start else 'load' if now<load_start+p['measure_seconds'] else 'drain'
                if progress:progress(collector.phase,case)
                if any(int(path.read_text().strip())!=0 for path in run_dir.glob('worker-*.exit')):raise RuntimeError('A k6 worker failed; inspect worker logs')
                state=self.api.get('/containers/'+self.generator+'/json')['State']
                if not state['Running']:
                    if state['OOMKilled']:raise RuntimeError('Generator OOM')
                    if state['ExitCode']!=0:raise RuntimeError('Generator failed')
                    break
                collector.wait(.5)
            else:raise TimeoutError('Generator exceeded experiment deadline')
            collector.close();collector=None
            command(['docker','kill','--signal','INT',self.observer],check=False)
            command(['docker','wait',self.observer],timeout=10,check=False)
            capture=container_logs(self.observer)
            (run_dir/'tcp-metadata.log').write_text(capture)
            result.update(merge_workers(run_dir,p,load_start));result['source_ips']=ip_evidence(capture,mapping)
            result['load_start_epoch']=load_start
            reasons=[]
            if result['source_ips']['observed']!=result['source_ips']['expected']:reasons.append('unexpected_source_ip_set')
            for worker in result['workers']:
                phase=worker['phase'];expected=expected_worker_operations(p['rate'],p['measure_seconds'],worker['worker']) if phase=='load' else expected_worker_operations(1,p['warmup_seconds'],worker['worker']) if phase=='warmup' else 1
                # Arrival windows may include one scheduler boundary operation, never a missing share.
                if abs(worker['operations']-expected)>1:reasons.append(f'worker_{worker["worker"]}_{phase}_arrival_count')
                if worker['dropped_iterations']:reasons.append('dropped_iterations')
            sample_rows=[json.loads(x) for x in (run_dir/'resources.jsonl').read_text().splitlines()]
            result['resources']=[]
            for phase,start,duration in [('idle',start_epoch-p['idle_seconds'],p['idle_seconds']),('warmup',start_epoch,p['warmup_seconds']),('load',load_start,p['measure_seconds'])]:
                for role in roles:
                    rows=[x for x in sample_rows if x['role']==role and start<=x['epoch']<start+duration]
                    summary=summarize_resource(rows)
                    result['resources'].append({'phase':phase,'role':role,**summary})
                    if summary['sample_count']<max(1,duration/p['sample_seconds']*.8) or summary['telemetry_errors'] or summary.get('working_set_bytes_mean') is None or summary.get('cpu_percent_mean') is None:reasons.append(f'{phase}_{role}_telemetry')
                    if role=='generator' and (summary.get('cpu_percent_mean') or 0)>90*p['generator_cpus']:reasons.append('generator_cpu_saturated')
                host=[x['host_cpu_percent'] for x in sample_rows if x['role']=='host' and start<=x['epoch']<start+duration and x.get('host_cpu_percent') is not None]
                if host and sum(host)/len(host)>85:reasons.append('host_cpu_saturated')
            result['quality_reasons']=sorted(set(reasons));result['status']='limited' if reasons else 'completed'
        except KeyboardInterrupt:
            result.update(status='failed',failure_reason='Interrupted before a complete measurement')
            raise
        except Exception as error:
            result.update(status='failed',failure_reason=f'{type(error).__name__}: {error}')
        finally:
            if collector is not None:collector.close()
            for role,name in {**self.roles,'generator':self.generator,'observer':self.observer}.items():
                command(['docker','logs',name],check=False,log=run_dir/(role+'.log'))
            atomic_json(run_dir/'result.json',result)
            self.cleanup()
        return result
