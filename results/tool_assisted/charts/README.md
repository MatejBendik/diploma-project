# Grafy tool-assisted produkčnej validácie

<!-- curated-analysis-readme: generátor grafov tento rozšírený sprievodca zachová -->

Tento priečinok obsahuje grafy druhej fázy dynamickej analýzy celej kohorty. V tejto fáze sa použili existujúce produkčné nástroje Cloud Native Buildpacks cez `pack`, Paketo Buildpacks, `.NET PublishContainer` a OWASP ZAP Baseline. Výsledky sú oddelené od pôvodného Docker matrixu.

PNG obsahujú iba dátovú plochu, legendu a osi. Nadpisy, metodické vysvetlenie a zdroje sú zámerne mimo bitmapy, aby boli vhodné pre LaTeX titulky aj samostatné použitie.

## Ako prebiehala validácia

Jedna projektová jednotka prechádzala pipeline v tomto poradí:

```text
projektová jednotka
    -> výber produkčného buildera
    -> vytvorenie OCI obrazu
    -> spustenie kontajnera
    -> kontrola, či proces zostal aktívny
    -> HTTP sonda
    -> OWASP ZAP Baseline
```

Každý nasledujúci krok sa vykonal iba vtedy, keď prešli jeho technické predpoklady. ZAP sa napríklad nespúšťal nad projektom, ktorý sa nezostavil alebo neposkytoval dostupnú HTTP službu.

## Slovník stavov

### Build stavy

- **Build úspešný (`success`)**: použitý nástroj úspešne vytvoril OCI kontajnerový obraz. Pri Node.js, Pythone a Jave išlo o `pack` a Paketo Buildpacks, pri .NET o `dotnet publish /t:PublishContainer`. Tento stav nepotvrdzuje funkčnosť aplikácie ani úspech jej používateľských scenárov.
- **Build zlyhal (`failed`)**: builder bol pre ekosystém dostupný, ale obraz nevytvoril. Príčinou mohla byť kompilačná chyba, neplatná závislosť, chýbajúci parent POM, nepodporovaná verzia runtime alebo zlyhanie projektového build skriptu.
- **Nespustené (`not_run`)**: pre jednotku nebol v tejto fáze definovaný porovnateľný produkčný builder. Ide o 37 Docker Compose jednotiek a dve jednotky neznámeho typu. Tento stav nie je zlyhaním projektu.

### Runtime stavy

Runtime klasifikácia sa vzťahuje na 120 jednotiek s úspešne vytvoreným obrazom. V grafe je poradie stavov zľava doprava nastavené od najhoršieho po najlepší dynamický výsledok.

- **Runtime zlyhal (`failed`)**: Docker obraz existoval a kontajner sa pokúsil spustiť, ale proces sa pred HTTP kontrolou ukončil. Typickým dôvodom je chýbajúca databáza, premenná prostredia, konfiguračný súbor alebo iná prevádzková závislosť.
- **Chýba launch proces (`launch_process_missing`)**: obraz sa vytvoril, ale builder neurčil predvolený spustiteľný proces. Môže ísť napríklad o knižnicu alebo statický frontendový artefakt bez webového servera. Nejde o zlyhaný build.
- **Proces beží, HTTP nedostupné (`process_alive_http_unreachable`)**: proces zostal aktívny, ale sonda počas 90 sekúnd nenašla odpovedajúcu službu na deklarovaných alebo bežných portoch. Aplikácia mohla používať neštandardný port, iný protokol alebo čakať na externú službu.
- **HTTP dostupné (`http_reachable`)**: kontajner zostal spustený a HTTP sonda dostala platný stavový kód. Nemusel to byť iba stav 200; aj 401, 403, 404 alebo 500 dokazujú, že HTTP server odpovedá.
- **Runtime nespustený (`not_run`)**: obraz nevznikol alebo jednotka nemala podporovaný builder. V celkovej tabuľke ide o 78 zlyhaných buildov a 39 nepodporovaných jednotiek.

Z hľadiska závažnosti je `runtime zlyhal` silnejší negatívny signál než `chýba launch proces`. Pri `runtime zlyhal` už existuje spustiteľný obraz aj štartovací príkaz, ale aplikácia sa po štarte ukončí. Pri `chýba launch proces` je problém skôr v tom, že builder nevie automaticky určiť, čo má v obraze spustiť. Tento stav je dôležitý pre ďalšiu analýzu run konfigurácie, ale nie je to dôkaz pádu aplikácie za behu.

