# Runtime diagnostika tool-assisted analýzy

Tento priečinok dopĺňa pôvodnú runtime klasifikáciu o hrubú diagnostiku príčin. Nejde o manuálne potvrdené root-cause zistenia; kategórie vznikajú z exit kódu, Docker inspect stavu, HTTP sondy a zachytených tail logov.

Stručne: pôvodný graf vedel povedať, či bol obraz HTTP dostupný, či proces bežal alebo či runtime zlyhal. Táto nadstavba ide o krok ďalej a snaží sa vysvetliť, čo sa za daným stavom pravdepodobne skrýva.

## Kľúčové zistenia

- Diagnostika sa vzťahuje na 120 úspešne zostavených obrazov.
- Python: 19 úspešne zostavených obrazov; 19 skončilo s exit code 0 bez runtime logov.
- To znamená, že Python problém v tejto vzorke nevyzerá primárne ako klasický crash s tracebackom, ale ako nesplnenie očakávania, že kontajner bude dlho bežiaca HTTP služba.
- Chýbajúci launch proces je samostatná kategória: obraz vznikol, ale buildpack neurčil predvolený proces. Je to dobrý kandidát na ďalšiu analýzu run instructions a frontend/backend charakteru jednotiek.
- Pri stave `process_alive_http_unreachable` sa oplatí sledovať porty v logoch. Ak aplikácia vypíše napríklad neštandardný port, môže ísť skôr o limit sondy než o pád aplikácie.

## Čo znamenajú runtime stavy

### HTTP dostupné

`HTTP dostupné` znamená, že kontajner zostal bežať a HTTP sonda dostala odpoveď zo služby. Nemusí ísť iba o stav `200 OK`; aj `401`, `403`, `404` alebo `500` dokazujú, že na danom porte odpovedá HTTP server.

Príklad z dát: `aejxc-02-frontend` odpovedal na porte `8080` so statusom `200`, preto sa nad ním dal spustiť aj OWASP ZAP Baseline scan.

### Proces beží, HTTP nedostupné

`Proces beží, HTTP nedostupné` znamená, že kontajner po štarte nespadol, ale HTTP sonda nenašla odpovedajúcu službu. Môže to znamenať neštandardný port, dlhší štart aplikácie, iný protokol, závislosť od externej služby alebo limit našej sondy.

Príklad z dát: `ahujk-02-backend` bol Java/Spring Boot proces, ktorý podľa logov spustil Tomcat na porte `5174`. Naša sonda kontrolovala bežné porty ako `8080`, `3000`, `8000`, `5000` a `80`, takže tento prípad diagnostika označila ako `Sonda minula reálny port`.

### Runtime zlyhal

`Runtime zlyhal` znamená, že obraz sa podarilo vytvoriť, launch proces existoval a kontajner sa pokúsil spustiť, ale aplikácia počas štartu spadla alebo skončila tak, že nevznikla bežiaca služba. Toto je silnejší negatívny signál než chýbajúci launch proces, pretože tu už aplikácia reálne dostala pokus o štart.

Typické príčiny sú chýbajúca databáza, chýbajúci `.env`, chýbajúci secret, chýbajúci modul, chybný import alebo výnimka pri inicializácii aplikácie.

Príklady z dát:

- `erhwi-01-project_backend`: Node backend spadol na `connect ECONNREFUSED 127.0.0.1:5432`, teda očakával PostgreSQL databázu, ktorá v experimente nebežala.
- `aejxc-01-root`: .NET backend skončil na SQLite chybe `unable to open database file`, čiže problém bol pri perzistencii/databázovom súbore.
- `cgelk-02-frontend`: Node frontend hlásil `ERR_MODULE_NOT_FOUND` pre balík `@vitejs/plugin-react`, čiže runtime štart narazil na chýbajúci modul.

### Chýba launch proces

`Chýba launch proces` znamená, že produkčný builder vytvoril obraz, ale neurčil predvolený proces, ktorý sa má po spustení kontajnera vykonať. Inak povedané: projekt je zabalený do obrazu, ale obraz nevie, či má spustiť napríklad `npm start`, `node server.js`, `python app.py`, `java -jar app.jar` alebo `dotnet App.dll`.

Typický príklad pri Node.js je `package.json`, ktorý obsahuje iba build skript:

```json
{
  "scripts": {
    "build": "vite build"
  }
}
```

Taký projekt môže ísť zostaviť, ale kontajner nemá jasný defaultný štartovací príkaz. Často ide o statický frontend, knižnicu, prototyp alebo projekt bez run instructions. V našich dátach je to veľmi časté pri Node.js jednotkách.

