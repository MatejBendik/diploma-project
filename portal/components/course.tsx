"use client";

import { useState } from "react";
import Image from "next/image";
import { ArrowRight, ArrowUpRight, CalendarDays, Clock3, Download, ExternalLink, FolderGit2, GitBranch, GitCommitHorizontal, Play, RefreshCw, Search, UserRound } from "lucide-react";
import { CancelAnalysis, canCancelAnalysis } from "@/components/cancel-analysis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Item, ItemActions, ItemContent, ItemGroup, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { BackLink, EmptyState, go, Loading, Notice, PageHeading, RetryNotice, RunHistory, RunStatus, SearchField, StatusBadge } from "@/components/view-parts";
import {
  api, ApiError, date, downloadCsv, duration, message, phases, relativeDate, useRemote, useRunClock,
  type AnalysisActivity, type ArtifactHistory, type CommitSnapshot, type CourseGroup, type GroupAdmission, type GroupProgress, type GroupRosterData,
  type MainCommit, type RosterProject, type RunSummary,
} from "@/lib/portal";

function searchText(value: string) {
  return value.toLocaleLowerCase("sk").normalize("NFD").replace(/\p{Diacritic}/gu, "");
}

function GitLabLink({ href }: { href: string }) {
  return <Button asChild className="bg-[#c44917] px-1.5 text-white hover:bg-[#aa3810]">
    <a href={href} target="_blank" rel="noreferrer">
      <span className="grid size-6 shrink-0 place-items-center rounded-sm bg-[#fff7f2]">
        <Image src="/gitlab-tanuki.svg" width={16} height={15} alt="" />
      </span>
      Otvoriť v GitLabe
      <span className="grid size-6 shrink-0 place-items-center"><ExternalLink className="size-4" aria-hidden="true" /></span>
    </a>
  </Button>;
}

export function CourseOverview() {
  const { data, error, retry } = useRemote<{ groups: CourseGroup[] }>("/course");
  const [query, setQuery] = useState("");
  if (error) return <RetryNotice error={error} retry={retry} />;
  if (!data) return <Loading />;
  if (!data.groups.length) return <StudentProfile />;
  const groups = data.groups.filter(({ name }) => searchText(name).includes(searchText(query.trim())));
  return <>
    <PageHeading title="Cvičebné skupiny PSI" description="Akademický rok 2026/2027">
      <SearchField className="w-full sm:w-64" aria-label="Vyhľadať skupinu" placeholder="Vyhľadať skupinu" value={query} onChange={(event) => setQuery(event.target.value)} />
    </PageHeading>
    <Card className="gap-0 py-0">
      <CardHeader className="flex items-center justify-between gap-3 border-b px-4 py-4 sm:px-5">
        <CardTitle><h2>Dostupné skupiny</h2></CardTitle>
        <span className="text-sm text-muted-foreground tabular-nums">{groups.length} / {data.groups.length}</span>
      </CardHeader>
      {groups.length ? <ItemGroup className="divide-y divide-border">
        {groups.map((group) => <div key={group.id} role="listitem">
          <Item asChild className="min-h-14 flex-nowrap gap-3 rounded-none border-none px-4 py-2.5 hover:bg-accent/70 focus-visible:ring-inset sm:px-5">
            <a href={`#/course/groups/${group.id}`}>
              <ItemMedia variant="icon" className="rounded-md border-none bg-accent text-primary">
                <CalendarDays aria-hidden="true" />
              </ItemMedia>
              <ItemContent className="min-w-0"><ItemTitle className="font-medium">{group.name}</ItemTitle></ItemContent>
              <ItemActions className="ml-auto"><ArrowRight className="size-4 text-muted-foreground" aria-hidden="true" /></ItemActions>
            </a>
          </Item>
        </div>)}
      </ItemGroup> : <EmptyState icon={<Search aria-hidden="true" />} title="Žiadna zodpovedajúca skupina" description="Skús vyhľadať deň, čas alebo meno učiteľa." />}
    </Card>
  </>;
}

