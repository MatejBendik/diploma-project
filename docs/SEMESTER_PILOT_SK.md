# Pilot dynamickej analýzy aktuálneho semestra

## Účel a prvé výstupy

Samostatný runner `analysis.run_semester_analysis` spracuje zoznam odovzdaní,
spustí dodaný Docker Compose a vytvorí kartu každého projektu. Nevyžaduje
historický inventár HTTP dostupných jednotiek ani pôvodný anonymizovaný dataset.
Projekt bez adaptéra alebo bez možnosti merania dostane kartu s konkrétnou
prekážkou, nie vymyslené nulové výkonové hodnoty.

Výstup slúži ako podklad pre učiteľa a spätná väzba pred odovzdaním.
Nástroj neprideľuje známky, nevytvára poradie študentov a zatiaľ nemá schválené
číselné výkonnostné hranice. Statická analýza sa pripája cez `project_id` a
`snapshot.commit`; spoločné skóre nevzniká.

## Oznámené minimum a percentá

Päť rovnako vážených požiadaviek má po 20 percentuálnych bodov:

| ID | Oznámená požiadavka | Dostatočný pozorovaný dôkaz |
|---|---|---|
| `clean_start` | Čistý klon, iba Docker, bez lokálne pripravenej DB a externých súborov | Git HEAD snapshot a funkčný štart dodaného Compose bez opráv |
| `local_configuration` | Funkčná lokálna `.env.example`, bez súkromných/cloudových kľúčov | Príklady skopírované do pracovnej kópie, funkčný scenár v internej runtime sieti a bez zdedených aplikačných premenných |
| `automatic_data` | Automatická inicializácia databázy a testovacích dát | Pri nových volumes funguje login a obsahovo overené čítanie bez vlastného seedu alebo `docker exec` |
| `readiness_http` | Endpoint pripravenosti aplikácie | Očakávaný úspešný HTTP status a deklarované obsahové podmienky |
| `readiness_database` | Readiness zahŕňa databázu | Po zastavení samostatnej DB endpoint odpovie HTTP 503 |

Pozorovanie použiteľných dát nepreukazuje interný spôsob tvorby tabuliek.
Readiness sa testuje dynamicky; konštantná odpoveď HTTP 200 nestačí na potvrdenie
väzby na databázu. Pri zabudovanej SQLite/H2 alebo bez samostatnej DB služby je
negatívny test zatiaľ **neoverený**, nie nesplnený. Výpadok backendu alebo timeout
po odstavení DB nie je potvrdením správnej readiness odpovede.
Iný formát nepripravenosti, napríklad HTTP 200 s osobitným JSON stavom, zatiaľ
vyžaduje manuálne overenie; obyčajná poškodená JSON odpoveď sa nesmie počítať
ako úspešný dôkaz detekcie výpadku DB.

Každé kritérium má stav `passed`, `failed`, `not_verified` alebo `invalid`:

- **Potvrdené splnenie** = počet `passed` / 5 × 100.
- **Pokrytie overením** = (`passed` + `failed`) / 5 × 100.
- **Rozsah po dooverení** = od potvrdeného percenta po
  (`passed` + `not_verified` + `invalid`) / 5 × 100.
- `passed_among_verified_percent` je doplnkový údaj v JSON/CSV; pri nulovom
  pokrytí je `null`. Nepoužíva sa ako hlavné skóre.

Príklad: tri splnené, jedna nesplnená a jedna neoverená požiadavka znamenajú
**60 % potvrdené, 80 % pokrytie, rozsah 60–80 %**. Dve splnené a tri neoverené
znamenajú 40 % potvrdené, rozsah 40–100 %; nejde o potvrdenie troch zlyhaní.

Percentá nie sú známka ani percentil kohorty. Váhy sú transparentný pilotný
súhrn oznámeného minima, nie schválená bodovacia rubrika. Pri
`submission_kind=historical` alebo `fixture` a pri variante `diagnostic` sú
percentá `null`; staršie projekty tak nedostávajú hodnotenie podľa nových podmienok.

Login, obsah dát, pozorované pády/OOM a funkčná kontrola po záťaži sú samostatné
doplnkové kritériá. Nepridávajú automatické body do percenta minima.

