from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from collections import Counter
from pathlib import Path

from .paths import OUTPUT_ROOT, add_data_root, data_root
from .tool_assisted_validation import (
    ALERT_FIELDS,
    STEP_FIELDS,
    UNIT_FIELDS,
    ValidationConfig,
    read_inventory,
    risk_counts,
    run_command,
    validate_unit,
    write_csv_atomic,
    write_json_atomic,
)


ECOSYSTEM_SHARD_WEIGHTS = {
    "java-maven": 10,
    "python": 6,
    "node": 5,
    "dotnet": 4,
    "docker-compose": 0.2,
    "unknown": 0.1,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run an independent tool-assisted image build, HTTP probe and OWASP ZAP validation phase."
    )
    parser.add_argument(
        "--inventory",
        type=Path,
        default=OUTPUT_ROOT / "docker_full_cohort_merged/raw/technical_project_units.csv",
        help="Frozen project-unit inventory produced by the existing Docker matrix analysis.",
    )
    add_data_root(parser)
    parser.add_argument("--output", type=Path, default=OUTPUT_ROOT / "tool_assisted_validation")
    parser.add_argument("--limit", type=int, default=1, help="Number of students to process; <=0 means all.")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--students", default="", help="Comma-separated anonymized student IDs.")
    parser.add_argument("--units", default="", help="Comma-separated unit IDs; overrides student/limit selection.")
    parser.add_argument("--max-units", type=int, default=0, help="Optional cap after student selection.")
    parser.add_argument("--shard-count", type=int, default=1, help="Number of deterministic balanced shards.")
    parser.add_argument("--shard-index", type=int, default=1, help="One-based shard index to execute.")
    parser.add_argument("--resume", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--skip-zap", action="store_true")
    parser.add_argument("--keep-images", action="store_true")
    parser.add_argument("--keep-image-archives", action="store_true")
    parser.add_argument("--keep-workdirs", action="store_true")
    parser.add_argument("--builder", default="paketobuildpacks/builder-jammy-base:latest")
    parser.add_argument("--pack-timeout", type=int, default=900)
    parser.add_argument("--dotnet-timeout", type=int, default=900)
    parser.add_argument("--runtime-wait", type=int, default=18)
    parser.add_argument("--http-probe-timeout", type=int, default=90)
    parser.add_argument("--zap-minutes", type=int, default=1)
    parser.add_argument("--zap-max-minutes", type=int, default=3)
    parser.add_argument("--stop-on-error", action="store_true")
    return parser.parse_args()


def selected_units(units: list, args: argparse.Namespace) -> list:
    if args.units.strip():
        requested_units = {item.strip() for item in args.units.split(",") if item.strip()}
        selected = [unit for unit in units if unit.unit_id in requested_units]
        return selected[: args.max_units] if args.max_units > 0 else selected
    students = list(dict.fromkeys(unit.student_id for unit in units))
    if args.students.strip():
        requested = {item.strip().lower() for item in args.students.split(",") if item.strip()}
        students = [student for student in students if student.lower() in requested]
    elif not args.all and args.limit > 0:
        students = students[: args.limit]
    selected = [unit for unit in units if unit.student_id in set(students)]
    return selected[: args.max_units] if args.max_units > 0 else selected


def partition_units(units: list, shard_count: int, shard_index: int) -> tuple[list, list[float]]:
    if shard_count < 1:
        raise ValueError("shard_count must be at least 1")
    if shard_index < 1 or shard_index > shard_count:
        raise ValueError("shard_index must be between 1 and shard_count")
    shards: list[list] = [[] for _ in range(shard_count)]
    loads = [0.0] * shard_count
    ordered = sorted(
        units,
        key=lambda unit: (-ECOSYSTEM_SHARD_WEIGHTS.get(unit.ecosystem, 1), unit.unit_id),
    )
    for unit in ordered:
        target = min(range(shard_count), key=lambda index: (loads[index], len(shards[index]), index))
        shards[target].append(unit)
        loads[target] += ECOSYSTEM_SHARD_WEIGHTS.get(unit.ecosystem, 1)
    return sorted(shards[shard_index - 1], key=lambda unit: unit.unit_id), loads


def load_checkpoints(checkpoint_dir: Path) -> tuple[list[dict], list[dict], list[dict], set[str]]:
    summaries: list[dict] = []
    steps: list[dict] = []
    alerts: list[dict] = []
    completed: set[str] = set()
    if not checkpoint_dir.exists():
        return summaries, steps, alerts, completed
    for path in sorted(checkpoint_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("status") != "completed":
            continue
        completed.add(str(payload.get("unit_id", "")))
        summary = dict(payload.get("summary", {}))
        checkpoint_alerts = [dict(row) for row in payload.get("alerts", [])]
        high, medium, low = risk_counts(checkpoint_alerts)
        summary.update(
            {
                "zap_alert_count": len(checkpoint_alerts),
                "zap_high_count": high,
                "zap_medium_count": medium,
                "zap_low_count": low,
            }
        )
        summaries.append(summary)
        steps.extend(dict(row) for row in payload.get("steps", []))
        alerts.extend(checkpoint_alerts)
    return summaries, steps, alerts, completed


def write_outputs(output_dir: Path, summaries: list[dict], steps: list[dict], alerts: list[dict]) -> None:
    raw_dir = output_dir / "raw"
    write_csv_atomic(raw_dir / "tool_validation_units.csv", summaries, UNIT_FIELDS)
    write_csv_atomic(raw_dir / "tool_validation_steps.csv", steps, STEP_FIELDS)
    write_csv_atomic(raw_dir / "tool_validation_zap_alerts.csv", alerts, ALERT_FIELDS)


def build_report(summaries: list[dict], steps: list[dict], alerts: list[dict], duration: float) -> str:
    build = Counter(str(row.get("build_status")) for row in summaries)
    runtime = Counter(str(row.get("runtime_status")) for row in summaries)
    zap = Counter(str(row.get("zap_status")) for row in summaries)
    failures = Counter(
        str(row.get("failure_category"))
        for row in steps
        if row.get("status") not in {"success", "not_run"} and row.get("failure_category")
    )
    lines = [
        "# Tool-assisted validation - priebežný report",
        "",
        f"- Spracované jednotky: {len(summaries)}.",
        f"- Trvanie aktuálneho procesu: {duration:.1f} s.",
        f"- Build stavy: {dict(build)}.",
        f"- Runtime/HTTP stavy: {dict(runtime)}.",
        f"- ZAP stavy: {dict(zap)}.",
        f"- Normalizované zlyhania: {dict(failures)}.",
        f"- Agregované ZAP alerty: {len(alerts)}.",
        "",
        "Výsledky tejto fázy sú oddelené od pôvodnej Docker matrix. ZAP sa spúšťa iba po úspešnom vytvorení obrazu, štarte kontajnera a úspešnej HTTP sonde.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    root = data_root(args.data_root)
    inventory = Path(args.inventory).expanduser().resolve()
    output_dir = Path(args.output).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_dir = output_dir / "checkpoints"
    checkpoint_dir.mkdir(exist_ok=True)

    if shutil.which("pack") is None:
        raise SystemExit("Missing pack CLI. Install it from the official Cloud Native Buildpacks distribution.")
    docker_info = run_command(["docker", "info"], 30, None)
    if docker_info.get("status") != "success":
        raise SystemExit(f"Docker daemon is unavailable: {docker_info.get('stderr_tail', '')}")

    selected = selected_units(read_inventory(root, inventory), args)
    try:
        units, shard_loads = partition_units(selected, args.shard_count, args.shard_index)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    summaries, steps, alerts, completed = load_checkpoints(checkpoint_dir) if args.resume else ([], [], [], set())
    config = ValidationConfig(
        output_dir=output_dir,
        builder=args.builder,
        pack_timeout_seconds=max(30, args.pack_timeout),
        dotnet_timeout_seconds=max(30, args.dotnet_timeout),
        runtime_wait_seconds=max(1, args.runtime_wait),
        http_probe_timeout_seconds=max(1, args.http_probe_timeout),
        zap_minutes=max(1, args.zap_minutes),
        zap_max_minutes=max(1, args.zap_max_minutes),
        run_zap=not args.skip_zap,
        keep_images=args.keep_images,
        keep_image_archives=args.keep_image_archives,
        keep_workdirs=args.keep_workdirs,
    )
    network_name = f"psi-tool-validation-s{args.shard_index}-{os.getpid()}-{int(time.time())}"
    network_result = run_command(["docker", "network", "create", network_name], 30, None)
    if network_result.get("status") != "success":
        raise SystemExit(f"Cannot create validation network: {network_result.get('stderr_tail', '')}")

    metadata = {
        "version": 1,
        "inventory": str(inventory),
        "output_dir": str(output_dir),
        "builder": config.builder,
        "dotnet_sdk_image": config.dotnet_sdk_image,
        "zap_image": config.zap_image,
        "curl_image": config.curl_image,
        "selected_unit_count": len(units),
        "total_pre_shard_unit_count": len(selected),
        "shard_count": args.shard_count,
        "shard_index": args.shard_index,
        "estimated_shard_loads": shard_loads,
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "run_zap": config.run_zap,
        "selected_units": [unit.unit_id for unit in units],
        "unit_errors": [],
        "tool_versions": {
            "pack": run_command(["pack", "version"], 30, None).get("stdout_tail", ""),
            "docker": run_command(
                ["docker", "version", "--format", "{{.Client.Version}} / {{.Server.Version}}"], 30, None
            ).get("stdout_tail", ""),
        },
        "timeouts_seconds": {
            "pack": config.pack_timeout_seconds,
            "dotnet": config.dotnet_timeout_seconds,
            "http_probe": config.http_probe_timeout_seconds,
        },
    }
    started = time.monotonic()
    try:
        for index, unit in enumerate(units, start=1):
            if unit.unit_id in completed:
                print(f"[{index}/{len(units)}] {unit.unit_id}: skipped (checkpoint)", flush=True)
                continue
            print(f"[{index}/{len(units)}] {unit.unit_id}: {unit.ecosystem}", flush=True)
            try:
                summary, unit_steps, unit_alerts = validate_unit(unit, config, network_name)
                checkpoint = {
                    "status": "completed",
                    "student_id": unit.student_id,
                    "unit_id": unit.unit_id,
                    "summary": summary,
                    "steps": unit_steps,
                    "alerts": unit_alerts,
                }
                write_json_atomic(checkpoint_dir / f"{unit.unit_id}.json", checkpoint)
                summaries.append(summary)
                steps.extend(unit_steps)
                alerts.extend(unit_alerts)
                write_outputs(output_dir, summaries, steps, alerts)
                print(
                    f"[{index}/{len(units)}] {unit.unit_id}: build={summary['build_status']} "
                    f"runtime={summary['runtime_status']} zap={summary['zap_status']}",
                    flush=True,
                )
            except Exception as error:
                metadata["unit_errors"].append(
                    {"unit_id": unit.unit_id, "status": "error", "error": str(error)[:1000]}
                )
                write_json_atomic(output_dir / "tool_validation_metadata.json", metadata)
                print(f"[{index}/{len(units)}] {unit.unit_id}: ERROR {error}", flush=True)
                if args.stop_on_error:
                    raise
    finally:
        run_command(["docker", "network", "rm", network_name], 30, None)

    duration = round(time.monotonic() - started, 3)
    metadata["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    metadata["duration_seconds"] = duration
    metadata["completed_unit_count"] = len(summaries)
    metadata["build_success_count"] = sum(1 for row in summaries if row.get("build_status") == "success")
    metadata["http_reachable_count"] = sum(1 for row in summaries if row.get("runtime_status") == "http_reachable")
    metadata["zap_completed_count"] = sum(1 for row in summaries if row.get("zap_status") == "completed")
    write_json_atomic(output_dir / "tool_validation_metadata.json", metadata)
    write_outputs(output_dir, summaries, steps, alerts)
    (output_dir / "tool_validation_findings_sk.md").write_text(
        build_report(summaries, steps, alerts, duration), encoding="utf-8"
    )
    print(f"Tool-assisted validation complete in {duration:.1f}s", flush=True)


if __name__ == "__main__":
    main()
