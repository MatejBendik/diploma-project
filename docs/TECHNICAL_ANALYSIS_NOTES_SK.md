# Pracovné poznámky k technickej analýze

## Docker-first execution režim

Do technickej analýzy artefaktov bol doplnený režim `PSI_TECH_EXECUTION_BACKEND=docker`.
V tomto režime sa hlavné `technical_execution_results.csv` nepočíta z lokálne
nainštalovaných nástrojov na notebooku, ale zo štandardizovaného Docker
kontajnerového matrixu.

Podporované kontajnerové prostredia:

- Node.js: `node20`, `node22`
- Python: `python311`, `python312`
- Java/Maven: `jdk8`, `jdk11`, `jdk17`, `jdk21`
- .NET: `dotnet8`

Kontajnerový matrix teraz nezapisuje iba jeden zložený build pokus, ale
samostatné kroky podľa dostupnej konfigurácie projektu:

- `install`
- `build`
- `lint`
- `test`
- `runtime`
- `security_audit` pri Node projektoch cez `npm audit --json`

Tým sa znižuje metodické skreslenie spôsobené tým, že lokálne prostredie nemá
napríklad `mvn` alebo `dotnet`. Ak projekt v Docker režime zlyhá, zlyhanie je
bližšie ku konfigurácii projektu alebo jeho závislostiam než ku konkrétnemu
notebooku, na ktorom sa analýza spúšťa.

## Dôležitý metodický rozdiel

Pôvodný lokálny režim je stále dostupný a zostáva default. Nový Docker režim je
vhodný najmä pre reprodukovateľnejšie meranie build/check/test úspešnosti.

Príklad spustenia malej vzorky:

```bash
PSI_TECH_STUDENTS=apzpq PSI_TECH_EXECUTION_BACKEND=docker python3 -m analysis.run_pipeline
```

Pre full-cohort beh bude praktickejšie spúšťať analýzu dávkovo alebo s logovaním,
pretože prvé stiahnutie image prostredí a dependency restore/build krokov môže
trvať výrazne dlhšie než statická analýza.

## Prvý overovací sample

Na vzorke `apzpq` Docker režim detegoval dve projektové jednotky:

- Node frontend prešiel buildom v Node 20 aj Node 22.
- .NET backend sa reálne pokúsil buildnúť v `.NET 8` kontajneri a zlyhal ako
  build/configuration problém, nie ako lokálne `dotnet not found`.

Toto je metodicky čistejší výsledok než pôvodný lokálny runner, pretože umožňuje
odlíšiť chýbajúci lokálny nástroj od skutočného problému v projekte.

## Formulácia použiteľná do diplomovej práce

Technická analýza bola rozšírená o kontajnerový execution režim, ktorého cieľom
je znížiť závislosť výsledkov od lokálneho vývojového prostredia. Namiesto toho,
aby sa build, test alebo lint kroky spoliehali na nástroje dostupné na jednom
konkrétnom počítači, pipeline ich vie spúšťať v štandardizovaných Docker image
prostrediach pre hlavné identifikované ekosystémy. Takýto prístup umožňuje
presnejšie rozlišovať medzi zlyhaním spôsobeným chýbajúcim lokálnym nástrojom a
zlyhaním spôsobeným samotnou konfiguráciou alebo implementáciou študentského
projektu. Zároveň zostáva zachované oddelenie statickej analýzy artefaktov,
dependency/security auditu a krátkeho runtime smoke overenia.
