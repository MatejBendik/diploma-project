from __future__ import annotations

import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Iterable

from .utils import (
    average,
    detect_candidate_project_roots,
    first_nonempty_line,
    iter_clean_files,
    normalize_text,
    project_relative,
    safe_read_text,
    sentence_snippet,
    serialize_list,
)


def run_git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout).strip())
    return completed.stdout.strip()


def git_metrics_for_repo(repo: Path) -> dict[str, object]:
    if not (repo / ".git").exists():
        return {
            "artifact_git_available": "no",
            "commit_count": None,
            "unique_author_count": None,
            "anonymized_authors": "",
            "first_commit_date": "",
            "last_commit_date": "",
            "commit_span_days": None,
            "files_changed_count": None,
            "weekly_commit_summary": "",
            "activity_pattern": "no-git",
        }

    try:
        commit_count = int(run_git(repo, "rev-list", "--count", "--all"))
    except RuntimeError:
        commit_count = 0

    if commit_count == 0:
        return {
            "artifact_git_available": "yes",
            "commit_count": 0,
            "unique_author_count": 0,
            "anonymized_authors": "",
            "first_commit_date": "",
            "last_commit_date": "",
            "commit_span_days": None,
            "files_changed_count": 0,
            "weekly_commit_summary": "",
            "activity_pattern": "no-history",
        }

    author_lines = [line for line in run_git(repo, "log", "--all", "--format=%an").splitlines() if line.strip()]
    author_counter = Counter(author_lines)
    anonymized_authors = serialize_list(
        f"author_{index:02d} ({count} commits)"
        for index, (_name, count) in enumerate(sorted(author_counter.items()), start=1)
    )
    date_lines = [
        line for line in run_git(repo, "log", "--all", "--date=short", "--format=%ad").splitlines() if line.strip()
    ]
    changed_files = {
        line.strip()
        for line in run_git(repo, "log", "--all", "--name-only", "--format=").splitlines()
        if line.strip()
    }
    if not changed_files:
        changed_files = {line.strip() for line in run_git(repo, "ls-files").splitlines() if line.strip()}

    weekly_counter: Counter[str] = Counter()
    parsed_dates: list[date] = []
    for item in date_lines:
        parsed = date.fromisoformat(item)
        parsed_dates.append(parsed)
        iso_year, iso_week, _ = parsed.isocalendar()
        weekly_counter[f"{iso_year}-W{iso_week:02d}"] += 1

    span_days = None
    first_commit = ""
    last_commit = ""
    if parsed_dates:
        first_commit = min(parsed_dates).isoformat()
        last_commit = max(parsed_dates).isoformat()
        span_days = (max(parsed_dates) - min(parsed_dates)).days

    active_weeks = len(weekly_counter)
    max_week_commits = max(weekly_counter.values()) if weekly_counter else 0
    if commit_count <= 2:
        activity_pattern = "minimal"
    elif active_weeks <= 2 or (commit_count and max_week_commits / commit_count >= 0.55):
        activity_pattern = "bursty"
    elif active_weeks >= 6 and (span_days or 0) >= 40:
        activity_pattern = "continuous"
    else:
        activity_pattern = "mixed"

    return {
        "artifact_git_available": "yes",
        "commit_count": commit_count,
        "unique_author_count": len(author_counter),
        "anonymized_authors": anonymized_authors,
        "first_commit_date": first_commit,
        "last_commit_date": last_commit,
        "commit_span_days": span_days,
        "files_changed_count": len(changed_files),
        "weekly_commit_summary": json.dumps(dict(sorted(weekly_counter.items())), ensure_ascii=False),
        "activity_pattern": activity_pattern,
    }


def load_package_json(path: Path) -> dict[str, object]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def detect_stack_markers(artifact_root: Path) -> dict[str, set[str]]:
    markers = {
        "main": set(),
        "frontend": set(),
        "backend": set(),
        "database": set(),
        "tools": set(),
    }

    for candidate_root in detect_candidate_project_roots(artifact_root):
        package_json = candidate_root / "package.json"
        if package_json.exists():
            package_data = load_package_json(package_json)
            dependencies = set(package_data.get("dependencies", {}).keys()) | set(
                package_data.get("devDependencies", {}).keys()
            )
            scripts = package_data.get("scripts", {})
            markers["main"].add("Node.js")
            if any(name in dependencies for name in ("react", "react-dom")):
                markers["frontend"].add("React")
            if "next" in dependencies or (candidate_root / "next.config.ts").exists() or (candidate_root / "next.config.js").exists():
                markers["frontend"].add("Next.js")
            if (candidate_root / "vite.config.ts").exists() or (candidate_root / "vite.config.js").exists():
                markers["frontend"].add("Vite")
            if "typescript" in dependencies or (candidate_root / "tsconfig.json").exists():
                markers["main"].add("TypeScript")
            if any(key.startswith("@mui/") for key in dependencies):
                markers["frontend"].add("MUI")
            if scripts:
                markers["tools"].add("npm scripts")

        pom = candidate_root / "pom.xml"
        if pom.exists():
            pom_text = safe_read_text(pom).lower()
            markers["backend"].add("Java")
            markers["backend"].add("Maven")
            if "spring-boot" in pom_text:
                markers["backend"].add("Spring Boot")

        sln_files = list(candidate_root.glob("*.sln"))
        csproj_files = list(candidate_root.rglob("*.csproj"))
        if sln_files or csproj_files:
            markers["backend"].add("C#")
            markers["backend"].add(".NET")
            if any("web" in safe_read_text(path).lower() for path in csproj_files):
                markers["backend"].add("ASP.NET Core")

        if (candidate_root / "docker-compose.yml").exists() or (candidate_root / "docker-compose.yaml").exists():
            markers["tools"].add("Docker Compose")
        if any(path.name == "Dockerfile" for path in candidate_root.rglob("Dockerfile")):
            markers["tools"].add("Docker")

    for file_path in iter_clean_files(artifact_root):
        lower_path = file_path.as_posix().lower()
        if "supabase" in lower_path:
            markers["database"].add("Supabase")
            markers["database"].add("PostgreSQL")
        if file_path.suffix.lower() == ".sql":
            markers["database"].add("SQL")
        if file_path.name == "requirements.txt":
            markers["main"].add("Python")
        if file_path.name.startswith("README"):
            if "frontend" in lower_path:
                markers["frontend"].add("Documented")
            if "backend" in lower_path:
                markers["backend"].add("Documented")

    return markers