## Podklady od študenta a príprava adaptéra

Záväzné minimum vyššie je oddelené od nového odporúčania doplniť README podľa
[krátkych pokynov](SEMESTER_STUDENT_README_SK.md). Chýbajúci opis API je
prekážka prípravy nášho adaptéra; spätne z neho nevzniká nesplnená nová povinnosť.

Analyzátorovi pripravíme [manifest](../examples/semester/manifest.example.json)
a [adaptér](../examples/semester/adapter.example.json). Cesty `source` a
`adapter` sú relatívne k manifestu alebo absolútne. Cesty v adaptéri sú relatívne
ku koreňu zdrojov. `compose.directory` určuje pracovný adresár Compose;
`compose.files` zachováva poradie dodaných Compose súborov. Všetky aktívne
služby sa spustia, role `initializer` označujú jednorazové inicializačné úlohy.

Adaptér pripravuje hodnotiteľ podľa README a overeného API. Nesmie meniť
aplikačný príkaz, vstupné dáta, limity aplikácie ani schému. Obsahuje:

- Compose súbory, service→role mapovanie a interný backendový port;
- kopírovanie dodaných príkladov konfigurácie, napríklad `backend/.env.example`
  → `backend/.env`; obsah príkladov sa nedopisuje ani neopravuje;
- readiness cestu, status a voliteľné JSON podmienky `path`/`equals`;
- voliteľnú `readiness.database_service` pre negatívny test;
- syntetické účty, cestu loginu, status a bearer `token_path` alebo cookie
  autentifikáciu s explicitnými `cookie_names`;
- čítací endpoint, cestu k JSON poľu, nenulový očakávaný počet, povinné polia,
  voliteľné unikátne značky a `expected_items` s vybranými referenčnými hodnotami;
- `scenario_id`, opis fixture a poznámku k deklarovanému rate limitingu.

Cookie režim nevyžaduje JSON token. Interaktívny OAuth, prehliadačové prihlásenie,
vlastné podpisovanie požiadaviek a iné neimplementované mechanizmy sa označia
ako nepodporované, nie ako chybný študentský login.

V manifeste evidujeme `preparation.minutes` ako ručne zaznamenaný čas prípravy
adaptéra; neznámy čas je `null`, nie nula. `preparation.interventions` obsahuje
zásahy do projektu. Nenulový zoznam zásahov vyžaduje samostatný variant
`diagnostic`. Pôvodný `submitted` výsledok sa neprepisuje.

## Spustenie a interpretácia protokolu

Použi inštaláciu z [README](../README.md), extra `performance`, spustený Docker
a Docker Compose v2. Kontajnery potrebujú byť natívne podporované na hostiteľovi.

```bash
# Overenie vstupov a vytvorenie kariet bez spúšťania Dockeru.
python -m analysis.run_semester_analysis \
  --manifest /cesta/manifest.json --validate-only \
  --output outputs/semester_input_review

# Najprv spustenie a funkčný základ na čistých dátach.
python -m analysis.run_semester_analysis \
  --manifest /cesta/manifest.json --prepare-only \
  --output outputs/semester_pilot

# Pokračovanie plným protokolom v rovnakom výstupe a prostredí.
python -m analysis.run_semester_analysis \
  --manifest /cesta/manifest.json --output outputs/semester_pilot

# Krátky technický pilot používa odlišný protokol aj výstup.
python -m analysis.run_semester_analysis \
  --manifest /cesta/manifest.json --quick --output outputs/semester_quick

# Obnova čitateľných výsledkov nevyžaduje Docker ani vstupný dataset.
python -m analysis.run_semester_analysis \
  --report-only --output outputs/semester_pilot
```

Predvolený plný protokol preberá pôvodné meranie: tri nezávislé stupňované behy,
každý s 30 s pokoja, 30 s rozohriatia pri 1/s a 1/5/10/20 operáciami/s po 60 s.
Medzi fázami je 10 s na dokončenie požiadaviek. Nasleduje samostatný čistý beh
s 30 s pokoja, 900 s pri 1/s a 120 s pozorovania zotavenia. Potom sa znova
overí login a obsah dát. Negatívny test DB beží len v oddelenom preflighte;
jeho odstavenie DB sa nepočíta medzi pády pri meraní stability.

