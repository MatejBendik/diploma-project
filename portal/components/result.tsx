"use client";

import { ArrowLeft, Clock3, GitCommitHorizontal, Plus } from "lucide-react";
import { RunJournal, RunProgress, runPollInterval } from "@/components/run-progress";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Loading, Notice, RunStatus } from "@/components/view-parts";
import { date, number, phaseName, phases, profile, trialName, useRemote, type Result, type RunDetail } from "@/lib/portal";

function Checks({ result }: { result: Result }) {
  const compliance = result.compliance;
  const checkOrder = ["clean_start", "local_configuration", "automatic_data", "readiness_http",
    "readiness_database", "login", "read", "stability", "recovery"];
  return <section className="work-panel">
    <div className="panel-head"><h2>Kritériá a dôkazy</h2></div>
    {compliance.confirmed_percent !== null && <div className="compliance">
      <div><strong>{number(compliance.confirmed_percent)} %</strong><span>Potvrdené splnenie</span></div>
      <div><strong>{number(compliance.verification_percent)} %</strong><span>Pokrytie overením</span></div>
      <div><strong>{number(compliance.confirmed_percent)}–{number(compliance.possible_percent)} %</strong><span>Rozsah po dooverení</span></div>
    </div>}
    <div className="table-scroll"><table className="checks-table">
      <thead><tr><th>Kritérium</th><th>Výsledok</th><th>Zdôvodnenie</th></tr></thead>
      <tbody>{checkOrder.filter((key) => result.criteria[key]).map((key) => {
        const check = result.criteria[key];
        const tone = check.status === "passed" ? "good" : check.status === "failed" ? "bad" : check.status === "invalid" ? "warn" : "neutral";
        return <tr key={key}><td><strong>{check.label}</strong></td>
          <td><Badge className={tone}>{check.status_label}</Badge></td>
          <td>{check.reason}{check.evidence.length > 0 && <small className="evidence">{check.evidence.join(" · ")}</small>}</td>
        </tr>;
      })}</tbody>
    </table></div>
  </section>;
}

const mib = (bytes: number | null | undefined) => number(bytes == null ? null : bytes / 1024 ** 2);
const kib = (bytes: number | null | undefined) => number(bytes == null ? null : bytes / 1024);
const percent = (ratio: number | null | undefined) => ratio == null ? "—" : number(ratio * 100) + " %";

function MetricSummary({ result }: { result: Result }) {
  const recent = result.trials.at(-1);
  if (!recent?.resources.length) return null;
  const services = recent.resources.filter(({ role }) => role !== "generator");
  const max = (values: (number | null | undefined)[]) => {
    const available = values.filter((value): value is number => value != null);
    return available.length ? Math.max(...available) : null;
  };
  const cpu = max(services.map((item) => item.cpu_percent_max));
  const memory = max(services.map((item) => item.working_set_bytes_max));
  const rates = result.trials.flatMap((trial) => trial.phases).filter((phase) => phase.status === "completed");
  const peak = rates.findLast((phase) => phase.requested_rps === max(rates.map((item) => item.requested_rps)));
  return <section className="overview metric-summary" aria-label="Súhrn merania">
    <div><span>Najvyššia záťaž</span><strong>{peak?.requested_rps != null ? number(peak.requested_rps) + " pož./s" : "—"}</strong></div>
    <div><span>p95 pri tejto záťaži</span><strong>{peak?.latency_p95_ms != null ? number(peak.latency_p95_ms) + " ms" : "—"}</strong></div>
    <div><span>Maximum CPU služby</span><strong>{cpu != null ? number(cpu) + " %" : "—"}</strong></div>
    <div><span>Maximum pamäte služby</span><strong>{memory != null ? mib(memory) + " MiB" : "—"}</strong></div>
  </section>;
}

function qualityReason(code: string) {
  const [reason, role] = code.split(":", 2);
  if (reason === "incomplete_telemetry") return "Neúplná telemetria · " + role;
  return ({
    missing_operations_start_or_dropped_iterations: "Chýbajú vykonané požiadavky alebo iterácie",
    generator_cpu_saturated: "Generátor dosiahol limit CPU",
    missing_host_telemetry: "Chýbajú údaje o runneri",
    host_cpu_saturated: "Runner dosiahol vysoké vyťaženie CPU",
  } as Record<string, string>)[reason] ?? "Meranie nespĺňa podmienky platnosti";
}

