# Tool-assisted validation

Táto fáza je samostatným rozšírením technickej analýzy. Nemení pôvodný Docker
matrix ani jeho CSV výstupy. Ako vstup používa zmrazený zoznam projektových
jednotiek z `docker_full_cohort_merged/raw/technical_project_units.csv` a svoje
výsledky zapisuje do nového adresára.

## Použité existujúce nástroje

- Cloud Native Buildpacks `pack` a Paketo Jammy Base Builder pre Node.js,
  Python a Java/Maven jednotky.
- Oficiálny cieľ .NET SDK `dotnet publish /t:PublishContainer` pre .NET
  jednotky. Obraz sa najprv exportuje ako OCI tar archív bez prístupu
  študentského buildu k Docker socketu a až potom sa načíta do Docker démona.
- OWASP ZAP Baseline Scan pre aplikácie, ktoré sa úspešne zostavia, naštartujú
  a odpovedia na HTTP sondu. Ide o spider a pasívne pravidlá, nie aktívny útok.

## Poradie overovania

1. Načíta sa existujúca projektová jednotka a vytvorí sa pracovná kópia bez
   `.git`, `node_modules`, build výstupov a ďalších vendored adresárov.
2. Pre Node.js, Python alebo Java/Maven sa spustí `pack build` s Paketo
   builderom a explicitne zvoleným buildpackom podľa ekosystému z inventára.
   Tento výber zabraňuje nejednoznačnej autodetekcii v hybridných adresároch.
   Uloží sa build report a SBOM, ak ich buildpack poskytne.
3. Pre .NET sa vyberie netestovací `.csproj`, prednostne webový projekt, a
   spustí sa `dotnet publish /t:PublishContainer` v oficiálnom .NET 8 SDK
   obraze. Výsledkom je OCI tar archív.
4. Vytvorený obraz sa skontroluje cez `docker image inspect` a krátko spustí
   na izolovanej Docker sieti.
5. HTTP sonda skúsi porty deklarované v obraze a konzervatívny zoznam bežných
   portov. Živý proces bez HTTP odpovede je samostatný stav.
6. Iba pri HTTP odpovedi sa spustí ZAP Baseline. Exit kódy 0, 1 a 2 znamenajú,
   že scan dobehol; kód 2 štandardne znamená aspoň jedno varovanie bez FAIL.
7. Kontajner, aplikačný obraz, cache volumes, pracovná kópia a po načítaní aj
   veľký .NET OCI archív sa odstránia. Reporty, checkpoint a agregované CSV
   zostanú zachované. Archív možno vedome ponechať cez
   `--keep-image-archives`.

## Výstupy

- `raw/tool_validation_units.csv`: jeden súhrnný riadok na projektovú jednotku.
- `raw/tool_validation_steps.csv`: auditovateľné kroky a normalizované zlyhania.
- `raw/tool_validation_zap_alerts.csv`: agregované metadáta ZAP pravidiel bez
  exportu konkrétnych URL a response payloadov.
- `reports/<student>/<unit>/`: CNB report, SBOM, .NET archív a ZAP reporty.
- `checkpoints/<unit>.json`: bezpečné obnovenie dlhého behu.
- `tool_validation_metadata.json`: konfigurácia a súhrn behu.

## Spustenie

Najprv malý build-only smoke test:

```bash
python3 -m analysis.run_tool_assisted_validation \
  --students apzpq \
  --max-units 1 \
  --skip-zap \
  --output outputs/tool_assisted_smoke
```

Malá vzorka vrátane ZAP:

```bash
python3 -m analysis.run_tool_assisted_validation \
  --students apzpq \
  --output outputs/tool_assisted_sample
```

Celá kohorta:

```bash
python3 -m analysis.run_tool_assisted_validation \
  --all \
  --output outputs/tool_assisted_full_cohort
```

Dva vyvážené paralelné shardy sa spúšťajú do samostatných adresárov:

```bash
python3 -m analysis.run_tool_assisted_validation \
  --all --shard-count 2 --shard-index 1 \
  --output outputs/tool_assisted_full_cohort_shard_1

python3 -m analysis.run_tool_assisted_validation \
  --all --shard-count 2 --shard-index 2 \
  --output outputs/tool_assisted_full_cohort_shard_2
```

Po dokončení sa checkpointy zlúčia a overí sa úplnosť 237 jednotiek:

```bash
python3 -m analysis.merge_tool_assisted_validations \
  --inputs \
    outputs/tool_assisted_full_cohort_shard_1 \
    outputs/tool_assisted_full_cohort_shard_2 \
  --output outputs/tool_assisted_full_cohort_merged \
  --expected-units 237
```

Grafy z novej fázy sa opakovateľne vygenerujú zo zlúčených CSV takto:

```bash
python \
  -m analysis.generate_tool_assisted_charts \
  --input-dir outputs/tool_assisted_full_cohort_merged \
  --matrix-dir outputs/docker_full_cohort_merged
```

PNG, interpretačný `README.md` a auditovateľné `chart_metrics.csv` sa zapíšu
do `tool_assisted_full_cohort_merged/charts/`.

Runner predvolene obnovuje výsledky z checkpointov. `--no-resume` začne nový
agregovaný beh, `--skip-zap` vykoná iba image build a runtime/HTTP overenie a
`--keep-images` ponechá vytvorené aplikačné obrazy na manuálnu kontrolu.
`--keep-image-archives` ponechá aj .NET OCI archívy. Konkrétnu projektovú
jednotku možno vybrať cez `--units <unit_id>`.

## Interpretácia

Úspešný `pack build` alebo `PublishContainer` znamená, že existujúci nástroj
dokázal zo zdrojov vytvoriť OCI obraz. Neznamená to automaticky, že aplikácia
funguje. HTTP dostupnosť je silnejší, ale stále iba technický smoke dôkaz.
ZAP alert je pasívny bezpečnostný signál a bez manuálnej validácie sa nemá
označovať ako potvrdená zraniteľnosť.
