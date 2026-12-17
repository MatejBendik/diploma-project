"use client";

import { ArrowRight, ArrowUpRight, History, Trophy } from "lucide-react";
import { StudentProfile } from "@/components/course";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { EmptyState, Loading, PageHeading, RetryNotice, RunStatus } from "@/components/view-parts";
import { date, useRemote, type CourseGroup, type RunSummary } from "@/lib/portal";

type Counts = { measured: number; total: number };
type Summary = Counts & {
  groups: (CourseGroup & Counts)[];
  recent: (RunSummary & { student: string; group: string; finished_at: string })[];
};

export function CourseHome() {
  const { data, error, retry } = useRemote<Summary>("/course/summary", 60_000);
  if (error) return <RetryNotice error={error} retry={retry} />;
  if (!data) return <Loading />;
  if (!data.groups.length) return <StudentProfile />;

  const { measured, total, groups, recent } = data;
  const percent = total ? Math.round(100 * measured / total) : 0;
  const best = groups[0].measured;
  const leaders = groups.filter(group => best > 0 && group.measured === best);
  return <>
    <PageHeading title="Prehľad predmetu PSI" description="Akademický rok 2026/2027">
      <Button asChild><a href="#/course/groups">Cvičebné skupiny <ArrowRight aria-hidden="true" /></a></Button>
    </PageHeading>
    <Card className="grid gap-6 p-5 sm:p-7 md:grid-cols-2 md:items-center">
      <section className="flex items-center gap-5">
        <div className="relative grid size-24 shrink-0 place-items-center sm:size-28">
          <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90 text-primary" aria-hidden="true">
            <circle cx="50" cy="50" r="44" stroke="currentColor" fill="none" strokeWidth="9" opacity=".12" />
            <circle cx="50" cy="50" r="44" stroke="currentColor" fill="none" strokeWidth="9"
              pathLength="100" strokeDasharray={`${total ? 100 * measured / total : 0} 100`}
              className="motion-safe:transition-[stroke-dasharray] motion-safe:duration-500" />
          </svg>
          <span className="text-xl font-semibold tracking-tight tabular-nums">{percent} %</span>
        </div>
        <div>
          <h2 className="text-sm font-medium text-muted-foreground">Zmerané projekty</h2>
          <p className="my-1 text-3xl font-semibold tracking-tight tabular-nums sm:text-4xl">{measured} <span className="text-xl font-normal text-muted-foreground">z {total}</span></p>
          <p className="text-sm text-muted-foreground">Počet skupín {groups.length}</p>
        </div>
      </section>
      <section className="min-w-0 border-t pt-5 md:border-t-0 md:border-l md:pt-0 md:pl-7">
        <h2 className="mb-2 flex items-center gap-2 text-sm font-medium text-muted-foreground">
          <Trophy className="size-4 text-primary" aria-hidden="true" /> Najviac zmeraných projektov
        </h2>
        {leaders.length ? leaders.map(group => <a key={group.id} href={`#/course/groups/${group.id}`}
          className="ui-link flex items-center justify-between gap-3 py-1 text-lg font-semibold tracking-tight">
          {group.name}<span className="flex shrink-0 items-center gap-2 text-primary tabular-nums">{group.measured}<ArrowUpRight className="size-4" aria-hidden="true" /></span>
        </a>) : <p className="text-sm">Zatiaľ sa nepodarilo zmerať žiadny projekt.</p>}
      </section>
    </Card>
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card className="min-w-0 gap-0 py-0">
        <CardHeader className="border-b px-5 py-5">
          <CardTitle><h2>Výsledky skupín</h2></CardTitle>
          <p className="text-sm text-muted-foreground">Zmerané projekty z celkového počtu študentov</p>
        </CardHeader>
        <ul className="divide-y">
          {groups.map(group => <li key={group.id}>
            <a className="block space-y-2 px-5 py-4 text-sm transition-colors hover:bg-accent/60" href={`#/course/groups/${group.id}`}>
              <div className="flex items-center justify-between gap-2 font-medium">
                {group.name}
                <span className="shrink-0 tabular-nums">{group.measured} <span className="text-muted-foreground">/ {group.total}</span></span>
              </div>
              <Progress aria-label={group.name} className="h-1.5" value={group.total ? 100 * group.measured / group.total : 0} />
            </a>
          </li>)}
        </ul>
      </Card>
      <Card className="min-w-0 gap-0 py-0">
        <CardHeader className="border-b px-5 py-5">
          <CardTitle><h2>Posledné analýzy</h2></CardTitle>
          <p className="text-sm text-muted-foreground">Podľa času dokončenia</p>
        </CardHeader>
        {recent.length ? <ul className="divide-y">
          {recent.map(run => <li key={run.id}>
            <a href={`#/runs/${run.id}`} className="flex flex-wrap items-center justify-between gap-2 px-5 py-4 text-sm transition-colors hover:bg-accent/60">
              <div className="min-w-0 space-y-1">
                <p className="font-medium">{run.student}</p>
                <p className="text-xs text-muted-foreground">{run.group}</p>
              </div>
              <div className="flex flex-col items-start gap-1 sm:items-end">
                <RunStatus run={run} />
                <time dateTime={run.finished_at} className="text-xs text-muted-foreground tabular-nums">{date(run.finished_at)}</time>
              </div>
            </a>
          </li>)}
        </ul> : <EmptyState icon={<History />} title="Zatiaľ bez výsledkov" description="Tu sa zobrazia dokončené analýzy." />}
      </Card>
    </div>
  </>;
}
