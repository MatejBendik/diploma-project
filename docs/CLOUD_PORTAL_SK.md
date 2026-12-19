# Učiteľský portál pre dynamickú analýzu MAiS

Učiteľ sa prihlási heslom, vloží HTTPS odkaz na koreň projektu priamo do prehľadu a klikne na **Spustiť analýzu**. Portál z názvu GitLab projektu odvodí označenie pre históriu, pripne SHA predvolenej vetvy a zaradí meranie do radu. PostgreSQL uchová kartu výsledku vrátane metrík, konfigurácie a histórie behov.

Automatická analýza vyberie konvenčný hlavný Compose súbor, spustí predvolené služby a použije dostupnú `.env.example`. Overí zostavenie, štart a deklarované Docker healthchecky. Počas merania zaznamená CPU, pamäť a sieťové prenosy služieb. Keď healthcheck backendu jednoznačne uvádza lokálny readiness endpoint, generátor k6 ho volá cez internú sieť v stupňoch 1, 5 a 10 požiadaviek za sekundu. Karta uvádza cieľ záťaže, odozvu, chybovosť a metriky služieb v pokoji, počas záťaže a po nej. Pri projekte bez rozpoznateľného readiness endpointu zobrazí metriky v pokoji a dôvod vynechania záťaže. Prihlásenie a kontroly obsahu dát si vyžadujú samostatný testovací kontrakt. Staršie záznamy zostávajú v histórii.

Pri platnej záťaži karta eviduje, či sledované služby zostali spustené bez pádu alebo OOM. Ak Compose jednoznačne identifikuje službu databázy a readiness endpoint, runner po meraní skontroluje HTTP 503 pri výpadku databázy a HTTP 200 po jej obnovení.

Automatická detekcia rozpozná aj požiadavku `GET` alebo `HEAD`, ktorú Bash healthcheck odošle na loopback cez `/dev/tcp` a ten istý súborový deskriptor. Pri viacerých rôznych kandidátoch analyzátor endpoint automaticky nevyberie.

Ak Compose neuvádza healthcheck, príprava skontroluje poslednú fázu Dockerfile bez explicitného cieľa zostavenia. Pri chýbajúcej kontrole môže navrhnúť známu cestu z README.md pri Compose súbore a jednoznačný interný port z ports alebo EXPOSE. Prednosť má cesta pripravenosti pred všeobecným stavom. Pri takomto návrhu musí HTTP 200 obsahovať kladný stav v texte alebo JSON. HTML, nejasná odpoveď či nesprávna cesta ponechajú kritérium neoverené a runner vynechá záťaž aj odstavenie databázy. Pri viacerých databázach sa zohľadnia priame závislosti backendu. Pri SQLite bez samostatnej služby sa výpadok databázy netestuje.

Pri aktualizácii vytvor na portáli súbor `pause-claims` v adresári `CLOUD_STORAGE`. Počkaj na dokončenie aktívneho behu, aktualizuj runner a po spustení služby súbor odstráň. Existujúce prípravy si ponechajú pôvodný adaptér. Nové pravidlá výberu sa uplatnia pri novej príprave.

Správca môže pre službu prípravy nastaviť `CLOUD_REVIEWED_CONTRACTS_FILE` na súkromný JSON súbor s právami `0600`. Na najvyššej úrovni je kľúč s plnou GitLab cestou projektu bez hostiteľa a koncovky `.git`. Jeho hodnota obsahuje `commit` s úplným SHA, `scenario_id`, `login` a `read` v rovnakom formáte ako [ukážkový adaptér](../examples/semester/adapter.example.json). Použi syntetické účty a predpoklady o dátach z čistého štartu. Kontrakt sa použije len pre zhodný commit s rozpoznateľným readiness endpointom. Prihlásenie a kontrola dát sa vykonajú pred záťažou aj po nej. Učiteľ naďalej zadáva iba GitLab odkaz.

Pre PSI 2026 sa pri prehliadke 23 stiahnutých odovzdaní našiel hlavný Compose súbor a `.env.example` pri každom projekte. Sedemnásť konfigurácií prešlo vyhodnotením Docker Compose a kontrolou izolácie. Päť odovzdaní malo neúplný Dockerfile v predvolenej službe a jedno odkazovalo na chýbajúci lokálny súbor alebo adresár. Sedem konfigurácií explicitne deklarovalo rozpoznateľný readiness endpoint backendu. Toto overenie pokrýva konfiguráciu. Skutočné zostavenie a štart jednotlivých odovzdaní overí izolovaný runner.

