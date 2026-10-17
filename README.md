# Analýza GenAI v softvérovom inžinierstve

Python pipeline pre mixed-method analýzu anonymizovanej PSI kohorty: komunikácia
s GenAI, týždenné reflexie, projektové artefakty, Git história a dotazníkové dáta.
Samostatné fázy dopĺňajú technickú validáciu a meranie výkonu, pamäte a siete.
Finálna kohorta obsahuje 159 študentov; výkonová fáza používa vybranú vzorku.

## Štruktúra

| Adresár / modul | Obsah |
| --- | --- |
| `run_pipeline.py` a analytické moduly v koreni | Procesná analýza a technická inventarizácia |
| `run_technical_docker_batch.py` | Checkpointovaná Docker matrix |
| `run_tool_assisted_validation.py` | Produkčné buildy, HTTP smoke a ZAP |
| `performance/`, `run_performance_analysis.py` | Scenáre, testovacie dáta a výkonové merania |
| `generate_*.py`, `merge_*.py`, `monitor_*.py` | Reporty, grafy, zlučovanie a monitoring |
| `docs/` | Metodika a podrobné návody; `drafts/` je pracovný text práce |
| [results/](results/README.md) | Verzovaný výber finálnych výsledkov |
| `outputs/`, `.work/` | Lokálne generované výstupy a pracovné kópie, ignorované Gitom |
| `tests/` | Unit a integračné testy s malými testovacími dátami |

## Inštalácia

Python 3.11 alebo novší. Príkazy nižšie sa spúšťajú z koreňa naklonovaného
repozitára, ktorý môže mať ľubovoľný názov.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[performance]'
```

`pip install -e .` stačí pre základnú analýzu bez grafov a hostiteľskej telemetrie.
Extra `charts` pridáva Pillow a Matplotlib, `performance` aj psutil.
Závislosti sú definované v `pyproject.toml`; `performance/requirements.txt` je
kompatibilný vstup pre inštaláciu rovnakého extra z koreňa repozitára.
Po inštalácii funguje `python -m analysis.…` aj z iného pracovného adresára.

## Vstupy a cesty

Zdrojové dáta sú mimo tohto repozitára. Predvolený dátový koreň je nadradený
priečinok checkoutu:

```text
workspace/
├── anonymized_repos/<student_id>/{artifacts,genai}/
├── GenAI SE Data Anonymized.csv
├── GenAI in SE Data Testing.csv
└── analysis/                       # tento repozitár; názov nie je podmienkou
```

Všetky štyri runnery podporujú `--data-root /cesta/k/datasetu` a
`--output /cesta/k/vystupom`. Explicitné relatívne cesty sú voči aktuálnemu
pracovnému adresáru. Predvolené výstupy smerujú do `outputs/` v repozitári,
pracovné kópie do `.work/`. Vstupné zdrojové súbory sa neupravujú.

Úplná reprodukcia vyžaduje externý dataset vrátane dostupnej Git histórie.
Samotné naklonovanie repozitára sprístupní publikované výsledky a metodiku.

## Poradie analýz

### 1. Procesná analýza a inventár

```bash
PSI_TECH_EXECUTION=0 python -m analysis.run_pipeline --output outputs
```

Príkaz vytvorí EN/SK tabuľky, reporty a statické technické výstupy bez
inštalácie a spúšťania študentských projektov. Bez `PSI_TECH_EXECUTION=0`
pipeline zachováva pôvodný hybridný režim technického spúšťania.
Generované metodické súhrny sa ukladajú do `outputs/`, nie do `docs/`.

### 2. Technická Docker matrix

Vyžaduje spustený Docker a dostupné príslušné obrazy.

```bash
python -m analysis.run_technical_docker_batch --all --output outputs/docker_full_cohort
```

Runner pokračuje z checkpointov. Existujúce finálne výsledky vznikli zlúčením
shardov do `outputs/docker_full_cohort_merged`; postup zlučovania je v
[runbooku](docs/RUNBOOK_SK.md).

### 3. Tool-assisted validácia

Vyžaduje Docker, CLI `pack` a pre .NET príslušný SDK.

```bash
python -m analysis.run_tool_assisted_validation --all \
  --inventory outputs/docker_full_cohort/raw/technical_project_units.csv \
  --output outputs/tool_assisted_full_cohort
```

Detaily buildov, shardovania, HTTP sond a ZAP obsahuje
[metodika validácie](docs/TOOL_ASSISTED_VALIDATION_SK.md).

### 4. Výkonová analýza

Vyžaduje Docker a Python extra `performance`; k6 beží v kontajneri.

```bash
python -m analysis.run_performance_analysis \
  --inventory outputs/tool_assisted_full_cohort/raw/tool_validation_units.csv \
  --output outputs/performance_new_run
```

Predvolený inventár ukazuje na pôvodný zlúčený tool-assisted beh. Po naklonovaní
možno explicitne použiť aj publikovaný inventár v
`results/tool_assisted/raw/tool_validation_units.csv`; zdrojový dataset je stále potrebný.
`--quick --students hmdbd` spustí krátky pilot. Úplný protokol a interpretácia sú
v [metodike výkonu](docs/PERFORMANCE_ANALYSIS_SK.md).

Checkpointy kontrolujú fingerprint zdrojov, protokolu, prostredia a meracieho
kódu. Zmena kódu vrátane tohto refaktoru znamená nový fingerprint; pre nové
meranie použi nový výstupný adresár. Existujúce merania sa nemenia.

## Publikovanie výsledkov

```bash
python -m analysis.export_results
```

Export vyberie pôvodné finálne priečinky `en/`, `sk/`,
`docker_full_cohort_merged`, `tool_assisted_full_cohort_merged` a
`performance_full_cohort` pod `outputs/`. Kompletnosť výberu overí pred zápisom.
Pre iný koreň použi `--input-dir`; `--output` určuje cieľový snapshot.

`results/` je spravovaný snapshot: export ho nahrádza iba explicitným príkazom.
Bežné analýzy ho nemenia. Manifest obsahuje pôvod a kontrolné súčty jednotlivých
súborov. Merania sa kopírujú bez zmeny, v Markdown sa upravujú odkazy.
Záznamy jednotlivých meraní, časové vzorky, cache, pracovné kópie, checkpointy,
logy a piloty zostávajú v lokálnom `outputs/`. Pre úplný audit pôvodných behov
je potrebné zachovať aj tieto lokálne podklady alebo ich archivovať samostatne.

## Overenie

```bash
python -m unittest discover -s tests -t .
python -m analysis.run_pipeline --help
python -m analysis.export_results --help
```

Testy nevyžadujú celý dataset ani kompletné merania. Test pôvodnej kohorty číta
malý publikovaný inventár z `results/`.

## Metodické limity

Analýza komunikácie a reflexií používa konzervatívne heuristiky. Git churn
nepreukazuje kauzálnu väzbu medzi promptom a kódom. Výkonová vzorka bola vybraná
podľa dostupnosti a overených scenárov; nereprezentuje celú kohortu.
Podrobnosti: [procesná metodika](docs/README_ANALYSIS.md),
[technické poznámky](docs/TECHNICAL_ANALYSIS_NOTES_SK.md),
[finálne výsledky](results/README.md).
