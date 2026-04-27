from __future__ import annotations

import csv
import json
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Sequence

STUDENT_ID_PATTERN = re.compile(r"^[a-z]{5}$")

IGNORED_NAMES = {
    ".DS_Store",
}

IGNORED_DIRS = {
    ".git",
    "__MACOSX",
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".idea",
    ".run",
    ".pytest_cache",
    ".venv",
    "venv",
    "bin",
    "obj",
}

TEXT_EXTENSIONS = {
    ".csv",
    ".cs",
    ".css",
    ".dockerignore",
    ".gitignore",
    ".html",
    ".java",
    ".js",
    ".json",
    ".jsx",
    ".lock",
    ".md",
    ".mjs",
    ".properties",
    ".py",
    ".sh",
    ".sql",
    ".sln",
    ".svg",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}

IMAGE_EXTENSIONS = {
    ".gif",
    ".jpeg",
    ".jpg",
    ".png",
    ".svg",
    ".webp",
}

PROJECT_MARKER_NAMES = {
    "README",
    "README.md",
    "README_en.md",
    "docker-compose.yml",
    "docker-compose.yaml",
    "Dockerfile",
    "package.json",
    "package-lock.json",
    "pom.xml",
    "requirements.txt",
    "vite.config.js",
    "vite.config.ts",
    "next.config.js",
    "next.config.ts",
    "tsconfig.json",
}

REPO_META_MARKERS = {
    "README",
    "README.md",
    "README_en.md",
    "docker-compose.yml",
    "docker-compose.yaml",
    "Dockerfile",
    "package.json",
    "package-lock.json",
    "pom.xml",
    "artifacts.sln",
    "requirements.txt",
    "tsconfig.json",
    "tsconfig.node.json",
    "vite.config.js",
    "vite.config.ts",
    "next.config.js",
    "next.config.ts",
    "eslint.config.js",
    "eslint.config.mjs",
    "postcss.config.mjs",
    "technologies.txt",
}

STOPWORDS = {
    "a",
    "aj",
    "ako",
    "ale",
    "alebo",
    "and",
    "asi",
    "at",
    "be",
    "bol",
    "bola",
    "bolo",
    "by",
    "byť",
    "cez",
    "co",
    "do",
    "for",
    "from",
    "i",
    "iba",
    "ich",
    "if",
    "in",
    "is",
    "it",
    "ja",
    "je",
    "k",
    "keď",
    "len",
    "ma",
    "mal",
    "mali",
    "mi",
    "na",
    "nad",
    "ne",
    "nie",
    "o",
    "od",
    "po",
    "pod",
    "pre",
    "pri",
    "s",
    "sa",
    "si",
    "som",
    "su",
    "sú",
    "system",
    "tak",
    "tam",
    "te",
    "the",
    "this",
    "to",
    "tu",
    "v",
    "vo",
    "we",
    "with",
    "you",
    "z",
    "za",
    "ze",
    "že",
}


def normalize_student_id(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = normalize_text(value).strip().lower()
    return normalized or None


def discover_student_ids(root: Path) -> tuple[str, ...]:
    repos_root = root / "anonymized_repos"
    if not repos_root.exists():
        return ()
    student_ids = [
        path.name.lower()
        for path in repos_root.iterdir()
        if path.is_dir() and STUDENT_ID_PATTERN.fullmatch(path.name.lower())
    ]
    return tuple(sorted(student_ids))


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text).replace("\xa0", " ")
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.replace("\u200b", "")
    return normalized


def normalized_header(value: str) -> str:
    cleaned = normalize_text(value).strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    return cleaned


def safe_read_text(path: Path) -> str:
    raw = path.read_bytes()
    encodings = ("utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "cp1250", "latin1")
    for encoding in encodings:
        try:
            return normalize_text(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return normalize_text(raw.decode("utf-8", errors="ignore"))


def iter_clean_files(root: Path) -> Iterator[Path]:
    for current, dirnames, filenames in os.walk(root):
        dirnames[:] = [dirname for dirname in dirnames if dirname not in IGNORED_DIRS]
        current_path = Path(current)
        for filename in filenames:
            if filename in IGNORED_NAMES:
                continue
            yield current_path / filename


def infer_week_from_parts(parts: Sequence[str]) -> int | None:
    for part in parts:
        stripped = part.strip()
        if re.fullmatch(r"(0?[1-9]|1[0-2])", stripped):
            return int(stripped)
    return None


def project_relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def serialize_list(values: Iterable[str | int | float | None]) -> str:
    seen: list[str] = []
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.append(text)
    return "; ".join(seen)


def count_words(text: str) -> int:
    return len(re.findall(r"\b[\w@#.+/-]+\b", normalize_text(text), flags=re.UNICODE))


def keyword_hits(text: str, mapping: Mapping[str, Sequence[str]]) -> list[str]:
    haystack = normalize_text(text).lower()
    matches: list[str] = []
    for label, keywords in mapping.items():
        if any(keyword.lower() in haystack for keyword in keywords):
            matches.append(label)
    return matches


def first_nonempty_line(text: str) -> str:
    for line in normalize_text(text).splitlines():
        cleaned = line.strip(" -*#\t")
        if cleaned:
            return cleaned
    return ""


def sentence_snippet(text: str, max_chars: int = 240) -> str:
    cleaned = normalize_text(text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    snippet = cleaned[: max_chars - 3].rstrip()
    return f"{snippet}..."


def write_csv(path: Path, rows: Sequence[Mapping[str, object]], fieldnames: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            formatted = {}
            for field in fieldnames:
                value = row.get(field)
                if isinstance(value, (list, tuple, set)):
                    formatted[field] = serialize_list(value)
                elif isinstance(value, dict):
                    formatted[field] = json.dumps(value, ensure_ascii=False, sort_keys=True)
                else:
                    formatted[field] = value
            writer.writerow(formatted)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def tokenize_topic_words(text: str) -> set[str]:
    words = re.findall(r"[A-Za-zÀ-ž0-9_+-]{3,}", normalize_text(text).lower())
    return {word for word in words if word not in STOPWORDS}


def overlap_ratio(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    intersection = left & right
    union = left | right
    if not union:
        return 0.0
    return len(intersection) / len(union)


def choose_best_label(scores: Mapping[str, int], default: str = "unknown") -> str:
    if not scores:
        return default
    best_label = default
    best_score = 0
    for label, score in scores.items():
        if score > best_score:
            best_label = label
            best_score = score
    return best_label if best_score > 0 else default


def average(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def counter_to_ranked_string(counter: Counter[str], limit: int = 3) -> str:
    if not counter:
        return ""
    ordered = [label for label, _count in counter.most_common(limit) if label]
    return serialize_list(ordered)


def detect_candidate_project_roots(artifact_root: Path) -> list[Path]:
    candidates: set[Path] = set()
    if artifact_root.exists():
        candidates.add(artifact_root)
    for file_path in iter_clean_files(artifact_root):
        if file_path.name in PROJECT_MARKER_NAMES or file_path.suffix in {".sln", ".csproj", ".gradle"}:
            candidates.add(file_path.parent)
    ordered = sorted(candidates, key=lambda item: (len(item.parts), item.as_posix()))
    return ordered


def header_lookup(row: Mapping[str, str], *candidates: str) -> str:
    normalized_map = {normalized_header(key): key for key in row.keys()}
    for candidate in candidates:
        lookup = normalized_header(candidate)
        if lookup in normalized_map:
            return row.get(normalized_map[lookup], "")
        for normalized_key, original_key in normalized_map.items():
            if normalized_key.startswith(lookup):
                return row.get(original_key, "")
    return ""
