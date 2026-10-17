# Grafy dynamickej analýzy kvality PSI

Posúdených študentov: 16. Vybraných dokončených/obmedzených behov: 52. Obmedzených behov: 0.

Pre každé opakovanie sa použije posledný úspešne dokončený alebo obmedzený pokus. Obmedzené výsledky zostávajú v grafoch: pokrytie telemetrie a dropped_iterations treba skontrolovať v CSV pred porovnaním.
Medián medzi p95 jednotlivých behov nie je p95 zo spojených požiadaviek. Pásy zobrazujú rozsah opakovaní. Latencie sa týkajú iba operácií so správnym statusom a obsahom.
Rozličné scenáre a emulované prostredia sú oddelené. Celý výber vznikol z dostupnosti aplikácií a nie je reprezentatívny. Podľa následného upresnenia autora sa Mac počas nočnej dávky aktívne nepoužíval. Otvorené aplikácie a systémové procesy mohli pracovať na pozadí; úplná neprítomnosť rušenia nebola preukázaná.

Sieťové grafy zobrazujú prenos k6 v jednotlivých fázach, bez loginu a prípravy. RX/TX backendu a DB sa nesčítavajú. Bajty na úspešnú operáciu sa uvádzajú iba pri bezchybnej fáze.

## Príprava a význam scenára

Konfigurácie, Dockerfile a skripty testovacích dát boli pripravené podľa dokumentácie a backendového kódu: registrácie API trás, prihlasovacích controllerov, autentifikácie, ORM modelov, migrácií a konfigurácie prostredia. Nočná dávka potom automaticky zostavovala a spúšťala kontajnery, obnovovala databázy a spúšťala k6. Tridsať minút bol nastavený rozpočet prípravy, nie povinné čakanie pri každom projekte.

Napríklad pri `hmdbd` spojenie prefixu `/api` v `src/server.js` a trasy `/courses` v `src/routes/courses.js` určuje `GET /api/courses`. Prihlasovací controller určuje vstupy `email`, `password` a token v odpovedi. Modely Prisma určujú povinné polia a väzby: seed preto vytvoril desať študentov, pomocného vyučujúceho a 50 predmetov a heslá uložil ako bcrypt hash. Konfigurácia sa overila skutočným prihlásením a čítaním; každá meraná odpoveď musí mať správny status, počet záznamov, povinné polia a unikátne testovacie kódy.

Jedna operácia je jedno načítanie celého katalógu 50 predmetov (`courses_catalog_50`) alebo rozvrhu desiatich položiek (`timetable_10`, projekt `fxlou`). Frekvencie 1, 5, 10 a 20/s znamenajú približne 60, 300, 600 a 1 200 načítaní za minútu. Počet dátových položiek sa nemení a počet požiadaviek/s nie je počet súčasných používateľov. Login prebieha pred meranou záťažou. k6 je HTTP klient so skriptom, grafy vytvára Python; dashboard Grafana sa nepoužíval.

H2 už používali projekty `ihvjt` a `mkxup`, nebola pridaná ako ďalší databázový benchmark. Pri `mkxup` sa pôvodná súborová H2 pre čisté opakovania konfiguráciou presmerovala do pamäte. H2 a SQLite sa účtujú v backende; PostgreSQL má samostatný kontajner a meranie.

## Ako čítať jednotlivé typy grafov

