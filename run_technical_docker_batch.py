from __future__ import annotations

import argparse
import csv
import json
import os
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Sequence

from .paths import OUTPUT_ROOT, add_data_root, data_root
from .localization import CSV_SCHEMAS, localize_rows, localize_value
from .technical_artifact_analysis import analyze_technical_artifacts, build_technical_artifact_report
from .utils import discover_student_ids, write_csv, write_text


TECHNICAL_OUTPUTS = [
    "technical_project_units.csv",
    "technical_execution_results.csv",
    "technical_docker_environment_analysis.csv",
    "technical_build_matrix.csv",
    "technical_code_quality.csv",
    "technical_code_size_distribution.csv",
    "technical_security_findings.csv",
    "technical_artifact_summary.csv",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Docker-first technical artifact analysis in checkpointed batches.")
    parser.add_argument("--limit", type=int, default=10, help="Number of discovered students to process.")
    parser.add_argument("--all", action="store_true", help="Process the complete discovered cohort.")
    parser.add_argument("--students", default="", help="Comma-separated student IDs. Overrides --limit when provided.")
    add_data_root(parser)
    parser.add_argument("--output", type=Path, default=OUTPUT_ROOT / "docker_batch_10", help="Output directory for batch artifacts.")
    parser.add_argument(
        "--from-checkpoint",
        action="store_true",
        help="Reuse selected_students from the output directory metadata.",
    )
    parser.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Resume from completed per-student checkpoints in the output directory (default: enabled).",
    )
    parser.add_argument(
        "--stop-on-error",
        action="store_true",
        help="Stop the cohort run after a student-level error instead of recording it and continuing.",
    )
    return parser.parse_args()


def selected_students(root: Path, args: argparse.Namespace) -> tuple[str, ...]:
    all_students = discover_student_ids(root)
    if args.from_checkpoint:
        metadata = read_checkpoint_metadata(root / args.output)
        checkpoint_students = metadata.get("selected_students", [])
        if not isinstance(checkpoint_students, list) or not checkpoint_students:
            raise ValueError("Checkpoint does not contain a non-empty selected_students list")
        requested = {str(item).lower() for item in checkpoint_students}
        return tuple(student for student in all_students if student.lower() in requested)
    if args.students.strip():
        requested = {item.strip().lower() for item in args.students.split(",") if item.strip()}
        return tuple(student for student in all_students if student.lower() in requested)
    if args.all or args.limit <= 0:
        return tuple(all_students)
    return tuple(all_students[: args.limit])


def empty_rows() -> dict[str, list[dict[str, object]]]:
    return {filename: [] for filename in TECHNICAL_OUTPUTS}


def read_checkpoint_rows(output_dir: Path) -> dict[str, list[dict[str, object]]]:
    rows_by_file = empty_rows()
    raw_dir = output_dir / "raw"
    for filename in TECHNICAL_OUTPUTS:
        path = raw_dir / filename
        if not path.exists():
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            rows_by_file[filename] = [dict(row) for row in csv.DictReader(handle)]
    return rows_by_file


def read_checkpoint_metadata(output_dir: Path) -> dict[str, object]:
    path = output_dir / "docker_batch_metadata.json"
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def completed_students(metadata: dict[str, object]) -> set[str]:
    completed: set[str] = set()
    entries = metadata.get("students", [])
    if not isinstance(entries, list):
        return completed
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        status = str(entry.get("status", "completed"))
        student_id = str(entry.get("student_id", ""))
        if student_id and status == "completed":
            completed.add(student_id)
    return completed


def remove_student_rows(rows_by_file: dict[str, list[dict[str, object]]], student_id: str) -> None:
    for filename, rows in rows_by_file.items():
        rows_by_file[filename] = [row for row in rows if str(row.get("student_id")) != student_id]