### ZAP stavy a riziká

- **ZAP dokončený (`completed`)**: ZAP Baseline dokončil spider a pasívnu analýzu HTTP komunikácie. V našom behu bol dokončený pri všetkých 19 HTTP dostupných aplikáciách.
- **ZAP nespustený (`not_run`)**: aplikácia sa nedostala po úroveň potvrdenej HTTP dostupnosti. Neznamená to, že je bez bezpečnostných problémov alebo že scan zlyhal.
- **High, Medium, Low, Informational**: úroveň rizika priradená pravidlom ZAP podľa možného bezpečnostného vplyvu. Alert je signál na preverenie, nie automaticky potvrdená zraniteľnosť.

Význam jednotlivých úrovní:

- **High**: potenciálne kritický problém, ktorý môže viesť k získaniu citlivých údajov, obídeniu ochrany alebo ovládnutiu aplikácie. Typickým príkladom v širšom aktívnom bezpečnostnom skene by bola potvrdená SQL injection alebo command injection. V našom pasívnom Baseline behu nebol zaznamenaný žiadny High alert. Nula High alertov neznamená, že aplikácie takýto problém určite neobsahujú.
- **Medium**: významná slabina alebo chýbajúca ochrana, ktorá môže uľahčiť útok, ale spravidla potrebuje konkrétny kontext alebo kombináciu s iným problémom. V našich výsledkoch sem patrili napríklad nesprávna cross-domain konfigurácia, chýbajúca ochrana proti clickjackingu a chýbajúca alebo neúplná Content Security Policy.
- **Low**: menej závažná slabina alebo chýbajúce defense-in-depth opatrenie. Samostatne zvyčajne nevedie ku kompromitácii aplikácie, ale znižuje jej odolnosť alebo prezrádza užitočné informácie. V našich výsledkoch sem patrili chýbajúce hlavičky Permissions Policy, `X-Content-Type-Options`, COEP, COOP a CORP, prezradenie technológie cez `X-Powered-By` a zverejnenie časovej pečiatky.
- **Informational**: pozorovanie bez priameho bezpečnostného dopadu, ktoré môže pomôcť pri manuálnej kontrole. V našich výsledkoch sem patrila informácia o cacheovateľnom alebo necacheovateľnom obsahu, detekcia modernej webovej aplikácie a podozrivé komentáre v odpovedi.

## Kontrolné súčty

- Projektové jednotky: 237.
- Podporovaný produkčný builder: 198 z 237 jednotiek.
- Build: 120 úspešných, 78 zlyhaných a 39 nespustených.
- Runtime zo 120 obrazov: 19 HTTP dostupných, 18 aktívnych bez dostupného HTTP, 42 zlyhaných a 41 bez launch procesu.
- Runtime nespustený v celom inventári: 117 jednotiek, z toho 78 po zlyhanom builde a 39 bez podporovaného buildera.
- ZAP alerty: 115; High 0, Medium 33, Low 51, Informational 31.
- Spracované hodnoty použité v grafoch sú v `chart_metrics.csv`.

## Grafy a interpretácia

### Prechod validačnou pipeline
![Prechod validačnou pipeline](01_tool_validation_funnel.png)

Graf ukazuje najvyššiu dosiahnutú úroveň technického overenia. Z 237 jednotiek malo 198 podporovaný builder, pri 120 vznikol obraz, pri 79 sa podarilo spustiť kontajnerový proces a pri 19 bola potvrdená HTTP dostupnosť. ZAP bol dokončený pri všetkých 19 dostupných aplikáciách.

**Stručne:** Pokles v lieviku neznamená automaticky pokles kvality; ukazuje, ako ďaleko sa univerzálna automatizácia dostala bez projektovo špecifických zásahov.

### Produkčný build podľa ekosystému
![Produkčný build podľa ekosystému](02_tool_build_outcome_by_ecosystem.png)

Graf zobrazuje absolútne počty úspešných, zlyhaných a nespustených buildov. Node.js dosiahol 75 úspechov zo 142 jednotiek, Python 19 z 23, Java/Maven 18 z 22 a .NET 8 z 11. Docker Compose a neznáme jednotky sú sivé, pretože sa v tejto fáze nezostavovali.

**Stručne:** Sivá kategória neznamená nefunkčný projekt; znamená, že experiment pre daný typ nemal definovaný jednoobrazový builder.

### Runtime výsledok podľa ekosystému
![Runtime výsledok podľa ekosystému](03_runtime_outcome_by_ecosystem.png)

