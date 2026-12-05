"use client";

import { useEffect, useState } from "react";
import { Activity, Clock3 } from "lucide-react";
import { Notice } from "@/components/view-parts";
import { api, message, phases, trialName, type JournalEntry, type JournalPage, type RunDetail } from "@/lib/portal";

export const runPollInterval = 3800;

const clock = new Intl.DateTimeFormat("sk-SK", {
  hour: "2-digit", minute: "2-digit", second: "2-digit", timeZone: "Europe/Bratislava",
});

function duration(milliseconds: number) {
  const total = Math.max(0, Math.floor(milliseconds / 1000));
  const minutes = Math.floor(total / 60) % 60;
  const seconds = total % 60;
  const hours = Math.floor(total / 3600);
  return hours ? `${hours} h ${minutes} min` : minutes ? `${minutes} min ${seconds} s` : `${seconds} s`;
}

function useRunClock(observedAt: string, active: boolean) {
  const [tick, setTick] = useState<{ sample: string; stamp: number } | null>(null);
  useEffect(() => {
    if (!active) return;
    const observed = Date.parse(observedAt);
    const received = performance.now();
    const timer = setInterval(() => setTick({
      sample: observedAt, stamp: observed + performance.now() - received,
    }), 1000);
    return () => clearInterval(timer);
  }, [observedAt, active]);
  return tick?.sample === observedAt ? tick.stamp : Date.parse(observedAt);
}

const stepLabel = (phase: string, task: string | null, attempt: number | null, startup: boolean) => {
  const label = phases[phase] ?? phase;
  return task ? `${label} · ${trialName(task, startup)}${attempt && attempt > 1 ? ` · pokus ${attempt}` : ""}` : label;
};

export function RunProgress({ run, progress }: { run: RunDetail; progress: NonNullable<RunDetail["progress"]> }) {
  const queued = run.state === "queued";
  const running = run.state === "running";
  const { task, attempt, percent, eta, phase_eta, observed_at } = progress;
  const now = useRunClock(observed_at, queued || running);
  const elapsed = run.started_at ? (run.finished_at ? Date.parse(run.finished_at) : now) - Date.parse(run.started_at) : null;
  const remaining = running && eta ? Date.parse(eta) - now : 0;
  const phaseRemaining = running && phase_eta ? Date.parse(phase_eta) - now : 0;
  if (queued) {
    return <div className="phase-strip"><Clock3 size={17} /> Čaká na voľný runner · {duration(now - Date.parse(run.created_at))}</div>;
  }
  const label = run.phase && stepLabel(run.phase, task, attempt, run.profile === "startup" || run.profile === "automatic");
  const lastPhase = !running && percent < 100;
  return <div className="run-progress">
    {label && (running || lastPhase) ? <p role={running ? "status" : undefined}>
      <Activity size={17} /> {lastPhase ? "Posledná fáza · " : ""}{label}
    </p> : null}
    {running || percent > 0 ? <div className="run-progress-meter">
      <progress value={percent} max={100} aria-label="Orientačný priebeh analýzy" />
      <strong>{percent} %</strong>
    </div> : null}
    <div className="run-progress-times">
      {elapsed !== null ? <span>Uplynulo <strong>{duration(elapsed)}</strong></span> : null}
      {remaining > 0 ? <span>Odhad do konca <strong>{duration(remaining)}</strong></span> : null}
      {phaseRemaining > 0 ? <span>Odhad do konca fázy <strong>{duration(phaseRemaining)}</strong></span> : null}
    </div>
  </div>;
}

const diagnostics: Record<string, string> = {
  build_done: "Krok buildu dokončený", build_cached: "Krok buildu načítaný z cache",
  build_error: "Chyba v kroku buildu", build_canceled: "Krok buildu zrušený",
  build_timeout: "Časový limit Docker buildu", build_exit: "Návratový kód Docker buildu",
  service_refused: "Služba hlásila odmietnuté spojenie", service_timeout: "Služba hlásila časový limit",
  service_traceback: "Výskyty Python traceback v službe", service_oom: "Služba prekročila limit pamäte",
  service_exit: "Návratový kód služby", k6_exit: "Návratový kód k6",
  k6_setup_http_429: "HTTP 429 počas prípravy k6", k6_setup_timeouts: "Timeouty počas prípravy k6",
  k6_http_429: "HTTP 429 počas merania", k6_http_5xx: "HTTP 5xx počas merania",
  k6_timeouts: "Timeouty počas merania",
};

const trialStatus: Record<string, string> = {
  completed: "dokončený", failed: "neúspešný", invalid: "neplatný",
  unsupported: "nepodporovaný", blocked: "zablokovaný", interrupted: "prerušený",
};

function useJournal(runId: string) {
  const [entries, setEntries] = useState<JournalEntry[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let cursor = 0;
    async function read() {
      try {
        const page = await api<JournalPage>(`/runs/${runId}/journal?after=${cursor}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        cursor = page.cursor;
        if (page.events.length) setEntries((previous) => [...previous, ...page.events]);
        setError("");
        setLoading(false);
        if (page.more || page.active) timer = setTimeout(read, page.more ? 0 : runPollInterval);
      } catch (problem) {
        if (controller.signal.aborted) return;
        setError(message(problem));
        timer = setTimeout(read, runPollInterval);
      }
    }
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [runId]);
  return { entries, error, loading };
}

function timestamp(at: string) {
  return <time dateTime={at}>{clock.format(new Date(at))}</time>;
}

export function RunJournal({ runId, startedAt, startup }: { runId: string; startedAt: string | null; startup: boolean }) {
  const { entries, error, loading } = useJournal(runId);
  const steps = entries.filter((entry) => entry.kind !== "diagnostic");
  const technical = entries.filter((entry) => entry.kind === "diagnostic");
  return <section className="work-panel metric-panel run-journal">
    <div className="panel-head"><h2>Denník analýzy</h2></div>
    {error ? <div className="px-5 pt-4"><Notice>{error}</Notice></div> : null}
    {startedAt || steps.length ? <ol className="journal-list">
      {startedAt ? <li>{timestamp(startedAt)} <span>{phases.source}</span></li> : null}
      {steps.map((entry) => <li key={entry.seq}>{timestamp(entry.at)}
        <span>{entry.kind === "trial" && entry.task
          ? `${trialName(entry.task, startup)} · pokus ${entry.attempt} ${trialStatus[entry.status] ?? entry.status}`
          : stepLabel(entry.phase, entry.task, entry.attempt, startup)}</span>
      </li>)}
    </ol> : !error ? <p className="px-5 py-4">{loading ? "Načítava sa denník…" : "Zatiaľ bez udalostí."}</p> : null}
    <details>
      <summary><strong>Technické výňatky</strong><span>Dostupné 30 dní</span></summary>
      {technical.length ? <ul className="journal-list technical-journal">
        {technical.map((entry) => <li key={entry.seq}>{timestamp(entry.at)} <div>
          <strong>{diagnostics[entry.code]}</strong>{entry.value !== null ? ` · ${entry.value}` : ""}
          <small>{stepLabel(entry.phase, entry.task, entry.attempt, startup)}</small>
        </div></li>)}
      </ul> : <p className="px-5 pb-4 text-muted-foreground">Žiadne dostupné výňatky.</p>}
    </details>
  </section>;
}
