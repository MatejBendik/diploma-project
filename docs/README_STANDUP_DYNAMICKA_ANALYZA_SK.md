# Dynamická analýza študentských projektov – aktuálny stav a postup hodnotenia

## 1. Čo sme implementáciou dosiahli

Rozšírili sme pôvodné výkonové experimenty o **samostatný postup na overovanie nových študentských odovzdaní**.

Pre projekt vieme vykonať čistý štart cez dodaný Docker Compose, overiť vybranú funkčnosť, zmerať správanie pri záťaži a vytvoriť **kartu projektu s výsledkami, percentami splnenia minimálnych požiadaviek a odkazmi na dôkazy**.

Máme implementované:

- spúšťanie dodaného Compose projektu v oddelenej pracovnej kópii;
- prípravu konfigurácie z dodaných `.env.example` súborov;
- kontrolu readiness endpointu;
- prihlásenie testovacích používateľov a kontrolu obsahu dát;
- negatívny test readiness pri odstavení samostatnej databázy;
- opakované záťažové merania a pozorovanie zotavenia;
- meranie odozvy, úspešných operácií, chýb, CPU, pamäte a prenosov;
- rozlíšenie chyby aplikácie, nepodporovanej konfigurácie a neplatného merania;
- checkpointy na pokračovanie po prerušení;
- karty v Markdown/JSON a súhrnné CSV.

**Získali sme merací nástroj a podklad pre hodnotenie. Použiteľnosť na aktuálnej kohorte ešte musíme potvrdiť pilotom.**

Aktuálne pracujeme lokálne. Naklonovanie repozitára, výber commitu a prípravu adaptéra vykonáva hodnotiteľ; následné overovanie a meranie riadi analyzátor.

## 2. Čo konkrétne vieme hodnotiť

### Minimálne požiadavky

| Požiadavka | Čo dynamicky overujeme |
|---|---|
| Čistý štart | Projekt z konkrétneho commitu sa dá sprevádzkovať cez dodaný Compose bez našich opráv aplikácie |
| Lokálna konfigurácia | Dodané `.env.example` umožnia funkčný lokálny štart bez súkromných údajov hodnotiteľa |
| Automatická inicializácia | Pri nových dátových volumes funguje prihlásenie a čítanie očakávaných testovacích dát bez nášho vlastného seedu |
| Readiness endpoint | Endpoint vráti očakávaný stav pripravenosti a prípadné dohodnuté JSON hodnoty |
| Väzba readiness na databázu | Pri odstavení samostatnej DB endpoint prestane hlásiť pripravenosť a odpovie HTTP 503 |

Automatická inicializácia sa overuje cez **pozorovaný použiteľný stav databázy a dát**. Nejde o dôkaz konkrétneho interného algoritmu vytvárania tabuliek.

### Funkčnosť a správanie počas prevádzky

Samostatne vieme vyhodnotiť:

- či funguje prihlásenie pripravených účtov;
- či čítací endpoint vracia správny obsah;
- koľko správnych operácií aplikácia vybaví pri určenej záťaži;
- ako sa mení odozva a chybovosť;
- či aplikácia padá alebo ju Docker ukončí pre nedostatok pamäte;
- či po záťaži zostane funkčná;
- akú spotrebu CPU, pamäte a siete pri tom pozorujeme.

Tieto výsledky dopĺňajú percentá minima. **Zatiaľ nemajú automaticky pridelené body ani schválené výkonnostné hranice.**

## 3. Postup krok za krokom

### Krok 1: Naklonujeme projekt a vyberieme hodnotený commit

Hodnotiteľ naklonuje repozitár a nastaví konkrétny commit, ktorý chceme analyzovať.

```bash
git clone <URL_REPOZITARA> /cesta/projekty/student-01

git -C /cesta/projekty/student-01 checkout --detach <COMMIT_SHA>
```

Výsledok sa bude vzťahovať na túto konkrétnu verziu projektu. Po oprave projektu budeme vedieť zmerať nový commit a zachovať aj predchádzajúce výsledky.

**Samotný analyzátor zatiaľ repozitáre z GitLabu automaticky nesťahuje.**

### Krok 2: Preštudujeme pokyny a pripravíme adaptér

Z README, konfigurácie a prípadne zdrojového kódu určíme:

