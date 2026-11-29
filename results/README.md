# Publikované výsledky

Tento adresár je explicitný výber finálnych výsledkov, nie pracovný výstup pipeline.

- [Procesná analýza](process/sk/cross_case_report.md) — EN/SK tabuľky a reporty.
- [Technická analýza](technical/technical_findings_sk.md) — zlúčená Docker matrix.
- [Tool-assisted validácia](tool_assisted/tool_validation_findings_sk.md) — zlúčené výsledky a diagnostika.
- [Výkonová analýza](performance/REPORT_DYNAMICKA_ANALYZA_SK.md) — agregácie a grafy finálneho behu.
- [Technologický kontext a IP experiment](performance_followup/REPORT_FOLLOWUP_SK.md) — 48 kontrolovaných behov, grafy a auditné agregácie.
- [Časový priebeh IP experimentu](performance_followup/REPORT_TRVANIE_SK.md) — skutočné časy, trvanie a opakované pokusy.

`manifest.json` mapuje každý publikovaný súbor na zdroj pod `outputs/` a uvádza
SHA-256 pôvodného aj publikovaného obsahu. CSV, JSON a obrázky sú bajtovo zhodné;
v Markdown sa upravujú iba odkazy. Nepublikované lokálne podklady sú označené textom.
Cache, pracovné kópie, logy, checkpointy, piloty a časové vzorky sa neexportujú.
Metadáta zachovávajú historické cesty a údaje pôvodného meracieho prostredia.

Obnova výberu z lokálnych finálnych výstupov: `python -m analysis.export_results`.
Export nahrádza tento spravovaný adresár; ručné úpravy patria do `docs/`.
