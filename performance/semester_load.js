// Reviewed login/read contracts only. Never export tokens, cookies or response bodies.
import http from 'k6/http';
import { Counter, Trend, Gauge } from 'k6/metrics';
import { fail } from 'k6';
import exec from 'k6/execution';

const cfg = JSON.parse(open('/input/scenario.json'));
const protocol = JSON.parse(__ENV.PROTOCOL);
const readinessOnly = protocol.mode === 'readiness';
const names = ['operation_total', 'success_total', 'error_total', 'timeout_total',
  'http_429', 'http_5xx', 'content_errors', 'other_http_errors',
  'login_attempts', 'login_passes', 'preflight_read_attempts', 'preflight_read_passes',
  'setup_http_429', 'setup_timeouts'];
const counters = {};
for (const name of names) counters[name] = new Counter(name);
const latency = new Trend('success_latency_ms', true);
const phaseStart = new Gauge('phase_start_epoch');
const scenarios = {};
let offset = 0;
for (const phase of protocol.phases) {
  scenarios[phase.name] = { executor: 'constant-arrival-rate', rate: phase.rate,
    timeUnit: '1s', duration: `${phase.seconds}s`, startTime: `${offset}s`,
    preAllocatedVUs: protocol.vus, maxVUs: protocol.vus,
    gracefulStop: `${protocol.drain_seconds}s` };
  offset += phase.seconds + protocol.drain_seconds;
}
if (protocol.mode === 'validation') {
  scenarios.validation = { executor: 'shared-iterations', vus: 1, iterations: 1 };
}
export const options = { scenarios, maxRedirects: 0,
  setupTimeout: `${Math.max(120, (cfg.login?.users.length ?? 0) * protocol.request_seconds * 2 + 20)}s`,
  systemTags: ['scenario', 'status', 'error_code'], summaryTrendStats: ['med', 'p(95)'] };

function at(value, path) {
  return (path || '').split('.').filter(Boolean).reduce((obj, key) => obj == null ? undefined : obj[key], value);
}
function valid(response) {
  if (response.status !== cfg.read.status) return false;
  try {
    const items = at(response.json(), cfg.read.array_path);
    if (!Array.isArray(items) || items.length !== cfg.read.expected_count) return false;
    if (!items.every(item => cfg.read.required_fields.every(key => at(item, key) != null))) return false;
    if (cfg.read.marker_field) {
      const markers = items.map(item => String(at(item, cfg.read.marker_field)));
      if (!markers.every(value => value.startsWith(cfg.read.marker_prefix || ''))) return false;
      if (new Set(markers).size !== items.length) return false;
    }
    for (const expected of cfg.read.expected_items || []) {
      if (!items.some(item => Object.entries(expected).every(([key, value]) => at(item, key) === value))) return false;
    }
    return true;
  } catch (_) { return false; }
}
function read(user) {
  http.cookieJar().clear(cfg.base_url);
  return http.get(cfg.base_url + cfg.read.path, {
    headers: user.token ? { Authorization: `Bearer ${user.token}` } : {},
    cookies: user.cookies, timeout: `${protocol.request_seconds}s`, redirects: 0,
    tags: { name: 'reviewed_read' } });
}
function setupResult(response) {
  if (response.status === 429) counters.setup_http_429.add(1);
  if (response.error_code === 1050) counters.setup_timeouts.add(1);
}
export function setup() {
  if (readinessOnly) return [];
  const users = [];
  for (const body of cfg.login.users) {
    http.cookieJar().clear(cfg.base_url);
    counters.login_attempts.add(1);
    const response = http.post(cfg.base_url + cfg.login.path, JSON.stringify(body), {
      headers: { 'Content-Type': 'application/json' }, timeout: `${protocol.request_seconds}s`,
      redirects: 0, tags: { name: 'reviewed_login' } });
    setupResult(response);
    if (response.status !== cfg.login.status) fail('Reviewed login status mismatch');
    let token = '';
    const cookies = {};
    if ((cfg.login.mode || 'bearer') === 'bearer') {
      try { token = at(response.json(), cfg.login.token_path); } catch (_) { /* fail below */ }
      if (typeof token !== 'string' || !token) fail('Missing reviewed bearer token');
    } else {
      for (const name of cfg.login.cookie_names) {
        const values = (response.cookies || {})[name];
        if (!values || !values.length || !values[0].value) fail('Missing reviewed authentication cookie');
        cookies[name] = values[0].value;
      }
    }
    counters.login_passes.add(1);
    const user = { token, cookies };
    counters.preflight_read_attempts.add(1);
    const probe = read(user);
    setupResult(probe);
    if (!valid(probe)) fail('Reviewed read content/status mismatch');
    counters.preflight_read_passes.add(1);
    users.push(user);
  }
  return users;
}
export default function (users) {
  if (protocol.mode === 'validation') return;
  phaseStart.add(exec.scenario.startTime / 1000);
  const expectedStatus = readinessOnly ? cfg.readiness.status : cfg.read.status;
  const response = readinessOnly
    ? http.get(cfg.base_url + cfg.readiness.path, {
      timeout: `${protocol.request_seconds}s`, redirects: 0, responseType: 'none',
      headers: cfg.readiness.host ? { Host: `${cfg.readiness.host}:${cfg.port}` } : {},
      tags: { name: 'declared_readiness' },
    })
    : read(users[exec.scenario.iterationInTest % users.length]);
  counters.operation_total.add(1);
  if (readinessOnly ? response.status === expectedStatus : valid(response)) {
    counters.success_total.add(1);
    latency.add(response.timings.duration);
  } else {
    counters.error_total.add(1);
    if (response.error_code === 1050) counters.timeout_total.add(1);
    else if (response.status === 429) counters.http_429.add(1);
    else if (response.status >= 500) counters.http_5xx.add(1);
    else if (response.status === expectedStatus) counters.content_errors.add(1);
    else counters.other_http_errors.add(1);
  }
}
