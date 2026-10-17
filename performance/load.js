// One authenticated read per arrival. No response bodies or credentials exported.
import http from 'k6/http';
import { Counter, Trend, Gauge } from 'k6/metrics';
import { fail } from 'k6';
import exec from 'k6/execution';
const cfg = JSON.parse(open('/input/scenario.json'));
const protocol = JSON.parse(__ENV.PROTOCOL);
const total = new Counter('operation_total');
const success = new Counter('success_total');
const errors = new Counter('error_total');
const timeouts = new Counter('timeout_total');
const phaseStart = new Gauge('phase_start_epoch');
const latency = new Trend('success_latency_ms', true);
const stages = {};
let offset = 0;
for (const phase of protocol.phases) {
  stages[phase.name] = {executor: 'constant-arrival-rate', rate: phase.rate,
    timeUnit: '1s', duration: `${phase.seconds}s`, startTime: `${offset}s`,
    preAllocatedVUs: protocol.vus, maxVUs: protocol.vus,
    gracefulStop: '10s'};
  offset += phase.seconds + 10; // drain in-flight requests before the next phase
}
export const options = {scenarios: stages, systemTags: ['scenario', 'status', 'error_code'],
  setupTimeout: '120s', summaryTrendStats: ['med', 'p(95)'], maxRedirects: 0};
function at(obj, path) { return (path || '').split('.').filter(Boolean).reduce((o,k) => o == null ? undefined : o[k], obj); }
function valid(r) {
  if (r.status !== cfg.read.status) return false;
  try {
    const data = at(r.json(), cfg.read.array_path);
    return Array.isArray(data) && data.length === cfg.read.expected_count &&
      data.every(x => cfg.read.required_fields.every(k => at(x,k) != null)) &&
      (!cfg.read.marker_field || (data.every(x => String(at(x,cfg.read.marker_field)).startsWith(cfg.read.marker_prefix)) &&
        new Set(data.map(x => String(at(x,cfg.read.marker_field)))).size === cfg.read.expected_count));
  } catch (_) { return false; }
}
function read(user) {
  return http.get(`http://backend:${cfg.port}${cfg.read.path}`, {
    headers: {Authorization: `Bearer ${user.token}`}, cookies: user.cookies,
    timeout: '8s', redirects: 0, tags: {name: 'read_operation'}});
}
export function setup() {
  const users = [];
  for (const body of cfg.login.users) {
    const r = http.post(`http://backend:${cfg.port}${cfg.login.path}`, JSON.stringify(body),
      {headers: {'Content-Type':'application/json'}, timeout:'8s', redirects:0});
    if (r.status !== cfg.login.status) fail('Login status mismatch');
    let token;
    try { token = at(r.json(),cfg.login.token_path); } catch (_) { fail('Login JSON mismatch'); }
    const cookies = {};
    for (const [name, values] of Object.entries(r.cookies || {})) cookies[name] = values[0].value;
    if (!token && Object.keys(cookies).length === 0) fail('Missing authentication');
    const user = {token: token || '', cookies};
    const probe = read(user);
    if (!valid(probe)) {
      let count = 'not_array', fields = '';
      try { const a = at(probe.json(),cfg.read.array_path); if(Array.isArray(a)) {count=a.length; fields=a.length?Object.keys(a[0]).join(','):'';} } catch (_) {}
      fail(`Read validation failed: status=${probe.status}, items=${count}, fields=${fields}`);
    }
    users.push(user);
  }
  if (users.length !== 10) fail('Exactly 10 synthetic students required');
  return users;
}
export default function(users) {
  phaseStart.add(exec.scenario.startTime / 1000);
  const user = users[exec.scenario.iterationInTest % users.length];
  const r = read(user);
  total.add(1);
  if (valid(r)) {success.add(1); latency.add(r.timings.duration);}
  else {errors.add(1); if (r.error_code === 1050) timeouts.add(1);}
}
