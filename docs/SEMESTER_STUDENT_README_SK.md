# Podklady na dynamickú analýzu projektu

## Už oznámené podmienky

- Projekt sa musí dať spustiť z čistého klonu na počítači iba s Dockerom,
  bez lokálne pripravenej databázy a súborov mimo repozitára.
- Pri prvom spustení sa bez ručného zásahu v kontajneroch pripraví databázová
  schéma a testovacie dáta.
- `.env.example` musí obsahovať funkčnú lokálnu konfiguráciu bez súkromných
  kľúčov alebo cloudových účtov. Lokálne služby majú byť súčasťou Compose.
- Backend poskytuje readiness endpoint, napríklad `/health/ready`, ktorý
  potvrdí pripravenosť aplikácie vrátane pripojenia k databáze.

## Odporúčaný doplnok README

Nasledujúci opis pomáha hodnotiteľovi pripraviť testovací adaptér. Ide o nový
odporúčaný doplnok dokumentácie; jeho absencia sama osebe nie je spätne
zavedeným hodnotiacim kritériom. Netreba meniť API cesty ani technológie.

Do README doplňte:

1. Presný postup od klonu po spustenie: adresár, Compose súbor(y), kopírovanie
   príkladov konfigurácie a príkaz, napríklad `docker compose up --build`.
2. Názvy backendovej, databázovej a prípadnej inicializačnej služby a interný
   backendový port. Ak používate zabudovanú DB, uveďte ju.
3. Cestu readiness endpointu a príklad odpovede pri dostupnej/nedostupnej DB.
   Pri nepripravenosti odporúčame HTTP 503. Uveďte, ak kontrola DB má oneskorenie.
4. Aspoň jeden syntetický testovací účet príslušnej roly; ak máte viac, uveďte
   všetky určené na testovanie. Nepoužívajte osobné ani produkčné účty.
5. Prihlasovací endpoint, metódu, príklad JSON požiadavky a spôsob autentifikácie
   ďalšej požiadavky: bearer token alebo názvy session cookies.
6. Jeden spoločný čítací scenár AIS: prednostne katalóg predmetov, ak patrí do
   povinného zadania. Uveďte endpoint, rolu účtu, status, formát odpovede a presný
   počet testovacích záznamov pri čistom štarte. Pridajte niekoľko referenčných
   hodnôt, podľa ktorých sa dá overiť obsah.
7. Prípadné rate limity: na ktoré cesty platia, počet požiadaviek a časové okno,
   spôsob rozlišovania klientov a očakávanú reakciu po prekročení limitu.

Nevyžadujeme nový manifest, jednotnú databázovú schému ani vlastný testovací
endpoint pre katalóg. Testy sa napoja na existujúce API. Celkový počet účtov
a predmetov sa uvedie vo výsledku; rozdielne objemy dát nemožno automaticky
považovať za rovnocenný výkonový scenár.

Nástroj overí čistý štart, funkčný obsah dát a správanie pri definovanej záťaži.
HTTP 429, spotreba pamäte alebo samotná prítomnosť rate limitingu automaticky
neurčujú známku. Prípadné číselné hranice sa musia najprv overiť a dohodnúť.
