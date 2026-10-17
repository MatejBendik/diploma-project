"""Reproducible figures from finalized PSI performance CSVs."""
from __future__ import annotations
import argparse
import collections
import json
import statistics
from pathlib import Path
from .paths import OUTPUT_ROOT
from .performance.core import read_csv, write_csv, candidates


def number(row, key):
    try:return float(row[key]) if row.get(key) not in ('',None) else None
    except (ValueError,TypeError):return None


def selected_runs(rows):
    chosen={}
    for row in rows:
        if row['status'] not in ('completed','limited'):continue
        key=(row['student_id'],row['scenario_id'],row['kind'],row['repetition'])
        if key not in chosen or int(row['attempt'])>int(chosen[key]['attempt']):chosen[key]=row
    return {r['run_id'] for r in chosen.values()}


def generate(input_dir: Path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out=input_dir/'charts';out.mkdir(parents=True,exist_ok=True)
    raw=input_dir/'raw'
    assessments=read_csv(raw/'performance_candidates.csv');runs=read_csv(raw/'performance_runs.csv')
    selected=selected_runs(runs)
    phases=[r for r in read_csv(raw/'performance_metrics.csv') if r['run_id'] in selected and r['phase'].startswith('load_')]
    resources=[r for r in read_csv(raw/'performance_resources.csv') if r['run_id'] in selected]
    samples=read_csv(raw/'performance_samples.csv')
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':13,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#94a3b8','axes.labelcolor':'#111827','text.color':'#111827','grid.color':'#e2e8f0','figure.facecolor':'white','axes.facecolor':'white'})
    colors=['#2563eb','#0891b2','#16a34a','#dc2626','#d97706','#9333ea','#64748b']
    audit=[];figures=[]
    def save(fig,name,description):
        fig.tight_layout();fig.savefig(out/name,dpi=100);plt.close(fig);figures.append((name,description))
    fig,ax=plt.subplots(figsize=(16,7))
    counts=collections.Counter(r['status'] for r in assessments)
    labels={'measured':'Zmerané','prepared':'Pripravené','pending':'Čakajú','no_suitable_scenario':'Chýba spoločný scenár','missing_configuration':'Chýba konfigurácia','application_error':'Chyba aplikácie','application_or_scenario_error':'Funkčný scenár zlyhal','preparation_failed':'Príprava zlyhala','unsupported_environment':'Nepodporované prostredie','preparation_time_exceeded':'Čas prípravy prekročený','measurement_failed':'Meranie zlyhalo'}
    keys=list(counts)
    ax.barh([labels.get(k,k) for k in keys],[counts[k] for k in keys],color=colors[0])
    ax.set_xlabel('Počet študentov');ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True));ax.grid(axis='x');ax.set_axisbelow(True)
    for i,k in enumerate(keys):ax.text(counts[k]+.1,i,str(counts[k]),va='center')
    save(fig,'01_candidate_coverage.png','Pokrytie kandidátov; stavy prípravy nie sú automaticky hodnotením kvality projektu.')
    group=collections.defaultdict(list)
    arch={r['student_id']:('emulated' if r.get('emulated') in ('True','true') else 'native') for r in assessments}
    for r in phases:group[(r['scenario_id'],arch.get(r['student_id'],'unknown'))].append(r)
    for (scenario,architecture),rows in group.items():
        students=sorted({r['student_id'] for r in rows});slug=scenario+'_'+architecture
        for filename,keys,ylabs in [
            ('latency',['latency_median_ms','latency_p95_ms'],['Medián latencie úspešných operácií [ms]','p95 latencie úspešných operácií [ms]']),
            ('load',['successful_rps','error_rate'],['Úspešné operácie / s','Podiel chybných operácií']),
            ('network',['http_received_bytes','http_sent_bytes'],['HTTP prijaté bajty / s','HTTP odoslané bajty / s'])]:
            fig,axes=plt.subplots(1,2,figsize=(16,8))
            for ax,key,label in zip(axes,keys,ylabs):
                for i,student in enumerate(students):
                    by_rate=collections.defaultdict(list)
                    for r in rows:
                        if r['student_id']!=student:continue
                        value=number(r,key)
                        if value is None:continue
                        if filename=='network':value/=float(r['duration_seconds'])
                        by_rate[float(r['requested_rps'])].append(value)
                    x=sorted(by_rate);y=[statistics.median(by_rate[v]) for v in x]
                    ax.plot(x,y,'o-',color=colors[i%len(colors)],label=student)
                    ax.fill_between(x,[min(by_rate[v]) for v in x],[max(by_rate[v]) for v in x],color=colors[i%len(colors)],alpha=.12)
                    for rate in x:audit.append({'scenario_id':scenario,'architecture':architecture,'student_id':student,'metric':key,'requested_rps':rate,'median_across_repetitions':statistics.median(by_rate[rate]),'min_across_repetitions':min(by_rate[rate]),'max_across_repetitions':max(by_rate[rate]),'repetitions':len(by_rate[rate])})
                ax.set_xlabel('Požadované operácie / s');ax.set_ylabel(label);ax.grid(True);ax.legend(fontsize=10)
                if filename=='load' and key=='successful_rps':
                    x=sorted({float(r['requested_rps']) for r in rows});ax.plot(x,x,'--',color='#94a3b8',label='Požadovaná záťaž')
            save(fig,f'{slug}_{filename}.png',f'{scenario}, {architecture}: {filename}. Body sú mediány medzi opakovaniami, pás je rozsah; nejde o interval spoľahlivosti.')
        fig,axes=plt.subplots(1,2,figsize=(16,8))
        rlookup={r['run_id']:r for r in rows}
        for ax,key,label,factor in zip(axes,['cpu_percent_mean','working_set_bytes_max'],['CPU backendu [% jedného jadra]','Maximum pracovnej pamäte backendu [MiB]'],[1,1024**2]):
            for i,student in enumerate(students):
                by_rate=collections.defaultdict(list)
                for r in resources:
                    if r['student_id']!=student or r['role']!='backend' or not r['phase'].startswith('load_') or r['run_id'] not in rlookup:continue
                    value=number(r,key)
                    if value is None:continue
                    rate=float(r['phase'].split('_',1)[1]);by_rate[rate].append(value/factor)
                x=sorted(by_rate)
                ax.plot(x,[statistics.median(by_rate[v]) for v in x],'o-',label=student,color=colors[i%len(colors)])
                for rate in x:audit.append({'scenario_id':scenario,'architecture':architecture,'student_id':student,'metric':key,'requested_rps':rate,'median_across_repetitions':statistics.median(by_rate[rate]),'min_across_repetitions':min(by_rate[rate]),'max_across_repetitions':max(by_rate[rate]),'repetitions':len(by_rate[rate])})
            ax.set_xlabel('Požadované operácie / s');ax.set_ylabel(label);ax.grid(True);ax.legend(fontsize=10)
        save(fig,f'{slug}_resources.png',f'{scenario}, {architecture}: backend CPU a pamäť. SQLite/H2 sú zahrnuté v backende; samostatná PostgreSQL je v CSV oddelená.')
    for (scenario,architecture),rows in group.items():
        rlookup={r['run_id']:r for r in rows}
        students=sorted({r['student_id'] for r in rows})
        roles=sorted({r['role'] for r in resources if r['run_id'] in rlookup})
        for role in roles:
            fig,axes=plt.subplots(2,2,figsize=(16,10))
            columns=[('cpu_percent_mean','Priemerné CPU [% jedného jadra]',1),
                ('working_set_bytes_max','Maximum pracovnej pamäte [MiB]',1024**2),
                ('rx_bytes_delta','Prijaté bajty / s',None),('tx_bytes_delta','Odoslané bajty / s',None)]
            for ax,(key,label,factor) in zip(axes.flat,columns):
                for i,student in enumerate(students):
                    by_rate=collections.defaultdict(list)
                    for r in resources:
                        if r['student_id']!=student or r['role']!=role or r['run_id'] not in rlookup or not r['phase'].startswith('load_'):continue
                        value=number(r,key)
                        if value is None:continue
                        divisor=factor if factor else number(r,'observed_seconds')
                        if not divisor:continue
                        rate=float(r['phase'].split('_',1)[1]);by_rate[rate].append(value/divisor)
                    x=sorted(by_rate)
                    if not x:continue
                    ax.plot(x,[statistics.median(by_rate[v]) for v in x],'o-',label=student,color=colors[i%len(colors)])
                    for rate in x:audit.append({'scenario_id':scenario,'architecture':architecture,'student_id':student,'metric':role+'_'+key,'requested_rps':rate,'median_across_repetitions':statistics.median(by_rate[rate]),'min_across_repetitions':min(by_rate[rate]),'max_across_repetitions':max(by_rate[rate]),'repetitions':len(by_rate[rate])})
                ax.set_xlabel('Požadované operácie / s');ax.set_ylabel(label);ax.grid(True)
                handles,_=ax.get_legend_handles_labels()
                if handles:ax.legend(fontsize=9)
            save(fig,f'{scenario}_{architecture}_{role}_telemetry.png',f'{scenario}, {architecture}: {role} samostatne. RX/TX prírastky sú merané medzi prvou a poslednou vzorkou fázy; nemajú sa sčítať s inými kontajnermi.')
    for run in runs:
        if run['kind']!='soak' or run['run_id'] not in selected:continue
        rows=[r for r in samples if r['run_id']==run['run_id'] and r['role']=='backend' and number(r,'working_set_bytes') is not None]
        if not rows:continue
        first=float(rows[0]['epoch']);fig,ax=plt.subplots(figsize=(16,8))
        ax.plot([(float(r['epoch'])-first)/60 for r in rows],[float(r['working_set_bytes'])/1024**2 for r in rows],color=colors[0])
        recovery=[float(r['epoch']) for r in rows if r['phase']=='recovery']
        if recovery:ax.axvline((min(recovery)-first)/60,ls='--',color=colors[1],label='Koniec záťaže');ax.legend()
        ax.set_xlabel('Čas od začiatku pozorovania [min]');ax.set_ylabel('Pracovná pamäť backendu [MiB]');ax.grid(True)
        save(fig,f'{run["student_id"]}_soak_memory.png',f'{run["student_id"]}: pamäť v čase pri stabilnej záťaži a po jej ukončení; rast nepreukazuje memory leak.')
    write_csv(out/'chart_metrics.csv',audit,['scenario_id','architecture','student_id','metric','requested_rps','median_across_repetitions','min_across_repetitions','max_across_repetitions','repetitions'])
    limited=sum(r['status']=='limited' for r in runs if r['run_id'] in selected)
    lines=['# Grafy dynamickej analýzy kvality PSI','',f'Posúdených študentov: {len(assessments)}. Vybraných dokončených/obmedzených behov: {len(selected)}. Obmedzených behov: {limited}.','',
        'Pre každé opakovanie sa použije posledný úspešne dokončený alebo obmedzený pokus. Obmedzené výsledky zostávajú v grafoch: pokrytie telemetrie a dropped_iterations treba skontrolovať v CSV pred porovnaním.',
        'Medián medzi p95 jednotlivých behov nie je p95 zo spojených požiadaviek. Pásy zobrazujú rozsah opakovaní. Latencie sa týkajú iba operácií so správnym statusom a obsahom.',
        'Rozličné scenáre a emulované prostredia sú oddelené. Celý výber vznikol z dostupnosti aplikácií a nie je reprezentatívny. Podľa následného upresnenia autora sa Mac počas nočnej dávky aktívne nepoužíval. Otvorené aplikácie a systémové procesy mohli pracovať na pozadí; úplná neprítomnosť rušenia nebola preukázaná.','',
        'Sieťové grafy zobrazujú prenos k6 v jednotlivých fázach, bez loginu a prípravy. RX/TX backendu a DB sa nesčítavajú. Bajty na úspešnú operáciu sa uvádzajú iba pri bezchybnej fáze.']
    lines += ['', '## Príprava a význam scenára\n\nKonfigurácie, Dockerfile a skripty testovacích dát boli pripravené podľa dokumentácie a backendového kódu: registrácie API trás, prihlasovacích controllerov, autentifikácie, ORM modelov, migrácií a konfigurácie prostredia. Nočná dávka potom automaticky zostavovala a spúšťala kontajnery, obnovovala databázy a spúšťala k6. Tridsať minút bol nastavený rozpočet prípravy, nie povinné čakanie pri každom projekte.\n\nNapríklad pri `hmdbd` spojenie prefixu `/api` v `src/server.js` a trasy `/courses` v `src/routes/courses.js` určuje `GET /api/courses`. Prihlasovací controller určuje vstupy `email`, `password` a token v odpovedi. Modely Prisma určujú povinné polia a väzby: seed preto vytvoril desať študentov, pomocného vyučujúceho a 50 predmetov a heslá uložil ako bcrypt hash. Konfigurácia sa overila skutočným prihlásením a čítaním; každá meraná odpoveď musí mať správny status, počet záznamov, povinné polia a unikátne testovacie kódy.\n\nJedna operácia je jedno načítanie celého katalógu 50 predmetov (`courses_catalog_50`) alebo rozvrhu desiatich položiek (`timetable_10`, projekt `fxlou`). Frekvencie 1, 5, 10 a 20/s znamenajú približne 60, 300, 600 a 1 200 načítaní za minútu. Počet dátových položiek sa nemení a počet požiadaviek/s nie je počet súčasných používateľov. Login prebieha pred meranou záťažou. k6 je HTTP klient so skriptom, grafy vytvára Python; dashboard Grafana sa nepoužíval.\n\nH2 už používali projekty `ihvjt` a `mkxup`, nebola pridaná ako ďalší databázový benchmark. Pri `mkxup` sa pôvodná súborová H2 pre čisté opakovania konfiguráciou presmerovala do pamäte. H2 a SQLite sa účtujú v backende; PostgreSQL má samostatný kontajner a meranie.\n\n## Ako čítať jednotlivé typy grafov\n\n| Graf alebo veličina | Význam a agregácia |\n| --- | --- |\n| `latency` | Medián alebo p95 časov úspešných odpovedí v jednej fáze; body zobrazujú medián týchto hodnôt medzi opakovaniami. p95 je hranica približne 95 % úspešných časov. Čas k6 zahŕňa odosielanie, čakanie a prijatie, nie úvodné spojenie ani kontrolu JSON. Python počíta percentil interpoláciou zo zoradených časov. |\n| `load` | Úspešné operácie/s a podiel chybných operácií. HTTP 429 je odmietnutie limitom požiadaviek, nie automaticky vyčerpanie CPU. Podiel 1 znamená 100 % chýb. |\n| `network` | Prijaté a odoslané HTTP bajty k6 za fázu delené plánovaným časom fázy; body sú mediány medzi opakovaniami. Zahŕňajú HTTP overhead, nielen JSON body. |\n| `resources`, CPU | Medián fázových priemerov CPU backendu medzi opakovaniami; 100 % znamená jedno plne využité jadro, limit backendu bol 200 %. Nižšie CPU treba hodnotiť spolu s počtom úspechov. |\n| `resources`, pamäť | Medián fázových maxím pracovnej pamäte medzi opakovaniami pri danej frekvencii. Nie je to priemer pamäte ani celkové maximum experimentu. Pracovná pamäť je Docker spotreba po odpočítaní dostupného údaja o neaktívnej súborovej cache. |\n| `telemetry` | CPU, pracovná pamäť a RX/TX samostatného backendu, databázy alebo generátora. Body opäť zhrňujú fázy mediánom medzi opakovaniami; RX/TX používa skutočne pozorovaný čas. |\n| `soak_memory` | Jednotlivé sekundové vzorky backendu počas samostatného dlhého behu, nie mediány troch stupňovaných behov. Po asi 30 s pokoja nasleduje 15 min stále pri 1/s a dve minúty po skončení záťaže. |\n\nPri `aejxc` úsek približne 5–10 min so stabilnou pamäťou stále obsahuje požiadavky 1/s. Dve minúty bez nových požiadaviek sú až za prerušovanou čiarou, približne 15,5–17,5 min. Rast alebo ponechanie pridelenej pamäte nepreukazuje memory leak; príčina sa neprofilovala.\n\nPozor na rozdiel oproti stĺpcovému grafu v hlavnom reporte: ten zobrazuje najvyššiu zachytenú pracovnú pamäť zo všetkých fáz a opakovaní. Napríklad 382 MiB pri `mkxup` zahŕňa JVM, Spring a H2, kým 67 MiB pri `fmalk` nezahŕňa jeho samostatnú PostgreSQL. Nižšia pamäť sama neurčuje rýchlosť alebo kvalitu kódu. Podobne CPU 6,0 % pri `ziggv` sprevádzali odmietnutia, zatiaľ čo `yjuaa` pri 6,7 % zvládal približne 20 úspešných operácií/s.\n\nMenší HTTP prenos môže súvisieť s menším body, ale aj s formátom, textami a hlavičkami; nepreukazuje menej užitočných informácií. Kontajnerové RX/TX sa nesčítavajú, pretože rovnaký prenos môže byť zaznamenaný na oboch stranách.\n\nPodrobnosti prípravy a metrík obsahuje [metodika](../../../docs/PERFORMANCE_ANALYSIS_SK.md), dosiahnuté výsledky [hlavný report](../REPORT_DYNAMICKA_ANALYZA_SK.md).\n']
    metadata=input_dir/'performance_metadata.json'
    if metadata.exists() and json.loads(metadata.read_text()).get('quick_pilot'):lines+=['','**Toto je krátky integračný pilot, nie plný benchmark.**']
    for filename,description in figures:lines+=['',f'## {filename}','',description,'',f'![{filename}]({(out / filename).resolve()})']
    (out/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return figures


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input-dir',type=Path,default=OUTPUT_ROOT / 'performance_full_cohort');a=p.parse_args();generate(a.input_dir.resolve())

if __name__=='__main__':main()
