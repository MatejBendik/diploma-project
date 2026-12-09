import type { ComponentProps, ReactNode } from "react";
import { ArrowLeft, ArrowUpRight, CircleAlert, HistoryIcon, Info, Search } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList } from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { date, phases, profile, type Run, type RunSummary } from "@/lib/portal";
import { cn } from "@/lib/utils";

export function go(path: string) {
  window.location.hash = "/" + path;
}

export function PageHeading({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-end">
    <div className="min-w-0 space-y-2">
      <h1 className="text-[1.875rem] leading-tight font-semibold tracking-[-0.035em] break-words md:text-[2.125rem]">{title}</h1>
      {description && <p className="max-w-prose text-sm leading-relaxed wrap-anywhere text-muted-foreground">{description}</p>}
    </div>
    {children}
  </div>;
}

export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return <Breadcrumb>
    <BreadcrumbList>
      <BreadcrumbItem>
        <BreadcrumbLink href={href} className="inline-flex min-h-8 items-center gap-2 rounded-sm focus-visible:outline-2 focus-visible:outline-ring">
          <ArrowLeft className="size-4 shrink-0" aria-hidden="true" />{children}
        </BreadcrumbLink>
      </BreadcrumbItem>
    </BreadcrumbList>
  </Breadcrumb>;
}

export function Notice({ children, error = true }: { children: ReactNode; error?: boolean }) {
  return <Alert variant={error ? "destructive" : "default"} role={error ? "alert" : "status"} className="bg-card">
    {error ? <CircleAlert aria-hidden="true" /> : <Info aria-hidden="true" />}
    <AlertDescription className="flex flex-wrap items-center gap-x-3 gap-y-1 text-inherit">{children}</AlertDescription>
  </Alert>;
}

export function RetryNotice({ error, retry }: { error: string; retry: () => void }) {
  return <Notice>{error}<Button onClick={retry} variant="outline" size="sm">Načítať znova</Button></Notice>;
}

export function Loading({ children = "Načítavam údaje…" }: { children?: ReactNode }) {
  return <Card className="gap-4 px-5 py-5" role="status" aria-busy="true">
    <p className="text-sm text-muted-foreground">{children}</p>
    <Skeleton className="h-4 w-2/3" aria-hidden="true" />
    <Skeleton className="h-4 w-1/2" aria-hidden="true" />
  </Card>;
}

export function EmptyState({ title, description, icon }: { title: string; description?: string; icon: ReactNode }) {
  return <Empty className="min-h-40 px-4 py-8 md:p-8">
    <EmptyHeader>
      <EmptyMedia variant="icon">{icon}</EmptyMedia>
      <EmptyTitle>{title}</EmptyTitle>
      {description && <EmptyDescription>{description}</EmptyDescription>}
    </EmptyHeader>
  </Empty>;
}

export function SearchField({ className, ...props }: ComponentProps<typeof InputGroupInput>) {
  return <InputGroup className={cn("bg-card shadow-none", className)}>
    <InputGroupInput type="search" {...props} />
    <InputGroupAddon><Search aria-hidden="true" /></InputGroupAddon>
  </InputGroup>;
}

const statusColors = {
  neutral: "bg-muted text-muted-foreground",
  active: "bg-pending-surface text-pending-ink",
  good: "bg-positive-surface text-positive-ink",
  bad: "bg-danger-surface text-danger-ink",
  warn: "bg-warning-surface text-warning-ink",
};

export function StatusBadge({ children, tone = "neutral" }: { children: ReactNode; tone?: keyof typeof statusColors }) {
  return <Badge variant="secondary" className={cn("gap-1.5 border-0 font-medium", statusColors[tone])}>
    <span className="size-1.5 shrink-0 rounded-full bg-current" aria-hidden="true" />{children}
  </Badge>;
}

