# Technické grafy z CSV výstupov

Tento adresár obsahuje opakovateľne generované PNG grafy z technickej analýzy artefaktov.

## Ako regenerovať

```bash
/Users/matejbendik/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m analysis.generate_technical_charts --input-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/docker_full_cohort_merged --output-dir /Users/matejbendik/Desktop/dp/analysis/analysis/outputs/docker_full_cohort_merged/charts
```

## Rýchly súhrn dát
- Študenti vo vzorke: 159.
- Detegované projektové jednotky: 237.
- Build/check spustený: 151; úspešný aspoň raz: 95.
- Security nálezy: 917 redaktovaných záznamov.
- Najčastejšia kategória zlyhania: Nájdené zraniteľnosti (231 krokov).

## Grafy

### Od detekcie projektu po úspešné overenie
![Od detekcie projektu po úspešné overenie](01_execution_funnel.png)

Najlepšie ukazuje metodický posun: už nerozlišujeme iba, či existuje konfigurácia, ale aj či sa reálne podarila spustiť v štandardizovanom kontajneri.

### Build výsledok podľa ekosystému
![Build výsledok podľa ekosystému](02_build_outcome_by_ecosystem.png)

Porovnáva stacky medzi sebou. Na standupe sa hodí na vysvetlenie, že úspešnosť nie je jednotná naprieč Node, .NET, Python, Java/Maven a Compose jednotkami.

### Najčastejšie technické zlyhania
![Najčastejšie technické zlyhania](03_top_failure_categories.png)

Dáva učiteľom rýchly prehľad, či dominujú chýbajúce lokálne nástroje, dependency problémy, typové chyby, testy alebo bezpečnostný audit.

### Krok × stav heatmapa
![Krok × stav heatmapa](04_step_status_heatmap.png)

Kompaktná mapa celej execution pipeline: inštalácia, build, lint, test, runtime a dependency audit.

### Profil študentov podľa technických signálov
![Profil študentov podľa technických signálov](05_student_technical_profile.png)

Ukazuje, ktorí študenti majú viac jednotiek, úspešné build/runtime kroky alebo bezpečnostné nálezy. Pri celej kohorte zobrazí len najvýraznejších.

### Docker pripravenosť vs. matrix
![Docker pripravenosť vs. matrix](06_docker_readiness_matrix.png)

Dobré na vysvetlenie, že Dockerfile/Compose prítomnosť je iba pripravenosť, kým matrix success je reálne technické overenie.

### Testovateľnosť voči veľkosti kódu
![Testovateľnosť voči veľkosti kódu](07_code_size_vs_tests.png)

Scatter plot hľadá vzťah medzi veľkosťou kódu, počtom testovacích súborov a build výsledkom.

## Poznámka k interpretácii

Grafy zobrazujú technické signály z finálnych `artifacts/`. Security grafy kombinujú statický scan a dependency audit; nejde o dynamický penetračný test bežiacej aplikácie. Runtime smoke znamená iba krátke overenie, že proces nespadol okamžite.