| Informácia | Príklad |
|---|---|
| Compose súbor | `compose.yaml` |
| Roly služieb | backend, databáza, frontend, inicializačná služba |
| Interný port backendu | `8080` |
| Príklady konfigurácie | `.env.example` → `.env` |
| Readiness cesta | `/health/ready` |
| Prihlásenie | endpoint, telo požiadavky, očakávaný status |
| Autentifikácia | bearer token alebo session cookies |
| Čítacia operácia | napríklad načítanie katalógu predmetov |
| Očakávané dáta | počet položiek, povinné polia a referenčné hodnoty |

Tieto informácie uložíme do **projektového adaptéra JSON**.

Adaptér opisuje, ako existujúci projekt otestovať. Pri hodnotení pôvodného odovzdania nedopĺňame vlastné dáta, neopravujeme schému a nevypíname študentov rate limiter.

**Príprava adaptéra je zatiaľ ručná práca hodnotiteľa.** Jej čas evidujeme samostatne od automatického času merania.

Chýbajúci opis API v README zaznamenáme ako prekážku prípravy. Neoznačíme ho spätne za nesplnenie novej povinnosti, ktorú študenti nedostali.

### Krok 3: Zaradíme projekt do zoznamu meraní

Pripravíme manifest s identifikátorom projektu, cestou k repozitáru a adaptéru.

```json
{
  "schema_version": 1,
  "cohort": "PSI-2026",
  "projects": [
    {
      "project_id": "student-01",
      "source": "/cesta/projekty/student-01",
      "adapter": "/cesta/merania/student-01.adapter.json",
      "submission_kind": "current",
      "variant": "submitted",
      "preparation": {
        "minutes": null,
        "interventions": []
      }
    }
  ]
}
```

`current` označuje projekt aktuálneho ročníka. `submitted` označuje pôvodné odovzdanie.

Ak by sme projekt museli upraviť, taký beh označíme samostatne ako `diagnostic`. Výsledok po našom zásahu nenahradí hodnotenie pôvodného odovzdania.

### Krok 4: Spustíme vstupné overenie

Na strane hodnotiteľa potrebujeme Python so závislosťami analyzátora, Git, Docker a Compose v2. Požiadavka „iba Docker“ sa týka **spustenia študentského projektu**.

Najprv spustíme prípravné a funkčné overenie:

```bash
python -m analysis.run_semester_analysis \
  --manifest /cesta/merania/manifest.json \
  --prepare-only \
  --output /cesta/vysledky/student-01-commit-A
```

Analyzátor:

1. skontroluje manifest a adaptér;
2. vytvorí snapshot sledovaných súborov z Git `HEAD`;
3. zaznamená commit, hash zdrojov a prítomnosť lokálnych úprav;
4. zaznamená protokol a meracie prostredie;
5. vytvorí checkpoint a počiatočnú kartu projektu.

**Necommitnuté zmeny sa do Git snapshotu nezahrnú.** Pri obyčajnom adresárovom vstupe sa meranie dá vykonať, ale čistý klon zostáva neoverený.

### Krok 5: Pripraví a spustí dodaný Compose projekt

Pre pokus vznikne nová pracovná kópia.

Analyzátor skopíruje dodané príklady konfigurácie na miesta uvedené v adaptéri. Súkromné `.env` súbory z pôvodného pracovného adresára sa neprenesú.

Potom:

1. načíta a vyhodnotí dodané Compose súbory;
2. skontroluje podporovaný spôsob spustenia;
3. zostaví obrazy cez Compose;
4. spustí služby.

Zachováva študentove build príkazy, entrypointy, migrácie a inicializačné mechanizmy.

Pre meranie upraví prevádzkové podmienky: vytvorí oddelené názvy prostriedkov, interné siete, nastaví limity, odstráni publikované hostiteľské porty a vypne automatické reštarty, aby nezakryli pád.

| Služba | CPU | Pamäť |
|---|---:|---:|
| Backend | 2 jadrá | 1 GiB |
| Samostatná databáza | 1 jadro | 1 GiB |
| Generátor záťaže | 1 jadro | 512 MiB |

Nepodporovaný mechanizmus, napríklad externá databázová sieť alebo privilegovaná služba, sa zaznamená ako prekážka nástroja. Automaticky z neho nevznikne zlyhaný študentský build.

### Krok 6: Overí pripravenosť a funkčný základ

Analyzátor čaká na readiness endpoint a overí očakávaný HTTP status aj nakonfigurované obsahové podmienky.

Následne k6 pre každý testovací účet:

