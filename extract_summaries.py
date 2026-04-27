from __future__ import annotations

from pathlib import Path

from .utils import (
    count_words,
    keyword_hits,
    normalize_text,
    safe_read_text,
    sentence_snippet,
    serialize_list,
)

TOOL_KEYWORDS = {
    "ChatGPT": ("chatgpt", "gpt "),
    "GitHub Copilot": ("copilot", "github copilot"),
    "Claude": ("claude",),
    "Gemini": ("gemini",),
    "Perplexity": ("perplexity",),
    "DeepSeek": ("deepseek",),
    "Figma": ("figma", "figma make"),
    "Cursor": ("cursor",),
    "Supabase": ("supabase",),
}

MODEL_KEYWORDS = {
    "GPT-5": ("gpt-5", "chatgpt - 5", "chatgpt 5"),
    "GPT-4": ("gpt-4", "4o", "gpt4"),
    "Claude Sonnet": ("claude sonnet", "sonnet"),
    "Gemini": ("gemini",),
    "DeepSeek": ("deepseek",),
}

BENEFIT_KEYWORDS = {
    "faster implementation": ("rychl", "speed", "ušet", "faster"),
    "planning support": ("plán", "roadmap", "špecifik", "specifik", "requirements"),
    "code generation": ("generovanie kódu", "generate code", "kód", "code"),
    "explanation/learning": ("vysvetl", "explain", "pochopi", "understand"),
    "design/prototyping": ("dizajn", "ui", "prototyp", "figma"),
    "idea generation": ("nápad", "brainstorm", "inspir", "alternatív"),
}

PROBLEM_KEYWORDS = {
    "misunderstood prompt": ("nepochop", "misunder", "usmerni", "spresni", "navies"),
    "wrong or unusable output": ("zle", "wrong", "nefung", "broken", "chyb"),
    "incomplete output": ("chýba", "missing", "incomplete", "nedokon"),
    "reprompting needed": ("viackrát", "niekoľko", "tretí pokus", "reprompt", "retry"),
    "hallucination/trust issue": ("halucin", "never", "skept", "overi", "verify"),
    "context limitation": ("kontext", "context", "stratil", "lost"),
}

POSITIVE_TRUST = (
    "veľmi dobre",
    "dobre",
    "spokoj",
    "pomohol",
    "useful",
    "helpful",
    "presne",
    "vhodné",
)

SKEPTICAL_TRUST = (
    "musel som overiť",
    "musela som overiť",
    "skept",
    "halucin",
    "nedôver",
    "neveri",
    "nepresn",
    "nespoľahl",
)

MANUAL_FIX_KEYWORDS = (
    "manuál",
    "ručne",
    "musel som opraviť",
    "musela som opraviť",
    "upravil som",
    "upravila som",
    "dokončil som",
    "doplnil som",
    "fixol som",
)

PROMPTING_PROBLEM_KEYWORDS = (
    "usmerni",
    "spresni",
    "prompt",
    "navies",
    "niekoľko pokusov",
    "tretí pokus",
    "musel som doplniť kontext",
)

VERIFICATION_KEYWORDS = (
    "otest",
    "overi",
    "skontrol",
    "build",
    "run",
    "spusti",
    "manual testing",
    "vizuálne",
)


def summary_quality_score(text: str) -> int:
    word_count = count_words(text)
    detail_signals = 0
    if keyword_hits(text, TOOL_KEYWORDS):
        detail_signals += 1
    if keyword_hits(text, MODEL_KEYWORDS):
        detail_signals += 1
    if keyword_hits(text, BENEFIT_KEYWORDS):
        detail_signals += 1
    if keyword_hits(text, PROBLEM_KEYWORDS):
        detail_signals += 1
    if any(token in text.lower() for token in MANUAL_FIX_KEYWORDS + VERIFICATION_KEYWORDS):
        detail_signals += 1

    if word_count < 10:
        return 0
    if word_count < 45 and detail_signals <= 1:
        return 1
    if word_count >= 120 and detail_signals >= 3:
        return 3
    if detail_signals >= 2:
        return 2
    return 1


def trust_signal(text: str) -> str:
    lowered = normalize_text(text).lower()
    positive = any(keyword in lowered for keyword in POSITIVE_TRUST)
    skeptical = any(keyword in lowered for keyword in SKEPTICAL_TRUST)
    if positive and skeptical:
        return "mixed"
    if skeptical:
        return "skeptical"
    if positive:
        return "trusting"
    return "neutral/unknown"


def boolean_signal(text: str, keywords: tuple[str, ...]) -> str:
    lowered = normalize_text(text).lower()
    return "yes" if any(keyword in lowered for keyword in keywords) else "no"


def extract_summary_table(root: Path, manifest_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for manifest_row in manifest_rows:
        if manifest_row["normalized_role"] != "summary":
            continue
        source_path = root / str(manifest_row["original_path"])
        text = safe_read_text(source_path)
        tools = keyword_hits(text, TOOL_KEYWORDS)
        models = keyword_hits(text, MODEL_KEYWORDS)
        benefits = keyword_hits(text, BENEFIT_KEYWORDS)
        problems = keyword_hits(text, PROBLEM_KEYWORDS)
        notes = []
        if not text.strip():
            notes.append("empty summary file")
        notes.append(f"word_count={count_words(text)}")
        if problems:
            notes.append(f"problem_signals={serialize_list(problems)}")
        rows.append(
            {
                "student_id": manifest_row["student_id"],
                "week": manifest_row["week"],
                "source_file": manifest_row["original_path"],
                "summary_quality_score": summary_quality_score(text),
                "tools_mentioned": serialize_list(tools),
                "models_mentioned": serialize_list(models),
                "benefits_mentioned": serialize_list(benefits),
                "problems_mentioned": serialize_list(problems),
                "trust_or_skepticism_signal": trust_signal(text),
                "mentions_manual_fixing": boolean_signal(text, MANUAL_FIX_KEYWORDS),
                "mentions_prompting_problem": boolean_signal(text, PROMPTING_PROBLEM_KEYWORDS),
                "mentions_verification": boolean_signal(text, VERIFICATION_KEYWORDS),
                "freeform_notes": sentence_snippet(" | ".join(notes), 260),
            }
        )
    rows.sort(key=lambda row: (row["student_id"], int(row["week"] or 99), str(row["source_file"])))
    return rows
