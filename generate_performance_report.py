"""Create a Slovak results report and compact figures from finalized measurements."""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics as st
from collections import Counter
from datetime import datetime
from pathlib import Path
from .paths import OUTPUT_ROOT
from zoneinfo import ZoneInfo
from .paths import PROJECT_ROOT


def read(path: Path) -> list[dict]:
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def fmt(value: float, digits: int = 1) -> str:
    return f'{value:,.{digits}f}'.replace(',', ' ').replace('.', ',')


def generate(root: Path) -> Path:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MultipleLocator

    raw = root / 'raw'
    candidates = read(raw / 'performance_candidates.csv')
    runs = read(raw / 'performance_runs.csv')
    metrics = read(raw / 'performance_metrics.csv')
    resources = read(raw / 'performance_resources.csv')
    metadata = json.loads((root / 'performance_metadata.json').read_text())
    activity = json.loads((root / 'active_run.json').read_text())
    if activity.get('phase') != 'completed' or metadata.get('quick_pilot'):
        raise ValueError('This report requires a completed full-protocol batch')
    # Use the same last finalized attempt policy as the original chart generator.
    chosen = {}
    for run in runs:
        if run['status'] not in ('completed', 'limited'):
            continue
        key = (run['student_id'], run['scenario_id'], run['kind'], run['repetition'])
        if key not in chosen or int(run['attempt']) > int(chosen[key]['attempt']):
            chosen[key] = run
    ids = {run['run_id'] for run in chosen.values()}
    metrics = [r for r in metrics if r['run_id'] in ids]
    resources = [r for r in resources if r['run_id'] in ids]
    students = sorted({r['student_id'] for r in metrics})
    measurements = []
    for sid in students:
        all_m = [r for r in metrics if r['student_id'] == sid]
        target = [r for r in all_m if r['phase'] == 'load_20']
        backend = [r for r in resources if r['student_id'] == sid and r['role'] == 'backend']
        r20 = [r for r in backend if r['phase'] == 'load_20']
        measured = [r for r in all_m if r['phase'].startswith('load_') or r['phase'] == 'soak']
        latency = [float(r['latency_p95_ms']) for r in target if r['latency_p95_ms']]
        good_bytes = [float(r['http_received_bytes_per_success']) for r in target if r['http_received_bytes_per_success']]
        measurements.append({
            'student_id': sid, 'scenario_id': target[0]['scenario_id'],
            'p95_median_ms_at_20': st.median(latency) if latency else None,
            'success_rps_median_at_20': st.median(float(r['successful_rps']) for r in target),
            'failure_rps_median_at_20': st.median(float(r['errors']) / float(r['duration_seconds']) for r in target),
            'error_percent_at_20': 100 * sum(float(r['errors']) for r in target) / sum(float(r['operations']) for r in target),
            'errors_all_measured_phases': sum(float(r['errors']) for r in measured),
            'peak_working_memory_mib_all_phases': max(float(r['working_set_bytes_max']) for r in backend if r['working_set_bytes_max']) / 2**20,
            'mean_cpu_percent_median_at_20': st.median(float(r['cpu_percent_mean']) for r in r20),
            'http_received_kb_per_success_median_at_20': st.median(good_bytes) / 1000 if good_bytes else None,
        })
    catalogue = [r for r in measurements if r['scenario_id'] == 'courses_catalog_50']
    clean = [r for r in catalogue if r['errors_all_measured_phases'] == 0]
    charts = root / 'report_charts'
    charts.mkdir(exist_ok=True)
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 14,
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#94a3b8',
        'axes.labelcolor': '#111827', 'text.color': '#111827', 'grid.color': '#e2e8f0',
        'figure.facecolor': 'white', 'axes.facecolor': 'white'})
    blue, red = '#2563eb', '#dc2626'

    def finish(fig, name):
        fig.tight_layout()
        fig.savefig(charts / name, dpi=120)
        plt.close(fig)

    ordered = sorted(catalogue, key=lambda r: (-r['error_percent_at_20'], r['student_id']))
    fig, ax = plt.subplots(figsize=(13, 7))
    labels = [r['student_id'] for r in ordered]
    success = [r['success_rps_median_at_20'] for r in ordered]
    failed = [r['failure_rps_median_at_20'] for r in ordered]
    ax.barh(labels, success, color=blue, label='Úspešné operácie')
    ax.barh(labels, failed, left=success, color=red, label='Odmietnuté / chybné operácie')
    ax.set_xlabel('Operácie za sekundu pri požadovanej záťaži 20/s')
    ax.set_xlim(0, 23)
    ax.xaxis.set_major_locator(MultipleLocator(5))
    ax.set_axisbelow(True); ax.grid(axis='x'); ax.legend(loc='lower left', bbox_to_anchor=(0, 1.04), ncol=2, frameon=False)
    for i, row in enumerate(ordered):
        ax.text(20.4, i, fmt(row['error_percent_at_20'], 1) + ' %', va='center', fontsize=11)
    ax.text(20.4, len(ordered) - .35, 'Chybovosť', fontsize=11)
    finish(fig, '01_success_and_errors_at_20.png')

    def bars(rows, key, xlabel, filename, digits=1):
        ordered = sorted(rows, key=lambda r: r[key])
        fig, ax = plt.subplots(figsize=(13, 7))
        values = [r[key] for r in ordered]
        ax.barh([r['student_id'] for r in ordered], values, color=blue)
        ax.set_xlabel(xlabel); ax.set_axisbelow(True); ax.grid(axis='x')
        limit = max(values) if values else 1
        ax.set_xlim(0, limit * 1.2)
        for i, value in enumerate(values):
            ax.text(value + limit * .018, i, fmt(value, digits), va='center', fontsize=12)
        finish(fig, filename)

    bars(clean, 'p95_median_ms_at_20', 'p95 odozvy úspešných operácií [ms]', '02_latency_clean_catalogues.png')
    bars(catalogue, 'mean_cpu_percent_median_at_20', 'Priemerné využitie CPU backendu [% jedného jadra]', '03_cpu_at_20.png')
    bars(measurements, 'peak_working_memory_mib_all_phases', 'Najvyššia pracovná pamäť backendu počas experimentu [MiB]', '04_peak_memory.png', 0)
    bars(clean, 'http_received_kb_per_success_median_at_20', 'Prijaté HTTP dáta na jednu úspešnú operáciu [kB]', '05_http_response_size.png')
    with (charts / 'report_metrics.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(measurements[0]))
        writer.writeheader(); writer.writerows(measurements)

    start = datetime.fromisoformat(metadata['started_at']).astimezone(ZoneInfo('Europe/Bratislava'))
    end = datetime.fromisoformat(activity['updated_at']).astimezone(ZoneInfo('Europe/Bratislava'))
    seconds = round((end - start).total_seconds())
    hours, remainder = divmod(seconds, 3600); minutes, seconds_left = divmod(remainder, 60)
    measured_phases = [r for r in metrics if r['phase'].startswith('load_') or r['phase'] == 'soak']
    operations = round(sum(float(r['operations']) for r in measured_phases))
    successes = round(sum(float(r['successes']) for r in measured_phases))
    errors = round(sum(float(r['errors']) for r in measured_phases))
    dropped = round(sum(float(r['dropped_iterations']) for r in measured_phases))
    timeouts = round(sum(float(r['timeouts']) for r in measured_phases))
    all_clean = sum(r['errors_all_measured_phases'] == 0 for r in measurements)
    max_cpu = max(float(r['cpu_percent_mean']) for r in resources if r['role'] == 'backend' and r['phase'].startswith('load_'))
    assert operations == successes + errors
    assert len(measurements) == 13 and len(candidates) == 16 and len(chosen) == 52
    assert len(catalogue) == 12 and len(clean) == 10 and all_clean == 11
    counts = Counter(r['status'] for r in candidates)
    assert counts['measured'] == len(measurements)
    def image(path, alt):
        path = path.resolve()
        if not path.is_file(): raise FileNotFoundError(path)
        return f'![{alt}]({Path(os.path.relpath(path, root)).as_posix()})'
    def link(path, text):
        return f'[{text}]({Path(os.path.relpath(path.resolve(), root)).as_posix()})'
    table = '\n'.join(
        f"| `{r['student_id']}` | {fmt(r['p95_median_ms_at_20']) if r['p95_median_ms_at_20'] is not None else '—'} | {fmt(r['success_rps_median_at_20'], 2)} | {fmt(r['error_percent_at_20'])} % |"
        for r in catalogue)
    fx = next(r for r in measurements if r['student_id'] == 'fxlou')
    memory_examples = {}
    for sid in ('aejxc', 'nybmb'):
        row = next(r for r in resources if r['student_id'] == sid and r['role'] == 'backend' and r['phase'] == 'soak')
        memory_examples[sid] = float(row['working_set_change_bytes']) / 2**20
    a = next(r for r in measurements if r['student_id'] == 'yjuaa')
    b = next(r for r in measurements if r['student_id'] == 'ncsof')
    text = f'''# Dynamická analýza projektov PSI: dosiahnuté výsledky

**Stav k {end:%d. %m. %Y}.** Ukončené meranie výkonu, záťaže, pamäte a sieťových prenosov študentských aplikácií vytvorených s využitím AI.

## 1. Čo bolo vykonané a čo sa podarilo zistiť

Predchádzajúce overovanie zisťovalo, či sa projekt zostaví, spustí a odpovie cez HTTP. Nová fáza overuje **konkrétnu dátovú operáciu po prihlásení** a sleduje, ako sa aplikácia správa pri rastúcom počte požiadaviek. Samotná odpoveď servera, napríklad 404 alebo 500, na zaradenie do výkonového merania nestačila.

| Ukazovateľ | Výsledok |
| --- | ---: |
| Kandidátske projekty študentov posúdené v tejto fáze | {len(candidates)} |
| Projekty s dokončeným meraním | {len(measurements)} |
| Dokončené behy | {len(chosen)} |
| Operácie v záťažových stupňoch a 15-minútových behoch | {operations:,} |
| Úspešné operácie | {successes:,} |
| Chybné alebo odmietnuté operácie | {errors:,} |
| Timeouty / neodoslané iterácie | {timeouts} / {dropped} |
| Trvanie finálnej automatizovanej dávky | {hours} h {minutes} min {seconds_left} s |

Počty operácií nezahŕňajú prihlasovanie, funkčnú kontrolu ani rozohriatie aplikácií. Finálna dávka prebehla **od {start:%d. %m. %Y %H:%M:%S} do {end:%d. %m. %Y %H:%M:%S}**, v čase Europe/Bratislava. Čas zahŕňa prípravu v tejto dávke, merania a vytvorenie výstupov. Predchádzajúci vývoj analyzátora a pilotné skúšky v ňom započítané nie sú.

**Hlavné zistenia:**

- **{all_clean} z {len(measurements)} projektov** zvládlo zvolený scenár bez chýb vrátane približne 20 úspešných operácií za sekundu pri najvyššej testovanej záťaži.
- Pri `mkxup` a `ziggv` sa prejavili pôvodné **obmedzovače počtu požiadaviek**, ktoré vracali HTTP 429. Tieto výsledky samy neukazujú maximálny výpočtový výkon aplikácií.
- Pri testovaných záťažiach sa neprejavilo vyčerpanie CPU. Pamäť a objem prenášaných dát sa však medzi projektmi výrazne líšili.
- Pri dlhšom behu pamäť rástla a po skončení záťaže sa nevrátila na pôvodnú úroveň. Je to podnet na ďalšie skúmanie, nie potvrdený únik pamäte.

## 2. Ktoré projekty sa dali merať

Výber nadväzuje na predchádzajúcu produkčnú validáciu: 19 HTTP dostupných projektových jednotiek patrilo 16 študentom. Jednotkou mohol byť frontend alebo backend; pre novú fázu sa podľa dokumentácie vybral skutočný backend. **Nejde o náhodný ani reprezentatívny výber zo všetkých 159 študentov.**

{image(root / 'charts/01_candidate_coverage.png', 'Pokrytie 16 kandidátskych projektov')}

*Čo graf ukazuje:* 13 projektov má výsledky merania. Pri ďalších troch je uložený dôvod, prečo sa meranie nevykonalo. Nezmeraný projekt nedostáva nulovú odozvu alebo nulovú spotrebu pamäte.

| Projekt | Dôvod nezaradenia do merania |
| --- | --- |
| `dchho` | Backend sa počas prípravy ukončil s kódom 1. Docker nepotvrdil ukončenie pre nedostatok pamäte. Presnú príčinu treba ďalej preveriť. |
| `iortv` | V skontrolovanom backende chýbal spoločný scenár čítania predmetov alebo rozvrhu. |
| `xhfrf` | Prihlasovanie a dáta sú naviazané na Supabase. Samotná lokálna PostgreSQL nestačila na prípravu scenára. |

## 3. Ako meranie prebiehalo

Každý projekt bežal samostatne v Docker prostredí. Doplnenie prevádzkovej konfigurácie, lokálnej databázy a testovacích dát bolo povolené; **aplikačný zdrojový kód sa neopravoval**. Na automatizovanú prípravu jedného študenta bol nastavený časový rozpočet 30 minút. **Nešlo o povinné 30-minútové čakanie ani o nameraný čas ručnej práce pri každom projekte.** Zostavenie obrazu využívalo zostávajúci rozpočet; štart databázy, backendu a jednotlivé príkazy mali aj vlastné časové limity.

### Príprava konfigurácií a automatické spúšťanie

Pre každý projekt boli vopred pripravené **projektové konfigurácie, Dockerfile a skripty testovacích dát** podľa dokumentácie a skutočného backendového kódu. Konfigurácia zaznamenala spôsob zostavenia a štartu, port, premenné prostredia, databázu, prihlasovací endpoint a formát požiadavky, spôsob získania tokenu alebo cookies a endpoint s očakávaným tvarom dátovej odpovede. Databázová schéma a vzťahy sa odvodili z pôvodných ORM modelov, migrácií alebo SQL definícií; nešlo o jednu univerzálnu schému nanútenú všetkým projektom.

Napríklad pri `hmdbd` sa cesta `GET /api/courses` určila z registrácie prefixu `/api` v `src/server.js` a cesty `/courses` v `src/routes/courses.js`. Prihlasovací controller určoval vstupné polia `email` a `password` a token v odpovedi. Modely v `prisma/schema.prisma` určovali používateľa s `passwordHash`, študentský profil a predmet s povinným vzťahom na vyučujúceho. Preto seed vytvoril aj pomocného vyučujúceho, heslá uložil ako bcrypt hash a doplnil povinné atribúty predmetov, napríklad kredity, kapacitu a miestnosť. Podľa skutočnej JSON odpovede sa nastavila kontrola poľa 50 predmetov s atribútmi `id`, `code` a `name`. Takto pripravená konfigurácia sa následne overila funkčným testom; samotné prečítanie dokumentácie nebolo dôkazom funkčnosti.

**Samotnú nočnú dávku potom vykonávali pripravené skripty automaticky**, bez priebežných ručných zásahov alebo ručného prihlasovania do aplikácií. Python riadil Docker a spúšťal vopred definované príkazy. Príprava v dávke zahŕňala:

1. Skopírovanie zdrojov do pracovného adresára a zostavenie obrazu so závislosťami projektu.
2. Vytvorenie oddelenej internej siete. Pri PostgreSQL aj spustenie nového databázového kontajnera s lokálnymi testovacími prihlasovacími údajmi a čakanie na jeho dostupnosť.
3. Nastavenie adresy databázy, portu a testovacieho autentifikačného tajomstva. Schému vytváral pôvodný mechanizmus projektu, napríklad Prisma alebo inicializácia Springu; pripravené SQL alebo JavaScript skripty ju naplnili syntetickými dátami.
4. Spustenie backendu, kontrolu HTTP dostupnosti a krátky funkčný test prihlásenia a čítania. Samotná odpoveď na `/`, aj 404, bola iba kontrolou dostupnosti procesu; na úspešnú prípravu nestačila.

Napríklad pri `hmdbd` Python spustil PostgreSQL, backend vykonal `prisma db push`, následne pripravený seedovací skript vytvoril účty a predmety a spustil sa Node.js server. Pri každom ďalšom meranom opakovaní sa kontajnery a testovacie dáta vytvorili nanovo, aby sa nezačínalo so stavom po predchádzajúcom teste.

**H2 nebola pridaná ako ďalšia databáza na porovnávanie toho istého projektu.** Už ju používali pôvodné Java/Spring projekty `ihvjt` a `mkxup`, preto sa zachovala ich technológia. H2 beží priamo v Java procese. `ihvjt` už používal databázu v pamäti; `mkxup` mal pôvodne H2 v súbore a experiment ju konfiguráciou presmeroval do pamäte, aby mal každý beh čistý stav. Aj táto odchýlka obmedzuje prenos výsledkov na pôvodné nasadenie. PostgreSQL bežala oddelene, SQLite bola lokálnou súborovou databázou obsluhovanou backendom.

Pripravených bolo desať meraných študentských účtov a 50 syntetických predmetov. Pri každom účte sa najprv overilo prihlásenie a správny obsah dátovej odpovede: očakávaný stav HTTP, počet položiek, povinné polia a unikátne testovacie kódy. Prihlasovanie sa do meranej čítacej záťaže nezapočítavalo.

Konkrétne pri `hmdbd` nástroj k6 pred záťažou pre každý z desiatich účtov odoslal `POST /api/auth/login` s testovacím e-mailom, napríklad `student1@psi.invalid`, a heslom. Vyžadoval HTTP 200 a autentifikačný token v poli `token`. S tokenom v hlavičke `Authorization: Bearer …` potom vykonal `GET /api/courses`. Odpoveď musela mať HTTP 200 a JSON pole s presne 50 položkami; každá musela obsahovať nenulové `id`, `code` a `name`. Všetkých 50 kódov muselo byť unikátnych a začínať testovacím prefixom `PSI`. Iné projekty mali vlastnú cestu, názov tokenu alebo obal JSON; konfigurácia tieto rozdiely opisovala. Podporované boli aj autentifikačné cookies.

Táto kontrola sa zopakovala **pri každej meranej odpovedi**, nielen pred štartom. HTTP 200 s prázdnym zoznamom, neplatným JSON alebo nesprávnym počtom položiek teda nebol úspech. HTTP 429 či 500 sa započítalo ako chyba; prekročenie limitu požiadavky 8 sekúnd ako timeout. Overenie pokrývalo tento dátový kontrakt, nie správnosť všetkých atribútov, oprávnení alebo všetkých funkcií aplikácie.

**Záťažový beh sa pre každý projekt zopakoval trikrát:**

1. Nové spustenie aplikácie a čisté testovacie dáta.
2. 30 sekúnd pokoja na pozorovanie základnej spotreby.
3. 30 sekúnd rozohriatia pri jednej operácii za sekundu.
4. Postupne **1, 5, 10 a 20 operácií za sekundu**, každý stupeň počas 60 sekúnd.

Medzi stupňami bol desaťsekundový priestor na dokončenie rozpracovaných požiadaviek. Nasledoval samostatný beh s čistými dátami: **15 minút pri jednej operácii za sekundu a dve minúty pozorovania po skončení záťaže**. CPU, pamäť a sieť sa vzorkovali približne každú sekundu.

Záťaž znamená pevný počet nových požiadaviek za sekundu. Napríklad 20 požiadaviek/s **neznamená 20 súčasne prihlásených používateľov**. Desať pripravených účtov sa pri operáciách striedalo. **Jedna operácia bola jedno autentifikované HTTP GET načítanie celého zoznamu**, napríklad `GET /api/courses` s 50 predmetmi; pri `fxlou` to bolo `GET /student/timetable` s desiatimi položkami rozvrhu. Nevytvárali sa nové predmety a neklikali sme na stránku v prehliadači.

| Nastavená frekvencia | Konkrétny príklad počas 60-sekundového stupňa |
| --- | --- |
| 1 požiadavka/s | Približne 60 načítaní celého katalógu. |
| 5 požiadaviek/s | Približne 300 načítaní celého katalógu. |
| 10 požiadaviek/s | Približne 600 načítaní celého katalógu. |
| 20 požiadaviek/s | Približne 1 200 načítaní celého katalógu. |

Počet predmetov v databáze zostával 50 pri všetkých stupňoch. Menila sa frekvencia ich opakovaného načítania. Ak odpovede nestíhali, požiadavky sa mohli časovo prekrývať; počet operácií/s preto nie je počet súčasne pracujúcich ľudí.

Dvanásť projektov meralo katalóg 50 predmetov. Projekt `fxlou` meral rozvrh s desiatimi položkami na študenta, preto sú jeho výsledky od katalógov oddelené. Pri 20 operáciách/s dosiahol približne {fmt(fx['success_rps_median_at_20'], 2)} úspešných operácií/s, nulovú chybovosť a medián p95 približne {fmt(fx['p95_median_ms_at_20'])} ms.

### Použité existujúce nástroje

**Grafana k6 je nástroj na automatické posielanie záťaže podľa JavaScript skriptu.** Bežal ako program v Docker kontajneri: prihlásil účty, uchoval tokeny alebo cookies, posielal HTTP požiadavky, kontroloval odpovede a zapisoval metriky. Režim `constant-arrival-rate` plánoval nové operácie podľa hodín, napríklad jednu každých približne 50 ms pri 20/s, aj keď predchádzajúca ešte nebola dokončená. Na vykonávanie používal pripravených virtuálnych pracovníkov. Ak by nemal voľného pracovníka, zaznamenal by neodoslanú iteráciu. V tejto dávke boli tieto počty nulové. Webový dashboard Grafana sa nepoužíval; grafy vznikli neskôr v Pythone z uložených dát.

| Nástroj | Na čo bol použitý |
| --- | --- |
| **Docker Desktop a Docker CLI** | Zostavenie a spúšťanie aplikácií v oddelených kontajneroch, pevné limity CPU a pamäte, interná sieť a čistý štart opakovaní. |
| **Grafana k6 1.3.0** | Prihlásenie testovacích používateľov, kontrola dát a generovanie presne nastavenej frekvencie požiadaviek. Meranie odozvy, počtu úspechov, chýb a HTTP prenosu. |
| **Docker Stats API** | Zber CPU, pamäte a prijatých/odoslaných bajtov jednotlivých kontajnerov. |
| **PostgreSQL, SQLite alebo H2** | Databáza podľa konkrétneho projektu. SQLite a H2 sú súčasťou backendového procesu; PostgreSQL bežala samostatne. |
| **npm, Maven, Gradle a .NET SDK** | Zostavenie projektov podľa použitej technológie a ich pôvodnej konfigurácie. |
| **Python a psutil** | Riadenie behov, kontrolné body pre pokračovanie po prerušení, agregácia CSV a sledovanie zaťaženia Macu. |
| **Matplotlib** | Grafické výstupy z uložených meraní. |

**Prostredie:** Mac s Apple M1 a 16 GiB RAM. Docker mal 8 logických CPU a približne 7,65 GiB dostupnej pamäte. Backend dostal limit **2 CPU a 1 GiB RAM**, samostatná databáza **1 CPU a 1 GiB RAM** a generátor k6 **1 CPU a 512 MiB RAM**. Jeden projekt sa meral naraz. Podľa následného upresnenia autora prebehla celá dávka cez noc a **Mac sa počas týchto 7 h 38 min aktívne nepoužíval**; aktívnou úlohou bola dynamická analýza. Iné aplikácie zostali otvorené. Aj neaktívne aplikácie a systémové služby môžu mať procesy na pozadí, preto sa zaznamenávalo aj zaťaženie hostiteľa. Samotné otvorenie aplikácie však nie je dôkazom významného ovplyvnenia výkonu.

## 4. Výkon a správanie pri záťaži

**Odozva** je čas, za ktorý aplikácia spracuje požiadavku a odošle odpoveď. **Medián** opisuje typickú odozvu. **p95** je hranica, pod ktorou sa v jednom behu nachádza približne 95 % úspešných odoziev; zvyšných 5 % je pomalších. Napríklad p95 = 10 ms znamená, že veľká väčšina úspešných operácií sa vybavila približne do 10 ms.

**Ako sa p95 zistilo:** k6 pri každom GET odmeralo `response.timings.duration`: čas odosielania požiadavky, čakania na server a prijímania odpovede. Tento údaj nezahŕňa úvodné nadviazanie spojenia ani následnú JavaScript kontrolu JSON. Po úspešnej kontrole odpovede sa čas zapísal do vlastnej metriky `success_latency_ms`. Python pre každý stupeň a opakovanie zoradil tieto časy a vypočítal 95. percentil s lineárnou interpoláciou medzi susednými hodnotami. Napríklad pri približne 1 200 úspešných načítaniach opisuje p95 hranicu najpomalších približne 60 odpovedí. Z troch opakovaní sa potom do súhrnu použil medián troch p95. Chybné odpovede a timeouty do p95 úspechov nevstupujú, preto sa vedľa neho uvádza aj chybovosť. Význam použitého časovania opisuje [dokumentácia metrík k6](https://grafana.com/docs/k6/latest/using-k6/metrics/reference/).

**Počet úspešných operácií za sekundu** hovorí, koľko užitočnej práce aplikácia reálne dokončila. Sleduje sa spoločne s odozvou a chybovosťou. Rýchla chybová odpoveď sa nepovažuje za dobrý výkon.

{image(charts / '01_success_and_errors_at_20.png', 'Úspešné a odmietnuté operácie pri 20 požiadavkách za sekundu')}

*Čo graf ukazuje:* modrá časť predstavuje úspešné operácie, červená chybné alebo odmietnuté. Pri väčšine katalógov sa takmer celá požadovaná záťaž spracovala úspešne. `mkxup` poskytoval približne jednu úspešnú operáciu/s a `ziggv` pri najvyššom stupni neposkytoval úspešné odpovede. Uvedené percentá sú chybovosť pri 20 požiadavkách/s.

V oboch problematických prípadoch zachytená komunikácia obsahovala **HTTP 429 — „príliš veľa požiadaviek“**. Obmedzovač môže ďalšie požiadavky odmietnuť aj vtedy, keď má CPU ešte veľkú rezervu. Pôvodné limity zostali zapnuté. Jednotlivé stupne navyše nasledovali po sebe, takže napríklad 15-minútový limit zahŕňa aj požiadavky z predchádzajúcich stupňov. Na zistenie maximálnej kapacity by bol potrebný samostatný, jasne oddelený experiment.

{image(charts / '02_latency_clean_catalogues.png', 'p95 odozvy katalógov bez chybných operácií pri 20 požiadavkách za sekundu')}

*Čo graf ukazuje:* desať katalógov, ktoré nemali chyby v meraných záťažových stupňoch ani v dlhšom behu. p95 pri 20 požiadavkách/s bolo približne **5,6 až 17,1 ms**. Hodnoty sú mediány p95 z troch opakovaní, nie p95 zo všetkých spojených požiadaviek. `mkxup` a `ziggv` sú z tohto grafu vynechané, aby sa malý počet úspechov pri veľkom počte odmietnutí neprezentoval ako výkonnostná výhoda.

### Výsledky katalógového scenára pri 20 požiadavkách/s

| Projekt | p95 úspešnej odozvy [ms] | Úspešné operácie/s | Chybovosť |
| --- | ---: | ---: | ---: |
{table}

Pri p95 a úspešných operáciách/s je uvedený medián troch opakovaní; chybovosť sa vypočítala zo súčtu chýb a operácií v troch opakovaniach. Rozdiely okolo 20,00–20,02 operácie/s sú malé odchýlky počtu iterácií v časovom okne. Pomlčka pri `ziggv` znamená, že pri tejto záťaži nebola úspešná odozva, z ktorej by sa p95 dalo vypočítať.

## 5. CPU: koľko práce vykonáva procesor

CPU vyjadruje, koľko procesorového času aplikácia používa. Pri použitom účtovaní znamená **100 % jedno plne využité jadro**. Backend mal povolené dve jadrá, takže mohol dosiahnuť až 200 %.

{image(charts / '03_cpu_at_20.png', 'Priemerné využitie CPU backendu pri 20 požiadavkách za sekundu')}

*Čo graf ukazuje:* priemerné CPU backendu v najvyššom záťažovom stupni, zhrnuté mediánom troch opakovaní. Najvyšší priemer v ktoromkoľvek meranom záťažovom stupni bol približne **{fmt(max_cpu)} % jedného jadra**. Ide o priemery za fázu, nie o najvyššie sekundové špičky. V tomto rozsahu sa teda neprejavilo vyčerpanie CPU.

Nízke CPU sa musí čítať spolu s počtom úspešných operácií. Ak aplikácia väčšinu požiadaviek odmietne, tiež môže mať nízku spotrebu procesora. Konkrétne hodnoty **6,0 pri `ziggv`, 6,7 pri `yjuaa` a 7,7 pri `mkxup` sú percentá jedného jadra**, nie úrovne záťaže ani chybové kódy. Vo všetkých prípadoch bol požadovaný prísun 20 operácií/s.

| Projekt | CPU pri 20 požiadavkách/s | Úspešné operácie/s | Význam |
| --- | ---: | ---: | --- |
| `ziggv` | 6,0 % | 0 | Požiadavky sa odmietali cez HTTP 429; nízke CPU neznamená efektívne načítanie dát. |
| `mkxup` | 7,7 % | približne 1 | Väčšinu požiadaviek odmietol limit, chybovosť bola približne 94,7 %. |
| `yjuaa` | 6,7 % | približne 20 | Požadované čítanie prebehlo bez chýb pri nízkom CPU. |
| `fmalk` | 18,7 % | približne 20 | Tiež úspešne vybavil záťaž, ale backend spotreboval viac procesorového času. |

Medzi bezchybnými katalógmi mal `fmalk` približne **2,8-násobné CPU** oproti `yjuaa`: rozdiel 12 percentuálnych bodov, čiže asi o 179 % viac. Nie je to 2,8-násobne pomalšia aplikácia: pri rovnakom stupni boli p95 približne 12,5 ms a 5,6 ms a obe zvládli približne 20 úspešných operácií/s. Čas odozvy zahŕňa aj čakanie, zatiaľ čo CPU opisuje spotrebovanú výpočtovú prácu.

Rozdiel môže súvisieť s runtime prostredím, frameworkom, databázovými dotazmi, autentifikáciou, logovaním alebo množstvom serializovaných dát. Napríklad `fmalk` posielal približne 18,3 kB na načítanie oproti 5,4 kB pri `yjuaa`; z toho však nevieme určiť, akú časť CPU rozdielu spôsobila veľkosť odpovede. **Meranie neizolovalo príčiny a nepotvrdzuje zlý kód konkrétneho backendu.** Na taký záver by bol potrebný profiler a rozbor dotazov.

Pri PostgreSQL sa jej spotreba merala samostatne. Pri SQLite a H2 je databázová práca zahrnutá v CPU backendu.

## 6. Pamäť: spotreba a vývoj počas dlhšieho behu

Pamäť je priestor, ktorý aplikácia za behu používa na dáta a svoju prevádzku. Sleduje sa **pracovná pamäť kontajnera**: od celkovej Docker spotreby sa odpočíta evidovaná neaktívna súborová cache. Nie je to priamy údaj o obsadení aplikačného heapu. Jednotka MiB znamená približne milión bajtov, presne 1 048 576 bajtov.

{image(charts / '04_peak_memory.png', 'Najvyššia pracovná pamäť backendov naprieč celým experimentom')}

*Čo graf ukazuje:* najvyššiu zachytenú pracovnú pamäť každého backendu počas všetkých jeho pozorovaných fáz vrátane dlhšieho behu a obdobia po záťaži. Maximum sa medzi projektmi pohybovalo približne od **40 do 382 MiB**. Samostatná PostgreSQL v týchto stĺpcoch zahrnutá nie je. Hodnoty preto nie sú celkovou pamäťovou stopou celého systému. **Každý stĺpec je maximum zo sekundových vzoriek zo všetkých troch stupňovaných behov aj samostatného dlhého behu**, vrátane pokoja, rozohriatia a pozorovania po záťaži. Nie je to medián, priemer ani iba hodnota pri 20 požiadavkách/s; ešte kratšia špička medzi vzorkami mohla uniknúť.

Napríklad približne **382 MiB pri `mkxup`** je maximum backendového kontajnera s Java 21, JVM, Spring Boot a vloženou databázou H2. Približne **67 MiB pri `fmalk`** je maximum kontajnera Node.js 22 s Express/Sequelize; jeho samostatná PostgreSQL je mimo tohto stĺpca. JVM a V8 spravujú pamäť rozdielne; miesto zaberajú aj framework, triedy, objekty a databázové dáta. Toto je konkrétny rozdiel zostáv experimentu, nie dôkaz, že Java vždy potrebuje viac pamäte alebo že všetkých približne 315 MiB rozdielu spôsobila H2.

Nižšia spotreba pamäte takisto neznamená pomalší alebo rýchlejší projekt: `yjuaa` mal maximum približne 40 MiB a p95 pri 20/s približne 5,6 ms; `gvrnb` približne 325 MiB a p95 17,1 ms. Oba bez chýb poskytovali približne 20 operácií/s. Tieto príklady spájajú **celkové pozorované maximum pamäte** s **odozvou pri najvyššej záťaži**, nie dve hodnoty z nutne rovnakého okamihu.

Rozdiely nemožno automaticky označiť za lepšiu alebo horšiu kvalitu kódu. Projekty používajú rozdielne runtime prostredia, databázy a množstvo súvisiacich dát. V grafe je aj rozvrhový projekt `fxlou`; jeho scenár je ľahší a nemožno ho považovať za priamy výkonnostný ekvivalent katalógu.

### Príklad rastu pamäte: `aejxc`

{image(root / 'charts/aejxc_soak_memory.png', 'Vývoj pracovnej pamäte aejxc počas 15-minútovej záťaže a po jej skončení')}

*Čo graf ukazuje:* vodorovná os je čas od začiatku sledovania tohto samostatného behu. **Počas celej 15-minútovej záťaže prichádzala jedna požiadavka/s; frekvencia sa tu nezvyšovala.** Prerušovaná čiara približne pri 15,5 min označuje koniec záťaže. Až úsek napravo od nej sú dve minúty bez nových testovacích požiadaviek.

| Približný úsek grafu | Čo sa dialo |
| --- | --- |
| 0–0,5 min | Úvodných 30 sekúnd pokoja, pamäť približne 84 MiB; potom príprava prihlásenia. |
| 0,5–5 min | Začala záťaž 1/s. Pamäť rástla približne k 152 MiB, hoci frekvencia požiadaviek bola stále rovnaká. |
| 5–9,5 až 10 min | Požiadavky stále prichádzali 1/s. Pamäť zostávala približne rovnaká; rovná čiara znamená stabilnú spotrebu, nie prestávku testu. |
| Približne 10–15,5 min | Pokračovalo 1/s a pamäť znovu rástla približne k 190 MiB. |
| Približne 15,5–17,5 min | Záťaž sa skončila a nasledovali dve minúty sledovania. Pamäť zostala zvýšená. |

Rast pri stále rovnakej frekvencii môže súvisieť s vytváraním objektov, cache alebo stratégiou správy pamäte .NET; rovná časť môže znamenať ustálenie využitia alebo opakované využívanie už pridelenej pamäte. Tieto mechanizmy sa priamo nemerali, takže graf neurčuje, ktorý z nich nastal, ani nepotvrdzuje konkrétny okamih garbage collection.

Počas samotnej 15-minútovej záťaže vzrástla pracovná pamäť `aejxc` približne o **{fmt(memory_examples['aejxc'], 0)} MiB**; pri `nybmb` približne o **{fmt(memory_examples['nybmb'], 0)} MiB**. **Tento výsledok nepotvrdzuje memory leak.** Potrebujeme dlhšie opakovanie a podrobnejšie sledovanie pamäte aplikácie, aby sa dalo rozlíšiť udržiavanie dát runtime prostredím od nežiaduceho rastu.

## 7. Sieť: koľko dát sa prenáša

Sieťové meranie sleduje objem dát, ktoré sa prenesú pri vykonaní operácie. Rovnakých 50 predmetov môže mať odlišne veľké odpovede: napríklad objekt s kódom a názvom bude spravidla menší než objekt s opisom, vyučujúcim a vnorenými vzťahmi. Ide o príklad možného vysvetlenia; presné rozdiely obsahu jednotlivých projektov sa týmto meraním nerozoberali.

**k6 pozná objem, pretože je priamo klientom, ktorý komunikáciu posiela a prijíma.** Jeho počítadlá `data_sent` a `data_received` zaznamenávajú bajty prenesené generátorom. Python sčíta údaje označené príslušným záťažovým stupňom a prijaté bajty vydelí počtom úspešných operácií. Do tohto grafu sú vybrané bezchybné katalógy, takže priemer neobsahuje prímes chybových odpovedí. Nakoniec sa vezme medián troch opakovaní. Príklad: 6 000 000 prijatých bajtov / 1 200 úspešných načítaní = 5 000 bajtov, teda 5 kB na načítanie. [Dokumentácia k6](https://grafana.com/docs/k6/latest/using-k6/metrics/reference/) opisuje obe počítadlá prenosu.

Hodnota nie je iba dĺžka JSON body: zahŕňa aj súvisiaci HTTP overhead. **Menší prenos je zlučiteľný s menším body, ale neznamená automaticky menej užitočných informácií.** Ovplyvniť ho môžu aj dĺžky textov, názvy polí, vnorenie, kódovanie, hlavičky či kompresia; vplyv týchto faktorov sme osobitne neoddelili. Jednoduchšie API môže znížiť prenos, no vynechanie údajov potrebných pre používateľa by nebolo výhodou.

{image(charts / '05_http_response_size.png', 'Prijaté HTTP bajty na úspešné načítanie katalógu 50 predmetov')}

*Čo graf ukazuje:* HTTP dáta, ktoré k6 prijalo na jednu úspešnú operáciu pri 20 požiadavkách/s, vrátane HTTP overheadu. Uvedené sú iba bezchybné katalógy a medián troch opakovaní. Jednotka kB tu znamená 1 000 bajtov.

Pri `yjuaa` to bolo približne **{fmt(a['http_received_kb_per_success_median_at_20'])} kB** na operáciu, pri `ncsof` približne **{fmt(b['http_received_kb_per_success_median_at_20'])} kB**. Pri 20 operáciách/s je to približne **109 kB/s oproti 460 kB/s**, teda viac než štvornásobný objem pri rovnakom počte 50 predmetov. Menší objem sám nepotvrdzuje lepší návrh; treba zohľadniť aj obsah a potreby používateľa.

Okrem HTTP údajov sa zaznamenávali prijaté a odoslané bajty backendu, databázy a generátora samostatne. Tieto počítadlá sa **nesčítavajú do celkového prenosu**, pretože rovnaká komunikácia backend–databáza je viditeľná na oboch stranách. Prenos prebiehal v internej Docker sieti; oneskorenie reálneho internetu a prehliadača sa nemeralo. V tomto experimente sa neurčila maximálna priepustnosť siete.

## 8. Čo výsledky umožňujú povedať a čo ešte zostáva otvorené

Dynamická analýza už poskytuje konkrétne dôkazy, že vybrané aplikácie dokážu po prihlásení spracovať **konkrétny aplikačný dátový scenár so syntetickými dátami**. Znamená to: pripravený študentský účet sa prihlási do pôvodného backendu a následne cez jeho API načíta katalóg 50 testovacích predmetov, prípadne pri `fxlou` desať položiek svojho rozvrhu. Beží skutočný aplikačný kód s jeho databázou a autentifikáciou a kontroluje sa odpoveď; nejde iba o odpoveď na `/` ani o umelo pripravenú odpoveď mimo aplikácie. Dáta sú zámerne testovacie, nie údaje reálnych študentov. Meranie však neoveruje, či endpoint pri každom načítaní vykonal nový databázový dotaz alebo použil cache, a nesimuluje celé používanie systému. Pri väčšine meraných projektov sa do 20 operácií/s zachovala správna funkcia. Zároveň sa ukázali prevádzkové limity požiadaviek, rozdiely v pamäťovej stope a veľkosti odpovedí a rast pamäte pri dlhšom používaní.

**Pri interpretácii treba zachovať tieto hranice:**

- Výsledky platia pre dostupnú vzorku a konkrétne scenáre. Nepokrývajú všetky projekty kohorty ani všetky funkcie zmeraných aplikácií.
- Meralo sa čítanie dát, nie zápisové operácie, celá používateľská cesta alebo vykresľovanie frontendu.
- Existuje dôkaz správania do testovaných 20 operácií/s. Maximálna kapacita aplikácií sa nehľadala.
- Tri opakovania pomáhajú zachytiť rozdiely medzi behmi. Nepredstavujú záruku štatistickej významnosti porovnania projektov.
- Počas nočnej dávky sa Mac podľa autora aktívne nepoužíval. Otvorené aplikácie a systémové procesy mohli vykonávať činnosť na pozadí. Generátor nemal neodoslané iterácie a kontroly telemetrie behy neoznačili ako obmedzené; to však samo osebe nepotvrdzuje úplnú neprítomnosť rušenia.
- Rast pamäte ani rozdiel medzi technológiami nepreukazuje chybu konkrétneho kódu. Bez ďalších dát nemožno rozdiely pripísať spôsobu používania AI.

Zmysluplné nadväzujúce otázky sú: čo spôsobuje rast pamäte, ako sa zmení správanie pri vyššej záťaži, koľko z rozdielov vysvetľuje objem odpovede a či sa dynamické výsledky zhodujú so statickou analýzou, spôsobom overovania v komunikácii s AI a skúsenosťami študentov zachytenými v súhrnoch. Tieto rozšírenia zatiaľ neboli realizované.

## 9. Podklady a opakovateľnosť

Pôvodné dáta a grafy zostali zachované. Upresnenie autora o nočnom behu bez aktívneho používania Macu je zapracované do interpretácie. Staršie označenie súbežného používania v metadátach bolo nastavením pred meraním, nie zistením aktivity používateľa; pôvodné záznamy sa spätne neprepisovali. Tento report používa len ukončenú finálnu dávku, bez predchádzajúcich pilotných a prerušených pokusov. K dispozícii sú aj konfigurácie jednotlivých projektov, identifikácia zdrojov a obrazov a logy behov. Pri `mkxup` bol navyše jeden pomocný účet na potlačenie pôvodného veľkého automatického seedu; meralo sa presne desať účtov. `fmalk` používal pôvodný vývojový režim inicializácie schémy. Takéto odchýlky sú evidované a treba ich zohľadniť pri porovnávaní.

- {link(raw / 'performance_candidates.csv', 'Pokrytie kandidátov a dôvody nezmerania')}
- {link(raw / 'performance_metrics.csv', 'Odozvy, počty operácií, chyby a HTTP prenosy')}
- {link(raw / 'performance_resources.csv', 'CPU, pamäť a kontajnerové sieťové údaje')}
- {link(raw / 'performance_runs.csv', 'Dokončené behy a ich časy')}
- {link(raw / 'performance_samples.csv', 'Časové vzorky vrátane záťaže hostiteľského stroja')}
- {link(charts / 'report_metrics.csv', 'Hodnoty použité v súhrnných grafoch a tabuľke tohto reportu')}
- {link(root / 'charts/README.md', 'Úplná kolekcia pôvodných 27 grafov')}
- {link(PROJECT_ROOT / 'docs/PERFORMANCE_ANALYSIS_SK.md', 'Podrobná metodika a výskumné otázky')}

Použité rozhrania opisuje [dokumentácia k6 k modelu záťaže](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/), [dokumentácia metrík k6](https://grafana.com/docs/k6/latest/using-k6/metrics/reference/) a [dokumentácia Docker Stats](https://docs.docker.com/reference/cli/docker/container/stats/).
'''
    # Group counts use ordinary spaces in Slovak text.
    for value in (operations, successes, errors):
        text = text.replace(f'{value:,}', f'{value:,}'.replace(',', ' '))
    report = root / 'REPORT_DYNAMICKA_ANALYZA_SK.md'
    report.write_text(text, encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=OUTPUT_ROOT / 'performance_full_cohort')
    args = parser.parse_args()
    print(generate(args.input_dir.resolve()))


if __name__ == '__main__':
    main()