1. odošle prihlasovaciu požiadavku;
2. overí prihlasovací status;
3. získa token alebo požadované cookies;
4. vykoná čítaciu operáciu;
5. overí obsah odpovede.

Napríklad pri katalógu predmetov môže kontrolovať:

- očakávaný počet záznamov;
- prítomnosť `id`, `code` a `name`;
- unikátne identifikátory alebo kódy;
- vybrané referenčné hodnoty z testovacích dát.

**HTTP 200 s prázdnym alebo nesprávnym obsahom nestačí na úspech.**

Počet účtov a položiek vychádza z konkrétneho projektu. Nástroj všetkým projektom nenanucuje jednu databázovú schému.

### Krok 7: Otestuje readiness pri výpadku databázy

Po úspešnej funkčnej kontrole analyzátor v tomto oddelenom prípravnom behu zastaví databázovú službu.

Potom opäť kontroluje readiness:

| Pozorovanie | Výsledok |
|---|---|
| Endpoint odpovie HTTP 503 | Väzba na DB je potvrdená týmto testom |
| Endpoint naďalej hlási pripravenosť | Kritérium je nesplnené |
| Backend prestane odpovedať alebo vznikne timeout | Správnu readiness reakciu sme nepotvrdili |
| Projekt má zabudovanú DB bez samostatnej služby | Negatívny test je zatiaľ neoverený |

Iný formát nepripravenosti, napríklad HTTP 200 s osobitným JSON stavom, aktuálne vyžaduje manuálne posúdenie.

Odstavenie DB sa **nepočíta ako pád pri záťažovom meraní**. Ďalšie behy začínajú odznova s čistými dátami.

### Krok 8: Spustíme plné meranie

Po prípravnom overení pokračujeme rovnakým príkazom bez `--prepare-only`:

```bash
python -m analysis.run_semester_analysis \
  --manifest /cesta/merania/manifest.json \
  --output /cesta/vysledky/student-01-commit-A
```

Dokončený preflight sa pri nezmenených vstupoch preskočí.

Analyzátor vykoná **tri nezávislé stupňované behy**. Každý začína novou pracovnou kópiou, kontajnermi a dátovými volumes.

| Fáza | Trvanie | Záťaž |
|---|---:|---:|
| Pokoj | 30 s | bez generovanej aplikačnej záťaže |
| Prihlásenie a kontrolné čítania | podľa počtu účtov | mimo hlavných záťažových fáz |
| Rozohriatie | 30 s | 1 operácia/s |
| Záťaž 1 | 60 s | 1 operácia/s |
| Záťaž 2 | 60 s | 5 operácií/s |
| Záťaž 3 | 60 s | 10 operácií/s |
| Záťaž 4 | 60 s | 20 operácií/s |

Medzi záťažovými fázami je priestor na dokončenie rozpracovaných požiadaviek.

Jedna operácia predstavuje jedno nakonfigurované čítanie cez HTTP GET. **Dvadsať operácií za sekundu neznamená dvadsať používateľov.** Dodané účty sa pri operáciách striedajú.

Počas merania zbierame:

| Metrika | Význam |
|---|---|
| Úspešné operácie/s | Koľko obsahovo správnych čítaní aplikácia dokončila |
| Medián a p95 odozvy | Typická odozva a hranica približne 95 % úspešných odpovedí |
| HTTP 429 | Odmietnutia pre limit požiadaviek |
| HTTP 5xx | Serverové chyby |
| Obsahové chyby | Odpoveď nezodpovedá očakávaným dátam |
| Timeouty | Požiadavky prekročili časový limit |
| CPU a pamäť | Spotreba jednotlivých služieb |
| Sieťové počítadlá | Prijaté a odoslané dáta po službách |
| Stav kontajnerov | Pády a ukončenia pre nedostatok pamäte |

Latenciu úspechov vyhodnocujeme spolu s chybovosťou. Rýchla odpoveď HTTP 429 nie je úspešne vybavená čítacia operácia.

### Krok 9: Overí dlhší beh a zotavenie

Nasleduje ďalší samostatný čistý beh:

1. 30 sekúnd pokoja;
2. prihlásenie a kontrola dát;
3. 15 minút pri jednej operácii za sekundu;
4. 120 sekúnd pozorovania po záťaži;
5. opätovná kontrola prihlásenia a obsahu dát.

Sledujeme stabilitu, vývoj pamäte a následnú funkčnosť aplikácie.

Rast pamäte zaznamenáme ako pozorovanie. **Samotný rast nepotvrdzuje únik pamäte.**

