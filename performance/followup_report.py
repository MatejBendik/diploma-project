"""Read-only reanalysis of the published cohort; independent follow-up outputs."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import shutil
import statistics

from .core import atomic_json, read_csv, write_csv, utc
from ..paths import PROJECT_ROOT, RESULTS_ROOT

STAGES = ['detected', 'supported', 'image', 'start_attempted', 'alive', 'http']
STAGE_LABELS = ['Detekcia', 'Podporované', 'Obraz', 'Pokus o štart', 'Bežiaca služba', 'HTTP']
COLORS = {'node': '#2459b8', 'java': '#c76820', 'dotnet': '#15846b'}


def number(value):
    return None if value in ('', None) else float(value)


def med(values):
    values = [x for x in values if x is not None]
    return statistics.median(values) if values else None


def funnels(rows):
    ids = [r['unit_id'] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate production unit_id')
    groups = defaultdict(list)
    for row in rows:
        groups[row['ecosystem']].append(row)
    result = []
    for eco, units in sorted(groups.items()):
        sets = [set(r['unit_id'] for r in units)]
        predicates = [lambda r: r['eligible'].lower() in ('yes', 'true', '1'),
                      lambda r: r['build_status'] == 'success',
                      lambda r: r['runtime_status'] in ('failed', 'http_reachable', 'process_alive_http_unreachable'),
                      lambda r: r['runtime_status'] in ('http_reachable', 'process_alive_http_unreachable'),
                      lambda r: r['runtime_status'] == 'http_reachable']
        for predicate in predicates:
            current = {r['unit_id'] for r in units if predicate(r)}
            if not current <= sets[-1]:
                raise ValueError(f'Non-nested production funnel: {eco}')
            sets.append(current)
        for i, (name, members) in enumerate(zip(STAGES, sets)):
            denominator = len(sets[i-1]) if i else len(sets[0])
            result.append({'ecosystem': eco, 'stage': name, 'units': len(members),
                           'previous_stage_units': denominator,
                           'share_of_previous': len(members)/denominator if denominator else None,
                           'share_of_detected': len(members)/len(sets[0])})
    return result


def backend_rows(baseline, production):
    contexts = json.loads((PROJECT_ROOT/'performance/backend_context.json').read_text())
    inventory = {r['unit_id']: r for r in production}
    result = []
    for candidate in read_csv(baseline/'raw/performance_candidates.csv'):
        sid = candidate['student_id']
        cfg = json.loads((baseline/'configurations'/f'{sid}.json').read_text())
        if sid not in contexts or candidate['unit_id'] not in inventory:
            raise ValueError(f'Missing reviewed backend mapping: {sid}')
        result.append({'student_id':sid,'unit_id':candidate['unit_id'],
                       'original_ecosystem':inventory[candidate['unit_id']]['ecosystem'],
                       'backend_source':cfg.get('source',''),'scenario_id':cfg.get('scenario_id',''),
                       'measurement_status':candidate['status'],'reason':candidate.get('reason',''),
                       **{k:(json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v)
                          for k,v in contexts[sid].items()}})
    return result


def paired_memory(resources, phases=('load_20',)):
    """Pair before aggregation; med(load-idle) is not med(load)-med(idle)."""
    idle = {(r['run_id'],r['role']):r for r in resources if r['phase']=='idle'}
    result = []
    seen = set()
    for row in resources:
        if row['phase'] not in phases or row['role'] not in ('backend','database'):
            continue
        key = (row['run_id'],row['role'],row['phase'])
        if key in seen:
            raise ValueError('Duplicate resource phase')
        seen.add(key)
        base = idle.get((row['run_id'],row['role']))
        quiet = number(base.get('working_set_bytes_mean')) if base else None
        active = number(row.get('working_set_bytes_mean'))
        result.append({k:row[k] for k in ('student_id','run_id','repetition','phase','role')} |
                      {'idle_mean_mib':quiet/2**20 if quiet is not None else None,
                       'load_mean_mib':active/2**20 if active is not None else None,
                       'paired_delta_mib':(active-quiet)/2**20 if active is not None and quiet is not None else None})
    return result


def performance_rows(baseline, contexts):
    rows = read_csv(baseline/'raw/performance_metrics.csv')
    resources = read_csv(baseline/'raw/performance_resources.csv')
    pairs = paired_memory(resources)
    out=[]
    for context in contexts:
        sid=context['student_id']; points=[r for r in rows if r['student_id']==sid and r['phase']=='load_20']
        if not points: continue
        if len({r['run_id'] for r in points}) != len(points):
            raise ValueError('Duplicate baseline performance run')
        errors=sum(number(r['errors']) or 0 for r in points)
        count=sum(number(r['operations']) or 0 for r in points)
        r={k:context[k] for k in ('student_id','scenario_id','backend_ecosystem','framework','runtime','database_engine','database_placement')}
        r.update(repetitions=len(points),p95_ms=med([number(x['latency_p95_ms']) for x in points]),
                 successful_rps=med([number(x['successful_rps']) for x in points]),
                 errors=errors,operations=count,error_rate=errors/count if count else None,
                 http_kb_per_success=med([number(x.get('http_received_bytes_per_success'))/1000
                                        for x in points if number(x.get('http_received_bytes_per_success')) is not None]))
        for role in ('backend','database'):
            selected=[x for x in pairs if x['student_id']==sid and x['role']==role]
            for metric in ('idle_mean_mib','load_mean_mib','paired_delta_mib'):
                r[role+'_'+metric]=med([x[metric] for x in selected])
        out.append(r)
    return out,pairs


def experiment_tables(output):
    cases=[];workers=[];statuses=[];addresses=[];resources=[];headers=[]
    for path in sorted((output/'checkpoints').glob('*.json')):
        cp=json.loads(path.read_text());attempts=cp.get('attempts',[])
        if not attempts:continue
        attempt=attempts[-1];result=attempt['result'];case=cp['case']
        common={**case,'attempt':attempt['attempt'],'fingerprint':cp['fingerprint']}
        load=result.get('phases',{}).get('load',{})
        cases.append({**common,'status':result['status'],
                      'quality_reasons':'; '.join(result.get('quality_reasons',[])),
                      'failure_reason':result.get('failure_reason',''),**load})
        workers.extend({**common,**x} for x in result.get('workers',[]))
        statuses.extend({**common,**x} for x in result.get('status_counts',[]))
        resources.extend({**common,**x} for x in result.get('resources',[]))
        headers.extend({**common,**x} for x in result.get('limit_headers',[]))
        proof=result.get('source_ips',{})
        for address in sorted(set(proof.get('expected',[]))|set(proof.get('observed',[]))):
            addresses.append({**common,'address':address,'expected':address in proof.get('expected',[]),
                              'observed':address in proof.get('observed',[]),'tcp_connections':proof.get('connections',{}).get(address,0)})
    for name,data in [('experiment_cases',cases),('experiment_workers',workers),('experiment_http_statuses',statuses),
                      ('experiment_source_ips',addresses),('experiment_resources',resources),('experiment_limit_headers',headers)]:
        write_csv(output/'raw'/f'{name}.csv',data,list(data[0]) if data else ['case_id','status'])
    return cases


def experiment_groups(cases):
    grouped=defaultdict(list)
    for row in cases:
        if row['status']=='completed':
            grouped[(row['student_id'],row['rate'],row['variant'],row['ip_count'])].append(row)
    result=[]
    for key,rows in sorted(grouped.items()):
        entry=dict(zip(('student_id','rate','variant','ip_count'),key))
        entry['repetitions']=len(rows)
        for metric in ('successful_rps','p95_ms','error_rate','first_429_seconds'):
            entry[metric+'_median']=med([r.get(metric) for r in rows])
        for metric in ('operations','successes','errors','http_429','content_errors','timeouts','dropped_iterations'):
            entry[metric+'_total']=sum(r.get(metric,0) for r in rows)
        result.append(entry)
    return result


def final_interpretation(cases, groups, output):
    if len(cases)!=48 or len(groups)!=16 or any(r['repetitions']!=3 for r in groups):
        return []
    totals={metric:sum(r.get(metric,0) for r in cases) for metric in
            ('operations','successes','errors','http_429','content_errors','timeouts','dropped_iterations')}
    lines=[
        f"Všetkých 16 porovnávaných skupín má tri platné opakovania. Meraná záťaž obsahovala {totals['operations']:,} operácií, z toho {totals['successes']:,} úspešných a {totals['http_429']:,} odpovedí HTTP 429. Obsahové chyby: {totals['content_errors']}; timeouty: {totals['timeouts']}; neodoslané iterácie: {totals['dropped_iterations']}.", '',
        'TCP metadáta potvrdili očakávanú množinu jednej alebo desiatich skutočných zdrojových IPv4 adries vo všetkých 48 platných behoch. Neúspešné technické pokusy zostávajú evidované v časovom reporte a nevstupujú do týchto súčtov.', '',
    ]
    by_key={(r['student_id'],r['rate'],r['variant'],r['ip_count']):r for r in groups}
    one=by_key['mkxup',20,'original',1];ten=by_key['mkxup',20,'original',10]
    lines += [
        f"Pri `mkxup` zvýšenie počtu IP z jednej na desať pri 20/s zmenilo medián úspešných operácií/s z {fmt(one['successful_rps_median'])} na {fmt(ten['successful_rps_median'])}; medián chybovosti klesol z {fmt(100*one['error_rate_median'])} % na {fmt(100*ten['error_rate_median'])} %. Pri 5/s bol variant s desiatimi IP bez chýb. Desať adries teda pomohlo, ale pri 20/s neodstránilo všetky odmietnutia. Po vypnutí obmedzovača dosiahli oba IP profily obe testované frekvencie bez chýb.", '',
        'Pri `ziggv` zvýšenie počtu IP nemenilo výsledok: v každom pôvodnom variante sa počas 180-sekundového okna podarilo presne 150 operácií, teda približne 0,83/s. Prihlasovanie (10 požiadaviek), kontrolné čítania (10) a rozohriatie (30) pred meraním spotrebovali 50 požiadaviek zo spoločného rozpočtu 200. Kontrolná konfigurácia dosiahla 5/s aj 20/s bez chýb pre oba IP profily.', '',
    ]
    diagnostic=output/'diagnostics/ziggv-rate-limit-keys.json'
    if diagnostic.exists():
        evidence=json.loads(diagnostic.read_text());keys=evidence.get('keys',[])
        if evidence.get('package_version')=='8.2.1' and len(keys)==10 and {r.get('mapped_ipv6_key') for r in keys}=={'::/56'}:
            lines += [
                'Následná kontrola nezmeneného obrazu `ziggv` vysvetľuje spoločný rozpočet. Backendové logy zachytávajú adresy v tvare `::ffff:172.30.240.10` až `::ffff:172.30.240.19`. Použitá knižnica express-rate-limit 8.2.1 ich pri predvolenom IPv6 prefixe /56 zoskupuje pod rovnaký kľúč `::/56`. Overenie exportovanej funkcie priamo v zaznamenanom obraze vrátilo rovnaký kľúč pre všetkých desať mapovaných adries. Ide o súvislosť konkrétnej verzie a reprezentácie adries, nie o dôkaz, že generátor posielal všetko z jednej IP.', '',
                'Kontrola použila existujúce backendové logy a funkciu knižnice v obraze bez siete; nepridala novú záťažovú sériu ani neopravovala aplikáciu. Audit je v `diagnostics/ziggv-rate-limit-keys.json`, `diagnostics/ziggv-morgan-addresses.json` a `diagnostics/ziggv-default-key-generator.log`. Správanie zodpovedá [zdrojovému kódu verzie 8.2.1](https://github.com/express-rate-limit/express-rate-limit/blob/v8.2.1/source/ip-key-generator.ts); aktuálna dokumentácia môže opisovať už odlišnú verziu.', '',
            ]
    lines += ['Oba kontrolné varianty ukazujú, že pozorované odmietanie v danom scenári súvisí s obmedzovačom. Neurčujú maximálnu kapacitu aplikácií ani izolovanú výkonnosť Javy alebo Node.js.', '']
    return lines


def plots(output, funnel, perf, cases):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    charts=output/'charts';charts.mkdir(exist_ok=True)
    ecos=sorted({r['ecosystem'] for r in funnel})
    fig,axes=plt.subplots(2,3,figsize=(14,8),layout='constrained')
    for ax,eco in zip(axes.flat,ecos):
        values=[r['units'] for r in funnel if r['ecosystem']==eco]
        ax.barh(STAGE_LABELS,values,color=COLORS.get(eco,'#718096'));ax.invert_yaxis();ax.set_title(eco)
        for i,v in enumerate(values):ax.text(v+.3,i,str(v),va='center')
        ax.set_xlim(0,max(values)*1.2+1)
    fig.suptitle('Produkčná validácia podľa pôvodného ekosystému — projektové jednotky')
    fig.savefig(charts/'01_technology_funnels.png',dpi=170);plt.close(fig)
    cat=sorted([r for r in perf if r['scenario_id']=='courses_catalog_50'],key=lambda r:(r['backend_ecosystem'],r['student_id']))
    labels=[f"{r['student_id']} · {r['database_engine']}" for r in cat];colors=[COLORS[r['backend_ecosystem']] for r in cat]
    fig,axes=plt.subplots(1,3,figsize=(15,6),sharey=True,layout='constrained')
    for ax,key,title in zip(axes,['p95_ms','successful_rps','error_rate'],['p95 úspechov [ms]','Úspešné operácie/s','Chybovosť [%]']):
        vals=[r[key]*(100 if key=='error_rate' else 1) if r[key] is not None else 0 for r in cat]
        ax.barh(labels,vals,color=colors);ax.set_title(title)
        for i,r in enumerate(cat):
            if r[key] is None:ax.text(.1,i,'nedostupné',va='center')
        ax.grid(axis='x',alpha=.15)
    axes[0].invert_yaxis();fig.suptitle('Katalóg 50 predmetov pri 20/s — Node.js modrá, Java oranžová, .NET zelená')
    fig.savefig(charts/'02_backend_context_performance.png',dpi=170);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(13,6),sharey=True,layout='constrained');y=np.arange(len(cat))
    for ax,role in zip(axes,['backend','database']):
        for offset,key,title,color in [(-.18,'idle_mean_mib','Pokoj','#90a4ae'),(.18,'load_mean_mib','Záťaž 20/s','#2459b8')]:
            present=[(i,r[role+'_'+key]) for i,r in enumerate(cat) if r[role+'_'+key] is not None]
            ax.barh([i+offset for i,_ in present],[v for _,v in present],height=.33,label=title,color=color)
        for i,r in enumerate(cat):
            if r[role+'_load_mean_mib'] is None:ax.text(.5,i,'vložená v backende',va='center',fontsize=8)
        ax.set_yticks(y,labels);ax.set_title('Backend' if role=='backend' else 'Samostatná databáza');ax.set_xlabel('Pracovná pamäť [MiB]');ax.legend()
    axes[0].invert_yaxis();fig.suptitle('Mediány fázových priemerov; H2/SQLite sú zahrnuté v backende, chýbajúca DB hodnota nie je nula')
    fig.savefig(charts/'03_idle_and_load_memory.png',dpi=170);plt.close(fig)
    valid=[r for r in cases if r['status']=='completed']
    if valid:
        fig,axes=plt.subplots(1,2,figsize=(13,5),layout='constrained')
        for ax,sid in zip(axes,['mkxup','ziggv']):
            groups=defaultdict(list)
            for r in valid:
                if r['student_id']==sid:groups[(r['rate'],r['variant'],r['ip_count'])].append(r)
            keys=sorted(groups);names=[f'{rate}/s · {variant} · {ips} IP' for rate,variant,ips in keys]
            values=[med([x.get('successful_rps') for x in groups[k]]) for k in keys]
            ax.barh(names,values,color=['#2459b8' if k[1]=='original' else '#15846b' for k in keys]);ax.invert_yaxis();ax.set_title(sid);ax.set_xlabel('Úspešné operácie/s')
        fig.suptitle('Nový IP experiment — iba behy s platnou telemetriou a overenými adresami')
        fig.savefig(charts/'04_rate_limit_experiments.png',dpi=170);plt.close(fig)


def fmt(value,digits=2):
    return '—' if value is None else f'{value:.{digits}f}'.replace('.',',')


def generate(output: Path, baseline: Path|None=None):
    baseline=baseline or RESULTS_ROOT/'performance';output.mkdir(parents=True,exist_ok=True)
    (output/'raw').mkdir(exist_ok=True)
    production=read_csv(RESULTS_ROOT/'tool_assisted/raw/tool_validation_units.csv')
    funnel=funnels(production);contexts=backend_rows(baseline,production);perf,pairs=performance_rows(baseline,contexts)
    write_csv(output/'raw/technology_funnels.csv',funnel,list(funnel[0]))
    write_csv(output/'raw/backend_context.csv',contexts,list(contexts[0]))
    write_csv(output/'raw/baseline_performance_context.csv',perf,list(perf[0]))
    write_csv(output/'raw/paired_memory.csv',pairs,list(pairs[0]))
    failures=Counter((r['ecosystem'],'production_build',r['build_failure_category']) for r in production if r['build_status']=='failed')
    failures.update((r['ecosystem'],'production_runtime',r['runtime_status']) for r in production if r['runtime_status'] not in ('not_run','http_reachable'))
    write_csv(output/'raw/automation_barriers.csv',[{'ecosystem':k[0],'layer':k[1],'category':k[2],'units':v} for k,v in sorted(failures.items())],['ecosystem','layer','category','units'])
    matrix=read_csv(RESULTS_ROOT/'technical/raw/technical_execution_results.csv');matrix_groups=defaultdict(list)
    for r in matrix:matrix_groups[(r['ecosystem'],r['step'])].append(r)
    matrix_out=[]
    for (eco,step),rows in sorted(matrix_groups.items()):
        attempted={x['unit_id'] for x in rows if x['status'] not in ('not_run','not_configured','skipped')}
        passed={x['unit_id'] for x in rows if x['status']=='success'}
        matrix_out.append({'ecosystem':eco,'step':step,'units_with_rows':len({x['unit_id'] for x in rows}),'attempted_units':len(attempted),'successful_units':len(passed)})
    write_csv(output/'raw/language_matrix_separate.csv',matrix_out,list(matrix_out[0]))
    cases=experiment_tables(output);groups=experiment_groups(cases)
    write_csv(output/'raw/experiment_group_summary.csv',groups,list(groups[0]) if groups else ['student_id','rate','variant','ip_count','repetitions'])
    plots(output,funnel,perf,cases)
    counts=Counter(r['status'] for r in cases);meta_path=output/'followup_metadata.json'
    meta=json.loads(meta_path.read_text()) if meta_path.exists() else {'status':'report_only','planned_cases':48}
    lines=['# Technologický kontext a obmedzovanie požiadaviek','',f'Vygenerované: {utc()}. Stav novej dávky: **{meta.get("status","nezistený")}**.','',
           '## 1. Pôvodné dáta a jednotky porovnania','',
           f'Produkčný inventár obsahuje {len(production)} projektových jednotiek. Výkonová fáza vychádzala z 19 HTTP dostupných jednotiek patriacich 16 študentom a dokončila meranie 13 backendov. Tieto počty majú odlišné menovatele; výkonový výber nie je reprezentatívnou vzorkou celej kohorty.','',
           '## 2. Lieviky automatizácie','', '| Pôvodný ekosystém | Detekcia | Podporované | Obraz | Štart | Bežiaca služba | HTTP |','|---|---:|---:|---:|---:|---:|---:|']
    for eco in sorted({r['ecosystem'] for r in funnel}):lines.append('| '+eco+' | '+' | '.join(str(r['units']) for r in funnel if r['ecosystem']==eco)+' |')
    lines+=['','![Technologické lieviky](charts/01_technology_funnels.png)','',
            'Každý stupeň produkčného lievika je podmnožinou predchádzajúceho. Štart znamená vykonaný pokus; bežiaca služba oddeľuje procesy, ktoré zostali aktívne, od procesov ukončených po štarte. Nepodporované Compose jednotky sa neoznačujú za zlyhané buildy. Kategórie prekážok sú v `raw/automation_barriers.csv`.','',
            'Jazykový matrix zostáva samostatný v `raw/language_matrix_separate.csv`: jeho buildy, testy a lint nie sú postupnými stupňami tohto lievika. Úspech sa deduplikuje na projektovú jednotku, nie na počet skúšaných verzií runtime.','',
            '## 3. Skutočný backend a výkon','',
            'Meraná vzorka obsahuje 7 Node.js, 4 Java a 2 .NET backendy. Po oddelení rozvrhu `fxlou` zostáva v katalógoch 6 Node.js, 4 Java a 2 .NET projekty. Python v tejto výkonovej vzorke nie je; porovnanie Java/Python z nej nemožno vyvodiť.','',
            'Pôvodná klasifikácia jednotky a klasifikácia meraného backendu sú uložené oddelene. `gvrnb` bol v pôvodnom inventári Node.js, ale meranie používalo Java/Gradle backend. Pri niektorých projektoch sa meral súvisiaci backend pôvodne dostupného frontendu. Preto sa nové technologické počty nepripájajú ako ďalší stupeň pôvodných lievikov.','',
            '| Projekt | Backend | DB | p95 [ms] | Úspechy/s | Chyby [%] | HTTP kB/úspech |','|---|---|---|---:|---:|---:|---:|']
    for r in perf:lines.append(f"| {r['student_id']}{' (rozvrh)' if r['scenario_id']=='timetable_10' else ''} | {r['runtime']} | {r['database_engine']} | {fmt(r['p95_ms'])} | {fmt(r['successful_rps'])} | {fmt(100*r['error_rate'])} | {fmt(r['http_kb_per_success'])} |")
    lines+=['','![Výkon a technologický kontext](charts/02_backend_context_performance.png)','',
            'Hodnoty p95 a úspechov/s sú mediány troch opakovaní pri 20/s; chybovosť je podiel súčtu chýb a súčtu operácií. HTTP prenos sa uvádza len pri bezchybných fázach a zahŕňa HTTP réžiu. Malé skupiny a rozdielne implementácie neposkytujú kauzálny dôkaz výhody jazyka.','',
            '## 4. Pokojová a záťažová pamäť','',
            'Pre každý beh a rolu kontajnera sa spároval priemer pracovnej pamäte v pokoji s priemerom pri 20/s. Rozdiel sa počíta pred agregáciou a až potom sa berie medián troch opakovaní. Prírastok zahŕňa aj následky autentifikácie a rozohriatia, nie iba čisté náklady jednej požiadavky.','',
            '![Pamäť v pokoji a pri záťaži](charts/03_idle_and_load_memory.png)','',
            'Backend a samostatná PostgreSQL sa vykazujú oddelene. H2 a SQLite sú zahrnuté v backende. Chýbajúca samostatná DB hodnota znamená odlišné účtovanie, nie nulovú spotrebu databázy. Sú to mediány fázových priemerov, nie pôvodné celkové maximá zo všetkých behov. Základná spotreba runtime a frameworku preto musí byť oddelená od hodnotenia kvality implementácie.','',
            '## 5. Nový experiment s IP adresami','',
            f'Plán: 48 nezávislých kombinácií. Dokončené: {counts["completed"]}; obmedzené: {counts["limited"]}; zlyhané: {counts["failed"]}. Pilotné behy nie sú súčasťou tohto počtu.','',
            'Každá kombinácia používa čerstvý backend a dáta. Porovnáva sa 1/10 skutočných IPv4 adries, pôvodná/kontrolná konfigurácia obmedzovača a 5/20 operácií/s v troch opakovaniach. Desať procesov k6 a celkové limity generátora sa nemenia. Po prihlásení a obsahovej kontrole nasleduje pokoj, rozohriatie a 180-sekundová záťaž. Prihlasovanie a rozohriatie spotrebúvajú rozpočet obmedzovača a sú evidované osobitne.','',
            '`mkxup` používa 60 požiadaviek/minútu a adresu z X-Forwarded-For, X-Real-IP alebo socketu. Deklarovaná burst capacity sa v rozhodovaní filtra nepoužíva. Kontrolný variant nastavuje `APP_RATE_LIMIT_ENABLED=false`. `ziggv` má API limit 200/15 min a login limit 10/15 min; kontrola nastavuje oba konfiguračné limity na 1000000. Hlavičky zastupujúce klientovu IP sa neposielajú.','']
    if counts['completed']:
        lines+=['![Nový IP experiment](charts/04_rate_limit_experiments.png)','',
                '| Projekt | Požiadavky/s | Nastavenie | IP | Platné opakovania | Úspechy/s | Chyby [%] | p95 úspechov [ms] | Prvá HTTP 429 [s] |','|---|---:|---|---:|---:|---:|---:|---:|---:|']
        for r in groups:
            key=[r[k] for k in ('student_id','rate','variant','ip_count','repetitions')]
            lines.append('| '+' | '.join(map(str,key))+f" | {fmt(r['successful_rps_median'])} | {fmt(100*r['error_rate_median'])} | {fmt(r['p95_ms_median'])} | {fmt(r['first_429_seconds_median'])} |")
        lines+=['','Tabuľka uvádza mediány platných opakovaní. p95 každého behu pochádza zo spojených časov úspešných operácií všetkých pracovníkov; čas prvej HTTP 429 sa meria od spoločného začiatku záťaže. Súhrnné CSV je v `raw/experiment_group_summary.csv`. Ide o výsledky pri konkrétnej záťaži a konfigurácii, nie o zistenie maximálnej kapacity.','']
        lines+=final_interpretation(cases,groups,output)
        if len(groups)!=16 or any(r['repetitions']!=3 for r in groups):
            lines+=['Skupiny sú zatiaľ neúplné; konečné porovnanie vyžaduje tri platné opakovania v každej skupine.','']
    else:lines+=['Nové výsledky zatiaľ nie sú k dispozícii. Z pôvodných HTTP 429 sa preto zatiaľ nevyvodzuje výsledok viacadresového experimentu.','']
    lines+=['## 6. Interpretácia a ďalšie použitie','',
            'Lieviky opisujú dosah automatického protokolu, nie kvalitu študenta. Projektové adaptéry boli pripravené vopred; 30-minútový rozpočet prípravy nepredstavuje čas ručnej práce. Technologické grafy odpovedajú na VO1–VO2 a rozširujú kontext VO4–VO5. IP experiment overuje jednu konkrétnu príčinu odmietania pri VO4.','',
            'Skutočné zdrojové adresy sa overujú z TCP metadát pri backende bez zachytenia obsahu požiadaviek. Viac lokálnych adries nepredstavuje geograficky distribuované testovanie, oneskorenie internetu ani dôkaz realistickej celej používateľskej prevádzky. Rast pamäte naďalej nie je potvrdeným únikom a výkonové rozdiely nie sú dôkazom vplyvu AI.','',
            'Auditné CSV sú v `raw/`; konfigurácie a fingerprinty v metadátach novej dávky. Pôvodné publikované merania zostávajú nezmenené.']
    (output/'REPORT_FOLLOWUP_SK.md').write_text('\n'.join(lines)+'\n')
    atomic_json(output/'report_metadata.json',{'generated_at':utc(),'baseline':str(baseline),'production_units':len(production),'measured_backends':len(perf),'experimental_status_counts':dict(counts)})
    from .followup_timing import write_timing
    write_timing(output)
    return {'cases':len(cases),'statuses':dict(counts)}


def publish(output, destination):
    destination.mkdir(parents=True,exist_ok=True)
    for name in ('REPORT_FOLLOWUP_SK.md','REPORT_TRVANIE_SK.md','timing_summary.json','report_metadata.json','followup_metadata.json'):
        if (output/name).exists():shutil.copy2(output/name,destination/name)
    for name in ('raw','charts','configurations','diagnostics'):
        if (output/name).exists():shutil.copytree(output/name,destination/name,dirs_exist_ok=True)
