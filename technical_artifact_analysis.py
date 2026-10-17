from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from .paths import WORK_ROOT
from .utils import iter_clean_files, project_relative, safe_read_text, serialize_list


VENDORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".cache",
    ".next",
    ".nuxt",
    ".pytest_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "bin",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "obj",
    "target",
    "venv",
}

PROJECT_MARKERS = {
    "Dockerfile",
    "package.json",
    "pom.xml",
    "requirements.txt",
    "pyproject.toml",
    "docker-compose.yml",
    "docker-compose.yaml",
}

SOURCE_EXTENSIONS = {
    ".cs": "C#",
    ".css": "CSS",
    ".go": "Go",
    ".html": "HTML",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".php": "PHP",
    ".py": "Python",
    ".sql": "SQL",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".vue": "Vue",
}

TEXT_SCAN_EXTENSIONS = set(SOURCE_EXTENSIONS) | {
    ".env",
    ".json",
    ".md",
    ".mjs",
    ".properties",
    ".sh",
    ".toml",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}

TEST_NAME_RE = re.compile(r"(^|[/_.-])(test|tests|spec|__tests__)([/_.-]|$)", re.IGNORECASE)
CONTROL_FLOW_RE = re.compile(r"\b(if|for|foreach|while|case|catch|except|elif|else if|switch)\b|&&|\|\||\?")
SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret|jwt[_-]?secret|password|passwd|pwd|client[_-]?secret|private[_-]?key)\b"
    r"\s*[:=]\s*['\"]?([A-Za-z0-9_./+=:@$%!-]{8,})"
)
TOKEN_ASSIGNMENT_RE = re.compile(r"(?i)\b(token)\b\s*[:=]\s*['\"]([A-Za-z0-9_./+=:@$%!-]{16,})['\"]")
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
GENERIC_API_KEY_RE = re.compile(r"\b(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,})\b")
README_COMMAND_RE = re.compile(
    r"\b(npm\s+(?:run\s+)?(?:dev|start|build|test)|yarn\s+(?:dev|start|build|test)|pnpm\s+(?:dev|start|build|test)|"
    r"python(?:3)?\s+manage\.py\s+(?:runserver|test|check)|mvn\s+(?:spring-boot:run|test|package)|dotnet\s+(?:run|build|test)|docker\s+compose\s+up|docker-compose\s+up)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProjectUnit:
    student_id: str
    unit_id: str
    artifact_root: Path
    project_root: Path
    ecosystem: str
    marker_files: tuple[str, ...]
    package_manager: str
    build_tool: str
    test_tool: str
    lint_tool: str
    has_build_config: str
    has_test_config: str
    has_lint_config: str
    requires_services: str
    readme_run_command_detected: str
    dockerfile_present: str
    docker_compose_present: str
    dockerfile_paths: tuple[str, ...]
    docker_compose_paths: tuple[str, ...]


@dataclass(frozen=True)
class StepSpec:
    step: str
    command: tuple[str, ...]
    timeout_seconds: int
    requires_tool: str | None = None


@dataclass(frozen=True)
class ContainerStepSpec:
    step: str
    shell_command: str
    timeout_seconds: int


def technical_execution_enabled() -> bool:
    explicit = os.environ.get("PSI_TECH_EXECUTION")
    if explicit is not None:
        return explicit.strip().lower() in {"1", "true", "yes", "on"}
    skipped = os.environ.get("PSI_TECH_SKIP_EXECUTION", "").strip().lower()
    return skipped not in {"1", "true", "yes", "on"}


def technical_execution_backend() -> str:
    if not technical_execution_enabled():
        return "none"
    explicit = os.environ.get("PSI_TECH_EXECUTION_BACKEND") or os.environ.get("PSI_TECH_EXECUTION_MODE")
    if explicit is None:
        return "local"
    normalized = explicit.strip().lower()
    if normalized in {"0", "false", "no", "off", "none", "static"}:
        return "none"
    if normalized in {"docker", "container", "containers", "container-matrix", "matrix"}:
        return "docker"
    return "local"


def docker_execution_enabled() -> bool:
    explicit = os.environ.get("PSI_TECH_DOCKER")
    if explicit is not None:
        return explicit.strip().lower() in {"1", "true", "yes", "on"}
    return False


def docker_compose_build_enabled() -> bool:
    explicit = os.environ.get("PSI_TECH_DOCKER_COMPOSE_BUILD", "").strip().lower()
    return explicit in {"1", "true", "yes", "on"}


def docker_matrix_enabled() -> bool:
    explicit = os.environ.get("PSI_TECH_DOCKER_MATRIX")
    if explicit is not None:
        return explicit.strip().lower() in {"1", "true", "yes", "on"}
    return True


def dockerfile_build_enabled() -> bool:
    explicit = os.environ.get("PSI_TECH_DOCKERFILE_BUILD")
    if explicit is not None:
        return explicit.strip().lower() in {"1", "true", "yes", "on"}
    return True


def keep_technical_workdirs() -> bool:
    explicit = os.environ.get("PSI_TECH_KEEP_WORKDIRS", "").strip().lower()
    return explicit in {"1", "true", "yes", "on"}


def docker_available() -> bool:
    if not _tool_available("docker"):
        return False
    try:
        completed = subprocess.run(["docker", "info"], check=False, capture_output=True, text=True, timeout=10)
        return completed.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def _selected_technical_student_ids(student_ids: Sequence[str]) -> tuple[str, ...]:
    requested = os.environ.get("PSI_TECH_STUDENTS", "").strip()
    if requested:
        requested_ids = {item.strip().lower() for item in requested.split(",") if item.strip()}
        return tuple(student_id for student_id in student_ids if student_id.lower() in requested_ids)

    limit_text = os.environ.get("PSI_TECH_STUDENT_LIMIT", "").strip()
    if limit_text:
        try:
            limit = max(0, int(limit_text))
        except ValueError:
            limit = 0
        if limit:
            return tuple(student_ids[:limit])
    return tuple(student_ids)


def _walk_files(root: Path) -> Iterator[Path]:
    if not root.exists():
        return
    for current, dirnames, filenames in os.walk(root):
        dirnames[:] = [dirname for dirname in dirnames if dirname not in VENDORED_DIRS]
        current_path = Path(current)
        for filename in filenames:
            yield current_path / filename


def _relative(path: Path, root: Path) -> str:
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        rel = path.as_posix()
    return rel or "."


def _load_package_json(path: Path) -> dict[str, object]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _tool_available(name: str) -> bool:
    return shutil.which(name) is not None


def _copy_ignore(_src: str, names: list[str]) -> set[str]:
    ignored = {name for name in names if name in VENDORED_DIRS}
    ignored.update(name for name in names if name.endswith((".pyc", ".pyo")))
    return ignored


def _safe_unit_slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", text.strip("/.") or "root")
    return cleaned[:90]


def _truncate_log(text: str, limit: int = 900) -> str:
    cleaned = re.sub(r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*\\?['\"]?[^\\s'\",;]+", r"\1=<redacted>", text or "")
    cleaned = cleaned.replace("\r", "\n")
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    tail = "\n".join(lines[-12:])
    return tail[-limit:]


def _classify_failure(step: str, status: str, output: str) -> str:
    if status == "success":
        return "none"
    if status == "timeout":
        return "timeout"
    if status == "tool_missing":
        return "tool_missing"
    lowered = output.lower()
    if "docker daemon" in lowered or "cannot connect to the docker daemon" in lowered:
        return "docker_unavailable"
    if "npm error code eresolve" in lowered or "could not resolve dependency" in lowered:
        return "dependency_resolution"
    if "module not found" in lowered or "cannot find module" in lowered:
        return "missing_module"
    if "typescript" in lowered or "tsc" in lowered or "type error" in lowered:
        return "typescript_or_type_error"
    if "syntaxerror" in lowered or "syntax error" in lowered or "compilation failure" in lowered:
        return "compile_or_syntax_error"
    if "connection refused" in lowered or "database" in lowered or "postgres" in lowered or "mysql" in lowered:
        return "external_service_required"
    if "unsupported class file major version" in lowered or "release version" in lowered or "invalid target release" in lowered:
        return "jdk_incompatible"
    if "no tests found" in lowered or "no test files found" in lowered:
        return "no_tests_found"
    if step == "install":
        return "dependency_install_failed"
    if step == "lint":
        return "lint_errors"
    if step == "test":
        return "test_failures"
    if step == "runtime":
        return "runtime_start_failed"
    return "command_failed"


def _command_text(command: Sequence[str]) -> str:
    return " ".join(command)


def _run_command(command: tuple[str, ...], cwd: Path, timeout_seconds: int, step: str) -> dict[str, object]:
    started = time.monotonic()
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env={**os.environ, "CI": "1", "NO_COLOR": "1"},
        )
        duration = round(time.monotonic() - started, 3)
        stdout_tail = _truncate_log(completed.stdout)
        stderr_tail = _truncate_log(completed.stderr)
        combined = f"{completed.stdout}\n{completed.stderr}"
        status = "success" if completed.returncode == 0 else "failed"
        return {
            "step": step,
            "command": _command_text(command),
            "status": status,
            "exit_code": completed.returncode,
            "duration_seconds": duration,
            "failure_category": _classify_failure(step, status, combined),
            "stdout_tail": stdout_tail,
            "stderr_tail": stderr_tail,
        }
    except subprocess.TimeoutExpired as error:
        duration = round(time.monotonic() - started, 3)
        combined = f"{error.stdout or ''}\n{error.stderr or ''}"
        return {
            "step": step,
            "command": _command_text(command),
            "status": "timeout",
            "exit_code": None,
            "duration_seconds": duration,
            "failure_category": "timeout",
            "stdout_tail": _truncate_log(str(error.stdout or "")),
            "stderr_tail": _truncate_log(str(error.stderr or "")),
        }
    except OSError as error:
        duration = round(time.monotonic() - started, 3)
        return {
            "step": step,
            "command": _command_text(command),
            "status": "failed",
            "exit_code": None,
            "duration_seconds": duration,
            "failure_category": _classify_failure(step, "failed", str(error)),
            "stdout_tail": "",
            "stderr_tail": _truncate_log(str(error)),
        }


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_runtime_smoke(command: tuple[str, ...], cwd: Path, timeout_seconds: int = 12) -> dict[str, object]:
    port = _find_free_port()
    resolved_command = tuple(part.replace("{port}", str(port)) for part in command)
    runtime_env = {**os.environ, "CI": "1", "NO_COLOR": "1", "PORT": str(port), "HOST": "127.0.0.1"}
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            list(resolved_command),
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=runtime_env,
            start_new_session=True,
        )
    except OSError as error:
        return {
            "step": "runtime",
            "command": _command_text(resolved_command),
            "status": "failed",
            "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "failure_category": _classify_failure("runtime", "failed", str(error)),
            "stdout_tail": "",
            "stderr_tail": _truncate_log(str(error)),
        }
    try:
        time.sleep(timeout_seconds)
        returncode = process.poll()
        if returncode is None:
            stdout, stderr = _stop_process_tree(process)
            status = "success"
            category = "none"
            exit_code = None
        else:
            stdout, stderr = process.communicate(timeout=3)
            status = "failed"
            category = _classify_failure("runtime", status, f"{stdout}\n{stderr}")
            exit_code = returncode
    except Exception as error:
        stdout, stderr = _stop_process_tree(process)
        status = "failed"
        category = _classify_failure("runtime", status, f"{stdout}\n{stderr}\n{error}")
        exit_code = process.returncode
    return {
        "step": "runtime",
        "command": _command_text(resolved_command),
        "status": status,
        "exit_code": exit_code,
        "duration_seconds": round(time.monotonic() - started, 3),
        "failure_category": category,
        "stdout_tail": _truncate_log(stdout or ""),
        "stderr_tail": _truncate_log(stderr or ""),
    }


def _stop_process_tree(process: subprocess.Popen[str], grace_seconds: int = 3) -> tuple[str, str]:
    stdout = ""
    stderr = ""
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except OSError:
            process.terminate()
    try:
        out, err = process.communicate(timeout=grace_seconds)
        return out or stdout, err or stderr
    except subprocess.TimeoutExpired as error:
        stdout = str(error.stdout or "")
        stderr = str(error.stderr or "")
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError:
                process.kill()
        try:
            out, err = process.communicate(timeout=grace_seconds)
            stdout = f"{stdout}\n{out or ''}".strip()
            stderr = f"{stderr}\n{err or ''}".strip()
        except subprocess.TimeoutExpired as final_error:
            stdout = f"{stdout}\n{final_error.stdout or ''}".strip()
            stderr = f"{stderr}\n{final_error.stderr or ''}".strip()
        return stdout, stderr