Backend má 2 CPU/1 GiB, samostatná DB 1 CPU/1 GiB a generátor 1 CPU/512 MiB.
Ostatné dlhobežiace služby majú v tejto verzii limit backendu. Limity a image ID
sa uchovávajú po službách. Zabudovaná DB sa započítava do backendu; nesčítavame
sieťové prenosy služieb do zavádzajúceho spoločného čísla. Počet účtov a objem
dát určuje overený adaptér, nie pevná požiadavka na desať účtov alebo 50 predmetov.

`--quick` má jedno opakovanie, 3 s pokoja a warmupu, 5 s na každý záťažový stupeň,
10 s dlhého behu, 3 s zotavenia a 2 s drain. Je to technický test, nie podklad
pre poradie výkonu. Malé časové okná môžu obsahovať hraničnú iteráciu navyše.
`--protocol file.json` mení známe parametre; zmeny sa odtlačia do fingerprintu.

Meriame latenciu úspešných a obsahovo správnych odpovedí, všetky a úspešné
operácie/s, HTTP 429, HTTP 5xx, obsahové chyby, ostatné HTTP chyby, timeouty,
neodoslané iterácie, CPU, pamäť a sieťové počítadlá. Login a kontrolné čítania
sa evidujú v `functional.json`, warmup má vlastnú fázu. Ich požiadavky môžu
spotrebovať rozpočet obmedzovača, hoci nie sú súčasťou hlavnej čítacej záťaže.

Nástroj nemá výkonnostný prah úspešnosti: HTTP 429 je samostatné pozorovanie,
nie automatický trest alebo bonus. Ani 20/s nie je zistená maximálna kapacita.
Aktuálne ide o jedného lokálneho klienta/generátor a striedanie dodaných účtov,
nie geograficky distribuovaných používateľov. Pôvodný IP experiment zostáva
samostatnou diagnostikou a jeho matica sa tu nespúšťa.

Beh je neplatný pri nedostatočnej telemetrii (menej než 80 % očakávaných vzoriek,
chýbajúce CPU/pamäť alebo chyba zberu), chýbajúcej telemetrii hostiteľa,
priemernom CPU hostiteľa nad 85 %, CPU generátora nad 90 % jedného jadra,
chýbajúcich operáciách/začiatku fázy alebo neodoslaných iteráciách. Neplatný beh
sa raz zopakuje; pôvodný pokus ostáva v audite. To sú kontroly meradla,
nie prahy kvality aplikácie. Pády a OOM aplikácie sa uchovávajú ako pozorované
zlyhania, nie ako obyčajný chýbajúci p95.

## Izolácia, snapshoty a obnova

Git projekt sa kopíruje zo sledovaných bajtov HEAD, nie z lokálnych úprav;
karta uvádza commit, zdrojový hash aj prítomnosť necommitnutých zmien. Adresárový
vstup je podporovaný, ale nemôže potvrdiť čistý klon. Syntetické fixtures používajú
adresárový snapshot aj pri umiestnení v tomto repozitári.

Každý pokus dostane novú pracovnú kópiu, Compose namespace, kontajnery, sieť a
volumes. Študentské build príkazy, migrácie, seedy a entrypointy sa zachovávajú.
Infraštruktúrne odchýlky sú explicitné: odstránenie publikovaných host portov,
scoped názvy prostriedkov a obrazov, interné runtime siete, vypnutie automatických
reštartov a nastavenie limitov CPU/pamäte. Build môže sťahovať verejné závislosti;
runtime nemá prístup ku cloudovým službám. Iné kontajnery sa nepozastavujú.

Externé volumes/siete, bindy mimo pracovnej kópie, host networking, privilegované
služby, profily, škálovanie a ďalšie neimplementované prevádzkové mechanizmy
vyžadujú manuálne posúdenie. Nepodporovaná konfigurácia nie je zlyhaný študentský
build. `.env` a podobné súkromné súbory sa nekopírujú; príklady `.env*.example`
sa zachovajú. Nástroj neprenáša aplikačné premenné prostredia hodnotiteľa.