### Proces skončil úspešne bez servera

`Proces skončil úspešne bez servera` znamená, že launch proces existoval a kontajner sa spustil, ale proces skončil s `exit code 0` a nezostal bežať žiadny HTTP server. Z pohľadu operačného systému to vyzerá úspešne, ale z pohľadu dynamickej analýzy to nie je dostupná webová aplikácia.

Príklady podobného správania:

```bash
python seed.py
python manage.py migrate
python main.py
```

Ak takýto príkaz iba pripraví dáta, vypíše informáciu alebo ukončí skript, kontajner skončí korektne, ale HTTP sonda nemá čo testovať.

Dôležité zistenie pre Python: všetkých 19 úspešne zostavených Python obrazov skončilo práve takto. Preto nejde primárne o dôkaz, že Python aplikácie mali 100 % chybový crash. Presnejšie je povedať, že z dostupných repozitárov a automatickej buildpack konfigurácie nevznikla dlho bežiaca HTTP služba.

### Runtime nespustený

`Runtime nespustený` znamená, že sa projekt do runtime fázy vôbec nedostal. Dôvodom je zlyhaný build alebo nepodporovaný typ jednotky. Tento stav nehovorí nič priame o tom, či by aplikácia fungovala po manuálnom nastavení.

## Ako čítať nové diagnostické kategórie

Diagnostické kategórie sú odvodené z logov a stavov kontajnera. Majú pomôcť pri interpretácii, ale nenahrádzajú manuálny debugging konkrétneho projektu.

- **Databáza / perzistencia pri štarte**: aplikácia spadla pri databáze alebo súborovej perzistencii, napríklad PostgreSQL na `127.0.0.1:5432` alebo SQLite súbor.
- **Chýbajúca konfigurácia alebo secret**: logy naznačujú chýbajúci `.env`, premennú prostredia, API kľúč, JWT secret alebo connection string.
- **Chýbajúci modul / import**: aplikácia sa nespustila, lebo chýbal runtime modul alebo vstupný súbor, napríklad `Cannot find module` alebo `ERR_MODULE_NOT_FOUND`.
- **Sonda minula reálny port**: proces bežal a logy naznačili port mimo bežnej sady sondovaných portov.
- **Proces beží, HTTP príčina nejasná**: kontajner zostal bežať, ale z tail logov nebolo možné spoľahlivo určiť, prečo HTTP sonda nedostala odpoveď.

## Počty podľa kategórie

- Chýba predvolený launch proces: 41.
- HTTP dostupné: 19.
- Proces skončil úspešne bez servera: 19.
- Proces beží, HTTP príčina nejasná: 16.
- Iné / nerozpoznané: 9.
- Databáza / perzistencia pri štarte: 7.
- Chýbajúci modul / import: 5.
- Sonda minula reálny port: 2.
- Chýbajúca konfigurácia alebo secret: 2.

## Grafy

### Diagnostické kategórie runtime výsledkov
![Diagnostické kategórie runtime výsledkov](01_runtime_diagnostic_categories.png)

Graf ukazuje, čo sa stalo po úspešnom vytvorení obrazu: či služba odpovedala, chýbal launch proces, proces skončil bez servera, aplikácia padla na databáze alebo sonda nenašla HTTP službu.

### Diagnostika podľa ekosystému
![Diagnostika podľa ekosystému](02_runtime_diagnostics_by_ecosystem.png)

Graf rozkladá rovnaké kategórie podľa Node.js, Python, Java/Maven a .NET. Je vhodný na vysvetlenie, prečo nestačí povedať iba `runtime failed`.

### Python runtime diagnostika
![Python runtime diagnostika](03_python_runtime_diagnostics.png)

Graf izoluje Python prípady. V aktuálnych dátach všetky úspešne zostavené Python obrazy skončili s exit code 0 bez runtime logov, čiže skôr ako krátko bežiaci proces než ako webová služba.

## Regenerovanie

```bash
/Users/matejbendik/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m analysis.generate_runtime_diagnostics --input-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/tool_assisted_full_cohort_merged --output-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/tool_assisted_full_cohort_merged/runtime_diagnostics
```

## Výstupy

- `runtime_diagnostics_units.csv`: diagnostika po jednotlivých projektových jednotkách.
- `runtime_diagnostics_summary.csv`: agregácia podľa ekosystému, runtime stavu a diagnostickej kategórie.
