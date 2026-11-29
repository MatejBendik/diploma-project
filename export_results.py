"""Publish a curated snapshot; measurements and local outputs are never modified."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import unquote

from .paths import OUTPUT_ROOT, PROJECT_ROOT, RESULTS_ROOT

PROCESS_FILES = (
    'README_ANALYSIS.md', 'communication_code_link_estimates.csv',
    'communication_episodes.csv', 'cross_case_report.md', 'dataset_manifest.csv',
    'discovery_summary.txt', 'peer_eval_summary.csv', 'project_stack_summary.csv',
    'repo_metrics.csv', 'self_report_join.csv', 'student_case_profiles.md',
    'student_communication_profiles.csv', 'student_week_availability.csv',
    'weekly_code_churn.csv', 'weekly_summary_table.csv',
)
DOC_NAMES = ('PERFORMANCE_ANALYSIS_SK.md', 'TECHNICAL_ANALYSIS_NOTES_SK.md',
             'TOOL_ASSISTED_VALIDATION_SK.md', 'README_ANALYSIS.md')
LINK = re.compile(r'(!?\[[^\]]*\])\(([^)]+)\)')


def selection(outputs: Path) -> dict[Path, Path]:
    """Explicit categories keep caches, samples and checkpoint files out of Git."""
    selected = {}

    def add(source, destination):
        source = outputs / source
        if not source.is_file():
            raise FileNotFoundError(f'Missing result: {source}')
        selected[source.resolve()] = Path(destination)

    def group(source, destination, pattern):
        files = sorted((outputs / source).glob(pattern))
        files = [p for p in files if p.is_file()]
        if not files:
            raise FileNotFoundError(f'Missing results: {outputs / source / pattern}')
        for p in files:
            add(p.relative_to(outputs), Path(destination) / p.name)

    for lang in ('en', 'sk'):
        for name in PROCESS_FILES:
            add(f'{lang}/{name}', f'process/{lang}/{name}')
    for source, dest in (('docker_full_cohort_merged', 'technical'),
                         ('tool_assisted_full_cohort_merged', 'tool_assisted')):
        names = (('technical_project_units.csv', 'technical_execution_results.csv',
                  'technical_build_matrix.csv', 'technical_docker_environment_analysis.csv',
                  'technical_artifact_summary.csv', 'technical_code_quality.csv',
                  'technical_code_size_distribution.csv', 'technical_security_findings.csv')
                 if dest == 'technical' else ('tool_validation_units.csv',
                 'tool_validation_steps.csv', 'tool_validation_zap_alerts.csv'))
        for name in names:
            add(f'{source}/raw/{name}', f'{dest}/raw/{name}')
        group(f'{source}/charts', f'{dest}/charts', '*.png')
        group(f'{source}/charts', f'{dest}/charts', '*.md')
        for p in sorted((outputs / source / 'charts').glob('*.csv')):
            add(p.relative_to(outputs), f'{dest}/charts/{p.name}')
        if dest == 'technical':
            group(f'{source}/sk', f'{dest}/sk', '*.csv')
            for name in ('technical_artifact_report.md', 'technical_findings_sk.md', 'docker_batch_metadata.json'):
                add(f'{source}/{name}', f'{dest}/{name}')
        else:
            for name in ('tool_validation_findings_sk.md', 'tool_validation_metadata.json'):
                add(f'{source}/{name}', f'{dest}/{name}')
            for pattern in ('*.csv', '*.md', '*.png'):
                group(f'{source}/runtime_diagnostics', f'{dest}/runtime_diagnostics', pattern)
    source = 'performance_full_cohort'
    for name in ('performance_candidates.csv', 'performance_runs.csv', 'performance_metrics.csv',
                 'performance_resources.csv', 'performance_configurations.csv'):
        add(f'{source}/raw/{name}', f'performance/raw/{name}')
    for folder, patterns in (('charts', ('*.png', '*.md')), ('report_charts', ('*.png', '*.csv')),
                             ('configurations', ('*.json',))):
        for pattern in patterns:
            group(f'{source}/{folder}', f'performance/{folder}', pattern)
    for name in ('REPORT_DYNAMICKA_ANALYZA_SK.md', 'performance_metadata.json', 'active_run.json'):
        add(f'{source}/{name}', f'performance/{name}')
    # Optional, separately measured extension. Never merge it into the baseline CSVs.
    followup = outputs / 'performance_followup'
    if (followup / 'REPORT_FOLLOWUP_SK.md').is_file():
        for name in ('REPORT_FOLLOWUP_SK.md', 'REPORT_TRVANIE_SK.md', 'timing_summary.json', 'report_metadata.json', 'followup_metadata.json'):
            if (followup / name).is_file():
                add(f'performance_followup/{name}', f'performance_followup/{name}')
        for folder, pattern in (('raw','*.csv'),('charts','*.png'),('configurations','*.json'),
                                ('diagnostics','*.json'),('diagnostics','*.log')):
            for path in sorted((followup / folder).glob(pattern)):
                add(path.relative_to(outputs), Path('performance_followup') / folder / path.name)
    return selected


def portable_markdown(text: str, source: Path, target: Path, selected: dict[Path, Path],
                      destination: Path, outputs: Path) -> str:
    # Old reports may contain absolute paths from the original workstation.

    def rewrite(match):
        label, url = match.groups()
        if re.match(r'^(https?://|mailto:|#)', url):
            return match.group(0)
        url, marker, fragment = unquote(url.strip('<>')).partition('#')
        if Path(url).is_absolute() and '/outputs/' in url:
            resolved = (outputs / url.split('/outputs/', 1)[1]).resolve()
        elif Path(url).is_absolute() and '/performance/' in url:
            resolved = (PROJECT_ROOT / 'performance' / url.split('/performance/', 1)[1]).resolve()
        elif Path(url).is_absolute() and Path(url).name in DOC_NAMES:
            resolved = PROJECT_ROOT / 'docs' / Path(url).name
        else:
            resolved = (source.parent / url).resolve()
        # Account for a custom source outputs directory.
        try:
            resolved = (outputs / resolved.relative_to(OUTPUT_ROOT)).resolve()
        except ValueError:
            pass
        if resolved in selected:
            linked = destination / selected[resolved]
        elif resolved.name in DOC_NAMES and resolved.parent in (PROJECT_ROOT, PROJECT_ROOT / 'docs'):
            linked = PROJECT_ROOT / 'docs' / resolved.name
        elif resolved.is_relative_to(PROJECT_ROOT / 'performance') and resolved.is_file():
            linked = resolved
        else:
            return label.lstrip('!')[1:-1] + ' (lokálny podklad, mimo publikovaného výberu)'
        relative = Path(os.path.relpath(linked, (destination / target).parent)).as_posix()
        return f'{label}({relative}{marker}{fragment})'

    return LINK.sub(rewrite, text)


def export(outputs: Path = OUTPUT_ROOT, destination: Path = RESULTS_ROOT) -> dict:
    outputs, destination = outputs.resolve(), destination.resolve()
    if destination == outputs or destination.is_relative_to(outputs) or outputs.is_relative_to(destination):
        raise ValueError('Results destination and source outputs must be separate directories')
    # Validate the complete selection before touching an existing snapshot.
    selected = selection(outputs)
    if destination.exists() and any(destination.iterdir()) and not (destination / 'manifest.json').is_file():
        raise ValueError('Refusing to replace a non-empty directory without an export manifest')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.results-export-', dir=destination.parent) as tmp:
        stage = Path(tmp) / 'snapshot'
        stage.mkdir()
        entries = []
        for source, target in sorted(selected.items(), key=lambda pair: str(pair[1])):
            payload = source.read_bytes()
            published = (portable_markdown(payload.decode('utf-8'), source, target, selected,
                                          destination, outputs).encode('utf-8')
                         if source.suffix == '.md' else payload)
            path = stage / target
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(published)
            entries.append({'path': target.as_posix(), 'source': source.relative_to(outputs).as_posix(),
                            'source_sha256': hashlib.sha256(payload).hexdigest(),
                            'sha256': hashlib.sha256(published).hexdigest(), 'bytes': len(published)})
        manifest = {'version': 1, 'source_root': 'outputs/', 'files': entries}
        (stage / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
        followup_links = ('''- [Technologický kontext a IP experiment](performance_followup/REPORT_FOLLOWUP_SK.md) — 48 kontrolovaných behov, grafy a auditné agregácie.
- [Časový priebeh IP experimentu](performance_followup/REPORT_TRVANIE_SK.md) — skutočné časy, trvanie a opakované pokusy.
''' if any(target.parts[0] == 'performance_followup' for target in selected.values()) else '')
        (stage / 'README.md').write_text(('''# Publikované výsledky

Tento adresár je explicitný výber finálnych výsledkov, nie pracovný výstup pipeline.

- [Procesná analýza](process/sk/cross_case_report.md) — EN/SK tabuľky a reporty.
- [Technická analýza](technical/technical_findings_sk.md) — zlúčená Docker matrix.
- [Tool-assisted validácia](tool_assisted/tool_validation_findings_sk.md) — zlúčené výsledky a diagnostika.
- [Výkonová analýza](performance/REPORT_DYNAMICKA_ANALYZA_SK.md) — agregácie a grafy finálneho behu.
FOLLOWUP_LINKS

`manifest.json` mapuje každý publikovaný súbor na zdroj pod `outputs/` a uvádza
SHA-256 pôvodného aj publikovaného obsahu. CSV, JSON a obrázky sú bajtovo zhodné;
v Markdown sa upravujú iba odkazy. Nepublikované lokálne podklady sú označené textom.
Cache, pracovné kópie, logy, checkpointy, piloty a časové vzorky sa neexportujú.
Metadáta zachovávajú historické cesty a údaje pôvodného meracieho prostredia.

Obnova výberu z lokálnych finálnych výstupov: `python -m analysis.export_results`.
Export nahrádza tento spravovaný adresár; ručné úpravy patria do `docs/`.
''').replace('FOLLOWUP_LINKS\n', followup_links), encoding='utf-8')
        backup = Path(tmp) / 'previous'
        if destination.exists():
            destination.rename(backup)
        try:
            stage.rename(destination)
        except BaseException:
            if backup.exists():
                backup.rename(destination)
            raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=OUTPUT_ROOT)
    parser.add_argument('--output', type=Path, default=RESULTS_ROOT)
    args = parser.parse_args()
    manifest = export(args.input_dir, args.output)
    print(f"Published {len(manifest['files'])} files ({sum(f['bytes'] for f in manifest['files']) / 2**20:.1f} MiB)")


if __name__ == '__main__':
    main()