Zámok sa zdieľa s existujúcim výkonovým runnerom. Dokončené úlohy sa pri obnove
preskočia. Rozpracovaný pokus sa uprace podľa zaznamenaného vlastníka a začne
odznova na čistých dátach. Zmena zdrojov, adaptérov, protokolu, meracieho kódu
alebo prostredia vyžaduje nový výstup; staré metadáta sa neprepíšu. Pre opravený
commit použi nový výstupný adresár a zachovaj predchádzajúcu kartu.

Upratovanie používa presné ownership labels a pred odstránením ich znova overí.
Nerobí globálny prune ani nescoped Compose down. Obrazy po meraní ostávajú na
reprodukciu; kontajnery, siete a dátové volumes sa odstránia. Pri chybe upratovania
ostáva vlastník v checkpointe na ďalší pokus. Pracovné kópie a logy zostávajú
lokálne na audit; skontroluj ich obsah pred zdieľaním.

## Súbory výsledkov a vzor karty

| Súbor | Účel |
|---|---|
| `REPORT_SEMESTER_SK.md` | Prehľad projektov bez poradia |
| `cards/<project_id>--<variant>.md` a `.json` | Karta, kritériá, percentá, dôvody a odkazy na dôkazy |
| `raw/summary.csv` | Spájanie výsledkov so statickou analýzou podľa ID a commitu |
| `raw/metrics.csv` | Výsledky jednotlivých fáz a pokusov vrátane neplatných |
| `raw/resources.csv` | CPU, pamäť, prenosy a zotavenie po službách |
| `cohort.json` | Strojový súhrn celej vzorky |
| `semester_metadata.json` | Protokol, meracie prostredie a fingerprint |
| `configurations/`, `checkpoints/`, `runs/` | Adaptéry, stav obnovy, logy a merací audit |

Vzor karty sa dá vytvoriť bez aktuálnych projektov:

```bash
python -m analysis.run_semester_analysis \
  --manifest examples/semester/manifest.fixture.json --quick \
  --output outputs/semester_fixture
```

Fixture je malý syntetický AIS s backendom a samostatnou SQLite DB službou.
Automaticky pripraví dve kontá a päť predmetov. Je viditeľne označený `fixture`
a nemá percentuálne hodnotenie tohtoročných požiadaviek. Na vytvorenie nemeranej
ukážky použi `--validate-only` a iný výstupný adresár.

## Akceptácia a pilot s aktuálnymi projektmi

Prípravná fáza je hotová, keď existujú pokyny, adapter/manifest šablóny, spustiteľný
Compose režim a overené karty aj pre neúspešný alebo neoveriteľný projekt.
Technické testy pokrývajú inicializáciu, zlý login, HTTP 200 s nesprávnym obsahom,
HTTP 429, pád, readiness nezávislú od DB, cookie login, telemetriu, percentá,
obnovu a vlastníctvo upratovaných prostriedkov.

```bash
python -m unittest tests.test_semester_analysis
PSI_SEMESTER_DOCKER=1 python -m unittest tests.test_semester_docker
python -m unittest discover -s tests -t .
```

Keď budú dostupné aktuálne projekty:

1. Vybrať 3–5 rozpracovaných odovzdaní a potvrdiť spoločnú povinnú čítaciu
   operáciu podľa zadania; predvolený návrh je katalóg predmetov.
2. Pripraviť adaptéry, zaznamenať ručný čas a oddeliť prípadné diagnostické zásahy.
3. Spustiť preflight, odovzdať konkrétne prekážky študentom a až potom plný pilot.
4. Po opravách zmerať nové commity do nových výstupov; porovnať zmenu správania.
5. S učiteľmi kalibrovať prevádzkovú záťaž a prípadné hodnotiace hranice pred
   ich použitím na známkovanie. Porovnávať len rovnocenné scenáre a objemy dát.

Historické a syntetické projekty overujú nástroj; nenahrádzajú pilot aktuálnej
kohorty. Zápisové scenáre, aktívny bezpečnostný audit, extrémne preťaženie,
hľadanie maximálnej kapacity a spoločné staticko-dynamické skóre nie sú súčasťou v1.