function RosterCommit({ snapshot, loading }: { snapshot?: CommitSnapshot; loading: boolean }) {
  if (snapshot?.main) {
    const commit = snapshot.main;
    return <a className="ui-link inline-flex whitespace-nowrap" href={commit.web_url} target="_blank" rel="noreferrer" title={commit.title}>
      <time dateTime={commit.date} title={date(commit.date)}>{relativeDate(commit.date)}</time>
    </a>;
  }
  if (loading) return <Skeleton className="h-3 w-16" aria-label="Načítava sa posledný commit" />;
  return <span className="text-muted-foreground">{snapshot?.state === "no_main" ? "Vetva main chýba" : "Commit nedostupný"}</span>;
}

function RosterResult({ result, studentName }: { result: RunSummary; studentName: string }) {
  const link = <a className="ui-link inline-flex" href={`#/runs/${result.id}`} aria-label={`Posledný výsledok: ${studentName}`}>
    <RunStatus run={result} />
  </a>;
  const hint = result.outcome === "failed"
    ? "Pri zostavení, spustení alebo overovaní projektu nastal problém. V detaile nájdeš fázu a dôvod zlyhania."
    : result.profile === "automatic" && result.outcome === "prepared"
      ? "Meranie sa dokončilo. V detaile nájdeš výsledky kontrol aj to, ktoré kritériá sa nepodarilo overiť."
      : null;
  return hint ? <Tooltip>
    <TooltipTrigger asChild>{link}</TooltipTrigger>
    <TooltipContent className="max-w-72" sideOffset={6}>{hint}</TooltipContent>
  </Tooltip> : link;
}

function RosterAnalysis({ project, retry }: { project: RosterProject; retry: () => void }) {
  const { activity, latest_result: result } = project;
  if (!activity && !result) return project.history_pending
    ? <StatusBadge tone="warn">História čaká na preverenie</StatusBadge>
    : <RunStatus run={null} />;
  const activityLink = activity && (activity.run_id ? `#/runs/${activity.run_id}` : `#/prepare/${activity.id}`);
  return <div className="space-y-2">
    {activity && <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {activity.issue || activity.state === "ready" ? <Tooltip>
          <TooltipTrigger asChild>
            <a className="ui-link inline-flex" href={activityLink || undefined} aria-label={`Vyžaduje prípravu: ${project.student_name}`}>
              <StatusBadge tone="warn">Vyžaduje prípravu</StatusBadge>
            </a>
          </TooltipTrigger>
          <TooltipContent className="max-w-72" sideOffset={6}>
            {activity.issue ?? "Automatická analýza potrebuje úpravu konfigurácie projektu. Otvor detail a pozri si konkrétny dôvod."}
          </TooltipContent>
        </Tooltip> : <a className="ui-link inline-flex" href={activityLink || undefined} aria-label={`Priebeh analýzy: ${project.student_name}`}>
          <RunStatus run={{ id: activity.id, profile: "automatic", state: activity.state, outcome: null }} />
        </a>}
        {canCancelAnalysis(activity.state) && <CancelAnalysis compact endpoint={`/preparations/${activity.id}`} onCancelled={retry} />}
      </div>
      {activity.state === "running" && <div className="max-w-40 space-y-1">
        <Progress className="h-1.5" value={activity.percent ?? 0} aria-label={`Priebeh analýzy: ${project.student_name}`} />
        <span className="block whitespace-normal text-xs text-muted-foreground tabular-nums">
          {activity.percent ?? 0} %{activity.phase && phases[activity.phase] ? ` · ${phases[activity.phase]}` : ""}
        </span>
      </div>}
    </div>}
    {result && <RosterResult result={result} studentName={project.student_name} />}
  </div>;
}

