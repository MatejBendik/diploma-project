"use client";

import { type FormEvent, useEffect, useState } from "react";
import { ArrowRight, CircleCheck, FolderGit2, TriangleAlert, GitCommitHorizontal, Play } from "lucide-react";
import { CancelAnalysis } from "@/components/cancel-analysis";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Item, ItemContent, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { BackLink, go, Loading, Notice, PageHeading, RetryNotice } from "@/components/view-parts";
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
  return <Card className="gap-4 py-0">
    <CardHeader className="border-b px-4 py-4 sm:px-5">
      <CardTitle className="flex items-center gap-2"><FolderGit2 className="size-4 text-muted-foreground" aria-hidden="true" /><h2>Spustiť analýzu</h2></CardTitle>
    </CardHeader>
    <CardContent className="px-4 pb-4 sm:px-5 sm:pb-5">
      <form className="space-y-4" onSubmit={submit}>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          {fixture ? <p className="mr-auto text-sm text-muted-foreground sm:self-center">Analýza syntetického projektu MAiS</p> :
            <div className="min-w-0 flex-1 space-y-2">
              <Label htmlFor="project-url">Odkaz na školský GitLab</Label>
              <Input id="project-url" name="url" type="url" required maxLength={1024} autoComplete="url"
                placeholder="https://git.kpi.fei.tuke.sk/…/artifacts.git" defaultValue={project?.url} />
            </div>}
          <Button type="submit" disabled={busy}>{busy ? <Spinner aria-hidden="true" /> : <Play aria-hidden="true" />}Spustiť analýzu</Button>
        </div>
        {error && <Notice>{error}</Notice>}
      </form>
    </CardContent>
  </Card>;
}

function ExistingPreparation({ id, fixture }: { id: string; fixture: boolean }) {
  const { data, error, retry } = useRemote<History>("/projects/" + id);
  if (!data) return error ? <RetryNotice error={error} retry={retry} /> : <Loading />;
  return <AnalysisLauncher project={data} fixture={fixture} />;
}

export function NewAnalysis({ fixture, projectId }: { fixture: boolean; projectId?: string }) {
  return <>
    <BackLink href={projectId ? "#/projects/" + projectId : "#/"}>{projectId ? "História projektu" : "Prehľad analýz"}</BackLink>
    <PageHeading title="Nová analýza" />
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
  const back = data?.gitlab_id ? `#/course/projects/${data.gitlab_id}` : "#/new";
  return <>
    <BackLink href={back}>{data?.gitlab_id ? "Projekt Artifacts" : "Nová analýza"}</BackLink>
    <PageHeading title="Príprava analýzy" description={data ? data.student_name + " · " + data.path : undefined}>
      {data && preparing(data) && <CancelAnalysis endpoint={`/preparations/${id}`} onCancelled={retry} />}
    </PageHeading>
    {error && <RetryNotice error={error} retry={retry} />}
    {!data && !error && <Loading />}
    {data?.error && <Notice>{data.error}<Button asChild size="sm" variant="outline"><a href={back}>Pripraviť znova</a></Button></Notice>}
    {data && preparing(data) && <Loading>{data.state === "queued" ? "Čaká na prípravu zdroja…" : "Načítavam repozitár a zisťujem konfiguráciu…"}</Loading>}
    {data?.state === "cancelled" && <Notice error={false}>Analýza bola zrušená.</Notice>}
    {data?.state === "used" && data.run_id && <Button asChild className="self-start"><a href={"#/runs/" + data.run_id}>Otvoriť analýzu<ArrowRight aria-hidden="true" /></a></Button>}
    {data?.state === "ready" && data.discovery && <>
      <Item variant="outline" className="bg-card">
        <ItemMedia variant="icon" className="bg-positive-surface text-positive-ink"><CircleCheck aria-hidden="true" /></ItemMedia>
        <ItemContent><ItemTitle>Zdroj pripravený</ItemTitle>
          {data.commit && <span className="flex items-center gap-2"><GitCommitHorizontal className="size-4 text-muted-foreground" aria-hidden="true" /><code className="commit-hash wrap-anywhere">{data.commit}</code></span>}
        </ItemContent>
      </Item>
      {!data.discovery.auto_issue && <Notice error={false}>Táto príprava čaká na starší ručný postup. Spusť novú analýzu cez odkaz.</Notice>}
    </>}
    {(data?.state === "ready" || data?.state === "expired") && data.discovery?.auto_issue && <Alert className="border-warning-ink/15 bg-warning-surface text-warning-ink" role="status">
        <TriangleAlert aria-hidden="true" />
        <AlertTitle>Automatická analýza sa nespustila</AlertTitle>
        <AlertDescription className="text-inherit">{data.discovery.auto_issue}</AlertDescription>
    </Alert>}
  </>;
}
