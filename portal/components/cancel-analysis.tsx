"use client";

import { useState } from "react";
import { X } from "lucide-react";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button, buttonVariants } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { api, message } from "@/lib/portal";

export const canCancelAnalysis = (state: string) => ["queued", "preparing", "running"].includes(state);

export function CancelAnalysis({ endpoint, onCancelled, compact = false, group = false }: {
  endpoint: string; onCancelled: () => void; compact?: boolean; group?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const label = group ? "Zrušiť analýzu celej skupiny" : "Zrušiť analýzu";

  async function cancel() {
    setBusy(true);
    setError("");
    try {
      await api(endpoint + "/cancel", { method: "POST" });
      setOpen(false);
      onCancelled();
    } catch (problem) {
      setError(message(problem));
    } finally {
      setBusy(false);
    }
  }

  return <AlertDialog open={open} onOpenChange={(next) => {
    if (!busy) {
      setOpen(next);
      if (next) setError("");
    }
  }}>
    <AlertDialogTrigger asChild>
      <Button variant={compact ? "ghost" : "outline"} size={compact ? "xs" : "default"} className="text-destructive hover:text-destructive">
        <X aria-hidden="true" />{label}
      </Button>
    </AlertDialogTrigger>
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>{label}?</AlertDialogTitle>
        <AlertDialogDescription>
          {group
            ? "Čakajúce projekty z tejto dávky sa vyradia z fronty. Runner zastaví prípadný bežiaci projekt z tejto dávky a uprace jeho kontajnery. Hotové výsledky zostanú v histórii."
            : "Čakajúca analýza sa vyradí z fronty. Ak už beží, runner ju zastaví a uprace jej kontajnery. Predchádzajúce výsledky zostanú v histórii."}
        </AlertDialogDescription>
      </AlertDialogHeader>
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
      <AlertDialogFooter>
        <AlertDialogCancel disabled={busy}>Ponechať analýzu</AlertDialogCancel>
        <AlertDialogAction className={buttonVariants({ variant: "destructive" })} disabled={busy} onClick={(event) => {
          event.preventDefault();
          void cancel();
        }}>
          {busy && <Spinner aria-hidden="true" />}{label}
        </AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>;
}
