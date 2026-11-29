# Súhrn dynamickej analýzy projektov PSI

**Výsledky k 25. novembru 2026**

V kohorte **159 študentov** má po doplnení odovzdaní aspoň jednu detegovanú projektovú jednotku **149 študentov**, pôvodne 101. Doplnená dávka pridala **155 jednotiek od 48 študentov**, **8 projektov s odpoveďou na automatickú HTTP sondu** a **12 projektov s výkonovými dátami**.

Spolu má výkonové dáta **25 projektov**. Pri **24 projektoch** sú platné všetky štyri behy. Z nich **22** zvládlo celý protokol bez chybných operácií alebo neodoslaných iterácií. Dva pôvodné projekty vracali HTTP 429. Pri doplnenom projekte `ipekm` sa pri najvyššej záťaži opakovane prejavili timeouty.

## Pokrytie a výsledky Docker validácie

Pri doplnení sa použilo 49 repozitárov artefaktov na vetve `master` a projekt `lvxdh` z `genai/ais-tuke`. Pri `lodby` chýbal projekt. Inventár našiel jednotky pri 48 z 50 dostupných odovzdaní. Pri `dlpzo` (PHP a SQL) a `oitgh` (Django prototyp) nevytvoril jednotku podľa použitých markerov. Projektová jednotka môže byť backend, frontend alebo samostatná Compose konfigurácia. Jeden študent môže mať viac jednotiek.

| Ukazovateľ | Pôvodná dávka | Prírastok | Spolu |
| --- | ---: | ---: | ---: |
| Študenti s aspoň jednou detegovanou jednotkou | 101 | **48** | **149** |
| Detegované a vyhodnotené jednotky | 237 | **155** | **392** |
| Jednotky s podporovaným produkčným builderom | 198 | 130 | 328 |
| Úspešne vytvorené Docker obrazy | 120 | **95** | **215** |
| Neúspešné pokusy o build | 78 | 35 | 113 |
| Jednotky bez podporovaného buildera | 39 | 25 | 64 |
| Študenti s aspoň jedným úspešným buildom | 83 | 41 | 124 |
| Jednotky s HTTP odpoveďou | 19 | **8** | **27** |
| Študenti s aspoň jednou HTTP odpoveďou | 16 | **8** | **24** |

Pokrytie inventárom vzrástlo z **63,5 % na 93,7 % kohorty**. Produkčný builder vytvoril obraz pre **215 z 328 podporovaných jednotiek (65,5 %)**. Z týchto 215 obrazov pri 84 chýbal predvolený štartovací proces, pri 74 zlyhal pokus o štart alebo proces skončil pred sondou, pri 30 zostal proces aktívny bez HTTP odpovede a pri 27 sonda dostala odpoveď. Tá zahŕňala 11 odpovedí HTTP 200, 14 odpovedí HTTP 404 a 2 odpovede HTTP 400. Odpoveď potvrdzuje dostupnosť služby na skúšanom porte. Funkčnosť vybraného dátového toku overuje až nasledujúci krok. [Pôvodná validácia](tool_assisted/raw/tool_validation_units.csv) · [Doplnená validácia](../outputs/performance_master_2026-11-24/validation_units.csv)

Z ôsmich novo dostupných projektov sa samostatne merali `fxuuw` a `qfhte`. Pri `hjcjh`, `jeczt`, `lvxdh`, `mmqgv`, `wvgle` a `zisff` máme výsledok automatickej sondy. Ďalších desať nových backendov získalo výkonové dáta po projektovo špecifickom zostavení a funkčnej kontrole s lokálnou databázou a syntetickými dátami. [Výsledky podľa projektov](../outputs/performance_master_2026-11-24/project_outcomes.csv)

![Pokrytie všetkých 159 študentov podľa najsilnejšieho výsledku](dynamicka_analyza_grafy/pokrytie_159_studentov.png)

Každé anonymizované ID má jednu farbu. Ak máme k rovnakému odovzdaniu úspešný build, HTTP odpoveď aj výkonový beh, graf ho počíta vo výkonovej kategórii. Tabuľka vyššie počíta dôkazy v každej fáze.

## Súhrn výkonového merania

| Ukazovateľ | Pôvodná dávka | Prírastok | Spolu |
| --- | ---: | ---: | ---: |
| Posúdené kandidátske projekty | 16 | 13 | 29 |
| Projekty s aspoň jedným platným behom | 13 | **12** | **25** |
| Projekty so všetkými štyrmi platnými behmi | 13 | **11** | **24** |
| Z nich bez chybných operácií a neodoslaných iterácií | 11 | **11** | **22** |
| Platné behy | 52 | 45 | 97 |
| Behy s obmedzenou kvalitou výsledku | 0 | 7 | 7 |
| Operácie v platných behoch | 96 054 | 82 174 | 178 228 |
| Úspešné operácie v platných behoch | 83 499 | 82 174 | 165 673 |
| Chybné alebo odmietnuté operácie v platných behoch | 12 555 | 0 | 12 555 |

