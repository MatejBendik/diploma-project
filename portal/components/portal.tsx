"use client";

import { type FormEvent, useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, FolderGit2, Plus } from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { BackLink, EmptyState, go, Loading, MetricStrip, Notice, PageHeading, RetryNotice, RunHistory, RunStatus, SearchField, StatusBadge } from "@/components/view-parts";
import { BrandMark, PortalShell } from "@/components/portal-shell";
import { AnalysisLauncher, PreparationView, NewAnalysis } from "@/components/preparation";
import { AnalysisDetail } from "@/components/result";
import { CourseHome } from "@/components/course-home";
import { CourseOverview, CourseProject, GroupRoster, StudentProfile } from "@/components/course";
import { api, ApiError, date, gib, message, useRemote, type Dashboard, type History, type Session } from "@/lib/portal";

function LoginView({ onLogin, gitlab, authError }: { onLogin: (session: Session) => void; gitlab: boolean; authError: string }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    setBusy(true);
    setError("");
    try {
      onLogin(await api<Session>("/login", { method: "POST", body: JSON.stringify({ password }) }));
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }

  return <main className="grid min-h-svh place-items-center px-4 py-10 sm:px-6">
    <div className="w-full max-w-[26rem] space-y-5">
      <div className="flex items-center gap-3">
        <BrandMark />
        <div>
          <p className="text-[0.975rem] font-semibold tracking-tight">MAiS</p>
          <p className="text-xs text-muted-foreground">Dynamická analýza</p>
        </div>
      </div>
      <Card className="gap-5 py-6 sm:py-7">
        <CardHeader className="gap-3 px-5 sm:px-7">
          <CardTitle><h1 className="text-2xl tracking-tight">{gitlab ? "Prihlásenie do portálu" : "Prihlásenie učiteľa"}</h1></CardTitle>
          <CardDescription>Prístup k analýzam študentských projektov.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 px-5 sm:px-7">
          {authError && <Notice>{authError}</Notice>}
          {gitlab ? <Button asChild className="w-full" size="lg">
            <a href="/api/auth/gitlab/start">Prihlásiť sa cez KPI FEI TUKE SSO<ArrowRight aria-hidden="true" /></a>
          </Button> : <form onSubmit={submit} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="password">Heslo</Label>
              <Input id="password" name="password" type="password" required maxLength={512} autoComplete="current-password" />
            </div>
            {error && <Notice>{error}</Notice>}
            <Button disabled={busy} type="submit" className="w-full" size="lg">
              {busy && <Spinner aria-hidden="true" />}Prihlásiť sa<ArrowRight aria-hidden="true" />
            </Button>
          </form>}
        </CardContent>
      </Card>
    </div>
  </main>;
}

function DashboardView({ fixture }: { fixture: boolean }) {
  const { data, error, retry } = useRemote<Dashboard>("/dashboard", 5000);
  const [query, setQuery] = useState("");
  const normalize = (value: string) => value.toLocaleLowerCase("sk").normalize("NFD").replace(/\p{Diacritic}/gu, "");
  const filtered = data?.projects.filter((project) => normalize(project.student_name + " " + project.path).includes(normalize(query.trim())));
  return <>
    <PageHeading title="Prehľad analýz" description="Výsledky dynamickej analýzy študentských projektov MAiS." />
    <AnalysisLauncher fixture={fixture} />
    {error && <RetryNotice error={error} retry={retry} />}
    {!data && !error && <Loading />}
    {data && <>
      <MetricStrip label="Súhrn behov" items={[
        ["Projekty", data.projects.length], ["Prebiehajúce", data.counts.running],
        ["V rade", data.counts.queued], ["Dokončené behy", data.counts.finished],
      ]} />
      <Card className="gap-0 py-0">
        <CardHeader className="flex flex-col items-start justify-between gap-3 border-b px-4 py-4 sm:flex-row sm:items-center sm:px-5">
          <CardTitle><h2>Projekty</h2></CardTitle>
          <SearchField className="w-full sm:w-72" aria-label="Hľadať študenta alebo projekt" placeholder="Hľadať študenta alebo projekt" value={query} onChange={(event) => setQuery(event.target.value)} />
        </CardHeader>
        {filtered?.length ? <Table>
          <TableHeader className="bg-muted/55">
            <TableRow><TableHead className="pl-4 sm:pl-5">Študent a projekt</TableHead><TableHead>Posledná analýza</TableHead>
              <TableHead className="hidden md:table-cell">Commit</TableHead><TableHead className="hidden lg:table-cell">Pridané</TableHead>
              <TableHead className="w-12"><span className="sr-only">História</span></TableHead></TableRow>
          </TableHeader>
          <TableBody>{filtered.map((project) => <TableRow key={project.id}>
            <TableCell className="py-2.5 pl-4 sm:pl-5">
              <a href={"#/projects/" + project.id} className="ui-link flex min-w-0 items-center gap-2.5 font-medium">
                <Avatar className="hidden size-8 rounded-md sm:flex"><AvatarFallback className="rounded-md"><FolderGit2 className="size-4" aria-hidden="true" /></AvatarFallback></Avatar>
                <span className="whitespace-normal">{project.student_name}<small className="block wrap-anywhere text-xs font-normal text-muted-foreground">{project.path}</small></span>
              </a>
            </TableCell>
            <TableCell><RunStatus run={project.latest_run} /></TableCell>
            <TableCell className="hidden md:table-cell">{project.latest_run ? <code className="commit-hash" title={project.latest_run.commit}>{project.latest_run.commit.slice(0, 9)}</code> : "—"}</TableCell>
            <TableCell className="hidden lg:table-cell">{date(project.latest_run?.created_at ?? null)}</TableCell>
            <TableCell className="pr-3 sm:pr-4"><Button asChild size="icon-sm" variant="ghost">
              <a aria-label={"História projektu " + project.student_name} href={"#/projects/" + project.id}><ArrowUpRight /></a>
            </Button></TableCell>
          </TableRow>)}</TableBody>
        </Table> : <EmptyState icon={<FolderGit2 aria-hidden="true" />}
          title={query ? "Žiadny zodpovedajúci projekt" : "Zatiaľ bez projektov"}
          description={query ? "Uprav vyhľadávanie podľa mena alebo cesty projektu." : "Priprav prvý projekt a spusti jeho analýzu."} />}
      </Card>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
        <StatusBadge tone={data.operations.runner_online ? "good" : "warn"}>{data.operations.runner_online ? "Runner dostupný" : "Runner nedostupný"}</StatusBadge>
        <span>Voľné miesto na runneri <strong className="text-foreground">{gib(data.operations.runner_free_bytes)}</strong></span>
        <span>Portál <strong className="text-foreground">{gib(data.operations.portal_free_bytes)}</strong></span>
        {data.operations.oldest_queued_at && <span>Najstaršia úloha <strong className="text-foreground">{date(data.operations.oldest_queued_at)}</strong></span>}
      </div>
    </>}
  </>;
}