def discover_technical_project_units(root: Path, student_ids: Iterable[str]) -> list[ProjectUnit]:
    units: list[ProjectUnit] = []
    for student_id in student_ids:
        artifact_root = root / "anonymized_repos" / student_id / "artifacts"
        if not artifact_root.exists():
            continue
        candidates: dict[Path, set[str]] = defaultdict(set)
        for file_path in _walk_files(artifact_root):
            name = file_path.name
            if name in PROJECT_MARKERS or file_path.suffix.lower() in {".sln", ".csproj"}:
                candidates[file_path.parent].add(name if file_path.suffix.lower() not in {".sln", ".csproj"} else file_path.suffix.lower())

        ordered_roots = _prune_nested_project_roots(candidates)
        for index, project_root in enumerate(ordered_roots, start=1):
            markers = tuple(sorted(candidates[project_root]))
            metadata = _classify_project_unit(project_root, artifact_root)
            unit_id = f"{student_id}-{index:02d}-{_safe_unit_slug(_relative(project_root, artifact_root))}"
            units.append(
                ProjectUnit(
                    student_id=student_id,
                    unit_id=unit_id,
                    artifact_root=artifact_root,
                    project_root=project_root,
                    ecosystem=metadata["ecosystem"],
                    marker_files=markers,
                    package_manager=metadata["package_manager"],
                    build_tool=metadata["build_tool"],
                    test_tool=metadata["test_tool"],
                    lint_tool=metadata["lint_tool"],
                    has_build_config=metadata["has_build_config"],
                    has_test_config=metadata["has_test_config"],
                    has_lint_config=metadata["has_lint_config"],
                    requires_services=metadata["requires_services"],
                    readme_run_command_detected=metadata["readme_run_command_detected"],
                    dockerfile_present=metadata["dockerfile_present"],
                    docker_compose_present=metadata["docker_compose_present"],
                    dockerfile_paths=tuple(metadata["dockerfile_paths"].split("; ")) if metadata["dockerfile_paths"] else (),
                    docker_compose_paths=tuple(metadata["docker_compose_paths"].split("; ")) if metadata["docker_compose_paths"] else (),
                )
            )
    return sorted(units, key=lambda unit: (unit.student_id, unit.unit_id))


def _prune_nested_project_roots(candidates: dict[Path, set[str]]) -> list[Path]:
    roots = sorted(candidates, key=lambda path: (len(path.parts), path.as_posix()))
    selected: list[Path] = []
    for root in roots:
        marker_names = candidates[root]
        if root.name in VENDORED_DIRS:
            continue
        if marker_names == {"package.json"} and "node_modules" in root.parts:
            continue
        parent_selected = next((parent for parent in selected if root != parent and parent in root.parents), None)
        if parent_selected is None:
            selected.append(root)
            continue
        parent_markers = candidates[parent_selected]
        split_hint = root.name.lower() in {"frontend", "backend", "server", "client", "api", "web", "db"}
        distinct_stack = bool({"Dockerfile", "package.json", "pom.xml", "requirements.txt", "pyproject.toml", ".sln", ".csproj"} & marker_names)
        parent_is_container = parent_markers <= {"docker-compose.yml", "docker-compose.yaml"} or split_hint
        if distinct_stack and (split_hint or parent_is_container):
            selected.append(root)
    return selected


def _classify_project_unit(project_root: Path, artifact_root: Path) -> dict[str, str]:
    package_json = project_root / "package.json"
    package_data = _load_package_json(package_json) if package_json.exists() else {}
    scripts = package_data.get("scripts") if isinstance(package_data.get("scripts"), dict) else {}
    script_keys = set(scripts.keys()) if isinstance(scripts, dict) else set()

    has_package = package_json.exists()
    has_pom = (project_root / "pom.xml").exists()
    has_requirements = (project_root / "requirements.txt").exists()
    has_pyproject = (project_root / "pyproject.toml").exists()
    has_sln = bool(list(project_root.glob("*.sln")))
    has_csproj = bool(list(project_root.rglob("*.csproj")))
    has_compose = (project_root / "docker-compose.yml").exists() or (project_root / "docker-compose.yaml").exists()
    dockerfile_paths = _find_dockerfiles(project_root)
    compose_paths = _find_compose_files(project_root)

    if has_package:
        ecosystem = "node"
    elif has_pom:
        ecosystem = "java-maven"
    elif has_sln or has_csproj:
        ecosystem = "dotnet"
    elif has_requirements or has_pyproject:
        ecosystem = "python"
    elif has_compose:
        ecosystem = "docker-compose"
    else:
        ecosystem = "unknown"

    package_manager = "none"
    if has_package:
        if (project_root / "pnpm-lock.yaml").exists():
            package_manager = "pnpm"
        elif (project_root / "yarn.lock").exists():
            package_manager = "yarn"
        else:
            package_manager = "npm"

    readme_text = ""
    for readme in [project_root / "README.md", project_root / "README", artifact_root / "README.md"]:
        if readme.exists():
            readme_text += "\n" + safe_read_text(readme)

    if ecosystem == "node":
        build_tool = "npm-script" if "build" in script_keys else "none"
        test_tool = "npm-script" if script_keys & {"test", "test:run", "test:unit"} else "none"
        lint_tool = "npm-script" if "lint" in script_keys else "none"
        has_build_config = "yes" if build_tool != "none" else "no"
        has_test_config = "yes" if test_tool != "none" else "no"
        has_lint_config = "yes" if lint_tool != "none" else "no"
    elif ecosystem == "java-maven":
        build_tool = "maven"
        test_tool = "maven"
        lint_tool = "none"
        has_build_config = has_test_config = "yes"
        has_lint_config = "no"
    elif ecosystem == "dotnet":
        build_tool = "dotnet"
        test_tool = "dotnet" if _contains_test_file(project_root) else "none"
        lint_tool = "none"
        has_build_config = "yes"
        has_test_config = "yes" if test_tool != "none" else "no"
        has_lint_config = "no"
    elif ecosystem == "python":
        build_tool = "python-check"
        test_tool = "pytest/manage.py" if _contains_test_file(project_root) else "none"
        lint_tool = "none"
        has_build_config = "yes" if (project_root / "manage.py").exists() or has_requirements or has_pyproject else "no"
        has_test_config = "yes" if test_tool != "none" else "no"
        has_lint_config = "no"
    else:
        build_tool = test_tool = lint_tool = "none"
        has_build_config = has_test_config = has_lint_config = "no"

    return {
        "ecosystem": ecosystem,
        "package_manager": package_manager,
        "build_tool": build_tool,
        "test_tool": test_tool,
        "lint_tool": lint_tool,
        "has_build_config": has_build_config,
        "has_test_config": has_test_config,
        "has_lint_config": has_lint_config,
        "requires_services": "yes" if has_compose or _requires_external_services(project_root) else "no",
        "readme_run_command_detected": "yes" if README_COMMAND_RE.search(readme_text) else "no",
        "dockerfile_present": "yes" if dockerfile_paths else "no",
        "docker_compose_present": "yes" if compose_paths else "no",
        "dockerfile_paths": serialize_list(_relative(path, project_root) for path in dockerfile_paths),
        "docker_compose_paths": serialize_list(_relative(path, project_root) for path in compose_paths),
    }


def _find_dockerfiles(root: Path) -> list[Path]:
    return sorted(path for path in _walk_files(root) if path.name == "Dockerfile")


