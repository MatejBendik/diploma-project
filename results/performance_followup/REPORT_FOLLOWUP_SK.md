# Technologický kontext a obmedzovanie požiadaviek

Vygenerované: 2026-10-29T07:16:02.855082+00:00. Stav novej dávky: **completed**.

## 1. Pôvodné dáta a jednotky porovnania

Produkčný inventár obsahuje 237 projektových jednotiek. Výkonová fáza vychádzala z 19 HTTP dostupných jednotiek patriacich 16 študentom a dokončila meranie 13 backendov. Tieto počty majú odlišné menovatele; výkonový výber nie je reprezentatívnou vzorkou celej kohorty.

## 2. Lieviky automatizácie

| Pôvodný ekosystém | Detekcia | Podporované | Obraz | Štart | Bežiaca služba | HTTP |
|---|---:|---:|---:|---:|---:|---:|
| docker-compose | 37 | 0 | 0 | 0 | 0 | 0 |
| dotnet | 11 | 11 | 8 | 8 | 4 | 4 |
| java-maven | 22 | 22 | 18 | 16 | 16 | 2 |
| node | 142 | 142 | 75 | 36 | 17 | 13 |
| python | 23 | 23 | 19 | 19 | 0 | 0 |
| unknown | 2 | 0 | 0 | 0 | 0 | 0 |

![Technologické lieviky](charts/01_technology_funnels.png)

Každý stupeň produkčného lievika je podmnožinou predchádzajúceho. Štart znamená vykonaný pokus; bežiaca služba oddeľuje procesy, ktoré zostali aktívne, od procesov ukončených po štarte. Nepodporované Compose jednotky sa neoznačujú za zlyhané buildy. Kategórie prekážok sú v `raw/automation_barriers.csv`.

Jazykový matrix zostáva samostatný v `raw/language_matrix_separate.csv`: jeho buildy, testy a lint nie sú postupnými stupňami tohto lievika. Úspech sa deduplikuje na projektovú jednotku, nie na počet skúšaných verzií runtime.

## 3. Skutočný backend a výkon

Meraná vzorka obsahuje 7 Node.js, 4 Java a 2 .NET backendy. Po oddelení rozvrhu `fxlou` zostáva v katalógoch 6 Node.js, 4 Java a 2 .NET projekty. Python v tejto výkonovej vzorke nie je; porovnanie Java/Python z nej nemožno vyvodiť.

Pôvodná klasifikácia jednotky a klasifikácia meraného backendu sú uložené oddelene. `gvrnb` bol v pôvodnom inventári Node.js, ale meranie používalo Java/Gradle backend. Pri niektorých projektoch sa meral súvisiaci backend pôvodne dostupného frontendu. Preto sa nové technologické počty nepripájajú ako ďalší stupeň pôvodných lievikov.

| Projekt | Backend | DB | p95 [ms] | Úspechy/s | Chyby [%] | HTTP kB/úspech |
|---|---|---|---:|---:|---:|---:|
| aejxc | .NET 8 | SQLite | 6,03 | 20,00 | 0,00 | 7,79 |
| fmalk | Node.js 22 | PostgreSQL | 12,54 | 20,02 | 0,00 | 18,33 |
| fxlou (rozvrh) | Node.js 22 | SQLite | 4,30 | 20,02 | 0,00 | 1,60 |
| gvrnb | Java 17 | PostgreSQL | 17,10 | 20,02 | 0,00 | 9,42 |
| hmdbd | Node.js 22 | PostgreSQL | 9,85 | 20,02 | 0,00 | 16,38 |
| ihvjt | Java 21 | H2 | 8,73 | 20,00 | 0,00 | 17,68 |
| mkxup | Java 21 | H2 | 17,54 | 1,02 | 94,73 | — |
| ncsof | Node.js 22 | PostgreSQL | 8,84 | 20,02 | 0,00 | 23,00 |
| nybmb | .NET 8 | PostgreSQL | 6,84 | 20,00 | 0,00 | 8,31 |
| ptvwh | Node.js 22 | PostgreSQL | 7,29 | 20,02 | 0,00 | 12,53 |
| yjuaa | Node.js 22 | PostgreSQL | 5,63 | 20,02 | 0,00 | 5,45 |
| ziggv | Node.js 22 | PostgreSQL | — | 0,00 | 100,00 | — |
| zpbdi | Java 21 | PostgreSQL | 6,38 | 20,00 | 0,00 | 6,86 |

