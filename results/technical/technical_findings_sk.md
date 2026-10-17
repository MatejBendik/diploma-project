# docker_full_cohort_merged - technické zistenia

## Rozsah behu
- Dátum behu: 2026-06-19 14:38:20.
- Vybraní študenti: aaagw; aejxc; agjdy; ahujk; apzpq; awjso; bfmth; bjblc; blvvf; bmppf; bseru; ceval; cevll; cgcqo; cgelk; cjgva; ckbfi; ckbyz; clfnk; clovn; cmkmy; csgyn; cuqve; dchho; dlpzo; dmjmv; dmtkz; enskr; erhwi; evjii; eyqio; fcmjm; fmalk; fqmux; fvomf; fxlou; fxuuw; gczuo; gjswe; goxhb; gpwdw; gvrnb; gxuli; gzqal; hbmhy; hddsp; hgjkg; hjcjh; hllit; hmdbd; hneqp; hqdnm; htugu; hxfug; icuan; ihvjt; ihxhi; iktds; imwio; iortv; ipekm; iteqa; izinb; jazbq; jeczt; jmqyh; jnmnx; joymj; jsiyj; jtmig; kcetx; klvvd; kopry; koxgm; krkrw; kuimx; kzrop; lhyck; lkoid; lodby; lqxfx; lsssv; luuqi; lvxdh; mavje; mfsvk; miltg; mkxup; mmqgv; mmujz; mnocs; moipd; mthwc; ncsof; ndtpx; nerpn; ngfbr; nljbj; nqfor; nuqqr; nxcwy; nybmb; oitgh; okqet; ouaal; ougan; oxitr; oyayb; pcwlh; pfnme; pihxt; ptvwh; qfhte; qqvrv; qsjiy; rlijm; rqrgu; sgzez; snpws; sqmza; sudcy; syunn; tmlcf; tnxjv; ttnpe; twoqv; udmsz; uecvn; ufvaq; uuxdj; uysha; uzfms; vjpfo; vnpmw; wfxmw; whxji; wjelf; womni; wppqg; wvgle; xdgnj; xhfrf; xmaxu; xouwa; xpdmd; ybjay; yepth; yjuaa; yveoz; ywegw; yxtic; yzrnu; zeawr; ziggv; zisff; zkjuv; zpbdi; zpeqr; zzzuo.
- Režim: `PSI_TECH_EXECUTION_BACKEND=docker`, `PSI_TECH_DOCKERFILE_BUILD=0`.
- Kumulatívny čas spracovania študentov: 21573.6 s.
- Detegované projektové jednotky: 237.
- Študenti bez detegovanej projektovej jednotky: 58 (agjdy; bjblc; ckbfi; ckbyz; clfnk; clovn; csgyn; dlpzo; fxuuw; gczuo; goxhb; gpwdw; gzqal; hbmhy; hddsp; hjcjh; hqdnm; htugu; imwio; ipekm; izinb; jazbq; jeczt; jtmig; kcetx; klvvd; kuimx; kzrop; lhyck; lodby; lqxfx; lvxdh; mfsvk; miltg; mmqgv; mnocs; moipd; mthwc; oitgh; okqet; pcwlh; pihxt; qfhte; rlijm; sgzez; ttnpe; uecvn; uuxdj; vjpfo; wfxmw; wvgle; xdgnj; xmaxu; ybjay; ywegw; zisff; zkjuv; zzzuo).

## Súhrn build/test/lint/runtime
- Jednotky s build/check konfiguráciou: 176 z 237 (74.3%).
- Build/check reálne spustený v kontajneri: 151; úspešný aspoň v jednom prostredí: 95 (62.9% zo spustených).
- Jednotky s lint konfiguráciou: 54; lint úspešný aspoň v jednom prostredí: 6.
- Jednotky s test konfiguráciou: 76; testy úspešné aspoň v jednom prostredí: 15.
- Runtime smoke úspešný aspoň v jednom prostredí: 93.

## Ekosystémy v dávke
- Node.js: 142
- Docker Compose: 37
- Python: 23
- Java / Maven: 22
- .NET: 11
- neznáme: 2

