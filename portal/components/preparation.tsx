"use client";

import { type FormEvent, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, CircleCheck, FolderGit2, GitCommitHorizontal, LoaderCircle, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { go, Loading, Notice } from "@/components/view-parts";
import { api, message, useRemote, type Adapter, type History, type Preparation, type Profile, type Run } from "@/lib/portal";

function PrepareForm({ fixture, project }: { fixture: boolean; project?: History }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const automatic = submitter?.getAttribute("value") !== "manual";
    setBusy(true);
    setError("");
    try {
      const prepared = await api<Preparation>("/preparations", {
        method: "POST",
        body: JSON.stringify({
          url: project?.url ?? form.get("url") ?? "", fixture, automatic,
        }),
      });
      go("prepare/" + prepared.id);
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }
  return <section className="work-panel form-panel">
    <div className="panel-head"><h2>Zdrojový projekt</h2><FolderGit2 size={18} className="text-muted-foreground" /></div>
    <form className="form-body" onSubmit={submit}>
      {fixture ? <p>Portál overí štart syntetického projektu MAiS v Dockeri.</p> : <>
        <label className="field"><span>Odkaz na školský GitLab</span>
          <Input name="url" type="url" required maxLength={1024} placeholder="https://gitlab…/skupina/projekt" defaultValue={project?.url}
            readOnly={Boolean(project)} />
        </label>
      </>}
      {error && <Notice>{error}</Notice>}
      <div className="form-actions">
        <Button type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" /> : <Play />}Spustiť Docker overenie</Button>
        <Button type="submit" variant="outline" value="manual" disabled={busy}>Rozšírené nastavenia</Button>
      </div>
    </form>
  </section>;
}

function ExistingPreparation({ id, fixture }: { id: string; fixture: boolean }) {
  const { data, error, retry } = useRemote<History>("/projects/" + id);
  if (!data) return error ? <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice> : <Loading />;
  return <PrepareForm project={data} fixture={fixture} />;
}

export function NewAnalysis({ fixture, projectId }: { fixture: boolean; projectId?: string }) {
  return <>
    <a href={projectId ? "#/projects/" + projectId : "#/"} className="back-link"><ArrowLeft size={16} />{projectId ? "História projektu" : "Prehľad analýz"}</a>
    <div className="page-heading"><div><h1>Nová analýza</h1></div></div>
    {projectId ? <ExistingPreparation id={projectId} fixture={fixture} /> : <PrepareForm fixture={fixture} />}
  </>;
}

type Roles = { service: string; role: string };
const rolesList = [
  ["backend", "Backend"], ["database", "Databáza"], ["frontend", "Frontend"],
  ["initializer", "Inicializácia"], ["auxiliary", "Pomocná služba"],
];

function Profiles({ value, set }: { value: Profile; set: (value: Profile) => void }) {
  return <fieldset className="profile-options"><legend>Profil analýzy</legend>
    <label className={value === "full" ? "selected" : ""}>
      <input type="radio" name="profile" checked={value === "full"} onChange={() => set("full")} />
      <span><strong>Plná analýza</strong><small>Funkčné kontroly, záťaž, stabilita a zotavenie.</small></span>
    </label>
    <label className={value === "functional" ? "selected" : ""}>
      <input type="radio" name="profile" checked={value === "functional"} onChange={() => set("functional")} />
      <span><strong>Funkčné overenie</strong><small>Čistý štart, readiness, prihlásenie a dáta.</small></span>
    </label>
  </fieldset>;
}

function multiline(value: string, label: string) {
  try {
    const parsed = JSON.parse(value || "[]");
    if (!Array.isArray(parsed)) throw new Error();
    return parsed as unknown[];
  } catch {
    throw new Error(label + " musí byť zapísané ako pole JSON.");
  }
}

function list(value: string) {
  return value.split(",").map((part) => part.trim()).filter(Boolean);
}

function formatArray(value: unknown[] | undefined) {
  return value?.length ? JSON.stringify(value, null, 2) : "";
}

function AdapterForm({ preparation }: { preparation: Preparation }) {
  const found = preparation.discovery!;
  const original = preparation.adapter;
  const [profile, setProfile] = useState<Profile>("full");
  const firstFile = found.compose_files[0];
  const [composeFiles, setComposeFiles] = useState(
    original?.compose.files.filter((name) => found.compose_files.includes(name)) ?? (firstFile ? [firstFile] : []),
  );
  const [directory, setDirectory] = useState(original?.compose.directory ?? (firstFile.includes("/") ? firstFile.slice(0, firstFile.lastIndexOf("/")) : "."));
  const [env, setEnv] = useState<Adapter["compose"]["env_files"]>(
    original?.compose.env_files.filter(({ example }) => found.env_examples.includes(example))
    ?? found.env_examples.filter((path) => path === ".env.example" || path === directory + "/.env.example")
      .slice(0, 1).map((example) => ({ example, target: example.replace(/\.example$/, "") })),
  );
  const [roles, setRoles] = useState<Roles[]>(original ? Object.entries(original.compose.roles).map(([service, role]) => ({ service, role })) : [
    { service: "", role: "backend" }, { service: "", role: "database" },
  ]);
  const [mode, setMode] = useState(original?.login.mode ?? "bearer");
  const [reuse, setReuse] = useState(Boolean(preparation.saved_adapter_id));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const get = (name: string) => String(values.get(name) ?? "").trim();
    setError("");
    setBusy(true);
    try {
      const services = roles.filter(({ service }) => service.trim()).map(({ service, role }) => [service.trim(), role] as const);
      if (!composeFiles.length) throw new Error("Vyber aspoň jeden Compose súbor.");
      if (new Set(services.map(([service]) => service)).size !== services.length) throw new Error("Každá Compose služba môže mať iba jednu rolu.");
      const adapter: Adapter = {
        schema_version: 1, scenario_id: get("scenario"),
        compose: { files: composeFiles, directory, env_files: env, roles: Object.fromEntries(services) },
        port: Number(get("port")),
        readiness: {
          path: get("readiness"), status: Number(get("readiness_status")),
          assertions: multiline(get("assertions"), "Očakávania pre readiness"),
          database_service: get("readiness_db") || undefined,
        },
        login: {
          path: get("login"), status: Number(get("login_status")), mode,
          users: reuse ? [] : multiline(get("accounts"), "Testovacie účty"),
          ...(mode === "bearer" ? { token_path: get("token_path") } : { cookie_names: list(get("cookie_names")) }),
        },
        read: {
          path: get("read"), status: Number(get("read_status")), array_path: get("array_path"),
          expected_count: Number(get("expected_count")), required_fields: list(get("required_fields")),
          expected_items: multiline(get("expected_items"), "Referenčné položky"),
          fixture_description: get("fixture_description"),
          ...(get("marker_field") ? { marker_field: get("marker_field"), marker_prefix: get("marker_prefix") } : {}),
        },
        rate_limit_notes: get("rate_limit_notes"),
      };
      const run = await api<Run>("/preparations/" + preparation.id + "/runs", {
        method: "POST", body: JSON.stringify({
          adapter, profile, reuse_accounts_from: reuse ? preparation.saved_adapter_id : null,
          preparation_minutes: get("minutes") ? Number(get("minutes")) : null,
        }),
      });
      go("runs/" + run.id);
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }
  return <section className="work-panel form-panel">
    <div className="panel-head"><h2>Adaptér projektu</h2>{original && <span className="text-xs text-muted-foreground">Predvyplnený adaptér</span>}</div>
    <form className="form-body adapter-form" onSubmit={submit}>
      <fieldset><legend>Docker Compose</legend>
        <label className="field"><span>Pracovný adresár</span><Input required value={directory} onChange={(event) => setDirectory(event.target.value)} /></label>
        <div className="selection-list" aria-label="Compose súbory">
          {found.compose_files.map((path) => <label key={path}>
            <input type="checkbox" checked={composeFiles.includes(path)} onChange={(event) => {
              setComposeFiles(event.target.checked ? [...composeFiles, path] : composeFiles.filter((item) => item !== path));
            }} /><code>{path}</code>
          </label>)}
          {composeFiles.length > 1 && <small>Poradie súborov pri spustení {composeFiles.join(" → ")}</small>}
        </div>
        {found.env_examples.length > 0 && <details open={env.length > 0}>
          <summary>Ukážkové premenné prostredia</summary>
          <div className="selection-list">{found.env_examples.map((example) => {
            const mapping = env.find((item) => item.example === example);
            return <div key={example}><label><input type="checkbox" checked={Boolean(mapping)} onChange={(event) => {
              setEnv(event.target.checked ? [...env, { example, target: example.replace(/\.example$/, "") }] : env.filter((item) => item.example !== example));
            }} /><code>{example}</code></label>
              {mapping && <Input aria-label={"Cieľový súbor pre " + example} required value={mapping.target} onChange={(event) => {
                setEnv(env.map((item) => item.example === example ? { ...item, target: event.target.value } : item));
              }} />}
            </div>;
          })}</div>
        </details>}
        <div className="field"><span>Roly služieb</span>
          {roles.map((item, index) => <div key={index} className="role-row">
            <Input placeholder="Názov služby v Compose" aria-label={"Názov služby " + (index + 1)} value={item.service}
              onChange={(event) => setRoles(roles.map((value, i) => i === index ? { ...value, service: event.target.value } : value))} />
            <select className="form-input" aria-label={"Rola služby " + (index + 1)} value={item.role}
              onChange={(event) => setRoles(roles.map((value, i) => i === index ? { ...value, role: event.target.value } : value))}>
              {rolesList.map(([name, label]) => <option key={name} value={name}>{label}</option>)}
            </select>
            <Button type="button" variant="ghost" onClick={() => setRoles(roles.filter((_, i) => i !== index))} aria-label={"Odobrať službu " + (index + 1)}>×</Button>
          </div>)}
          <button type="button" className="text-link self-start" onClick={() => setRoles([...roles, { service: "", role: "auxiliary" }])}>Pridať službu</button>
        </div>
        <label className="field"><span>Interný port backendu</span><Input name="port" type="number" min={1} max={65535} defaultValue={original?.port ?? 8080} required /></label>
      </fieldset>
      <fieldset><legend>Readiness a prihlásenie</legend>
        <div className="form-grid">
          <label className="field"><span>Readiness endpoint</span><Input name="readiness" required placeholder="/health/ready" defaultValue={original?.readiness.path} /></label>
          <label className="field"><span>Očakávaný HTTP status</span><Input name="readiness_status" type="number" min={200} max={299} defaultValue={original?.readiness.status ?? 200} required /></label>
          <label className="field"><span>Prihlasovací endpoint</span><Input name="login" required placeholder="/api/auth/login" defaultValue={original?.login.path} /></label>
          <label className="field"><span>Očakávaný HTTP status</span><Input name="login_status" type="number" min={200} max={299} defaultValue={original?.login.status ?? 200} required /></label>
          <label className="field"><span>Autentifikácia</span><select className="form-input" value={mode} onChange={(event) => setMode(event.target.value === "cookie" ? "cookie" : "bearer")}>
            <option value="bearer">Bearer token</option><option value="cookie">Session cookies</option>
          </select></label>
          {mode === "bearer" ? <label className="field"><span>Cesta k tokenu v JSON</span><Input name="token_path" defaultValue={original?.login.token_path ?? "token"} required /></label>
            : <label className="field"><span>Názvy cookies, oddelené čiarkou</span><Input name="cookie_names" defaultValue={original?.login.cookie_names?.join(", ")} required /></label>}
        </div>
        <label className="field"><span>Test výpadku databázy</span>
          <select className="form-input" name="readiness_db" defaultValue={original?.readiness.database_service ?? ""}>
            <option value="">Bez samostatnej služby</option>
            {roles.filter(({ role, service }) => role === "database" && service.trim()).map(({ service }, index) =>
              <option value={service.trim()} key={index}>{service}</option>)}
          </select>
        </label>
        <label className="field"><span>Očakávania pre readiness (JSON, voliteľné)</span>
          <textarea className="form-input mono" name="assertions" rows={3} defaultValue={formatArray(original?.readiness.assertions)} placeholder={'[{"path":"status","equals":"ready"}]'} /></label>
        {preparation.saved_adapter_id && <label className="check-line"><input type="checkbox" checked={reuse} onChange={(event) => setReuse(event.target.checked)} /> Použiť uložené testovacie účty</label>}
        {!reuse && <label className="field"><span>Syntetické testovacie účty (JSON)</span>
          <textarea className="form-input mono" name="accounts" rows={4} defaultValue={formatArray(original?.login.users)} required autoComplete="off" spellCheck={false}
            placeholder={'[{"email":"test@example.invalid","password":"testovacie-heslo"}]'} /></label>}
      </fieldset>
      <fieldset><legend>Čítacia operácia a testovacie dáta</legend>
        <div className="form-grid">
          <label className="field"><span>Čítací endpoint</span><Input name="read" required placeholder="/api/courses" defaultValue={original?.read.path} /></label>
          <label className="field"><span>Očakávaný HTTP status</span><Input name="read_status" type="number" min={200} max={299} defaultValue={original?.read.status ?? 200} required /></label>
          <label className="field"><span>Cesta k poľu v JSON</span><Input name="array_path" placeholder="Prázdne pre pole v koreni" defaultValue={original?.read.array_path} /></label>
          <label className="field"><span>Očakávaný počet položiek</span><Input name="expected_count" type="number" min={1} defaultValue={original?.read.expected_count} required /></label>
          <label className="field"><span>Povinné polia, oddelené čiarkou</span><Input name="required_fields" required defaultValue={original?.read.required_fields.join(", ")} placeholder="id, code, name" /></label>
          <label className="field"><span>Identifikátor scenára</span><Input name="scenario" required defaultValue={original?.scenario_id ?? "ais_courses_read"} /></label>
        </div>
        <label className="field"><span>Opis syntetických dát</span><Input name="fixture_description" required defaultValue={original?.read.fixture_description} /></label>
        <details>
          <summary>Ďalšie kontroly a poznámky</summary>
          <div className="form-grid">
            <label className="field"><span>Pole s identifikátorom položky</span><Input name="marker_field" defaultValue={original?.read.marker_field} /></label>
            <label className="field"><span>Očakávaná predpona</span><Input name="marker_prefix" defaultValue={original?.read.marker_prefix} /></label>
          </div>
          <label className="field"><span>Referenčné položky (JSON)</span><textarea className="form-input mono" name="expected_items" rows={3} defaultValue={formatArray(original?.read.expected_items)} /></label>
          <label className="field"><span>Poznámka k obmedzeniu požiadaviek</span><Input name="rate_limit_notes" defaultValue={original?.rate_limit_notes} /></label>
        </details>
      </fieldset>
      <Profiles value={profile} set={setProfile} />
      <label className="field"><span>Čas prípravy adaptéra v minútach (voliteľné)</span><Input name="minutes" type="number" min={0} max={1440} step="0.1" className="max-w-48" /></label>
      {error && <Notice>{error}</Notice>}
      <div className="form-actions">
        <Button disabled={busy}>{busy ? <LoaderCircle className="spin" /> : <Play />}Spustiť analýzu</Button>
      </div>
    </form>
  </section>;
}

const preparing = ({ state }: Preparation) => state === "queued" || state === "preparing";

export function PreparationView({ id }: { id: string }) {
  const { data, error, retry } = useRemote<Preparation>("/preparations/" + id, 2500, preparing);
  const automaticRun = data?.discovery?.automatic && data.state === "used" ? data.run_id : undefined;
  useEffect(() => {
    if (automaticRun) window.location.replace("#/runs/" + automaticRun);
  }, [automaticRun]);
  return <>
    <a href="#/new" className="back-link"><ArrowLeft size={16} /> Nová analýza</a>
    <div className="page-heading"><div><h1>Príprava analýzy</h1><p>{data ? data.student_name + " · " + data.path : "Načítavam stav zdrojového projektu."}</p></div></div>
    {error && <Notice>{error} <button className="text-link" onClick={retry}>Načítať znova</button></Notice>}
    {!data && !error && <Loading />}
    {data?.error && <Notice>{data.error} <a className="text-link" href="#/new">Pripraviť znova</a></Notice>}
    {data && (data.state === "queued" || data.state === "preparing") && <Loading>Načítavam repozitár a zisťujem konfiguráciu…</Loading>}
    {data?.state === "used" && data.run_id && <Button asChild><a href={"#/runs/" + data.run_id}>Otvoriť analýzu<ArrowRight /></a></Button>}
    {data?.state === "ready" && data.discovery && <>
      <div className="source-strip"><CircleCheck size={17} /><strong>Zdroj pripravený</strong><span><GitCommitHorizontal size={17} /><code>{data.commit}</code></span></div>
      {data.discovery.auto_issue && <Notice>{data.discovery.auto_issue}</Notice>}
      {data.discovery.automatic ? <details className="work-panel metric-panel">
        <summary>Rozšírené nastavenia</summary>
        <AdapterForm key={data.id} preparation={data} />
      </details> : <AdapterForm key={data.id} preparation={data} />}
    </>}
  </>;
}
