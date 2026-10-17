# Draft podkapitoly: Spracovanie a analýza experimentálnych dát z PSI

Tento dokument je pracovný podklad pre písanie novej časti diplomovej práce. Nadväzuje na aktuálny stav práce, kde je už pripravený úvod a analytická časť založená na literatúre o veľkých jazykových modeloch, zmene workflowu, dôvere v AI, kvalite výstupov a debuggingu pri AI-asistovanom alebo AI-dominovanom vývoji softvéru.

Navrhovaná nová časť môže byť zaradená za existujúcu analytickú časť alebo ako začiatok metodickej/praktickej kapitoly. Jej cieľom nie je zatiaľ priniesť finálne interpretačné závery, ale opísať, aké dáta boli dostupné, ako boli spracované a aké analytické vrstvy boli vytvorené pre ďalšie vyhodnocovanie experimentu PSI.

## Kontext experimentálnych dát

V rámci experimentu v predmete Pokročilé softvérové inžinierstvo boli študenti zapojení do semestrálneho vývoja softvérového systému s podporou generatívnej AI. Skúmaný prípad je metodicky zaujímavý najmä tým, že nejde iba o bežné použitie AI ako doplnkového pomocníka, ale o situáciu, kde sa veľké jazykové modely stávajú výraznou súčasťou samotného vývojového procesu. Dostupné dáta preto nemožno chápať iba ako výsledné odovzdané projekty. Dôležité sú aj procesné stopy, teda týždenné reflexie, komunikácia s AI nástrojmi, repozitárové artefakty, self-report údaje a peer hodnotenia.

Analýza bola pripravená ako reprodukovateľný Python pipeline, nie ako jednorazové manuálne spracovanie. Cieľom bolo vytvoriť podklad, ktorý umožňuje systematicky porovnať viacero typov dôkazov:

- čo študenti deklarujú v týždenných summary,
- čo je viditeľné v ich komunikácii s GenAI nástrojmi,
- čo naznačuje výsledná štruktúra projektov a git história,
- ako študenti hodnotia vlastnú prácu v self-report CSV,
- ako výsledné projekty hodnotia peer hodnotitelia.

Takýto prístup zodpovedá mixed-method logike: komunikačné logy predstavujú procesné dáta, týždenné summary subjektívnu reflexiu, repozitáre implementačný dôkaz a CSV súbory štruktúrovaný kontext hodnotenia. Zámerom nie je nahradiť kvalitatívnu interpretáciu automatickými labelmi, ale vytvoriť opakovateľnú dátovú vrstvu, na ktorej sa dá interpretácia stavať transparentnejšie.

## Rozsah spracovania

Pipeline aktuálne analyzuje celú objavenú anonymizovanú kohortu. Študentské priečinky sa objavujú automaticky podľa anonymizovaného päťpísmenového identifikátora. V poslednom behu bolo spracovaných 159 študentských priečinkov.

Dostupné zdroje dát:

- `anonymized_repos/<student_id>/genai/` obsahujúce týždenné summary, komunikačné logy a doplnkové súbory,
- `anonymized_repos/<student_id>/artifacts/` obsahujúce výsledné projektové artefakty,
- `GenAI SE Data Anonymized.csv` so self-report údajmi,
- `GenAI in SE Data Testing.csv` s peer evaluation údajmi,
- git história v projektových artefaktoch, pokiaľ bola dostupná.

Výstupy sú generované dvojjazyčne do:

- `outputs/en/`,
- `outputs/sk/`.

Dôležitou praktickou požiadavkou bolo, aby výstupy zostali anonymizované a aby sa do exportovaných tabuliek nedostávali surové texty promptov. Preto tabuľky s komunikáciou obsahujú analytické metadáta, kategórie, odhady a počty slov, nie plné promptové úryvky.

## Normalizácia dátovej štruktúry

Prvým krokom bolo vytvoriť manifest dostupných súborov. Štruktúra študentských priečinkov nebola úplne jednotná. Vo väčšine prípadov sa týždenné dáta nachádzali v priečinkoch `genai/01` až `genai/12`, ale názvy súborov sa líšili. Niektoré týždne obsahovali `summary.md` a `communication.txt`, iné napríklad `communication.md`, viacero komunikačných súborov, review texty, Figma exporty, súbory s chybami, učiteľské poznámky alebo obrázky.

