# README_ANALYSIS

## Rozsah
- Tento pipeline analyzuje celú objavenú anonymizovanú kohortu: 159 študentských priečinkov.
- Študentské priečinky sú zahrnuté vtedy, keď názov priečinka zodpovedá anonymizovanému päťpísmenovému ID.
- Analyticky kod ma koren v `analysis/`; zdrojove data sa ocakavaju o jeden priecinok vyssie.
- Dvojjazycne exporty sa zapisuju do `analysis/outputs/en/` a `analysis/outputs/sk/`.

## Vstupy
- `anonymized_repos/<student_id>/artifacts/` ako dokaz o repozitari a strukture projektu.
- `anonymized_repos/<student_id>/genai/` pre tyzdenne sumare, komunikacne logy a doplnkove tyzdenne subory.
- `GenAI SE Data Anonymized.csv` pre self-report/dotaznikove data.
- `GenAI in SE Data Testing.csv` pre peer evaluation data.

## Mapovanie ID
- Identifikatory studentov sa sparuju case-insensitive a pouzivaju sa iba anonymizovane ID.
- Pre self-report sa pouziva stlpec `Meno`.
- Pre peer evaluation sa pouzivaju stlpce s ID hodnotitela a hodnoteneho projektu.
- Emailove a ine osobne stlpce sa vo vystupoch vedome ignoruju.

## Predpoklady
- Tyzdenne priecinky sa normalizuju z `genai/<week>/` na integer tyzdne 1-12, ak nazov priecinka zodpoveda `01`-`12`.
- Summary a communication subory sa rozpoznavaju podla nazvovych hintov a pri premenovanych textovych suboroch aj podla jednoduchych obsahovych hintov.
- Ostatne textove subory v `genai/<week>/` sa beru ako doplnkove tyzdenne dokazy, pokial nejde zjavne o obrazky.
- Nizkourovnove `.git` internals a OS bordel ako `.DS_Store` su z manifestu vylucene, lebo nejde o analyticky zmysluplne zdrojove data.
- Segmentacia epizod, kodovanie stylu promptov, detekcia loopov a triangulacne labely su heuristicke a zamerne konzervativne.
- Git LoC/churn sa spolahlivo priraduje ku commit tyzdnom; priradenie ku promptom sa exportuje iba ako tyzdenny odhad.
- Raw ukazky promptov sa neexportuju; komunikacne vystupy obsahuju len analyticke labely a kompaktne metadata.

## Chybajuce data a nepravidelnosti
- Chybajuce zhody v self-report CSV: aaagw; erhwi; hmdbd; hqdnm; jmqyh; kopry; lodby; qqvrv; snpws; sudcy; ttnpe; yzrnu.
- Repozitare bez pouzitelnej git historie: lodby; lvxdh.
- Pripady s aspon jednym velmi slabym alebo prazdnym sumarom: aaagw; aejxc; agjdy; ahujk; apzpq; awjso; bfmth; bjblc; blvvf; bmppf; bseru; cevll; cgcqo; cgelk; ckbyz; clfnk; clovn; cmkmy; csgyn; cuqve; dchho; dlpzo; dmtkz; enskr; erhwi; evjii; eyqio; fcmjm; fmalk; fqmux; fvomf; fxlou; fxuuw; gczuo; goxhb; gpwdw; gvrnb; gxuli; gzqal; hbmhy; hgjkg; hjcjh; hllit; hmdbd; htugu; hxfug; icuan; ihvjt; ihxhi; iktds; imwio; ipekm; iteqa; izinb; jazbq; jeczt; jmqyh; jnmnx; joymj; jsiyj; kcetx; klvvd; kopry; koxgm; krkrw; kuimx; kzrop; lhyck; lkoid; lodby; lqxfx; lsssv; luuqi; mavje; mfsvk; miltg; mmqgv; mmujz; mnocs; moipd; mthwc; ndtpx; nerpn; ngfbr; nljbj; nqfor; nuqqr; nxcwy; oitgh; okqet; ougan; oxitr; oyayb; pcwlh; pfnme; ptvwh; qfhte; qqvrv; qsjiy; rlijm; rqrgu; sgzez; snpws; sqmza; sudcy; syunn; tmlcf; ttnpe; twoqv; udmsz; uecvn; ufvaq; uuxdj; uysha; uzfms; vjpfo; vnpmw; wfxmw; whxji; wjelf; womni; wppqg; wvgle; xdgnj; xhfrf; xmaxu; xouwa; ybjay; yepth; yjuaa; yveoz; ywegw; yxtic; yzrnu; zeawr; zisff; zkjuv; zpbdi; zpeqr; zzzuo.
- Niektore tyzdne obsahuju viac komunikacnych suborov, doplnkove poznamky, review subory, obrazky alebo dizajnove artefakty namiesto jedneho uniformneho exportu.

## Limity
- Pipeline nepouziva surovu dlzku chatu ani pocet sprav ako proxy pre ucenie alebo produktivitu.
- Vystupy preferuju transparentnost a null hodnoty pred nasilnou interpretaciou tam, kde su dokazy slabe alebo nejednoznacne.
- Analyza repozitarovych artifaktov vie naznacit vyvojove vzorce, ale nevie dokazat, ze konkretny finalny kus kodu vznikol z konkretnej AI interakcie.
- Prepojenie promptov a LoC treba citat ako odhad temporalnej blizkosti, nie kauzalny dokaz.
- Peer evaluation sumare su externe dojmy z kratkeho testovania a maju byt triangulovane s procesnymi a artifaktovymi dokazmi.

## Ako pipeline spustit znovu
```bash
python3 -m analysis.run_pipeline
```
- Vygenerovane vystupy sa zapisuju do `analysis/outputs/en/` a `analysis/outputs/sk/`.
