"""Lightweight timing reports from checkpoints; never controls the benchmark."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import statistics
import tempfile
import time
from zoneinfo import ZoneInfo

from .core import write_csv
from ..paths import OUTPUT_ROOT, RESULTS_ROOT

LOCAL_ZONE = ZoneInfo('Europe/Bratislava')
BEGIN = '<!-- performance-followup-timing:start -->'
END = '<!-- performance-followup-timing:end -->'


def timestamp(value):
    if value in (None, ''):
        return None
    return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()


def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat() if epoch is not None else None


def load_json(path):
    return json.loads(path.read_text()) if path.exists() else {}


def attempt_start(path):
    """The runner names each attempt with time.time_ns() before Docker setup."""
    try:
        return int(path.name.rsplit('-', 1)[1]) / 1_000_000_000
    except (IndexError, ValueError):
        return None


def timing_rows(root, scope, now):
    attempts = {}
    for path in (root/'checkpoints').glob('*.json'):
        checkpoint = load_json(path)
        for attempt in checkpoint.get('attempts', []):
            attempts[attempt['run_directory']] = (checkpoint['case'], attempt)
    rows = []
    for directory in sorted((root/'runs').glob('*/*')):
        start = attempt_start(directory)
        if start is None:
            continue
        relative = str(directory.relative_to(root))
        case, attempt = attempts.get(relative, ({'case_id': directory.parent.name}, {}))
        end = timestamp(attempt.get('completed_at'))
        protocol = load_json(directory/'protocol.json')
        schedule = load_json(directory/'schedule.json')
        result = attempt.get('result', {})
        rows.append({
            'scope': scope, 'case_id': case['case_id'],
            'attempt': attempt.get('attempt', int(directory.name.split('-')[1])),
            'status': result.get('status', 'uncheckpointed'),
            'started_at_utc': iso(start), 'completed_at_utc': iso(end),
            'duration_seconds': end-start if end is not None else None,
            'age_at_report_seconds': max(0, now-start) if end is None else None,
            'warmup_start_utc': iso(schedule.get('warmup_start_epoch')),
            'load_start_utc': iso(schedule.get('load_start_epoch')),
            'scheduled_load_end_utc': iso(schedule['load_start_epoch']+protocol['measure_seconds'])
                if 'load_start_epoch' in schedule and 'measure_seconds' in protocol else None,
            'planned_idle_seconds': protocol.get('idle_seconds'),
            'planned_warmup_seconds': protocol.get('warmup_seconds'),
            'planned_load_seconds': protocol.get('measure_seconds'),
            'maximum_drain_seconds': protocol.get('drain_seconds'),
            'failure_reason': result.get('failure_reason', ''),
            'run_directory': str(directory),
        })
    return rows


def summarize(output, now=None):
    now = time.time() if now is None else now
    meta = load_json(output/'followup_metadata.json')
    active = load_json(output/'active_run.json')
    main = timing_rows(output, 'main', now)
    pilot_dir = meta.get('pilot', {}).get('directory')
    # An unapproved/older pilot is not silently selected as the accepted pilot.
    pilot_root = output/pilot_dir if pilot_dir else None
    pilot = timing_rows(pilot_root, 'pilot', now) if pilot_root else []
    pilot_result = load_json(pilot_root/'pilot_result.json') if pilot_root else {}
    checkpoints = [load_json(p) for p in (output/'checkpoints').glob('*.json')]
    counts = Counter(cp['attempts'][-1]['result']['status'] for cp in checkpoints if cp.get('attempts'))
    terminal = sum(bool(cp.get('attempts')) and
                   (cp['attempts'][-1]['result']['status']=='completed' or len(cp['attempts'])>=2)
                   for cp in checkpoints)
    planned = meta.get('planned_cases', 48)
    valid = [r['duration_seconds'] for r in main if r['status']=='completed' and r['duration_seconds'] is not None]
    typical = statistics.median(valid) if valid else None
    start = min((timestamp(r['started_at_utc']) for r in main), default=None)
    end = timestamp(meta.get('completed_at')) if meta.get('status') in ('completed', 'completed_with_limits') else None
    controller_start = timestamp(meta.get('controller_started_at'))
    stopped = meta.get('status') in ('completed', 'completed_with_limits', 'failed', 'interrupted', 'pilot_completed')
    # active_run is written on a normal stop even when completed_at is absent.
    controller_end = end or (timestamp(active.get('updated_at')) if stopped else None)
    pending = max(0, planned-terminal)
    current_id = (active.get('case') or {}).get('case_id')
    current = [r for r in main if r['case_id']==current_id and r['status']=='uncheckpointed']
    current_start = max((timestamp(r['started_at_utc']) for r in current), default=None)
    remaining = None
    if meta.get('status')=='running' and pending and typical is not None:
        # Credit elapsed time only in the currently active, uncheckpointed attempt.
        spent = max(0, now-current_start) if current_start is not None else 0
        remaining = typical*(pending-1) + max(0, typical-spent) if current_start is not None else typical*pending
    completed_attempts = [r for r in main if r['duration_seconds'] is not None]
    summary = {
        'generated_at_utc': iso(now), 'display_timezone': 'Europe/Bratislava',
        'status': meta.get('status', 'report_only'),
        'first_recorded_output_start_utc': meta.get('started_at'),
        'controller_started_at_utc': iso(controller_start),
        'controller_stopped_at_utc': iso(controller_end),
        'controller_elapsed_seconds': max(0, (controller_end or now)-controller_start) if controller_start is not None else None,
        'accepted_pilot_directory': pilot_dir,
        'accepted_pilot_started_at_utc': min((r['started_at_utc'] for r in pilot), default=None),
        'accepted_pilot_completed_at_utc': pilot_result.get('completed_at'),
        'accepted_pilot_elapsed_seconds': timestamp(pilot_result['completed_at'])-min(timestamp(r['started_at_utc']) for r in pilot)
            if pilot and pilot_result.get('completed_at') else None,
        'accepted_pilot_attempts': len(pilot),
        'accepted_pilot_valid_cases': sum(r['status']=='completed' for r in pilot),
        'main_started_at_utc': iso(start), 'main_completed_at_utc': iso(end),
        'main_elapsed_seconds': max(0, (end or controller_end or now)-start) if start is not None else None,
        'planned_cases': planned, 'finalized_cases': terminal,
        'case_status_counts': dict(counts), 'recorded_main_attempts': len(main),
        'finished_main_attempts': len(completed_attempts),
        'failed_or_limited_attempts': sum(r['status'] in ('failed', 'limited') for r in main),
        'completed_attempt_duration_median_seconds': typical,
        'completed_attempt_duration_min_seconds': min(valid) if valid else None,
        'completed_attempt_duration_max_seconds': max(valid) if valid else None,
        'finished_attempts_wall_seconds': sum(r['duration_seconds'] for r in completed_attempts),
        'failed_or_limited_attempts_wall_seconds': sum(r['duration_seconds'] for r in completed_attempts if r['status'] in ('failed','limited')),
        'valid_load_protocol_seconds': sum(r['planned_load_seconds'] or 0 for r in main if r['status']=='completed'),
        'planned_full_matrix_load_seconds': planned*meta.get('protocol', {}).get('measure_seconds', 180),
        'estimated_remaining_seconds': remaining,
        'estimated_completion_utc': iso(now+remaining) if remaining is not None else None,
        'estimate_method': 'median_completed_attempt_wall_time_crediting_elapsed_active_attempt_no_future_retries',
        'active_case_id': current_id, 'active_phase': active.get('phase'),
    }
    return summary, pilot+main


def local_time(value):
    epoch = timestamp(value)
    return datetime.fromtimestamp(epoch, LOCAL_ZONE).strftime('%d. %m. %Y %H:%M:%S %Z') if epoch is not None else '—'


def duration(value):
    if value is None:
        return '—'
    seconds = max(0, round(value))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours} h {minutes:02d} min {seconds:02d} s'


def markdown(summary):
    s = summary
    rows = [
        ('Spustenie aktuálneho riadiaceho procesu', local_time(s['controller_started_at_utc'])),
        ('Začiatok schváleného pilota', local_time(s['accepted_pilot_started_at_utc'])),
        ('Koniec schváleného pilota', local_time(s['accepted_pilot_completed_at_utc'])),
        ('Trvanie schváleného pilota vrátane opakovaní', duration(s['accepted_pilot_elapsed_seconds'])),
        ('Začiatok hlavnej matice', local_time(s['main_started_at_utc'])),
        ('Skutočný koniec hlavnej matice', local_time(s['main_completed_at_utc'])),
        ('Doterajšie / konečné trvanie hlavnej matice', duration(s['main_elapsed_seconds'])),
        ('Doterajšie / konečné trvanie aktuálneho kontroléra', duration(s['controller_elapsed_seconds'])),
        ('Platné merania hlavnej matice', f"{s['case_status_counts'].get('completed',0)} / {s['planned_cases']}"),
        ('Zaznamenané pokusy hlavnej matice vrátane rozpracovaných', str(s['recorded_main_attempts'])),
        ('Neplatné alebo obmedzené pokusy hlavnej matice', str(s['failed_or_limited_attempts'])),
        ('Čas ukončených neplatných alebo obmedzených pokusov', duration(s['failed_or_limited_attempts_wall_seconds'])),
        ('Medián celkového trvania platného pokusu', duration(s['completed_attempt_duration_median_seconds'])),
        ('Najkratší – najdlhší platný pokus', duration(s['completed_attempt_duration_min_seconds'])+' – '+duration(s['completed_attempt_duration_max_seconds'])),
        ('Súčet plánovaných záťažových okien platných behov', duration(s['valid_load_protocol_seconds'])),
        ('Záťažové okná celej plánovanej matice (48 × 180 s)', duration(s['planned_full_matrix_load_seconds'])),
        ('Odhad zostávajúceho času bez ďalších opakovaní', duration(s['estimated_remaining_seconds'])),
        ('Odhad dokončenia; nejde o skutočný koniec', local_time(s['estimated_completion_utc'])),
    ]
    lines = ['# Časový priebeh výkonového experimentu', '',
             f"Aktualizované: {local_time(s['generated_at_utc'])}. Stav: **{s['status']}**. Časy sú v pásme Europe/Bratislava; auditné CSV a JSON uchovávajú UTC.", '',
             '| Udalosť alebo interval | Hodnota |', '|---|---|']
    lines.extend(f'| {name} | {value} |' for name, value in rows)
    lines += ['',
              'Celkové trvanie pokusu zahŕňa prípravu a štart Docker kontajnerov, autentifikáciu, synchronizačný predstih, pokoj, rozohriatie, záťaž, dokončenie požiadaviek, zber výsledkov a upratanie. Nie je totožné so 180 sekundami meranej záťaže. Súčet plánovaných záťažových okien je údaj o protokole, nie samostatne nameraný procesorový čas.', '',
              'Odhad konca vychádza z mediánu trvania doterajších platných pokusov a odpočítava čas už strávený v aktívnom pokuse. Nezahŕňa budúce opakovania, prerušenia ani spomalenie hostiteľa. Po skončení sa odhad nahradí skutočným koncom a konečným trvaním.', '',
              'Pokusy sa identifikujú z časovej značky time.time_ns() v názve pracovného priečinka; koniec sa preberá z completed_at v checkpointe po uprataní. Pri chýbajúcom checkpointe sa koniec neodhaduje z času zmeny súboru. Staršie diagnostické piloty nie sú súčasťou schváleného pilota. Súčet trvaní pokusov nezahŕňa prestávky medzi nimi, zatiaľ čo trvanie celej dávky ich zahŕňa.', '',
              'Jednotlivé pokusy a plánované hranice fáz sú v `raw/experiment_timing.csv`, strojový súhrn v `timing_summary.json`.']
    if s['first_recorded_output_start_utc']:
        lines += ['', 'Prvý zaznamenaný štart v tomto výstupnom priečinku: '+local_time(s['first_recorded_output_start_utc'])+'. Táto historická značka môže zahŕňať starší diagnostický štart a neoznačuje začiatok aktuálneho protokolu.']
    return '\n'.join(lines)+'\n'


def atomic_text(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix=path.name+'.', delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    temporary.replace(path)


def attach_section(path, report):
    if not path.exists():
        return
    original = path.read_text()
    # The live controller still writes its original report in place. Skip partial writes.
    if not original.rstrip().endswith(('Pôvodné publikované merania zostávajú nezmenené.', END)):
        return
    section = report.replace('# Časový priebeh výkonového experimentu', '## 7. Časový priebeh experimentu', 1)
    original = original.split(BEGIN, 1)[0].rstrip()
    atomic_text(path, original+'\n\n'+BEGIN+'\n'+section+'\n'+END+'\n')


def write_timing(output, destination=None, now=None):
    summary, rows = summarize(output, now)
    report = markdown(summary)
    for root in [output]+([destination] if destination is not None else []):
        atomic_text(root/'REPORT_TRVANIE_SK.md', report)
        atomic_text(root/'timing_summary.json', json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
        csv_path = root/'raw/experiment_timing.csv'
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=csv_path.parent, prefix=csv_path.name+'.', delete=False) as stream:
            temporary = Path(stream.name)
        write_csv(temporary, rows, list(rows[0]) if rows else ['scope','case_id','attempt','status'])
        temporary.replace(csv_path)
        attach_section(root/'REPORT_FOLLOWUP_SK.md', report)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT_ROOT/'performance_followup')
    parser.add_argument('--publish', type=Path, default=RESULTS_ROOT/'performance_followup')
    parser.add_argument('--watch-controller', type=int)
    parser.add_argument('--interval', type=float, default=20)
    args = parser.parse_args()
    process = None
    if args.watch_controller:
        import psutil
        try:
            process = psutil.Process(args.watch_controller)
            if not any('analysis.run_performance_followup' in arg for arg in process.cmdline()):
                raise SystemExit('The selected PID is not the performance follow-up controller')
        except psutil.NoSuchProcess:
            pass
    def controller_alive():
        if process is None:
            return False
        try:
            return process.is_running() and process.status()!='zombie'
        except psutil.NoSuchProcess:
            return False
    lock = None
    pid_path = args.output/'timing-watcher.pid'
    if args.watch_controller:
        args.output.mkdir(parents=True, exist_ok=True)
        lock = (args.output/'timing-watcher.lock').open('a')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('A timing report watcher is already running for this output')
        pid_path.write_text(str(os.getpid())+'\n')
    try:
        while True:
            try:
                summary = write_timing(args.output, args.publish)
            except (OSError, ValueError) as error:
                # A concurrent report refresh must never affect the benchmark process.
                print(f'Timing report refresh postponed: {error}', flush=True)
            else:
                if not controller_alive():
                    print(json.dumps(summary, ensure_ascii=False), flush=True)
                    break
            if process is None:
                break
            time.sleep(max(1, args.interval))
    finally:
        if args.watch_controller and pid_path.exists() and pid_path.read_text().strip()==str(os.getpid()):
            pid_path.unlink()
        if lock is not None:
            lock.close()


if __name__=='__main__':
    main()
