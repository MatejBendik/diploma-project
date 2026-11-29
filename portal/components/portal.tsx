"use client";

import { type FormEvent, useEffect, useState } from "react";
import {
  Activity, ArrowDownRight, ArrowLeft, ArrowRight, ClipboardList,
  FolderGit2, LayoutGrid, LoaderCircle, LockKeyhole, LogOut, Plus, Search,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { go, Loading, Notice, RunStatus } from "@/components/view-parts";
import { PreparationView, NewAnalysis } from "@/components/preparation";
import { AnalysisDetail } from "@/components/result";
import { api, ApiError, date, gib, message, phases, profile, useRemote, type Dashboard, type History, type Session } from "@/lib/portal";

function Brand() {
  return <div className="brand"><span className="brand-mark"><Activity size={23} strokeWidth={2.3} /></span>
    <span><strong>MAiS</strong><small>Dynamická analýza</small></span>
  </div>;
}

function LoginView({ onLogin }: { onLogin: (session: Session) => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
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
  return <main className="login-screen">
    <div className="login-content">
      <Brand />
      <div className="login-panel">
        <LockKeyhole className="login-icon" size={23} />
        <h1>Prihlásenie učiteľa</h1>
        <p>Prístup k analýzam študentských projektov.</p>
        <form onSubmit={submit}>
          <label htmlFor="password">Heslo</label>
          <Input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)}
            required maxLength={512} autoComplete="current-password" />
          {error && <Notice>{error}</Notice>}
          <Button disabled={busy} className="w-full">{busy ? <LoaderCircle className="spin" /> : null}Prihlásiť sa<ArrowRight /></Button>
        </form>
      </div>
    </div>
    <div className="login-aside" aria-hidden="true"><div className="login-grid" /><div className="login-signal">
      <Activity size={152} strokeWidth={0.7} />
    </div></div>
  </main>;
}

function DashboardView() {
  const { data, error, retry } = useRemote<Dashboard>("/dashboard", 5000);
  const [query, setQuery] = useState("");
  const normalize = (value: string) => value.toLocaleLowerCase("sk").normalize("NFD").replace(/\p{Diacritic}/gu, "");
  const filtered = data?.projects.filter((project) => normalize(project.student_name + " " + project.path).includes(normalize(query.trim())));
  return <>
    <div className="page-heading">
      <div><h1>Prehľad analýz</h1><p>Výsledky dynamickej analýzy študentských projektov MAiS.</p></div>
      <Button asChild><a href="#/new"><Plus />Nová analýza</a></Button>
    </div>
    {error && <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice>}
    {!data && !error && <Loading />}
    {data && <>
      <div className="overview" aria-label="Súhrn behov">
        <div><span><FolderGit2 size={16} /> Projekty</span><strong>{data.projects.length}</strong></div>
        <div><span><Activity size={16} /> Prebiehajúce</span><strong>{data.counts.running}</strong></div>
        <div><span><ClipboardList size={16} /> V rade</span><strong>{data.counts.queued}</strong></div>
        <div><span><ArrowDownRight size={16} /> Dokončené behy</span><strong>{data.counts.finished}</strong></div>
      </div>
      <section className="work-panel">
        <div className="panel-head">
          <h2>Projekty</h2>
          <div className="search"><Search size={16} /><Input aria-label="Hľadať študenta alebo projekt" placeholder="Hľadať študenta alebo projekt" value={query} onChange={(event) => setQuery(event.target.value)} /></div>
        </div>
        {filtered?.length ? <div className="table-scroll"><table>
          <thead><tr><th>Študent a projekt</th><th>Posledná analýza</th><th>Commit</th><th>Pridané</th><th><span className="sr-only">História</span></th></tr></thead>
          <tbody>{filtered.map((project) => <tr key={project.id}>
            <td><a href={"#/projects/" + project.id} className="student-link"><span className="row-icon"><FolderGit2 size={17} /></span>
              <span><strong>{project.student_name}</strong><small>{project.path}</small></span></a></td>
            <td><RunStatus run={project.latest_run} /></td>
            <td>{project.latest_run ? <code title={project.latest_run.commit}>{project.latest_run.commit.slice(0, 9)}</code> : "—"}</td>
            <td>{date(project.latest_run?.created_at ?? null)}</td>
            <td><a className="icon-link" aria-label={"História projektu " + project.path} href={"#/projects/" + project.id}><ArrowRight size={16} /></a></td>
          </tr>)}</tbody>
        </table></div> : <div className="empty-panel">
          <FolderGit2 size={26} strokeWidth={1.6} />
          <h3>{query ? "Žiadny zodpovedajúci projekt" : "Zatiaľ bez projektov"}</h3>
          <p>{query ? "Uprav vyhľadávanie podľa mena alebo cesty projektu." : "Priprav prvý projekt a spusti jeho analýzu."}</p>
          {!query && <Button variant="outline" asChild><a href="#/new"><Plus />Pridať projekt</a></Button>}
        </div>}
      </section>
      <div className="operations">
        <Badge className={data.operations.runner_online ? "good" : "warn"}><span className="status-dot" />{data.operations.runner_online ? "Runner dostupný" : "Runner nedostupný"}</Badge>
        <span>Voľné miesto na runneri <strong>{gib(data.operations.runner_free_bytes)}</strong></span>
        <span>Portál <strong>{gib(data.operations.portal_free_bytes)}</strong></span>
        {data.operations.oldest_queued_at && <span>Najstaršia úloha <strong>{date(data.operations.oldest_queued_at)}</strong></span>}
      </div>
    </>}
  </>;
}

