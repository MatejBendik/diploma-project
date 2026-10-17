from __future__ import annotations

import argparse
import time
from pathlib import Path

from .run_tool_assisted_validation import build_report, load_checkpoints, write_outputs
from .tool_assisted_validation import write_json_atomic


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Merge disjoint tool-assisted validation shards.")
    parser.add_argument("--inputs", nargs="+", required=True, help="Shard output directories.")
    parser.add_argument("--output", required=True, help="Merged output directory.")
    parser.add_argument("--expected-units", type=int, default=0)
    return parser.parse_args()


def merge_shards(input_dirs: list[Path]) -> tuple[list[dict], list[dict], list[dict], dict[str, object]]:
    by_unit: dict[str, tuple[dict, list[dict], list[dict]]] = {}
    source_by_unit: dict[str, Path] = {}
    for input_dir in input_dirs:
        summaries, steps, alerts, _ = load_checkpoints(input_dir / "checkpoints")
        steps_by_unit: dict[str, list[dict]] = {}
        alerts_by_unit: dict[str, list[dict]] = {}
        for row in steps:
            steps_by_unit.setdefault(str(row.get("unit_id", "")), []).append(row)
        for row in alerts:
            alerts_by_unit.setdefault(str(row.get("unit_id", "")), []).append(row)
        for summary in summaries:
            unit_id = str(summary.get("unit_id", ""))
            if not unit_id:
                raise ValueError(f"Missing unit_id in {input_dir}")
            if unit_id in by_unit:
                raise ValueError(f"Unit {unit_id} occurs in both {source_by_unit[unit_id]} and {input_dir}")
            source_by_unit[unit_id] = input_dir
            by_unit[unit_id] = (summary, steps_by_unit.get(unit_id, []), alerts_by_unit.get(unit_id, []))

    summaries: list[dict] = []
    steps: list[dict] = []
    alerts: list[dict] = []
    for unit_id in sorted(by_unit):
        summary, unit_steps, unit_alerts = by_unit[unit_id]
        summaries.append(summary)
        steps.extend(unit_steps)
        alerts.extend(unit_alerts)
    metadata: dict[str, object] = {
        "version": 1,
        "source_shards": [str(path.resolve()) for path in input_dirs],
        "merged_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "completed_unit_count": len(summaries),
        "build_success_count": sum(1 for row in summaries if row.get("build_status") == "success"),
        "http_reachable_count": sum(1 for row in summaries if row.get("runtime_status") == "http_reachable"),
        "zap_completed_count": sum(1 for row in summaries if row.get("zap_status") == "completed"),
    }
    return summaries, steps, alerts, metadata


def main() -> None:
    args = parse_args()
    input_dirs = [Path(item).resolve() for item in args.inputs]
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries, steps, alerts, metadata = merge_shards(input_dirs)
    expected = max(0, args.expected_units)
    metadata["expected_unit_count"] = expected or None
    metadata["complete"] = not expected or len(summaries) == expected
    write_outputs(output_dir, summaries, steps, alerts)
    write_json_atomic(output_dir / "tool_validation_metadata.json", metadata)
    (output_dir / "tool_validation_findings_sk.md").write_text(
        build_report(summaries, steps, alerts, 0), encoding="utf-8"
    )
    print(
        f"Merged {len(input_dirs)} shards: completed={len(summaries)}, "
        f"expected={expected or 'unspecified'}, output={output_dir}",
        flush=True,
    )
    if expected and len(summaries) != expected:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