## Docker pripravenosť a štandardizovaný matrix
- Dockerfile bol detegovaný pri 116 jednotkách; samotný `docker build` podľa Dockerfile bol v tomto behu zámerne vypnutý (`PSI_TECH_DOCKERFILE_BUILD=0`) pri 116 z nich.
- Docker Compose súbor bol detegovaný pri 58 jednotkách; `docker compose config` prešiel pri 57. Compose build sa v tejto dávke nepúšťal.
- Štandardizovaný kontajnerový matrix sa spustil pri 151 jednotkách; aspoň jedno build/check prostredie prešlo pri 95.
- Dockerfile/Compose prítomnosť preto interpretujem ako pripravenosť alebo infraštruktúrny signál, nie ako dôkaz, že sa aplikácia kompletne úspešne zbuildovala.

## Najčastejšie kategórie zlyhaní
- nájdené zraniteľnosti: 231
- TypeScript, typová alebo kompilačná chyba: 109
- vyžaduje externú službu: 49
- príkaz zlyhal: 48
- zlyhané testy: 48
- runtime štart zlyhal: 43
- inštalácia závislostí zlyhala: 33
- lint chyby: 32
- chýbajúci modul: 28
- testy nenájdené: 20

## Stav podľa krokov
- build / kontrola / zlyhalo: 157
- build / kontrola / nespustené: 46
- build / kontrola / úspech: 182
- inštalácia / zlyhalo: 44
- inštalácia / úspech: 295
- inštalácia / timeout: 2
- lint / zlyhalo: 74
- lint / nespustené: 23
- lint / úspech: 11
- runtime smoke / zlyhalo: 64
- runtime smoke / nespustené: 39
- runtime smoke / úspech: 181
- bezpečnostný audit / zlyhalo: 231
- bezpečnostný audit / úspech: 16
- testy / zlyhalo: 91
- testy / nespustené: 76
- testy / úspech: 25

## Detail podľa študenta
### aaagw
- `aaagw-01-root` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=10958, test_files=1.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: python311/nespustené/zlyhala inštalácia alebo predchádzajúci krok; python312/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
### aejxc
- `aejxc-01-root` (.NET): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=15500, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:1.
  Testy: dotnet8/úspech/žiadne.
- `aejxc-02-frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=5046, test_files=1.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Testy: node20/zlyhalo/chýbajúci modul; node22/zlyhalo/chýbajúci modul.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### agjdy
- Projektová jednotka nebola detegovaná podľa technických markerov.
### ahujk
- `ahujk-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=15626, test_files=48.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ahujk-02-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=7052, test_files=23.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/zlyhalo/TypeScript, typová alebo kompilačná chyba; jdk21/zlyhalo/TypeScript, typová alebo kompilačná chyba.
- `ahujk-03-frontend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=8574, test_files=25.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/úspech/žiadne; node22/úspech/žiadne.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### apzpq
- `apzpq-01-ais-ui-prototype` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=3263, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `apzpq-02-ais-backend_AIS.API` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2390, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:1.
### awjso
- `awjso-01-backend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=áno, LOC=1728, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `awjso-02-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=4810, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### bfmth
- `bfmth-01-mais-backend` (Python): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2396, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Runtime smoke úspešný v: žiadnom prostredí.
- `bfmth-02-mais-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=3524, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### bjblc
- Projektová jednotka nebola detegovaná podľa technických markerov.
### blvvf
- `blvvf-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=12803, test_files=32.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `blvvf-02-uniport-connect` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=6788, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### bmppf
- `bmppf-01-root` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=14532, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:1.
- `bmppf-02-Backend` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=8016, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:1.
- `bmppf-03-Frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=6516, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### bseru
- `bseru-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=13629, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `bseru-02-backend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=nie, Compose=nie, LOC=3782, test_files=2.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `bseru-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=8570, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ceval
- `ceval-01-tuke-ais-complete` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=26777, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ceval-02-tuke-ais-complete_backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=13850, test_files=0.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
- `ceval-03-tuke-ais-complete_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=11362, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### cevll
- `cevll-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=12510, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `cevll-02-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3962, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
- `cevll-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=5784, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### cgcqo
- `cgcqo-01-MAIS_backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=5095, test_files=6.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
- `cgcqo-02-MAIS_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=10215, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### cgelk
- `cgelk-01-root` (.NET): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=áno, LOC=107174, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: dotnet8/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
- `cgelk-02-frontend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=nie, Compose=nie, LOC=73051, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `cgelk-03-backend_aspnet` (.NET): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=33838, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: dotnet8/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
- `cgelk-04-backend_tools` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=0, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
- `cgelk-05-backend_aspnet_Mais.Web` (.NET): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=33838, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: dotnet8/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
### cjgva
- `cjgva-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=9499, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `cjgva-02-mais-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3609, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
- `cjgva-03-mais-frontend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=5890, test_files=1.
  Build/check neprešiel; hlavné zlyhania: chýbajúci modul:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ckbfi
- Projektová jednotka nebola detegovaná podľa technických markerov.
### ckbyz
- Projektová jednotka nebola detegovaná podľa technických markerov.
### clfnk
- Projektová jednotka nebola detegovaná podľa technických markerov.
### clovn
- Projektová jednotka nebola detegovaná podľa technických markerov.
### cmkmy
- `cmkmy-01-root` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=18251, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### csgyn
- Projektová jednotka nebola detegovaná podľa technických markerov.
### cuqve
- `cuqve-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=17101, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `cuqve-02-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=7812, test_files=0.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/úspech/žiadne.
- `cuqve-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=9286, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### dchho
- `dchho-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=31721, test_files=3.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `dchho-02-Backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=áno, LOC=6277, test_files=2.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
- `dchho-03-Frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=25444, test_files=1.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Testy: node20/zlyhalo/chýbajúci modul; node22/zlyhalo/chýbajúci modul.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### dlpzo
- Projektová jednotka nebola detegovaná podľa technických markerov.
### dmjmv
- `dmjmv-01-mais` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=5511, test_files=3.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
### dmtkz
- `dmtkz-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=22895, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `dmtkz-02-ais-client` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=17318, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `dmtkz-03-ais-server` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=5577, test_files=2.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: node22.
  Dependency audit: nájdené zraniteľnosti:2.
