# Dynamická analýza kvality projektov PSI

Nadväzujúca etapa technologických lievikov, pamäte v pokoji a kontrolovaných
experimentov s jednou/desiatimi IP adresami je opísaná samostatne v
[PERFORMANCE_FOLLOWUP_SK.md](PERFORMANCE_FOLLOWUP_SK.md). Jej dáta zostávajú
oddelené od pôvodnej finálnej dávky opísanej v tomto dokumente.

Táto samostatná fáza rozširuje dynamickú validáciu o výkon, pamäť, zaťaženie a sieťové prenosy. Nemení pôvodný Docker matrix ani `tool_validation_*` výsledky. Vyberá 16 študentov s 19 pôvodne HTTP dostupnými jednotkami; jednotka nie je nezávislý študent. Po kontrole dokumentácie vyberá skutočný backend, prípadne backend pri pôvodne dostupnom frontende.

## Spustenie

Príkazy spúšťaj z koreňa naklonovaného repozitára po inštalácii podľa [README](../README.md). Docker musí bežať. Python potrebuje voliteľné závislosti `performance`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[performance]"

# Krátky integračný pilot; nie podklad na výkonové závery
python -m analysis.run_performance_analysis \
  --students hmdbd --quick --output outputs/performance_pilot_verified

# Iba príprava: zostavenie, seed, login 10 účtov, obsahová kontrola dát
python -m analysis.run_performance_analysis \
  --prepare-only --output outputs/performance_preparation

# Plný protokol pre celú kandidátsku vzorku
python -m analysis.run_performance_analysis \
  --output outputs/performance_full_cohort

# Stav dlhého behu
python -m analysis.monitor_performance_analysis \
  --input-dir outputs/performance_full_cohort

# Grafy aj počas behu: vychádzajú iba z dokončených checkpointov
python -m analysis.generate_performance_charts \
  --input-dir outputs/performance_full_cohort