Graf zahŕňa iba 120 úspešne vytvorených obrazov. Rozlišuje obraz bez launch procesu, proces ukončený po štarte, aktívny proces bez nájdenej HTTP odpovede a potvrdenú HTTP službu.

**Stručne:** Toto je hlavný dynamický výsledok: úspešný build obrazu ešte neznamená, že aplikácia bez doplnenia konfigurácie reálne odpovedá.

Pri Pythone je v tomto grafe 19 z 19 úspešne zostavených obrazov v stave `runtime zlyhal`. To znamená, že Paketo obraz vznikol a mal spustiteľný proces, ale aplikácie po štarte spadli skôr, než sa dala potvrdiť HTTP odpoveď. Typická interpretácia je, že týmto projektom chýbala runtime konfigurácia mimo repozitára, napríklad `.env`, databázové pripojenie, tajné kľúče alebo iný externý servis. Bez projektovo špecifického doplnenia týchto hodnôt sa to v automatizovanej validácii nehodnotí ako dostupná aplikácia.

### Docker matrix vs. produkčný builder
![Docker matrix vs. produkčný builder](04_matrix_vs_production_builder.png)

Graf porovnáva rovnaké ekosystémy v dvoch experimentoch. Pôvodný Docker matrix vykonával projektový build alebo kontrolný príkaz v jazykovom obraze. Produkčný nástroj vytváral celý OCI obraz. Pri Node.js sa výsledok zvýšil zo 64 na 75 jednotiek, pri Pythone z 13 na 19, Java/Maven zostala na 18 a .NET sa zvýšil z nuly na osem.

**Stručne:** Nejde o priamu súťaž nástrojov, pretože oba stĺpce používajú odlišný validačný protokol a poskytujú iný typ dôkazu.

### Medián trvania buildu
![Medián trvania buildu](05_median_build_duration.png)

Medián obmedzuje vplyv extrémne pomalých projektov. Úspešné Java/Maven buildy mali najvyšší medián 3,9 minúty, Python 2,7 minúty, Node.js 2,4 minúty a .NET 25,7 sekundy. Veľmi krátky neúspešný .NET build znamená skoré odmietnutie projektu, napríklad pre nekompatibilný cieľový framework.

**Stručne:** Čas je prevádzková metrika konkrétneho stroja, siete a cache; nie je to priama metrika kvality ani zložitosti kódu.

### ZAP alerty podľa rizika
![ZAP alerty podľa rizika](06_zap_alerts_by_risk.png)

Graf zobrazuje 115 agregovaných pasívnych alertov z 19 HTTP dostupných aplikácií: 33 stredných, 51 nízkych a 31 informačných. Alert s vysokým rizikom sa v dostupnej vzorke nevyskytol.

**Stručne:** Nula High alertov nepreukazuje bezpečnosť celej kohorty; ZAP analyzoval iba 19 dostupných aplikácií a iba ich verejne dosiahnuteľnú časť.

### Najčastejšie typy ZAP alertov
![Najčastejšie typy ZAP alertov](07_top_zap_alert_types.png)

Graf počíta, pri koľkých z 19 aplikácií sa daný typ alertu objavil aspoň raz. Najčastejší bol signál ukladateľného a cacheovateľného obsahu pri 17 aplikáciách. Nasledovali chýbajúca Permissions Policy, prezradenie technológie cez `X-Powered-By`, cross-domain konfigurácia a CSP hlavičky.

**Stručne:** Graf ukazuje rozšírenosť konfiguračných signálov medzi aplikáciami, nie počet potvrdených zraniteľností.

## Metodická poznámka

Jednotlivé úrovne predstavujú postupne silnejšie technické dôkazy:

```text
statický marker < úspešný build obrazu < aktívny proces < HTTP odpoveď
```

Ani najvyššia z týchto úrovní sama nepotvrdzuje úplnú funkčnosť, správnosť používateľského rozhrania alebo komunikáciu s databázou. OWASP ZAP Baseline používa spider a pasívne pravidlá; alerty bez manuálnej verifikácie neoznačujeme ako potvrdené zraniteľnosti.

## Regenerovanie grafov

Grafy sa dajú po zmene vstupných CSV opakovane vytvoriť rovnakým príkazom:

```bash
/Users/matejbendik/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m analysis.generate_tool_assisted_charts --input-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/tool_assisted_full_cohort_merged --matrix-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/docker_full_cohort_merged --output-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/tool_assisted_full_cohort_merged/charts
```