### enskr
- `enskr-01-root` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=3609, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `enskr-02-backend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=1335, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### erhwi
- `erhwi-01-project_backend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=10041, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `erhwi-02-project_frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=14297, test_files=1.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### evjii
- `evjii-01-AIS` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=14081, test_files=2.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `evjii-02-AIS_backend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=nie, Compose=nie, LOC=5303, test_files=2.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `evjii-03-AIS_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=8778, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### eyqio
- `eyqio-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=11693, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `eyqio-02-backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=5366, test_files=0.
  Build/check neprešiel; hlavné zlyhania: chýbajúci modul:2.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `eyqio-03-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=5967, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### fcmjm
- `fcmjm-01-root` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=10749, test_files=5.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
- `fcmjm-02-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=10692, test_files=5.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
### fmalk
- `fmalk-01-root` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=10533, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `fmalk-02-backend` (Node.js): build_config=nie, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=4129, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### fqmux
- `fqmux-01-psi` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=10018, test_files=3.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### fvomf
- `fvomf-01-ais` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=áno, LOC=15897, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
- `fvomf-02-ais_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=13399, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### fxlou
- `fxlou-01-MAIS` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2889, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
- `fxlou-02-MAIS_backend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=1326, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
- `fxlou-03-MAIS_frontend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=1563, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### fxuuw
- Projektová jednotka nebola detegovaná podľa technických markerov.
### gczuo
- Projektová jednotka nebola detegovaná podľa technických markerov.
### gjswe
- `gjswe-01-ais-tuke_skeleton_backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3210, test_files=5.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
- `gjswe-02-ais-tuke_skeleton_docker` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=0, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `gjswe-03-ais-tuke_skeleton_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=7311, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### goxhb
- Projektová jednotka nebola detegovaná podľa technických markerov.
### gpwdw
- Projektová jednotka nebola detegovaná podľa technických markerov.
### gvrnb
- `gvrnb-01-root` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=áno, LOC=12512, test_files=7.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Testy: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
- `gvrnb-02-backend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=3957, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
### gxuli
- `gxuli-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=11893, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `gxuli-02-backend` (Node.js): build_config=nie, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=1206, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `gxuli-03-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=10687, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### gzqal
- Projektová jednotka nebola detegovaná podľa technických markerov.
### hbmhy
- Projektová jednotka nebola detegovaná podľa technických markerov.
### hddsp
- Projektová jednotka nebola detegovaná podľa technických markerov.
### hgjkg
- `hgjkg-01-UI_frontend_mais_prototype_with_user_logos_FIXED` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2285, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `hgjkg-02-UI_prototyp_mais_prototype_f` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=168, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `hgjkg-03-mais_mais_prototype_with_user_logos_FIXED` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=114106, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `hgjkg-04-mais_mais_prototype_with_user_logos_FIXED_backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=8157, test_files=0.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
### hjcjh
- Projektová jednotka nebola detegovaná podľa technických markerov.
### hllit
- `hllit-01-backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2772, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `hllit-02-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=17615, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### hmdbd
- `hmdbd-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=12196, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `hmdbd-02-backend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=3588, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `hmdbd-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=8608, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### hneqp
- `hneqp-01-root` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=15334, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
- `hneqp-02-server` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2886, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### hqdnm
- Projektová jednotka nebola detegovaná podľa technických markerov.
### htugu
- Projektová jednotka nebola detegovaná podľa technických markerov.
### hxfug
- `hxfug-01-ais-tuke-ui` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2093, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### icuan
- `icuan-01-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=12877, test_files=32.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
- `icuan-02-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=29069, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ihvjt
- `ihvjt-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=6479, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ihvjt-02-ais-tuke_ais-tuke-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3299, test_files=0.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/úspech/žiadne.
- `ihvjt-03-ais-tuke_ais-tuke-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=3180, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ihxhi
- `ihxhi-01-zdrojovy_kod` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=15035, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ihxhi-02-zdrojovy_kod_backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=3623, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `ihxhi-03-zdrojovy_kod_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=áno, LOC=11412, test_files=0.
  Build/check neprešiel; hlavné zlyhania: chýbajúci modul:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### iktds
