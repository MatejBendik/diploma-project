# README_ANALYSIS

## Rozsah

- Tento pipeline analyzuje celú objavenú anonymizovanú kohortu: 159 študentských priečinkov.
- Študentské priečinky sú zahrnuté vtedy, keď názov priečinka zodpovedá anonymizovanému päťpísmenovému ID.
- Analytický kód je v koreni repozitára; zdrojové dáta sú predvolene o priečinok vyššie alebo v `--data-root`.
- Dvojjazycne exporty sa zapisuju do `outputs/en/` a `outputs/sk/`.

## Vstupy

- `anonymized_repos/<student_id>/artifacts/` ako dokaz o repozitari a strukture projektu.
- `anonymized_repos/<student_id>/genai/` pre tyzdenne sumare, komunikacne logy a doplnkove tyzdenne subory.
- `GenAI SE Data Anonymized.csv` pre self-report/dotaznikove data.
- `GenAI in SE Data Testing.csv` pre peer evaluation data.

## Mapovanie ID

- Identifikatory studentov sa sparuju case-insensitive a pouzivaju sa iba anonymizovane ID.
- Pre self-report sa pouziva stlpec `Meno`.
- Pre peer evaluation sa pouzivaju stlpce s ID hodnotitela a hodnoteneho projektu.
- Emailove a ine osobne stlpce sa vo vystupoch vedome ignoruju.

## Predpoklady

- Tyzdenne priecinky sa normalizuju z `genai/<week>/` na integer tyzdne 1-12, ak nazov priecinka zodpoveda `01`-`12`.
- Summary a communication subory sa rozpoznavaju podla nazvovych hintov a pri premenovanych textovych suboroch aj podla jednoduchych obsahovych hintov.
- Ostatne textove subory v `genai/<week>/` sa beru ako doplnkove tyzdenne dokazy, pokial nejde zjavne o obrazky.
- Segmentacia epizod, kodovanie stylu promptov, detekcia loopov a triangulacne labely su heuristicke a zamerne konzervativne.
- Git LoC/churn sa spolahlivo priraduje ku commit tyzdnom; priradenie ku promptom sa exportuje iba ako tyzdenny odhad.
- Raw ukazky promptov sa neexportuju; komunikacne vystupy obsahuju len analyticke labely a kompaktne metadata.

## Chybajuce data a nepravidelnosti

- Chybajuce zhody v self-report CSV: aaagw; erhwi; hmdbd; hqdnm; jmqyh; kopry; lodby; qqvrv; snpws; sudcy; ttnpe; yzrnu.
- Repozitare bez pouzitelnej git historie: lodby; lvxdh.
- Pripady s aspon jednym velmi slabym alebo prazdnym sumarom: aaagw; aejxc; agjdy; ahujk; apzpq; awjso; bfmth; bjblc; blvvf; bmppf; bseru; cevll; cgcqo; cgelk; ckbyz; clfnk; clovn; cmkmy; csgyn; cuqve; dchho; dlpzo; dmtkz; enskr; erhwi; evjii; eyqio; fcmjm; fmalk; fqmux; fvomf; fxlou; fxuuw; gczuo; goxhb; gpwdw; gvrnb; gxuli; gzqal; hbmhy; hgjkg; hjcjh; hllit; hmdbd; htugu; hxfug; icuan; ihvjt; ihxhi; iktds; imwio; ipekm; iteqa; izinb; jazbq; jeczt; jmqyh; jnmnx; joymj; jsiyj; kcetx; klvvd; kopry; koxgm; krkrw; kuimx; kzrop; lhyck; lkoid; lodby; lqxfx; lsssv; luuqi; mavje; mfsvk; miltg; mmqgv; mmujz; mnocs; moipd; mthwc; ndtpx; nerpn; ngfbr; nljbj; nqfor; nuqqr; nxcwy; oitgh; okqet; ougan; oxitr; oyayb; pcwlh; pfnme; ptvwh; qfhte; qqvrv; qsjiy; rlijm; rqrgu; sgzez; snpws; sqmza; sudcy; syunn; tmlcf; ttnpe; twoqv; udmsz; uecvn; ufvaq; uuxdj; uysha; uzfms; vjpfo; vnpmw; wfxmw; whxji; wjelf; womni; wppqg; wvgle; xdgnj; xhfrf; xmaxu; xouwa; ybjay; yepth; yjuaa; yveoz; ywegw; yxtic; yzrnu; zeawr; zisff; zkjuv; zpbdi; zpeqr; zzzuo.
- Niektore tyzdne obsahuju viac komunikacnych suborov, doplnkove poznamky, review subory, obrazky alebo dizajnove artefakty namiesto jedneho uniformneho exportu.

