from __future__ import annotations

import argparse
import time
from pathlib import Path

from .run_technical_docker_batch import (
    TECHNICAL_OUTPUTS,
    build_findings_report,
    completed_students,
    empty_rows,
    read_checkpoint_metadata,
    read_checkpoint_rows,
    write_json_atomic,
    write_outputs,
)
from .technical_artifact_analysis import build_technical_artifact_report
from .utils import write_text


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Merge disjoint checkpointed Docker analysis batches.")
    parser.add_argument("--inputs", nargs="+", required=True, help="Batch output directories to merge.")
    parser.add_argument("--output", required=True, help="Final merged output directory.")
    return parser.parse_args()


def merge_batches(input_dirs: list[Path]) -> tuple[dict[str, list[dict[str, object]]], dict[str, object]]:
    merged_rows = empty_rows()
    entries_by_student: dict[str, dict[str, object]] = {}
    source_by_student: dict[str, Path] = {}
    source_batches: list[str] = []

    for input_dir in input_dirs:
        metadata = read_checkpoint_metadata(input_dir)
        rows_by_file = read_checkpoint_rows(input_dir)
        source_batches.append(str(input_dir.resolve()))

        entries = metadata.get("students", [])
        if isinstance(entries, list):
            for entry in entries:
                if not isinstance(entry, dict) or not entry.get("student_id"):
                    continue
                student_id = str(entry["student_id"])
                previous_source = source_by_student.get(student_id)
                if previous_source is not None and previous_source != input_dir:
                    raise ValueError(
                        f"Student {student_id} occurs in both {previous_source} and {input_dir}"
                    )
                source_by_student[student_id] = input_dir
                entries_by_student[student_id] = dict(entry)

        for filename in TECHNICAL_OUTPUTS:
            for row in rows_by_file[filename]:
                student_id = str(row.get("student_id", ""))
                if not student_id:
                    raise ValueError(f"Missing student_id in {input_dir / 'raw' / filename}")
                merged_rows[filename].append(row)

    ordered_entries = [entries_by_student[key] for key in sorted(entries_by_student)]
    cumulative_duration = round(
        sum(float(entry.get("duration_seconds", 0) or 0) for entry in ordered_entries),
        3,
    )
    metadata: dict[str, object] = {
        "selected_students": sorted(entries_by_student),
        "students": ordered_entries,
        "source_batches": source_batches,
        "merged_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "cumulative_student_duration_seconds": cumulative_duration,
    }
    metadata["completed_student_count"] = len(completed_students(metadata))
    metadata["error_student_count"] = sum(1 for entry in ordered_entries if entry.get("status") == "error")
    return merged_rows, metadata


def main() -> None:
    args = parse_args()
    input_dirs = [Path(item).resolve() for item in args.inputs]
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    rows_by_file, metadata = merge_batches(input_dirs)
    write_outputs(output_dir, rows_by_file)
    write_json_atomic(output_dir / "docker_batch_metadata.json", metadata)

    technical_report = build_technical_artifact_report(
        rows_by_file["technical_project_units.csv"],
        rows_by_file["technical_execution_results.csv"],
        rows_by_file["technical_docker_environment_analysis.csv"],
        rows_by_file["technical_build_matrix.csv"],
        rows_by_file["technical_artifact_summary.csv"],
        rows_by_file["technical_security_findings.csv"],
    )
    students = [str(item) for item in metadata["selected_students"]]  # type: ignore[index]
    duration = float(metadata["cumulative_student_duration_seconds"])
    write_text(output_dir / "technical_artifact_report.md", technical_report)
    write_text(output_dir / "technical_findings_sk.md", build_findings_report(output_dir, students, rows_by_file, duration))
    print(
        f"Merged {len(input_dirs)} batches: completed={metadata['completed_student_count']}, "
        f"errors={metadata['error_student_count']}, output={output_dir}",
        flush=True,
    )


if __name__ == "__main__":
    main()