function GroupAnalysisStatus({ batch }: { batch: GroupProgress }) {
  const now = useRunClock(batch.observed_at, true);
  const cancelling = batch.state === "cancelling";
  const label = cancelling ? "Ruší sa analýza skupiny" : "Analýza prebieha";
  return <Card className="gap-3 px-4 py-4 sm:px-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="flex items-center gap-2 text-sm font-semibold" role="status">
        <Clock3 className="size-4 text-primary" aria-hidden="true" />{label}
      </h2>
      <StatusBadge tone={cancelling ? "warn" : "active"}>
        {batch.total === null ? `${batch.remaining} aktívnych úloh` : `${batch.total - batch.remaining} / ${batch.total} spracovaných`}
      </StatusBadge>
    </div>
    <dl className="flex flex-wrap gap-x-8 gap-y-2 text-sm tabular-nums">
      <div>
        <dt className="text-xs text-muted-foreground">Uplynutý čas</dt>
        <dd className="font-medium">{duration(now - Date.parse(batch.started_at))}</dd>
      </div>
      <div>
        <dt className="text-xs text-muted-foreground">Predpokladaný koniec</dt>
        <dd className="font-medium">{cancelling ? "Po uprataní prostredia" : batch.eta
          ? <time dateTime={batch.eta}>{date(batch.eta)}</time> : "Zatiaľ nedostupný"}</dd>
      </div>
    </dl>
  </Card>;
}

function GroupSummary({ projects }: { projects: RosterProject[] }) {
  const total = projects.length;
  const results = projects.flatMap(({ latest_result }) => latest_result ? [latest_result] : []);
  const measured = results.filter(({ profile, outcome }) =>
    outcome === "completed" || (profile === "automatic" && outcome === "prepared")
  ).length;
  const percent = total ? Math.round(100 * measured / total) : 0;

  const hasPartial = results.some(({ outcome, profile }) => outcome === "prepared" && profile !== "automatic");
  const stats = [
    { label: "Študenti", count: total },
    { label: "Zmerané projekty", count: measured, percent },
    { label: hasPartial ? "Ostatné výsledky" : "Neúspešné analýzy", count: results.length - measured },
    { label: "Bez výsledku", count: total - results.length },
  ];

  return <CardContent className="px-4 py-5 sm:px-5">
    <dl className="grid grid-cols-2 gap-5 md:grid-cols-4">
      {stats.map(({ label, count, percent }) => <div key={label} className="space-y-1">
        <dt className="text-sm text-muted-foreground">{label}</dt>
        <dd className="flex items-baseline gap-2 text-2xl font-semibold tabular-nums">{count}
          {percent !== undefined && <span className="text-sm font-medium text-primary">{percent} %</span>}
        </dd>
        {percent !== undefined && <Progress aria-label="Podiel zmeraných projektov" value={percent} className="h-1.5" />}
      </div>)}
    </dl>
  </CardContent>;
}