function Metrics({ result, startup, automatic }: { result: Result; startup: boolean; automatic: boolean }) {
  const trialStatuses: Record<string, string> = { completed: "Dokončený", failed: "Problém projektu", invalid: "Neplatné meranie",
    unsupported: "Nepodporovaný", blocked: "Zablokovaný", interrupted: "Prerušený" };
  const metricStatuses: Record<string, string> = { completed: "Dokončená", failed: "Neúspešná", invalid: "Neplatná", not_verified: "Neoverená" };
  return <section className="work-panel metric-panel">
    <div className="panel-head"><h2>Merania a pokusy</h2></div>
    {result.trials.length === 0 && <p className="p-5">Beh neobsahuje žiadne pokusy.</p>}
    {result.trials.map((trial) => <details key={trial.task + trial.attempt}
      open={trial.phases.length > 0 || trial.resources.length > 0}>
      <summary><strong>{automatic ? "Automatické meranie" : trialName(trial.task, startup)} · pokus {trial.attempt}</strong>
        <span>{trialStatuses[trial.status] ?? trial.status} · {number(trial.elapsed_seconds)} s</span></summary>
      {[trial.build_seconds, trial.startup_seconds, trial.measurement_seconds].some((value) => value != null) &&
        <div className="trial-times">
          {trial.build_seconds != null && <span>Zostavenie <strong>{number(trial.build_seconds)} s</strong></span>}
          {trial.startup_seconds != null && <span>Štart <strong>{number(trial.startup_seconds)} s</strong></span>}
          {trial.measurement_seconds != null && <span>Meranie <strong>{number(trial.measurement_seconds)} s</strong></span>}
        </div>}
      {trial.failure_stage && <p className="px-5">Fáza zlyhania <strong>{phases[trial.failure_stage] ?? trial.failure_stage}</strong></p>}
      {trial.load_target && <p className="trial-times">Záťaž na <code>GET {trial.load_target}</code></p>}
      {trial.load_issue && <p className="trial-times">{trial.load_issue}</p>}
      {trial.phases.length > 0 && <div className="table-scroll"><table>
        <caption>Záťaž a odozva</caption>
        <thead><tr><th>Fáza</th><th>Platnosť</th><th>Trvanie (s)</th><th>Plánované pož./s</th><th>Vykonané pož./s</th>
          <th>Úspechy/s</th><th>Požiadavky</th><th>Úspechy</th><th>Chybovosť</th><th>p50 (ms)</th><th>p95 (ms)</th></tr></thead>
        <tbody>{trial.phases.map((item) => <tr key={item.phase}>
          <td>{phaseName(item.phase)}</td><td>{metricStatuses[item.status] ?? item.status}</td><td>{number(item.duration_seconds)}</td>
          <td>{number(item.requested_rps)}</td><td>{number(item.achieved_rps)}</td><td>{number(item.successful_rps)}</td>
          <td>{number(item.requests)}</td><td>{number(item.successes)}</td><td>{percent(item.error_rate)}</td>
          <td>{number(item.latency_median_ms)}</td><td>{number(item.latency_p95_ms)}</td>
        </tr>)}</tbody>
      </table></div>}
      {trial.phases.some((phase) => phase.quality_reasons?.length) && <ul className="measurement-quality">
        {trial.phases.filter((phase) => phase.quality_reasons?.length).map((phase) =>
          <li key={phase.phase}>{phaseName(phase.phase)} · {phase.quality_reasons?.map(qualityReason).join(", ")}</li>)}
      </ul>}
      {trial.phases.length > 0 && <div className="table-scroll"><table>
        <caption>Chyby a HTTP prenos</caption>
        <thead><tr><th>Fáza</th><th>Celkom</th><th>HTTP 429</th><th>HTTP 5xx</th><th>Obsahové chyby</th><th>Iné HTTP chyby</th>
          <th>Timeouty</th><th>Nespustené iterácie</th><th>Prijaté (KiB)</th><th>Odoslané (KiB)</th></tr></thead>
        <tbody>{trial.phases.map((item) => <tr key={item.phase}>
          <td>{phaseName(item.phase)}</td><td>{number(item.errors)}</td>
          <td>{number(item.http_429)}</td><td>{number(item.http_5xx)}</td><td>{number(item.content_errors)}</td>
          <td>{number(item.other_http_errors)}</td><td>{number(item.timeouts)}</td><td>{number(item.dropped_iterations)}</td>
          <td>{kib(item.http_received_bytes)}</td><td>{kib(item.http_sent_bytes)}</td>
        </tr>)}</tbody>
      </table></div>}
      {trial.resources.length > 0 && <div className="table-scroll"><table className="resource-table">
        <caption>CPU, pamäť a sieť podľa služby</caption>
        <thead><tr><th>Fáza</th><th>Rola</th><th>Priemerné CPU (%)</th><th>Maximum CPU (%)</th><th>CPU čas (s)</th>
          <th>Priemerná pamäť (MiB)</th><th>Maximum pamäte (MiB)</th><th>Prijaté (KiB)</th><th>Odoslané (KiB)</th>
          <th>Vzorky</th><th>Chyby telemetrie</th></tr></thead>
        <tbody>{trial.resources.map((item) => <tr key={item.phase + ":" + item.role}>
          <td>{phaseName(item.phase)}</td><td>{item.role}</td><td>{number(item.cpu_percent_mean)}</td>
          <td>{number(item.cpu_percent_max)}</td><td>{number(item.cpu_seconds_delta)}</td>
          <td>{mib(item.working_set_bytes_mean)}</td><td>{mib(item.working_set_bytes_max)}</td>
          <td>{kib(item.rx_bytes_delta)}</td><td>{kib(item.tx_bytes_delta)}</td>
          <td>{number(item.sample_count)}</td><td>{number(item.telemetry_errors)}</td>
        </tr>)}</tbody>
      </table></div>}
    </details>)}
  </section>;
}