| Graf alebo veličina | Význam a agregácia |
| --- | --- |
| `latency` | Medián alebo p95 časov úspešných odpovedí v jednej fáze; body zobrazujú medián týchto hodnôt medzi opakovaniami. p95 je hranica približne 95 % úspešných časov. Čas k6 zahŕňa odosielanie, čakanie a prijatie, nie úvodné spojenie ani kontrolu JSON. Python počíta percentil interpoláciou zo zoradených časov. |
| `load` | Úspešné operácie/s a podiel chybných operácií. HTTP 429 je odmietnutie limitom požiadaviek, nie automaticky vyčerpanie CPU. Podiel 1 znamená 100 % chýb. |
| `network` | Prijaté a odoslané HTTP bajty k6 za fázu delené plánovaným časom fázy; body sú mediány medzi opakovaniami. Zahŕňajú HTTP overhead, nielen JSON body. |
| `resources`, CPU | Medián fázových priemerov CPU backendu medzi opakovaniami; 100 % znamená jedno plne využité jadro, limit backendu bol 200 %. Nižšie CPU treba hodnotiť spolu s počtom úspechov. |
| `resources`, pamäť | Medián fázových maxím pracovnej pamäte medzi opakovaniami pri danej frekvencii. Nie je to priemer pamäte ani celkové maximum experimentu. Pracovná pamäť je Docker spotreba po odpočítaní dostupného údaja o neaktívnej súborovej cache. |
| `telemetry` | CPU, pracovná pamäť a RX/TX samostatného backendu, databázy alebo generátora. Body opäť zhrňujú fázy mediánom medzi opakovaniami; RX/TX používa skutočne pozorovaný čas. |
| `soak_memory` | Jednotlivé sekundové vzorky backendu počas samostatného dlhého behu, nie mediány troch stupňovaných behov. Po asi 30 s pokoja nasleduje 15 min stále pri 1/s a dve minúty po skončení záťaže. |

Pri `aejxc` úsek približne 5–10 min so stabilnou pamäťou stále obsahuje požiadavky 1/s. Dve minúty bez nových požiadaviek sú až za prerušovanou čiarou, približne 15,5–17,5 min. Rast alebo ponechanie pridelenej pamäte nepreukazuje memory leak; príčina sa neprofilovala.

Pozor na rozdiel oproti stĺpcovému grafu v hlavnom reporte: ten zobrazuje najvyššiu zachytenú pracovnú pamäť zo všetkých fáz a opakovaní. Napríklad 382 MiB pri `mkxup` zahŕňa JVM, Spring a H2, kým 67 MiB pri `fmalk` nezahŕňa jeho samostatnú PostgreSQL. Nižšia pamäť sama neurčuje rýchlosť alebo kvalitu kódu. Podobne CPU 6,0 % pri `ziggv` sprevádzali odmietnutia, zatiaľ čo `yjuaa` pri 6,7 % zvládal približne 20 úspešných operácií/s.

Menší HTTP prenos môže súvisieť s menším body, ale aj s formátom, textami a hlavičkami; nepreukazuje menej užitočných informácií. Kontajnerové RX/TX sa nesčítavajú, pretože rovnaký prenos môže byť zaznamenaný na oboch stranách.

Podrobnosti prípravy a metrík obsahuje [metodika](../../../docs/PERFORMANCE_ANALYSIS_SK.md), dosiahnuté výsledky [hlavný report](../REPORT_DYNAMICKA_ANALYZA_SK.md).

## 01_candidate_coverage.png

Pokrytie kandidátov; stavy prípravy nie sú automaticky hodnotením kvality projektu.

![01_candidate_coverage.png](01_candidate_coverage.png)

## courses_catalog_50_native_latency.png

courses_catalog_50, native: latency. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.

![courses_catalog_50_native_latency.png](courses_catalog_50_native_latency.png)

## courses_catalog_50_native_load.png

courses_catalog_50, native: load. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.

![courses_catalog_50_native_load.png](courses_catalog_50_native_load.png)

## courses_catalog_50_native_network.png

courses_catalog_50, native: network. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.

![courses_catalog_50_native_network.png](courses_catalog_50_native_network.png)

## courses_catalog_50_native_resources.png

courses_catalog_50, native: backend CPU a pamäť. SQLite/H2 sú zahrnuté v backende; samostatná PostgreSQL je v CSV oddelená.

![courses_catalog_50_native_resources.png](courses_catalog_50_native_resources.png)

## timetable_10_native_latency.png

