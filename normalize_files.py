from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from .utils import (
    IMAGE_EXTENSIONS,
    REPO_META_MARKERS,
    TEXT_EXTENSIONS,
    infer_week_from_parts,
    iter_clean_files,
    normalize_text,
    project_relative,
    safe_read_text,
)

SUMMARY_FILENAME_HINTS = (
    "summary",
    "zhrnutie",
    "zhrnut",
    "sumar",
    "sumár",
    "reflexia",
    "reflection",
)

COMMUNICATION_FILENAME_HINTS = (
    "communication",
    "komunikacia",
    "komunikácia",
    "komunik",
    "konverzacia",
    "konverzácia",
    "conversation",
    "chat",
    "prompt",
    "copilot",
    "figma",
    "gemini",
    "deepseek",
    "gpt",
    "codex",
)

SUPPLEMENTARY_FILENAME_HINTS = (
    "analyza",
    "analysis",
    "analýza",
    "deployment",
    "document",
    "error",
    "fix",
    "guide",
    "hodnotenie",
    "instructions",
    "launch",
    "local",
    "odhad",
    "poziadavky",
    "process",
    "prototype",
    "prototyp",
    "readme",
    "requirements",
    "report_",
    "review",
    "setup",
    "teacher",
    "team",
    "testing",
    "testovanie",
    "tim",
    "tím",
    "ucitel",
    "učiteľ",
    "zlozenie",
    "zloženie",
)

PEER_FILE_RE = re.compile(r"\b(report|review|testing|testovanie) [a-z]{5}\b")
PRE_COMMUNICATION_SUPPLEMENTARY_HINTS = ("instructions",)

DIALOGUE_CONTENT_HINTS = (
    "prompt:",
    "response:",
    "question:",
    "ai - answer",
    "you said:",
    "pouzivatel:",
    "používateľ:",
    "assistant:",
    "user:",
)

SUMMARY_CONTENT_HINTS = (
    "tento týždeň",
    "tento tyzden",
    "v tomto týždni",
    "v tomto tyzdni",
    "llm podľa môjho názoru",
    "llm podla mojho nazoru",
)

CONTENT_INFERENCE_EXTENSIONS = {".md", ".txt"}


def file_type_for_path(path: Path) -> str:
    if path.name == "Dockerfile":
        return "dockerfile"
    if path.suffix:
        return path.suffix.lstrip(".").lower()
    return "no_extension"


def simplified_name(path: Path) -> str:
    name = normalize_text(path.stem).lower()
    name = name.replace("_", " ").replace("-", " ")
    return name


def simplified_context(relative_parts: tuple[str, ...], path: Path) -> str:
    text = " ".join([*relative_parts, path.stem])
    text = normalize_text(text).lower()
    return text.replace("_", " ").replace("-", " ")


def is_nested_week_file(relative_parts: tuple[str, ...]) -> bool:
    if len(relative_parts) <= 3:
        return False
    return relative_parts[0] == "genai" and infer_week_from_parts(relative_parts) is not None


def has_any_hint(text: str, hints: tuple[str, ...]) -> bool:
    return any(hint in text for hint in hints)


def infer_text_role_from_content(path: Path) -> str | None:
    try:
        sample = safe_read_text(path)[:5000].lower()
    except OSError:
        return None
    if has_any_hint(sample, DIALOGUE_CONTENT_HINTS):
        return "communication"
    if has_any_hint(sample, SUMMARY_CONTENT_HINTS) and len(sample.split()) < 900:
        return "summary"
    return None


def classify_role(relative_parts: tuple[str, ...], path: Path) -> tuple[int | None, str]:
    week = infer_week_from_parts(relative_parts)
    suffix = path.suffix.lower()

    if relative_parts and relative_parts[0] == "genai":
        name = simplified_name(path)
        context = simplified_context(relative_parts, path)
        if has_any_hint(name, SUMMARY_FILENAME_HINTS) and suffix in TEXT_EXTENSIONS:
            return week, "summary"
        if has_any_hint(context, PRE_COMMUNICATION_SUPPLEMENTARY_HINTS) and suffix in TEXT_EXTENSIONS:
            return week, "supplementary"
        if has_any_hint(name, COMMUNICATION_FILENAME_HINTS) and suffix in TEXT_EXTENSIONS:
            return week, "communication"
        if (
            has_any_hint(context, SUPPLEMENTARY_FILENAME_HINTS) or PEER_FILE_RE.search(context)
        ) and suffix in TEXT_EXTENSIONS:
            return week, "supplementary"
        if is_nested_week_file(relative_parts) and suffix in TEXT_EXTENSIONS:
            return week, "supplementary"
        if suffix in IMAGE_EXTENSIONS:
            return week, "image"
        if suffix in TEXT_EXTENSIONS:
            if suffix in CONTENT_INFERENCE_EXTENSIONS:
                inferred_role = infer_text_role_from_content(path)
                if inferred_role:
                    return week, inferred_role
            return week, "supplementary"
        return week, "other"

    if relative_parts and relative_parts[0] == "artifacts":
        if suffix in IMAGE_EXTENSIONS:
            return None, "image"
        if path.name in REPO_META_MARKERS or suffix in {".sln", ".csproj"}:
            return None, "repo-meta"
        if suffix in TEXT_EXTENSIONS or path.name.startswith("README"):
            return None, "artifact"
        return None, "other"

    return week, "other"


def discover_student_files(root: Path, student_ids: Iterable[str]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for student_id in student_ids:
        student_root = root / "anonymized_repos" / student_id
        if not student_root.exists():
            continue
        for file_path in iter_clean_files(student_root):
            relative = file_path.relative_to(student_root)
            week, role = classify_role(relative.parts, file_path)
            rows.append(
                {
                    "student_id": student_id,
                    "week": week,
                    "file_type": file_type_for_path(file_path),
                    "original_path": project_relative(file_path, root),
                    "normalized_role": role,
                }
            )
    rows.sort(key=lambda row: (row["student_id"], row["week"] or 99, row["original_path"]))
    return rows