![Výkon a technologický kontext](charts/02_backend_context_performance.png)

Hodnoty p95 a úspechov/s sú mediány troch opakovaní pri 20/s; chybovosť je podiel súčtu chýb a súčtu operácií. HTTP prenos sa uvádza len pri bezchybných fázach a zahŕňa HTTP réžiu. Malé skupiny a rozdielne implementácie neposkytujú kauzálny dôkaz výhody jazyka.

## 4. Pokojová a záťažová pamäť

Pre každý beh a rolu kontajnera sa spároval priemer pracovnej pamäte v pokoji s priemerom pri 20/s. Rozdiel sa počíta pred agregáciou a až potom sa berie medián troch opakovaní. Prírastok zahŕňa aj následky autentifikácie a rozohriatia, nie iba čisté náklady jednej požiadavky.

![Pamäť v pokoji a pri záťaži](charts/03_idle_and_load_memory.png)

Backend a samostatná PostgreSQL sa vykazujú oddelene. H2 a SQLite sú zahrnuté v backende. Chýbajúca samostatná DB hodnota znamená odlišné účtovanie, nie nulovú spotrebu databázy. Sú to mediány fázových priemerov, nie pôvodné celkové maximá zo všetkých behov. Základná spotreba runtime a frameworku preto musí byť oddelená od hodnotenia kvality implementácie.

## 5. Nový experiment s IP adresami

Plán: 48 nezávislých kombinácií. Dokončené: 48; obmedzené: 0; zlyhané: 0. Pilotné behy nie sú súčasťou tohto počtu.

Každá kombinácia používa čerstvý backend a dáta. Porovnáva sa 1/10 skutočných IPv4 adries, pôvodná/kontrolná konfigurácia obmedzovača a 5/20 operácií/s v troch opakovaniach. Desať procesov k6 a celkové limity generátora sa nemenia. Po prihlásení a obsahovej kontrole nasleduje pokoj, rozohriatie a 180-sekundová záťaž. Prihlasovanie a rozohriatie spotrebúvajú rozpočet obmedzovača a sú evidované osobitne.

`mkxup` používa 60 požiadaviek/minútu a adresu z X-Forwarded-For, X-Real-IP alebo socketu. Deklarovaná burst capacity sa v rozhodovaní filtra nepoužíva. Kontrolný variant nastavuje `APP_RATE_LIMIT_ENABLED=false`. `ziggv` má API limit 200/15 min a login limit 10/15 min; kontrola nastavuje oba konfiguračné limity na 1000000. Hlavičky zastupujúce klientovu IP sa neposielajú.

![Nový IP experiment](charts/04_rate_limit_experiments.png)

| Projekt | Požiadavky/s | Nastavenie | IP | Platné opakovania | Úspechy/s | Chyby [%] | p95 úspechov [ms] | Prvá HTTP 429 [s] |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| mkxup | 5 | control | 1 | 3 | 5,01 | 0,00 | 17,48 | — |
| mkxup | 5 | control | 10 | 3 | 5,01 | 0,00 | 17,51 | — |
| mkxup | 5 | original | 1 | 3 | 1,01 | 79,89 | 22,18 | 6,02 |
| mkxup | 5 | original | 10 | 3 | 5,00 | 0,00 | 17,77 | — |
| mkxup | 20 | control | 1 | 3 | 20,00 | 0,00 | 11,08 | — |
| mkxup | 20 | control | 10 | 3 | 20,01 | 0,00 | 9,27 | — |
| mkxup | 20 | original | 1 | 3 | 1,05 | 94,75 | 22,43 | 1,51 |
| mkxup | 20 | original | 10 | 3 | 10,03 | 49,88 | 10,31 | 28,51 |
| ziggv | 5 | control | 1 | 3 | 5,00 | 0,00 | 7,45 | — |
| ziggv | 5 | control | 10 | 3 | 5,01 | 0,00 | 7,32 | — |
| ziggv | 5 | original | 1 | 3 | 0,83 | 83,35 | 7,59 | 30,01 |
| ziggv | 5 | original | 10 | 3 | 0,83 | 83,35 | 7,63 | 30,01 |
| ziggv | 20 | control | 1 | 3 | 20,01 | 0,00 | 6,62 | — |
| ziggv | 20 | control | 10 | 3 | 20,01 | 0,00 | 6,55 | — |
| ziggv | 20 | original | 1 | 3 | 0,83 | 95,83 | 6,74 | 7,51 |
| ziggv | 20 | original | 10 | 3 | 0,83 | 95,83 | 6,77 | 7,51 |

