# Technologický kontext a kontrolovaný IP experiment

Táto etapa nadväzuje na pôvodné meranie 13 backendov. Pôvodné publikované súbory ani merania neprepisuje. Nové pracovné výstupy sú v `outputs/performance_followup`, samostatný publikovateľný výber v `results/performance_followup`. Diplomovka sa automaticky nemení.

## Technologické vyhodnotenie pôvodných dát

Zdrojom produkčných lievikov je `results/tool_assisted/raw/tool_validation_units.csv`. Projektová jednotka je jedinečná podľa `unit_id`. Stupne tvoria vnorené množiny: detekcia, podporovaný builder, úspešný obraz, vykonaný štart, bežiaci proces a HTTP dostupnosť. Súhrnné počty sú 237 → 198 → 120 → 79 → 37 → 19. Neúspešný štart a chýbajúci launch proces sú odlišné stavy. Jazykový matrix s buildmi, testmi a lintom sa deduplikuje samostatne; nie je pokračovaním tohto lievika.

`performance/backend_context.json` obsahuje posúdený kontext 16 kandidátskych backendov. Export zachováva pôvodný ekosystém jednotky aj skutočný meraný backend. Pri `gvrnb` je pôvodným markerom Node.js, zatiaľ čo meraný backend je Java/Gradle. Príprava backendu súvisiaceho s pôvodne dostupným frontendom nie je ďalším úspechom toho istého frontendového komponentu.

Z 13 zmeraných backendov je 7 Node.js, 4 Java a 2 .NET. Katalógový scenár tvorí 6 Node.js, 4 Java a 2 .NET projekty. Rozvrh `fxlou` je samostatný scenár; Python nemá výkonové meranie. Grafy sú deskriptívne a neizolujú vplyv jazyka od frameworku, databázy, obsahu odpovede alebo konfigurácie.

Ani v rámci jedného ekosystému nie sú nástroje a verzie automaticky totožné. Kontext preto zachytáva aj deklarované verzie frameworkov a dátových knižníc s odkazmi na package.json, Maven/Gradle alebo projekt .NET. Deklarovaný rozsah verzie v manifeste nie je tvrdením o presnej verzii balíka vo vytvorenom obraze; konkrétny meraný obraz identifikuje image ID.

Pamäťové údaje sa párujú podľa `run_id` a roly kontajnera: priemer v pokoji, priemer pri 20/s a rozdiel oboch priemerov. Medián rozdielov sa počíta až po spárovaní. Backend a PostgreSQL sú oddelené, zatiaľ čo H2/SQLite zostávajú v backende. Chýbajúca samostatná DB spotreba nie je nula. Prírastok oproti pokoju zahŕňa následky prihlásenia a rozohriatia; nepredstavuje izolované náklady jedného dotazu ani dôkaz úniku pamäte.

## Varianty obmedzovačov

| Projekt | Pôvodné nastavenie | Kontrolné nastavenie |
|---|---|---|
| `mkxup` | 60 požiadaviek/minútu; filter používa IP z hlavičiek alebo socketu. Deklarovaná burst capacity sa v rozhodovaní nepoužíva. | `APP_RATE_LIMIT_ENABLED=false` |
| `ziggv` | API 200 požiadaviek/15 min; login 10/15 min; Express trust proxy = 1. | `RATE_LIMIT_MAX=1000000`, `LOGIN_RATE_LIMIT_MAX=1000000` |

Aplikačný kód sa neopravuje. Každá kombinácia má nové kontajnery a čisté dáta, čím sa obnoví aj pamäťový stav obmedzovača. Nevypína sa ochrana v pôvodnej dávke; kontrolná konfigurácia patrí len novému experimentu. Backendové obrazy sa podľa dostupnosti preberajú podľa identifikátora pôvodného merania; prípadný nový build a všetky použité image ID sú zaznamenané.

## Skutočné zdrojové adresy a stabilný generátor

V izolovanej internej Docker sieti je jeden generátor s desiatimi pridelenými IPv4 adresami. Deväť pomocných adries sa rezervuje v Docker IPAM a pridá cez dočasný sieťový pomocný kontajner s NET_ADMIN. Backend ani generátor túto dodatočnú schopnosť nedostávajú.

V oboch IP variantoch beží desať procesov k6 1.3.0. Každý vlastní jeden syntetický účet a najviac desať VU, spolu 100 VU. Všetky procesy zdieľajú limit generátora 1 CPU a 1 GiB RAM. Pri variante 1 IP používajú rovnakú adresu, pri variante 10 IP každý vlastnú. Adresa sa zvolí cez `--local-ips`; nepoužívajú sa hlavičky `X-Forwarded-For` ani `X-Real-IP`.

