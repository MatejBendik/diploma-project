from __future__ import annotations

import csv
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .technical_artifact_analysis import _copy_ignore


SUPPORTED_CNB_ECOSYSTEMS = {"node", "python", "java-maven"}
SUPPORTED_ECOSYSTEMS = SUPPORTED_CNB_ECOSYSTEMS | {"dotnet"}
PAKETO_BUILDPACKS = {
    "node": "paketo-buildpacks/nodejs",
    "python": "paketo-buildpacks/python",
    "java-maven": "paketo-buildpacks/java",
}
COMMON_HTTP_PORTS = (8080, 3000, 8000, 5000, 80)

UNIT_FIELDS = [
    "student_id", "unit_id", "project_root", "ecosystem", "strategy", "eligible",
    "image_name", "build_status", "build_exit_code", "build_duration_seconds",
    "build_failure_category", "image_created", "image_size_bytes", "runtime_status",
    "http_status", "target_port", "zap_status", "zap_exit_code", "zap_alert_count",
    "zap_high_count", "zap_medium_count", "zap_low_count", "cleanup_status", "notes",
]

STEP_FIELDS = [
    "student_id", "unit_id", "project_root", "ecosystem", "step", "tool", "command",
    "status", "exit_code", "duration_seconds", "failure_category", "stdout_tail", "stderr_tail",
]

ALERT_FIELDS = [
    "student_id", "unit_id", "project_root", "plugin_id", "alert_name", "risk_code",
    "risk_description", "confidence", "instance_count", "cwe_id", "wasc_id",
]


@dataclass(frozen=True)
class ValidationUnit:
    student_id: str
    unit_id: str
    project_root: Path
    project_root_text: str
    ecosystem: str


@dataclass(frozen=True)
class ValidationConfig:
    output_dir: Path
    builder: str = "paketobuildpacks/builder-jammy-base:latest"
    pack_timeout_seconds: int = 900
    dotnet_timeout_seconds: int = 900
    runtime_wait_seconds: int = 18
    http_probe_timeout_seconds: int = 90
    zap_minutes: int = 1
    zap_max_minutes: int = 3
    zap_image: str = "ghcr.io/zaproxy/zaproxy:stable"
    dotnet_sdk_image: str = "mcr.microsoft.com/dotnet/sdk:8.0"
    curl_image: str = "curlimages/curl:8.12.1"
    run_zap: bool = True
    keep_images: bool = False
    keep_image_archives: bool = False
    keep_workdirs: bool = False


CommandRunner = Callable[[Sequence[str], int, Path | None], dict[str, object]]


def safe_slug(value: str, limit: int = 90) -> str:
    return re.sub(r"[^a-z0-9_.-]+", "-", value.lower()).strip("-.")[:limit] or "unit"


def truncate_log(text: object, limit: int = 1600) -> str:
    value = str(text or "")
    value = re.sub(
        r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*\\?['\"]?[^\s'\",;]+",
        r"\1=<redacted>",
        value,
    )
    lines = [line.strip() for line in value.replace("\r", "\n").splitlines() if line.strip()]
    return "\n".join(lines[-18:])[-limit:]


def command_text(command: Sequence[str]) -> str:
    return " ".join(str(part) for part in command)


def run_command(command: Sequence[str], timeout_seconds: int, cwd: Path | None = None) -> dict[str, object]:
    started = time.monotonic()
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd) if cwd else None,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env={**os.environ, "CI": "1", "NO_COLOR": "1"},
        )
        return {
            "status": "success" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout_tail": truncate_log(completed.stdout),
            "stderr_tail": truncate_log(completed.stderr),
            "stdout": completed.stdout or "",
            "stderr": completed.stderr or "",
        }
    except subprocess.TimeoutExpired as error:
        return {
            "status": "timeout",
            "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout_tail": truncate_log(error.stdout),
            "stderr_tail": truncate_log(error.stderr),
            "stdout": str(error.stdout or ""),
            "stderr": str(error.stderr or ""),
        }
    except OSError as error:
        return {
            "status": "failed",
            "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout_tail": "",
            "stderr_tail": truncate_log(error),
            "stdout": "",
            "stderr": str(error),
        }


