# Časový priebeh výkonového experimentu

Aktualizované: 29. 10. 2026 08:16:02 CET. Stav: **completed**. Časy sú v pásme Europe/Bratislava; auditné CSV a JSON uchovávajú UTC.

| Udalosť alebo interval | Hodnota |
|---|---|
| Spustenie aktuálneho riadiaceho procesu | 28. 10. 2026 21:45:58 CET |
| Začiatok schváleného pilota | 28. 10. 2026 21:46:00 CET |
| Koniec schváleného pilota | 28. 10. 2026 22:00:12 CET |
| Trvanie schváleného pilota vrátane opakovaní | 0 h 14 min 13 s |
| Začiatok hlavnej matice | 28. 10. 2026 22:00:13 CET |
| Skutočný koniec hlavnej matice | 29. 10. 2026 02:16:03 CET |
| Doterajšie / konečné trvanie hlavnej matice | 4 h 15 min 50 s |
| Doterajšie / konečné trvanie aktuálneho kontroléra | 4 h 30 min 05 s |
| Platné merania hlavnej matice | 48 / 48 |
| Zaznamenané pokusy hlavnej matice vrátane rozpracovaných | 50 |
| Neplatné alebo obmedzené pokusy hlavnej matice | 2 |
| Čas ukončených neplatných alebo obmedzených pokusov | 0 h 10 min 15 s |
| Medián celkového trvania platného pokusu | 0 h 05 min 06 s |
| Najkratší – najdlhší platný pokus | 0 h 05 min 04 s – 0 h 05 min 09 s |
| Súčet plánovaných záťažových okien platných behov | 2 h 24 min 00 s |
| Záťažové okná celej plánovanej matice (48 × 180 s) | 2 h 24 min 00 s |
| Odhad zostávajúceho času bez ďalších opakovaní | — |
| Odhad dokončenia; nejde o skutočný koniec | — |

Celkové trvanie pokusu zahŕňa prípravu a štart Docker kontajnerov, autentifikáciu, synchronizačný predstih, pokoj, rozohriatie, záťaž, dokončenie požiadaviek, zber výsledkov a upratanie. Nie je totožné so 180 sekundami meranej záťaže. Súčet plánovaných záťažových okien je údaj o protokole, nie samostatne nameraný procesorový čas.

Odhad konca vychádza z mediánu trvania doterajších platných pokusov a odpočítava čas už strávený v aktívnom pokuse. Nezahŕňa budúce opakovania, prerušenia ani spomalenie hostiteľa. Po skončení sa odhad nahradí skutočným koncom a konečným trvaním.

Pokusy sa identifikujú z časovej značky time.time_ns() v názve pracovného priečinka; koniec sa preberá z completed_at v checkpointe po uprataní. Pri chýbajúcom checkpointe sa koniec neodhaduje z času zmeny súboru. Staršie diagnostické piloty nie sú súčasťou schváleného pilota. Súčet trvaní pokusov nezahŕňa prestávky medzi nimi, zatiaľ čo trvanie celej dávky ich zahŕňa.

Jednotlivé pokusy a plánované hranice fáz sú v `raw/experiment_timing.csv`, strojový súhrn v `timing_summary.json`.

Prvý zaznamenaný štart v tomto výstupnom priečinku: 28. 10. 2026 21:34:23 CET. Táto historická značka môže zahŕňať starší diagnostický štart a neoznačuje začiatok aktuálneho protokolu.