Pri reálnych projektoch sa ako nové odovzdanie použije aktuálny commit predvolenej vetvy v čase prípravy. **Pripraviť nový beh** v histórii načíta vetvu znova a zobrazí nový SHA na potvrdenie. Príprava zostane dostupná 24 hodín. Repozitár i rozbalený zdroj majú pre pilot limit 100 MiB. Testovacie účty majú používať výlučne syntetické údaje. Pri opätovnom použití adaptéra môže učiteľ použiť uložené účty bez ich zobrazenia vo formulári.

## Terminálový režim na jednej VM

Na existujúcej VM sa pripoj cez TUKE VPN a SSH. Priprav Git, Python s virtuálnym prostredím a Docker s Compose v2. Pre študentské projekty použi vyhradený účet, rootless Docker s cgroup v2 a systemd a sieťové obmedzenia pre runnera opísané nižšie. Po ich overení nastav v termináli `PSI_CLOUD_BUILD_PROXY` a `CLOUD_RUNNER_ISOLATED=1`. Terminálový režim používa lokálne súbory a rovnaký semestrálny analyzátor ako portál.

Z koreňa repozitára spusti najprv vzorový projekt. `--quick` skracuje technický pilot vzorového projektu.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[cloud-runner]'
.venv/bin/mais-analyza --fixture --quick
```

Pre reálny projekt spusti `.venv/bin/mais-analyza` a vlož HTTPS odkaz na koreň projektu. Pri prvom použití zadaj školský GitLab hostiteľ. Voliteľne ho nastav cez `CLOUD_GIT_HOST` a povoľ konkrétnu skupinu cez `CLOUD_GIT_GROUP`. Pre súkromný projekt zadaj používateľa skupinového alebo projektového tokenu s `read_repository`. Samotný token CLI vypýta skryto. Pri neinteraktívnom spustení použi `--git-user` a `--git-token-file` so súborom prístupným iba príslušnému účtu.

CLI načíta predvolenú vetvu, zobrazí SHA a ponúkne šablónu adaptéra s nájdeným Compose súborom. V editore doplň mená služieb, port, endpointy, syntetické účty a očakávané dáta. Editor sa vyberá podľa `VISUAL` alebo `EDITOR`. Potom zvoľ funkčné overenie alebo plnú analýzu. Existujúci adaptér môžeš zadať rovno.

```bash
.venv/bin/mais-analyza --adapter /cesta/k/adapter.json --profile full
```

Voľba `--prepare` skončí po vytvorení klonu, manifestu a šablóny. Po úprave súboru `adapter.json` použi príkaz `--resume`, ktorý CLI vypíše. Rovnaký príkaz pokračuje aj v prerušenom meraní. Pri dlhom behu môžeš pred štartom otvoriť `tmux`, aby meranie pokračovalo po odpojení SSH. Každé nové spustenie dostane vlastný priečinok pod `outputs/semester_cli/`. Po dokončení CLI vypíše cestu k Markdown karte a v rovnakom priečinku sú strojové výsledky.

## Lokálne overenie na vzorovom projekte

Potrebný je spustený PostgreSQL, Docker s Compose v2, Git, Python 3.11+ a Node.js 22 alebo 24. Príklad predpokladá vlastnú databázu `mais` a pracovný adresár mimo zdieľaných priečinkov. Z koreňa repozitára nainštaluj služby do virtuálneho prostredia a frontend zostav cez npm.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[cloud-portal,cloud-runner]'
npm --prefix portal ci
```

Priprav dočasný súbor prostredia s právami `0600` s uvedenými premennými. Vytvor adresár `CLOUD_STORAGE` s právami `0700`. `CLOUD_RUNNER_TOKEN_FILE` ukazuje na samostatný súbor obsahujúci rovnaký token ako `CLOUD_RUNNER_TOKEN`. Nastavenia môžeš kopírovať zo vzorov v [deploy/cloud](../deploy/cloud/).

