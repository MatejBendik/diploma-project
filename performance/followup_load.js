// One worker owns one synthetic account and one actual local address.
import http from 'k6/http';
import {Counter, Trend} from 'k6/metrics';
import {sleep, fail} from 'k6';
const cfg = JSON.parse(open('/input/scenario.json'));
const p = JSON.parse(open('/input/protocol.json'));
const worker = Number(__ENV.WORKER_ID);
const startEpoch = Number(__ENV.START_EPOCH);
const total = new Counter('followup_total');
const successes = new Counter('followup_success');
const errors = new Counter('followup_error');
const contentErrors = new Counter('followup_content_error');
const timeouts = new Counter('followup_timeout');
const statuses = new Counter('followup_http_status');
const latency = new Trend('followup_success_latency_ms', true);
const rejected = new Trend('followup_429_epoch');
const ready = new Counter('followup_ready');
const limitHeaders = new Trend('followup_limit_header');
const offset = worker / p.rate;
export const options = {
  scenarios: {
    load: {executor:'constant-arrival-rate',exec:'load',rate:p.rate,timeUnit:'10s',
      duration:`${p.measure_seconds-offset}s`,startTime:`${offset}s`,
      preAllocatedVUs:10,maxVUs:10,gracefulStop:'10s'},
  },
  setupTimeout:`${p.start_lead_seconds+p.warmup_seconds+60}s`,maxRedirects:0,
  tags:{worker:String(worker)},systemTags:['scenario','status','error_code'],
};
function at(obj,path) {
  return (path||'').split('.').filter(Boolean).reduce((o,k)=>o==null?undefined:o[k],obj);
}
function valid(r) {
  if(r.status!==cfg.read.status)return false;
  try {
    const a=at(r.json(),cfg.read.array_path);
    return Array.isArray(a)&&a.length===cfg.read.expected_count&&
      a.every(x=>cfg.read.required_fields.every(k=>at(x,k)!=null))&&
      (!cfg.read.marker_field||(a.every(x=>String(at(x,cfg.read.marker_field)).startsWith(cfg.read.marker_prefix))&&
        new Set(a.map(x=>String(at(x,cfg.read.marker_field)))).size===cfg.read.expected_count));
  } catch(_){return false;}
}
function record(r,phase,ok,checkContent) {
  const tags={phase,worker:String(worker)};
  total.add(1,tags);statuses.add(1,{...tags,status:String(r.status)});
  if(ok)successes.add(1,tags);
  else {errors.add(1,tags);if(r.error_code===1050)timeouts.add(1,tags);
    if(checkContent&&r.status===cfg.read.status)contentErrors.add(1,tags);}
  if(checkContent&&ok)latency.add(r.timings.duration,tags);
  if(r.status===429) {
    rejected.add(Date.now()/1000,tags);
    for(const key of ['Retry-After','Ratelimit-Limit','Ratelimit-Remaining','Ratelimit-Reset']) {
      const entry=Object.entries(r.headers).find(([name])=>name.toLowerCase()===key.toLowerCase());
      const value=entry?Number(entry[1]):NaN;
      if(Number.isFinite(value))limitHeaders.add(value,{...tags,header:key});
    }
  }
}
function read(user) {
  return http.get(`http://backend:${cfg.port}${cfg.read.path}`,{
    headers:{Authorization:`Bearer ${user.token}`},cookies:user.cookies,
    timeout:'8s',redirects:0,tags:{name:'read_operation'}});
}
export function setup() {
  const r=http.post(`http://backend:${cfg.port}${cfg.login.path}`,JSON.stringify(cfg.login.users[worker]),{
    headers:{'Content-Type':'application/json'},timeout:'8s',redirects:0,tags:{name:'login'}});
  record(r,'login',r.status===cfg.login.status,false);
  if(r.status!==cfg.login.status)fail(`Worker ${worker}: login status ${r.status}`);
  let token='';try{token=at(r.json(),cfg.login.token_path)||'';}catch(_){fail('Login JSON mismatch');}
  const cookies={};for(const [name,values] of Object.entries(r.cookies||{}))cookies[name]=values[0].value;
  if(!token&&Object.keys(cookies).length===0)fail('Missing authentication');
  const user={token,cookies};const probe=read(user);const ok=valid(probe);record(probe,'preflight',ok,true);
  if(!ok)fail(`Worker ${worker}: preflight status ${probe.status}`);
  ready.add(1,{phase:'ready',worker:String(worker)});
  const remaining=startEpoch-Date.now()/1000;
  if(remaining<0)fail('Missed synchronized start');
  for(let second=worker;second<p.warmup_seconds;second+=10) {
    sleep(Math.max(0,startEpoch+second-Date.now()/1000));
    const response=read(user);record(response,'warmup',valid(response),true);
  }
  const untilLoad=startEpoch+p.warmup_seconds-Date.now()/1000;
  if(untilLoad<0)fail('Warmup missed synchronized load start');
  sleep(untilLoad);return user;
}
export function load(user){const r=read(user);record(r,'load',valid(r),true);}
