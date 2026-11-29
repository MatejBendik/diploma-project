"""Evidence cards; percentages express minimum compliance, never an automatic grade."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from .core import atomic_json, utc, write_csv

MINIMUM = {
    'clean_start': 'Spustenie z čistého klonu iba s Dockerom',
    'local_configuration': 'Funkčná lokálna konfigurácia z .env.example',
    'automatic_data': 'Použiteľná databáza a testovacie dáta bez ručného zásahu',
    'readiness_http': 'Readiness endpoint potvrdí pripravenosť',
    'readiness_database': 'Readiness reaguje na nedostupnosť databázy',
}
SUPPLEMENTARY = {
    'login': 'Prihlásenie testovacích účtov',
    'read': 'Správny obsah spoločnej čítacej operácie',
    'stability': 'Stabilita bez pádu a OOM počas merania',
    'recovery': 'Funkčná kontrola po záťaži',
}
LABELS = {'passed': 'splnené', 'failed': 'nesplnené', 'not_verified': 'neoverené', 'invalid': 'neplatné meranie'}


def criterion(status='not_verified', reason='Overenie sa ešte nevykonalo.', evidence=None):
    return {'status': status, 'reason': reason, 'evidence': evidence or []}


def compliance(criteria, eligible=True):
    counts = {status: sum(criteria.get(key, {}).get('status', 'not_verified') == status for key in MINIMUM)
              for status in LABELS}
    total = len(MINIMUM)
    verified = counts['passed'] + counts['failed']
    return {'applicable_to_current_requirements': eligible, 'total': total, **counts,
            'confirmed_percent': round(100 * counts['passed'] / total, 2) if eligible else None,
            'possible_percent': round(100 * (total - counts['failed']) / total, 2) if eligible else None,
            'verification_percent': round(100 * verified / total, 2) if eligible else None,
            'passed_among_verified_percent': round(100 * counts['passed'] / verified, 2) if eligible and verified else None,
            'interpretation': 'Equal weight per announced minimum; unknown/invalid is not a confirmed failure. Not a grade.'}


def fmt(value, digits=2):
    return '—' if value is None else f'{value:.{digits}f}'


def safe(value):
    return str(value).replace('|', '\\|').replace('\n', ' ').replace('\r', ' ')


def card_markdown(card):
    c = card['compliance']; snapshot = card.get('snapshot', {})
    lines = [f"# Karta projektu: {card['project_id']}", '',
             f"Variant: **{card['variant']}**; pôvod: **{card['submission_kind']}**; stav: **{card['status']}**.", '',
             f"Commit: `{snapshot.get('commit') or 'nedostupný'}`; snapshot: `{snapshot.get('snapshot_mode', 'nedostupný')}`.",
             f"Zdrojový hash: `{snapshot.get('source_hash', 'nedostupný')}`.",
             f"Fingerprint: `{card.get('fingerprint', 'nedostupný')}`.", '',
             '## Minimálne požiadavky', '']
    if c['confirmed_percent'] is None:
        lines += ['Percentá plnenia tohtoročných požiadaviek sa pre historický, testovací alebo diagnostický projekt neuvádzajú.', '']
    else:
        lines += [f"**Potvrdené splnenie: {fmt(c['confirmed_percent'])} % ({c['passed']}/{c['total']}).** "
                  f"Pokrytie overením: **{fmt(c['verification_percent'])} %**. "
                  f"Rozsah po dooverení: **{fmt(c['confirmed_percent'])}–{fmt(c['possible_percent'])} %**.", '',
                  'Každá z piatich oznámených požiadaviek má rovnakú váhu. Neoverené a neplatné výsledky nie sú potvrdeným nesplnením. '
                  'Percentá nie sú známka, percentil ani poradie študentov.', '']
    lines += ['| Kritérium | Výsledok | Dôvod a dôkazy |', '|---|---|---|']
    for key, title in {**MINIMUM, **SUPPLEMENTARY}.items():
        item = card['criteria'][key]
        links = ' '.join(f'[dôkaz {i + 1}](../{p})' for i, p in enumerate(item['evidence']))
        lines.append(f"| {title} | {LABELS[item['status']]} | {safe(item['reason'])} {links} |")
    lines += ['', '## Meranie a interpretácia', '',
              f"Scenár: `{card.get('scenario_id', 'nepripravený')}`. Dáta: {safe(card.get('fixture_description', 'neoverené'))}.",
              f"Očakávaný počet položiek: {card.get('expected_count', '—')}; účtov: {card.get('account_count', '—')}.",
              f"Režim: **{'krátky technický pilot' if card.get('quick') else 'plný pilotný protokol'}**. "
              'Protokol je podmienka merania, nie automatický výkonnostný prah.', '',
              '| Beh / fáza | Platnosť | Úspechy/s | p95 úspechov [ms] | HTTP 429 | HTTP 5xx | Obsahové chyby | Timeouty |',
              '|---|---|---:|---:|---:|---:|---:|---:|']
    failed_runs = [r for r in card.get('runs', []) if r['status'] != 'completed']
    if failed_runs:
        # Keep the table contiguous; put explanations before its header.
        header = lines[-2:]; lines = lines[:-2]
        lines += [f"- {safe(r['task'])}, pokus {r['attempt']}: **{safe(r['status'])}** — "
                  f"{safe(r.get('reason') or r.get('cleanup_error') or 'Pozri funkčné kontroly a audit pokusu.')} "
                  f"[audit](../{r['directory']}/result.json)" for r in failed_runs]
        lines += ['', *header]
    for run in card.get('runs', []):
        for phase in run.get('phases', []):
            lines.append(f"| {run['task']} / {phase['phase']} | {phase['status']} | {fmt(phase.get('successful_rps'))} | "
                         f"{fmt(phase.get('latency_p95_ms'))} | {phase.get('http_429', 0)} | {phase.get('http_5xx', 0)} | "
                         f"{phase.get('content_errors', 0)} | {phase.get('timeouts', 0)} |")
    valid_runs = [r for r in card.get('runs', []) if r['status'] == 'completed' and r['task'] != 'preflight']
    samples = [row for run in valid_runs for row in run.get('resources', [])]
    rates = [p['requested_rps'] for run in valid_runs for p in run.get('phases', []) if p['phase'].startswith('load_')]
    load_phase = f'load_{max(rates)}' if rates else None
    def median_value(rows, field, scale=1):
        values = [r[field] / scale for r in rows if r.get(field) is not None]
        return statistics.median(values) if values else None
    if samples:
        lines += ['', '### Zdroje platných dokončených behov', '',
                  'Pokoj a záťaž sú mediány fázových priemerov; maximum je najvyššia zachytená vzorka '
                  'v dostupných fázach. Údaje nie sú skóre efektívnosti.', '',
                  '| Rola | Pokoj [MiB] | Najvyšší testovaný stupeň [MiB] | CPU v tomto stupni [% jadra] | Maximum pamäte [MiB] |',
                  '|---|---:|---:|---:|---:|']
        for role in sorted({r['role'] for r in samples} - {'generator'}):
            own = [r for r in samples if r['role'] == role]
            idle = [r for r in own if r['phase'] == 'idle']
            load = [r for r in own if r['phase'] == load_phase]
            peaks = [r['working_set_bytes_max'] / 1024**2 for r in own if r.get('working_set_bytes_max') is not None]
            lines.append(f"| {safe(role)} | {fmt(median_value(idle, 'working_set_bytes_mean', 1024**2))} | "
                         f"{fmt(median_value(load, 'working_set_bytes_mean', 1024**2))} | "
                         f"{fmt(median_value(load, 'cpu_percent_mean'))} | {fmt(max(peaks) if peaks else None)} |")
        if load_phase:
            lines += ['', f'Najvyšší testovaný stupeň v tejto karte: `{load_phase}`.']
    lines += ['', 'Podrobné CPU, pamäť, prenosy a dôvody neplatnosti sú v JSON a `raw/resources.csv`. '
              'Backend a samostatná DB sa účtujú oddelene; zabudovaná DB patrí do backendu. '
              'Vyššia spotreba ani rast pamäte samy osebe nepotvrdzujú horšiu implementáciu alebo únik. '
              'HTTP 429 sa vykazuje oddelene a samo osebe neurčuje kvalitu ochrany.', '',
              '## Príprava a ďalší postup', '',
              f"Deklarovaný čas prípravy adaptéra: {card.get('preparation', {}).get('minutes') if card.get('preparation', {}).get('minutes') is not None else 'nezaznamenaný'} min. "
              f"Zásahy: {len(card.get('preparation', {}).get('interventions', []))}.",
              f"Automatický čas spracovania: {fmt(card.get('processing_seconds'))} s; nejde o čas ručnej práce."]
    for intervention in card.get('preparation', {}).get('interventions', []):
        lines.append(f'- Diagnostický zásah: {safe(intervention)}')
    for key, item in card['criteria'].items():
        if item['status'] != 'passed':
            lines.append(f"- {({**MINIMUM, **SUPPLEMENTARY})[key]}: {safe(item['reason'])}")
    lines += ['', '## Audit', '', '[Strojová karta](./' + card['key'] + '.json)',
              '[Protokol a prostredie](../semester_metadata.json)',
              '[Konfigurácia adaptéra](../configurations/' + card['key'] + '.json)' if card.get('scenario_id') else 'Adaptér zatiaľ nie je pripravený.', '',
              'Podrobné logy a konfigurácie sú lokálne podklady; pred zdieľaním skontroluj ich obsah. '
              'Porovnávaj len zhodné scenáre, rozsah dát, protokoly a platné merania.']
    return '\n'.join(lines) + '\n'


def export_reports(output):
    output = Path(output)
    cards, metrics, resources = [], [], []
    for path in sorted((output / 'checkpoints').glob('*.json')):
        record = json.loads(path.read_text())
        card = {k: v for k, v in record.items() if k != 'active_run'}
        card['compliance'] = compliance(card['criteria'], card['submission_kind'] == 'current' and card['variant'] == 'submitted')
        cards.append(card)
        atomic_json(output / 'cards' / (card['key'] + '.json'), card)
        (output / 'cards' / (card['key'] + '.md')).write_text(card_markdown(card))
        for run in card.get('runs', []):
            common = {k: card.get(k) for k in ('project_id', 'variant', 'submission_kind', 'scenario_id', 'fingerprint')}
            common.update(commit=card.get('snapshot', {}).get('commit'), task=run['task'], attempt=run['attempt'], run_status=run['status'])
            metrics.extend({**common, **phase} for phase in run.get('phases', []))
            resources.extend({**common, **resource} for resource in run.get('resources', []))
    rows = [{**{k: c[k] for k in ('project_id', 'variant', 'submission_kind', 'status')},
             'commit': c.get('snapshot', {}).get('commit'), 'source_hash': c.get('snapshot', {}).get('source_hash'),
             **{k: v for k, v in c['compliance'].items() if k != 'interpretation'},
             'scenario_id': c.get('scenario_id'), 'expected_count': c.get('expected_count'),
             'preparation_minutes': c.get('preparation', {}).get('minutes'),
             'interventions': len(c.get('preparation', {}).get('interventions', [])),
             'processing_seconds': c.get('processing_seconds'),
             **{k: v['status'] for k, v in c['criteria'].items()}} for c in cards]
    write_csv(output / 'raw/summary.csv', rows, list(rows[0]) if rows else ['project_id', 'status'])
    for name, values in (('metrics', metrics), ('resources', resources)):
        write_csv(output / f'raw/{name}.csv', values, list(dict.fromkeys(k for row in values for k in row)) or ['project_id', 'task', 'phase'])
    atomic_json(output / 'cohort.json', {'schema_version': 1, 'generated_at': utc(), 'projects': cards,
                                      'ranking': None, 'automatic_grades': False})
    lines = ['# Pilot dynamickej analýzy', '', 'Percentá vyjadrujú dôkazy o piatich minimálnych požiadavkách, nie známku ani poradie.', '',
             '| Projekt / variant | Stav | Potvrdené minimum | Pokrytie | Rozsah po dooverení | Karta |', '|---|---|---:|---:|---:|---|']
    for card in cards:
        c = card['compliance']
        lines.append(f"| {card['project_id']} / {card['variant']} | {card['status']} | {fmt(c['confirmed_percent'])} | "
                     f"{fmt(c['verification_percent'])} | {fmt(c['confirmed_percent'])}–{fmt(c['possible_percent'])} | [karta](cards/{card['key']}.md) |")
    (output / 'REPORT_SEMESTER_SK.md').write_text('\n'.join(lines) + '\n')