- `iktds-01-root` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=15969, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
### imwio
- Projektová jednotka nebola detegovaná podľa technických markerov.
### iortv
- `iortv-01-sis-frontend-clean` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=2721, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: node20/zlyhalo/chýbajúci modul; node22/zlyhalo/chýbajúci modul.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `iortv-02-sis-frontend-clean_backend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=261, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ipekm
- Projektová jednotka nebola detegovaná podľa technických markerov.
### iteqa
- `iteqa-01-root` (Python): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=29857, test_files=0.
  Build/check prešiel v prostredí: python311; python312.
### izinb
- Projektová jednotka nebola detegovaná podľa technických markerov.
### jazbq
- Projektová jednotka nebola detegovaná podľa technických markerov.
### jeczt
- Projektová jednotka nebola detegovaná podľa technických markerov.
### jmqyh
- `jmqyh-01-root` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=18176, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `jmqyh-02-backend` (Python): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=4067, test_files=0.
  Build/check prešiel v prostredí: python311; python312.
### jnmnx
- `jnmnx-01-ais-prototype` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=12873, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### joymj
- `joymj-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=12833, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `joymj-02-ais` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=2769, test_files=1.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/zlyhalo/TypeScript, typová alebo kompilačná chyba; jdk21/zlyhalo/TypeScript, typová alebo kompilačná chyba.
- `joymj-03-ais_frontend_ais_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=6358, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### jsiyj
- `jsiyj-01-6th_Week` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=23270, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `jsiyj-02-6th_Week_moj-ais-backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=1901, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `jsiyj-03-6th_Week_moj-ais-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=16757, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `jsiyj-04-6th_Week_moj-ais-springboot` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=4612, test_files=0.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
### jtmig
- Projektová jednotka nebola detegovaná podľa technických markerov.
### kcetx
- Projektová jednotka nebola detegovaná podľa technických markerov.
### klvvd
- Projektová jednotka nebola detegovaná podľa technických markerov.
### kopry
- `kopry-01-root` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2764, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### koxgm
- `koxgm-01-root` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=5205, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### krkrw
- `krkrw-01-cursor_Academic_Information_System_UI` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=8144, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `krkrw-02-cursor_backend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=5085, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `krkrw-03-cursor_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=7415, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `krkrw-04-cursor_infra` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=0, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
### kuimx
- Projektová jednotka nebola detegovaná podľa technických markerov.
### kzrop
- Projektová jednotka nebola detegovaná podľa technických markerov.
### lhyck
- Projektová jednotka nebola detegovaná podľa technických markerov.
### lkoid
- `lkoid-01-source_api` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=5073, test_files=6.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Runtime smoke úspešný v: žiadnom prostredí.
- `lkoid-02-source_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=11936, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### lodby
- Projektová jednotka nebola detegovaná podľa technických markerov.
### lqxfx
- Projektová jednotka nebola detegovaná podľa technických markerov.
### lsssv
- `lsssv-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=33327, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `lsssv-02-backend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=8521, test_files=2.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `lsssv-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=24806, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### luuqi
- `luuqi-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=11155, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `luuqi-02-mais-tuke-prototype` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=11155, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `luuqi-03-mais-tuke-prototype_backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=5014, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:4.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
### lvxdh
- Projektová jednotka nebola detegovaná podľa technických markerov.
### mavje
- `mavje-01-mais` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=11497, test_files=1.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/zlyhalo/vyžaduje externú službu; jdk21/zlyhalo/vyžaduje externú službu.
### mfsvk
- Projektová jednotka nebola detegovaná podľa technických markerov.
### miltg
- Projektová jednotka nebola detegovaná podľa technických markerov.
### mkxup
- `mkxup-01-code` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=11742, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `mkxup-02-code_ais-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=4159, test_files=2.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/úspech/žiadne.
- `mkxup-03-code_ais-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=7583, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### mmqgv
- Projektová jednotka nebola detegovaná podľa technických markerov.
### mmujz
- `mmujz-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=37171, test_files=6.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `mmujz-02-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=33504, test_files=6.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
- `mmujz-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=3667, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### mnocs
- Projektová jednotka nebola detegovaná podľa technických markerov.
### moipd
- Projektová jednotka nebola detegovaná podľa technických markerov.
### mthwc
- Projektová jednotka nebola detegovaná podľa technických markerov.
### ncsof
- `ncsof-01-ais-tuke` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=19540, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ncsof-02-ais-tuke_backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=8285, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `ncsof-03-ais-tuke_frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=11255, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ndtpx
- `ndtpx-01-root` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=45377, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### nerpn
- `nerpn-01-ais_portal` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=7760, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `nerpn-02-UI_UX_Generated_Source_Code` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=12021, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ngfbr
- `ngfbr-01-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=4277, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### nljbj
- `nljbj-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=5498, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `nljbj-02-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=1476, test_files=1.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/zlyhalo/TypeScript, typová alebo kompilačná chyba; jdk21/zlyhalo/TypeScript, typová alebo kompilačná chyba.
- `nljbj-03-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=4022, test_files=0.
  Build/check prešiel v prostredí: node22.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/úspech/žiadne.
  Runtime smoke úspešný v: node22.
  Dependency audit: nájdené zraniteľnosti:1.
### nqfor
- `nqfor-01-11.Iteracia_ais-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=áno, LOC=5937, test_files=1.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/zlyhalo/vyžaduje externú službu.
- `nqfor-02-11.Iteracia_ais_frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=8601, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### nuqqr
- `nuqqr-01-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=áno, LOC=5279, test_files=0.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/úspech/žiadne.
- `nuqqr-02-frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=20531, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### nxcwy
- `nxcwy-01-ais-backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=5729, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `nxcwy-02-ais-frontend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=nie, Compose=nie, LOC=8191, test_files=0.
  Build/check neprešiel; hlavné zlyhania: chýbajúci modul:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### nybmb
- `nybmb-01-root` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=4401, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
- `nybmb-02-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=201, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `nybmb-03-backend_aspnet` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=4200, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
- `nybmb-04-backend_tools` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=0, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
- `nybmb-05-backend_aspnet_Mais.Web` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=4200, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:1.
### oitgh
- Projektová jednotka nebola detegovaná podľa technických markerov.
### okqet
- Projektová jednotka nebola detegovaná podľa technických markerov.
### ouaal
- `ouaal-01-root` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=38894, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: nájdené zraniteľnosti:2.
- `ouaal-02-my-react-express-app_client` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=29624, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `ouaal-03-my-react-express-app_server` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=7141, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### ougan
- `ougan-01-app` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=40123, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ougan-02-app_Frontend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=25730, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: nájdené zraniteľnosti:2.
- `ougan-03-app_db` (neznáme): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=1801, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ougan-04-app_Backend_mais` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=12592, test_files=1.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/zlyhalo/vyžaduje externú službu.
- `ougan-05-app_Frontend_my-react-app` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=25730, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### oxitr
- `oxitr-01-mais2-enrollment` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=11128, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `oxitr-02-mais2-ui` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=745, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `oxitr-03-mais2-enrollment_backend` (Python): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=6143, test_files=0.
  Build/check prešiel v prostredí: python311; python312.
- `oxitr-04-mais2-enrollment_frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=4971, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### oyayb
- `oyayb-01-tuke_ais` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=13406, test_files=0.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
### pcwlh
- Projektová jednotka nebola detegovaná podľa technických markerov.
### pfnme
- `pfnme-01-mais_tuke` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=11635, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `pfnme-02-mais_tuke_backend` (Python): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=1557, test_files=0.
  Build/check prešiel v prostredí: python311; python312.