def _find_compose_files(root: Path) -> list[Path]:
    names = {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
    return sorted(path for path in _walk_files(root) if path.name in names)


def _contains_test_file(root: Path) -> bool:
    return any(TEST_NAME_RE.search(_relative(path, root)) for path in _walk_files(root))


def _requires_external_services(root: Path) -> bool:
    hints = ("postgres", "mysql", "redis", "mongodb", "rabbitmq", "kafka", "supabase")
    for file_path in _walk_files(root):
        if file_path.suffix.lower() not in {".json", ".yml", ".yaml", ".properties", ".toml", ".env", ".py", ".js", ".ts", ".java", ".cs"}:
            continue
        try:
            text = safe_read_text(file_path).lower()
        except OSError:
            continue
        if any(hint in text for hint in hints):
            return True
    return False


def project_unit_rows(units: Sequence[ProjectUnit], data_root: Path, execution_backend: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    execution_enabled = execution_backend != "none"
    policy = {
        "local": "local-hybrid-enabled",
        "docker": "docker-container-matrix-enabled",
        "none": "static-only-disabled",
    }.get(execution_backend, execution_backend)
    for unit in units:
        rows.append(
            {
                "student_id": unit.student_id,
                "unit_id": unit.unit_id,
                "artifact_root": project_relative(unit.artifact_root, data_root),
                "project_root": project_relative(unit.project_root, data_root),
                "ecosystem": unit.ecosystem,
                "marker_files": serialize_list(unit.marker_files),
                "package_manager": unit.package_manager,
                "build_tool": unit.build_tool,
                "test_tool": unit.test_tool,
                "lint_tool": unit.lint_tool,
                "has_build_config": unit.has_build_config,
                "has_test_config": unit.has_test_config,
                "has_lint_config": unit.has_lint_config,
                "requires_services": unit.requires_services,
                "readme_run_command_detected": unit.readme_run_command_detected,
                "dockerfile_present": unit.dockerfile_present,
                "dockerfile_paths": serialize_list(unit.dockerfile_paths),
                "docker_compose_present": unit.docker_compose_present,
                "docker_compose_paths": serialize_list(unit.docker_compose_paths),
                "execution_attempted": "yes" if execution_enabled and unit.ecosystem not in {"unknown", "docker-compose"} else "no",
                "execution_policy": policy,
                "notes": _unit_notes(unit),
            }
        )
    return rows


def _unit_notes(unit: ProjectUnit) -> str:
    notes: list[str] = []
    if unit.ecosystem == "docker-compose":
        notes.append("docker-compose detected but not auto-started")
    if unit.dockerfile_present == "yes":
        notes.append("Dockerfile detected")
    if unit.docker_compose_present == "yes":
        notes.append("Docker Compose config detected")
    if unit.requires_services == "yes":
        notes.append("external services likely required")
    if unit.has_build_config == "no":
        notes.append("no build/check command detected")
    if unit.has_test_config == "no":
        notes.append("no test command detected")
    return serialize_list(notes)


def build_execution_specs(unit: ProjectUnit, root: Path) -> list[StepSpec]:
    specs: list[StepSpec] = []
    if unit.ecosystem == "node":
        if unit.package_manager == "pnpm":
            specs.append(StepSpec("install", ("pnpm", "install", "--frozen-lockfile"), 180, "pnpm"))
            runner = ("pnpm",)
        elif unit.package_manager == "yarn":
            specs.append(StepSpec("install", ("yarn", "install", "--frozen-lockfile"), 180, "yarn"))
            runner = ("yarn",)
        else:
            install_command = ("npm", "ci") if (root / "package-lock.json").exists() else ("npm", "install")
            specs.append(StepSpec("install", install_command, 180, "npm"))
            runner = ("npm", "run")
        package_data = _load_package_json(root / "package.json")
        scripts = package_data.get("scripts") if isinstance(package_data.get("scripts"), dict) else {}
        if isinstance(scripts, dict) and "build" in scripts:
            specs.append(StepSpec("build", (*runner, "build"), 150, unit.package_manager))
        if isinstance(scripts, dict) and "lint" in scripts:
            specs.append(StepSpec("lint", (*runner, "lint"), 120, unit.package_manager))
        if isinstance(scripts, dict):
            for test_script in ("test:run", "test:unit", "test"):
                if test_script in scripts:
                    specs.append(StepSpec("test", (*runner, test_script), 150, unit.package_manager))
                    break
            for runtime_script in ("start", "dev"):
                if runtime_script in scripts:
                    specs.append(StepSpec("runtime", (*runner, runtime_script), 12, unit.package_manager))
                    break
    elif unit.ecosystem == "python":
        venv_python = ".venv/bin/python"
        specs.append(StepSpec("prepare_env", ("python3", "-m", "venv", ".venv"), 90, "python3"))
        install_command = (
            (venv_python, "-m", "pip", "install", "-r", "requirements.txt")
            if (root / "requirements.txt").exists()
            else (venv_python, "-m", "pip", "install", ".")
        )
        specs.append(StepSpec("install", install_command, 180))
        if (root / "manage.py").exists():
            specs.append(StepSpec("build", (venv_python, "manage.py", "check"), 90))
            if _contains_test_file(root):
                specs.append(StepSpec("test", (venv_python, "manage.py", "test"), 150))
            specs.append(StepSpec("runtime", (venv_python, "manage.py", "runserver", "127.0.0.1:{port}"), 12))
        elif _contains_test_file(root):
            specs.append(StepSpec("build", (venv_python, "-m", "compileall", "-q", "."), 90))
            specs.append(StepSpec("test", (venv_python, "-m", "pytest"), 150))
        elif unit.has_build_config == "yes":
            specs.append(StepSpec("build", (venv_python, "-m", "compileall", "-q", "."), 90))
    elif unit.ecosystem == "java-maven":
        specs.append(StepSpec("build", ("mvn", "-DskipTests", "package"), 180, "mvn"))
        specs.append(StepSpec("test", ("mvn", "test"), 180, "mvn"))
    elif unit.ecosystem == "dotnet":
        specs.append(StepSpec("build", ("dotnet", "build", "--nologo"), 180, "dotnet"))
        if _contains_test_file(root):
            specs.append(StepSpec("test", ("dotnet", "test", "--nologo"), 180, "dotnet"))
    return specs


def execute_project_units(units: Sequence[ProjectUnit], data_root: Path, execution_enabled: bool) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    keep_workdirs = keep_technical_workdirs()
    if not execution_enabled:
        for unit in units:
            rows.append(_execution_row(unit, data_root, "execution_disabled", "", "not_run", None, 0, "execution_disabled", "", ""))
        return rows

    work_root = WORK_ROOT / "artifact_runs"
    work_root.mkdir(parents=True, exist_ok=True)
    for unit in units:
        if unit.ecosystem in {"unknown", "docker-compose"}:
            rows.append(_execution_row(unit, data_root, "execution_skipped", "", "not_run", None, 0, unit.ecosystem, "", ""))
            continue
        unit_work_root = work_root / unit.student_id / unit.unit_id
        if unit_work_root.exists():
            shutil.rmtree(unit_work_root)
        try:
            shutil.copytree(unit.project_root, unit_work_root, ignore=_copy_ignore)
        except OSError as error:
            rows.append(_execution_row(unit, data_root, "copy", "copytree", "failed", None, 0, "copy_failed", "", str(error)))
            continue

        try:
            previous_success = True
            installed = False
            for spec in build_execution_specs(unit, unit_work_root):
                if spec.requires_tool and not _tool_available(spec.requires_tool):
                    rows.append(_execution_row(unit, data_root, spec.step, _command_text(spec.command), "tool_missing", None, 0, "tool_missing", "", f"{spec.requires_tool} not found"))
                    previous_success = False
                    if spec.step == "install":
                        break
                    continue
                if spec.step in {"build", "lint", "test", "runtime"} and not previous_success and not installed:
                    rows.append(_execution_row(unit, data_root, spec.step, _command_text(spec.command), "not_run", None, 0, "install_or_previous_step_failed", "", ""))
                    continue
                result = _run_runtime_smoke(spec.command, unit_work_root, spec.timeout_seconds) if spec.step == "runtime" else _run_command(spec.command, unit_work_root, spec.timeout_seconds, spec.step)
                rows.append(_execution_row_from_result(unit, data_root, result))
                if spec.step == "install" and result["status"] == "success":
                    installed = True
                if spec.step in {"install", "build"} and result["status"] != "success":
                    previous_success = False
                if spec.step in {"prepare_env", "install"} and result["status"] != "success":
                    break

            if unit.ecosystem == "node" and installed:
                rows.extend(_run_npm_audit(unit, data_root, unit_work_root))
        finally:
            if not keep_workdirs:
                shutil.rmtree(unit_work_root, ignore_errors=True)
    return rows


def _execution_row_from_result(unit: ProjectUnit, data_root: Path, result: dict[str, object]) -> dict[str, object]:
    return _execution_row(
        unit,
        data_root,
        str(result["step"]),
        str(result["command"]),
        str(result["status"]),
        result["exit_code"],
        result["duration_seconds"],
        str(result["failure_category"]),
        str(result["stdout_tail"]),
        str(result["stderr_tail"]),
    )


def _execution_row(
    unit: ProjectUnit,
    data_root: Path,
    step: str,
    command: str,
    status: str,
    exit_code: object,
    duration_seconds: object,
    failure_category: str,
    stdout_tail: str,
    stderr_tail: str,
) -> dict[str, object]:
    return {
        "student_id": unit.student_id,
        "unit_id": unit.unit_id,
        "project_root": project_relative(unit.project_root, data_root),
        "ecosystem": unit.ecosystem,
        "step": step,
        "command": command,
        "status": status,
        "exit_code": exit_code,
        "duration_seconds": duration_seconds,
        "failure_category": failure_category,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }


def _docker_row_to_execution_row(row: dict[str, object]) -> dict[str, object]:
    return {
        "student_id": row.get("student_id", ""),
        "unit_id": row.get("unit_id", ""),
        "project_root": row.get("project_root", ""),
        "ecosystem": row.get("ecosystem", ""),
        "step": row.get("step", ""),
        "command": row.get("command", ""),
        "status": row.get("status", ""),
        "exit_code": row.get("exit_code", ""),
        "duration_seconds": row.get("duration_seconds", ""),
        "failure_category": row.get("failure_category", ""),
        "stdout_tail": row.get("stdout_tail", ""),
        "stderr_tail": row.get("stderr_tail", ""),
    }


def _run_npm_audit(unit: ProjectUnit, data_root: Path, unit_work_root: Path) -> list[dict[str, object]]:
    started = time.monotonic()
    try:
        completed = subprocess.run(
            ["npm", "audit", "--json"],
            cwd=str(unit_work_root),
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "CI": "1", "NO_COLOR": "1"},
        )
    except subprocess.TimeoutExpired as error:
        result = {
            "step": "security_audit",
            "command": "npm audit --json",
            "status": "timeout",
            "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "failure_category": "timeout",
            "stdout_tail": _truncate_log(str(error.stdout or "")),
            "stderr_tail": _truncate_log(str(error.stderr or "")),
        }
        return [_execution_row_from_result(unit, data_root, result)]

    stdout = completed.stdout or ""
    result = {
        "step": "security_audit",
        "command": "npm audit --json",
        "status": "success" if completed.returncode == 0 else "failed",
        "exit_code": completed.returncode,
        "duration_seconds": round(time.monotonic() - started, 3),
        "failure_category": "none" if completed.returncode == 0 else "command_failed",
        "stdout_tail": _truncate_log(stdout),
        "stderr_tail": _truncate_log(completed.stderr or ""),
    }
    if completed.returncode not in {0, 1}:
        result["failure_category"] = _classify_failure("security_audit", "failed", f"{stdout}\n{completed.stderr}")
        return [_execution_row_from_result(unit, data_root, result)]
    try:
        audit_data = json.loads(stdout)
        vulnerabilities = audit_data.get("metadata", {}).get("vulnerabilities", {})
        total = int(vulnerabilities.get("total") or 0)
        category = "vulnerabilities_found" if total else "none"
        result["status"] = "success" if total == 0 else "failed"
        result["failure_category"] = category
        result["stderr_tail"] = serialize_list(f"{key}:{value}" for key, value in vulnerabilities.items() if key != "total")
    except (json.JSONDecodeError, TypeError, ValueError):
        result["failure_category"] = _classify_failure("security_audit", str(result["status"]), stdout)
    return [_execution_row_from_result(unit, data_root, result)]


def build_container_execution_specs(unit: ProjectUnit, root: Path) -> list[ContainerStepSpec]:
    specs: list[ContainerStepSpec] = []
    if unit.ecosystem == "node":
        package_data = _load_package_json(root / "package.json")
        scripts = package_data.get("scripts") if isinstance(package_data.get("scripts"), dict) else {}
        if unit.package_manager == "pnpm":
            specs.append(ContainerStepSpec("install", "corepack enable && pnpm install --frozen-lockfile", 180))
            runner = "pnpm"
        elif unit.package_manager == "yarn":
            specs.append(ContainerStepSpec("install", "corepack enable && yarn install --frozen-lockfile", 180))
            runner = "yarn"
        else:
            install_command = "npm ci" if (root / "package-lock.json").exists() else "npm install"
            specs.append(ContainerStepSpec("install", install_command, 180))
            runner = "npm run"
        if isinstance(scripts, dict) and "build" in scripts:
            specs.append(ContainerStepSpec("build", f"{runner} build", 180))
        if isinstance(scripts, dict) and "lint" in scripts:
            specs.append(ContainerStepSpec("lint", f"{runner} lint", 120))
        if isinstance(scripts, dict):
            for test_script in ("test:run", "test:unit", "test"):
                if test_script in scripts:
                    specs.append(ContainerStepSpec("test", f"{runner} {test_script}", 180))
                    break
            for runtime_script in ("start", "dev"):
                if runtime_script in scripts:
                    specs.append(ContainerStepSpec("runtime", f"{runner} {runtime_script}", 12))
                    break
    elif unit.ecosystem == "python":
        install = "python -m pip install -r requirements.txt" if (root / "requirements.txt").exists() else "python -m pip install ."
        specs.append(ContainerStepSpec("install", install, 180))
        if (root / "manage.py").exists():
            specs.append(ContainerStepSpec("build", "python manage.py check", 90))
            if _contains_test_file(root):
                specs.append(ContainerStepSpec("test", "python manage.py test", 180))
            specs.append(ContainerStepSpec("runtime", "python manage.py runserver 0.0.0.0:{port}", 12))
        elif _contains_test_file(root):
            specs.append(ContainerStepSpec("build", "python -m compileall -q .", 90))
            specs.append(ContainerStepSpec("test", "python -m pytest", 180))
        elif unit.has_build_config == "yes":
            specs.append(ContainerStepSpec("build", "python -m compileall -q .", 90))
    elif unit.ecosystem == "java-maven":
        if (root / "mvnw").exists():
            specs.append(ContainerStepSpec("build", "chmod +x ./mvnw && ./mvnw -B -DskipTests package", 240))
            specs.append(ContainerStepSpec("test", "chmod +x ./mvnw && ./mvnw -B test", 240))
        else:
            specs.append(ContainerStepSpec("build", "mvn -B -DskipTests package", 240))
            specs.append(ContainerStepSpec("test", "mvn -B test", 240))
    elif unit.ecosystem == "dotnet":
        specs.append(ContainerStepSpec("install", "dotnet restore --nologo", 180))
        specs.append(ContainerStepSpec("build", "dotnet build --nologo --no-restore", 240))
        if _contains_test_file(root):
            specs.append(ContainerStepSpec("test", "dotnet test --nologo --no-restore", 240))
    return specs


def _run_container_command(image: str, work_root: Path, spec: ContainerStepSpec) -> dict[str, object]:
    command = _docker_run_command(image, work_root, spec.shell_command)
    return _run_command(command, work_root, spec.timeout_seconds, spec.step)


def _run_docker_runtime_smoke(
    unit: ProjectUnit,
    image: str,
    environment: str,
    work_root: Path,
    spec: ContainerStepSpec,
) -> dict[str, object]:
    port = _find_free_port()
    shell_command = spec.shell_command.replace("{port}", str(port))
    name = f"psi-runtime-{_safe_unit_slug(unit.unit_id).lower()}-{environment}-{uuid.uuid4().hex[:8]}"
    command = (
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "-v",
        f"{work_root.resolve()}:/workspace",
        "-w",
        "/workspace",
        "-e",
        "CI=1",
        "-e",
        "NO_COLOR=1",
        "-e",
        f"PORT={port}",
        "-e",
        "HOST=0.0.0.0",
        image,
        "sh",
        "-lc",
        shell_command,
    )
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            list(command),
            cwd=str(work_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError as error:
        return {
            "step": "runtime",
            "command": _command_text(command),
            "status": "failed",
            "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "failure_category": _classify_failure("runtime", "failed", str(error)),
            "stdout_tail": "",
            "stderr_tail": _truncate_log(str(error)),
        }
    try:
        time.sleep(spec.timeout_seconds)
        returncode = process.poll()
        if returncode is None:
            subprocess.run(("docker", "rm", "-f", name), check=False, capture_output=True, text=True, timeout=10)
            stdout, stderr = process.communicate(timeout=5)
            status = "success"
            category = "none"
            exit_code = None
        else:
            stdout, stderr = process.communicate(timeout=5)
            status = "failed"
            category = _classify_failure("runtime", status, f"{stdout}\n{stderr}")
            exit_code = returncode
    except Exception as error:
        subprocess.run(("docker", "rm", "-f", name), check=False, capture_output=True, text=True, timeout=10)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            stdout, stderr = "", str(error)
        status = "failed"
        category = _classify_failure("runtime", status, f"{stdout}\n{stderr}\n{error}")
        exit_code = process.returncode
    return {
        "step": "runtime",
        "command": _command_text(command),
        "status": status,
        "exit_code": exit_code,
        "duration_seconds": round(time.monotonic() - started, 3),
        "failure_category": category,
        "stdout_tail": _truncate_log(stdout or ""),
        "stderr_tail": _truncate_log(stderr or ""),
    }


def _run_container_npm_audit(unit: ProjectUnit, data_root: Path, environment: str, image: str, work_root: Path) -> dict[str, object]:
    command = _docker_run_command(image, work_root, "npm audit --json")
    started = time.monotonic()
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(work_root),
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "CI": "1", "NO_COLOR": "1"},
        )
    except subprocess.TimeoutExpired as error:
        result = {
            "step": "security_audit",
            "command": _command_text(command),
            "status": "timeout",
            "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "failure_category": "timeout",
            "stdout_tail": _truncate_log(str(error.stdout or "")),
            "stderr_tail": _truncate_log(str(error.stderr or "")),
        }
        return _docker_execution_row_from_result(unit, data_root, "container_matrix", environment, image, result)

    stdout = completed.stdout or ""
    result = {
        "step": "security_audit",
        "command": _command_text(command),
        "status": "success" if completed.returncode == 0 else "failed",
        "exit_code": completed.returncode,
        "duration_seconds": round(time.monotonic() - started, 3),
        "failure_category": "none" if completed.returncode == 0 else "command_failed",
        "stdout_tail": _truncate_log(stdout),
        "stderr_tail": _truncate_log(completed.stderr or ""),
    }
    if completed.returncode not in {0, 1}:
        result["failure_category"] = _classify_failure("security_audit", "failed", f"{stdout}\n{completed.stderr}")
        return _docker_execution_row_from_result(unit, data_root, "container_matrix", environment, image, result)
    try:
        audit_data = json.loads(stdout)
        vulnerabilities = audit_data.get("metadata", {}).get("vulnerabilities", {})
        total = int(vulnerabilities.get("total") or 0)
        result["status"] = "success" if total == 0 else "failed"
        result["failure_category"] = "vulnerabilities_found" if total else "none"
        result["stderr_tail"] = serialize_list(f"{key}:{value}" for key, value in vulnerabilities.items() if key != "total")
    except (json.JSONDecodeError, TypeError, ValueError):
        result["failure_category"] = _classify_failure("security_audit", str(result["status"]), stdout)
    return _docker_execution_row_from_result(unit, data_root, "container_matrix", environment, image, result)