Tabuľka uvádza mediány platných opakovaní. p95 každého behu pochádza zo spojených časov úspešných operácií všetkých pracovníkov; čas prvej HTTP 429 sa meria od spoločného začiatku záťaže. Súhrnné CSV je v `raw/experiment_group_summary.csv`. Ide o výsledky pri konkrétnej záťaži a konfigurácii, nie o zistenie maximálnej kapacity.

Všetkých 16 porovnávaných skupín má tri platné opakovania. Meraná záťaž obsahovala 108,032 operácií, z toho 65,038 úspešných a 42,994 odpovedí HTTP 429. Obsahové chyby: 0; timeouty: 0; neodoslané iterácie: 0.

TCP metadáta potvrdili očakávanú množinu jednej alebo desiatich skutočných zdrojových IPv4 adries vo všetkých 48 platných behoch. Neúspešné technické pokusy zostávajú evidované v časovom reporte a nevstupujú do týchto súčtov.

Pri `mkxup` zvýšenie počtu IP z jednej na desať pri 20/s zmenilo medián úspešných operácií/s z 1,05 na 10,03; medián chybovosti klesol z 94,75 % na 49,88 %. Pri 5/s bol variant s desiatimi IP bez chýb. Desať adries teda pomohlo, ale pri 20/s neodstránilo všetky odmietnutia. Po vypnutí obmedzovača dosiahli oba IP profily obe testované frekvencie bez chýb.

Pri `ziggv` zvýšenie počtu IP nemenilo výsledok: v každom pôvodnom variante sa počas 180-sekundového okna podarilo presne 150 operácií, teda približne 0,83/s. Prihlasovanie (10 požiadaviek), kontrolné čítania (10) a rozohriatie (30) pred meraním spotrebovali 50 požiadaviek zo spoločného rozpočtu 200. Kontrolná konfigurácia dosiahla 5/s aj 20/s bez chýb pre oba IP profily.

Následná kontrola nezmeneného obrazu `ziggv` vysvetľuje spoločný rozpočet. Backendové logy zachytávajú adresy v tvare `::ffff:172.30.240.10` až `::ffff:172.30.240.19`. Použitá knižnica express-rate-limit 8.2.1 ich pri predvolenom IPv6 prefixe /56 zoskupuje pod rovnaký kľúč `::/56`. Overenie exportovanej funkcie priamo v zaznamenanom obraze vrátilo rovnaký kľúč pre všetkých desať mapovaných adries. Ide o súvislosť konkrétnej verzie a reprezentácie adries, nie o dôkaz, že generátor posielal všetko z jednej IP.