Počty operácií zahŕňajú merané stupne a 15-minútovú záťaž, bez prihlásenia, funkčnej kontroly a rozohriatia. V platných behoch bolo **0 timeoutov a 0 neodoslaných iterácií**. Obmedzené behy doplnenej dávky zaznamenali **4 245 timeoutov a 2 542 neodoslaných iterácií**. Neodoslaná iterácia je požiadavka, ktorú k6 pre nedostatok voľných virtuálnych používateľov nezačalo. Výkonová časť trvala pôvodne **7 h 38 min** a v doplnenej dávke **7 h 26 min**. [Pôvodné metriky](performance/raw/performance_metrics.csv) · [Doplnené behy](../outputs/performance_master_2026-11-24/measurement/raw/performance_runs.csv)

- **`mkxup` a `ziggv`** vracali HTTP 429. Pri požadovaných 20 operáciách/s dosiahol `mkxup` približne 1,02 úspešnej operácie/s a `ziggv` 0. Pôvodné obmedzovače požiadaviek boli aktívne. [Pôvodný výkonový report](performance/REPORT_DYNAMICKA_ANALYZA_SK.md)
- **`ipekm`** dokončil 15-minútový beh pri 1 operácii/s s 901 úspešnými operáciami a p95 97,40 ms. Pri 20 operáciách/s malo všetkých šesť pokusov 700 až 716 timeoutov a 414 až 427 neodoslaných iterácií na pokus. [Metriky doplnenej dávky](../outputs/performance_master_2026-11-24/measurement/raw/performance_metrics.csv)
- **`gczuo`** mal pri jednom pokuse výpadok telemetrie. Opakovaný pokus prešiel a projekt má štyri platné behy. **`ckbfi`** sa do výkonového merania nedostal pre typovú chybu v PDF exporte pri produkčnom builde Next.js. [Výsledky doplnenej dávky](../outputs/performance_master_2026-11-24/README_SK.md)

![Porovnanie úspešných operácií za sekundu a p95 pri záťaži 20 operácií za sekundu pre 25 projektov](dynamicka_analyza_grafy/vykon_25_projektov.png)

V grafe je všetkých 25 projektov s výkonovými dátami. Priepustnosť a odozva vychádzajú z platných opakovaní pri 20 operáciách/s. Pri `ipekm` sú pri tomto stupni k dispozícii obmedzené pokusy, pri `ziggv` je priepustnosť nulová a p95 úspešnej odozvy chýba. Rozvrh `fxlou` je označený kosoštvorcom.

## Technológie v meranej vzorke

![Frameworky a databázy pôvodných a doplnených backendov](dynamicka_analyza_grafy/technologie_meranych_backendov.png)

**Python sa vo výkonovom meraní objavil prvýkrát.** Pribudli tri aplikácie **FastAPI**, jedna **Flask** a jeden backend **NestJS** na Node.js. Šesť ďalších projektov používalo Express a jeden Spring Boot. Po rozšírení má meraná vzorka **18 backendov s PostgreSQL, 5 so SQLite a 2 s H2**. [Kontext pôvodných backendov](../performance/backend_context.json) · [Konfigurácie nových backendov](../outputs/performance_master_2026-11-24/measurement/raw/performance_configurations.csv)

## Výsledky nových projektov pri 20 operáciách/s

Všetkých jedenásť projektov s platnými stupňovanými behmi načítavalo katalóg 50 predmetov. Dosiahli **20,00 až 20,02 úspešnej operácie/s** bez chybných alebo neodoslaných požiadaviek. Tabuľka zobrazuje medián troch platných opakovaní. p95 je čas, do ktorého sa zmestilo približne 95 % úspešných odpovedí v príslušnom opakovaní. Pracovná pamäť je priemer za meranú fázu po odpočítaní neaktívnej súborovej cache, následne zhrnutý mediánom. Prijaté HTTP dáta zahŕňajú aj réžiu protokolu.

| Projekt | Backend / databáza | p95 (ms) | Úspešné op./s | CPU backendu (%) | Pamäť backendu (MiB) | Prijaté HTTP (kB/op.) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `agjdy` | FastAPI / PostgreSQL | 7,31 | 20,00 | 10,98 | 70,91 | 9,08 |
| `fxuuw` | Express / PostgreSQL | 11,00 | 20,02 | 15,04 | 52,51 | 22,62 |
| `gczuo` | Spring Boot / PostgreSQL | 20,93 | 20,02 | 19,46 | 257,20 | 8,08 |
| `hbmhy` | Express / SQLite | 5,19 | 20,00 | 9,21 | 42,51 | 4,63 |
| `hddsp` | NestJS / PostgreSQL | 9,64 | 20,02 | 15,89 | 68,96 | 19,50 |
| `jtmig` | Express / PostgreSQL | 9,56 | 20,02 | 13,75 | 87,54 | 18,06 |
| `qfhte` | Express / PostgreSQL | 9,58 | 20,00 | 8,58 | 50,86 | 20,07 |
| `rlijm` | Express / PostgreSQL | 7,16 | 20,00 | 10,97 | 53,43 | 9,55 |
| `wfxmw` | Express / PostgreSQL | 6,76 | 20,02 | 10,81 | 61,74 | 5,33 |
| `xmaxu` | FastAPI / PostgreSQL | 29,57 | 20,02 | 38,55 | 67,29 | 5,66 |
| `zkjuv` | Flask / SQLite | 7,52 | 20,00 | 12,79 | 44,78 | 11,37 |