def extract_project_description(artifact_root: Path) -> str:
    candidate_readmes = [artifact_root / "README.md", artifact_root / "README_en.md"]
    for candidate_root in detect_candidate_project_roots(artifact_root):
        candidate_readmes.extend(
            [
                candidate_root / "README.md",
                candidate_root / "README_en.md",
            ]
        )
    for readme in candidate_readmes:
        if readme.exists():
            text = safe_read_text(readme)
            cleaned_lines = [
                line.strip(" #*-")
                for line in text.splitlines()
                if line.strip() and not line.strip().startswith("```")
            ]
            if cleaned_lines:
                return sentence_snippet(" ".join(cleaned_lines[:3]), 220)
    return ""


def detect_run_instructions(artifact_root: Path) -> tuple[str, str]:
    instructions: list[str] = []
    evidence: list[str] = []
    if (artifact_root / "docker-compose.yml").exists() or (artifact_root / "docker-compose.yaml").exists():
        instructions.append("docker-compose up --build")
        evidence.append("docker-compose present")

    for candidate_root in detect_candidate_project_roots(artifact_root):
        if (candidate_root / "package.json").exists():
            package_data = load_package_json(candidate_root / "package.json")
            scripts = package_data.get("scripts", {})
            if "dev" in scripts:
                instructions.append(f"{candidate_root.relative_to(artifact_root).as_posix() or '.'}: npm install && npm run dev")
            elif "start" in scripts:
                instructions.append(f"{candidate_root.relative_to(artifact_root).as_posix() or '.'}: npm install && npm start")
            evidence.append(f"package.json in {candidate_root.relative_to(artifact_root).as_posix() or '.'}")
        if (candidate_root / "pom.xml").exists():
            instructions.append(f"{candidate_root.relative_to(artifact_root).as_posix() or '.'}: mvn spring-boot:run")
            evidence.append(f"pom.xml in {candidate_root.relative_to(artifact_root).as_posix() or '.'}")
        if list(candidate_root.glob("*.sln")) or list(candidate_root.rglob("*.csproj")):
            instructions.append(f"{candidate_root.relative_to(artifact_root).as_posix() or '.'}: dotnet run")
            evidence.append(f".NET project in {candidate_root.relative_to(artifact_root).as_posix() or '.'}")

    return serialize_list(instructions), serialize_list(evidence)


def static_structure_metrics(artifact_root: Path) -> tuple[int, str]:
    extension_counter: Counter[str] = Counter()
    file_count = 0
    for file_path in iter_clean_files(artifact_root):
        file_count += 1
        suffix = file_path.suffix.lower().lstrip(".") or "no_extension"
        extension_counter[suffix] += 1
    top_extensions = serialize_list(f"{extension}:{count}" for extension, count in extension_counter.most_common(8))
    return file_count, top_extensions


def analyze_artifacts(root: Path, student_ids: Iterable[str]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    repo_metric_rows: list[dict[str, object]] = []
    project_stack_rows: list[dict[str, object]] = []

    for student_id in student_ids:
        artifact_root = root / "anonymized_repos" / student_id / "artifacts"
        candidate_roots = detect_candidate_project_roots(artifact_root)
        stack_markers = detect_stack_markers(artifact_root)
        run_instructions, run_evidence = detect_run_instructions(artifact_root)
        static_file_count, top_extensions = static_structure_metrics(artifact_root)
        description = extract_project_description(artifact_root)
        repo_metrics = git_metrics_for_repo(artifact_root)

        repo_metric_rows.append(
            {
                "student_id": student_id,
                "artifact_root": project_relative(artifact_root, root),
                **repo_metrics,
            }
        )

        project_stack_rows.append(
            {
                "student_id": student_id,
                "artifact_root": project_relative(artifact_root, root),
                "possible_repo_roots": serialize_list(project_relative(path, root) for path in candidate_roots),
                "project_description": description,
                "main_stack": serialize_list(sorted(stack_markers["main"] | stack_markers["frontend"] | stack_markers["backend"])),
                "frontend_stack": serialize_list(sorted(stack_markers["frontend"])),
                "backend_stack": serialize_list(sorted(stack_markers["backend"])),
                "database_stack": serialize_list(sorted(stack_markers["database"])),
                "major_technologies": serialize_list(sorted(stack_markers["tools"])),
                "frontend_backend_split": "yes"
                if any(token in project_relative(path, root).lower() for path in candidate_roots for token in ("frontend", "backend"))
                else "partial/unclear",
                "static_file_count": static_file_count,
                "top_file_extensions": top_extensions,
                "run_instructions_present": "yes" if run_instructions else "no",
                "run_instructions": run_instructions,
                "likely_runnable": "yes" if run_instructions else "unknown",
                "evidence_notes": sentence_snippet(run_evidence or description or "No README-derived instructions detected.", 260),
            }
        )

    repo_metric_rows.sort(key=lambda row: row["student_id"])
    project_stack_rows.sort(key=lambda row: row["student_id"])
    return repo_metric_rows, project_stack_rows
