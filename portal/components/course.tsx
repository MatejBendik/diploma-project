"use client";

import { useState } from "react";
import { ArrowLeft, ArrowRight, ExternalLink, GitCommitHorizontal, LoaderCircle, Play, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { go, Loading, Notice, RunStatus } from "@/components/view-parts";
import {
  api, ApiError, date, message, profile, relativeDate, useRemote,
  type Artifact, type ArtifactHistory, type CourseGroup, type MainCommit,
} from "@/lib/portal";

export function CourseOverview() {
  const { data, error, retry } = useRemote<{ groups: CourseGroup[] }>("/course");
  if (error) return <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice>;
  if (!data) return <Loading />;
  if (!data.groups.length) return <StudentProfile />;
  return <>
    <div className="page-heading"><div><h1>Cvičebné skupiny PSI</h1><p>Ročník 2026</p></div></div>
    <section className="work-panel">
      <div className="table-scroll"><table>
        <thead><tr><th>Skupina</th><th><span className="sr-only">Otvoriť skupinu</span></th></tr></thead>
        <tbody>{data.groups.map((group) => <tr key={group.id}>
          <td><a className="text-link" href={`#/course/groups/${group.id}`}>{group.name}</a></td>
          <td><a className="icon-link" aria-label={`Otvoriť ${group.name}`} href={`#/course/groups/${group.id}`}><ArrowRight size={16} /></a></td>
        </tr>)}</tbody>
      </table></div>
    </section>
  </>;
}

function searchText(value: string) {
  return value.toLocaleLowerCase("sk").normalize("NFD").replace(/\p{Diacritic}/gu, "");
}

export function GroupRoster({ id }: { id: string }) {
  const { data, error, retry } = useRemote<{ name: string; projects: Artifact[] }>("/course/groups/" + id);
  const [query, setQuery] = useState("");
  const projects = data?.projects.filter(({ student_name }) => searchText(student_name).includes(searchText(query.trim())));
  return <>
    <a className="back-link" href="#/"><ArrowLeft size={16} /> Cvičebné skupiny</a>
    {error ? <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice> : !data ? <Loading /> : <>
      <div className="page-heading"><div><h1>{data.name}</h1></div></div>
      <section className="work-panel">
        <div className="panel-head"><h2>Študenti</h2><Input aria-label="Vyhľadať študenta" placeholder="Vyhľadať študenta" value={query} onChange={(event) => setQuery(event.target.value)} className="max-w-64" /></div>
        {projects?.length ? <div className="table-scroll"><table>
          <thead><tr><th>Študent</th><th>Projekt</th></tr></thead>
          <tbody>{projects.map((project) => <tr key={project.gitlab_id}>
            <td><a className="text-link" href={`#/course/projects/${project.gitlab_id}`}>{project.student_name}</a></td>
            <td>Artifacts</td>
          </tr>)}</tbody>
        </table></div> : <p className="px-5 py-5 text-muted-foreground">{query ? "Nenašiel sa žiadny študent." : "Skupina nemá dostupné projekty Artifacts."}</p>}
      </section>
    </>}
  </>;
}

function CourseHistory({ project }: { project: ArtifactHistory }) {
  return <section className="work-panel">
    <div className="panel-head"><h2>História analýz</h2></div>
    {project.history_pending ? <p className="px-5 py-5 text-muted-foreground">Priradenie starších výsledkov čaká na preverenie.</p>
      : !project.runs.length ? <p className="px-5 py-5 text-muted-foreground">Zatiaľ tu nie sú žiadne výsledky analýzy.</p>
      : <div className="table-scroll"><table>
        <thead><tr><th>Zaradenie</th><th>Analýza</th><th>Commit</th><th>Stav</th></tr></thead>
        <tbody>{project.runs.map((run) => <tr key={run.id}>
          <td><a className="text-link" href={`#/runs/${run.id}`}>{date(run.created_at)}</a></td>
          <td>{profile(run.profile)}</td>
          <td><code title={run.commit}>{run.commit.slice(0, 9)}</code></td>
          <td><RunStatus run={run} /></td>
        </tr>)}</tbody>
      </table></div>}
  </section>;
}

type TeacherProject = ArtifactHistory & { main: MainCommit | null; group: CourseGroup; can_clone: boolean };

export function CourseProject({ id }: { id: string }) {
  const path = "/course/projects/" + id;
  const { data, error, retry } = useRemote<TeacherProject>(path, 30_000);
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

  if (error) return <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice>;
  if (!data) return <Loading />;
  const commit = data.main;
  const last = data.runs.find((run) => run.state === "finished");
  return <>
    <a className="back-link" href={`#/course/groups/${data.group.id}`}><ArrowLeft size={16} /> {data.group.name}</a>
    <div className="page-heading"><div><h1>{data.student_name}</h1><p>Projekt Artifacts</p></div>
      <Button asChild variant="outline"><a href={data.web_url} target="_blank" rel="noreferrer">Otvoriť v GitLabe<ExternalLink /></a></Button>
    </div>
    <section className="work-panel">
      <div className="panel-head"><h2>Posledný commit na main</h2><Button variant="outline" onClick={retry} disabled={busy}><RefreshCw />Obnoviť</Button></div>
      <div className="form-body">
        {commit ? <>
          <div className="source-strip"><GitCommitHorizontal size={17} /><strong>{commit.title}</strong>
            <a className="text-link" href={commit.web_url} target="_blank" rel="noreferrer"><code>{commit.sha.slice(0, 9)}</code></a>
            <time dateTime={commit.date} title={date(commit.date)}>{relativeDate(commit.date)}</time>
          </div>
          {last && <p className="text-muted-foreground">Posledný analyzovaný commit <a className="text-link" href={`#/runs/${last.id}`}><code>{last.commit.slice(0, 9)}</code></a></p>}
          <div><Button onClick={() => void start(data, commit)} disabled={busy || data.history_pending}>
            {busy ? <LoaderCircle className="spin" /> : <Play />}Spustiť analýzu
          </Button></div>
        </> : <p className="text-muted-foreground">Vetva main v tomto projekte nie je dostupná.</p>}
        {actionError && <Notice>{actionError}</Notice>}
      </div>
    </section>
    <CourseHistory project={data} />
  </>;
}

export function StudentProfile() {
  const { data, error, retry } = useRemote<{ project: ArtifactHistory | null; ambiguous: boolean }>("/course/me", 30_000);
  const project = data?.project;
  return <>
    <div className="page-heading"><div><h1>{project?.student_name ?? "Môj profil"}</h1>{project && <p>Projekt Artifacts</p>}</div>
      {project && <Button asChild variant="outline"><a href={project.web_url} target="_blank" rel="noreferrer">Otvoriť v GitLabe<ExternalLink /></a></Button>}
    </div>
    {error ? <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice>
      : !data ? <Loading /> : project ? <CourseHistory project={project} />
      : <Notice>{data.ambiguous ? "Priradenie projektu nie je jednoznačné. Obráť sa na učiteľa."
        : "Pre tento účet sa nenašiel priradený projekt Artifacts v PSI."}</Notice>}
  </>;
}