- **Odozva pri 20 operáciách/s.** p95 bezchybných katalógov pri 20 operáciách/s bol pôvodne 5,6 až 17,1 ms a v doplnenej dávke 5,2 až 29,6 ms. Pôvodný projekt `fxlou` čítal rozvrh s desiatimi položkami pri p95 4,3 ms.
- **CPU, pamäť a prenos.** Pri nových bezchybných katalógoch bolo pri 20 operáciách/s priemerné CPU backendu **8,6 až 38,5 % jedného jadra**, pracovná pamäť **42,5 až 257,2 MiB** a prijatý HTTP prenos **4,63 až 22,62 kB na úspešné načítanie**. SQLite bežala v backende, pri PostgreSQL sa spotreba databázového kontajnera zaznamenávala samostatne.
- **Pamäť po záťaži.** Pri všetkých 12 novo meraných projektoch zostala priemerná pracovná pamäť backendu v dvojminútovej fáze zotavenia vyššia než pred záťažou, o **2,1 až 39,4 MiB**. Na určenie príčiny by bolo potrebné dlhšie meranie a profilovanie alokácií.

[Metriky k6](../outputs/performance_master_2026-11-24/measurement/raw/performance_metrics.csv) · [Telemetria CPU, pamäte a siete](../outputs/performance_master_2026-11-24/measurement/raw/performance_resources.csv) · [Grafy doplnenej dávky](../outputs/performance_master_2026-11-24/measurement/charts/README.md)

![Rozdiel pracovnej pamäte pred a po záťaži pri všetkých 25 projektoch](dynamicka_analyza_grafy/pamat_po_zatazi_25_projektov.png)

Graf zahŕňa všetkých 25 projektov s platným dlhým behom pri 1 operácii/s vrátane `ipekm`. Zobrazuje rozdiel medzi priemernou pracovnou pamäťou backendu pred záťažou a počas dvoch minút zotavenia.

## Metodika a interpretácia

- **Statické podklady.** Miroslavove profily sa pripojili podľa anonymizovaného ID. Informácie o koreňoch projektu, frameworku, databáze a ORM usmernili výber backendu. Odkazy na Compose súbory, migrácie, API dokumentáciu a seedy urýchlili prípravu adaptéra. Pri `agjdy` sa PostgreSQL potvrdila v konfigurácii a schéma v modeloch SQLAlchemy. Pri `qfhte` sa použila dodaná SQL schéma so syntetickými dátami. Pri `ipekm` vznikla čistá SQLite databáza z modelov. [Statické profily](../../genai-triangulation/prispevky/staticka_output/README.md) · [Konfigurácie adaptéra podľa projektu](../outputs/performance_master_2026-11-24/measurement/raw/performance_configurations.csv)
- **Protokol.** Projektový Docker obraz, lokálna databáza a desať syntetických študentských účtov umožnili pred meraním overiť prihlásenie a obsah odpovede. k6 pri záťaži opakovane načítavalo celý zoznam. Scenár pri 24 projektoch čítal katalóg 50 predmetov a pri jednom rozvrh s desiatimi položkami. Protokol zahŕňal tri opakovania stupňov 1, 5, 10 a 20 operácií/s po 60 sekúnd a samostatný 15-minútový beh pri 1 operácii/s s následnými dvomi minútami pozorovania. Pri každom pokuse sa použili čisté dáta. Na backend pripadli 2 CPU a 1 GiB RAM. Výkonové pokusy bežali sériovo. [Merací protokol a definície metrík](../docs/PERFORMANCE_ANALYSIS_SK.md)
- **Rozsah záverov.** Výber 25 projektov závisel od dostupnosti artefaktov, spustiteľnosti a prípravy scenára. Výsledky opisujú správanie konkrétneho dátového toku v testovanom rozsahu. Pri doplnenej automatickej validácii prebiehali štarty v internej sieti a s limitom 2 CPU a 1 GiB RAM. Spoločné počty Docker validácie vyjadrujú pokrytie oboch dávok. Pri porovnaní treba zohľadniť tvar odpovede, databázu, autentifikáciu a konfiguráciu. Pasívna bezpečnostná kontrola ZAP má výsledky z pôvodnej dávky pre 19 jednotiek. [Pôvodná metodika a výsledky](../docs/TOOL_ASSISTED_VALIDATION_SK.md)