const processing = ({ state }: RunDetail) => state === "queued" || state === "running";

export function AnalysisDetail({ id }: { id: string }) {
  const { data, error, retry } = useRemote<RunDetail>("/runs/" + id, runPollInterval, processing);
  if (!data) return error ? <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice> : <Loading />;
  const result = data.result;
  const startup = data.profile === "startup";
  const automatic = data.profile === "automatic";
  const student = data.viewer === "student";
  const projectLink = student ? "#/me" : data.gitlab_id ? `#/course/projects/${data.gitlab_id}` : `#/projects/${data.project_id}`;
  return <>
    <a className="back-link" href={projectLink}><ArrowLeft size={16} /> {student ? "Môj profil" : "História projektu"}</a>
    <div className="page-heading">
      <div><h1>{data.project.student_name}</h1><p>{profile(data.profile)} · {data.project.path}</p></div>
      {!student && <Button asChild variant="outline"><a href={data.gitlab_id ? projectLink : "#/new/" + data.project_id}><Plus />Pripraviť nový beh</a></Button>}
    </div>
    {error && <Notice>{error}</Notice>}
    <section className="work-panel run-overview">
      <div className="panel-head"><h2>{student ? "Výsledok analýzy" : "Priebeh analýzy"}</h2><RunStatus run={data} /></div>
      <div className="run-meta">
        <div><span><GitCommitHorizontal size={16} /> Commit</span><code className="break-anywhere">{data.commit}</code></div>
        <div><span><Clock3 size={16} /> Zaradené</span><strong>{date(data.created_at)}</strong></div>
        <div><span>Začiatok</span><strong>{date(data.started_at)}</strong></div>
        <div><span>Koniec</span><strong>{date(data.finished_at)}</strong></div>
        {data.preparation_minutes !== null && <div><span>Príprava adaptéra</span><strong>{number(data.preparation_minutes)} min</strong></div>}
        {result && <div><span>Čas spracovania</span><strong>{number(result.processing_seconds)} s</strong></div>}
      </div>
      {data.progress && <RunProgress run={data} progress={data.progress} />}
      {data.error && <div className="px-5 pb-5"><Notice>{data.error}</Notice></div>}
    </section>
    {result && <>
      {startup ? <div className="phase-strip">
        Docker overenie sleduje zostavenie, štart služieb a dostupný healthcheck.
      </div> : result.quick && <div className="phase-strip">Skrátený technický beh na vzorovom projekte.</div>}
      <MetricSummary result={result} />
      <Metrics result={result} startup={startup} automatic={automatic} />
      <Checks result={result} />
      <section className="work-panel audit-panel"><details>
        <summary>Meracie prostredie</summary>
        <dl>
          <div><dt>Verzia analyzátora</dt><dd><code>{result.analyzer_version}</code></dd></div>
          <div><dt>Fingerprint protokolu a vstupov</dt><dd><code>{result.fingerprint}</code></dd></div>
          {Object.entries(result.environment).filter(([, value]) => value !== null).map(([key, value]) => <div key={key}>
            <dt>{({ python: "Python", platform: "Platforma", architecture: "Architektúra", docker_version: "Docker",
              compose_version: "Compose", cgroup_version: "Cgroup", docker_cpus: "CPU",
              docker_memory_bytes: "Pamäť Dockeru (GiB)" } as Record<string, string>)[key] ?? key}</dt>
            <dd>{key === "docker_memory_bytes" ? number(Number(value) / 1024 ** 3) : String(value)}</dd>
          </div>)}
        </dl>
      </details></section>
    </>}
    {!student && <RunJournal key={data.id} runId={data.id} startedAt={data.started_at} startup={startup || automatic} />}
  </>;
}
