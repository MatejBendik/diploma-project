"use client";

import { type FormEvent, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, CircleCheck, FolderGit2, GitCommitHorizontal, LoaderCircle, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { go, Loading, Notice } from "@/components/view-parts";
import { api, message, useRemote, type History, type Preparation } from "@/lib/portal";

export function AnalysisLauncher({ fixture, project }: { fixture: boolean; project?: History }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const prepared = await api<Preparation>("/preparations", {
        method: "POST",
        body: JSON.stringify({
          url: form.get("url") ?? "", fixture, automatic: true,
        }),
      });
      go("prepare/" + prepared.id);
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }
  return <section className="work-panel analysis-launcher">
    <div className="panel-head"><h2>Spustiť analýzu</h2><FolderGit2 size={18} className="text-muted-foreground" /></div>
    <form className="form-body" onSubmit={submit}>
      <div className="analysis-launcher-row">
        {fixture ? <p>Analýza syntetického projektu MAiS</p> : <label className="field">
          <span>Odkaz na školský GitLab</span>
          <Input name="url" type="url" required maxLength={1024} autoComplete="url"
            placeholder="https://git.kpi.fei.tuke.sk/…/artifacts.git" defaultValue={project?.url} />
        </label>}
        <Button type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" /> : <Play />}Spustiť analýzu</Button>
      </div>
      {error && <Notice>{error}</Notice>}
    </form>
  </section>;
}

function ExistingPreparation({ id, fixture }: { id: string; fixture: boolean }) {
  const { data, error, retry } = useRemote<History>("/projects/" + id);
  if (!data) return error ? <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice> : <Loading />;
  return <AnalysisLauncher project={data} fixture={fixture} />;
}

export function NewAnalysis({ fixture, projectId }: { fixture: boolean; projectId?: string }) {
  return <>
    <a href={projectId ? "#/projects/" + projectId : "#/"} className="back-link"><ArrowLeft size={16} />{projectId ? "História projektu" : "Prehľad analýz"}</a>
    <div className="page-heading"><div><h1>Nová analýza</h1></div></div>
    {projectId ? <ExistingPreparation id={projectId} fixture={fixture} /> : <AnalysisLauncher fixture={fixture} />}
  </>;
}

const preparing = ({ state }: Preparation) => state === "queued" || state === "preparing";

export function PreparationView({ id }: { id: string }) {
  const { data, error, retry } = useRemote<Preparation>("/preparations/" + id, 2500, preparing);
  const automaticRun = data?.discovery?.automatic && data.state === "used" ? data.run_id : undefined;
  useEffect(() => {
    if (automaticRun) window.location.replace("#/runs/" + automaticRun);
  }, [automaticRun]);
  return <>
    <a href={data?.gitlab_id ? `#/course/projects/${data.gitlab_id}` : "#/new"} className="back-link"><ArrowLeft size={16} />{data?.gitlab_id ? "Projekt Artifacts" : "Nová analýza"}</a>
    <div className="page-heading"><div><h1>Príprava analýzy</h1><p>{data ? data.student_name + " · " + data.path : "Načítavam stav zdrojového projektu."}</p></div></div>
    {error && <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice>}
    {!data && !error && <Loading />}
    {data?.error && <Notice>{data.error} <a className="text-link" href={data.gitlab_id ? `#/course/projects/${data.gitlab_id}` : "#/new"}>Pripraviť znova</a></Notice>}
    {data && (data.state === "queued" || data.state === "preparing") && <Loading>Načítavam repozitár a zisťujem konfiguráciu…</Loading>}
    {data?.state === "used" && data.run_id && <Button asChild><a href={"#/runs/" + data.run_id}>Otvoriť analýzu<ArrowRight /></a></Button>}
    {data?.state === "ready" && data.discovery && <>
      <div className="source-strip"><CircleCheck size={17} /><strong>Zdroj pripravený</strong><span><GitCommitHorizontal size={17} /><code>{data.commit}</code></span></div>
      <Notice>{data.discovery.auto_issue ?? "Táto príprava čaká na starší ručný postup. Spusť novú analýzu cez odkaz."}</Notice>
    </>}
  </>;
}
