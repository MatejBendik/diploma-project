"use client";

import { useState } from "react";
import { Square } from "lucide-react";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button, buttonVariants } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { api, message } from "@/lib/portal";

export const canCancelAnalysis = (state: string) => ["queued", "preparing", "running"].includes(state);

export function CancelAnalysis({ endpoint, onCancelled, compact = false }: {
  endpoint: string; onCancelled: () => void; compact?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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
        <Square aria-hidden="true" /> Zrušiť analýzu
      </Button>
    </AlertDialogTrigger>
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>Zrušiť analýzu?</AlertDialogTitle>
        <AlertDialogDescription>
          Čakajúca analýza sa vyradí z fronty. Ak už beží, runner ju zastaví a uprace jej kontajnery. Predchádzajúce výsledky zostanú v histórii.
        </AlertDialogDescription>
      </AlertDialogHeader>
      {error && <p className="text-sm text-destructive" role="alert">{error}</p>}
      <AlertDialogFooter>
        <AlertDialogCancel disabled={busy}>Ponechať analýzu</AlertDialogCancel>
        <AlertDialogAction className={buttonVariants({ variant: "destructive" })} disabled={busy} onClick={(event) => {
          event.preventDefault();
          void cancel();
        }}>
          {busy && <Spinner aria-hidden="true" />}Zrušiť analýzu
        </AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>;
}