- `pfnme-03-mais_tuke_frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=10078, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### pihxt
- Projektová jednotka nebola detegovaná podľa technických markerov.
### ptvwh
- `ptvwh-01-projekt_backend` (Node.js): build_config=nie, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=3586, test_files=3.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `ptvwh-02-projekt_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=9520, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### qfhte
- Projektová jednotka nebola detegovaná podľa technických markerov.
### qqvrv
- `qqvrv-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=6866, test_files=7.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `qqvrv-02-Backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3054, test_files=7.
  Build/check neprešiel; hlavné zlyhania: vyžaduje externú službu:4.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
- `qqvrv-03-Frontend_my-app` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=3812, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/úspech/žiadne; node22/úspech/žiadne.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### qsjiy
- `qsjiy-01-root` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=8487, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### rlijm
- Projektová jednotka nebola detegovaná podľa technických markerov.
### rqrgu
- `rqrgu-01-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=18, test_files=1.
  Build/check neprešiel; hlavné zlyhania: nekompatibilná JDK verzia:3; kompilačná alebo syntaktická chyba:1.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
- `rqrgu-02-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=10745, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### sgzez
- Projektová jednotka nebola detegovaná podľa technických markerov.
### snpws
- `snpws-01-ais-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=2271, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `snpws-02-ais_src_main_java_com_tuke_ais` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=351, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
### sqmza
- `sqmza-01-root` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=20897, test_files=1.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### sudcy
- `sudcy-01-5._cvicenie_codes` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=927, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### syunn
- `syunn-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=27602, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `syunn-02-mais-portal-frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=19948, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `syunn-03-mais_project` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=7654, test_files=2.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: žiadnom prostredí.
### tmlcf
- `tmlcf-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=11782, test_files=6.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `tmlcf-02-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3560, test_files=6.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
- `tmlcf-03-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=5188, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### tnxjv
- `tnxjv-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=14015, test_files=6.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `tnxjv-02-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=3971, test_files=6.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
- `tnxjv-03-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=10044, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Runtime smoke úspešný v: žiadnom prostredí.
### ttnpe
- Projektová jednotka nebola detegovaná podľa technických markerov.
### twoqv
- `twoqv-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=34324, test_files=14.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `twoqv-02-ais-tuke-demo` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=16636, test_files=8.
  Build/check prešiel v prostredí: node20; node22.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `twoqv-03-ais-tuke-backend_backend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=17688, test_files=6.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### udmsz
- `udmsz-01-figmaMake` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=13167, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### uecvn
- Projektová jednotka nebola detegovaná podľa technických markerov.
### ufvaq
- `ufvaq-01-Claude_tuke-ais` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=24326, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `ufvaq-02-Claude_tuke-ais_backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=10942, test_files=0.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
- `ufvaq-03-Claude_tuke-ais_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=13384, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### uuxdj
- Projektová jednotka nebola detegovaná podľa technických markerov.
### uysha
- `uysha-01-packages_backend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=11764, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `uysha-02-packages_frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=19828, test_files=1.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Testy: node20/zlyhalo/chýbajúci modul; node22/zlyhalo/chýbajúci modul.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### uzfms
- `uzfms-01-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=1376, test_files=6.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: python311/nespustené/zlyhala inštalácia alebo predchádzajúci krok; python312/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
- `uzfms-02-frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=5887, test_files=1.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### vjpfo
- Projektová jednotka nebola detegovaná podľa technických markerov.
### vnpmw
- `vnpmw-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=9087, test_files=6.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `vnpmw-02-ais-frontend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=4676, test_files=1.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `vnpmw-03-ais_backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=4411, test_files=5.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
### wfxmw
- Projektová jednotka nebola detegovaná podľa technických markerov.
### whxji
- `whxji-01-mais-clone` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=28005, test_files=1.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
- `whxji-02-ui-prototype` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=12030, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### wjelf
- `wjelf-01-project-tais_tais-backend` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=nie, Compose=nie, LOC=2412, test_files=6.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Testy: node20/zlyhalo/zlyhané testy; node22/zlyhalo/zlyhané testy.
  Runtime smoke úspešný v: node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `wjelf-02-project-tais_tais-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2813, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### womni
- `womni-01-root` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=12573, test_files=1.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: nájdené zraniteľnosti:2.
- `womni-02-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=2541, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:4.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
- `womni-03-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=9803, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### wppqg
- `wppqg-01-root` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=áno, LOC=10770, test_files=11.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
### wvgle
- Projektová jednotka nebola detegovaná podľa technických markerov.
### xdgnj
- Projektová jednotka nebola detegovaná podľa technických markerov.
### xhfrf
- `xhfrf-01-Client` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=27672, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `xhfrf-02-Server_Mais` (.NET): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=1971, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:1.
### xmaxu
- Projektová jednotka nebola detegovaná podľa technických markerov.
### xouwa
- `xouwa-01-backend` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=2402, test_files=1.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
- `xouwa-02-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=12909, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### xpdmd
- `xpdmd-01-root` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=18111, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `xpdmd-02-backend_is_mais` (neznáme): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=3766, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `xpdmd-03-frontend_is_mais` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=14281, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Runtime smoke úspešný v: žiadnom prostredí.
### ybjay
- Projektová jednotka nebola detegovaná podľa technických markerov.
### yepth
- `yepth-01-root` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=23854, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `yepth-02-apps_api` (Node.js): build_config=áno, testy=áno, lint=áno, Dockerfile=áno, Compose=nie, LOC=7545, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Testy: node20/zlyhalo/testy nenájdené; node22/zlyhalo/testy nenájdené.
  Runtime smoke úspešný v: node20.
  Dependency audit: nájdené zraniteľnosti:2.