### Krok 10: Overí platnosť merania a vytvorí výsledky

Analyzátor kontroluje, či máme dostatočnú telemetriu a či meranie neobmedzoval generátor alebo hostiteľský počítač.

Neplatný pokus raz zopakuje a pôvodný ponechá v audite. Pozorovaný pád aplikácie eviduje ako aplikačné zlyhanie.

Po pokuse odstráni vlastné kontajnery, siete a dátové volumes. Logy, pracovné podklady a výsledky ostávajú na audit. Docker obrazy zostávajú zachované.

## 4. Ako vznikne percentuálne hodnotenie

Päť minimálnych požiadaviek má v pilotnom súhrne rovnakú váhu: **každá predstavuje 20 percentuálnych bodov**.

Každé kritérium dostane jeden zo stavov:

| Stav | Význam |
|---|---|
| Splnené | Máme zodpovedajúci dôkaz |
| Nesplnené | Pozorovanie preukázalo nesplnenie overovaného kritéria |
| Neoverené | Chýba podklad alebo vhodný spôsob overenia |
| Neplatné meranie | Výsledok ovplyvnil problém meracieho prostredia |

Karta ukáže tri údaje:

- **Potvrdené splnenie:** koľko z piatich požiadaviek máme potvrdených.
- **Pokrytie overením:** pri koľkých už poznáme výsledok splnené/nesplnené.
- **Rozsah po dooverení:** kam sa môže percento posunúť po vyriešení neznámych výsledkov.

Príklad: tri splnené, jedna nesplnená a jedna neoverená požiadavka znamenajú **60 % potvrdené splnenie, 80 % pokrytie a rozsah 60–80 %**.

**Tieto percentá vyjadrujú splnenie definovaného minima. Nie sú automatickou známkou ani celkovým hodnotením kvality projektu.** Ani 100 % minima neznamená overenie všetkých funkcií AIS.

## 5. Čo dostane učiteľ

Pre každý projekt vznikne karta obsahujúca:

- identifikátor projektu a hodnotený commit;
- výsledky kritérií a percentá minima;
- funkčný scenár a rozsah testovacích dát;
- výsledky záťaže, CPU a pamäte;
- dôvody zlyhania, neoverenia alebo neplatnosti;
- odkazy na logy a meracie dôkazy;
- evidovaný čas prípravy adaptéra a prípadné zásahy.

Výstupy zahŕňajú Markdown/JSON karty, súhrnný report, CSV s metrikami a zdrojmi a metadáta protokolu.

[Ukážková karta z dokončeného syntetického merania](../outputs/semester_fixture_load_v1/cards/synthetic-ais--submitted.md)

Ukážka je označená ako testovací projekt. Nedostáva percentuálne hodnotenie tohtoročných požiadaviek.

## 6. Čo už máme overené a čo nasleduje

Pri implementácii prešlo **70 bežných testov a 7 integračných testov v reálnom Dockeri**. Overili sme aj nesprávny obsah pri HTTP 200, nefunkčný login, HTTP 429, pád aplikácie, zavádzajúcu readiness, cookie autentifikáciu a obnovu merania.

Nasleduje pilot na **3–5 aktuálnych projektoch**:

1. potvrdiť spoločný povinný čítací scenár podľa zadania;
2. pripraviť adaptéry a zaznamenať čas ich prípravy;
3. vykonať prípravné overenie a poskytnúť študentom konkrétnu spätnú väzbu;
4. spustiť plné merania a po opravách porovnať nové commity;
5. s učiteľmi dohodnúť využitie kritérií a prípadné výkonnostné hranice.

Porovnávanie výkonu bude vyžadovať rovnocenné scenáre, objemy dát a meracie podmienky.

## 7. Krátky pitch na standup

> Posunul som dynamickú analýzu od experimentov nad starými projektmi k nástroju pre aktuálne odovzdania. Po príprave adaptéra už automaticky overí štart dodaného Docker Compose, pripravenosť aplikácie a databázy, prihlásenie a správnosť vybraných dát. Následne vykoná opakované záťažové merania, sleduje zdroje, pády a zotavenie. Výsledkom je karta projektu s dôkazmi a percentom potvrdeného splnenia minimálnych požiadaviek. Technický postup je overený testami aj v Dockeri; ďalším krokom je pilot na aktuálnych projektoch a dohoda, ktoré výsledky použijeme pri hodnotení.