def _docker_image_matrix(unit: ProjectUnit) -> list[tuple[str, str]]:
    if unit.ecosystem == "node":
        return [("node20", "node:20-bookworm"), ("node22", "node:22-bookworm")]
    if unit.ecosystem == "python":
        return [("python311", "python:3.11-bookworm"), ("python312", "python:3.12-bookworm")]
    if unit.ecosystem == "java-maven":
        return [
            ("jdk8", "maven:3.9-eclipse-temurin-8"),
            ("jdk11", "maven:3.9-eclipse-temurin-11"),
            ("jdk17", "maven:3.9-eclipse-temurin-17"),
            ("jdk21", "maven:3.9-eclipse-temurin-21"),
        ]
    if unit.ecosystem == "dotnet":
        return [("dotnet8", "mcr.microsoft.com/dotnet/sdk:8.0")]
    return []


def _docker_run_command(image: str, work_root: Path, shell_command: str) -> tuple[str, ...]:
    return (
        "docker",
        "run",
        "--rm",
        "-v",
        f"{work_root.resolve()}:/workspace",
        "-w",
        "/workspace",
        "-e",
        "CI=1",
        "-e",
        "NO_COLOR=1",
        image,
        "sh",
        "-lc",
        shell_command,
    )


def _docker_execution_row(
    unit: ProjectUnit,
    data_root: Path,
    strategy: str,
    environment: str,
    image: str,
    step: str,
    command: str,
    status: str,
    exit_code: object,
    duration_seconds: object,
    failure_category: str,
    stdout_tail: str,
    stderr_tail: str,
) -> dict[str, object]:
    return {
        "student_id": unit.student_id,
        "unit_id": unit.unit_id,
        "project_root": project_relative(unit.project_root, data_root),
        "ecosystem": unit.ecosystem,
        "strategy": strategy,
        "environment": environment,
        "image": image,
        "step": step,
        "command": command,
        "status": status,
        "exit_code": exit_code,
        "duration_seconds": duration_seconds,
        "failure_category": failure_category,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }


def _docker_execution_row_from_result(
    unit: ProjectUnit,
    data_root: Path,
    strategy: str,
    environment: str,
    image: str,
    result: dict[str, object],
) -> dict[str, object]:
    return _docker_execution_row(
        unit,
        data_root,
        strategy,
        environment,
        image,
        str(result["step"]),
        str(result["command"]),
        str(result["status"]),
        result["exit_code"],
        result["duration_seconds"],
        str(result["failure_category"]),
        str(result["stdout_tail"]),
        str(result["stderr_tail"]),
    )