def write_json_atomic(path: Path, payload: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def append_student_rows(target: dict[str, list[dict[str, object]]], result: tuple[object, ...]) -> None:
    (
        unit_rows,
        execution_rows,
        docker_environment_rows,
        docker_matrix_rows,
        code_quality_rows,
        code_size_distribution_rows,
        security_rows,
        artifact_summary_rows,
        _technical_report,
    ) = result
    target["technical_project_units.csv"].extend(unit_rows)  # type: ignore[arg-type]
    target["technical_execution_results.csv"].extend(execution_rows)  # type: ignore[arg-type]
    target["technical_docker_environment_analysis.csv"].extend(docker_environment_rows)  # type: ignore[arg-type]
    target["technical_build_matrix.csv"].extend(docker_matrix_rows)  # type: ignore[arg-type]
    target["technical_code_quality.csv"].extend(code_quality_rows)  # type: ignore[arg-type]
    target["technical_code_size_distribution.csv"].extend(code_size_distribution_rows)  # type: ignore[arg-type]
    target["technical_security_findings.csv"].extend(security_rows)  # type: ignore[arg-type]
    target["technical_artifact_summary.csv"].extend(artifact_summary_rows)  # type: ignore[arg-type]


def write_outputs(output_dir: Path, rows_by_file: dict[str, list[dict[str, object]]]) -> None:
    raw_dir = output_dir / "raw"
    sk_dir = output_dir / "sk"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sk_dir.mkdir(parents=True, exist_ok=True)
    for filename, rows in rows_by_file.items():
        fieldnames = CSV_SCHEMAS[filename]
        raw_path = raw_dir / filename
        raw_temporary = raw_path.with_suffix(raw_path.suffix + ".tmp")
        write_csv(raw_temporary, rows, fieldnames)
        raw_temporary.replace(raw_path)
        sk_fieldnames, sk_rows = localize_rows(rows, fieldnames, "sk")
        sk_path = sk_dir / filename
        sk_temporary = sk_path.with_suffix(sk_path.suffix + ".tmp")
        write_csv(sk_temporary, sk_rows, sk_fieldnames)
        sk_temporary.replace(sk_path)


def percent(part: int, whole: int) -> str:
    return "0.0%" if whole == 0 else f"{part / whole * 100:.1f}%"


def count_units_with_step(rows: Sequence[dict[str, object]], step: str, *, status: str | None = None, attempted: bool = False) -> int:
    matching = [row for row in rows if row.get("step") == step]
    if attempted:
        matching = [row for row in matching if row.get("status") not in {"not_run", "tool_missing"}]
    if status is not None:
        matching = [row for row in matching if row.get("status") == status]
    return len({str(row.get("unit_id")) for row in matching})


def build_findings_report(
    output_dir: Path,
    students: Sequence[str],
    rows_by_file: dict[str, list[dict[str, object]]],
    duration_seconds: float,
) -> str:
    units = rows_by_file["technical_project_units.csv"]
    execution_rows = rows_by_file["technical_execution_results.csv"]
    docker_matrix_rows = rows_by_file["technical_build_matrix.csv"]
    docker_environment_rows = rows_by_file["technical_docker_environment_analysis.csv"]
    quality_rows = rows_by_file["technical_code_quality.csv"]
    security_rows = rows_by_file["technical_security_findings.csv"]

    units_by_student: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in units:
        units_by_student[str(row["student_id"])].append(row)
    exec_by_unit: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in execution_rows:
        exec_by_unit[str(row["unit_id"])].append(row)
    matrix_by_unit: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in docker_matrix_rows:
        matrix_by_unit[str(row["unit_id"])].append(row)
    quality_by_unit = {str(row["unit_id"]): row for row in quality_rows}
    sec_by_student: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in security_rows:
        sec_by_student[str(row["student_id"])].append(row)

    unit_count = len(units)
    build_config = sum(1 for row in units if row.get("has_build_config") == "yes")
    build_attempted = count_units_with_step(execution_rows, "build", attempted=True)
    build_success = count_units_with_step(execution_rows, "build", status="success")
    lint_config = sum(1 for row in units if row.get("has_lint_config") == "yes")
    lint_success = count_units_with_step(execution_rows, "lint", status="success")
    test_config = sum(1 for row in units if row.get("has_test_config") == "yes")
    test_success = count_units_with_step(execution_rows, "test", status="success")
    runtime_success = count_units_with_step(execution_rows, "runtime", status="success")

    missing_unit_students = [student for student in students if not units_by_student.get(student)]
    ecosystem_counter = Counter(str(row.get("ecosystem")) for row in units)
    failure_counter = Counter(
        str(row.get("failure_category"))
        for row in execution_rows
        if row.get("failure_category") not in {"", "none", None} and row.get("status") not in {"success", "not_run"}
    )
    step_status_counter = Counter((str(row.get("step")), str(row.get("status"))) for row in execution_rows)
    security_type_counter = Counter(str(row.get("finding_type")) for row in security_rows)
    security_students = sorted(sec_by_student)
    dockerfile_present = sum(1 for row in docker_environment_rows if row.get("dockerfile_present") == "yes")
    dockerfile_disabled = sum(1 for row in docker_environment_rows if row.get("dockerfile_build_failure_category") == "dockerfile_build_disabled")
    compose_present = sum(1 for row in docker_environment_rows if row.get("docker_compose_present") == "yes")
    compose_success = sum(1 for row in docker_environment_rows if row.get("compose_check_status") == "success")
    matrix_attempted = sum(1 for row in docker_environment_rows if row.get("container_matrix_attempted") == "yes")
    matrix_success = sum(1 for row in docker_environment_rows if int(row.get("container_matrix_success_count") or 0) > 0)

    lines = [
        f"# {output_dir.name} - technické zistenia",
        "",
        "## Rozsah behu",
        f"- Dátum behu: {time.strftime('%Y-%m-%d %H:%M:%S')}.",
        f"- Vybraní študenti: {'; '.join(students)}.",
        "- Režim: `PSI_TECH_EXECUTION_BACKEND=docker`, `PSI_TECH_DOCKERFILE_BUILD=0`.",
        f"- Kumulatívny čas spracovania študentov: {duration_seconds:.1f} s.",
        f"- Detegované projektové jednotky: {unit_count}.",
        f"- Študenti bez detegovanej projektovej jednotky: {len(missing_unit_students)} ({'; '.join(missing_unit_students) or 'žiadni'}).",
        "",
        "## Súhrn build/test/lint/runtime",
        f"- Jednotky s build/check konfiguráciou: {build_config} z {unit_count} ({percent(build_config, unit_count)}).",
        f"- Build/check reálne spustený v kontajneri: {build_attempted}; úspešný aspoň v jednom prostredí: {build_success} ({percent(build_success, build_attempted)} zo spustených).",
        f"- Jednotky s lint konfiguráciou: {lint_config}; lint úspešný aspoň v jednom prostredí: {lint_success}.",
        f"- Jednotky s test konfiguráciou: {test_config}; testy úspešné aspoň v jednom prostredí: {test_success}.",
        f"- Runtime smoke úspešný aspoň v jednom prostredí: {runtime_success}.",
        "",
        "## Ekosystémy v dávke",
    ]
    for ecosystem, count in ecosystem_counter.most_common():
        lines.append(f"- {localize_value('ecosystem', ecosystem, 'sk')}: {count}")

    lines.extend(
        [
            "",
            "## Docker pripravenosť a štandardizovaný matrix",
            f"- Dockerfile bol detegovaný pri {dockerfile_present} jednotkách; samotný `docker build` podľa Dockerfile bol v tomto behu zámerne vypnutý (`PSI_TECH_DOCKERFILE_BUILD=0`) pri {dockerfile_disabled} z nich.",
            f"- Docker Compose súbor bol detegovaný pri {compose_present} jednotkách; `docker compose config` prešiel pri {compose_success}. Compose build sa v tejto dávke nepúšťal.",
            f"- Štandardizovaný kontajnerový matrix sa spustil pri {matrix_attempted} jednotkách; aspoň jedno build/check prostredie prešlo pri {matrix_success}.",
            "- Dockerfile/Compose prítomnosť preto interpretujem ako pripravenosť alebo infraštruktúrny signál, nie ako dôkaz, že sa aplikácia kompletne úspešne zbuildovala.",
        ]
    )

    lines.extend(["", "## Najčastejšie kategórie zlyhaní"])
    if failure_counter:
        for failure, count in failure_counter.most_common(10):
            lines.append(f"- {localize_value('failure_category', failure, 'sk')}: {count}")
    else:
        lines.append("- Bez zachytených zlyhaní v execution krokoch.")

    lines.extend(["", "## Stav podľa krokov"])
    for (step, status), count in sorted(step_status_counter.items()):
        lines.append(f"- {localize_value('step', step, 'sk')} / {localize_value('status', status, 'sk')}: {count}")

    lines.extend(["", "## Detail podľa študenta"])
    for student in students:
        student_units = units_by_student.get(student, [])
        lines.append(f"### {student}")
        if not student_units:
            lines.append("- Projektová jednotka nebola detegovaná podľa technických markerov.")
            continue
        for unit in student_units:
            unit_id = str(unit["unit_id"])
            unit_exec = exec_by_unit.get(unit_id, [])
            unit_matrix = matrix_by_unit.get(unit_id, [])
            build_rows = [row for row in unit_matrix if row.get("step") == "build"] or [row for row in unit_exec if row.get("step") == "build"]
            lint_rows = [row for row in unit_matrix if row.get("step") == "lint"]
            test_rows = [row for row in unit_matrix if row.get("step") == "test"]
            runtime_rows = [row for row in unit_matrix if row.get("step") == "runtime"]
            audit_rows = [row for row in unit_matrix if row.get("step") == "security_audit"]
            build_success_envs = sorted({str(row.get("environment")) for row in build_rows if row.get("status") == "success"})
            build_failures = Counter(
                str(row.get("failure_category"))
                for row in build_rows
                if row.get("status") not in {"success", "not_run"}
            ).most_common(3)
            q = quality_by_unit.get(unit_id, {})
            lines.append(
                f"- `{unit_id}` ({localize_value('ecosystem', unit.get('ecosystem'), 'sk')}): "
                f"build_config={localize_value('has_build_config', unit.get('has_build_config'), 'sk')}, "
                f"testy={localize_value('has_test_config', unit.get('has_test_config'), 'sk')}, "
                f"lint={localize_value('has_lint_config', unit.get('has_lint_config'), 'sk')}, "
                f"Dockerfile={localize_value('dockerfile_present', unit.get('dockerfile_present'), 'sk')}, "
                f"Compose={localize_value('docker_compose_present', unit.get('docker_compose_present'), 'sk')}, "
                f"LOC={q.get('total_source_loc', 0)}, test_files={q.get('test_file_count', 0)}."
            )
            if build_success_envs:
                lines.append(f"  Build/check prešiel v prostredí: {'; '.join(build_success_envs)}.")
            elif build_rows:
                rendered = "; ".join(
                    f"{localize_value('failure_category', key, 'sk')}:{count}" for key, count in build_failures
                ) or "bez detailu"
                lines.append(f"  Build/check neprešiel; hlavné zlyhania: {rendered}.")
            else:
                lines.append("  Build/check sa nespustil alebo jednotka nemá vhodné kontajnerové prostredie.")
            if lint_rows:
                lines.append(
                    "  Lint: "
                    + "; ".join(
                        f"{row.get('environment', '')}/{localize_value('status', row.get('status'), 'sk')}/{localize_value('failure_category', row.get('failure_category'), 'sk')}"
                        for row in lint_rows[:4]
                    )
                    + "."
                )
            if test_rows:
                lines.append(
                    "  Testy: "
                    + "; ".join(
                        f"{row.get('environment', '')}/{localize_value('status', row.get('status'), 'sk')}/{localize_value('failure_category', row.get('failure_category'), 'sk')}"
                        for row in test_rows[:4]
                    )
                    + "."
                )
            if runtime_rows:
                runtime_success_envs = sorted(
                    {
                        str(row.get("environment"))
                        for row in matrix_by_unit.get(unit_id, [])
                        if row.get("step") == "runtime" and row.get("status") == "success"
                    }
                )
                lines.append(f"  Runtime smoke úspešný v: {'; '.join(runtime_success_envs) or 'žiadnom prostredí'}.")
            if audit_rows:
                audit_failures = Counter(str(row.get("failure_category")) for row in audit_rows if row.get("status") != "success")
                if audit_failures:
                    lines.append(
                        "  Dependency audit: "
                        + "; ".join(
                            f"{localize_value('failure_category', key, 'sk')}:{count}" for key, count in audit_failures.most_common()
                        )
                        + "."
                    )
                else:
                    lines.append("  Dependency audit: bez nájdených zraniteľností v auditovanom Node lockfile.")

    lines.extend(["", "## Bezpečnostné signály"])
    lines.append(f"- Statický security scan našiel {len(security_rows)} redaktovaných nálezov u {len(security_students)} študentov.")
    for finding_type, count in security_type_counter.most_common():
        lines.append(f"- {localize_value('finding_type', finding_type, 'sk')}: {count}")
    if security_students:
        lines.append(f"- Študenti s nálezmi: {'; '.join(security_students)}.")

    lines.extend(
        [
            "",
            "## Metodická interpretácia",
            "- Tento batch ukazuje Docker-first technické overenie vybranej vzorky alebo kohorty. Kontajnerový režim eliminuje časť kategórie `tool_missing` spôsobenej lokálnym notebookom.",
            "- Ak build zlyhá v príslušnom Docker image, je to silnejší signál problému v projekte, konfigurácii alebo závislostiach než pri lokálnom runneri bez potrebného nástroja.",
            "- Runtime smoke stále nie je plnohodnotné UI/end-to-end testovanie. Znamená iba, že proces v krátkom intervale nespadol okamžite.",
            "- `npm audit --json` je dependency audit pre Node projekty, nie dynamické bezpečnostné testovanie bežiacej aplikácie.",
            "",
            "## Výstupy",
            "- `raw/`: nelokalizované CSV s internými hodnotami.",
            "- `sk/`: slovenské lokalizované CSV.",
            "- `technical_artifact_report.md`: technický report vygenerovaný rovnakou reportovacou funkciou ako hlavný pipeline.",
        ]
    )
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    args = parse_args()
    root = data_root(args.data_root)
    output_dir = Path(args.output).expanduser().resolve()
    args.output = output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("PSI_TECH_EXECUTION_BACKEND", "docker")
    os.environ.setdefault("PSI_TECH_DOCKERFILE_BUILD", "0")

    students = selected_students(root, args)
    previous_metadata = read_checkpoint_metadata(output_dir) if args.resume else {}
    rows_by_file = read_checkpoint_rows(output_dir) if args.resume else empty_rows()
    done = completed_students(previous_metadata)
    previous_entries = previous_metadata.get("students", [])
    metadata_entries = list(previous_entries) if isinstance(previous_entries, list) else []
    metadata: dict[str, object] = {
        "selected_students": list(students),
        "students": metadata_entries,
        "execution_backend": os.environ["PSI_TECH_EXECUTION_BACKEND"],
        "dockerfile_build_enabled": os.environ["PSI_TECH_DOCKERFILE_BUILD"],
        "resumed": bool(args.resume and previous_metadata),
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    started = time.monotonic()

    print(f"Selected students: {', '.join(students)}", flush=True)
    print(f"Output directory: {output_dir}", flush=True)
    if done:
        print(f"Resume checkpoint: {len(done)} completed students will be skipped", flush=True)
    for index, student in enumerate(students, start=1):
        if student in done:
            print(f"[{index}/{len(students)}] {student}: skipped (checkpoint completed)", flush=True)
            continue
        student_started = time.monotonic()
        print(f"[{index}/{len(students)}] {student}: start", flush=True)
        metadata_entries = [entry for entry in metadata_entries if not isinstance(entry, dict) or entry.get("student_id") != student]
        remove_student_rows(rows_by_file, student)
        try:
            result = analyze_technical_artifacts(root, [student])
            append_student_rows(rows_by_file, result)
            write_outputs(output_dir, rows_by_file)
            duration = round(time.monotonic() - student_started, 3)
            student_units = len(result[0])  # type: ignore[arg-type]
            metadata_entries.append(
                {
                    "student_id": student,
                    "status": "completed",
                    "duration_seconds": duration,
                    "unit_count": student_units,
                }
            )
            print(f"[{index}/{len(students)}] {student}: done in {duration:.1f}s, units={student_units}", flush=True)
        except Exception as exc:  # Keep a cohort run alive after a malformed individual submission.
            duration = round(time.monotonic() - student_started, 3)
            metadata_entries.append(
                {
                    "student_id": student,
                    "status": "error",
                    "duration_seconds": duration,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:1000],
                    "traceback_tail": traceback.format_exc()[-4000:],
                }
            )
            print(f"[{index}/{len(students)}] {student}: ERROR after {duration:.1f}s: {exc}", flush=True)
            if args.stop_on_error:
                metadata["students"] = metadata_entries
                write_json_atomic(output_dir / "docker_batch_metadata.json", metadata)
                raise
        metadata["students"] = metadata_entries
        write_json_atomic(output_dir / "docker_batch_metadata.json", metadata)

    total_duration = round(time.monotonic() - started, 3)
    metadata["duration_seconds"] = total_duration
    metadata["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    metadata["completed_student_count"] = len(completed_students(metadata))
    metadata["error_student_count"] = sum(
        1 for entry in metadata_entries if isinstance(entry, dict) and entry.get("status") == "error"
    )
    write_json_atomic(output_dir / "docker_batch_metadata.json", metadata)

    technical_report = build_technical_artifact_report(
        rows_by_file["technical_project_units.csv"],
        rows_by_file["technical_execution_results.csv"],
        rows_by_file["technical_docker_environment_analysis.csv"],
        rows_by_file["technical_build_matrix.csv"],
        rows_by_file["technical_artifact_summary.csv"],
        rows_by_file["technical_security_findings.csv"],
    )
    write_text(output_dir / "technical_artifact_report.md", technical_report)
    write_text(output_dir / "technical_findings_sk.md", build_findings_report(output_dir, students, rows_by_file, total_duration))
    print(f"Batch complete in {total_duration:.1f}s", flush=True)


if __name__ == "__main__":
    main()