Z tohto dôvodu pipeline nepredpokladá pevný názov súboru. Namiesto toho prechádza súbory rekurzívne a každému priraďuje normalizovanú rolu:

- `summary`,
- `communication`,
- `supplementary`,
- `artifact`,
- `repo-meta`,
- `image`,
- `other`.

Detekcia summary a communication súborov bola rozšírená o neštandardné názvy, slovenské názvy a preklepy. Zároveň sa pravidlá sprísnili tak, aby sa peer review, testing dokumenty, README, prototypy alebo projektové dokumenty neplietli s primárnymi komunikačnými logmi. Tento krok je dôležitý, pretože pri väčšej kohorte by jednoduché pravidlo založené len na názve `summary.md` a `communication.txt` viedlo k strate časti dát alebo k chybnej klasifikácii.

Výsledkom tejto vrstvy sú najmä:

- `dataset_manifest.csv`,
- `student_week_availability.csv`.

V aktuálnom behu manifest obsahuje 24928 riadkov. Z toho bolo identifikovaných 1948 summary súborov, 2036 communication súborov, 1963 doplnkových týždenných súborov, 13579 artifact súborov, 929 repo-meta súborov a 1432 obrázkov.

## Analýza týždenných summary

Týždenné summary boli interpretované ako subjektívne reflexívne výpovede študentov. Pipeline z nich extrahuje najmä:

- skóre kvality summary od 0 do 3,
- spomenuté nástroje a modely,
- spomenuté prínosy,
- spomenuté problémy,
- signály dôvery alebo skepsy,
- zmienky o manuálnych opravách,
- zmienky o problémoch s promptovaním,
- zmienky o verifikácii.

Táto časť analýzy nepovažuje summary za objektívny záznam celého vývojového procesu. Summary sú skôr výpoveďou o tom, čo študent považoval za dôležité spätne opísať. To je metodicky dôležité, pretože medzi deklarovanou reflexiou a skutočným procesom zachyteným v komunikačných logoch môže existovať rozdiel. Práve tento rozdiel je jedným z predmetov neskoršej triangulácie.

Výstupom je `weekly_summary_table.csv`, ktorý v aktuálnom behu obsahuje 1948 riadkov.

## Segmentácia komunikácie do epizód

Najdôležitejšou procesnou vrstvou je segmentácia GenAI komunikácie. Komunikačné súbory boli spracované tak, aby sa z nich vytvorili analytické epizódy. Jedna epizóda predstavuje približne jeden konkrétny problém alebo pracovnú niť, napríklad implementáciu funkcionality, UI úpravu, debugging, autentifikáciu, databázový problém alebo runtime chybu.

Pre každú epizódu pipeline heuristicky určuje:

- typ úlohy,
- štýl promptovania,
- rolu AI,
- odhad počtu iterácií,
- potrebu dodatočného kontextu,
- prítomnosť verifikácie,
- výsledok epizódy,
- prítomnosť loopu,
- typ loopu,
- mieru manuálneho prevzatia.

V aktuálnom behu bolo identifikovaných 5740 komunikačných epizód. Najčastejšie typy úloh boli UI redizajn, implementácia funkcionality, autentifikácia/autorizácia, oprava chýb a databázové alebo schémové problémy. Časť epizód zostala označená ako nejasná, čo je zámerné: pri nejednoznačnom dôkaze pipeline radšej ponecháva neurčité označenie, než aby vytvoril falošnú presnosť.

Najčastejšie štýly promptovania boli:

- balík inštrukcií,
- debug prompt,
- krátky prompt,
- orchestrácia agentov,
- detailný zadávací prompt.

Najčastejšie roly AI boli generovanie kódu, vysvetľovanie, oprava chýb, dizajn/špecifikácia a plánovanie. Z hľadiska verifikácie sa najčastejšie objavovalo spustenie alebo build, vizuálna kontrola, testovacia sada a kontrola repozitára. Zároveň bolo mnoho epizód bez explicitnej verifikácie.

