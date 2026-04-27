from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .utils import (
    average,
    choose_best_label,
    counter_to_ranked_string,
    count_words,
    keyword_hits,
    normalize_text,
    overlap_ratio,
    safe_read_text,
    sentence_snippet,
    serialize_list,
    tokenize_topic_words,
)

TASK_KEYWORDS = {
    "requirements/specification": (
        "specification",
        "špecifik",
        "požiadav",
        "requirement",
        "doménový model",
        "domain model",
        "use case",
        "budget",
        "team",
    ),
    "project planning": (
        "roadmap",
        "sprint",
        "plan",
        "timeline",
        "technology",
        "stack",
        "one-pager",
        "team",
    ),
    "feature implementation": (
        "implement",
        "endpoint",
        "feature",
        "create",
        "add",
        "dashboard",
        "subject",
        "predmet",
        "exam",
        "thesis",
        "register",
    ),
    "bug fixing": (
        "bug",
        "issue",
        "fix",
        "nefung",
        "doesn't work",
        "not work",
        "error",
        "wrong",
        "broken",
    ),
    "testing/debugging": (
        "debug",
        "test",
        "traceback",
        "stack trace",
        "exception",
        "pytest",
        "vitest",
        "jest",
    ),
    "UI redesign": (
        "ui",
        "design",
        "figma",
        "layout",
        "dashboard",
        "avatar",
        "sidebar",
        "logo",
        "color palette",
        "prototype",
    ),
    "authentication/authorization issue": (
        "login",
        "register",
        "auth",
        "jwt",
        "token",
        "role",
        "authorize",
        "permission",
        "rbac",
    ),
    "database/schema/RLS issue": (
        "database",
        "schema",
        "table",
        "sql",
        "migration",
        "foreign key",
        "supabase",
        "rls",
        "postgres",
    ),
    "refactor": (
        "refactor",
        "cleanup",
        "modular",
        "reorganize",
        "restructure",
    ),
    "deployment/runtime issue": (
        "docker",
        "deploy",
        "runtime",
        "npm run",
        "mvn",
        "dotnet",
        "build",
        "server",
        "compose",
    ),
    "translation/i18n": (
        "translate",
        "translation",
        "rewrite",
        "slovak",
        "english",
        "i18n",
        "localization",
    ),
}

AI_ROLE_KEYWORDS = {
    "explanation": ("explain", "vysvetl", "why", "prečo", "difference", "analy"),
    "planning": ("plan", "roadmap", "sprint", "timeline", "budget", "team"),
    "code generation": ("code", "endpoint", "component", "implement", "controller", "sql", "migration"),
    "bug fixing": ("fix", "debug", "issue", "error", "broken"),
    "refactor": ("refactor", "cleanup", "reorganize", "modularize"),
    "design/specification": ("design", "ui", "figma", "specification", "requirements", "diagram", "prototype"),
    "translation/content rewrite": ("translate", "rewrite", "wording", "slovak", "english"),
}

VERIFICATION_KEYWORDS = {
    "test suite": ("pytest", "vitest", "jest", "test suite", "unit test", "integration test"),
    "build/run": ("npm run", "mvn", "dotnet", "build", "run", "docker-compose", "spring-boot:run"),
    "manual testing": ("manual", "manuálne", "tested", "vyskúšal", "vyskúšala", "otestoval"),
    "visual check": ("visual", "vizuál", "looks", "responsive", "ui", "screenshot"),
    "repo check": ("readme", "repo", "repository", "checked files"),
}

OUTCOME_PATTERNS = {
    "regression/new bug": ("new error", "another issue", "ďalší problém", "introduc", "regression"),
    "unresolved": ("still broken", "stále nefung", "not working", "failed", "problem persists", "error remains"),
    "partially solved": ("partially", "čiastočne", "takmer", "almost", "mostly"),
    "solved": ("done", "hotovo", "fixed", "works", "successfully", "perfect", "solved"),
}