function ProjectView({ id }: { id: string }) {
  const { data, error, retry } = useRemote<History>("/projects/" + id, 4000);
  if (!data) return error ? <RetryNotice error={error} retry={retry} /> : <Loading />;
  return <>
    <BackLink href="#/">Prehľad analýz</BackLink>
    <PageHeading title={data.student_name} description={data.path}>
      <Button asChild><a href={"#/new/" + id}><Plus aria-hidden="true" />Pripraviť nový beh</a></Button>
    </PageHeading>
    {error && <RetryNotice error={error} retry={retry} />}
    <RunHistory runs={data.runs} showPhase />
  </>;
}

export function Portal() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [gitlab, setGitlab] = useState(false);
  const [route, setRoute] = useState("");
  const [error, setError] = useState("");
  const [authError, setAuthError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const readRoute = () => setRoute(window.location.hash.replace(/^#\/?/, ""));
    const expired = () => setSession(null);
    readRoute();
    const url = new URL(window.location.href);
    if (url.searchParams.get("auth") === "failed") {
      setAuthError("Autorizácia v GitLabe sa nedokončila. Skús to znova pod svojím účtom.");
      url.searchParams.delete("auth");
      window.history.replaceState(window.history.state, "", url);
    }
    window.addEventListener("hashchange", readRoute);
    window.addEventListener("mais-session-expired", expired);
    const options = { signal: controller.signal };
    const auth = api<Session>("/session", options).catch((problem) => {
      if (problem instanceof ApiError && problem.status === 401) return null;
      throw problem;
    });
    void Promise.all([auth, api<{ gitlab: boolean }>("/auth/config", options)]).then(([value, config]) => {
      if (controller.signal.aborted) return;
      setGitlab(config.gitlab);
      setSession(value);
    }).catch((problem) => {
      if (!controller.signal.aborted) setError(message(problem));
    });
    return () => {
      controller.abort();
      window.removeEventListener("hashchange", readRoute);
      window.removeEventListener("mais-session-expired", expired);
    };
  }, [refresh]);
  async function logout() {
    try {
      await api("/logout", { method: "POST" });
      setSession(null);
      go("");
    } catch (problem) {
      setError(message(problem));
    }
  }
  if (session === undefined) return <main className="mx-auto flex min-h-svh w-full max-w-sm flex-col justify-center px-4">
    {error ? <RetryNotice error={error} retry={() => { setError(""); setRefresh((current) => current + 1); }} /> : <Loading />}
  </main>;
  if (!session) return <LoginView onLogin={setSession} gitlab={gitlab} authError={authError} />;
  const [view, id, third] = route.split("/");
  const validId = id && /^[a-f0-9]{32}$/.test(id) ? id : "";
  let content = session.gitlab ? <CourseHome /> : <DashboardView fixture={session.fixture_only} />;
  if (session.gitlab) {
    if (route === "course/groups") content = <CourseOverview />;
    if (view === "me") content = <StudentProfile />;
    if (view === "course" && third && /^[1-9]\d*$/.test(third)) {
      if (id === "groups") content = <GroupRoster key={third} id={third} />;
      if (id === "projects") content = <CourseProject key={third} id={third} />;
    }
  } else {
    if (view === "new") content = <NewAnalysis fixture={session.fixture_only} projectId={validId} />;
    if (view === "projects" && validId) content = <ProjectView id={validId} />;
  }
  if (view === "prepare" && validId) content = <PreparationView id={validId} />;
  if (view === "runs" && validId) content = <AnalysisDetail id={validId} />;
  return <PortalShell session={session} view={view} route={route} logout={logout}>
    {(error || authError) && <Notice>{error || authError}
      {authError && <Button onClick={() => setAuthError("")} variant="outline" size="sm">Zavrieť</Button>}
    </Notice>}
    {content}
  </PortalShell>;
}
