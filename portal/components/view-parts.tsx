import { CircleAlert, LoaderCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { Run } from "@/lib/portal";

export function go(path: string) {
  window.location.hash = "/" + path;
}

export function Notice({ children }: { children: React.ReactNode }) {
  return <div role="alert" className="notice"><CircleAlert size={16} /> <span>{children}</span></div>;
}

export function Loading({ children = "Načítavam údaje…" }: { children?: React.ReactNode }) {
  return <div className="loading" role="status"><LoaderCircle size={18} className="spin" />{children}</div>;
}

export function RunStatus({ run }: { run: Run | null }) {
  if (!run) return <Badge className="neutral">Bez analýzy</Badge>;
  const kind = run.state === "finished" ? run.outcome ?? "finished" : run.state;
  const tags: Record<string, [string, string]> = {
    queued: ["V rade", "neutral"], running: ["Prebieha", "active"],
    completed: ["Dokončená", "good"],
    prepared: [run.profile === "automatic" ? "Zmeraná" : run.profile === "startup" ? "Spustený v Dockeri" : "Overená", "good"],
    failed: ["Problém projektu", "bad"], unsupported: ["Nepodporovaná", "warn"],
    invalid: ["Neplatné meranie", "warn"], blocked: ["Vyžaduje úpravu vstupu", "warn"],
    interrupted: ["Prerušená", "warn"], infrastructure_error: ["Chyba infraštruktúry", "bad"],
  };
  const [label, tone] = tags[kind] ?? ["Dokončená", "neutral"];
  return <Badge className={tone}><span className="status-dot" />{label}</Badge>;
}
