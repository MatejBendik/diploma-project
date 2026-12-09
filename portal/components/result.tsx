"use client";

import { ChevronDown, Plus } from "lucide-react";
import { CancelAnalysis, canCancelAnalysis } from "@/components/cancel-analysis";
import { RunJournal, RunProgress, runPollInterval } from "@/components/run-progress";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Item, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { BackLink, Loading, MetricStrip, Notice, PageHeading, RetryNotice, RunStatus, StatusBadge } from "@/components/view-parts";
import { date, number, phaseName, phases, profile, trialName, useRemote, type Criterion, type Result, type RunDetail } from "@/lib/portal";

function CheckStatus({ check }: { check: Criterion }) {
  const tone = check.status === "passed" ? "good" : check.status === "failed" ? "bad" : check.status === "invalid" ? "warn" : "neutral";
  return <StatusBadge tone={tone}>{check.status_label}</StatusBadge>;
}

function Checks({ result }: { result: Result }) {
  const compliance = result.compliance;
  const checkOrder = ["clean_start", "local_configuration", "automatic_data", "readiness_http",
    "readiness_database", "login", "read", "stability", "recovery"];
  const checks = checkOrder.filter((key) => result.criteria[key]).map((key) => ({ key, ...result.criteria[key] }));
  return <Card className="gap-0 py-0">
    <CardHeader className="border-b px-4 py-4 sm:px-5"><CardTitle><h2>Kritériá a dôkazy</h2></CardTitle></CardHeader>
    {compliance.confirmed_percent !== null && <div className="grid gap-x-5 gap-y-2 border-b bg-muted/40 px-4 py-3 text-xs text-muted-foreground sm:grid-cols-3 sm:px-5 [&_strong]:mr-1.5 [&_strong]:text-sm [&_strong]:font-semibold [&_strong]:text-foreground">
      <div><strong>{number(compliance.confirmed_percent)} %</strong><span>Potvrdené splnenie</span></div>
      <div><strong>{number(compliance.verification_percent)} %</strong><span>Pokrytie overením</span></div>
      <div><strong>{number(compliance.confirmed_percent)}–{number(compliance.possible_percent)} %</strong><span>Rozsah po dooverení</span></div>
    </div>}
    <ItemGroup className="divide-y divide-border md:hidden">
      {checks.map((check) => <Item key={check.key} role="listitem" className="rounded-none border-none px-4 py-3">
        <ItemContent className="min-w-0 gap-2">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <ItemTitle className="font-medium">{check.label}</ItemTitle><CheckStatus check={check} />
          </div>
          <ItemDescription className="line-clamp-none text-sm text-pretty">{check.reason}</ItemDescription>
          {check.evidence.length > 0 && <small className="text-xs text-muted-foreground">{check.evidence.join(" · ")}</small>}
        </ItemContent>
      </Item>)}
    </ItemGroup>
    <div className="hidden md:block [&_td]:whitespace-normal"><Table>
      <TableHeader className="bg-muted/55"><TableRow><TableHead className="pl-5">Kritérium</TableHead><TableHead>Výsledok</TableHead><TableHead>Zdôvodnenie</TableHead></TableRow></TableHeader>
      <TableBody>{checks.map((check) => <TableRow key={check.key}>
        <TableCell className="min-w-36 py-3 pl-5"><strong className="font-medium">{check.label}</strong></TableCell>
        <TableCell><CheckStatus check={check} /></TableCell>
        <TableCell className="min-w-52 pr-5 text-sm">{check.reason}{check.evidence.length > 0 && <small className="mt-1 block text-xs text-muted-foreground">{check.evidence.join(" · ")}</small>}</TableCell>
      </TableRow>)}</TableBody>
    </Table></div>
  </Card>;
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
  return <MetricStrip label="Súhrn merania" items={[
    ["Najvyššia záťaž", peak?.requested_rps != null ? number(peak.requested_rps) + " pož./s" : "—"],
    ["p95 pri tejto záťaži", peak?.latency_p95_ms != null ? number(peak.latency_p95_ms) + " ms" : "—"],
    ["Maximum CPU služby", cpu != null ? number(cpu) + " %" : "—"],
    ["Maximum pamäte služby", memory != null ? mib(memory) + " MiB" : "—"],
  ]} />;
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
  return <Card className="gap-0 py-0">
    <CardHeader className="border-b px-4 py-4 sm:px-5"><CardTitle><h2>Merania a pokusy</h2></CardTitle></CardHeader>
    {result.trials.length === 0 && <p className="p-5">Beh neobsahuje žiadne pokusy.</p>}
    {result.trials.map((trial) => <Collapsible key={trial.task + trial.attempt} className="border-b last:border-b-0"
      defaultOpen={trial.phases.length > 0 || trial.resources.length > 0}>
      <CollapsibleTrigger asChild><Button variant="ghost" className="group h-auto min-h-12 w-full justify-start gap-2 rounded-none px-4 py-2 whitespace-normal sm:px-5">
        <ChevronDown className="transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />
        <span className="text-left">{automatic ? "Automatické meranie" : trialName(trial.task, startup)} · pokus {trial.attempt}</span>
        <span className="ml-auto text-right text-xs font-normal text-muted-foreground">{trialStatuses[trial.status] ?? trial.status} · {number(trial.elapsed_seconds)} s</span>
      </Button></CollapsibleTrigger>
      <CollapsibleContent className="space-y-4 pb-4">
      {[trial.build_seconds, trial.startup_seconds, trial.measurement_seconds].some((value) => value != null) &&
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 text-xs text-muted-foreground sm:px-5 [&_strong]:ml-1 [&_strong]:text-foreground">
          {trial.build_seconds != null && <span>Zostavenie <strong>{number(trial.build_seconds)} s</strong></span>}
          {trial.startup_seconds != null && <span>Štart <strong>{number(trial.startup_seconds)} s</strong></span>}
          {trial.measurement_seconds != null && <span>Meranie <strong>{number(trial.measurement_seconds)} s</strong></span>}
        </div>}
      {trial.failure_stage && <p className="px-5">Fáza zlyhania <strong>{phases[trial.failure_stage] ?? trial.failure_stage}</strong></p>}
      {trial.load_target && <p className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 text-xs text-muted-foreground sm:px-5 [&_strong]:ml-1 [&_strong]:text-foreground">Záťaž na <code>GET {trial.load_target}</code></p>}
      {trial.load_issue && <p className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 text-xs text-muted-foreground sm:px-5 [&_strong]:ml-1 [&_strong]:text-foreground">{trial.load_issue}</p>}
      {trial.phases.length > 0 && <div className="border-t [&_th:first-child]:pl-4 [&_td:first-child]:pl-4 [&_th:last-child]:pr-4 [&_td:last-child]:pr-4 sm:[&_th:first-child]:pl-5 sm:[&_td:first-child]:pl-5"><Table scrollLabel="Záťaž a odozva">
        <TableCaption className="caption-top border-b px-4 py-2 text-left font-medium text-foreground sm:px-5">Záťaž a odozva</TableCaption>
        <TableHeader className="bg-muted/55"><TableRow><TableHead>Fáza</TableHead><TableHead>Platnosť</TableHead><TableHead>Trvanie (s)</TableHead><TableHead>Plánované pož./s</TableHead><TableHead>Vykonané pož./s</TableHead>
          <TableHead>Úspechy/s</TableHead><TableHead>Požiadavky</TableHead><TableHead>Úspechy</TableHead><TableHead>Chybovosť</TableHead><TableHead>p50 (ms)</TableHead><TableHead>p95 (ms)</TableHead></TableRow></TableHeader>
        <TableBody>{trial.phases.map((item) => <TableRow key={item.phase}>
          <TableCell>{phaseName(item.phase)}</TableCell><TableCell>{metricStatuses[item.status] ?? item.status}</TableCell><TableCell>{number(item.duration_seconds)}</TableCell>
          <TableCell>{number(item.requested_rps)}</TableCell><TableCell>{number(item.achieved_rps)}</TableCell><TableCell>{number(item.successful_rps)}</TableCell>
          <TableCell>{number(item.requests)}</TableCell><TableCell>{number(item.successes)}</TableCell><TableCell>{percent(item.error_rate)}</TableCell>
          <TableCell>{number(item.latency_median_ms)}</TableCell><TableCell>{number(item.latency_p95_ms)}</TableCell>
        </TableRow>)}</TableBody>
      </Table></div>}
      {trial.phases.some((phase) => phase.quality_reasons?.length) && <ul className="list-disc space-y-1 px-8 text-sm text-muted-foreground">
        {trial.phases.filter((phase) => phase.quality_reasons?.length).map((phase) =>
          <li key={phase.phase}>{phaseName(phase.phase)} · {phase.quality_reasons?.map(qualityReason).join(", ")}</li>)}
      </ul>}
      {trial.phases.length > 0 && <div className="border-t [&_th:first-child]:pl-4 [&_td:first-child]:pl-4 [&_th:last-child]:pr-4 [&_td:last-child]:pr-4 sm:[&_th:first-child]:pl-5 sm:[&_td:first-child]:pl-5"><Table scrollLabel="Chyby a HTTP prenos">
        <TableCaption className="caption-top border-b px-4 py-2 text-left font-medium text-foreground sm:px-5">Chyby a HTTP prenos</TableCaption>
        <TableHeader className="bg-muted/55"><TableRow><TableHead>Fáza</TableHead><TableHead>Celkom</TableHead><TableHead>HTTP 429</TableHead><TableHead>HTTP 5xx</TableHead><TableHead>Obsahové chyby</TableHead><TableHead>Iné HTTP chyby</TableHead>
          <TableHead>Timeouty</TableHead><TableHead>Nespustené iterácie</TableHead><TableHead>Prijaté (KiB)</TableHead><TableHead>Odoslané (KiB)</TableHead></TableRow></TableHeader>
        <TableBody>{trial.phases.map((item) => <TableRow key={item.phase}>
          <TableCell>{phaseName(item.phase)}</TableCell><TableCell>{number(item.errors)}</TableCell>
          <TableCell>{number(item.http_429)}</TableCell><TableCell>{number(item.http_5xx)}</TableCell><TableCell>{number(item.content_errors)}</TableCell>
          <TableCell>{number(item.other_http_errors)}</TableCell><TableCell>{number(item.timeouts)}</TableCell><TableCell>{number(item.dropped_iterations)}</TableCell>
          <TableCell>{kib(item.http_received_bytes)}</TableCell><TableCell>{kib(item.http_sent_bytes)}</TableCell>
        </TableRow>)}</TableBody>
      </Table></div>}
      {trial.resources.length > 0 && <div className="border-t [&_th:first-child]:pl-4 [&_td:first-child]:pl-4 [&_th:last-child]:pr-4 [&_td:last-child]:pr-4 sm:[&_th:first-child]:pl-5 sm:[&_td:first-child]:pl-5"><Table scrollLabel="CPU, pamäť a sieť podľa služby">
        <TableCaption className="caption-top border-b px-4 py-2 text-left font-medium text-foreground sm:px-5">CPU, pamäť a sieť podľa služby</TableCaption>
        <TableHeader className="bg-muted/55"><TableRow><TableHead>Fáza</TableHead><TableHead>Rola</TableHead><TableHead>Priemerné CPU (%)</TableHead><TableHead>Maximum CPU (%)</TableHead><TableHead>CPU čas (s)</TableHead>
          <TableHead>Priemerná pamäť (MiB)</TableHead><TableHead>Maximum pamäte (MiB)</TableHead><TableHead>Prijaté (KiB)</TableHead><TableHead>Odoslané (KiB)</TableHead>
          <TableHead>Vzorky</TableHead><TableHead>Chyby telemetrie</TableHead></TableRow></TableHeader>
        <TableBody>{trial.resources.map((item) => <TableRow key={item.phase + ":" + item.role}>
          <TableCell>{phaseName(item.phase)}</TableCell><TableCell>{item.role}</TableCell><TableCell>{number(item.cpu_percent_mean)}</TableCell>
          <TableCell>{number(item.cpu_percent_max)}</TableCell><TableCell>{number(item.cpu_seconds_delta)}</TableCell>
          <TableCell>{mib(item.working_set_bytes_mean)}</TableCell><TableCell>{mib(item.working_set_bytes_max)}</TableCell>
          <TableCell>{kib(item.rx_bytes_delta)}</TableCell><TableCell>{kib(item.tx_bytes_delta)}</TableCell>
          <TableCell>{number(item.sample_count)}</TableCell><TableCell>{number(item.telemetry_errors)}</TableCell>
        </TableRow>)}</TableBody>
      </Table></div>}
    </CollapsibleContent></Collapsible>)}
  </Card>;
}

const processing = ({ state }: RunDetail) => canCancelAnalysis(state) || state === "cancelling";

export function AnalysisDetail({ id }: { id: string }) {
  const { data, error, retry } = useRemote<RunDetail>("/runs/" + id, runPollInterval, processing);
  if (!data) return error ? <RetryNotice error={error} retry={retry} /> : <Loading />;
  const result = data.result;
  const startup = data.profile === "startup";
  const automatic = data.profile === "automatic";
  const student = data.viewer === "student";
  const projectLink = student ? "#/me" : data.gitlab_id ? `#/course/projects/${data.gitlab_id}` : `#/projects/${data.project_id}`;
  return <>
    <BackLink href={projectLink}>{student ? "Môj profil" : "História projektu"}</BackLink>
    <PageHeading title={data.project.student_name} description={profile(data.profile) + " · " + data.project.path}>
      {!student && (canCancelAnalysis(data.state)
        ? <CancelAnalysis endpoint={`/runs/${id}`} onCancelled={retry} />
        : data.state !== "cancelling" && <Button asChild variant="outline"><a href={data.gitlab_id ? projectLink : "#/new/" + data.project_id}><Plus aria-hidden="true" />Pripraviť nový beh</a></Button>)}
    </PageHeading>
    {error && <RetryNotice error={error} retry={retry} />}
    <Card className="gap-4 py-0">
      <CardHeader className="flex items-center justify-between gap-3 border-b px-4 py-4 sm:px-5">
        <CardTitle><h2>{data.state === "finished" || student ? "Výsledok analýzy" : "Priebeh analýzy"}</h2></CardTitle>
        <RunStatus run={data} />
      </CardHeader>
      <CardContent className="space-y-4 px-4 pb-4 sm:px-5 sm:pb-5">
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4 [&_dt]:text-xs [&_dt]:text-muted-foreground [&_dd]:mt-1 [&_dd]:font-medium">
          <div className="col-span-full min-w-0"><dt>Commit</dt><dd><code className="commit-hash wrap-anywhere">{data.commit}</code></dd></div>
          <div><dt>Zaradené</dt><dd>{date(data.created_at)}</dd></div>
          <div><dt>Začiatok</dt><dd>{date(data.started_at)}</dd></div>
          <div><dt>Koniec</dt><dd>{date(data.finished_at)}</dd></div>
          {data.preparation_minutes !== null && <div><dt>Príprava adaptéra</dt><dd>{number(data.preparation_minutes)} min</dd></div>}
          {result && <div><dt>Čas spracovania</dt><dd>{number(result.processing_seconds)} s</dd></div>}
        </dl>
        {data.progress && !result && <RunProgress run={data} progress={data.progress} />}
        {data.state === "cancelling" && <Notice error={false}>Runner zastavuje analýzu a upratuje jej prostredie.</Notice>}
        {data.error && <Notice>{data.error}</Notice>}
      </CardContent>
    </Card>
    {result && <>
      {startup ? <Notice error={false}>Docker overenie sleduje zostavenie, štart služieb a dostupný healthcheck.</Notice>
        : result.quick && <Notice error={false}>Skrátený technický beh na vzorovom projekte.</Notice>}
      <MetricSummary result={result} />
      <Checks result={result} />
      <Metrics result={result} startup={startup} automatic={automatic} />
      <Card className="gap-0 py-0">
        <Collapsible>
          <CollapsibleTrigger asChild><Button variant="ghost" className="group h-12 w-full justify-start gap-2 rounded-xl px-4 sm:px-5">
            <ChevronDown className="transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />Meracie prostredie
          </Button></CollapsibleTrigger>
          <CollapsibleContent>
            <dl className="grid gap-3 px-4 pb-4 text-sm sm:grid-cols-2 sm:px-5 [&_dt]:text-xs [&_dt]:text-muted-foreground [&_dd]:mt-1">
              <div><dt>Verzia analyzátora</dt><dd><code className="wrap-anywhere">{result.analyzer_version}</code></dd></div>
              <div><dt>Fingerprint protokolu a vstupov</dt><dd><code className="wrap-anywhere">{result.fingerprint}</code></dd></div>
              {Object.entries(result.environment).filter(([, value]) => value !== null).map(([key, value]) => <div key={key}>
                <dt>{({ python: "Python", platform: "Platforma", architecture: "Architektúra", docker_version: "Docker",
                  compose_version: "Compose", cgroup_version: "Cgroup", docker_cpus: "CPU",
                  docker_memory_bytes: "Pamäť Dockeru (GiB)" } as Record<string, string>)[key] ?? key}</dt>
                <dd>{key === "docker_memory_bytes" ? number(Number(value) / 1024 ** 3) : String(value)}</dd>
              </div>)}
            </dl>
          </CollapsibleContent>
        </Collapsible>
      </Card>
    </>}
    {!student && <RunJournal key={data.id} runId={data.id} startedAt={data.started_at} startup={startup || automatic} />}
  </>;
}