def classify_failure(step: str, result: dict[str, object]) -> str:
    if result.get("status") == "success":
        return "none"
    if result.get("status") == "timeout":
        return "timeout"
    text = f"{result.get('stdout', '')}\n{result.get('stderr', '')}".lower()
    if "no buildpack groups passed detection" in text or "failed to detect" in text:
        return "buildpack_detection_failed"
    if "no project was found" in text or "msb1009" in text:
        return "dotnet_project_not_found"
    if "restore failed" in text or "nu110" in text or "unable to load the service index" in text:
        return "dependency_restore_failed"
    if "failed to build" in text or "build failed" in text or "compilation error" in text:
        return "application_build_failed"
    if "no default process" in text or "no process types" in text:
        return "launch_process_missing"
    if "cannot connect to the docker daemon" in text or "permission denied while trying to connect" in text:
        return "docker_unavailable"
    if step == "zap_baseline" and result.get("exit_code") == 3:
        return "zap_execution_failed"
    if step == "http_probe":
        return "http_unreachable"
    if step == "runtime_start":
        return "runtime_start_failed"
    return "command_failed"


def read_inventory(root: Path, inventory_path: Path) -> list[ValidationUnit]:
    units: list[ValidationUnit] = []
    with inventory_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            relative = str(row.get("project_root", ""))
            units.append(
                ValidationUnit(
                    student_id=str(row.get("student_id", "")),
                    unit_id=str(row.get("unit_id", "")),
                    project_root=(root / relative).resolve(),
                    project_root_text=relative,
                    ecosystem=str(row.get("ecosystem", "unknown")),
                )
            )
    return units