| Premenná | Lokálna hodnota |
| --- | --- |
| `CLOUD_ORIGIN` | `http://localhost:3000` |
| `CLOUD_DATABASE_URL` | `postgresql+psycopg://127.0.0.1:5432/mais` alebo DSN vlastnej lokálnej databázy |
| `CLOUD_STORAGE`, `CLOUD_RUNNER_WORK` | Absolútne cesty k dvom zapisovateľným adresárom |
| `CLOUD_FIXTURE_ONLY`, `CLOUD_RUNNER_FIXTURE_QUICK` | `1` |
| `CLOUD_ANALYZER_VERSION` | Identifikátor zdrojovej verzie, pri lokálnom vývoji napríklad `local-dev` |
| `CLOUD_PASSWORD_HASH`, `CLOUD_ADAPTER_KEY`, `CLOUD_RUNNER_TOKEN` | Vygenerované hodnoty uvedené nižšie |

```bash
.venv/bin/python -c 'from argon2 import PasswordHasher; from getpass import getpass; print(PasswordHasher().hash(getpass("Heslo učiteľa: ")))'
.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Po načítaní prostredia do príslušných terminálov spusti migráciu a potom jednotlivé procesy.

```bash
.venv/bin/python -m analysis.cloud.db migrate
.venv/bin/python -m uvicorn analysis.cloud.api:create_app --factory --host 127.0.0.1 --port 8300
.venv/bin/python -m analysis.cloud.preparer
.venv/bin/python -m analysis.cloud.runner
MAIS_LOCAL_API=http://127.0.0.1:8300 npm --prefix portal run dev -- --hostname 127.0.0.1 --port 3000
```

Otvor [lokálny portál](http://localhost:3000/) a vyber **Spustiť analýzu**. Vzorový projekt ide cez skutočný Docker a PostgreSQL. `CLOUD_RUNNER_FIXTURE_QUICK=0` použije aj pre syntetický projekt normálne trvanie merania.

Pre školské odkazy z localhostu nastav `CLOUD_FIXTURE_ONLY=0`, `CLOUD_LOCAL_LOOPBACK=1`, `CLOUD_GIT_HOST` a `CLOUD_GIT_GROUP` a ponechaj web aj API naviazané na loopback. Voliteľné `CLOUD_LOCAL_GIT_HELPER=1` načíta prihlásenie ku školskému GitLabu z lokálneho správcu prihlasovacích údajov. Reálne študentské projekty stále vyžadujú izolovaný rootless Docker runner, ktorý komunikuje cez HTTPS. Na lokálny test môže bežať v samostatnej Linux VM bez zdieľaných adresárov hostiteľa.

Detail behu zobrazuje stav radu, fázu, uplynutý čas a orientačný priebeh podľa krokov protokolu. Po začiatku časovaného kroku ukáže odhad konca fázy. Celkový odhad používa aspoň tri úspešne dokončené behy toho istého projektu s rovnakým profilom a protokolom. Pri predčasnom ukončení ostane v detaile posledná dosiahnutá fáza a dôvod ukončenia.

Denník ukladá časovú os a overené diagnostické údaje z Docker buildu, služieb a k6. Učiteľ môže technické výňatky rozbaliť v detaile. Technické výňatky sa odstraňujú po 30 dňoch. Časová os a karty výsledkov ostávajú dostupné aj po obnove zo zálohy.

## KPI FEI TUKE SSO a ročník PSI

Portál v režime SSO zobrazuje cvičebné skupiny z `psi-labs/2026`. Reporter, Developer, Maintainer a Owner na úrovni cvičebnej skupiny môžu prezerať jej projekty a spúšťať analýzy. Študentský profil sa priradí podľa jediného aktívneho priameho člena s rolou Maintainer na projekte `Artifacts`. Študent má prístup k vlastným hotovým kartám a metrikám. Učiteľ má aj denník a priebeh. Po odobratí členstva sa prístup zmení pri ďalšom overení v GitLabe.

1. Na školskom GitLabe otvor **Avatar → Edit profile → Access → Applications → Add new application**. Použi názov `MAiS dynamická analýza – lokálne`, zapni **Confidential** a vyber `read_api` a `read_repository`. Zaregistruj presný callback `http://localhost:3000/api/auth/gitlab/callback`. Owner môže aplikáciu vytvoriť aj cez nastavenia skupiny. [GitLab OAuth aplikácie](https://docs.gitlab.com/integration/oauth_provider/)
2. Priprav súkromný env súbor mimo Gitu s právami `0600`. Pridaj premenné nižšie k databáze, úložisku, `CLOUD_ADAPTER_KEY` a `CLOUD_RUNNER_TOKEN` z lokálneho nastavenia. Súbor načítaj v prostredí FastAPI aj služby prípravy. V režime SSO sa na klonovanie používa krátkodobý prístup účtu, ktorý spustil beh.