timetable_10, native: latency. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.

![timetable_10_native_latency.png](timetable_10_native_latency.png)

## timetable_10_native_load.png

timetable_10, native: load. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.

![timetable_10_native_load.png](timetable_10_native_load.png)

## timetable_10_native_network.png

timetable_10, native: network. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.

![timetable_10_native_network.png](timetable_10_native_network.png)

## timetable_10_native_resources.png

timetable_10, native: backend CPU a pamäť. SQLite/H2 sú zahrnuté v backende; samostatná PostgreSQL je v CSV oddelená.

![timetable_10_native_resources.png](timetable_10_native_resources.png)

## courses_catalog_50_native_backend_telemetry.png

courses_catalog_50, native: backend samostatne. RX/TX prírastky sú merané medzi prvou a poslednou vzorkou fázy; nemajú sa sčítať s inými kontajnermi.

![courses_catalog_50_native_backend_telemetry.png](courses_catalog_50_native_backend_telemetry.png)

## courses_catalog_50_native_database_telemetry.png

courses_catalog_50, native: database samostatne. RX/TX prírastky sú merané medzi prvou a poslednou vzorkou fázy; nemajú sa sčítať s inými kontajnermi.

![courses_catalog_50_native_database_telemetry.png](courses_catalog_50_native_database_telemetry.png)

## courses_catalog_50_native_generator_telemetry.png

courses_catalog_50, native: generator samostatne. RX/TX prírastky sú merané medzi prvou a poslednou vzorkou fázy; nemajú sa sčítať s inými kontajnermi.

![courses_catalog_50_native_generator_telemetry.png](courses_catalog_50_native_generator_telemetry.png)

## timetable_10_native_backend_telemetry.png

timetable_10, native: backend samostatne. RX/TX prírastky sú merané medzi prvou a poslednou vzorkou fázy; nemajú sa sčítať s inými kontajnermi.

![timetable_10_native_backend_telemetry.png](timetable_10_native_backend_telemetry.png)

## timetable_10_native_generator_telemetry.png

timetable_10, native: generator samostatne. RX/TX prírastky sú merané medzi prvou a poslednou vzorkou fázy; nemajú sa sčítať s inými kontajnermi.

![timetable_10_native_generator_telemetry.png](timetable_10_native_generator_telemetry.png)

## aejxc_soak_memory.png

aejxc: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![aejxc_soak_memory.png](aejxc_soak_memory.png)

## fmalk_soak_memory.png

fmalk: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![fmalk_soak_memory.png](fmalk_soak_memory.png)

## fxlou_soak_memory.png

fxlou: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![fxlou_soak_memory.png](fxlou_soak_memory.png)

## gvrnb_soak_memory.png

gvrnb: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![gvrnb_soak_memory.png](gvrnb_soak_memory.png)

## hmdbd_soak_memory.png

hmdbd: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![hmdbd_soak_memory.png](hmdbd_soak_memory.png)

## ihvjt_soak_memory.png

ihvjt: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![ihvjt_soak_memory.png](ihvjt_soak_memory.png)

## mkxup_soak_memory.png

mkxup: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![mkxup_soak_memory.png](mkxup_soak_memory.png)

## ncsof_soak_memory.png

ncsof: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![ncsof_soak_memory.png](ncsof_soak_memory.png)

## nybmb_soak_memory.png

nybmb: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![nybmb_soak_memory.png](nybmb_soak_memory.png)

## ptvwh_soak_memory.png

ptvwh: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![ptvwh_soak_memory.png](ptvwh_soak_memory.png)

## yjuaa_soak_memory.png

yjuaa: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![yjuaa_soak_memory.png](yjuaa_soak_memory.png)

## ziggv_soak_memory.png

ziggv: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![ziggv_soak_memory.png](ziggv_soak_memory.png)

## zpbdi_soak_memory.png

zpbdi: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.

![zpbdi_soak_memory.png](zpbdi_soak_memory.png)