### yjuaa
- `yjuaa-01-ais` (Docker Compose): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=7544, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
- `yjuaa-02-ais_backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=2320, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `yjuaa-03-ais_db` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=263, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: nájdené zraniteľnosti:2.
- `yjuaa-04-ais_frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=áno, Compose=nie, LOC=4961, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Lint: node20/zlyhalo/lint chyby; node22/zlyhalo/lint chyby.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### yveoz
- `yveoz-01-backend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=1940, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: žiadnom prostredí.
  Dependency audit: nájdené zraniteľnosti:2.
- `yveoz-02-frontend` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=3170, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Lint: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ywegw
- Projektová jednotka nebola detegovaná podľa technických markerov.
### yxtic
- `yxtic-01-root` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=áno, Compose=áno, LOC=41836, test_files=2.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.
- `yxtic-02-backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=5253, test_files=1.
  Build/check prešiel v prostredí: jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk21/zlyhalo/vyžaduje externú službu.
- `yxtic-03-frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=áno, Compose=nie, LOC=34893, test_files=0.
  Build/check prešiel v prostredí: node20; node22.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### yzrnu
- `yzrnu-01-backend` (Python): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=1988, test_files=0.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Runtime smoke úspešný v: žiadnom prostredí.
- `yzrnu-02-frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=3362, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### zeawr
- `zeawr-01-AIS` (Python): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=áno, LOC=1362, test_files=1.
  Build/check prešiel v prostredí: python311; python312.
  Testy: python311/zlyhalo/zlyhané testy; python312/zlyhalo/zlyhané testy.
