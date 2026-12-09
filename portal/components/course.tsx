"use client";

import { useState } from "react";
import Image from "next/image";
import { ArrowRight, ArrowUpRight, CalendarDays, ExternalLink, FolderGit2, GitBranch, GitCommitHorizontal, Play, RefreshCw, Search, UserRound } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Item, ItemActions, ItemContent, ItemGroup, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { BackLink, EmptyState, go, Loading, Notice, PageHeading, RetryNotice, RunHistory, SearchField } from "@/components/view-parts";
import {
  api, ApiError, date, message, relativeDate, useRemote,
  type Artifact, type ArtifactHistory, type CourseGroup, type MainCommit,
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

export function GroupRoster({ id }: { id: string }) {
  const { data, error, retry } = useRemote<{ name: string; projects: Artifact[] }>("/course/groups/" + id);
  const [query, setQuery] = useState("");
  const projects = data?.projects.filter(({ student_name }) => searchText(student_name).includes(searchText(query.trim())));
  return <>
    <BackLink href="#/">Cvičebné skupiny</BackLink>
    {error ? <RetryNotice error={error} retry={retry} /> : !data ? <Loading /> : <>
      <PageHeading title={data.name}>
        <SearchField className="w-full sm:w-64" aria-label="Vyhľadať študenta" placeholder="Vyhľadať študenta" value={query} onChange={(event) => setQuery(event.target.value)} />
      </PageHeading>
      <Card className="gap-0 py-0">
        <CardHeader className="flex items-center justify-between gap-3 border-b px-4 py-4 sm:px-5">
          <CardTitle><h2>Študenti</h2></CardTitle>
          <span className="text-sm text-muted-foreground tabular-nums">{projects?.length ?? 0} / {data.projects.length}</span>
        </CardHeader>
        {projects?.length ? <Table>
          <TableHeader className="bg-muted/55">
            <TableRow><TableHead className="pl-4 sm:pl-5">Študent</TableHead><TableHead className="hidden sm:table-cell">Projekt</TableHead>
              <TableHead className="w-12"><span className="sr-only">Otvoriť projekt</span></TableHead></TableRow>
          </TableHeader>
          <TableBody>{projects.map((project) => <TableRow key={project.gitlab_id}>
            <TableCell className="py-2.5 pl-4 sm:pl-5"><a className="ui-link flex items-center gap-2.5 font-medium" href={`#/course/projects/${project.gitlab_id}`}>
              <span className="grid size-8 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground"><UserRound className="size-4" aria-hidden="true" /></span>
              <span className="whitespace-normal">{project.student_name}</span>
            </a></TableCell>
            <TableCell className="hidden sm:table-cell"><Badge variant="outline"><FolderGit2 aria-hidden="true" />Artifacts</Badge></TableCell>
            <TableCell className="pr-3 sm:pr-4"><Button asChild size="icon-sm" variant="ghost">
              <a aria-label={`Otvoriť projekt: ${project.student_name}`} href={`#/course/projects/${project.gitlab_id}`}><ArrowUpRight /></a>
            </Button></TableCell>
          </TableRow>)}</TableBody>
        </Table> : <EmptyState icon={query ? <Search aria-hidden="true" /> : <FolderGit2 aria-hidden="true" />}
          title={query ? "Nenašiel sa žiadny študent" : "Skupina nemá dostupné projekty Artifacts"}
          description={query ? "Skús vyhľadať priezvisko alebo časť mena." : undefined} />}
      </Card>
    </>}
  </>;
}

type TeacherProject = ArtifactHistory & { main: MainCommit | null; group: CourseGroup; can_clone: boolean };

export function CourseProject({ id }: { id: string }) {
  const path = "/course/projects/" + id;
  const { data, error, refreshing, retry } = useRemote<TeacherProject>(path, 30_000);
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
        {commit && <>
          {last && <p className="text-sm text-muted-foreground">Posledný analyzovaný commit <a className="ui-link ml-1" href={`#/runs/${last.id}`}><code className="commit-hash">{last.commit.slice(0, 9)}</code></a></p>}
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Button onClick={() => void start(data, commit)} disabled={busy || refreshing || data.history_pending}>
              {busy ? <Spinner aria-hidden="true" /> : <Play aria-hidden="true" />}{data.can_clone ? "Spustiť analýzu" : "Povoliť čítanie repozitára"}
            </Button>
            {!data.can_clone && <p className="text-xs text-muted-foreground">GitLab si pri prvom spustení v relácii vyžiada súhlas.</p>}
          </div>
        </>}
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