def write_csv_atomic(path: Path, rows: Iterable[dict[str, object]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def write_json_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def step_row(unit: ValidationUnit, step: str, tool: str, command: Sequence[str], result: dict[str, object]) -> dict[str, object]:
    return {
        "student_id": unit.student_id,
        "unit_id": unit.unit_id,
        "project_root": unit.project_root_text,
        "ecosystem": unit.ecosystem,
        "step": step,
        "tool": tool,
        "command": command_text(command),
        "status": result.get("status", "failed"),
        "exit_code": result.get("exit_code"),
        "duration_seconds": result.get("duration_seconds", 0),
        "failure_category": classify_failure(step, result),
        "stdout_tail": result.get("stdout_tail", ""),
        "stderr_tail": result.get("stderr_tail", ""),
    }


def native_architecture() -> str:
    machine = platform.machine().lower()
    return "arm64" if machine in {"arm64", "aarch64"} else "x64"


def select_dotnet_project(project_root: Path) -> Path | None:
    candidates = sorted(project_root.rglob("*.csproj"))
    candidates = [path for path in candidates if not re.search(r"(?i)(test|tests|spec)", path.stem)] or candidates
    if not candidates:
        return None
    for candidate in candidates:
        try:
            text = candidate.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "Microsoft.NET.Sdk.Web" in text or "Microsoft.AspNetCore" in text:
            return candidate
    return candidates[0]


def cnb_build_command(
    unit: ValidationUnit,
    work_root: Path,
    image_name: str,
    config: ValidationConfig,
    report_dir: Path,
    cache_dir: Path,
) -> list[str]:
    cache_slug = safe_slug(unit.unit_id, limit=55)
    return [
        "pack", "build", image_name,
        "--path", str(work_root),
        "--builder", config.builder,
        "--buildpack", PAKETO_BUILDPACKS[unit.ecosystem],
        "--pull-policy", "if-not-present",
        "--report-output-dir", str(report_dir),
        "--sbom-output-dir", str(report_dir / "sbom"),
        "--cache", f"type=build;format=volume;name=psi-val-{cache_slug}-build",
        "--cache", f"type=launch;format=volume;name=psi-val-{cache_slug}-launch",
        "--no-color",
    ]


def dotnet_publish_command(
    work_root: Path,
    project: Path,
    image_repository: str,
    image_tag: str,
    archive_dir: Path,
    nuget_cache: Path,
    config: ValidationConfig,
) -> list[str]:
    project_relative = project.relative_to(work_root).as_posix()
    return [
        "docker", "run", "--rm",
        "--volume", f"{work_root}:/workspace:rw",
        "--volume", f"{archive_dir}:/output:rw",
        "--volume", f"{nuget_cache}:/root/.nuget/packages:rw",
        "--workdir", "/workspace",
        config.dotnet_sdk_image,
        "dotnet", "publish", project_relative,
        "--configuration", "Release",
        "--os", "linux",
        "--arch", native_architecture(),
        "/t:PublishContainer",
        f"-p:ContainerRepository={image_repository}",
        f"-p:ContainerImageTag={image_tag}",
        "-p:ContainerArchiveOutputPath=/output/image.tar.gz",
    ]


def inspect_image(image_name: str, runner: CommandRunner = run_command) -> tuple[dict[str, object], dict[str, object]]:
    command = ["docker", "image", "inspect", image_name]
    result = runner(command, 30, None)
    if result.get("status") != "success":
        return result, {}
    try:
        payload = json.loads(str(result.get("stdout", "")))[0]
    except (json.JSONDecodeError, IndexError, TypeError):
        result = {**result, "status": "failed", "stderr": "Invalid docker image inspect JSON"}
        return result, {}
    config = payload.get("Config") if isinstance(payload.get("Config"), dict) else {}
    ports = sorted(
        {
            int(str(key).split("/", 1)[0])
            for key in (config.get("ExposedPorts") or {})
            if str(key).split("/", 1)[0].isdigit()
        }
    )
    return result, {
        "created": payload.get("Created", ""),
        "size": payload.get("Size", 0),
        "ports": ports,
        "entrypoint": config.get("Entrypoint") or [],
        "cmd": config.get("Cmd") or [],
    }


def start_runtime(
    unit: ValidationUnit,
    image_name: str,
    container_name: str,
    network_name: str,
    runner: CommandRunner = run_command,
) -> tuple[list[str], dict[str, object]]:
    command = [
        "docker", "run", "--detach", "--name", container_name,
        "--network", network_name,
        "--env", "PORT=8080",
        "--env", "ASPNETCORE_URLS=http://+:8080",
        "--label", "psi.tool-assisted-validation=true",
        "--label", f"psi.unit-id={unit.unit_id}",
        image_name,
    ]
    return command, runner(command, 60, None)


def probe_http(
    container_name: str,
    network_name: str,
    ports: Sequence[int],
    curl_image: str,
    wait_seconds: int = 90,
    runner: CommandRunner = run_command,
) -> tuple[int | None, int | None, list[dict[str, object]], list[list[str]]]:
    results: list[dict[str, object]] = []
    commands: list[list[str]] = []
    candidates = list(dict.fromkeys([*ports, *COMMON_HTTP_PORTS]))[:8]
    deadline = time.monotonic() + max(1, wait_seconds)
    while True:
        for port in candidates:
            command = [
                "docker", "run", "--rm", "--network", network_name, curl_image,
                "--silent", "--show-error", "--output", "/dev/null", "--write-out", "%{http_code}",
                "--connect-timeout", "3", "--max-time", "8", f"http://{container_name}:{port}/",
            ]
            result = runner(command, 20, None)
            commands.append(command)
            results.append(result)
            code_text = str(result.get("stdout", "")).strip()
            if result.get("status") == "success" and code_text.isdigit() and int(code_text) > 0:
                return port, int(code_text), results, commands
        if time.monotonic() >= deadline:
            break
        time.sleep(min(5, max(0, deadline - time.monotonic())))
    return None, None, results, commands


def parse_zap_alerts(report_path: Path, unit: ValidationUnit) -> list[dict[str, object]]:
    if not report_path.exists():
        return []
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    alerts: list[dict[str, object]] = []
    sites = payload.get("site", []) if isinstance(payload, dict) else []
    if isinstance(sites, dict):
        sites = [sites]
    for site in sites if isinstance(sites, list) else []:
        site_alerts = site.get("alerts", []) if isinstance(site, dict) else []
        for alert in site_alerts if isinstance(site_alerts, list) else []:
            if not isinstance(alert, dict):
                continue
            instances = alert.get("instances", [])
            alerts.append(
                {
                    "student_id": unit.student_id,
                    "unit_id": unit.unit_id,
                    "project_root": unit.project_root_text,
                    "plugin_id": alert.get("pluginid") or alert.get("alertRef") or "",
                    "alert_name": alert.get("alert") or alert.get("name") or "",
                    "risk_code": alert.get("riskcode", ""),
                    "risk_description": alert.get("riskdesc", ""),
                    "confidence": alert.get("confidence", ""),
                    "instance_count": len(instances) if isinstance(instances, list) else 0,
                    "cwe_id": alert.get("cweid", ""),
                    "wasc_id": alert.get("wascid", ""),
                }
            )
    return alerts


def risk_counts(alerts: Sequence[dict[str, object]]) -> tuple[int, int, int]:
    counts = {"high": 0, "medium": 0, "low": 0}
    for alert in alerts:
        code = str(alert.get("risk_code", ""))
        if code == "3":
            counts["high"] += 1
        elif code == "2":
            counts["medium"] += 1
        elif code == "1":
            counts["low"] += 1
        elif not code:
            risk = str(alert.get("risk_description", "")).split("(", 1)[0].strip().lower()
            if risk in counts:
                counts[risk] += 1
    return counts["high"], counts["medium"], counts["low"]


def validate_unit(
    unit: ValidationUnit,
    config: ValidationConfig,
    network_name: str,
    runner: CommandRunner = run_command,
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]]]:
    unit_slug = safe_slug(unit.unit_id)
    image_repository = f"psi-validation/{unit_slug}"
    image_tag = "cnb" if unit.ecosystem in SUPPORTED_CNB_ECOSYSTEMS else "dotnet"
    image_name = f"{image_repository}:{image_tag}"
    container_name = f"psi-val-{unit_slug[:45]}"
    steps: list[dict[str, object]] = []
    alerts: list[dict[str, object]] = []
    summary: dict[str, object] = {field: "" for field in UNIT_FIELDS}
    summary.update(
        {
            "student_id": unit.student_id,
            "unit_id": unit.unit_id,
            "project_root": unit.project_root_text,
            "ecosystem": unit.ecosystem,
            "strategy": "paketo_cnb" if unit.ecosystem in SUPPORTED_CNB_ECOSYSTEMS else "dotnet_publish_container",
            "eligible": "yes" if unit.ecosystem in SUPPORTED_ECOSYSTEMS else "no",
            "image_name": image_name if unit.ecosystem in SUPPORTED_ECOSYSTEMS else "",
            "build_status": "not_run",
            "runtime_status": "not_run",
            "zap_status": "not_run",
            "cleanup_status": "not_run",
        }
    )
    if unit.ecosystem not in SUPPORTED_ECOSYSTEMS:
        summary["strategy"] = "unsupported"
        summary["notes"] = "No supported tool-assisted image builder for this ecosystem."
        return summary, steps, alerts
    if not unit.project_root.exists():
        summary["build_status"] = "failed"
        summary["build_failure_category"] = "project_root_missing"
        summary["notes"] = "Inventory project_root does not exist."
        return summary, steps, alerts

    work_parent = config.output_dir / "work" / unit.student_id
    report_dir = config.output_dir / "reports" / unit.student_id / unit_slug
    cache_dir = config.output_dir / "cache" / unit_slug
    work_parent.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "build").mkdir(exist_ok=True)
    (cache_dir / "launch").mkdir(exist_ok=True)
    work_root = Path(tempfile.mkdtemp(prefix=f"{unit_slug}-", dir=work_parent)) / "source"
    shutil.copytree(unit.project_root, work_root, ignore=_copy_ignore)

    build_result: dict[str, object]
    try:
        if unit.ecosystem in SUPPORTED_CNB_ECOSYSTEMS:
            command = cnb_build_command(unit, work_root, image_name, config, report_dir, cache_dir)
            build_result = runner(command, config.pack_timeout_seconds, None)
            steps.append(step_row(unit, "image_build", "pack+paketo", command, build_result))
        else:
            project = select_dotnet_project(work_root)
            if project is None:
                build_result = {
                    "status": "failed", "exit_code": None, "duration_seconds": 0,
                    "stdout": "", "stderr": "No project was found", "stdout_tail": "",
                    "stderr_tail": "No .csproj project was found.",
                }
                command = ["dotnet", "publish", "/t:PublishContainer"]
                steps.append(step_row(unit, "image_build", "dotnet_publish_container", command, build_result))
            else:
                archive_dir = report_dir / "dotnet-image"
                archive_dir.mkdir(parents=True, exist_ok=True)
                nuget_cache = cache_dir / "nuget"
                nuget_cache.mkdir(exist_ok=True)
                command = dotnet_publish_command(
                    work_root, project, image_repository, image_tag, archive_dir, nuget_cache, config
                )
                build_result = runner(command, config.dotnet_timeout_seconds, None)
                steps.append(step_row(unit, "image_build", "dotnet_publish_container", command, build_result))
                archive_path = archive_dir / "image.tar.gz"
                if build_result.get("status") == "success" and archive_path.exists():
                    load_command = ["docker", "load", "--input", str(archive_path)]
                    load_result = runner(load_command, 180, None)
                    steps.append(step_row(unit, "image_load", "docker", load_command, load_result))
                    if load_result.get("status") != "success":
                        build_result = load_result

        summary["build_status"] = build_result.get("status", "failed")
        summary["build_exit_code"] = build_result.get("exit_code")
        summary["build_duration_seconds"] = build_result.get("duration_seconds", 0)
        summary["build_failure_category"] = classify_failure("image_build", build_result)
        if build_result.get("status") != "success":
            return summary, steps, alerts

        inspect_command = ["docker", "image", "inspect", image_name]
        inspect_result, image_info = inspect_image(image_name, runner)
        steps.append(step_row(unit, "image_inspect", "docker", inspect_command, inspect_result))
        if inspect_result.get("status") != "success":
            summary["runtime_status"] = "not_run"
            summary["notes"] = "Image build succeeded but docker image inspect failed."
            return summary, steps, alerts
        summary["image_created"] = image_info.get("created", "")
        summary["image_size_bytes"] = image_info.get("size", 0)
        if unit.ecosystem in SUPPORTED_CNB_ECOSYSTEMS and "no default process type" in str(build_result.get("stdout", "")).lower():
            summary["runtime_status"] = "launch_process_missing"
            summary["notes"] = "Paketo created an image but did not detect a default launch process."
            return summary, steps, alerts

        runtime_command, runtime_result = start_runtime(unit, image_name, container_name, network_name, runner)
        steps.append(step_row(unit, "runtime_start", "docker", runtime_command, runtime_result))
        summary["runtime_status"] = runtime_result.get("status", "failed")
        if runtime_result.get("status") != "success":
            return summary, steps, alerts

        time.sleep(config.runtime_wait_seconds)
        running_command = ["docker", "inspect", "--format", "{{json .State}}", container_name]
        running_result = runner(running_command, 20, None)
        steps.append(step_row(unit, "runtime_state", "docker", running_command, running_result))
        try:
            runtime_state = json.loads(str(running_result.get("stdout", "")).strip())
        except (json.JSONDecodeError, TypeError):
            runtime_state = {}
        if running_result.get("status") != "success" or runtime_state.get("Running") is not True:
            logs_command = ["docker", "logs", "--tail", "120", container_name]
            logs_result = runner(logs_command, 30, None)
            steps.append(step_row(unit, "runtime_logs", "docker", logs_command, logs_result))
            summary["runtime_status"] = "failed"
            summary["notes"] = "Container exited before HTTP probing."
            return summary, steps, alerts

        target_port, http_status, probe_results, probe_commands = probe_http(
            container_name,
            network_name,
            image_info.get("ports", []),
            config.curl_image,
            config.http_probe_timeout_seconds,
            runner,
        )
        for command, result in zip(probe_commands, probe_results, strict=True):
            steps.append(step_row(unit, "http_probe", "curl", command, result))
        if target_port is None:
            logs_command = ["docker", "logs", "--tail", "120", container_name]
            logs_result = runner(logs_command, 30, None)
            steps.append(step_row(unit, "runtime_logs", "docker", logs_command, logs_result))
            summary["runtime_status"] = "process_alive_http_unreachable"
            summary["notes"] = "Container stayed alive, but no candidate HTTP port responded."
            return summary, steps, alerts
        summary["runtime_status"] = "http_reachable"
        summary["http_status"] = http_status
        summary["target_port"] = target_port

        if not config.run_zap:
            summary["zap_status"] = "disabled"
            return summary, steps, alerts
        zap_report_dir = report_dir / "zap"
        zap_report_dir.mkdir(parents=True, exist_ok=True)
        zap_report_dir.chmod(0o777)
        target = f"http://{container_name}:{target_port}/"
        zap_command = [
            "docker", "run", "--rm", "--network", network_name,
            "--volume", f"{zap_report_dir}:/zap/wrk:rw",
            config.zap_image, "zap-baseline.py",
            "-t", target,
            "-m", str(config.zap_minutes),
            "-T", str(config.zap_max_minutes),
            "-J", "report.json", "-r", "report.html", "-w", "report.md", "-s",
        ]
        zap_result = runner(zap_command, (config.zap_max_minutes + 2) * 60, None)
        zap_completed = zap_result.get("exit_code") in {0, 1, 2}
        normalized_zap = {**zap_result, "status": "success" if zap_completed else zap_result.get("status", "failed")}
        steps.append(step_row(unit, "zap_baseline", "owasp_zap", zap_command, normalized_zap))
        summary["zap_status"] = "completed" if zap_completed else normalized_zap.get("status", "failed")
        summary["zap_exit_code"] = zap_result.get("exit_code")
        alerts = parse_zap_alerts(zap_report_dir / "report.json", unit)
        high, medium, low = risk_counts(alerts)
        summary["zap_alert_count"] = len(alerts)
        summary["zap_high_count"] = high
        summary["zap_medium_count"] = medium
        summary["zap_low_count"] = low
        return summary, steps, alerts
    finally:
        if unit.ecosystem == "dotnet" and not config.keep_image_archives:
            (report_dir / "dotnet-image" / "image.tar.gz").unlink(missing_ok=True)
        cleanup_ok = True
        cleanup_commands = [
            ["docker", "rm", "--force", container_name],
            [] if config.keep_images else ["docker", "image", "rm", "--force", image_name],
        ]
        if unit.ecosystem in SUPPORTED_CNB_ECOSYSTEMS:
            cache_slug = safe_slug(unit.unit_id, limit=55)
            cleanup_commands.extend(
                [
                    ["docker", "volume", "rm", "--force", f"psi-val-{cache_slug}-build"],
                    ["docker", "volume", "rm", "--force", f"psi-val-{cache_slug}-launch"],
                ]
            )
        for cleanup_command in cleanup_commands:
            if not cleanup_command:
                continue
            cleanup_result = runner(cleanup_command, 60, None)
            if cleanup_result.get("status") != "success" and "No such" not in str(cleanup_result.get("stderr", "")):
                cleanup_ok = False
        summary["cleanup_status"] = "success" if cleanup_ok else "partial_failure"
        if not config.keep_workdirs:
            shutil.rmtree(work_root.parent, ignore_errors=True)