export function RunStatus({ run }: { run: RunSummary | null }) {
  if (!run) return <StatusBadge>Bez analýzy</StatusBadge>;
  const kind = run.state === "finished" ? run.outcome ?? "finished" : run.state;
  const tags: Record<string, [string, keyof typeof statusColors]> = {
    queued: ["V rade", "neutral"], preparing: ["Pripravuje sa", "active"], running: ["Prebieha", "active"],
    cancelling: ["Ruší sa", "warn"], cancelled: ["Zrušená", "neutral"], expired: ["Príprava vypršala", "warn"], ready: ["Vyžaduje prípravu", "warn"],
    completed: ["Dokončená", "good"],
    prepared: [run.profile === "automatic" ? "Zmeraná" : run.profile === "startup" ? "Spustený v Dockeri" : "Overená", "good"],
    failed: ["Problém projektu", "bad"], preparation_failed: ["Príprava zlyhala", "bad"], unsupported: ["Nepodporovaná", "warn"],
    invalid: ["Neplatné meranie", "warn"], blocked: ["Vyžaduje úpravu vstupu", "warn"],
    interrupted: ["Prerušená", "warn"], infrastructure_error: ["Chyba infraštruktúry", "bad"],
  };
  const [label, tone] = tags[kind] ?? ["Dokončená", "neutral"];
  return <StatusBadge tone={tone}>{label}</StatusBadge>;
}

export function RunHistory({ runs, pending = false, showPhase = false }: { runs: Run[]; pending?: boolean; showPhase?: boolean }) {
  return <Card className="gap-0 py-0">
    <CardHeader className="border-b px-4 py-4 sm:px-5">
      <CardTitle><h2>História analýz</h2></CardTitle>
    </CardHeader>
    {pending || !runs.length ? <EmptyState icon={<HistoryIcon aria-hidden="true" />}
      title={pending ? "Výsledky čakajú na preverenie" : "Zatiaľ bez výsledkov"}
      description={pending ? "Staršie výsledky sa zobrazia po overení priradenia projektu." : undefined} /> : <Table>
      <TableHeader className="bg-muted/55">
        <TableRow><TableHead className="pl-4 sm:pl-5">Zaradenie</TableHead><TableHead className="hidden sm:table-cell">Analýza</TableHead>
          <TableHead className="hidden md:table-cell">Commit</TableHead><TableHead>Stav</TableHead><TableHead className="w-12"><span className="sr-only">Detail</span></TableHead></TableRow>
      </TableHeader>
      <TableBody>{runs.map((run) => <TableRow key={run.id}>
        <TableCell className="py-2.5 pl-4 sm:pl-5">
          <a className="ui-link font-medium tabular-nums" href={`#/runs/${run.id}`}>{date(run.created_at)}</a>
          <span className="mt-1 block text-xs text-muted-foreground sm:hidden">{profile(run.profile)}</span>
        </TableCell>
        <TableCell className="hidden sm:table-cell">
          {profile(run.profile)}
          {showPhase && run.phase && <span className="block text-xs text-muted-foreground">{phases[run.phase]}</span>}
        </TableCell>
        <TableCell className="hidden md:table-cell"><code className="commit-hash" title={run.commit}>{run.commit.slice(0, 9)}</code></TableCell>
        <TableCell><RunStatus run={run} /></TableCell>
        <TableCell className="pr-3 sm:pr-4"><Button asChild size="icon-sm" variant="ghost">
          <a href={`#/runs/${run.id}`} aria-label={`Detail analýzy z ${date(run.created_at)}`}><ArrowUpRight /></a>
        </Button></TableCell>
      </TableRow>)}</TableBody>
    </Table>}
  </Card>;
}

export function MetricStrip({ label, items }: { label: string; items: [string, ReactNode][] }) {
  return <Card className="gap-0 py-0">
    <dl aria-label={label} className="grid grid-cols-2 divide-x divide-y divide-border lg:grid-cols-4 lg:divide-y-0">
      {items.map(([name, value]) => <div key={name} className="min-w-0 px-4 py-4 sm:px-5">
        <dt className="text-xs leading-relaxed text-muted-foreground">{name}</dt>
        <dd className="mt-1 text-[1.25rem] font-semibold tracking-tight tabular-nums">{value}</dd>
      </div>)}
    </dl>
  </Card>;
}