- `zeawr-02-AIS_frontend` (Node.js): build_config=áno, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2460, test_files=0.
  Build/check neprešiel; hlavné zlyhania: TypeScript, typová alebo kompilačná chyba:2.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### ziggv
- `ziggv-01-mais-frontend` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=nie, Compose=nie, LOC=5889, test_files=1.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Testy: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
- `ziggv-02-mais_backend` (Node.js): build_config=nie, testy=nie, lint=nie, Dockerfile=nie, Compose=nie, LOC=2135, test_files=0.
  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
### zisff
- Projektová jednotka nebola detegovaná podľa technických markerov.
### zkjuv
- Projektová jednotka nebola detegovaná podľa technických markerov.
### zpbdi
- `zpbdi-01-mais-asi` (Node.js): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=áno, LOC=7996, test_files=1.
  Build/check neprešiel; hlavné zlyhania: príkaz zlyhal:2.
  Testy: node20/zlyhalo/TypeScript, typová alebo kompilačná chyba; node22/zlyhalo/TypeScript, typová alebo kompilačná chyba.
  Runtime smoke úspešný v: node20; node22.
  Dependency audit: nájdené zraniteľnosti:2.
- `zpbdi-02-mais-asi_backend` (Java / Maven): build_config=áno, testy=áno, lint=nie, Dockerfile=áno, Compose=nie, LOC=2703, test_files=0.
  Build/check prešiel v prostredí: jdk17; jdk21.
  Testy: jdk8/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk11/nespustené/zlyhala inštalácia alebo predchádzajúci krok; jdk17/úspech/žiadne; jdk21/úspech/žiadne.