## Limity

- Pipeline nepouziva surovu dlzku chatu ani pocet sprav ako proxy pre ucenie alebo produktivitu.
- Vystupy preferuju transparentnost a null hodnoty pred nasilnou interpretaciou tam, kde su dokazy slabe alebo nejednoznacne.
- Analyza repozitarovych artifaktov vie naznacit vyvojove vzorce, ale nevie dokazat, ze konkretny finalny kus kodu vznikol z konkretnej AI interakcie.
- Prepojenie promptov a LoC treba citat ako odhad temporalnej blizkosti, nie kauzalny dokaz.
- Peer evaluation sumare su externe dojmy z kratkeho testovania a maju byt triangulovane s procesnymi a artifaktovymi dokazmi.

## Ako pipeline spustit znovu

```bash
python3 -m analysis.run_pipeline
```

Technická analýza artefaktov je súčasťou pipeline. Štandardný beh sa pokúsi
hybridne spustiť bezpečne rozpoznané install/build/lint/test/runtime kroky v
pracovných kópiách pod `.work/`. Pre rýchly statický beh bez inštalácie
závislostí a bez spúšťania cudzieho kódu použi:

```bash
PSI_TECH_EXECUTION=0 python3 -m analysis.run_pipeline
```

Na skúšobný hybridný beh technickej časti nad malou vzorkou môžeš použiť:

```bash
PSI_TECH_STUDENTS=bfmth,tmlcf python3 -m analysis.run_pipeline
```

alebo prvých N anonymizovaných študentov:

```bash
PSI_TECH_STUDENT_LIMIT=5 python3 -m analysis.run_pipeline
```

Docker backend ako hlavný execution režim pre štandardizované kontajnerové
prostredia zapneš takto:

```bash
PSI_TECH_STUDENTS=tmlcf PSI_TECH_EXECUTION_BACKEND=docker python3 -m analysis.run_pipeline
```

V tomto režime sa `technical_execution_results.csv` počíta z Docker matrixu
Node 20/22, Python 3.11/3.12, Maven JDK 8/11/17/21 a .NET 8, takže build/test
čísla nie sú závislé od lokálne nainštalovaného `mvn`, `dotnet`, Node alebo
Python prostredia. `technical_build_matrix.csv` zároveň obsahuje detailné
kontajnerové kroky podľa prostredia.

Docker backend môžeš spustiť aj iba ako doplnkový matrix pri lokálnom behu:

```bash
PSI_TECH_STUDENTS=tmlcf PSI_TECH_DOCKER=1 python3 -m analysis.run_pipeline
```

Užitočné prepínače:

- `PSI_TECH_DOCKER_MATRIX=0` vypne build matrix cez štandardizované image prostredia.
- `PSI_TECH_DOCKERFILE_BUILD=0` vypne `docker build` podľa Dockerfile.
- `PSI_TECH_DOCKER_COMPOSE_BUILD=1` zapne aj `docker compose build`; predvolene sa robí len `docker compose config`.

Pre dlhší, checkpointovaný Docker-first beh je určený samostatný batch runner:

```bash
python3 -m analysis.run_technical_docker_batch \
  --all \
  --output outputs/docker_full_cohort
```

