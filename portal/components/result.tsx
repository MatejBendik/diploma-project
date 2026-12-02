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

function Metrics({ result, startup }: { result: Result; startup: boolean }) {
  const trialStatuses: Record<string, string> = { completed: "Dokončený", failed: "Problém projektu", invalid: "Neplatné meranie",
    unsupported: "Nepodporovaný", blocked: "Zablokovaný", interrupted: "Prerušený" };
  const metricStatuses: Record<string, string> = { completed: "Dokončená", failed: "Neúspešná", invalid: "Neplatná", not_verified: "Neoverená" };
  return <section className="work-panel metric-panel">
    <div className="panel-head"><h2>Merania a pokusy</h2></div>
    {result.trials.length === 0 && <p className="p-5">Beh neobsahuje žiadne pokusy.</p>}
    {result.trials.map((trial) => <details key={trial.task + trial.attempt} open={trial.phases.length > 0}>
      <summary><strong>{trialName(trial.task, startup)} · pokus {trial.attempt}</strong>
        <span>{trialStatuses[trial.status] ?? trial.status} · {number(trial.elapsed_seconds)} s</span></summary>
      {[trial.build_seconds, trial.startup_seconds, trial.measurement_seconds].some((value) => value != null) &&
        <div className="trial-times">
          {trial.build_seconds != null && <span>Zostavenie <strong>{number(trial.build_seconds)} s</strong></span>}
          {trial.startup_seconds != null && <span>Štart <strong>{number(trial.startup_seconds)} s</strong></span>}
          {trial.measurement_seconds != null && <span>Meranie <strong>{number(trial.measurement_seconds)} s</strong></span>}
        </div>}
      {trial.failure_stage && <p className="px-5">Fáza zlyhania <strong>{phases[trial.failure_stage] ?? trial.failure_stage}</strong></p>}
      {trial.phases.length > 0 && <div className="table-scroll"><table>
        <thead><tr><th>Fáza</th><th>Platnosť</th><th>Úspechy/s</th><th>p95 (ms)</th><th>HTTP 429</th><th>HTTP 5xx</th><th>Obsahové chyby</th><th>Iné HTTP chyby</th><th>Timeouty</th></tr></thead>
        <tbody>{trial.phases.map((item) => <tr key={item.phase}>
          <td>{phaseName(item.phase)}</td><td>{metricStatuses[item.status] ?? item.status}</td><td>{number(item.successful_rps)}</td><td>{number(item.latency_p95_ms)}</td>
          <td>{number(item.http_429)}</td><td>{number(item.http_5xx)}</td><td>{number(item.content_errors)}</td>
          <td>{number(item.other_http_errors)}</td><td>{number(item.timeouts)}</td>
        </tr>)}</tbody>
      </table></div>}
      {trial.resources.length > 0 && <div className="table-scroll"><table className="resource-table">
        <thead><tr><th>Fáza</th><th>Rola</th><th>Priemerné CPU (%)</th><th>Priemerná pamäť (MiB)</th><th>Maximum pamäte (MiB)</th></tr></thead>
        <tbody>{trial.resources.map((item) => <tr key={item.phase + ":" + item.role}>
          <td>{phaseName(item.phase)}</td><td>{item.role}</td><td>{number(item.cpu_percent_mean)}</td>
          <td>{number(item.working_set_bytes_mean == null ? null : item.working_set_bytes_mean / 1024 ** 2)}</td>
          <td>{number(item.working_set_bytes_max == null ? null : item.working_set_bytes_max / 1024 ** 2)}</td>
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
  return <>
    <a className="back-link" href={"#/projects/" + data.project_id}><ArrowLeft size={16} /> História projektu</a>
    <div className="page-heading">
      <div><h1>{profile(data.profile)}</h1><p>{data.project.student_name} · {data.project.path}</p></div>
      <Button asChild variant="outline"><a href={"#/new/" + data.project_id}><Plus />Pripraviť nový beh</a></Button>
    </div>
    {error && <Notice>{error}</Notice>}
    <section className="work-panel run-overview">
      <div className="panel-head"><h2>Priebeh analýzy</h2><RunStatus run={data} /></div>
      <div className="run-meta">
        <div><span><GitCommitHorizontal size={16} /> Commit</span><code className="break-anywhere">{data.commit}</code></div>
        <div><span><Clock3 size={16} /> Zaradené</span><strong>{date(data.created_at)}</strong></div>
        <div><span>Začiatok</span><strong>{date(data.started_at)}</strong></div>
        <div><span>Koniec</span><strong>{date(data.finished_at)}</strong></div>
        {data.preparation_minutes !== null && <div><span>Príprava adaptéra</span><strong>{number(data.preparation_minutes)} min</strong></div>}
        {result && <div><span>Čas spracovania</span><strong>{number(result.processing_seconds)} s</strong></div>}
      </div>
      <RunProgress run={data} />
      {data.error && <div className="px-5 pb-5"><Notice>{data.error}</Notice></div>}
    </section>
    <RunJournal key={data.id} runId={data.id} startedAt={data.started_at} startup={startup} />
    {result && <>
      {startup ? <div className="phase-strip">
        Docker overenie sleduje zostavenie, štart služieb a dostupný healthcheck.
      </div> : result.quick && <div className="phase-strip">Skrátený technický beh na vzorovom projekte.</div>}
      <Checks result={result} />
      <Metrics result={result} startup={startup} />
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
  </>;
}
