---
name: Portál MAiS
description: Svetlé pracovné rozhranie pre dynamickú analýzu projektov.
colors:
  primary: "#17684f"
  primary-foreground: "#ffffff"
  ring: "#2e866d"
  background: "#f7f9f7"
  foreground: "#192922"
  card: "#ffffff"
  muted: "#edf2ee"
  muted-foreground: "#51645a"
  secondary: "#e8efea"
  secondary-foreground: "#284438"
  accent: "#e5efe9"
  accent-foreground: "#214638"
  border: "#dce5df"
  input: "#cbd9d1"
  sidebar: "#edf2ee"
  sidebar-foreground: "#23392e"
  sidebar-accent: "#dceae2"
  sidebar-accent-foreground: "#173c2c"
  sidebar-border: "#d9e3dc"
  destructive: "#a52e42"
  positive-surface: "#e4f2e9"
  positive-ink: "#1c6346"
  pending-surface: "#e4efee"
  pending-ink: "#245c58"
  warning-surface: "#fdf2d9"
  warning-ink: "#775112"
  danger-surface: "#fbe8eb"
  danger-ink: "#9c2a3d"
typography:
  headline:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "2.125rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.035em"
  headline-compact:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "1.875rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.035em"
  title:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1
  body:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: "1.25rem"
  control:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: "1.25rem"
  label:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: "1rem"
  metric:
    fontFamily: '"Geist Variable", Arial, sans-serif'
    fontSize: "1.25rem"
    fontWeight: 600
    letterSpacing: "-0.025em"
    fontFeature: '"tnum"'
  commit:
    fontFamily: '"Geist Mono Variable", monospace'
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: "1rem"
    fontFeature: '"tnum"'
rounded:
  sm: "6px"
  md: "8px"
  lg: "12px"
  xl: "14px"
spacing:
  step: "0.25rem"
  panel-compact: "1rem"
  panel-wide: "1.25rem"
  section-gap: "1.5rem"
  page-wide: "2.5rem"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "2.25rem"
    padding: "0.5rem 1rem"
  button-outline:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "2.25rem"
    padding: "0.5rem 1rem"
  button-secondary:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.secondary-foreground}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "2.25rem"
    padding: "0.5rem 1rem"
  button-ghost:
    textColor: "{colors.foreground}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "2rem"
    width: "2rem"
  button-destructive:
    backgroundColor: "{colors.destructive}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "2.25rem"
    padding: "0.5rem 1rem"
  button-link:
    textColor: "{colors.primary}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "2.25rem"
    padding: "0.5rem 1rem"
  search-field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    height: "2.25rem"
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.xl}"
  status-badge-positive:
    backgroundColor: "{colors.positive-surface}"
    textColor: "{colors.positive-ink}"
    typography: "{typography.label}"
    padding: "0.125rem 0.5rem"
  sidebar:
    backgroundColor: "{colors.sidebar}"
    textColor: "{colors.sidebar-foreground}"
    width: "15.5rem"
  sidebar-item-active:
    backgroundColor: "{colors.sidebar-accent}"
    textColor: "{colors.sidebar-accent-foreground}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    height: "3rem"
    padding: "0.5rem"
---

# Design System — Portál MAiS

## Overview

**Prehľad učiteľa**

Svetlé rozhranie portálu MAiS je pracovná plocha v režime Operate. Učiteľ začína v cvičebných skupinách PSI, vyberie študenta a pokračuje k projektu a výsledkom. Poradie obsahu sleduje tento postup.

Základ tvoria známe komponenty shadcn/ui New York s Radix UI a ikonami Lucide. Rozhranie používa slovenské označenia vrátane názvu „Dynamická analýza“ pri značke MAiS.

- Biele panely, svetlá šalviová navigácia a tmavý zelený text.
- Jedna hlavná akcia pri projekte, súvislé zoznamy a prehľadné tabuľky.
- Kompaktné stavové odznaky s bodkou a textom.

## Colors

### Primary

Sýta zelená `primary` nesie značku a hlavnú akciu, napríklad „Spustiť analýzu“. Odtieň `ring` označuje zameranie klávesnicou.

### Neutral

Svetlé šalviové `background` a `sidebar` oddeľujú obsah od navigácie. Biela `card` patrí aj hornej lište a vyhľadávaniu. Tmavá zelená `foreground` nesie názvy a údaje, `muted-foreground` patrí popisom, počtom a pomocným údajom. Jemné `border` delí panely a riadky. Výraznejšie `input` označuje obrys vstupu. Odtiene `secondary` a `accent` slúžia na druhotné prvky a odozvu pri prejdení kurzorom. Aktuálna položka navigácie má vlastný pár `sidebar-accent` a `sidebar-accent-foreground`.