def docker_build_matrix_rows(
    units: Sequence[ProjectUnit],
    data_root: Path,
    docker_enabled: bool,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    keep_workdirs = keep_technical_workdirs()
    if not docker_enabled or not docker_matrix_enabled():
        category = "docker_execution_disabled" if not docker_enabled else "docker_matrix_disabled"
        for unit in units:
            for environment, image in _docker_image_matrix(unit) or [("none", "")]:
                rows.append(
                    _docker_execution_row(
                        unit,
                        data_root,
                        "container_matrix",
                        environment,
                        image,
                        "build",
                        "",
                        "not_run",
                        None,
                        0,
                        category,
                        "",
                        "",
                    )
                )
        return rows

    if not docker_available():
        for unit in units:
            for environment, image in _docker_image_matrix(unit) or [("none", "")]:
                rows.append(
                    _docker_execution_row(
                        unit,
                        data_root,
                        "container_matrix",
                        environment,
                        image,
                        "build",
                        "",
                        "tool_missing",
                        None,
                        0,
                        "docker_unavailable",
                        "",
                        "docker not available",
                    )
                )
        return rows

    work_root = WORK_ROOT / "docker_runs"
    work_root.mkdir(parents=True, exist_ok=True)
    for unit in units:
        matrix = _docker_image_matrix(unit)
        if not matrix:
            continue
        unit_work_root = work_root / unit.student_id / unit.unit_id
        if unit_work_root.exists():
            shutil.rmtree(unit_work_root)
        unit_work_root.mkdir(parents=True, exist_ok=True)
        try:
            for environment, image in matrix:
                env_work_root = unit_work_root / environment
                if env_work_root.exists():
                    shutil.rmtree(env_work_root)
                try:
                    shutil.copytree(unit.project_root, env_work_root, ignore=_copy_ignore)
                except OSError as error:
                    rows.append(
                        _docker_execution_row(
                            unit,
                            data_root,
                            "container_matrix",
                            environment,
                            image,
                            "copy",
                            "copytree",
                            "failed",
                            None,
                            0,
                            "copy_failed",
                            "",
                            str(error),
                        )
                    )
                    continue
                specs = build_container_execution_specs(unit, env_work_root)
                if not specs:
                    rows.append(
                        _docker_execution_row(
                            unit,
                            data_root,
                            "container_matrix",
                            environment,
                            image,
                            "build",
                            "",
                            "not_run",
                            None,
                            0,
                            unit.ecosystem,
                            "",
                            "",
                        )
                    )
                    continue
                previous_success = True
                installed = False
                for spec in specs:
                    command = _command_text(_docker_run_command(image, env_work_root, spec.shell_command))
                    if spec.step in {"build", "lint", "test", "runtime"} and not previous_success and not installed:
                        rows.append(
                            _docker_execution_row(
                                unit,
                                data_root,
                                "container_matrix",
                                environment,
                                image,
                                spec.step,
                                command,
                                "not_run",
                                None,
                                0,
                                "install_or_previous_step_failed",
                                "",
                                "",
                            )
                        )
                        continue
                    result = (
                        _run_docker_runtime_smoke(unit, image, environment, env_work_root, spec)
                        if spec.step == "runtime"
                        else _run_container_command(image, env_work_root, spec)
                    )
                    rows.append(_docker_execution_row_from_result(unit, data_root, "container_matrix", environment, image, result))
                    if spec.step == "install" and result["status"] == "success":
                        installed = True
                    if spec.step in {"install", "build"} and result["status"] != "success":
                        previous_success = False
                if unit.ecosystem == "node" and installed:
                    rows.append(_run_container_npm_audit(unit, data_root, environment, image, env_work_root))
        finally:
            if not keep_workdirs:
                shutil.rmtree(unit_work_root, ignore_errors=True)
    return rows


def docker_environment_rows(
    units: Sequence[ProjectUnit],
    data_root: Path,
    docker_enabled: bool,
    matrix_rows: Sequence[dict[str, object]],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    docker_ok = docker_available() if docker_enabled else False
    matrix_by_unit: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in matrix_rows:
        matrix_by_unit[str(row["unit_id"])].append(row)

    for unit in units:
        unit_matrix = matrix_by_unit.get(unit.unit_id, [])
        build_matrix = [row for row in unit_matrix if row.get("step") == "build"]
        attempted_matrix = [row for row in build_matrix if row.get("status") not in {"not_run", "tool_missing"}]
        success_matrix = [row for row in build_matrix if row.get("status") == "success"]
        success_environments = sorted({str(row.get("environment")) for row in success_matrix})

        dockerfile_status = "not_run"
        dockerfile_failure = "no_dockerfile"
        dockerfile_command = ""
        dockerfile_duration: object = 0
        compose_status = "not_run"
        compose_failure = "no_compose_file"
        compose_command = ""
        compose_duration: object = 0

        if not docker_enabled:
            dockerfile_failure = compose_failure = "docker_execution_disabled"
        elif not docker_ok:
            dockerfile_status = compose_status = "tool_missing"
            dockerfile_failure = compose_failure = "docker_unavailable"
        else:
            first_dockerfile = unit.project_root / "Dockerfile"
            if not dockerfile_build_enabled() and unit.dockerfile_present == "yes":
                dockerfile_failure = "dockerfile_build_disabled"
            elif first_dockerfile and first_dockerfile.exists():
                rel_dockerfile = _relative(first_dockerfile, unit.project_root)
                tag = f"psi-artifact-{_safe_unit_slug(unit.unit_id).lower()}:latest"
                command = ("docker", "build", "-f", rel_dockerfile, "-t", tag, ".")
                result = _run_command(command, unit.project_root, 300, "dockerfile_build")
                dockerfile_status = str(result["status"])
                dockerfile_failure = str(result["failure_category"])
                dockerfile_command = str(result["command"])
                dockerfile_duration = result["duration_seconds"]
            elif unit.dockerfile_present == "yes":
                dockerfile_failure = "no_direct_dockerfile"

            first_compose = next((unit.project_root / path for path in unit.docker_compose_paths), None)
            if first_compose and first_compose.exists():
                rel_compose = _relative(first_compose, unit.project_root)
                config_command = ("docker", "compose", "-f", rel_compose, "config")
                config_result = _run_command(config_command, unit.project_root, 120, "docker_compose_config")
                compose_status = str(config_result["status"])
                compose_failure = str(config_result["failure_category"])
                compose_command = str(config_result["command"])
                compose_duration = config_result["duration_seconds"]
                if compose_status == "success" and docker_compose_build_enabled():
                    build_command = ("docker", "compose", "-f", rel_compose, "build")
                    build_result = _run_command(build_command, unit.project_root, 420, "docker_compose_build")
                    compose_status = str(build_result["status"])
                    compose_failure = str(build_result["failure_category"])
                    compose_command = str(build_result["command"])
                    compose_duration = build_result["duration_seconds"]

        rows.append(
            {
                "student_id": unit.student_id,
                "unit_id": unit.unit_id,
                "project_root": project_relative(unit.project_root, data_root),
                "ecosystem": unit.ecosystem,
                "dockerfile_present": unit.dockerfile_present,
                "dockerfile_paths": serialize_list(unit.dockerfile_paths),
                "docker_compose_present": unit.docker_compose_present,
                "docker_compose_paths": serialize_list(unit.docker_compose_paths),
                "docker_execution_enabled": "yes" if docker_enabled else "no",
                "docker_available": "yes" if docker_ok else "no",
                "dockerfile_build_status": dockerfile_status,
                "dockerfile_build_failure_category": dockerfile_failure,
                "dockerfile_build_command": dockerfile_command,
                "dockerfile_build_duration_seconds": dockerfile_duration,
                "compose_check_status": compose_status,
                "compose_check_failure_category": compose_failure,
                "compose_check_command": compose_command,
                "compose_check_duration_seconds": compose_duration,
                "container_matrix_attempted": "yes" if attempted_matrix else "no",
                "container_matrix_success_count": len(success_environments),
                "container_matrix_failure_categories": _dominant_failures(unit_matrix),
                "best_container_environment": success_environments[0] if success_environments else "",
                "notes": _docker_environment_notes(
                    unit,
                    docker_enabled,
                    docker_ok,
                    dockerfile_status,
                    dockerfile_failure,
                    compose_status,
                    compose_failure,
                    unit_matrix,
                ),
            }
        )
    return rows


def _docker_environment_notes(
    unit: ProjectUnit,
    docker_enabled: bool,
    docker_ok: bool,
    dockerfile_status: str,
    dockerfile_failure: str,
    compose_status: str,
    compose_failure: str,
    matrix_rows: Sequence[dict[str, object]],
) -> str:
    notes: list[str] = []
    if not docker_enabled:
        notes.append("docker execution disabled")
    elif not docker_ok:
        notes.append("docker unavailable")
    if unit.dockerfile_present == "no":
        notes.append("no Dockerfile")
    elif dockerfile_failure == "dockerfile_build_disabled":
        notes.append("Dockerfile build disabled")
    elif dockerfile_status != "success":
        notes.append("Dockerfile build did not succeed")
    if unit.docker_compose_present == "yes" and compose_failure == "docker_execution_disabled":
        notes.append("Docker Compose execution disabled")
    elif unit.docker_compose_present == "yes" and compose_status != "success":
        notes.append("Docker Compose config/build did not succeed")
    build_rows = [row for row in matrix_rows if row.get("step") == "build"]
    if build_rows and not any(row.get("status") == "success" for row in build_rows):
        notes.append("no container matrix environment succeeded")
    return serialize_list(notes)


def code_quality_rows(units: Sequence[ProjectUnit], data_root: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for unit in units:
        source_files = [path for path in _walk_files(unit.project_root) if path.suffix.lower() in SOURCE_EXTENSIONS]
        loc_by_lang: Counter[str] = Counter()
        total_loc = 0
        test_files = 0
        todo_count = 0
        complexity_scores: list[int] = []
        long_function_count = 0
        long_class_count = 0
        very_long_file_count = 0
        commented_block_count = 0
        duplicate_counter: Counter[str] = Counter()

        for path in source_files:
            try:
                text = safe_read_text(path)
            except OSError:
                continue
            rel = _relative(path, unit.project_root)
            language = SOURCE_EXTENSIONS[path.suffix.lower()]
            lines = text.splitlines()
            code_lines = [line for line in lines if line.strip()]
            loc = len(code_lines)
            total_loc += loc
            loc_by_lang[language] += loc
            if TEST_NAME_RE.search(rel):
                test_files += 1
            todo_count += sum(1 for line in lines if "todo" in line.lower() or "fixme" in line.lower())
            complexity_scores.append(1 + len(CONTROL_FLOW_RE.findall(text)))
            if loc >= 500:
                very_long_file_count += 1
            long_function_count += _count_long_blocks(lines, path.suffix.lower(), kind="function")
            long_class_count += _count_long_blocks(lines, path.suffix.lower(), kind="class")
            commented_block_count += _count_large_comment_blocks(lines)
            for chunk in _normalized_duplicate_chunks(lines):
                duplicate_counter[chunk] += 1

        repeated_chunks = sum(count - 1 for count in duplicate_counter.values() if count > 1)
        rows.append(
            {
                "student_id": unit.student_id,
                "unit_id": unit.unit_id,
                "project_root": project_relative(unit.project_root, data_root),
                "source_file_count": len(source_files),
                "test_file_count": test_files,
                "test_file_ratio": round(test_files / len(source_files), 4) if source_files else 0,
                "total_source_loc": total_loc,
                "loc_by_language": serialize_list(f"{language}:{count}" for language, count in loc_by_lang.most_common()),
                "very_long_file_count": very_long_file_count,
                "long_function_count": long_function_count,
                "long_class_count": long_class_count,
                "max_complexity_estimate": max(complexity_scores) if complexity_scores else 0,
                "mean_complexity_estimate": round(sum(complexity_scores) / len(complexity_scores), 3) if complexity_scores else 0,
                "duplicate_block_estimate": repeated_chunks,
                "todo_fixme_count": todo_count,
                "large_commented_block_count": commented_block_count,
                "quality_flags": _quality_flags(total_loc, len(source_files), test_files, very_long_file_count, long_function_count, repeated_chunks, todo_count),
            }
        )
    return rows


def code_size_distribution_rows(units: Sequence[ProjectUnit], data_root: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    file_buckets = [(0, 50), (50, 100), (100, 200), (200, 500), (500, 1000), (1000, 2000), (2000, None)]
    function_buckets = [(0, 20), (20, 50), (50, 80), (80, 150), (150, 300), (300, None)]
    class_buckets = [(0, 100), (100, 250), (250, 500), (500, 1000), (1000, None)]

    for unit in units:
        source_files = [path for path in _walk_files(unit.project_root) if path.suffix.lower() in SOURCE_EXTENSIONS]
        file_lengths: list[int] = []
        function_lengths: list[int] = []
        class_lengths: list[int] = []
        for path in source_files:
            try:
                text = safe_read_text(path)
            except OSError:
                continue
            lines = text.splitlines()
            file_lengths.append(sum(1 for line in lines if line.strip()))
            function_lengths.extend(_block_lengths(lines, path.suffix.lower(), kind="function"))
            class_lengths.extend(_block_lengths(lines, path.suffix.lower(), kind="class"))

        rows.extend(_distribution_rows_for_metric(unit, data_root, "file_loc", file_lengths, file_buckets, 500))
        rows.extend(_distribution_rows_for_metric(unit, data_root, "function_length", function_lengths, function_buckets, 80))
        rows.extend(_distribution_rows_for_metric(unit, data_root, "class_length", class_lengths, class_buckets, 250))
    return rows


def _distribution_rows_for_metric(
    unit: ProjectUnit,
    data_root: Path,
    metric_type: str,
    values: Sequence[int],
    buckets: Sequence[tuple[int, int | None]],
    threshold: int,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for lower, upper in buckets:
        if upper is None:
            count = sum(1 for value in values if value >= lower)
            label = f"{lower}+"
        else:
            count = sum(1 for value in values if lower <= value < upper)
            label = f"{lower}-{upper - 1}"
        rows.append(
            {
                "student_id": unit.student_id,
                "unit_id": unit.unit_id,
                "project_root": project_relative(unit.project_root, data_root),
                "metric_type": metric_type,
                "bucket": label,
                "min_inclusive": lower,
                "max_exclusive": upper if upper is not None else "",
                "item_count": count,
                "threshold_reference": threshold,
            }
        )
    return rows


def _count_long_blocks(lines: Sequence[str], suffix: str, kind: str) -> int:
    return sum(1 for length in _block_lengths(lines, suffix, kind) if length >= (80 if kind == "function" else 250))


def _block_lengths(lines: Sequence[str], suffix: str, kind: str) -> list[int]:
    starts: list[int] = []
    if kind == "function":
        if suffix == ".py":
            pattern = re.compile(r"^\s*def\s+\w+\s*\(")
        elif suffix in {".java", ".cs"}:
            pattern = re.compile(r"^\s*(public|private|protected|static|async|\s)+[\w<>\[\], ?]+\s+\w+\s*\([^;]*\)\s*\{?")
        else:
            pattern = re.compile(r"\b(function\s+\w+|\w+\s*=\s*\([^)]*\)\s*=>|\w+\s*\([^)]*\)\s*\{)")
    else:
        pattern = re.compile(r"^\s*(class|interface|enum)\s+\w+") if suffix == ".py" else re.compile(r"\b(class|interface|enum)\s+\w+")
    for index, line in enumerate(lines):
        if pattern.search(line):
            starts.append(index)
    lengths: list[int] = []
    for offset, start in enumerate(starts):
        end = starts[offset + 1] if offset + 1 < len(starts) else len(lines)
        lengths.append(end - start)
    return lengths


def _count_large_comment_blocks(lines: Sequence[str]) -> int:
    count = 0
    run = 0
    in_block = False
    block_len = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("/*"):
            in_block = True
            block_len = 1
        elif in_block:
            block_len += 1
            if "*/" in stripped:
                if block_len >= 20:
                    count += 1
                in_block = False
                block_len = 0
        elif stripped.startswith(("#", "//")):
            run += 1
        else:
            if run >= 20:
                count += 1
            run = 0
    if run >= 20 or block_len >= 20:
        count += 1
    return count


def _normalized_duplicate_chunks(lines: Sequence[str], size: int = 6) -> Iterator[str]:
    normalized: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#", "/*", "*", "*/")):
            continue
        normalized.append(re.sub(r"\s+", "", stripped))
    for index in range(0, max(0, len(normalized) - size + 1)):
        chunk = "\n".join(normalized[index : index + size])
        if len(chunk) >= 120:
            yield chunk


def _quality_flags(total_loc: int, source_files: int, test_files: int, long_files: int, long_functions: int, duplicate_blocks: int, todos: int) -> str:
    flags: list[str] = []
    if source_files and test_files == 0:
        flags.append("no detected tests")
    if long_files:
        flags.append("very long files")
    if long_functions:
        flags.append("long functions")
    if duplicate_blocks >= 10:
        flags.append("duplication signal")
    if todos >= 20:
        flags.append("many TODO/FIXME markers")
    if total_loc == 0:
        flags.append("no source code detected")
    return serialize_list(flags)


def security_finding_rows(units: Sequence[ProjectUnit], data_root: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    seen: set[tuple[str, str, int, str]] = set()
    for unit in units:
        for path in _walk_files(unit.project_root):
            suffix = path.suffix.lower()
            if path.name == ".env":
                rows.append(_security_row(unit, data_root, path, 0, "dotenv_present", "medium", ".env file present; values redacted"))
                continue
            if suffix not in TEXT_SCAN_EXTENSIONS:
                continue
            try:
                text = safe_read_text(path)
            except (OSError, UnicodeDecodeError):
                continue
            for line_number, line in enumerate(text.splitlines(), start=1):
                findings: list[tuple[str, str, str]] = []
                if PRIVATE_KEY_RE.search(line):
                    findings.append(("private_key_material", "high", "private key marker found"))
                if GENERIC_API_KEY_RE.search(line):
                    findings.append(("api_key_pattern", "high", "API key-like token found"))
                if _secret_assignment_present(line):
                    findings.append(("hardcoded_secret_assignment", "high", _redact_secret_line(line)))
                for finding_type, severity, evidence in findings:
                    key = (unit.unit_id, project_relative(path, data_root), line_number, finding_type)
                    if key not in seen:
                        rows.append(_security_row(unit, data_root, path, line_number, finding_type, severity, evidence))
                        seen.add(key)
    return rows


def _redact_secret_line(line: str) -> str:
    redacted = SECRET_ASSIGNMENT_RE.sub(lambda match: f"{match.group(1)}=<redacted>", line.strip())
    redacted = TOKEN_ASSIGNMENT_RE.sub(lambda match: f"{match.group(1)}=<redacted>", redacted)
    return redacted[:220]


def _secret_assignment_present(line: str) -> bool:
    for match in SECRET_ASSIGNMENT_RE.finditer(line):
        value = match.group(2)
        suffix = line[match.end() : match.end() + 1]
        if suffix == "(":
            continue
        if value.lower() in {"password", "secret", "token", "changeme", "example", "placeholder"}:
            continue
        return True
    return TOKEN_ASSIGNMENT_RE.search(line) is not None


def _security_row(unit: ProjectUnit, data_root: Path, path: Path, line_number: int, finding_type: str, severity: str, evidence: str) -> dict[str, object]:
    return {
        "student_id": unit.student_id,
        "unit_id": unit.unit_id,
        "project_root": project_relative(unit.project_root, data_root),
        "file_path": project_relative(path, data_root),
        "line_number": line_number,
        "finding_type": finding_type,
        "severity": severity,
        "redacted_evidence": evidence,
    }


def artifact_summary_rows(
    student_ids: Iterable[str],
    units: Sequence[ProjectUnit],
    execution_rows: Sequence[dict[str, object]],
    quality_rows: Sequence[dict[str, object]],
    security_rows: Sequence[dict[str, object]],
) -> list[dict[str, object]]:
    units_by_student: dict[str, list[ProjectUnit]] = defaultdict(list)
    for unit in units:
        units_by_student[unit.student_id].append(unit)
    exec_by_student: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in execution_rows:
        exec_by_student[str(row["student_id"])].append(row)
    quality_by_student: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in quality_rows:
        quality_by_student[str(row["student_id"])].append(row)
    security_by_student: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in security_rows:
        security_by_student[str(row["student_id"])].append(row)

    rows: list[dict[str, object]] = []
    for student_id in sorted(student_ids):
        student_units = units_by_student.get(student_id, [])
        student_exec = exec_by_student.get(student_id, [])
        student_quality = quality_by_student.get(student_id, [])
        student_security = security_by_student.get(student_id, [])
        rows.append(
            {
                "student_id": student_id,
                "detected_unit_count": len(student_units),
                "ecosystems": serialize_list(sorted({unit.ecosystem for unit in student_units})),
                "build_config_units": sum(1 for unit in student_units if unit.has_build_config == "yes"),
                "build_attempted_units": _count_units_with_step(student_exec, "build", attempted=True),
                "build_success_units": _count_units_with_step(student_exec, "build", success=True),
                "lint_config_units": sum(1 for unit in student_units if unit.has_lint_config == "yes"),
                "lint_success_units": _count_units_with_step(student_exec, "lint", success=True),
                "test_config_units": sum(1 for unit in student_units if unit.has_test_config == "yes"),
                "test_success_units": _count_units_with_step(student_exec, "test", success=True),
                "runtime_success_units": _count_units_with_step(student_exec, "runtime", success=True),
                "total_source_loc": sum(int(row.get("total_source_loc") or 0) for row in student_quality),
                "test_file_count": sum(int(row.get("test_file_count") or 0) for row in student_quality),
                "security_finding_count": len(student_security),
                "high_security_finding_count": sum(1 for row in student_security if row.get("severity") == "high"),
                "dominant_failure_categories": _dominant_failures(student_exec),
                "technical_state_category": _technical_state_category(student_units, student_exec, student_security),
            }
        )
    return rows


def _count_units_with_step(rows: Sequence[dict[str, object]], step: str, attempted: bool = False, success: bool = False) -> int:
    matching = [row for row in rows if row.get("step") == step]
    if attempted:
        matching = [row for row in matching if row.get("status") not in {"not_run", "tool_missing"}]
    if success:
        matching = [row for row in matching if row.get("status") == "success"]
    return len({str(row.get("unit_id")) for row in matching})


def _dominant_failures(rows: Sequence[dict[str, object]]) -> str:
    counter = Counter(
        str(row.get("failure_category"))
        for row in rows
        if row.get("failure_category") not in {"", "none", None} and row.get("status") not in {"success", "not_run"}
    )
    return serialize_list(f"{label}:{count}" for label, count in counter.most_common(5))


def _technical_state_category(units: Sequence[ProjectUnit], rows: Sequence[dict[str, object]], security_rows: Sequence[dict[str, object]]) -> str:
    if not units:
        return "no_project_detected"
    build_configured = [unit for unit in units if unit.has_build_config == "yes"]
    if not build_configured:
        return "static_only_or_unbuildable"
    build_success = _count_units_with_step(rows, "build", success=True)
    build_attempted = _count_units_with_step(rows, "build", attempted=True)
    high_security = sum(1 for row in security_rows if row.get("severity") == "high")
    if build_attempted == 0:
        return "not_executed"
    if build_success == len(build_configured) and high_security == 0:
        return "builds_without_high_security_findings"
    if build_success > 0:
        return "partially_buildable"
    return "build_failed"


def _execution_step_lines(execution_rows: Sequence[dict[str, object]]) -> list[str]:
    ordered_steps = ["prepare_env", "install", "build", "lint", "test", "runtime", "security_audit"]
    lines: list[str] = []
    for step in ordered_steps:
        rows = [row for row in execution_rows if row.get("step") == step]
        if not rows:
            continue
        status_counter = Counter(str(row.get("status") or "unknown") for row in rows)
        failure_counter = Counter(
            str(row.get("failure_category"))
            for row in rows
            if row.get("failure_category") not in {"", "none", None} and row.get("status") != "success"
        )
        statuses = serialize_list(f"{status}:{count}" for status, count in status_counter.most_common())
        failures = serialize_list(f"{failure}:{count}" for failure, count in failure_counter.most_common(4))
        line = f"- {step}: {len(rows)} krokov; stavy: {statuses}"
        if failures:
            line += f"; zlyhania: {failures}"
        lines.append(line + ".")
    return lines


def _execution_example_lines(execution_rows: Sequence[dict[str, object]], limit: int = 10) -> list[str]:
    interesting = [
        row
        for row in execution_rows
        if row.get("status") not in {"success", "not_run"} and row.get("step") not in {"execution_disabled", "execution_skipped"}
    ]
    if not interesting:
        return ["- Bez konkrétnych zlyhaných krokov v tomto behu."]
    lines: list[str] = []
    for row in interesting[:limit]:
        root = str(row.get("project_root") or "")
        stderr_tail = str(row.get("stderr_tail") or row.get("stdout_tail") or "").replace("\n", " ")
        snippet_text = stderr_tail[-240:] if len(stderr_tail) > 240 else stderr_tail
        snippet = f" Ukážka výstupu: {snippet_text}" if snippet_text else ""
        lines.append(
            f"- {row.get('student_id')} / {row.get('unit_id')} ({row.get('ecosystem')}, {row.get('step')}): "
            f"{row.get('status')} / {row.get('failure_category')} cez `{row.get('command')}` v `{root}`.{snippet}"
        )
    return lines


def _successful_execution_lines(execution_rows: Sequence[dict[str, object]], limit: int = 8) -> list[str]:
    successes = [
        row
        for row in execution_rows
        if row.get("status") == "success" and row.get("step") in {"build", "test", "lint", "runtime"}
    ]
    if not successes:
        return ["- Bez úspešných build/test/lint/runtime krokov v tomto behu."]
    return [
        f"- {row.get('student_id')} / {row.get('unit_id')} ({row.get('ecosystem')}, {row.get('step')}): `{row.get('command')}`."
        for row in successes[:limit]
    ]


def _security_example_lines(security_rows: Sequence[dict[str, object]], limit: int = 8) -> list[str]:
    if not security_rows:
        return ["- Bez redaktovaných bezpečnostných nálezov."]
    rows = sorted(security_rows, key=lambda row: (str(row.get("severity") != "high"), str(row.get("student_id")), str(row.get("file_path"))))
    return [
        f"- {row.get('student_id')} / {row.get('finding_type')} ({row.get('severity')}): "
        f"`{row.get('file_path')}:{row.get('line_number')}` -> {row.get('redacted_evidence')}"
        for row in rows[:limit]
    ]


def build_technical_artifact_report(
    unit_rows: Sequence[dict[str, object]],
    execution_rows: Sequence[dict[str, object]],
    docker_environment_rows_data: Sequence[dict[str, object]],
    docker_matrix_rows: Sequence[dict[str, object]],
    summary_rows: Sequence[dict[str, object]],
    security_rows: Sequence[dict[str, object]],
) -> str:
    unit_count = len(unit_rows)
    student_count = len({row["student_id"] for row in summary_rows})
    ecosystem_counter = Counter(str(row.get("ecosystem") or "unknown") for row in unit_rows)
    failure_counter = Counter(
        str(row.get("failure_category"))
        for row in execution_rows
        if row.get("failure_category") not in {"", "none", None} and row.get("status") not in {"success", "not_run"}
    )

    build_config = sum(1 for row in unit_rows if row.get("has_build_config") == "yes")
    test_config = sum(1 for row in unit_rows if row.get("has_test_config") == "yes")
    lint_config = sum(1 for row in unit_rows if row.get("has_lint_config") == "yes")
    build_attempted = _count_units_with_step(execution_rows, "build", attempted=True)
    build_success = _count_units_with_step(execution_rows, "build", success=True)
    test_success = _count_units_with_step(execution_rows, "test", success=True)
    lint_success = _count_units_with_step(execution_rows, "lint", success=True)
    runtime_success = _count_units_with_step(execution_rows, "runtime", success=True)
    execution_disabled = bool(execution_rows) and all(row.get("step") == "execution_disabled" for row in execution_rows)
    docker_enabled = any(row.get("docker_execution_enabled") == "yes" for row in docker_environment_rows_data)
    dockerfile_present = sum(1 for row in docker_environment_rows_data if row.get("dockerfile_present") == "yes")
    dockerfile_attempted = sum(
        1 for row in docker_environment_rows_data if row.get("dockerfile_build_status") not in {"not_run", "tool_missing"}
    )
    dockerfile_success = sum(1 for row in docker_environment_rows_data if row.get("dockerfile_build_status") == "success")
    dockerfile_disabled = sum(1 for row in docker_environment_rows_data if row.get("dockerfile_build_failure_category") == "dockerfile_build_disabled")
    compose_present = sum(1 for row in docker_environment_rows_data if row.get("docker_compose_present") == "yes")
    compose_success = sum(1 for row in docker_environment_rows_data if row.get("compose_check_status") == "success")
    compose_action = "build" if docker_compose_build_enabled() else "config kontrola"
    matrix_attempted = len(
        {
            str(row.get("unit_id"))
            for row in docker_matrix_rows
            if row.get("step") == "build" and row.get("status") not in {"not_run", "tool_missing"}
        }
    )
    matrix_success = len(
        {
            str(row.get("unit_id"))
            for row in docker_matrix_rows
            if row.get("step") == "build" and row.get("status") == "success"
        }
    )

    def percent(part: int, whole: int) -> str:
        return "0.0%" if whole == 0 else f"{(part / whole) * 100:.1f}%"

    scope_lines = [
        "# Technický report artefaktov",
        "",
        "## Rozsah",
        f"- Zahrnutí študenti: {student_count}.",
        f"- Detegované projektové jednotky vo finálnych artefaktoch: {unit_count}.",
        "- Pipeline analyzuje iba `artifacts/`; týždenné `genai/` snapshoty nie sú súčasťou tohto reportu.",
    ]
    if execution_disabled:
        scope_lines.append("- Technické spúšťanie bolo v tomto behu vypnuté; build/test/lint úspešnosť preto nie je meraná.")
    elif os.environ.get("PSI_TECH_EXECUTION_BACKEND", "").strip().lower() in {"docker", "container", "containers", "container-matrix", "matrix"}:
        scope_lines.append("- Build/test/lint/runtime kroky boli v tomto behu vyhodnocované cez štandardizovaný Docker kontajnerový matrix, nie cez lokálne nainštalované nástroje.")
    else:
        scope_lines.append("- Build/test/lint/runtime kroky boli v tomto behu vyhodnocované lokálnym hybridným runnerom.")
    if docker_enabled:
        scope_lines.append("- Docker backend bol v tomto behu zapnutý; výsledky kontajnerového overenia sú v samostatných sekciách a CSV.")
    else:
        scope_lines.append("- Docker backend bol v tomto behu vypnutý; Docker signály sú detegované staticky.")
    if os.environ.get("PSI_TECH_STUDENTS") or os.environ.get("PSI_TECH_STUDENT_LIMIT"):
        scope_lines.append("- Technická časť bola spustená iba na env premennou obmedzenej vzorke študentov.")

    lines = [
        *scope_lines,
        "",
        "## Build, testy a lint",
        f"- Jednotky s build/check konfiguráciou: {build_config} z {unit_count} ({percent(build_config, unit_count)}).",
        f"- Build/check reálne spustený: {build_attempted} jednotiek; úspešný: {build_success} ({percent(build_success, build_attempted)} zo spustených).",
        f"- Jednotky s test konfiguráciou: {test_config}; testy úspešné: {test_success} ({percent(test_success, test_config)} z nakonfigurovaných).",
        f"- Jednotky s lint konfiguráciou: {lint_config}; lint úspešný: {lint_success} ({percent(lint_success, lint_config)} z nakonfigurovaných).",
        f"- Runtime smoke úspešný: {runtime_success} projektových jednotiek.",
        "",
        "## Ekosystémy",
    ]
    if ecosystem_counter:
        lines.extend(f"- {ecosystem}: {count}" for ecosystem, count in ecosystem_counter.most_common())
    else:
        lines.append("- Neboli detegované žiadne projektové jednotky.")
    lines.extend(["", "## Najčastejšie technické problémy"])
    if failure_counter:
        lines.extend(f"- {failure}: {count}" for failure, count in failure_counter.most_common(8))
    else:
        lines.append("- Bez zachytených zlyhaní v spustených krokoch.")
    lines.extend(["", "## Docker a kontajnerové prostredia", f"- Jednotky s Dockerfile: {dockerfile_present} z {unit_count}."])
    if dockerfile_present and dockerfile_attempted == 0 and dockerfile_disabled:
        lines.append(
            f"- `docker build` podľa Dockerfile nebol v tomto behu spustený "
            f"({dockerfile_disabled} jednotiek malo Dockerfile, ale `PSI_TECH_DOCKERFILE_BUILD=0`)."
        )
    else:
        lines.append(
            f"- `docker build` podľa Dockerfile spustený: {dockerfile_attempted}; úspešný: {dockerfile_success} "
            f"({percent(dockerfile_success, dockerfile_attempted)} zo spustených)."
        )
    lines.extend(
        [
            f"- Jednotky s Docker Compose súborom: {compose_present} z {unit_count}.",
            f"- Úspešná Docker Compose {compose_action}: {compose_success} ({percent(compose_success, compose_present)} z jednotiek s Compose súborom).",
            f"- Kontajnerový build matrix spustený pre {matrix_attempted} jednotiek; aspoň jedno prostredie prešlo pri {matrix_success} jednotkách.",
        ]
    )
    docker_failure_counter = Counter(
        str(row.get("failure_category") or row.get("dockerfile_build_failure_category") or row.get("compose_check_failure_category"))
        for row in docker_matrix_rows
        if row.get("failure_category") not in {"", "none", None} and row.get("status") not in {"success", "not_run"}
    )
    if docker_failure_counter:
        lines.append("- Najčastejšie kontajnerové zlyhania: " + serialize_list(f"{label}:{count}" for label, count in docker_failure_counter.most_common(6)) + ".")
    high_security = sum(1 for row in security_rows if row.get("severity") == "high")
    lines.extend(
        [
            "",
            "## Detail vykonaných krokov",
            *_execution_step_lines(execution_rows),
            "",
            "## Konkrétne úspešné kroky",
            *_successful_execution_lines(execution_rows),
            "",
            "## Konkrétne zlyhania",
            *_execution_example_lines(execution_rows),
            "",
            "## Bezpečnostné signály",
            f"- Celkový počet redaktovaných bezpečnostných nálezov: {len(security_rows)}.",
            f"- Nálezy s vysokou závažnosťou: {high_security}.",
            "- Hodnoty potenciálnych tajomstiev sa do CSV ani reportu neexportujú; uvádza sa len redaktovaný dôkaz.",
            "",
            "## Príklady bezpečnostných nálezov",
            *_security_example_lines(security_rows),
            "",
            "## Výstupné CSV",
            "- `technical_project_units.csv`: detegované projektové jednotky, ekosystém, build/test/lint konfigurácia a README/run signály.",
            "- `technical_execution_results.csv`: každý spustený alebo preskočený krok vrátane príkazu, stavu, exit code, trvania a klasifikácie chyby.",
            "- `technical_docker_environment_analysis.csv`: Dockerfile/Compose signály, Docker build/compose výsledky a agregát kontajnerového matrixu.",
            "- `technical_build_matrix.csv`: výsledky kontajnerových build/execution krokov v image prostrediach, vrátane Java JDK 8/11/17/21 matrixu.",
            "- `technical_code_quality.csv`: LOC, počty testovacích súborov, dlhé funkcie/triedy, zložitosť, duplicity a TODO/FIXME signály.",
            "- `technical_code_size_distribution.csv`: histogramové intervaly dĺžok súborov, funkcií a tried pre metodické zdôvodnenie prahov.",
            "- `technical_security_findings.csv`: redaktované bezpečnostné nálezy bez exportu tajných hodnôt.",
            "- `technical_artifact_summary.csv`: agregovaný technický stav na úrovni študenta.",
            "",
        ]
    )
    return "\n".join(lines)


def build_technical_outputs_legend() -> str:
    return """# Legenda technických výstupov

Tento súbor vysvetľuje technické CSV výstupy generované artefaktovou pipeline. Vysvetlenia sa týkajú slovenských exportov v `<output>/sk/`.

## Metodické poznámky

- Pipeline analyzuje finálne `anonymized_repos/<student_id>/artifacts/`, nie týždenné `genai/` snapshoty.
- Projektová jednotka je samostatne detegovaný koreň projektu v rámci jedného `artifacts/` adresára, napríklad frontend, backend alebo celý root projekt.
- Pri statickej analýze sa ignorujú vendored/build adresáre ako `.git`, `node_modules`, `venv`, `.venv`, `dist`, `build`, `coverage`, `target`, `bin`, `obj`, `__pycache__`.
- LOC znamená počet neprázdnych riadkov v podporovaných zdrojových súboroch, nie presný počet sémantických riadkov kódu.
- Metriky zložitosti, dlhých funkcií/tried a duplicít sú heuristiky. Sú vhodné na porovnanie trendov a hľadanie podozrivých miest, nie ako presný náhradník manuálneho code review.

## `technical_project_units.csv`

Jeden riadok znamená jednu detegovanú projektovú jednotku.

| Stĺpec | Význam |
| --- | --- |
| `id_studenta` | Anonymizované ID študenta. |
| `id_projektovej_jednotky` | Stabilné ID detegovanej jednotky, zložené zo študenta, poradového čísla a názvu koreňa. |
| `koren_artifaktov` | Cesta k finálnemu `artifacts/` adresáru študenta. |
| `koren_projektu` | Konkrétny adresár, ktorý pipeline vyhodnotila ako projektový koreň. |
| `ekosystem` | Detegovaný typ projektu: `Node.js`, `Python`, `Java / Maven`, `.NET`, `Docker Compose` alebo neznáme. |
| `marker_subory` | Súbory, podľa ktorých bola jednotka rozpoznaná, napr. `package.json`, `requirements.txt`, `pom.xml`, `.sln`, `docker-compose.yml`. |
| `package_manager` | Pre Node projekty `npm`, `yarn` alebo `pnpm` podľa lockfile. Pri iných ekosystémoch väčšinou `none`. |
| `build_nastroj` | Nástroj alebo mechanizmus na build/check, napr. `npm-script`, `python-check`, `maven`, `dotnet`. |
| `testovaci_nastroj` | Detegovaný testovací mechanizmus, napr. `npm-script`, `pytest/manage.py`, `maven`, `dotnet`, alebo `none`. |
| `lint_nastroj` | Detegovaný lint mechanizmus. V prvej verzii hlavne `npm-script`, ak existuje `npm run lint`. |
| `ma_build_konfiguraciu` | `áno`, ak existuje rozpoznateľný build/check krok, napr. `npm run build`, `manage.py check`, Maven alebo dotnet build. |
| `ma_test_konfiguraciu` | `áno`, ak existuje test script alebo sú nájdené test súbory použiteľné pre daný ekosystém. |
| `ma_lint_konfiguraciu` | `áno`, ak je detegovaný lint script alebo lint mechanizmus. |
| `vyzaduje_sluzby` | `áno`, ak projekt pravdepodobne potrebuje externé služby, napr. databázu, Redis, Supabase alebo Docker Compose. |
| `readme_obsahuje_prikaz_na_spustenie` | `áno`, ak README obsahuje rozpoznateľný príkaz typu `npm run dev`, `docker compose up`, `mvn test`, `dotnet run`, `python manage.py runserver`. |
| `dockerfile_pritomny` | `áno`, ak sa v projektovej jednotke alebo jej podadresároch nachádza `Dockerfile`. |
| `cesty_dockerfile` | Relatívne cesty k nájdeným Dockerfile súborom v rámci projektovej jednotky. Pri root jednotke môžu ukazovať aj na vnorený frontend/backend Dockerfile. |
| `docker_compose_pritomny` | `áno`, ak je nájdený `docker-compose.yml`, `docker-compose.yaml`, `compose.yml` alebo `compose.yaml`. |
| `cesty_docker_compose` | Relatívne cesty k nájdeným Compose súborom. |
| `spustanie_vyskusane` | `áno`, ak bol v danom behu povolený hybridný execution režim a jednotka bola vhodná na spustenie. |
| `politika_spustania` | Režim technického spúšťania: lokálne hybridné spúšťanie, Docker kontajnerový matrix alebo iba statika. |
| `poznamky` | Krátke signály typu chýbajúci test command, potreba externých služieb alebo Docker Compose nespúšťaný automaticky. |

## `technical_execution_results.csv`

Jeden riadok znamená jeden execution krok pre jednu projektovú jednotku.

| Stĺpec | Význam |
| --- | --- |
| `id_studenta`, `id_projektovej_jednotky`, `koren_projektu`, `ekosystem` | Identifikácia jednotky, ktorej sa krok týka. |
| `krok` | Fáza overenia: `príprava prostredia`, `inštalácia`, `build / kontrola`, `lint`, `testy`, `runtime smoke`, `bezpečnostný audit`. |
| `prikaz` | Konkrétny shell príkaz spustený v pracovnej kópii projektu. |
| `stav` | Výsledok kroku: `úspech`, `zlyhalo`, `nespustené`, `chýba nástroj`, `timeout`. |
| `exit_code` | Návratový kód procesu. Prázdny pri `tool_missing`, niektorých timeoutoch alebo keď proces ostal bežať pri úspešnom runtime smoke. |
| `trvanie_v_sekundach` | Trvanie kroku v sekundách. |
| `kategoria_zlyhania` | Normalizovaná kategória chyby, aby sa dali chyby agregovať naprieč projektmi. |
| `koniec_stdout`, `koniec_stderr` | Skrátený koniec výstupu príkazu. Slúži na diagnostiku, nie ako plný log. Potenciálne tajomstvá sa redaktujú. |

### Hodnoty `krok`

- `príprava prostredia`: príprava izolovaného prostredia, aktuálne najmä `python3 -m venv .venv`.
- `inštalácia`: inštalácia závislostí, napr. `npm ci`, `npm install`, `pip install -r requirements.txt`.
- `build / kontrola`: build alebo statický framework check, napr. `npm run build`, `manage.py check`, `mvn package`, `dotnet build`.
- `lint`: lint príkaz, aktuálne hlavne `npm run lint`.
- `testy`: testovací príkaz, napr. `npm run test`, `pytest`, `manage.py test`, `mvn test`, `dotnet test`.
- `runtime smoke`: krátke spustenie aplikácie na náhodnom porte; úspech znamená, že proces nespadol okamžite.
- `bezpečnostný audit`: aktuálne `npm audit --json` pri Node projektoch po úspešnej inštalácii.

### Hodnoty `kategoria_zlyhania`

- `žiadne`: krok prešiel.
- `chýba nástroj`: lokálne nie je dostupný nástroj, napr. `mvn` alebo `dotnet`. Toto nie je chyba študentského projektu.
- `inštalácia závislostí zlyhala`: dependency install spadol, napr. neplatný `requirements.txt`.
- `riešenie závislostí`: konflikt dependency resolvera.
- `chýbajúci modul`: test/build nevie nájsť importovaný modul.
- `typescript_or_type_error`: build hlási TypeScript, typový alebo kompilačný problém.
- `kompilačná alebo syntaktická chyba`: kompilátor alebo interpreter hlási syntax/compile error.
- `vyžaduje externú službu`: zlyhanie pravdepodobne súvisí s databázou alebo inou službou.
- `testy nenájdené`: test runner sa spustil, ale nenašiel testy.
- `lint chyby`: lint krok našiel chyby.
- `zlyhané testy`: test runner spadol alebo testy neprešli.
- `runtime štart zlyhal`: aplikácia pri krátkom spustení okamžite spadla.
- `nájdené zraniteľnosti`: `npm audit` našiel zraniteľnosti.
- `timeout`: krok presiahol nastavený časový limit.
- `spúšťanie vypnuté`: beh bol spustený v statickom režime `PSI_TECH_EXECUTION=0`.
- `Docker spúšťanie vypnuté`: Docker backend nebol zapnutý cez `PSI_TECH_DOCKER=1`.
- `Docker nedostupný`: Docker CLI alebo Docker daemon nebol dostupný.
- `nekompatibilná JDK verzia`: Java build narazil na nekompatibilitu s danou JDK verziou.

## `technical_docker_environment_analysis.csv`

Jeden riadok sumarizuje Docker/Docker Compose stav jednej projektovej jednotky.

| Stĺpec | Význam |
| --- | --- |
| `dockerfile_pritomny`, `cesty_dockerfile` | Či bol nájdený Dockerfile a kde. |
| `docker_compose_pritomny`, `cesty_docker_compose` | Či bol nájdený Compose súbor a kde. |
| `docker_spustanie_zapnute` | `áno`, ak bol beh spustený s `PSI_TECH_DOCKER=1`. |
| `docker_dostupny` | `áno`, ak bol dostupný Docker CLI aj Docker daemon. |
| `stav_dockerfile_buildu` | Výsledok `docker build` podľa priameho `Dockerfile` v koreni projektovej jednotky. Vnorené Dockerfile súbory sa neevaluujú root kontextom, aby nevznikali falošné zlyhania. |
| `kategoria_zlyhania_dockerfile_buildu` | Normalizovaná chyba Dockerfile buildu, napr. `priamy Dockerfile v koreni jednotky neprítomný`, `Docker nedostupný`, `timeout`, `kompilačná alebo syntaktická chyba`. |
| `prikaz_dockerfile_buildu` | Konkrétny `docker build` príkaz, ak bol spustený. |
| `trvanie_dockerfile_buildu_v_sekundach` | Trvanie Dockerfile buildu. |
| `stav_compose_kontroly` | Výsledok `docker compose config`; ak je zapnuté `PSI_TECH_DOCKER_COMPOSE_BUILD=1`, výsledok reprezentuje `docker compose build`. |
| `kategoria_zlyhania_compose_kontroly` | Normalizovaná chyba Compose kontroly alebo buildu. |
| `kontajnerovy_matrix_vyskusany` | `áno`, ak sa pre jednotku spustil aspoň jeden kontajnerový build/check krok. |
| `pocet_uspesnych_kontajnerovych_prostredi` | Koľko image prostredí pre danú jednotku malo úspešný build/check krok. |
| `kategorie_zlyhani_kontajneroveho_matrixu` | Agregované kategórie zlyhaní z `technical_build_matrix.csv`. |
| `najlepsie_kontajnerove_prostredie` | Prvé prostredie, v ktorom jednotka prešla, napr. `python311`. |

## `technical_build_matrix.csv`

Jeden riadok znamená jeden kontajnerový execution krok v konkrétnom image prostredí. Názov súboru zostáva kvôli spätnej kompatibilite, ale tabuľka môže obsahovať aj inštaláciu, lint, testy, runtime smoke a `npm audit`.

| Stĺpec | Význam |
| --- | --- |
| `strategia` | Aktuálne `kontajnerový matrix`, teda build cez štandardizované Docker image prostredie namiesto lokálneho notebooku. |
| `prostredie` | Konkrétna varianta prostredia, napr. `node20`, `node22`, `python311`, `python312`, `jdk8`, `jdk11`, `jdk17`, `jdk21`, `dotnet8`. |
| `image` | Docker image použitý na build, napr. `node:20-bookworm`, `python:3.12-bookworm`, `maven:3.9-eclipse-temurin-17`. |
| `krok` | Krok vykonaný v kontajneri: inštalácia, build/check, lint, testy, runtime smoke alebo bezpečnostný audit. |
| `prikaz` | Celý `docker run ... sh -lc ...` príkaz použitý na daný krok v kontajneri. |
| `stav`, `exit_code`, `trvanie_v_sekundach`, `kategoria_zlyhania`, `koniec_stdout`, `koniec_stderr` | Rovnaký význam ako v `technical_execution_results.csv`, ale pre kontajnerový build pokus. |

### Aktuálne kontajnerové prostredia

- Node.js: `node20` a `node22`.
- Python: `python311` a `python312`.
- Java/Maven: `jdk8`, `jdk11`, `jdk17`, `jdk21`.
- .NET: `dotnet8`.

### Spôsob spustenia Docker backendu

- `PSI_TECH_EXECUTION_BACKEND=docker`: použije Docker kontajnerový matrix ako hlavný zdroj `technical_execution_results.csv`, takže build/test/lint/runtime čísla nie sú závislé od lokálne nainštalovaného Node/Maven/.NET/Python prostredia.
- `PSI_TECH_DOCKER=1`: zapne Docker backend.
- `PSI_TECH_DOCKER_MATRIX=0`: vypne kontajnerový build matrix, ale ponechá Dockerfile/Compose detekciu a podľa nastavení Dockerfile build.
- `PSI_TECH_DOCKERFILE_BUILD=0`: vypne `docker build` podľa Dockerfile.
- `PSI_TECH_DOCKER_COMPOSE_BUILD=1`: po úspešnom `docker compose config` spustí aj `docker compose build`; predvolene sa Compose iba validuje.
- `PSI_TECH_STUDENTS=tmlcf,cuqve`: obmedzí beh na konkrétnych študentov.
- `PSI_TECH_STUDENT_LIMIT=5`: obmedzí beh na prvých N študentov.

## `technical_code_quality.csv`

Jeden riadok znamená statické metriky jednej projektovej jednotky.

| Stĺpec | Význam |
| --- | --- |
| `pocet_zdrojovych_suborov` | Počet analyzovaných zdrojových súborov s podporovanými príponami: `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, `.vue`, `.java`, `.cs`, `.php`, `.go`, `.html`, `.css`, `.sql`. |
| `pocet_testovacich_suborov` | Počet súborov, ktorých cesta alebo názov obsahuje testovací signál ako `test`, `tests`, `spec`, `__tests__`. |
| `podiel_testovacich_suborov` | `pocet_testovacich_suborov / pocet_zdrojovych_suborov`. Ide o proxy testovacej prítomnosti, nie coverage. |
| `celkovy_pocet_riadkov_kodu` | Súčet neprázdnych riadkov v analyzovaných zdrojových súboroch. |
| `riadky_kodu_podla_jazyka` | LOC rozdelené podľa jazyka, napr. `TypeScript:10773; CSS:72`. |
| `pocet_velmi_dlhych_suborov` | Počet zdrojových súborov s aspoň 500 neprázdnymi riadkami. |
| `pocet_dlhych_funkcii` | Počet heuristicky nájdených funkcií/metód s dĺžkou aspoň 80 riadkov po ďalšiu funkciu alebo koniec súboru. |
| `pocet_dlhych_tried` | Počet heuristicky nájdených tried/interface/enum blokov s dĺžkou aspoň 250 riadkov po ďalší podobný blok alebo koniec súboru. |
| `max_odhad_zlozitosti` | Najvyšší odhad zložitosti jedného súboru. Počíta sa ako `1 + počet výskytov` jednoduchých vetvení a rozhodovacích tokenov (`if`, `for`, `while`, `case`, `catch`, `except`, `&&`, `||`, `?` atď.). |
| `priemerny_odhad_zlozitosti` | Priemer vyššie uvedeného odhadu cez analyzované zdrojové súbory. |
| `odhad_duplicitnych_blokov` | Počet opakovaných normalizovaných blokov. Pipeline berie okná 6 neprázdnych nekomentárových riadkov, odstráni whitespace, ponechá bloky dlhé aspoň 120 znakov a ráta opakovania nad prvý výskyt. |
| `pocet_todo_fixme` | Počet riadkov obsahujúcich `TODO` alebo `FIXME`, case-insensitive. |
| `pocet_velkych_zakomentovanych_blokov` | Počet komentárových blokov s aspoň 20 po sebe idúcimi komentárovými riadkami alebo viacriadkovým `/* ... */` blokom. |
| `indikatory_kvality` | Semikolonový zoznam kvalitatívnych flagov odvodených z metrik. |

### Hodnoty `indikatory_kvality`

- `nenájdené testy`: jednotka má zdrojové súbory, ale nebol nájdený žiadny testovací súbor.
- `veľmi dlhé súbory`: aspoň jeden zdrojový súbor má 500+ neprázdnych riadkov.
- `dlhé funkcie`: aspoň jedna funkcia/metóda má heuristickú dĺžku 80+ riadkov.
- `signál duplicít`: odhad duplicitných blokov je aspoň 10.
- `veľa TODO/FIXME značiek`: nájdených aspoň 20 TODO/FIXME riadkov.
- `nenájdený zdrojový kód`: jednotka neobsahuje podporované zdrojové súbory.

## `technical_code_size_distribution.csv`

Jeden riadok znamená jeden histogramový interval pre jednu metriku v jednej projektovej jednotke. Tento súbor je určený hlavne na grafy a metodické zdôvodnenie hraníc typu 500+ riadkov pre veľmi dlhý súbor alebo 80+ riadkov pre dlhú funkciu.

| Stĺpec | Význam |
| --- | --- |
| `typ_metriky` | Čo sa v danom riadku počíta: `riadky súborov`, `dĺžka funkcií` alebo `dĺžka tried`. |
| `interval` | Textový interval hodnôt, napr. `200-499`, `500-999`, `80-149`, `1000+`. |
| `minimum_vratane` | Dolná hranica intervalu vrátane. |
| `maximum_nevratane` | Horná hranica intervalu bez tejto hodnoty. Prázdne znamená otvorený interval smerom nahor, napr. `2000+`. |
| `pocet_poloziek` | Koľko súborov, funkcií alebo tried v danej projektovej jednotke spadá do intervalu. |
| `referencny_prah` | Prah použitý v `technical_code_quality.csv`: 500 pre veľmi dlhý súbor, 80 pre dlhú funkciu, 250 pre dlhú triedu. |

### Intervaly podľa metriky

- `riadky súborov`: `0-49`, `50-99`, `100-199`, `200-499`, `500-999`, `1000-1999`, `2000+`.
- `dĺžka funkcií`: `0-19`, `20-49`, `50-79`, `80-149`, `150-299`, `300+`.
- `dĺžka tried`: `0-99`, `100-249`, `250-499`, `500-999`, `1000+`.

## `technical_security_findings.csv`

Jeden riadok znamená jeden redaktovaný bezpečnostný signál.

| Stĺpec | Význam |
| --- | --- |
| `cesta_k_suboru`, `cislo_riadku` | Miesto nálezu. Pri `.env` súboroch je riadok `0`, lebo samotná existencia `.env` je signál a hodnoty sa nečítajú do reportu. |
| `typ_nalezu` | Typ bezpečnostného signálu: `.env`, hardcoded secret assignment, API key pattern alebo private key marker. |
| `zavaznost` | Heuristická závažnosť. `high` pri potenciálnych tajomstvách/kľúčoch, `medium` pri prítomnosti `.env`. |
| `redaktovany_dokaz` | Krátky dôkaz s odstránenou hodnotou tajomstva, napr. `password=<redacted>`. |

### Hodnoty `typ_nalezu`

- `dotenv_present`: v projektovej jednotke existuje `.env` súbor.
- `hardcoded_secret_assignment`: riadok vyzerá ako priradenie hesla, API secretu, JWT secretu, private key hodnoty a pod.
- `api_key_pattern`: hodnota sa podobá na známy API token pattern, napr. OpenAI/GitHub/Google style token.
- `private_key_material`: nájdený marker privátneho kľúča typu `-----BEGIN ... PRIVATE KEY-----`.

## `technical_artifact_summary.csv`

Jeden riadok sumarizuje technický stav jedného študenta.

| Stĺpec | Význam |
| --- | --- |
| `pocet_detegovanych_jednotiek` | Počet projektových jednotiek nájdených v študentových `artifacts/`. |
| `ekosystemy` | Zoznam ekosystémov nájdených u študenta. |
| `jednotky_s_build_konfiguraciou` | Koľko jednotiek malo rozpoznateľný build/check. |
| `jednotky_s_vyskusanym_buildom` | Koľko jednotiek malo build/check reálne spustený v hybridnom režime. |
| `jednotky_s_uspesnym_buildom` | Koľko jednotiek malo úspešný build/check. |
| `jednotky_s_lint_konfiguraciou`, `jednotky_s_uspesnym_lintom` | Počet jednotiek s lint konfiguráciou a počet úspešných lint behov. |
| `jednotky_s_test_konfiguraciou`, `jednotky_s_uspesnymi_testami` | Počet jednotiek s test konfiguráciou a počet jednotiek s úspešnými testami. |
| `jednotky_s_uspesnym_runtime_smoke` | Počet jednotiek, ktorých aplikácia pri krátkom spustení nespadla okamžite. |
| `celkovy_pocet_riadkov_kodu` | Súčet LOC cez projektové jednotky študenta. Pri vnorených jednotkách sa môže časť kódu rátať viac ako raz, ak je zahrnutý root aj podprojekt. |
| `pocet_testovacich_suborov` | Súčet detegovaných testovacích súborov cez jednotky študenta. |
| `pocet_bezpecnostnych_nalezov`, `pocet_vysoko_zavaznych_nalezov` | Počet redaktovaných bezpečnostných signálov. |
| `dominantne_kategorie_zlyhani` | Najčastejšie kategórie zlyhaní z `technical_execution_results.csv`. |
| `kategoria_technickeho_stavu` | Agregovaný štítok technického stavu študenta. |

### Hodnoty `kategoria_technickeho_stavu`

- `projekt nedetegovaný`: v `artifacts/` nebola nájdená projektová jednotka.
- `iba statika alebo bez buildu`: jednotky nemali rozpoznateľný build/check.
- `nespustené`: build/check sa v tomto behu nespúšťal, napr. statický režim alebo chýbajúce spustenie.
- `build prešiel bez vysoko závažných bezpečnostných nálezov`: všetky build-konfigurované jednotky prešli a nie sú high bezpečnostné nálezy.
- `čiastočne buildovateľné`: aspoň jeden build/check prešiel, ale nie všetko je čisté.
- `build zlyhal`: build/check bol spustený, ale žiadny build-konfigurovaný projekt neprešiel.
"""


def analyze_technical_artifacts(
    root: Path,
    student_ids: Iterable[str],
    run_execution: bool | None = None,
) -> tuple[
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    str,
]:
    student_ids_tuple = _selected_technical_student_ids(tuple(student_ids))
    if run_execution is False:
        execution_backend = "none"
    elif run_execution is True:
        execution_backend = technical_execution_backend()
    else:
        execution_backend = technical_execution_backend()
    docker_enabled = docker_execution_enabled() or execution_backend == "docker"
    units = discover_technical_project_units(root, student_ids_tuple)
    unit_rows = project_unit_rows(units, root, execution_backend)
    docker_matrix_result_rows = docker_build_matrix_rows(units, root, docker_enabled)
    if execution_backend == "docker":
        execution_result_rows = [_docker_row_to_execution_row(row) for row in docker_matrix_result_rows]
    else:
        execution_result_rows = execute_project_units(units, root, execution_backend == "local")
    docker_environment_result_rows = docker_environment_rows(units, root, docker_enabled, docker_matrix_result_rows)
    quality_rows = code_quality_rows(units, root)
    code_size_distribution_result_rows = code_size_distribution_rows(units, root)
    security_rows = security_finding_rows(units, root)
    summary_rows = artifact_summary_rows(student_ids_tuple, units, execution_result_rows, quality_rows, security_rows)
    report = build_technical_artifact_report(
        unit_rows,
        execution_result_rows,
        docker_environment_result_rows,
        docker_matrix_result_rows,
        summary_rows,
        security_rows,
    )
    return (
        unit_rows,
        execution_result_rows,
        docker_environment_result_rows,
        docker_matrix_result_rows,
        quality_rows,
        code_size_distribution_result_rows,
        security_rows,
        summary_rows,
        report,
    )