### zpeqr
- `zpeqr-01-ais-tuke` (Node.js): build_config=áno, testy=nie, lint=áno, Dockerfile=nie, Compose=nie, LOC=31709, test_files=0.
  Build/check neprešiel; hlavné zlyhania: bez detailu.
  Lint: node20/nespustené/zlyhala inštalácia alebo predchádzajúci krok; node22/nespustené/zlyhala inštalácia alebo predchádzajúci krok.
  Runtime smoke úspešný v: žiadnom prostredí.
### zzzuo
- Projektová jednotka nebola detegovaná podľa technických markerov.

## Bezpečnostné signály
- Statický security scan našiel 917 redaktovaných nálezov u 88 študentov.
- natvrdo zapísané tajomstvo: 888
- prítomný .env súbor: 29
- Študenti s nálezmi: aaagw; aejxc; ahujk; awjso; bfmth; blvvf; bmppf; bseru; ceval; cevll; cgcqo; cgelk; cjgva; cmkmy; cuqve; dchho; dmtkz; enskr; erhwi; evjii; eyqio; fmalk; fqmux; gvrnb; gxuli; hgjkg; hllit; hmdbd; hneqp; icuan; ihvjt; ihxhi; iktds; iortv; iteqa; jnmnx; joymj; jsiyj; kopry; koxgm; krkrw; lkoid; lsssv; luuqi; mavje; mkxup; mmujz; ncsof; ndtpx; ngfbr; nljbj; nqfor; nuqqr; nxcwy; nybmb; ouaal; ougan; oyayb; pfnme; ptvwh; qqvrv; qsjiy; rqrgu; sqmza; syunn; tmlcf; tnxjv; twoqv; udmsz; ufvaq; uysha; uzfms; vnpmw; whxji; wjelf; womni; wppqg; xhfrf; xouwa; xpdmd; yepth; yjuaa; yveoz; yxtic; zeawr; ziggv; zpbdi; zpeqr.

## Metodická interpretácia
- Tento batch ukazuje Docker-first technické overenie vybranej vzorky alebo kohorty. Kontajnerový režim eliminuje časť kategórie `tool_missing` spôsobenej lokálnym notebookom.
- Ak build zlyhá v príslušnom Docker image, je to silnejší signál problému v projekte, konfigurácii alebo závislostiach než pri lokálnom runneri bez potrebného nástroja.
- Runtime smoke stále nie je plnohodnotné UI/end-to-end testovanie. Znamená iba, že proces v krátkom intervale nespadol okamžite.
- `npm audit --json` je dependency audit pre Node projekty, nie dynamické bezpečnostné testovanie bežiacej aplikácie.

## Výstupy
- `raw/`: nelokalizované CSV s internými hodnotami.
- `sk/`: slovenské lokalizované CSV.
- `technical_artifact_report.md`: technický report vygenerovaný rovnakou reportovacou funkciou ako hlavný pipeline.