Na backendovom sieťovom rozhraní beží oddelený pozorovateľ TCP SYN metadát. Používa NET_RAW, nepublikuje porty a nezachytáva obsah požiadaviek, tokeny ani heslá. Očakávané a pozorované adresy musia súhlasiť. Záznamy pracovníkov zároveň overujú rozdelenie celkovej záťaže.

## Časovanie a metriky

Plná matica má 2 projekty × 2 nastavenia obmedzovača × 2 IP profily × 2 frekvencie (5 a 20/s) × 3 opakovania, spolu 48 nezávislých behov. Desať pracovníkov rozdeľuje celkovú frekvenciu; každý posiela `rate` operácií za 10 sekúnd. Začiatky sú posunuté o `worker_index / rate`, aby nevznikal násobok požadovanej záťaže ani desať súčasných pravidelných dávok.

Po prihlásení a obsahovom preflight čítaní má protokol 30 s pokoja, 30 s rozohriatia pri celkovej frekvencii 1/s, 180 s merania a najviac 10 s na dokončenie požiadaviek. Synchronizačný predstih 90 s poskytuje priestor na štart procesov a kontrolu pripravenosti; pokoj tvorí posledných 30 s pred rozohriatím. Príprava účtov je postupná: ďalší pracovník sa spustí až po úspešnom prihlásení a preflight čítaní predchádzajúceho. Pri meraní už všetkých desať procesov beží súčasne. Prihlasovanie a preflight sú uložené samostatne. Ich presné časy aj rozohriatie sú dôležité pre stav obmedzovača. Intervaly sa v jednotlivých kombináciách nezdieľajú.

Rozohriatie sa vykonáva v `setup()` každého pracovníka podľa spoločných časových slotov. Jeho vlastné metriky majú tag `phase=warmup`. Meraná fáza používa `constant-arrival-rate`; login, preflight a warmup sa do jej výsledkov nepripočítavajú.

Úspech vyžaduje správny HTTP status aj pôvodný obsahový kontrakt: počet záznamov, povinné polia a unikátne syntetické kódy. HTTP 200 s chybným obsahom sa počíta oddelene od HTTP 429. Timeout a neodoslaná iterácia sú tiež odlišné stavy. Čas prvého HTTP 429 sa vzťahuje k spoločnému začiatku meranej fázy. Numerické hlavičky limitu sa sumarizujú počtom vzoriek, prvou/poslednou hodnotou a minimom/maximom; úplné body odpovedí sa neexportujú.

p95 jedného behu sa počíta zo všetkých časov úspechov všetkých pracovníkov. Nie je priemerom percentilov pracovníkov. Následný súhrn používa medián troch platných opakovaní. Čas HTTP zahŕňa odoslanie, čakanie a prijatie, nie klientsku validáciu JSON.

## Pilot a kvalita merania

Pilot obsahuje osem kombinácií projektu, obmedzovača a IP profilu pri 20/s. Je skrátený a označený samostatne: 10 s pokoja, 10 s rozohriatia, 20 s merania, synchronizačný predstih 60 s. Jeho výsledky nevstupujú do plnej matice. Staršie diagnostické piloty zostávajú archivované pod vlastným fingerprintom; nevstupujú do rozhodovania za nový protokol.

Plná dávka sa spustí až po úspechu všetkých ôsmich pilotov. Kontroluje sa skutočná množina IP adries, pripravenosť všetkých účtov, rozdelenie záťaže, nulový počet dropped iterations a pokrytie telemetrie aspoň 80 %. Odchýlka najviac jednej operácie na pracovníka pokrýva hranicu plánovacieho okna; skutočná frekvencia sa vždy uvádza. Priemerné CPU generátora nad 90 % jedného jadra alebo hostiteľa nad 85 % označí beh ako obmedzený. Nepredpokladá sa úplná neprítomnosť rušenia hostiteľom.

Neplatný alebo obmedzený beh sa raz zopakuje. Po dvoch pokusoch zostane jeho stav explicitný; neprezentuje sa ako chyba aplikácie a nevstupuje medzi platné porovnávacie výsledky. Zmena zdrojov, protokolu, obrazov alebo meracieho kódu znamená odlišný fingerprint a vyžaduje nový výstupný dataset.

## Samostatný proces, obnovenie a výsledky

Príkazy z koreňa analytického repozitára:

```bash
.venv/bin/python -m analysis.run_performance_followup --report-only
.venv/bin/python -m analysis.run_performance_followup --pilot
.venv/bin/python -m analysis.run_performance_followup --run-rate-limit-experiments --background
.venv/bin/python -m analysis.run_performance_followup --status
tail -f outputs/performance_followup/runner.log
```

Režim `--background` vytvorí samostatnú procesnú reláciu s odpojeným vstupom a trvalým logom. Nepotrebuje Codex ani volania jazykového modelu. PID je v `runner.pid`, aktuálny prípad a fáza v `active_run.json`, dokončené pokusy v `checkpoints/`. Dávka používa rovnaký globálny zámok ako pôvodný benchmark. Mac aj Docker musia zostať zapnuté; na macOS sa počas dávky používa `caffeinate -i`.

