"use client";

import { useEffect, useState } from "react";

export type Session = { fixture_only: boolean; gitlab?: { name: string; username: string } };
export type Profile = "automatic" | "full" | "functional" | "startup";
export type Project = { id: string; url: string; path: string; student_name: string };
export type Run = {
  id: string; project_id: string; commit: string; profile: Profile;
  state: string; phase: string | null; outcome: string | null; error: string | null;
  created_at: string; started_at: string | null; finished_at: string | null;
};
export type Dashboard = {
  projects: (Project & { latest_run: Run | null })[];
  counts: { running: number; queued: number; finished: number };
  operations: {
    runner_online: boolean; runner_free_bytes: number | null; portal_free_bytes: number;
    oldest_queued_at: string | null; last_seen: string | null;
  };
};
export type History = Project & { runs: Run[] };
export type CourseGroup = { id: number; name: string };
export type Artifact = { gitlab_id: number; path: string; student_name: string; web_url: string };
export type ArtifactHistory = Artifact & { runs: Run[]; history_pending: boolean };
export type MainCommit = { sha: string; title: string; date: string; web_url: string };
export type CommitSnapshot = { state: "available" | "no_main" | "unavailable"; main: MainCommit | null };
export type AnalysisActivity = {
  issue?: string | null;
  id: string; run_id: string | null; state: string; phase: string | null; percent: number | null;
};
export type RunSummary = Pick<Run, "id" | "state" | "outcome" | "profile">;
export type RosterProject = Artifact & { activity: AnalysisActivity | null; latest_result: RunSummary | null; history_pending: boolean };
export type GroupProgress = {
  id: string | null; state: "running" | "cancelling"; started_at: string; observed_at: string;
  eta: string | null; total: number | null; remaining: number;
};
export type GroupRosterData = { name: string; can_clone: boolean; projects: RosterProject[]; batch: GroupProgress | null };
export type GroupAdmission = {
  batch_id: string | null;
  projects: { gitlab_id: number; state: "queued" | "already_active" | "no_main" | "unavailable" | "history_pending" }[];
};
export type Criterion = { label: string; status: string; status_label: string; reason: string; evidence: string[] };
export type Metric = {
  phase: string; status: string; successful_rps: number | null; latency_p95_ms: number | null;
  requested_rps?: number | null; achieved_rps?: number | null; duration_seconds?: number | null;
  latency_median_ms?: number | null; successes?: number | null; errors?: number | null; error_rate?: number | null;
  dropped_iterations?: number | null; http_received_bytes?: number | null; http_sent_bytes?: number | null;
  quality_reasons?: string[];
  http_429?: number | null; http_5xx?: number | null; content_errors?: number | null;
  other_http_errors?: number | null; timeouts?: number | null; requests?: number | null;
};
export type Resource = {
  phase: string; role: string; cpu_percent_mean: number | null;
  working_set_bytes_mean: number | null; working_set_bytes_max: number | null;
  cpu_percent_max?: number | null; cpu_seconds_delta?: number | null;
  rx_bytes_delta?: number | null; tx_bytes_delta?: number | null; sample_count?: number | null; telemetry_errors?: number | null;
};
export type Result = {
  analyzer_version: string; fingerprint: string; quick: boolean; processing_seconds: number;
  compliance: { confirmed_percent: number | null; verification_percent: number | null; possible_percent: number | null };
  criteria: Record<string, Criterion>;
  trials: {
    task: string; attempt: number; elapsed_seconds: number; status: string;
    build_seconds?: number | null; startup_seconds?: number | null; measurement_seconds?: number | null;
    failure_stage: string | null; phases: Metric[]; resources: Resource[];
    load_target?: string | null; load_issue?: string | null;
  }[];
  environment: Record<string, string | number | null>;
};
export type RunDetail = Run & {
  project: Project; result: Result | null; preparation_minutes: number | null;
  gitlab_id?: number; viewer?: "teacher" | "student";
  progress: { percent: number; task: string | null; attempt: number | null; eta: string | null;
    phase_eta: string | null; observed_at: string } | null;
};
export type JournalEntry = {
  seq: number; at: string; phase: string; task: string | null; attempt: number | null;
} & (
  { kind: "stage" } | { kind: "trial"; status: string } |
  { kind: "diagnostic"; code: string; value: number | null }
);
export type JournalPage = { events: JournalEntry[]; cursor: number; more: boolean; active: boolean };
export type Adapter = {
  schema_version: 1;
  scenario_id: string;
  compose: {
    files: string[]; directory: string; roles: Record<string, string>;
    env_files: { example: string; target: string }[];
  };
  port: number;
  readiness: { path: string; status: number; assertions: unknown[]; database_service?: string };
  login: { path: string; status: number; mode: "bearer" | "cookie"; token_path?: string; cookie_names?: string[]; users: unknown[] };
  read: {
    path: string; status: number; array_path: string; expected_count: number;
    required_fields: string[]; expected_items: unknown[]; fixture_description: string;
    marker_field?: string; marker_prefix?: string;
  };
  rate_limit_notes?: string;
};
export type Preparation = {
  id: string; url: string; path: string; student_name: string; state: string; fixture: boolean;
  commit: string | null; error: string | null;
  discovery: { compose_files: string[]; env_examples: string[]; automatic?: boolean; auto_issue?: string | null } | null;
  adapter?: Adapter; saved_adapter_id?: string; run_id?: string; gitlab_id?: number;
};

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function request(path: string, options: RequestInit = {}) {
  let response: Response;
  try {
    response = await fetch("/api" + path, {
      cache: "no-store", ...options,
      headers: options.body ? { "Content-Type": "application/json", ...options.headers } : options.headers,
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error("Portál je dočasne nedostupný. Skús to znova.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    if (response.status === 401 && !["/login", "/session"].includes(path)) {
      window.dispatchEvent(new Event("mais-session-expired"));
    }
    throw new ApiError(typeof data?.detail === "string" ? data.detail : "Požiadavku sa nepodarilo dokončiť.", response.status);
  }
  return response;
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await request(path, options);
  return response.json().catch(() => null) as Promise<T>;
}

export async function downloadCsv(path: string, filename: string) {
  const response = await request(path);
  if (!response.headers.get("content-type")?.startsWith("text/csv")) {
    throw new Error("Výsledky sa nepodarilo stiahnuť.");
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export function useRemote<T>(path: string, interval = 0, keepPolling?: (value: T) => boolean) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [completedRetry, setCompletedRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      let active = true;
      try {
        const result = await api<T>(path, { signal: controller.signal });
        if (controller.signal.aborted) return;
        active = keepPolling?.(result) ?? true;
        setData(result);
        setError("");
      } catch (problem) {
        if (controller.signal.aborted) return;
        setError(message(problem));
      } finally {
        if (!controller.signal.aborted) setCompletedRetry(retry);
      }
      if (interval && active) timer = setTimeout(load, interval);
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [path, interval, keepPolling, retry]);
  return { data, error, refreshing: completedRetry !== retry, retry: () => setRetry((current) => current + 1) };
}

export function duration(milliseconds: number) {
  const total = Math.max(0, Math.floor(milliseconds / 1000));
  const minutes = Math.floor(total / 60) % 60;
  const seconds = total % 60;
  const hours = Math.floor(total / 3600);
  return hours ? `${hours} h ${minutes} min` : minutes ? `${minutes} min ${seconds} s` : `${seconds} s`;
}

export function useRunClock(observedAt: string, active: boolean) {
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

export function message(error: unknown) {
  return error instanceof Error ? error.message : "Požiadavku sa nepodarilo dokončiť.";
}

const dates = new Intl.DateTimeFormat("sk-SK", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Bratislava" });
const decimals = new Intl.NumberFormat("sk-SK", { maximumFractionDigits: 1 });
const relativeDates = new Intl.RelativeTimeFormat("sk-SK", { numeric: "always" });
const relativeUnits: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 365 * 24 * 60 * 60],
  ["month", 30 * 24 * 60 * 60],
  ["day", 24 * 60 * 60],
  ["hour", 60 * 60],
  ["minute", 60],
];

export const date = (value: string | null) => value ? dates.format(new Date(value)) : "—";

export function relativeDate(value: string, now = Date.now()) {
  const seconds = (Date.parse(value) - now) / 1000;
  if (!Number.isFinite(seconds)) return "—";
  if (Math.abs(seconds) < 5) return "práve teraz";
  const [unit, size] = relativeUnits.find(([, size]) => Math.abs(seconds) >= size) ?? ["second", 1];
  return relativeDates.format(Math.trunc(seconds / size), unit);
}

export const number = (value: number | null | undefined) => value == null ? "—" : decimals.format(value);
export const gib = (value: number | null) => value == null ? "—" : number(value / 1024 ** 3) + " GiB";
export const profile = (value: Profile) => ({
  automatic: "Automatická dynamická analýza", full: "Plná analýza", functional: "Funkčné overenie", startup: "Docker overenie",
})[value];
export const phases: Record<string, string> = {
  source: "Overenie zdroja", preflight: "Príprava analyzátora", configuration: "Kontrola konfigurácie",
  build: "Zostavenie obrazov", startup: "Spustenie služieb", readiness: "Kontrola pripravenosti",
  functional: "Funkčné kontroly", idle: "Meranie v pokoji", generator: "Príprava generátora záťaže",
  load: "Záťažové meranie", soak: "Meranie stability", recovery: "Zotavenie",
  recovery_check: "Overenie po zotavení", database_probe: "Skúška výpadku databázy",
  cleanup: "Upratanie pracovného prostredia",
  collecting: "Uloženie výsledku",
};
export const trialName = (task: string, startup = false) => task === "preflight" ? (startup ? "Overenie štartu" : "Funkčné kontroly")
  : task === "soak" ? "Stabilita a zotavenie" : "Záťaž " + task.replace("stages-", "");
export const phaseName = (phase: string) => phase.startsWith("load_") ? phase.slice(5) + " pož./s"
  : ({ idle: "Pokoj", warmup: "Zahrievanie", soak: "Stabilita", recovery: "Zotavenie" } as Record<string, string>)[phase] ?? phase;