Dôležitým zistením sú aj loop patterns. Pipeline zachytáva najmä opakované repromptovanie, situácie, kde oprava vytvorí novú chybu, reprompt-paste cykly a prípady, kde AI tvrdí, že problém je vyriešený, ale podľa ďalšej komunikácie pretrváva. Tieto vzorce sú metodicky zaujímavé, pretože priamo súvisia s témami dôvery, debuggingu a kontroly nad riešením, ktoré sú rozoberané v analytickej časti práce.

Hlavné výstupy:

- `communication_episodes.csv`,
- `student_communication_profiles.csv`.

## Analýza projektových artefaktov a repozitárov

Samostatnou vrstvou je analýza priečinka `artifacts/`, teda výsledného projektu. Pipeline identifikuje:

- hlavný technologický stack,
- možný frontend/backend split,
- hlavné technológie,
- možné korene repozitára,
- prítomnosť run inštrukcií,
- pravdepodobnú spustiteľnosť,
- statické štruktúrne metriky,
- git metriky, pokiaľ je dostupná história.

Git história bola dostupná v 157 z 159 prípadov. Aktivita v repozitároch bola klasifikovaná ako kontinuálna, zmiešaná, nárazová, minimálna alebo bez gitu. Najviac prípadov bolo označených ako kontinuálne, ale časť mala nárazový alebo zmiešaný charakter.

Výstupy:

- `repo_metrics.csv`,
- `project_stack_summary.csv`.

Tieto výstupy nemožno interpretovať ako priamy dôkaz toho, čo presne vzniklo z konkrétneho promptu. Slúžia skôr na zachytenie technologického a vývojového kontextu: aký typ systému študenti vytvorili, akú štruktúru projekt má, či existuje git história a ako bola aktivita časovo rozložená.

## Git LoC/churn analýza

Ako doplnková vrstva bola implementovaná analýza code churn pomocou `git log --numstat`. Cieľom bolo zistiť, ako sa v čase menil objem pridaného a odstráneného kódu. Táto analýza vytvára týždenný prehľad podľa ISO týždňa commitu a odhadnutého kurzového týždňa.

Výstupom je `weekly_code_churn.csv`, ktorý v aktuálnom behu obsahuje 1029 riadkov. Tabuľka rozlišuje celkové pridané a odstránené riadky, riadky kódu a riadky mimo kódu. Zároveň zachytáva počet commitov, počet zmenených súborov a najčastejšie menené prípony súborov.

Na túto vrstvu nadväzuje `communication_code_link_estimates.csv`. Táto tabuľka sa pokúša časovo priradiť komunikačné epizódy k týždennému code churnu. V aktuálnom behu obsahuje 5740 riadkov, teda jeden riadok pre každú komunikačnú epizódu. Z nich 3781 má nájdenú zhodu s git týždňom a 1959 nemá zodpovedajúci git týždeň.

Toto priradenie treba interpretovať opatrne. Git história sama osebe neumožňuje spoľahlivo povedať, že konkrétny prompt vytvoril konkrétny počet riadkov kódu. Bez explicitného odkazu medzi promptom a commitom je možné hovoriť iba o časovej blízkosti medzi komunikáciou a zmenami v kóde. Preto je táto vrstva označená ako odhad, nie ako kauzálny dôkaz.

## Prepojenie so self-report a peer evaluation dátami

Ďalšou časťou pipeline je spojenie anonymizovaných študentských ID so štruktúrovanými CSV dátami. Self-report CSV bolo napojené podľa stĺpca `Meno`, pričom párovanie je case-insensitive. V aktuálnom behu sa podarilo nájsť self-report zhodu pre 147 zo 159 študentov. Pri 12 prípadoch self-report chýba.

Peer evaluation CSV bolo agregované po hodnotenom študentovi. Väčšina študentov mala dve peer hodnotenia, ale v dátach sa objavili aj prípady s jedným, tromi, štyrmi, piatimi alebo žiadnym peer review. Pipeline z peer hodnotení heuristicky extrahuje opakujúce sa silné stránky, slabiny, bezpečnostné obavy, testovateľnosť a jednoduchý sentiment.

Výstupy:

- `self_report_join.csv`,
- `peer_eval_summary.csv`.

