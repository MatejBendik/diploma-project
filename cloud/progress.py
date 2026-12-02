"""Persistence and estimates for the teacher's run detail."""
from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import select, union_all

from .contracts import AnalysisPlan, DiagnosticEvent, StageEvent
from .db import Run, RunDiagnostic, RunEvent, RunProgress

RETENTION = timedelta(days=30)
SUCCESS = ('prepared', 'completed')
PAGE_SIZE = 100


def step_percent(step, stamp):
    percent = step['percent']
    if step['duration_seconds']:
        started = datetime.fromisoformat(step['at'])
        ratio = (stamp - started).total_seconds() / step['duration_seconds']
        percent += int(max(0, min(1, ratio)) * (step['next_percent'] - percent))
    return min(99, percent)


def record_events(db, run, body, stamp):
    saved = db.get(RunProgress, run.id)
    if body.phase and (not saved or not saved.latest):
        run.phase = body.phase
    if not body.events:
        return saved.last_seq if saved else 0
    if saved is None:
        saved = RunProgress(run_id=run.id, last_seq=0, percent_floor=0)
        db.add(saved)
    for event in body.events:
        if event.seq <= saved.last_seq:
            continue
        if event.seq != saved.last_seq + 1:
            raise ValueError('Udalosti musia prísť v poradí bez medzier.')
        saved.last_seq = event.seq
        if isinstance(event, AnalysisPlan):
            if saved.protocol is not None:
                raise ValueError('Protokol behu je už uložený.')
            saved.protocol, saved.planned_seconds = event.protocol, event.planned_seconds
            continue
        data = event.model_dump(mode='json')
        if isinstance(event, DiagnosticEvent):
            db.add(RunDiagnostic(run_id=run.id, seq=event.seq, received_at=stamp, data=data))
            continue
        db.add(RunEvent(run_id=run.id, seq=event.seq, data=data))
        if isinstance(event, StageEvent):
            if saved.latest:
                saved.percent_floor = max(saved.percent_floor, step_percent(saved.latest, event.at))
            saved.latest = data
            run.phase = event.phase
    return saved.last_seq


def estimates(db, run, saved, stamp):
    if run.state != 'running' or not saved or not saved.latest:
        return None, None
    step = saved.latest
    step_started = datetime.fromisoformat(step['at'])
    phase_end = (step_started + timedelta(seconds=step['duration_seconds'])
                 if step['duration_seconds'] else None)
    history = db.execute(select(Run.started_at, Run.finished_at, RunProgress.planned_seconds)
                         .join(RunProgress, RunProgress.run_id == Run.id).where(
        Run.id != run.id, Run.project_id == run.project_id, Run.profile == run.profile,
        Run.state == 'finished', Run.outcome.in_(SUCCESS), RunProgress.protocol == saved.protocol,
        Run.started_at.is_not(None), Run.finished_at.is_not(None), RunProgress.planned_seconds.is_not(None),
    ).order_by(Run.finished_at.desc()).limit(12)).all() if saved.protocol else []
    run_end = None
    if len(history) >= 3:
        overhead = median(max(0, (end - start).total_seconds() - planned) for start, end, planned in history)
        planned = saved.planned_seconds
        nominal = run.started_at + timedelta(seconds=planned + overhead)
        earliest = step_started + timedelta(seconds=max(0, planned - step['planned_before']))
        run_end = max(nominal, earliest)
    return (run_end if run_end and run_end > stamp else None,
            phase_end if phase_end and phase_end > stamp else None)


def progress_data(db, run, stamp):
    saved = db.get(RunProgress, run.id)
    step = saved.latest if saved else None
    until = run.finished_at or stamp
    percent = max(saved.percent_floor, step_percent(step, until)) if step else 0
    if run.outcome in SUCCESS:
        percent = 100
    eta, phase_eta = estimates(db, run, saved, stamp)
    return {
        'percent': percent, 'task': step['task'] if step else None,
        'attempt': step['attempt'] if step else None, 'eta': eta, 'phase_eta': phase_eta,
        'observed_at': stamp,
    }


def journal_page(db, run_id, after, stamp):
    events = union_all(
        select(RunEvent.seq, RunEvent.data).where(RunEvent.run_id == run_id, RunEvent.seq > after),
        select(RunDiagnostic.seq, RunDiagnostic.data).where(
            RunDiagnostic.run_id == run_id, RunDiagnostic.seq > after,
            RunDiagnostic.received_at > stamp - RETENTION,
        ),
    ).subquery()
    rows = db.execute(select(events.c.seq, events.c.data).order_by(events.c.seq).limit(PAGE_SIZE + 1)).all()
    page = rows[:PAGE_SIZE]
    return {'events': [row.data for row in page], 'cursor': page[-1].seq if page else after,
            'more': len(rows) > PAGE_SIZE}