export function GroupRoster({ id }: { id: string }) {
  const path = "/course/groups/" + id;
  const { data, error, refreshing, retry } = useRemote<GroupRosterData>(path, 4500);
  const commits = useRemote<{ commits: Record<string, CommitSnapshot> }>(path + "/commits", 60_000);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [admission, setAdmission] = useState<GroupAdmission | null>(null);
  const projects = data?.projects.filter(({ student_name }) => searchText(student_name).includes(searchText(query.trim())));
  const batch = data?.batch;
  const awaitingBatch = !!admission?.batch_id && refreshing;
  const queued = admission?.projects.filter(({ state }) => state === "queued").length ?? 0;
  const skipped = admission?.projects.filter(({ state }) => state !== "queued") ?? [];
  const reasons = {
    already_active: "analýza je už zaradená alebo prebieha", no_main: "chýba vetva main",
    unavailable: "commit sa nepodarilo načítať", history_pending: "história čaká na preverenie",
  };

  const [exporting, setExporting] = useState(false);
  async function exportResults() {
    setExporting(true);
    setActionError("");
    try {
      await downloadCsv(path + "/results.csv", `mais-${id}.csv`);
    } catch (problem) {
      setActionError(message(problem));
    } finally {
      setExporting(false);
    }
  }

  async function startGroup(canClone: boolean) {
    setBusy(true);
    setActionError("");
    try {
      if (!canClone) {
        const { authorize_url } = await api<{ authorize_url: string }>(path + "/repository", { method: "POST" });
        window.location.assign(authorize_url);
        return;
      }
      setAdmission(await api<GroupAdmission>(path + "/runs", { method: "POST" }));
      commits.retry();
      retry();
    } catch (problem) {
      setActionError(message(problem));
      retry();
    } finally {
      setBusy(false);
    }
  }

  return <>
    <BackLink href="#/course/groups">Cvičebné skupiny</BackLink>
    {error ? <RetryNotice error={error} retry={retry} /> : !data ? <Loading /> : <>
      <PageHeading title={data.name} />
      <Card className="gap-0 py-0">
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-4 sm:px-5">
          <CardTitle><h2>Prehľad skupiny</h2></CardTitle>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <Button variant="outline" disabled={exporting} onClick={exportResults}>
              {exporting ? <Spinner aria-hidden="true" /> : <Download aria-hidden="true" />}Exportovať výsledky
            </Button>
            {batch?.id ? (batch.state === "cancelling"
              ? <Button variant="outline" disabled><Spinner aria-hidden="true" />Ruší sa analýza celej skupiny</Button>
              : <CancelAnalysis group endpoint={`${path}/runs/${batch.id}`} onCancelled={retry} />)
              : <Button className="w-full sm:w-auto" onClick={() => void startGroup(data.can_clone)} disabled={busy || awaitingBatch || !data.projects.length}>
                {busy || awaitingBatch ? <Spinner aria-hidden="true" /> : <Play aria-hidden="true" />}Spustiť analýzu celej skupiny
              </Button>}
          </div>
        </CardHeader>
        <GroupSummary projects={data.projects} />
      </Card>
      {batch && <GroupAnalysisStatus batch={batch} />}
      {actionError && <Notice>{actionError}</Notice>}
      {admission && <Notice error={false}>
        <div>
          <p>Počet projektov zaradených do fronty: <strong>{queued}</strong></p>
          {skipped.length > 0 && <ul className="mt-1 list-disc pl-4 text-sm">
            {skipped.map(({ gitlab_id, state }) => state !== "queued" && <li key={gitlab_id}>
              {data.projects.find((project) => project.gitlab_id === gitlab_id)?.student_name ?? `Projekt ${gitlab_id}`} · {reasons[state]}
            </li>)}
          </ul>}
        </div>
      </Notice>}
      {commits.error && <RetryNotice error={commits.error} retry={commits.retry} />}
      <Card className="gap-0 py-0">
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-4 sm:px-5">
          <div className="flex items-center gap-3">
            <CardTitle><h2>Študenti</h2></CardTitle>
            <span className="text-sm text-muted-foreground tabular-nums">{projects?.length ?? 0} / {data.projects.length}</span>
          </div>
          <SearchField className="w-full sm:w-64" aria-label="Vyhľadať študenta" placeholder="Vyhľadať študenta" value={query} onChange={(event) => setQuery(event.target.value)} />
        </CardHeader>
        {projects?.length ? <Table>
          <TableHeader className="bg-muted/55">
            <TableRow><TableHead className="pl-4 sm:pl-5">Študent</TableHead>
              <TableHead className="hidden lg:table-cell">Projekt</TableHead>
              <TableHead className="hidden sm:table-cell">Posledný commit</TableHead>
              <TableHead>Analýza</TableHead>
              <TableHead className="w-12"><span className="sr-only">Otvoriť projekt</span></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>{projects.map((project) => {
            const commit = commits.data?.commits[project.gitlab_id];
            const commitLoading = !commits.data && !commits.error;
            return <TableRow key={project.gitlab_id}>
              <TableCell className="py-2.5 pl-4 sm:pl-5">
                <a className="ui-link flex items-center gap-2.5 font-medium" href={`#/course/projects/${project.gitlab_id}`}>
                  <span className="hidden size-8 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground sm:grid"><UserRound className="size-4" aria-hidden="true" /></span>
                  <span className="whitespace-normal">{project.student_name}</span>
                </a>
                <div className="mt-1 text-xs text-muted-foreground sm:hidden"><RosterCommit snapshot={commit} loading={commitLoading} /></div>
              </TableCell>
              <TableCell className="hidden lg:table-cell"><Badge variant="outline"><FolderGit2 aria-hidden="true" />Artifacts</Badge></TableCell>
              <TableCell className="hidden text-sm sm:table-cell"><RosterCommit snapshot={commit} loading={commitLoading} /></TableCell>
              <TableCell className="py-2.5"><RosterAnalysis project={project} retry={retry} /></TableCell>
              <TableCell className="pr-2 sm:pr-4"><Button asChild size="icon-sm" variant="ghost">
                <a aria-label={`Otvoriť projekt: ${project.student_name}`} href={`#/course/projects/${project.gitlab_id}`}><ArrowUpRight /></a>
              </Button></TableCell>
            </TableRow>;
          })}</TableBody>
        </Table> : <EmptyState icon={query ? <Search aria-hidden="true" /> : <FolderGit2 aria-hidden="true" />}
          title={query ? "Nenašiel sa žiadny študent" : "Skupina nemá dostupné projekty Artifacts"}
          description={query ? "Skús vyhľadať priezvisko alebo časť mena." : undefined} />}
      </Card>
    </>}
  </>;
}