Bezpečné prerušenie cez SIGINT umožní upratanie kontajnerov:

```bash
kill -INT "$(cat outputs/performance_followup/runner.pid)"
```

Rovnaký spúšťací príkaz pokračuje z checkpointov, preskočí platné dokončené kombinácie a nezačne nedokončený beh zo starého databázového stavu. Pilot sa preberie len pri zhodnom fingerprinte. Kontrolér po každom prípade obnoví report a publikovateľný výber; záverečné spracovanie sa vykoná automaticky aj bez aktívneho chatu. Log je pripájaný a môže obsahovať staršie neúspešné štarty; aktuálny stav určuje stavový súbor.

Časový prehľad je v hlavnom reporte a samostatne v `REPORT_TRVANIE_SK.md`. Zachytáva začiatok a koniec schváleného pilota, začiatok a skutočný koniec hlavnej matice, trvanie od štartu aktuálneho kontroléra po uzavretie výsledkov, časy všetkých pokusov vrátane opakovaní a odhad dokončenia rozpracovanej dávky. Ľudský prehľad používa Europe/Bratislava vrátane CET/CEST; `raw/experiment_timing.csv` a `timing_summary.json` uchovávajú UTC a trvanie v sekundách. Celkové trvanie vrátane prípravy sa nezamieňa so 180-sekundovou záťažou. Začiatok pokusu sa preberá z nanosekundovej časovej značky názvu priečinka a koniec z checkpointu po uprataní. Súčet trvaní pokusov nezahŕňa medzery medzi nimi, celkový interval dávky ich zahŕňa. Staršie diagnostické štarty sa od aktuálneho protokolu odlišujú.

Odhad používa medián celkového trvania platných pokusov, pričom zohľadní čas už strávený v aktívnom pokuse. Nezahŕňa budúce opakovania, prerušenia ani zmenu výkonu hostiteľa. Po dokončení sa uloží skutočný koniec a odhad sa prestane uvádzať. Doplnenie časového reportu do už spustenej dávky zaisťuje samostatný ľahký proces `analysis.performance.followup_timing --watch-controller PID`; iba číta checkpointy a zapisuje reporty, nevykonáva meranie ani nemení jeho fingerprint. Obnovuje prehľad každých 20 sekúnd a po skončení kontroléra vykoná poslednú aktualizáciu a skončí. Aj tento proces je spustený nezávisle od Codexu.

Počas merania sa pozastaví iba známy LaTeX watch kontajner tejto práce, ak je aktívny. Po úspechu, chybe alebo riadnom prerušení sa obnoví. Iné kontajnery sa nezastavujú. Diplomovka ani jej zdrojové súbory sa neupravujú.

Publikujú sa report, grafy, normalizované CSV, konfigurácie a metadáta. Podrobné JSONL, TCP metadáta a prevádzkové logy zostávajú lokálne v `runs/`. Pôvodný export výsledkov vie pripojiť aj samostatný follow-up výber bez zlúčenia jeho riadkov s pôvodnými meraniami.

Po dokončení 48 behov nasledovala kontrola nezmeneného obrazu `ziggv` bez sieťového pripojenia a vyhodnotenie už uložených backendových logov. Použitá express-rate-limit 8.2.1 prevádza IPv4-mapped IPv6 adresy `::ffff:172.30.240.10` až `.19` cez predvolený prefix /56 na jeden kľúč `::/56`. Preto desať rôznych adries overených v TCP metadátach nevytváralo desať samostatných rozpočtov obmedzovača. Táto diagnostika nie je nová záťažová séria ani zmena aplikačného kódu. Reprodukovateľné podklady vrátane image ID a výstupu funkcie sú v `diagnostics/`; interpretácia sa vzťahuje na meranú verziu, nie na aktuálnu verziu knižnice. Tabuľkové agregácie vrátane mediánu troch p95 sú v `raw/experiment_group_summary.csv`.

## Hranice záverov

Experiment overuje vplyv počtu klientskych identít a nastavenia obmedzovača v internej sieti. Nesimuluje geografické lokality, oneskorenie internetu alebo celé používanie systému. Kontrolný variant nepredstavuje určenie maximálnej kapacity a výsledky nepreukazujú príčinný vplyv AI.

Zdroje nástrojov: [k6 local IPs](https://grafana.com/docs/k6/latest/using-k6/k6-options/reference/#local-ips), [otvorený model záťaže](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/), [Docker bridge siete](https://docs.docker.com/engine/network/drivers/bridge/), [express-rate-limit](https://express-rate-limit.mintlify.app/reference/configuration).