MANUAL_TAKEOVER_KEYWORDS = (
    "manuál",
    "ručne",
    "edit this code",
    "paste",
    "this code",
    "uprav tento kód",
    "doplním",
    "manually",
)


@dataclass
class InteractionUnit:
    prompt: str
    response: str
    sequence: int
    prompt_style: str
    task_type: str
    ai_role: str
    topic_words: set[str]


def normalize_dialogue_text(text: str) -> str:
    cleaned = normalize_text(text)
    cleaned = re.sub(r"(?i)<br\s*/?>", "\n", cleaned)
    replacements = [
        (r"(?i)<h2[^>]*>\s*prompt:\s*</h2>", "\nPROMPT:\n"),
        (r"(?i)<h2[^>]*>\s*response[^<]*</h2>", "\nRESPONSE:\n"),
        (r"(?im)^\s*question:\s*", "\nPROMPT:\n"),
        (r"(?im)^\s*ai\s*-\s*answer\s*:?\s*", "\nRESPONSE:\n"),
        (r"(?im)^\s*you said:\s*", "\nPROMPT:\n"),
        (r"(?im)^\s*pouzivatel:\s*", "\nPROMPT:\n"),
        (r"(?im)^\s*user:\s*", "\nPROMPT:\n"),
        (r"(?im)^\s*input:\s*", "\nPROMPT:\n"),
        (r"(?im)^\s*model:\s*", "\nRESPONSE:\n"),
        (r"(?im)^\s*assistant:\s*", "\nRESPONSE:\n"),
        (r"(?im)^\s*output:\s*", "\nRESPONSE:\n"),
        (r"(?im)^\s*response\s*\([^)]*\)\s*:?\s*", "\nRESPONSE:\n"),
        (r"(?im)^\s*response\s*:?\s*", "\nRESPONSE:\n"),
    ]
    for pattern, replacement in replacements:
        cleaned = re.sub(pattern, replacement, cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def split_labeled_segments(text: str) -> list[tuple[str, str]]:
    segments: list[tuple[str, str]] = []
    current_label: str | None = None
    buffer: list[str] = []
    for line in text.splitlines():
        marker = line.strip().upper()
        if marker in {"PROMPT:", "RESPONSE:"}:
            if current_label is not None:
                content = "\n".join(buffer).strip()
                if content:
                    segments.append((current_label, content))
            current_label = marker[:-1].lower()
            buffer = []
            continue
        buffer.append(line)
    if current_label is not None:
        content = "\n".join(buffer).strip()
        if content:
            segments.append((current_label, content))
    return segments


def classify_task_type(text: str, source_file: str) -> str:
    lowered = normalize_text(text).lower()
    scores = {label: 0 for label in TASK_KEYWORDS}
    for label, keywords in TASK_KEYWORDS.items():
        scores[label] = sum(1 for keyword in keywords if keyword in lowered)
    design_terms = ("ui", "design", "figma", "prototype", "dashboard", "sidebar", "logo", "avatar", "color")
    if any(term in lowered for term in design_terms):
        scores["UI redesign"] += 3
    if "figma" in source_file.lower():
        scores["UI redesign"] += 3
        scores["feature implementation"] = max(0, scores["feature implementation"] - 1)
    return choose_best_label(scores, default="unclear")


def classify_ai_role(text: str) -> str:
    lowered = normalize_text(text).lower()
    scores = {label: 0 for label in AI_ROLE_KEYWORDS}
    for label, keywords in AI_ROLE_KEYWORDS.items():
        scores[label] = sum(1 for keyword in keywords if keyword in lowered)
    return choose_best_label(scores, default="explanation")


def classify_prompt_style(prompt: str, response: str, sequence: int, total_units: int) -> str:
    combined = normalize_text(f"{prompt}\n{response}").lower()
    prompt_only = normalize_text(prompt).lower()
    if any(token in combined for token in ("mcp__", "tool call", "agent", "copilot", "supabase mcp")):
        return "agent orchestration"
    debug_tokens = ("exception", "traceback", "not work", "doesn't work", "debug", "unauthorized", "error:")
    if any(token in prompt_only for token in debug_tokens) or "issue" in prompt_only or "bug" in prompt_only:
        return "debug prompt"
    if prompt.count("\n") >= 6 or len(prompt) > 500 or prompt.count("•") >= 3 or prompt.count("- ") >= 3:
        return "instruction-pack"
    if sequence > 1 and total_units > 1 and len(prompt_only) < 260:
        if any(token in prompt_only for token in ("also", "now", "make", "replace", "improve", "ok great", "ďalej", "teraz")):
            return "follow-up clarification"
    if len(prompt_only) > 120 or "```" in prompt or ".cs" in prompt or ".tsx" in prompt:
        return "detailed task prompt"
    return "short prompt"


def extract_interaction_units(text: str, source_file: str) -> list[InteractionUnit]:
    normalized = normalize_dialogue_text(text)
    segments = split_labeled_segments(normalized)
    raw_units: list[tuple[str, str]] = []

    if segments:
        index = 0
        while index < len(segments):
            label, content = segments[index]
            if label == "prompt":
                response = ""
                if index + 1 < len(segments) and segments[index + 1][0] == "response":
                    response = segments[index + 1][1]
                    index += 1
                raw_units.append((content, response))
            elif label == "response":
                raw_units.append(("", content))
            index += 1
    elif normalized:
        raw_units.append((normalized, ""))

    units: list[InteractionUnit] = []
    total_units = len(raw_units)
    for sequence, (prompt, response) in enumerate(raw_units, start=1):
        task_type = classify_task_type(f"{prompt}\n{response}", source_file)
        ai_role = classify_ai_role(f"{prompt}\n{response}")
        prompt_style = classify_prompt_style(prompt, response, sequence, total_units)
        units.append(
            InteractionUnit(
                prompt=prompt,
                response=response,
                sequence=sequence,
                prompt_style=prompt_style,
                task_type=task_type,
                ai_role=ai_role,
                topic_words=tokenize_topic_words(f"{prompt}\n{response}"),
            )
        )
    return units


def should_merge(current: list[InteractionUnit], candidate: InteractionUnit) -> bool:
    if not current:
        return False
    current_task = current[0].task_type
    overlap = overlap_ratio(current[-1].topic_words, candidate.topic_words)
    if candidate.prompt_style == "follow-up clarification" and overlap >= 0.08:
        return True
    if current_task == candidate.task_type and overlap >= 0.12:
        return True
    if current_task == "UI redesign" and candidate.task_type == "UI redesign" and candidate.sequence > 1:
        return True
    return False


def merge_units_into_groups(units: list[InteractionUnit]) -> list[list[InteractionUnit]]:
    if not units:
        return []
    groups: list[list[InteractionUnit]] = []
    current_group: list[InteractionUnit] = [units[0]]
    for unit in units[1:]:
        if should_merge(current_group, unit):
            current_group.append(unit)
        else:
            groups.append(current_group)
            current_group = [unit]
    groups.append(current_group)
    return groups


def dominant_prompt_style(units: list[InteractionUnit]) -> str:
    styles = Counter(unit.prompt_style for unit in units)
    if any(unit.prompt_style == "agent orchestration" for unit in units):
        return "agent orchestration"
    if any(unit.prompt_style == "debug prompt" for unit in units):
        return "debug prompt"
    if len(units) > 1 and sum(1 for unit in units if unit.prompt_style == "follow-up clarification") >= len(units) - 1:
        return "follow-up clarification"
    return counter_to_ranked_string(styles, limit=1) or units[0].prompt_style


def dominant_ai_role(units: list[InteractionUnit], combined_text: str) -> str:
    role_counts = Counter(unit.ai_role for unit in units)
    if "fix" in combined_text.lower() or "error" in combined_text.lower():
        role_counts["bug fixing"] += 1
    if "design" in combined_text.lower() or "figma" in combined_text.lower():
        role_counts["design/specification"] += 1
    return counter_to_ranked_string(role_counts, limit=1) or "explanation"


def detect_extra_context_needed(combined_text: str, sibling_roles: list[str]) -> str:
    lowered = normalize_text(combined_text).lower()
    if any(token in lowered for token in ("stack trace", "traceback", "exception", "error:")):
        return "stack trace"
    if any(token in lowered for token in ("schema", "migration", "foreign key", "rls", "sql", "table")):
        return "DB schema"
    if any(token in lowered for token in (".cs", ".tsx", ".ts", ".java", ".sql", "controller", "component")):
        return "file path"
    if "image" in sibling_roles or any(token in lowered for token in ("screenshot", "figma", "image.png", "avatar", "logo")):
        return "screenshot"
    if any(token in lowered for token in ("example", "sample output", "expected output", "mock data")):
        return "example output"
    if any(token in lowered for token in ("repo", "repository", "dotnet react project", "project")):
        return "repo context"
    return "none"


def detect_verification(combined_text: str) -> str:
    lowered = normalize_text(combined_text).lower()
    for label in ("test suite", "build/run", "manual testing", "visual check", "repo check"):
        if any(keyword in lowered for keyword in VERIFICATION_KEYWORDS[label]):
            return label
    return "none"


def detect_outcome(combined_text: str, iteration_count: int) -> str:
    lowered = normalize_text(combined_text).lower()
    for label in ("regression/new bug", "unresolved", "partially solved", "solved"):
        if any(keyword in lowered for keyword in OUTCOME_PATTERNS[label]):
            return label
    if iteration_count >= 3:
        return "partially solved"
    return "unclear"


def detect_loop(units: list[InteractionUnit], outcome: str, combined_text: str) -> tuple[str, str]:
    lowered = normalize_text(combined_text).lower()
    if len(units) < 3 and outcome not in {"unresolved", "regression/new bug"}:
        return "no", ""
    if "done" in lowered and any(token in lowered for token in ("still", "stále", "broken", "not work")):
        return "yes", '"done" claimed but still broken'
    if any(token in lowered for token in ("new error", "another issue", "ďalší problém")):
        return "yes", "fix introduces new bug"
    if combined_text.count("```") >= 2 or "edit this code" in lowered or "uprav tento kód" in lowered:
        return "yes", "reprompt-paste loop"
    if outcome in {"unresolved", "partially solved", "regression/new bug"} or len(units) >= 3:
        return "yes", "repeated reprompting"
    return "no", ""


def detect_manual_takeover(combined_text: str) -> str:
    lowered = normalize_text(combined_text).lower()
    code_blocks = combined_text.count("```")
    if code_blocks >= 2 or any(keyword in lowered for keyword in MANUAL_TAKEOVER_KEYWORDS):
        return "high"
    if any(token in lowered for token in (".cs", ".tsx", ".java", ".sql", "controller", "component", "file")):
        return "medium"
    return "low"


def build_communication_episodes(root: Path, manifest_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    week_context: dict[tuple[str, int], list[str]] = defaultdict(list)
    for row in manifest_rows:
        week = row.get("week")
        if isinstance(week, int):
            week_context[(str(row["student_id"]), week)].append(str(row["normalized_role"]))

    episode_rows: list[dict[str, object]] = []
    per_student_counter: Counter[str] = Counter()

    for manifest_row in manifest_rows:
        if manifest_row["normalized_role"] != "communication":
            continue
        source_file = root / str(manifest_row["original_path"])
        text = safe_read_text(source_file)
        units = extract_interaction_units(text, str(manifest_row["original_path"]))
        grouped_units = merge_units_into_groups(units)
        sibling_roles = week_context.get((str(manifest_row["student_id"]), int(manifest_row["week"] or 0)), [])
        for group in grouped_units:
            combined_text = "\n\n".join(
                block for unit in group for block in (unit.prompt, unit.response) if block.strip()
            ).strip()
            if not combined_text:
                continue
            per_student_counter[str(manifest_row["student_id"])] += 1
            episode_index = per_student_counter[str(manifest_row["student_id"])]
            prompt_style = dominant_prompt_style(group)
            task_type = group[0].task_type
            ai_role = dominant_ai_role(group, combined_text)
            verification = detect_verification(combined_text)
            outcome = detect_outcome(combined_text, len(group))
            loop_flag, loop_type = detect_loop(group, outcome, combined_text)
            episode_rows.append(
                {
                    "student_id": manifest_row["student_id"],
                    "week": manifest_row["week"],
                    "episode_id": f"{manifest_row['student_id']}_w{int(manifest_row['week'] or 0):02d}_e{episode_index:02d}",
                    "source_file": manifest_row["original_path"],
                    "task_type": task_type,
                    "prompt_style": prompt_style,
                    "ai_role": ai_role,
                    "iteration_count_estimate": len(group),
                    "extra_context_needed": detect_extra_context_needed(combined_text, sibling_roles),
                    "verification_present": verification,
                    "outcome": outcome,
                    "loop_flag": loop_flag,
                    "loop_type": loop_type,
                    "manual_takeover": detect_manual_takeover(combined_text),
                    "notes": sentence_snippet(
                        " | ".join(
                            [
                                f"merged_turns={len(group)}",
                                f"response_present={'yes' if any(unit.response.strip() for unit in group) else 'no'}",
                                f"prompt_word_count={sum(count_words(unit.prompt) for unit in group)}",
                                f"response_word_count={sum(count_words(unit.response) for unit in group)}",
                            ]
                        ),
                        280,
                    ),
                }
            )
    episode_rows.sort(key=lambda row: (row["student_id"], int(row["week"] or 99), str(row["episode_id"])))
    return episode_rows


def build_student_communication_profiles(episode_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for episode in episode_rows:
        grouped[str(episode["student_id"])].append(episode)

    for student_id, student_rows in grouped.items():
        total = len(student_rows)
        task_counter = Counter(str(row["task_type"]) for row in student_rows)
        style_counter = Counter(str(row["prompt_style"]) for row in student_rows)
        loop_count = sum(1 for row in student_rows if row["loop_flag"] == "yes")
        verification_count = sum(1 for row in student_rows if row["verification_present"] != "none")
        extra_context_count = sum(1 for row in student_rows if row["extra_context_needed"] != "none")
        explanation_count = sum(1 for row in student_rows if row["ai_role"] == "explanation")
        code_gen_count = sum(1 for row in student_rows if row["ai_role"] == "code generation")
        solved_count = sum(1 for row in student_rows if row["outcome"] == "solved")
        unresolved_count = sum(1 for row in student_rows if row["outcome"] in {"unresolved", "regression/new bug"})
        iterations = [float(row["iteration_count_estimate"]) for row in student_rows]

        rows.append(
            {
                "student_id": student_id,
                "dominant_task_types": counter_to_ranked_string(task_counter, limit=3),
                "dominant_prompt_styles": counter_to_ranked_string(style_counter, limit=3),
                "total_episodes": total,
                "mean_iterations_per_episode": round(average(iterations) or 0.0, 2),
                "number_of_loop_episodes": loop_count,
                "number_of_episodes_with_explicit_verification": verification_count,
                "number_of_episodes_needing_extra_context": extra_context_count,
                "proportion_explanation_use": round(explanation_count / total, 3) if total else 0.0,
                "proportion_code_generation_use": round(code_gen_count / total, 3) if total else 0.0,
                "proportion_solved_episodes": round(solved_count / total, 3) if total else 0.0,
                "proportion_unresolved_episodes": round(unresolved_count / total, 3) if total else 0.0,
            }
        )
    rows.sort(key=lambda row: row["student_id"])
    return rows