Tieto dáta slúžia na trianguláciu. Umožňujú porovnať, čo študenti deklarujú o vlastnom riešení a používaní AI, s tým, čo vidno v komunikačných logoch, repozitári a peer hodnoteniach.

## Triangulačná logika

Celý pipeline je navrhnutý tak, aby podporoval trianguláciu medzi rôznymi typmi dôkazov. Prípadové profily študentov a cross-case report spájajú:

- týždenné summary,
- komunikačné epizódy,
- komunikačné profily,
- projektový stack a git metriky,
- self-report údaje,
- peer evaluation údaje.

Výstupy:

- `student_case_profiles.md`,
- `cross_case_report.md`.

V cross-case syntéze sa ukázalo, že komunikačné logy často obsahujú viac iterácií, opráv promptov a dopĺňania kontextu, než explicitne zachytávajú týždenné summary. To podporuje metodické rozhodnutie nebrať summary ako jediný zdroj pravdy. Repozitárové artefakty sú užitočné najmä pri určovaní stacku, štruktúry a vývojovej aktivity, ale nie pri silných tvrdeniach o presnom pôvode konkrétnych častí kódu. Peer hodnotenia poskytujú externý pohľad na kvalitu, ale treba ich chápať ako dojmy z obmedzeného testovania, nie ako plnohodnotný audit.

## Metodické obmedzenia

Pri interpretácii výstupov treba brať do úvahy viacero obmedzení:

- Segmentácia komunikácie do epizód je heuristická.
- Označenia typov úloh, rolí AI, loopov a výsledkov nie sú manuálne validované na celej kohorte.
- Summary sú nerovnomerne detailné a majú charakter reflexie, nie objektívneho logu.
- Nie všetky študentské dáta sú kompletné.
- Nie všetky repozitáre obsahujú použiteľnú git históriu.
- Peer evaluation má charakter krátkeho externého hodnotenia, nie hlbokého code review.
- LoC/churn podľa git histórie zachytáva časové zmeny v kóde, ale nie kauzálnu väzbu prompt -> riadky kódu.
- Výstupy zámerne neobsahujú raw prompt úryvky, aby sa minimalizovalo riziko zdieľania citlivých alebo nežiadaných textov.

Tieto obmedzenia však neznamenajú, že analýza je nepoužiteľná. Naopak, práve ich explicitné pomenovanie umožňuje výsledky interpretovať primerane. Pipeline je vhodný na deskriptívnu, komparatívnu a triangulačnú analýzu, nie na jednoduché hodnotenie študentov alebo dokazovanie priamej kauzality medzi promptom a výsledným kódom.

## Možný prechod k ďalšej časti práce

Táto dátová a metodická vrstva vytvára základ pre ďalšiu interpretáciu experimentu PSI. V nadväzujúcej časti je možné analyzovať najmä:

- aké typy úloh študenti najčastejšie delegovali na AI,
- aké prompting styles sa ukázali ako dominantné,
- kde sa objavovali opakované slučky a debuggingová závislosť,
- ako často bola prítomná explicitná verifikácia,
- ako sa líšia týždenné summary od komunikačných logov,
- ako sa self-report zhoduje alebo nezhoduje s procesnými dátami,
- či peer hodnotenia potvrdzujú alebo spochybňujú obraz vytvorený z logov a repozitárov,
- do akej miery git aktivita podporuje obraz kontinuálneho alebo nárazového vývoja.

Navrhovaná formulácia pre diplomovku môže byť:

> Pre účely vyhodnotenia experimentu bol preto vytvorený reprodukovateľný analytický pipeline, ktorý z dostupných anonymizovaných dát vytvára viacero vzájomne prepojiteľných vrstiev. Základom nie je izolované hodnotenie výsledných projektov, ale triangulácia medzi procesnými logmi, reflexívnymi summary, repozitárovými artefaktmi, self-report údajmi a peer hodnotením. Takýto prístup umožňuje skúmať AI-dominovaný vývoj softvéru nielen ako otázku výslednej funkcionality, ale aj ako proces iteratívnej spolupráce s generatívnym modelom, v ktorom sa prejavujú zmeny workflowu, dôvery, verifikácie a kontroly nad výsledným riešením.