### Stavy

Zelený pár `positive` označuje úspešný výsledok, modrozelený `pending` prebiehajúcu analýzu, jantárový `warning` obmedzenie a ružovočervený `danger` zlyhanie. Nespustená analýza a čakanie v rade používajú neutrálny pár `muted` a `muted-foreground`. Každý stav pomenúva aj text.

## Typography

Geist tvorí celé rozhranie. Názov stránky má polotučnú váhu a tesnejšie rozostupy písmen. Od šírky 768 px sa zväčší z 30 na 34 px. Nadpis panelu má 16 px, bežné údaje 14 px a drobné označenia 12 px. Kód a odtlačky commitov používa Geist Mono. Časy, počty a namerané hodnoty používajú číslice rovnakej šírky.

## Layout

Pracovná plocha má hornú lištu vysokú 3,5 rem. Obsah je centrovaný a široký najviac 75 rem. Panely majú odstup 1,5 rem. Na úzkej obrazovke je na bokoch odsadenie 1 rem. Od 640 px sa používa 1,75 rem a od 1024 px 2,5 rem. Hlavičky zoznamov a panelov zvyčajne prechádzajú zo 16 na 20 px bočného odsadenia pri 640 px.

Vyhľadávanie skupín a študentov je na úzkej obrazovke pod nadpisom a vypĺňa šírku. Od 640 px je vedľa nadpisu a má šírku 16 rem. V zozname študentov sa pod týmto bodom skrýva stĺpec Projekt. Kritériá výsledku majú pod 768 px podobu zvislého zoznamu a od 768 px podobu tabuľky. Prehľad metrík má dva stĺpce, od 1024 px štyri. Podrobné merania v rozbalených pokusoch sa dajú posúvať vodorovne vnútri tabuľky.

## Elevation & Depth

Pracovné panely a navigáciu v základnej polohe oddeľujú tóny plôch a tenké okraje. Jemný tieň má napríklad obrysové tlačidlo. Výraznejší tieň oddeľuje ponuku účtu a mobilný Sheet od obsahu. Otvorený Sheet stlmí pozadie priesvitnou čiernou vrstvou s krytím 50 %. Pri zapnutej predvoľbe obmedzeného pohybu portál skráti animácie a prechody.

## Shapes

Oblé rohy kariet majú 14 px. Tlačidlá, vyhľadávanie, položky navigácie a plochy pod ikonami používajú 8 px. Značka MAiS má základný polomer 12 px, technické odtlačky commitov 6 px. Odznaky majú úplne oblé konce a stavová bodka má priemer 6 px.

## Components

- **Button** používa plnú zelenú pre hlavnú akciu, obrys pre vedľajšiu akciu a variant `ghost` pre prepínače a ikonové odkazy v riadkoch. Zamerané tlačidlo má zvýraznený okraj a prstenec.
- **InputGroup** skladá biele vyhľadávacie pole s ikonou lupy naľavo. Pri zameraní vstupu sa zvýrazní celá skupina.
- **Sidebar** zobrazuje značku hore, pracovné odkazy pod ňou a účet dole. Aktívna položka má šalviovú výplň, tmavší text a stav `aria-current`. Od 768 px má panel šírku 15,5 rem a dá sa zbaliť na pás ikon so šírkou 3 rem. Pod 768 px sa otvára zľava ako Sheet so šírkou 18 rem. Má vlastné tlačidlo zavretia a po zavretí vracia zameranie na prepínač v hornej lište.
- **Card, Item a Table** tvoria biele panely s oddelenou hlavičkou a delenými riadkami. Každý riadok skupiny je odkaz s kalendárom a šípkou. Zoznam študentov a história používajú tabuľku s prístupne pomenovanou akciou detailu.
- **Badge, Empty, Skeleton a Alert** odlišujú stav výsledku, prázdny zoznam, načítavanie a chybu. Stavový Badge spája farebný pár s bodkou a slovným označením. Chyba načítania ponúka opätovný pokus.

## Do's and Don'ts

- **Do** používaj existujúce varianty shadcn/ui a významové tokeny z `portal/app/globals.css`.
- **Do** zobraz slovné označenie stavu, viditeľné zameranie a prístupný názov ikonovej akcie.
- **Do** zachovaj čitateľnosť mien, stavov a hlavnej akcie na úzkej obrazovke.