Kontrola použila existujúce backendové logy a funkciu knižnice v obraze bez siete; nepridala novú záťažovú sériu ani neopravovala aplikáciu. Audit je v `diagnostics/ziggv-rate-limit-keys.json`, `diagnostics/ziggv-morgan-addresses.json` a `diagnostics/ziggv-default-key-generator.log`. Správanie zodpovedá [zdrojovému kódu verzie 8.2.1](https://github.com/express-rate-limit/express-rate-limit/blob/v8.2.1/source/ip-key-generator.ts); aktuálna dokumentácia môže opisovať už odlišnú verziu.

Oba kontrolné varianty ukazujú, že pozorované odmietanie v danom scenári súvisí s obmedzovačom. Neurčujú maximálnu kapacitu aplikácií ani izolovanú výkonnosť Javy alebo Node.js.

## 6. Interpretácia a ďalšie použitie

Lieviky opisujú dosah automatického protokolu, nie kvalitu študenta. Projektové adaptéry boli pripravené vopred; 30-minútový rozpočet prípravy nepredstavuje čas ručnej práce. Technologické grafy odpovedajú na VO1–VO2 a rozširujú kontext VO4–VO5. IP experiment overuje jednu konkrétnu príčinu odmietania pri VO4.

Skutočné zdrojové adresy sa overujú z TCP metadát pri backende bez zachytenia obsahu požiadaviek. Viac lokálnych adries nepredstavuje geograficky distribuované testovanie, oneskorenie internetu ani dôkaz realistickej celej používateľskej prevádzky. Rast pamäte naďalej nie je potvrdeným únikom a výkonové rozdiely nie sú dôkazom vplyvu AI.

Auditné CSV sú v `raw/`; konfigurácie a fingerprinty v metadátach novej dávky. Pôvodné publikované merania zostávajú nezmenené.

<!-- performance-followup-timing:start -->
## 7. Časový priebeh experimentu

Aktualizované: 29. 10. 2026 08:16:02 CET. Stav: **completed**. Časy sú v pásme Europe/Bratislava; auditné CSV a JSON uchovávajú UTC.

| Udalosť alebo interval | Hodnota |
|---|---|
| Spustenie aktuálneho riadiaceho procesu | 28. 10. 2026 21:45:58 CET |
| Začiatok schváleného pilota | 28. 10. 2026 21:46:00 CET |
| Koniec schváleného pilota | 28. 10. 2026 22:00:12 CET |
| Trvanie schváleného pilota vrátane opakovaní | 0 h 14 min 13 s |
| Začiatok hlavnej matice | 28. 10. 2026 22:00:13 CET |
| Skutočný koniec hlavnej matice | 29. 10. 2026 02:16:03 CET |
| Doterajšie / konečné trvanie hlavnej matice | 4 h 15 min 50 s |
| Doterajšie / konečné trvanie aktuálneho kontroléra | 4 h 30 min 05 s |
| Platné merania hlavnej matice | 48 / 48 |
| Zaznamenané pokusy hlavnej matice vrátane rozpracovaných | 50 |
| Neplatné alebo obmedzené pokusy hlavnej matice | 2 |
| Čas ukončených neplatných alebo obmedzených pokusov | 0 h 10 min 15 s |
| Medián celkového trvania platného pokusu | 0 h 05 min 06 s |
| Najkratší – najdlhší platný pokus | 0 h 05 min 04 s – 0 h 05 min 09 s |
| Súčet plánovaných záťažových okien platných behov | 2 h 24 min 00 s |
| Záťažové okná celej plánovanej matice (48 × 180 s) | 2 h 24 min 00 s |
| Odhad zostávajúceho času bez ďalších opakovaní | — |
| Odhad dokončenia; nejde o skutočný koniec | — |

Celkové trvanie pokusu zahŕňa prípravu a štart Docker kontajnerov, autentifikáciu, synchronizačný predstih, pokoj, rozohriatie, záťaž, dokončenie požiadaviek, zber výsledkov a upratanie. Nie je totožné so 180 sekundami meranej záťaže. Súčet plánovaných záťažových okien je údaj o protokole, nie samostatne nameraný procesorový čas.

Odhad konca vychádza z mediánu trvania doterajších platných pokusov a odpočítava čas už strávený v aktívnom pokuse. Nezahŕňa budúce opakovania, prerušenia ani spomalenie hostiteľa. Po skončení sa odhad nahradí skutočným koncom a konečným trvaním.

Pokusy sa identifikujú z časovej značky time.time_ns() v názve pracovného priečinka; koniec sa preberá z completed_at v checkpointe po uprataní. Pri chýbajúcom checkpointe sa koniec neodhaduje z času zmeny súboru. Staršie diagnostické piloty nie sú súčasťou schváleného pilota. Súčet trvaní pokusov nezahŕňa prestávky medzi nimi, zatiaľ čo trvanie celej dávky ich zahŕňa.

Jednotlivé pokusy a plánované hranice fáz sú v `raw/experiment_timing.csv`, strojový súhrn v `timing_summary.json`.

Prvý zaznamenaný štart v tomto výstupnom priečinku: 28. 10. 2026 21:34:23 CET. Táto historická značka môže zahŕňať starší diagnostický štart a neoznačuje začiatok aktuálneho protokolu.

<!-- performance-followup-timing:end -->
