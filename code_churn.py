from __future__ import annotations

import os
import subprocess
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Iterable

from .utils import IGNORED_DIRS, project_relative, serialize_list

CODE_EXTENSIONS = {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".css",
    ".go",
    ".h",
    ".hpp",
    ".html",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".m",
    ".mm",
    ".mjs",
    ".php",
    ".py",
    ".rb",
    ".rs",
    ".sass",
    ".scss",
    ".sql",
    ".svelte",
    ".swift",
    ".ts",
    ".tsx",
    ".vue",
}

LOCK_OR_GENERATED_FILENAMES = {
    "bun.lockb",
    "composer.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "poetry.lock",
    "yarn.lock",
}

GENERATED_PATH_PARTS = {
    ".next",
    ".nuxt",
    "build",
    "coverage",
    "dist",
    "generated",
    "node_modules",
    "obj",
    "target",
}

ATTRIBUTION_BASIS = (
    "git numstat by ISO commit week; course week inferred from each student's chronological commit weeks"
)

PROMPT_LOC_CAVEAT = (
    "Prompt-level causal attribution is not available without explicit commit-to-prompt links; "
    "this row distributes weekly code churn across same-week communication episodes."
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
    return completed.stdout


def find_git_roots(artifact_root: Path) -> list[Path]:
    if not artifact_root.exists():
        return []

    roots: set[Path] = set()
    for current, dirnames, _filenames in os.walk(artifact_root):
        current_path = Path(current)
        if ".git" in dirnames:
            roots.add(current_path)
            dirnames.remove(".git")
        dirnames[:] = [
            dirname
            for dirname in dirnames
            if dirname not in IGNORED_DIRS and dirname not in GENERATED_PATH_PARTS
        ]
    return sorted(roots, key=lambda path: (len(path.parts), path.as_posix()))


def numeric_numstat(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0


def is_code_path(path_text: str) -> bool:
    normalized = path_text.replace("\\", "/")
    lower = normalized.lower()
    parts = [part for part in lower.split("/") if part]
    if any(part in GENERATED_PATH_PARTS for part in parts):
        return False
    filename = parts[-1] if parts else lower
    if filename in LOCK_OR_GENERATED_FILENAMES or filename.endswith(".min.js"):
        return False
    return Path(filename).suffix.lower() in CODE_EXTENSIONS


def extension_label(path_text: str) -> str:
    suffix = Path(path_text.replace("\\", "/")).suffix.lower().lstrip(".")
    return suffix or "no_extension"


def iso_week_for_date(date_text: str) -> str:
    parsed = date.fromisoformat(date_text)
    iso_year, iso_week, _weekday = parsed.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def parse_git_numstat(repo: Path) -> list[dict[str, object]]:
    try:
        output = run_git(
            repo,
            "log",
            "--all",
            "--date=short",
            "--pretty=format:--COMMIT--%H%x09%ad",
            "--numstat",
        )
    except RuntimeError:
        return []

    commits: list[dict[str, object]] = []
    current: dict[str, object] | None = None

    for raw_line in output.splitlines():
        line = raw_line.rstrip("\n")
        if line.startswith("--COMMIT--"):
            if current is not None:
                commits.append(current)
            metadata = line[len("--COMMIT--") :].split("\t")
            commit_hash = metadata[0] if metadata else ""
            commit_date = metadata[1] if len(metadata) > 1 else ""
            current = {
                "hash": commit_hash,
                "date": commit_date,
                "files": [],
                "total_added": 0,
                "total_deleted": 0,
                "code_added": 0,
                "code_deleted": 0,
                "noncode_added": 0,
                "noncode_deleted": 0,
                "extensions": Counter(),
            }
            continue

        if current is None or not line.strip():
            continue

        parts = line.split("\t", 2)
        if len(parts) < 3:
            continue
        added = numeric_numstat(parts[0])
        deleted = numeric_numstat(parts[1])
        changed_path = parts[2].strip()
        current["files"].append(changed_path)
        current["total_added"] += added
        current["total_deleted"] += deleted
        current["extensions"][extension_label(changed_path)] += 1
        if is_code_path(changed_path):
            current["code_added"] += added
            current["code_deleted"] += deleted
        else:
            current["noncode_added"] += added
            current["noncode_deleted"] += deleted

    if current is not None:
        commits.append(current)
    return commits


def build_weekly_code_churn(root: Path, student_ids: Iterable[str]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, str], dict[str, object]] = defaultdict(
        lambda: {
            "commit_hashes": set(),
            "commit_dates": [],
            "files": set(),
            "extensions": Counter(),
            "total_added_lines": 0,
            "total_deleted_lines": 0,
            "code_added_lines": 0,
            "code_deleted_lines": 0,
            "noncode_added_lines": 0,
            "noncode_deleted_lines": 0,
        }
    )

    for student_id in student_ids:
        artifact_root = root / "anonymized_repos" / student_id / "artifacts"
        for repo in find_git_roots(artifact_root):
            repo_label = project_relative(repo, root)
            for commit in parse_git_numstat(repo):
                commit_date = str(commit.get("date") or "")
                if not commit_date:
                    continue
                iso_week = iso_week_for_date(commit_date)
                key = (student_id, iso_week)
                bucket = grouped[key]
                bucket["commit_hashes"].add(f"{repo_label}:{commit.get('hash')}")
                bucket["commit_dates"].append(commit_date)
                for changed_file in commit.get("files", []):
                    bucket["files"].add(f"{repo_label}:{changed_file}")
                bucket["extensions"].update(commit.get("extensions", Counter()))
                for metric in (
                    "total_added_lines",
                    "total_deleted_lines",
                    "code_added_lines",
                    "code_deleted_lines",
                    "noncode_added_lines",
                    "noncode_deleted_lines",
                ):
                    source_key = metric.replace("_lines", "")
                    bucket[metric] += int(commit.get(source_key, 0) or 0)

    weeks_by_student: dict[str, list[str]] = defaultdict(list)
    for student_id, iso_week in grouped:
        weeks_by_student[student_id].append(iso_week)

    inferred_week_lookup: dict[tuple[str, str], int] = {}
    for student_id, weeks in weeks_by_student.items():
        for index, iso_week in enumerate(sorted(set(weeks)), start=1):
            inferred_week_lookup[(student_id, iso_week)] = index

    rows: list[dict[str, object]] = []
    for (student_id, iso_week), bucket in sorted(grouped.items()):
        commit_dates = sorted(str(item) for item in bucket["commit_dates"])
        extension_counter: Counter[str] = bucket["extensions"]
        rows.append(
            {
                "student_id": student_id,
                "iso_week": iso_week,
                "inferred_course_week": inferred_week_lookup.get((student_id, iso_week)),
                "commit_count": len(bucket["commit_hashes"]),
                "files_changed_count": len(bucket["files"]),
                "total_added_lines": bucket["total_added_lines"],
                "total_deleted_lines": bucket["total_deleted_lines"],
                "code_added_lines": bucket["code_added_lines"],
                "code_deleted_lines": bucket["code_deleted_lines"],
                "noncode_added_lines": bucket["noncode_added_lines"],
                "noncode_deleted_lines": bucket["noncode_deleted_lines"],
                "top_changed_extensions": serialize_list(
                    f"{extension}:{count}" for extension, count in extension_counter.most_common(8)
                ),
                "first_commit_date": commit_dates[0] if commit_dates else "",
                "last_commit_date": commit_dates[-1] if commit_dates else "",
                "attribution_basis": ATTRIBUTION_BASIS,
            }
        )
    return rows


def episode_excerpt(notes: object) -> str:
    return ""


def build_communication_code_link_estimates(
    episode_rows: list[dict[str, object]],
    weekly_code_churn_rows: list[dict[str, object]],
) -> list[dict[str, object]]:
    churn_by_week = {
        (str(row["student_id"]), int(row.get("inferred_course_week") or 0)): row
        for row in weekly_code_churn_rows
        if row.get("inferred_course_week") is not None
    }
    episode_counts = Counter(
        (str(row["student_id"]), int(row.get("week") or 0))
        for row in episode_rows
        if row.get("week") is not None
    )

    rows: list[dict[str, object]] = []
    for episode in episode_rows:
        student_id = str(episode["student_id"])
        week = int(episode.get("week") or 0)
        episode_count = episode_counts.get((student_id, week), 0)
        churn = churn_by_week.get((student_id, week))
        weekly_added = int(churn.get("code_added_lines") or 0) if churn else None
        weekly_deleted = int(churn.get("code_deleted_lines") or 0) if churn else None
        rows.append(
            {
                "student_id": student_id,
                "week": week,
                "episode_id": episode.get("episode_id"),
                "source_file": episode.get("source_file"),
                "task_type": episode.get("task_type"),
                "prompt_style": episode.get("prompt_style"),
                "attribution_level": "week_estimate",
                "episode_count_same_week": episode_count,
                "weekly_commit_count": churn.get("commit_count") if churn else "",
                "weekly_code_added_lines": weekly_added if weekly_added is not None else "",
                "weekly_code_deleted_lines": weekly_deleted if weekly_deleted is not None else "",
                "estimated_code_added_lines_share": round(weekly_added / episode_count, 2)
                if weekly_added is not None and episode_count
                else "",
                "estimated_code_deleted_lines_share": round(weekly_deleted / episode_count, 2)
                if weekly_deleted is not None and episode_count
                else "",
                "evidence_quality": "weekly_git_match" if churn else "no_matching_git_week",
                "caveat": PROMPT_LOC_CAVEAT,
                "episode_excerpt": episode_excerpt(episode.get("notes")),
            }
        )
    rows.sort(key=lambda row: (row["student_id"], int(row["week"] or 99), str(row["episode_id"])))
    return rows