type TeacherProject = ArtifactHistory & { main: MainCommit | null; group: CourseGroup; can_clone: boolean; activity: AnalysisActivity | null };

export function CourseProject({ id }: { id: string }) {
  const path = "/course/projects/" + id;
  const { data, error, refreshing, retry } = useRemote<TeacherProject>(path, 8000);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  async function start(project: TeacherProject, commit: MainCommit) {
    setBusy(true);
    setActionError("");
    try {
      if (!project.can_clone) {
        const { authorize_url } = await api<{ authorize_url: string }>("/auth/gitlab/repository/" + id, { method: "POST" });
        window.location.assign(authorize_url);
        return;
      }
      const preparation = await api<{ id: string }>(path + "/runs", {
        method: "POST", body: JSON.stringify({ sha: commit.sha }),
      });
      go("prepare/" + preparation.id);
    } catch (problem) {
      setActionError(message(problem));
      if (problem instanceof ApiError && (problem.status === 403 || problem.status === 409)) retry();
    } finally {
      setBusy(false);
    }
  }

  if (error) return <RetryNotice error={error} retry={retry} />;
  if (!data) return <Loading />;
  const commit = data.main;
  const activity = data.activity && (canCancelAnalysis(data.activity.state) || data.activity.state === "cancelling") ? data.activity : null;
  const last = data.runs.find((run) => run.state === "finished");
  return <>
    <BackLink href={`#/course/groups/${data.group.id}`}>{data.group.name}</BackLink>
    <PageHeading title={data.student_name} description="Projekt Artifacts">
      <GitLabLink href={data.web_url} />
    </PageHeading>
    <Card className="gap-4 py-0">
      <CardHeader className="flex items-center justify-between gap-3 border-b px-4 py-3 sm:px-5 sm:py-4">
        <CardTitle className="flex items-center gap-2"><h2>Posledný commit</h2>
          <Badge variant="secondary" className="font-mono"><GitBranch aria-hidden="true" /> main</Badge>
        </CardTitle>
        <Button size="sm" variant="ghost" onClick={retry} disabled={busy || refreshing} className="disabled:opacity-70">
          <RefreshCw className={refreshing ? "motion-safe:animate-spin" : undefined} aria-hidden="true" />Obnoviť
        </Button>
      </CardHeader>
      <CardContent className="space-y-4 px-4 pb-4 sm:px-5 sm:pb-5">
        <span className="sr-only" role="status">{refreshing ? "Obnovuje sa posledný commit…" : ""}</span>
        <div className="relative" aria-busy={refreshing}>
          <div className={refreshing ? "invisible" : undefined}>
            {commit ? <Item variant="muted" size="sm" className="flex-nowrap items-start">
              <ItemMedia variant="icon" className="rounded-md border-none bg-card text-primary"><GitCommitHorizontal aria-hidden="true" /></ItemMedia>
              <ItemContent className="min-w-0">
                <ItemTitle className="wrap-anywhere">{commit.title}</ItemTitle>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                  <a className="ui-link" href={commit.web_url} target="_blank" rel="noreferrer"><code className="commit-hash">{commit.sha.slice(0, 9)}</code></a>
                  <time dateTime={commit.date} title={date(commit.date)}>{relativeDate(commit.date)}</time>
                </div>
              </ItemContent>
            </Item> : <Notice error={false}>Vetva main v tomto projekte nie je dostupná.</Notice>}
          </div>
          {refreshing && <Item variant="muted" size="sm" className="absolute inset-0 flex-nowrap items-center" aria-hidden="true">
            <Skeleton className="size-8 shrink-0 bg-card" />
            <ItemContent className="min-w-0">
              <Skeleton className="h-3 w-3/4 max-w-72" />
              {commit && <Skeleton className="h-2.5 w-32 max-w-full" />}
            </ItemContent>
          </Item>}
        </div>
        {last && <p className="text-sm text-muted-foreground">Posledný analyzovaný commit <a className="ui-link ml-1" href={`#/runs/${last.id}`}><code className="commit-hash">{last.commit.slice(0, 9)}</code></a></p>}
        {activity ? <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="secondary"><a href={activity.run_id ? `#/runs/${activity.run_id}` : `#/prepare/${activity.id}`}>
            {activity.state === "cancelling" ? "Ruší sa analýza" : "Zobraziť prebiehajúcu analýzu"}
          </a></Button>
          {canCancelAnalysis(activity.state) && <CancelAnalysis endpoint={`/preparations/${activity.id}`} onCancelled={retry} />}
        </div> : commit && <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Button onClick={() => void start(data, commit)} disabled={busy || refreshing || data.history_pending}>
            {busy ? <Spinner aria-hidden="true" /> : <Play aria-hidden="true" />}{data.can_clone ? "Spustiť analýzu" : "Povoliť čítanie repozitára"}
          </Button>
          {!data.can_clone && <p className="text-xs text-muted-foreground">GitLab si pri prvom spustení v relácii vyžiada súhlas.</p>}
        </div>}
        {actionError && <Notice>{actionError}</Notice>}
      </CardContent>
    </Card>
    <RunHistory runs={data.runs} pending={data.history_pending} />
  </>;
}

export function StudentProfile() {
  const { data, error, retry } = useRemote<{ project: ArtifactHistory | null; ambiguous: boolean }>("/course/me", 30_000);
  const project = data?.project;
  return <>
    <PageHeading title={project?.student_name ?? "Môj profil"} description={project ? "Projekt Artifacts" : undefined}>
      {project && <GitLabLink href={project.web_url} />}
    </PageHeading>
    {error ? <RetryNotice error={error} retry={retry} /> : !data ? <Loading /> : project ? <RunHistory runs={project.runs} pending={project.history_pending} />
      : <Card className="py-0"><EmptyState icon={<FolderGit2 aria-hidden="true" />}
        title={data.ambiguous ? "Nejednoznačné priradenie projektu" : "Zatiaľ bez priradeného projektu"}
        description={data.ambiguous ? "Priradenie projektu môže overiť učiteľ." : "Pre tento účet sa nenašiel projekt Artifacts v PSI."} /></Card>}
  </>;
}