function ProjectView({ id }: { id: string }) {
  const { data, error, retry } = useRemote<History>("/projects/" + id, 4000);
  if (!data) return error ? <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice> : <Loading />;
  return <>
    <a href="#/" className="back-link"><ArrowLeft size={16} /> Prehľad analýz</a>
    <div className="page-heading"><div><h1>{data.student_name}</h1><p className="break-anywhere">{data.path}</p></div>
      <Button asChild><a href={"#/new/" + id}><Plus />Pripraviť nový beh</a></Button>
    </div>
    {error && <Notice>{error}</Notice>}
    <section className="work-panel">
      <div className="panel-head"><h2>História analýz</h2></div>
      <div className="table-scroll"><table><thead><tr><th>Zaradenie</th><th>Profil a fáza</th><th>Commit</th><th>Stav</th><th><span className="sr-only">Detail</span></th></tr></thead>
        <tbody>{data.runs.map((run) => <tr key={run.id}>
          <td><a className="text-link" href={"#/runs/" + run.id}>{date(run.created_at)}</a></td>
          <td>{profile(run.profile)}{run.phase && <small className="block text-muted-foreground">{phases[run.phase]}</small>}</td>
          <td><code title={run.commit}>{run.commit.slice(0, 9)}</code></td><td><RunStatus run={run} /></td>
          <td><a className="icon-link" aria-label={"Detail behu " + date(run.created_at)} href={"#/runs/" + run.id}><ArrowRight size={16} /></a></td>
        </tr>)}</tbody>
      </table></div>
    </section>
  </>;
}

export function Portal() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [route, setRoute] = useState("");
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const readRoute = () => setRoute(window.location.hash.replace(/^#\/?/, ""));
    const expired = () => setSession(null);
    readRoute();
    window.addEventListener("hashchange", readRoute);
    window.addEventListener("mais-session-expired", expired);
    void api<Session>("/session", { signal: controller.signal }).then((value) => {
      if (!controller.signal.aborted) setSession(value);
    }).catch((problem) => {
      if (controller.signal.aborted) return;
      if (problem instanceof ApiError && problem.status === 401) setSession(null);
      else setError(message(problem));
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
  if (session === undefined) return <main className="boot-panel">{error
    ? <Notice>{error} <button className="text-link" onClick={() => { setError(""); setRefresh(refresh + 1); }}>Skúsiť znova</button></Notice>
    : <Loading />}</main>;
  if (!session) return <LoginView onLogin={setSession} />;
  const [view, id] = route.split("/");
  const validId = id && /^[a-f0-9]{32}$/.test(id) ? id : "";
  let content = <DashboardView />;
  if (view === "new") content = <NewAnalysis fixture={session.fixture_only} projectId={validId} />;
  if (view === "prepare" && validId) content = <PreparationView id={validId} />;
  if (view === "projects" && validId) content = <ProjectView id={validId} />;
  if (view === "runs" && validId) content = <AnalysisDetail id={validId} />;
  const preparing = view === "new" || view === "prepare";
  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand-link" href="#/" aria-label="MAiS prehľad"><Brand /></a>
      <nav aria-label="Hlavná navigácia">
        <a href="#/" aria-current={!preparing ? "page" : undefined}><LayoutGrid size={17} />Prehľad analýz</a>
        <a href="#/new" aria-current={preparing ? "page" : undefined}><Plus size={18} />Nová analýza</a>
      </nav>
      <div className="sidebar-footer">
        <span className="teacher-icon"><LockKeyhole size={15} /></span><div><strong>Učiteľský účet</strong>
          <button onClick={logout}><LogOut size={13} /> Odhlásiť sa</button></div>
      </div>
    </aside>
    <main className="main-area">
      <div className="topbar"><span>Učiteľský portál</span>{session.fixture_only && <Badge className="neutral">Vzorový režim</Badge>}</div>
      <div className="workspace" key={route}>{error && <Notice>{error}</Notice>}{content}</div>
    </main>
  </div>;
}