| Premenná | Lokálna hodnota |
| --- | --- |
| `CLOUD_ORIGIN` | `http://localhost:3000` |
| `CLOUD_LOCAL_LOOPBACK`, `CLOUD_FIXTURE_ONLY` | `1`, `0` |
| `CLOUD_GIT_HOST`, `CLOUD_GIT_GROUP` | `git.kpi.fei.tuke.sk`, `psi-labs/2026` |
| `CLOUD_GITLAB_CLIENT_ID`, `CLOUD_GITLAB_CLIENT_SECRET` | Application ID a Secret z tej istej registrácie |
| `CLOUD_GITLAB_TOKEN_KEY` | Samostatný Fernet kľúč pre zašifrované OAuth relácie |

Vygeneruj `CLOUD_GITLAB_TOKEN_KEY` pomocou tohto príkazu a ulož výstup do súkromného env súboru.

```bash
.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

3. Načítaj env, vykonaj migráciu a spusti portál a službu prípravy podľa lokálneho postupu vyššie. K príkazu pre Uvicorn pridaj `--no-access-log`, aby sa OAuth autorizačný kód z callbacku nezapisoval do prístupového logu. Portál otváraj cez [localhost:3000](http://localhost:3000/), aby `origin` aj callback zodpovedali registrácii.
4. Prihlás sa cez **KPI FEI TUKE SSO**. Otvor cvičebnú skupinu a projekt `Artifacts`. Portál načíta aktuálny commit na `main`. Pri prvom spustení v relácii povoľ čítanie repozitára v GitLabe a po návrate potvrď beh. Pri zmene `main` portál načíta nový commit na potvrdenie. Po príprave zdroja môže beh pokračovať aj po odhlásení.

GitLab ID sa k staršej histórii pripne po overení cesty aj commitu. Ak portál zobrazí stav preverenia, správca má porovnať uložený projekt s aktuálnym projektom GitLabu pred pripojením histórie. Pri cloudovom nasadení zaregistruj samostatnú OAuth aplikáciu s presnou HTTPS adresou portálu a vynechaj callback z prístupových logov proxy aj API.

## Výsledky cvičebnej skupiny

**Exportovať výsledky** stiahne cez `GET /api/course/groups/{group_id}/results.csv` CSV v UTF-8 s čiarkou ako oddeľovačom. Prístup má len učiteľ danej skupiny. Súhrn aj export zahŕňajú celú skupinu bez ohľadu na vyhľadávanie. Za zmerané sa počítajú výsledky `completed` a automatické merania s výsledkom `prepared`.

Jeden riadok zodpovedá jednému projektu Artifacts. Na spájanie použi `gitlab_id`, keďže `student_name` sa môže opakovať. Pri každom stiahnutí API načíta poslednú dokončenú kartu každého projektu. Počas nového behu zostáva v riadku predošlá karta a samostatné polia `activity_*` opisujú novšiu aktivitu. Bez karty zostanú výsledkové polia prázdne.

Za identifikačnými stĺpcami nasleduje zjednotenie polí uložených kariet. Indexy začínajú od nuly, napríklad `trials[0].phases[0].latency_p95_ms`. Pri spracovaní podľa názvov stĺpcov kontroluj aj označenie fázy a rolu služby, ich poradie sa môže líšiť. Textom začínajúcim po odstránení úvodných medzier znakmi `=`, `+`, `-` alebo `@` export pridáva úvodný apostrof pre bezpečné otvorenie v tabuľkovom editore.

Pri neúspešnej automatickej príprave zostáva dôvod v detaile, v bubline stavu aj v CSV stĺpci `preparation_issue` po vypršaní zdrojového balíka. Stav `expired` vyjadruje životnosť balíka, neposudzuje spustiteľnosť aplikácie.

## Reprodukcia štartu v izolácii

- Ak vedľa hlavného súboru leží samostatný variant `.local` s vlastným zostavením backendu, databázou a obrazom alebo zostavením pre každú službu, automatická príprava uprednostní tento variant. Doplnok s portmi pripojí iba pri presnej dvojici súborov v `COMPOSE_FILE` v lokálnom príklade. Ak starší súbor `.yml` zostavuje z adresára backendu, ale jeho Dockerfile kopíruje z `backend/…`, príprava vie vybrať súrodenecký `.yaml` s rovnakým Dockerfile a koreňovým kontextom.
- Profil uvedený v `.env.example` musí zodpovedať jednej rovnomennej službe. Ak v predvolenom výbere chýba backend, príprava skúsi aj profily `backend` a `local-demo`. Zástupné znaky nie sú povolené. Názov projektu určuje runner cez `-p`. Podporuje aj lokálne `configs.content`, nie externé konfigurácie.
- Služba bez vlastného zostavenia môže použiť obraz inej služby z toho istého projektu. Runner jej priradí izolovaný názov obrazu jediného producenta a zakáže stiahnutie. Pri jednorazovej inicializácii čaká na úspešné ukončenie procesu. Po ukončení už nečaká na zdedený HTTP healthcheck.
- Pri zapisovateľnom pripojení adresára `data` do `/data`, ktorý obsahuje výlučne bežné databázové súbory s hlavičkou SQLite, runner povolí zápis aj neprivilegovanému používateľovi kontajnera. Úprava platí len v súkromnej pracovnej kópii. Zoznam služieb je v `infrastructure-policy.json` pod `sqlite_data_permissions`. Pri interpretácii rozlišuj štart v tejto konfigurácii od štartu bez úprav na inom hostiteľovi.

- Ak v čistej kópii chýba zapisovateľný lokálny adresár bez prípony a jeho nadradený adresár existuje, runner použije dočasný Docker volume. Pripojenia rovnakej cesty ho zdieľajú. Pri ukončení behu ho runner odstráni. Vlastníctvo a počiatočný obsah tak môže prevziať z obrazu. Výsledok overuje túto izolovanú konfiguráciu. Cesty mimo pracovnej kópie a chýbajúce zdroje iba na čítanie zostávajú nepodporované.
- Ak bind mount prekryje spúšťací skript z obrazu, rozhodujú oprávnenia verzie z Gitu. Pri chybe spustenia porovnaj `git ls-files -s` s príkazmi `ENTRYPOINT` a `CMD`. Runner nemení práva odovzdaných skriptov.
- Pri podporovanom Maven Wrapperi dostane Java proxy aj pri sťahovaní samotného Mavenu cez dočasne pripojené nastavenia. Pri obraze, ktorý vo finálnej fáze používa alebo dedí `RUN corepack enable`, runner stiahne presnú verziu pnpm z poľa `packageManager` už pri zostavení. Spustí kontrolu verzie vrátane platformovej binárky. Ak takýto projekt používa pri zostavení aj `prisma generate` alebo `db:generate`, runner vo finálnej fáze overí verziu nainštalovaného Prisma CLI, aby stiahlo engine pre správne OpenSSL. Služby potom bežia v internej sieti.

## Nasadenie na TUKE Cloud

Spoločné predpoklady sú prístup cez sieť TUKE alebo VPN, SSH so správou oboch VM, DNS názov portálu a release analyzátora obsahujúci semestrálny runner, balík `cloud`, `portal`, `deploy/cloud`, príklad adaptéra a syntetický projekt. Release bude na oboch VM v `/opt/mais-analysis`. Vyplň zástupné hodnoty v konfiguráciách podľa údajov VM. [TUKE Cloud](https://cloud.tuke.sk/en/) · [SSH a životnosť VM](https://wiki.cloud.tuke.sk/en/cloud-portal/faq/)

Pri aktualizácii nechaj dobehnúť rad a zastav runner. Nasaď a spusti portál s API, ktoré vytvorí nové tabuľky pre priebeh a denník, potom spusti runner z rovnakej verzie. Pri dočasnom návrate k terminálovému režimu nechaj tiež vyprázdniť rad a zastav službu `mais-runner` pred spustením `mais-analyza`.

### VM s portálom

1. Priprav systémový účet `mais-portal`, Git, Python s virtuálnym prostredím, PostgreSQL, Nginx a Node.js v `/usr/bin/node`. V PostgreSQL vytvor login rolu `mais-portal` a databázu `mais` s touto rolou ako vlastníkom. Vzor konfigurácie používa lokálny Unix socket a overenie podľa systémového používateľa.
2. V `/opt/mais-analysis` nainštaluj `.[cloud-portal]` do `.venv`. Zostav frontend cez `npm --prefix portal ci` a `npm --prefix portal run build`. Priprav `/etc/mais-cloud/portal.env` podľa vzoru a nastav práva `0600`. Hash vlož do jednoduchých úvodzoviek, aby znaky dolára ostali doslovné. Pilot začni s `CLOUD_FIXTURE_ONLY=1`.
3. Založ súbor `/etc/mais-cloud/git-token` s právami `0600`. Pri vzorovom behu aj pri KPI FEI TUKE SSO ho nechaj prázdny. Po vzorovom overení zaregistruj produkčnú OAuth aplikáciu s callbackom `https://PORTAL_FQDN/api/auth/gitlab/callback`. Podľa postupu pre SSO vyplň tri premenné `CLOUD_GITLAB_*`, nastav `CLOUD_GIT_HOST=git.kpi.fei.tuke.sk`, `CLOUD_GIT_GROUP=psi-labs/2026` a prepni `CLOUD_FIXTURE_ONLY=0`. Reštartuj služby `mais-api` a `mais-preparer`. Klonovanie použije súhlas prihláseného učiteľa. Skupinový deploy token s `read_repository` je určený pre režim s heslom a GitLab odkazom. [GitLab deploy tokeny](https://docs.gitlab.com/user/project/deploy_tokens/)
4. Vydaj certifikát pre portál cez TUKE DNS-01, nastav jeho obnovu a Nginx podľa pripraveného vzoru. V konfigurácii nahraď `PORTAL_FQDN` a `RUNNER_IP`. Port 443 je pre TUKE sieť, VPN a runner. Porty 3300 a 8300 sú na loopbacku a PostgreSQL používa lokálny socket. Pred zapnutím konfigurácie spusti `nginx -t`. [TUKE TLS certifikáty](https://wiki.cloud.tuke.sk/en/cloud-portal/vm-ssl-request/)
5. Nainštaluj `mais-api.service`, `mais-preparer.service` a `mais-web.service` do `/etc/systemd/system/`. Načítaj jednotky cez `systemctl daemon-reload` a zapni ich cez `systemctl enable --now mais-api mais-preparer mais-web`. API si pri štarte vytvorí počiatočnú schému.

### VM s runnerom

1. Priprav vyhradeného používateľa `mais-runner` s domácim adresárom a podporou podriadených UID/GID. Nainštaluj Git, Python, Docker Engine, Compose v2 a rootless nástroje. Nastav používateľskú službu Dockeru podľa dokumentácie a zapni lingering. Over `docker info` cez rootless socket a dostupnosť CPU, memory a pids kontrolérov v cgroup v2. [Docker na Ubuntu](https://docs.docker.com/engine/install/ubuntu/) · [Rootless Docker a cgroups](https://docs.docker.com/engine/security/rootless/tips/)
2. Pre reálne buildy nakonfiguruj Squid podľa vzoru a povoľ zoznam konkrétnych domén schválených pre pilot v `/etc/mais-cloud/build-domains`. Pribúdajúce registre alebo repozitáre balíčkov dopĺňaj podľa potrieb konkrétneho projektu. Nahraď `RUNNER_IP` IP adresou rozhrania runnera a `TUKE_CIDR` chráneným rozsahom podľa správcu siete. Port 3128 povoľ len procesu na VM s runnerom. Pred zapnutím spusti `squid -k parse`.

   Vzor povoľuje Quay a jeho CDN pre obrazy Keycloaku, `repo.maven.apache.org` pre Maven Central, `cdn.alpinelinux.org` a `dl-cdn.alpinelinux.org` pre Alpine APK, `binaries.prisma.sh` pre engine a kontrolné súčty Prisma a `fonts.googleapis.com` s `fonts.gstatic.com` pre fonty sťahované pri zostavení Next.js. Pri zostavení runner zapne podporu proxy pre Corepack cez build argument `NODE_USE_ENV_PROXY`. Pri podporovaných príkazoch `mvn` a `./mvnw` pripojí nastavenie proxy k danému kroku zostavenia. Príkazy s vlastným `--global-settings` si ponechajú svoju konfiguráciu. [Corepack](https://github.com/nodejs/corepack#environment-variables) · [Konfigurácia Maven proxy](https://maven.apache.org/guides/mini/guide-proxies.html) · [Prisma engines](https://www.prisma.io/docs/orm/v6/more/internals/engines) · [Next.js Font](https://nextjs.org/docs/app/api-reference/components/font)
   Presné domény pre Go, NuGet, .NET, obrazy uv, Composer a Debian Snapshot sú v `deploy/cloud/build-domains.example`. Pri zmene porovnaj zoznam s nasadeným súborom, over `squid -k parse` a načítaj zmeny cez `squid -k reconfigure`. Pri zmene regiónu registra MCR prever konkrétny cieľ presmerovania v logu Squidu. Runtime sieť zostáva interná. Pri `npm install --prefix` v oficiálnom obraze Node môže node-gyp použiť hlavičky z `/usr/local` bez sťahovania z GitHubu.

   Pri zostavení cez `./gradlew` alebo `sh ./gradlew` v Eclipse Temurin JDK a pri spustení Gradlu v oficiálnom obraze Gradle JDK dostane Java proxy iba v krokoch zostavenia. Pre Gradle Plugin Portal povoľ na proxy `plugins.gradle.org` a `plugins-artifacts.gradle.org`. Oficiálny archív distribúcie vlož po overení SHA-256 podľa výrobcu do adresára `/opt/mais-gradle` pod pôvodným názvom (napr. `gradle-9.0.0-bin.zip`). Adresár spravuje root, runner má len právo čítať. Patria sem výhradne verejné distribúcie, lebo Docker ich sprístupní ako kontext zostavenia. Pri zhode verzie a variantu sa v dočasnej kópii `gradle/wrapper/gradle-wrapper.properties` zmení iba oficiálna URL na lokálnu cestu. Kontrolný súčet projektu zostáva zachovaný. Bez zhody platí pôvodná URL a sieťová politika proxy.
   Pri `turbo run build` dostanú úlohy v striktnej konfigurácii premenné proxy cez `globalPassThroughEnv` v pracovnej kópii `turbo.json`. Platí to počas zostavenia. [Turborepo konfigurácia](https://turborepo.dev/docs/reference/configuration#globalpassthroughenv)

3. Vlož `runner-docker.conf` ako drop-in do `~mais-runner/.config/systemd/user/docker.service.d/`. Na systémovej úrovni vlož `runner-user-slice.conf` do `/etc/systemd/system/user-RUNNER_UID.slice.d/`. Súbor `runner-daemon.json` ulož ako `~mais-runner/.config/docker/daemon.json`. Vyhradí rozsahy pre internú komunikáciu Dockeru. Systémová slice povoľuje adresu lokálneho proxy, loopback a vyhradené rozsahy. Ulož `runner-proxy.nft` s doplneným UID do `/etc/nftables.d/mais-runner.nft` a pridaj `include "/etc/nftables.d/mais-runner.nft"` do `/etc/nftables.conf`, ak ho už nepokrýva existujúci include. Skontroluj konfiguráciu cez `nft -c -f /etc/nftables.conf`, zapni štart `nftables.service` pri boote a pred štartom Squidu načítaj pravidlá cez `nft -f /etc/nftables.d/mais-runner.nft`. Chránia port proxy a blokujú pokusy runnera smerovať do Docker rozsahov cez fyzické rozhranie. Izolovaný runner sa spustí iba vtedy, keď je tabuľka `inet mais_runner_proxy` načítaná. Pre existujúcu 8 CPU a 16 GB VM má súhrnný limit 7 CPU a 13 GiB. Python runner ako systémová služba používa samostatnú slice a komunikuje s portálom priamo cez HTTPS. Načítaj systémové aj používateľské jednotky a reštartuj rootless Docker. Pred aktiváciou reálnych zadaní over, že build cez proxy stiahne schválený obraz, neschválený cieľ proxy odmietne a izolovaná runtime sieť dosiahne len služby konkrétneho Compose projektu.
4. Nainštaluj `.[cloud-runner]` do `/opt/mais-analysis/.venv`, priprav `/etc/mais-cloud/runner.env` a `/etc/mais-cloud/runner-token` s právami `0600`. Vyplň skutočný UID, DNS portálu a identifikátor release. Nastav `CLOUD_RUNNER_ISOLATED=1` až po overení egressu, rootless režimu a limitov. `PSI_CLOUD_BUILD_PROXY` dostane lokálnu HTTP adresu bez prihlasovacích údajov.
5. Nainštaluj a zapni `mais-runner.service`. V dashboarde skontroluj dostupnosť runnera. Spusti funkčné aj plné overenie syntetického projektu cez web. Pred prepnutím na skutočné odovzdania nastav `CLOUD_FIXTURE_ONLY=0` na portáli a over prístup cez GitLab. Na pilot vyber 3 až 5 projektov s rôznou Compose konfiguráciou a zaznamenaj čas prípravy adaptéra, zostavenia a merania.

Pre demonštráciu na jednej VM použi `CLOUD_FIXTURE_ONLY=1` a `CLOUD_RUNNER_ISOLATED=0`. Portál, príprava a runner môžu bežať vedľa seba. HTTPS adresu a IP v pravidle Nginx nastav podľa adresy, z ktorej tá VM dosahuje vlastný portál.

## Prevádzka a zálohy

Na portáli skontroluj `GET /api/health`, v dashboarde dostupnosť runnera, voľnú kapacitu a čas najstaršej čakajúcej úlohy. Príslušné služby majú logy v `journalctl -u`. Po prerušení runner pri ďalšom štarte uprace kontajnery, volumes, siete a dočasné pracovné priečinky patriace jeho behom. Docker build cache je na vyhradenej VM. Jej veľkosť skontroluj cez `docker system df` a rieš počas odstávky runnera. Pred obhajobou skontroluj platnosť prenájmu VM. [Predĺženie TUKE VM](https://wiki.cloud.tuke.sk/en/cloud-portal/vm-renewal/)

Na schválené zálohovacie úložisko pripojené ako samostatný mount nastav `CLOUD_BACKUP_DIR` v `/etc/mais-cloud/backup.env`. Používateľ `mais-portal` potrebuje do cieľa zapisovať. Zapni `mais-backup.timer`, vykonaj prvú zálohu a over ju obnovením do samostatnej databázy.

```bash
sudo systemctl start mais-backup.service
sudo -u postgres createdb -O mais-portal mais_restore_check
sudo -u mais-portal pg_restore --exit-on-error --no-owner --no-acl -d mais_restore_check /mnt/mais-backup/mais-DATUM.dump
sudo -u mais-portal psql -d mais_restore_check -c 'SELECT profile, state, outcome FROM cloud_runs ORDER BY created_at; SELECT count(*) FROM cloud_run_events; SELECT count(*) FROM cloud_run_diagnostics;'
```

Pre obnovu portálu potrebuješ okrem databázy aj pôvodný `CLOUD_ADAPTER_KEY` zo schváleného úložiska tajomstiev. Pracovné Git balíky sú dočasné. Po obnove na inej VM učiteľ pripraví novú úlohu pre nedokončené behy. Skontroluj prístup a životnosť oboch VM nezávisle.

## Regresné overenie

```bash
CLOUD_TEST_DATABASE_URL=postgresql+psycopg://127.0.0.1:5432/mais_test \
  .venv/bin/python -m unittest tests.test_cloud_portal
npm --prefix portal run build
```

Testovací databázový účet potrebuje právo vytvoriť dočasnú schému. Regresné testy pokrývajú pripnutie commitu, odmietnutie cudzej URL, nedostupný súkromný projekt, validáciu adaptéra, históriu, expiráciu runnera a opakovaný zápis výsledku. Overenie merania na VM vykonaj aj pre reálny rootless Docker a jej sieťovú politiku.