```

Rovnaký príkaz pokračuje z checkpointov; nezduplikuje dokončené opakovania. Zmena zdrojov, scenára, seedov, meracieho kódu, k6 obrazu, prostredia alebo protokolu sa odmietne ešte pred prepísaním metadát. Použi nový output adresár alebo `--no-resume`, ktorý archivuje pôvodný checkpoint pod `history/`. Historické pokusy sa nepripájajú do nového aktívneho datasetu. Runner má globálny lokálny zámok: dva benchmarky súčasne nepovolí.

`--protocol cesta.json` umožňuje prebiť predvolené parametre. Overrides sú uložené a zahashované; výstupy odlišných protokolov sa nemajú miešať. `--quick` skracuje trvania aj počet opakovaní a označí výstup ako pilot.

## Ako vznikli projektové konfigurácie

Projektové konfigurácie, Dockerfile a seedovacie skripty boli pripravené vopred podľa dokumentácie a dodaného backendového kódu. Nočná dávka potom vykonávala tieto pripravené skripty automaticky. Python riadi Docker, obnovu dát a meranie; schému ani API počas behu neodhaduje.

| Podklad projektu | Čo sa z neho určilo |
| --- | --- |
| README, build súbory a štartovacie skripty | Výber backendu, verzia runtime, inštalácia závislostí, zostavenie a príkaz štartu. |
| Registrácia trás a controllery | Úplné API cesty vrátane prefixov, metódy HTTP, vstupné polia loginu, statusy a tvar odpovede. |
| Autentifikačný kód | Token alebo cookies, názov poľa s tokenom, hlavička pri čítaní a spôsob uloženia testovacích hesiel. |
| ORM modely, migrácie a SQL definície | Databázová technológia, povinné polia, väzby a poradie vytvárania syntetických záznamov. |
| Konfiguračné súbory a premenné prostredia | Port, lokálna databázová adresa a testovacie nastavenia potrebné na spustenie. |

**Príklad `hmdbd`:** `src/server.js` registruje prefix `/api` a `src/routes/courses.js` cestu `/courses`, preto sa meria `GET /api/courses`. Prihlasovací controller používa `email`, `password` a vracia `token`. V `prisma/schema.prisma` je heslo uložené ako `passwordHash`, používateľ má väzbu na študentský profil a predmet vyžaduje vyučujúceho. Seed preto cez Prisma vytvorí jedného pomocného vyučujúceho, desať študentov a 50 predmetov; testovacie heslá uloží ako bcrypt hash. Vyplní aj povinné polia predmetov, napríklad kredity, kapacitu a miestnosť. Pri štarte sa schéma vytvorí príkazom `prisma db push`, potom sa spustí seed a server.

Výsledok je uložený v [konfigurácii hmdbd](../performance/scenarios/hmdbd.json) a [seedovacom skripte](../performance/seeds/hmdbd.cjs). k6 pred meraním prihlási všetkých desať účtov cez `POST /api/auth/login`, vyžaduje HTTP 200 a token a následne načíta katalóg. Ten musí mať HTTP 200, presne 50 položiek s nenulovými `id`, `code`, `name` a unikátnymi kódmi začínajúcimi `PSI`. Rovnaká obsahová kontrola prebieha pri každej meranej odpovedi. Nejde o úplný audit všetkých dát ani oprávnení.

Databázy sa zachovali podľa projektov. H2 už používali `ihvjt` a `mkxup`; nešlo o dodatočný porovnávací test databáz. Pri `mkxup` sa pôvodná súborová H2 konfiguráciou zmenila na H2 v pamäti kvôli čistému stavu behov. Táto odchýlka je súčasťou interpretácie. PostgreSQL sa spúšťa ako nový samostatný kontajner; H2 a SQLite sa účtujú v backende.

## Protokol

Na automatizovanú prípravu študenta je nastavený časový rozpočet 1800 sekúnd; nejde o pevné čakanie ani o nameraný čas ručnej práce. Zostavenie využíva zostávajúci rozpočet a jednotlivé kroky štartu majú aj vlastné časové limity. Zásahy sú iba do prevádzkovej konfigurácie a syntetických dát; zdrojový aplikačný kód sa nemení. Zdrojové súbory sa kopírujú do `work/`, bez `.git`, závislostí, build výstupov a `.env` súborov. Konkrétne príkazy, endpointy a odchýlky obsahuje `performance/scenarios/<student_id>.json`.

Backend má 2 CPU / 1 GiB RAM, samostatná PostgreSQL 1 CPU / 1 GiB a k6 1 CPU / 512 MiB. Docker sieť je interná; aplikácie sa nevystavujú na hostiteľských portoch. SQLite a H2 sú zabudované v backende, preto ich nemožno vykazovať ako samostatnú databázovú spotrebu. Zdrojové hashe, image ID, architektúra, limity kontajnerov, Docker VM, Python a psutil sú uložené.

Každé z troch opakovaní začína novým kontajnerom a čistými dátami: 30 s pokoja, 30 s warmup pri 1 operácii/s, potom 1, 5, 10 a 20 operácií/s po 60 s. Medzi fázami je 10 s na dokončenie rozpracovaných požiadaviek. Tieto intervaly sa nezapočítavajú do metrík záťaže. Samostatný čistý beh má 30 s pokoja, 15 min pri 1 operácii/s a 120 s pozorovania po ukončení záťaže. Všetko sa vzorkuje približne raz za sekundu; skutočné časy zostávajú v dátach.

k6 používa `constant-arrival-rate`. Každá iterácia je jedna čítacia operácia. Desať používateľov sa strieda podľa poradového čísla iterácie, nie podľa počtu virtuálnych používateľov. Login a kontrola scenára pre všetkých desať účtov prebehnú v `setup()`, mimo meraných fáz. Kontrola vyžaduje očakávaný status, JSON pole, presný počet, povinné polia a unikátne syntetické kódy. Všetci používajú rovnakú rolu študenta.

Jedna operácia je jeden HTTP GET celého zoznamu: katalóg 50 predmetov alebo rozvrh desiatich položiek. Pri 1/5/10/20 operáciách/s ide približne o 60/300/600/1 200 načítaní počas jedného 60-sekundového stupňa; počet záznamov sa nezvyšuje. Generátor k6 je samostatný klient vykonávajúci JavaScript skript, nie prehliadač. Dashboard Grafana sa nepoužíva; grafy vytvára Python z exportovaných dát.

Generátor má 100 dostupných VU a timeout požiadavky 8 s. Neodoslané iterácie zostávajú v `dropped_iterations`; nie sú chybou HTTP ani automaticky dôkazom chyby backendu. Pri chýbajúcich vzorkách (menej než 80 % očakávaného počtu), chýbajúcich CPU/pamäťových údajoch, telemetrických chybách, nulovom počte operácií, priemernom CPU generátora nad 90 % jedného jadra alebo priemernom CPU hostiteľa nad 85 % sa beh označí ako obmedzený a raz zopakuje. Tieto prahy sú prevádzkové kontroly merania, nie kritériá kvality aplikácie.

Pád backendu/databázy alebo OOM ukončí aktuálny beh. Kontajnery a ich anonymné volumes sa odstránia; izolovaná sieť sa odstráni. Obrazy zostávajú pre opakovateľnosť a pokračovanie. Neúplný beh po prerušení sa nezahrnie do súhrnov; pri obnove sa začne z čistých dát. Ctrl-C ukončí označené kontajnery; pri tvrdom páde ich uprace nasledujúci štart projektu.

## Definície metrík

- **Latencia:** medián a interpolované p95 z `response.timings.duration` iba pre úspešné operácie. Čas zahŕňa odosielanie, čakanie a prijatie odpovede, nie úvodné nadviazanie spojenia. Python zoradí časy úspechov v každej fáze a p95 určí lineárnou interpoláciou na pozícii `(n - 1) × 0,95`. p95 = 10 ms znamená, že približne 95 % úspešných odpovedí trvalo najviac 10 ms. Obsahová kontrola klienta nie je súčasťou HTTP latencie. Chybné odpovede 404/500 sa nepovažujú za úspech. Timeouty sa počítajú samostatne a zároveň patria medzi chyby.
- **Throughput:** všetky dokončené operácie/s a úspešné operácie/s, delené plánovanou dĺžkou fázy. Požadovaná frekvencia je uvedená oddelene. Rozpracované operácie sa môžu dokončiť v grace intervale; ich latencia a výsledok sa započítajú príslušnej fáze.
- **CPU:** kumulatívny čas CPU v sekundách; percentá zo zmeny kontajnerových a systémových CPU počítadiel medzi vzorkami. 100 % znamená jedno jadro; backend s limitom 2 CPU môže dosiahnuť 200 %.
- **Pamäť:** Docker celková spotreba a pracovná spotreba `usage - total_inactive_file` pre cgroup v1 alebo `usage - inactive_file` pre v2. Ak cache údaj nie je dostupný, pracovná spotreba je prázdna, neodhaduje sa. Ide o kontajnerové účtovanie, nie priamo o RSS ani využitie heapu. Zaznamenáva sa maximum, priemer, zmena počas fázy a rozdiel po zotavení oproti pokoju.
- **Sieť:** prírastky RX/TX samostatne podľa kontajnera. Prírastok sa meria medzi prvou a poslednou vzorkou príslušnej fázy; presný pozorovaný čas je uložený a nie je vždy celou dĺžkou fázy. Reset počítadla vytvorí prázdny prírastok, nie záporný prenos. Kontajnery sa nesčítavajú, aby sa komunikácia backend–DB nepočítala dvakrát.
- **HTTP bajty:** k6 `data_received` / `data_sent` s tagom fázy, bez loginu a preflightu. Prenos obsahuje aj HTTP overhead. Bajty na úspešnú operáciu sú uvedené iba pri bezchybnej fáze; pri chybných odpovediach nemožno celý prenos pripísať úspešným operáciám. Kontajnerové bajty na operáciu sú aproximácia z vzorkovaných prírastkov.
- **Hostiteľ:** CPU a RAM macOS cez psutil a load average. Podľa následného upresnenia autora sa Mac počas finálnej nočnej dávky aktívne nepoužíval; iné aplikácie zostali otvorené. Procesy na pozadí mohli byť aktívne a nízka nameraná priemerná záťaž nedokazuje neprítomnosť rušenia. Pôvodný príznak súbežného používania v metadátach bol predbežným nastavením, nie dôkazom aktivity používateľa. Dáta nepreukazujú, že generátor je za všetkých okolností neobmedzujúci.

## Dataset a interpretácia

`raw/` obsahuje `performance_candidates.csv`, `performance_configurations.csv`, `performance_runs.csv`, `performance_metrics.csv`, `performance_resources.csv` a `performance_samples.csv`. Prepájajú sa cez `student_id`, `unit_id`, `scenario_id`, `run_id`; vzorky navyše cez čas a rolu kontajnera. `runs/` uchováva jednotlivé JSONL merania, logy, stav kontajnerov a výsledok. `checkpoints/` obsahuje atomicky uložený stav. `charts/chart_metrics.csv` dokumentuje hodnoty grafov.

Dva hlavné scenáre sa nemiešajú: katalóg 50 predmetov a rozvrh 10 položiek. Aj rovnaký katalóg má medzi projektmi odlišný tvar odpovede, JOINy a kontrolu prístupov. Niektoré endpointy prijímajú platný token, ale samy nevyžadujú autorizáciu; login nie je bezpečnostným auditom. Vyhodnocovať treba zároveň objem odpovede, konfiguráciu, ekosystém a databázu. Existujúce rate limitery zostávajú zapnuté; 429 je výsledok prevádzkovej konfigurácie, nie automaticky vyčerpanie výkonu servera.

`mkxup` potrebuje jeden pomocný študentský účet navyše, aby sa cez pôvodnú podmienku `count > 10` neaktivoval automatický seed 200 študentov. Meraných je presne desať účtov. `fmalk` používa dokumentovaný vývojový režim inicializácie schémy; túto konfiguráciu treba pri porovnaní uviesť. Pomocné demo tabuľky mimo scenára môžu zostať pri niektorých Java/.NET projektoch naplnené; meraný katalóg a testovacie účty sú syntetické. Všetky odchýlky sú v konfiguráciách.

Nemerateľné projekty majú dôvod, nie nulovú latenciu či pamäť. Vzorka je vybraná podľa dostupnosti a prípravy, nie reprezentatívna. Obmedzené behy zostávajú označené a pri grafoch treba kontrolovať ich kvalitu. Grafy používajú posledný dokončený/obmedzený pokus opakovania; pri opakovaniach zobrazujú medián a rozsah. Medián p95 viacerých behov nie je p95 zo spojených požiadaviek.

Bez externého výkonnostného cieľa nehodnotíme projekty ako vyhovujúce/nevyhovujúce. Rast pamäte nepreukazuje memory leak a vzťahy medzi projektmi nepreukazujú vplyv AI. Pôvodný runtime sprievodca všeobecne interpretuje ukončenie Python obrazov ako zlyhanie; novšia diagnostika však uvádza exit code 0 bez servera. Toto rozšírenie pôvodné výstupy zachováva a nestavia na nich dôkaz chybového pádu.

## Ako čítať súhrnné grafy a výsledky finálnej dávky

Finálna dávka posúdila 16 študentov, zmerala 13 projektov a dokončila 52 behov. Prebehla od 13. 10. 2026 23:25:50 do 14. 10. 2026 07:04:10 v Europe/Bratislava, teda 7 h 38 min 20 s. Tento čas nezahŕňa predchádzajúci vývoj ani piloty. Podrobné výsledky obsahuje [výsledkový report](../results/performance/REPORT_DYNAMICKA_ANALYZA_SK.md).

- **CPU pri 20/s v reportových stĺpcoch:** medián troch fázových priemerov, percentá jedného jadra. Hodnoty `ziggv` 6,0 %, `yjuaa` 6,7 % a `mkxup` 7,7 % nie sú chybovosť. `ziggv` a `mkxup` odmietali požiadavky cez HTTP 429, zatiaľ čo `yjuaa` zvládal približne 20 úspechov/s. Nízke CPU bez úspešnej práce nie je dôkaz lepšej efektivity.
- **Pamäť v súhrnnom stĺpcovom grafe reportu:** najvyššia sekundová vzorka pracovnej pamäte backendu naprieč všetkými fázami a opakovaniami vrátane dlhého behu. Nie je to medián ani maximum iba pri 20/s. Približne 382 MiB `mkxup` zahŕňa JVM, Spring a H2; 67 MiB `fmalk` patrí Node.js backendu bez samostatnej PostgreSQL. Rozdiel nie je izolovaným dôkazom kvality kódu alebo vplyvu jazyka.
- **Pamäť v pôvodných čiarových grafoch podľa záťaže:** pri každej frekvencii medián troch fázových maxím. Tento spôsob agregácie sa líši od celkového maxima v stĺpcovom grafe reportu.
- **Dlhý pamäťový beh:** asi 0–0,5 min pokoja, potom 15 min stále pri 1/s a až za prerušovanou čiarou približne dve minúty bez nových testovacích požiadaviek. Pri `aejxc` je rovná časť okolo 5–10 min stále súčasťou aktívnej záťaže. Zo samotnej krivky nemožno určiť garbage collection ani potvrdiť memory leak.
- **HTTP prenos na operáciu:** k6 priamo ako klient počíta prijaté a odoslané bajty. Prijaté bajty fázy sa vydelia počtom úspechov iba pri bezchybnej fáze. Metrika zahŕňa HTTP overhead; nie je iba dĺžkou JSON body. Rovnakých 50 položiek môže mať iný objem pre rozdielne polia, texty či vnorenie. Menší prenos sám nepreukazuje lepší obsah alebo návrh.

Závery platia pre skutočný backend a databázu so syntetickými dátami: prihlásenie a následné čítanie katalógu alebo rozvrhu cez API. Nejde o meranie celej používateľskej cesty ani o overenie, že každá odpoveď vyvolala nový databázový dotaz namiesto použitia cache.

## Výskumné otázky na konzultáciu

1. Ako sa mení latencia úspešných operácií a chybovosť pri rastúcej záťaži? Ktoré projekty držia požadovanú frekvenciu a pri ktorých sa prejaví obmedzenie?
2. Aký vzťah má CPU, pamäť a objem prenesených dát k počtu úspešných operácií? Vysvetľuje pomalšie odpovede aplikačné spracovanie, databáza alebo veľkosť odpovede?
3. Aký rozdiel je medzi spotrebou v pokoji, počas záťaže a po jej ukončení? Je pozorovaný rast pamäte opakovateľný?
4. Koľko pôvodne HTTP dostupných jednotiek poskytuje skutočný funkčný scenár po doplnení prevádzkovej konfigurácie? Aké prekážky odhaľuje prechod od smoke testu k dátovej operácii?
5. Súvisia Miroslavove statické metriky s dynamickou chybovosťou a spotrebou zdrojov po zohľadnení ekosystému, scenára a databázy?
6. Súvisia Branislavom identifikované overovanie a debugging v promptoch so stabilnejším správaním a jednoduchším sprevádzkovaním?
7. Zhodujú sa Andreou zachytené pocity úspechu a problémy študentov s výsledkami funkčného a záťažového overenia?
8. Zhoduje sa peer hodnotenie funkčnosti s úspechom dátového scenára a stabilitou pri záťaži?

Otázky 5–8 vyžadujú neskoršie zosúladenie ID, snapshotov a definícií ukazovateľov. Prepojenie kolegov, zápisové scenáre, prehliadač a rozsiahle testy odolnosti sa v tejto fáze neimplementujú.

## Overenie implementácie a zdroje

```bash
python -m unittest discover -s analysis/tests -v
```

Testy overujú interpolované percentily, vylúčenie rýchlych chýb z úspešnej latencie, timeouty, dropped iterations, cgroup definície pamäte, reset sieťových počítadiel, fingerprinty a agregáciu bez duplicít. Reálny Docker pilot overuje login, seed, load generator, zber telemetrie a generovanie grafov.

- [Grafana k6: otvorený a uzavretý model záťaže](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/)
- [Grafana k6: JSON výsledky](https://grafana.com/docs/k6/latest/results-output/real-time/json/)
- [Grafana k6: metriky a dropped iterations](https://grafana.com/docs/k6/latest/using-k6/metrics/reference/)
- [Docker: kontajnerové štatistiky a cache pamäte](https://docs.docker.com/reference/cli/docker/container/stats/)