Runner po každom študentovi atomicky uloží CSV aj `docker_batch_metadata.json`.
Pri opakovaní rovnakého príkazu predvolene preskočí dokončených študentov a
zopakuje iba nedokončené alebo chybové prípady. `--no-resume` začne výstup od
začiatku a `--stop-on-error` ukončí beh pri prvej neočakávanej chybe. Namiesto
`--all` možno použiť `--limit N` alebo `--students id1,id2`. Prepínač
`--from-checkpoint` obnoví pôvodný výber študentov priamo z metadát zadaného
výstupného adresára, čo je vhodné pri reštarte dlhého oddeleného procesu.

## Tool-assisted produkčná validácia

Samostatné rozšírenie nemení Docker matrix ani jeho výsledky. Zo zmrazeného
inventára 237 projektových jednotiek vie pomocou existujúcich produkčných
nástrojov spracovať 198 jednotiek: Node.js, Python a Java/Maven cez Cloud
Native Buildpacks `pack` s explicitným Paketo buildpackom a .NET cez oficiálny
`dotnet publish /t:PublishContainer`. Po úspešnom image builde nasleduje
izolovaný runtime/HTTP smoke test a pri dostupnom HTTP aj OWASP ZAP Baseline.

```bash
python3 -m analysis.run_tool_assisted_validation \
  --all \
  --output outputs/tool_assisted_full_cohort
```

Pre dva súbežné workery pridaj obom príkazom `--shard-count 2` a každému
odlišný `--shard-index 1` alebo `2`. Každý shard musí používať vlastný output
adresár. Po dokončení ich spojí `analysis.merge_tool_assisted_validations`;
presné príkazy sú v `TOOL_ASSISTED_VALIDATION_SK.md`.

Beh je checkpointovaný po projektových jednotkách. Pokračuje opakovaním toho
istého príkazu; `--skip-zap` vypne iba ZAP a `--no-resume` ignoruje existujúce
checkpointy. Výstupy tejto fázy majú prefix `tool_validation_` a sú oddelené
od `technical_*` CSV. Podrobný postup, interpretácia a smoke príkazy sú v
`TOOL_ASSISTED_VALIDATION_SK.md`.

Použité rozhrania vychádzajú z oficiálnej dokumentácie:

- https://buildpacks.io/docs/tools/pack/cli/pack_build/
- https://paketo.io/docs/howto/builders/
- https://learn.microsoft.com/en-us/dotnet/core/containers/sdk-publish
- https://www.zaproxy.org/docs/docker/baseline-scan/

Vygenerované výstupy sa zapisujú do `outputs/en/` a `outputs/sk/`.

## Grafy z technických CSV

Pre standup alebo prezentáciu vieš z technických CSV vygenerovať PNG grafy:

```bash
python -m analysis.generate_technical_charts --input-dir outputs/docker_batch_10
```

Skript číta `raw/*.csv`, ak existuje, inak priamo `technical_*.csv` v zadanom
adresári. PNG súbory a `README.md` s interpretáciou sa zapíšu do
`<input-dir>/charts/`. Pri celej kohorte stačí zmeniť `--input-dir` napríklad
na adresár s full-cohort technickými CSV.

```bash
python3 -m analysis.generate_technical_charts \
  --input-dir outputs/docker_full_cohort
```

## Dynamická analýza výkonu, pamäte a siete

Samostatná fáza meria funkčné backendové scenáre pri pevnej rastúcej záťaži cez
k6 a zbiera Docker Stats API telemetriu backendu, databázy a generátora.
Konfigurácie pokrývajú 16 kandidátskych študentov; dostupnosť HTTP sama nestačí
na zaradenie do benchmarku. Pôvodné technické a tool-assisted výsledky sa nemenia.

```bash
python -m analysis.run_performance_analysis \
  --output outputs/performance_full_cohort
```

Príprava prostredia, pilot, checkpointy, grafy, definície metrík a výskumné
otázky sú v [PERFORMANCE_ANALYSIS_SK.md](PERFORMANCE_ANALYSIS_SK.md).
