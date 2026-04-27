from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from .utils import average, header_lookup, normalize_student_id, serialize_list

POSITIVE_WORDS = (
    "dobr",
    "výborn",
    "profesion",
    "modul",
    "čitateľ",
    "intuit",
    "funkč",
    "responz",
    "clean",
    "prehľad",
)

NEGATIVE_WORDS = (
    "slab",
    "chyb",
    "probl",
    "nefung",
    "hardcod",
    "plaintext",
    "mimo obrazovky",
    "absenc",
    "debug",
    "nekonzistent",
)

STRENGTH_THEMES = {
    "broad functionality": ("funkč", "širok", "plnohodnot", "many features"),
    "professional UI": ("profesion", "ui", "vizuál", "intuit", "design"),
    "modular/readable code": ("modul", "čitateľ", "architekt", "clean", "prehľad"),
    "role support": ("role", "autoriz", "dashboard", "student", "učiteľ", "admin"),
    "responsive presentation": ("responz", "responsive"),
}

WEAKNESS_THEMES = {
    "responsive/layout issues": ("mimo obrazovky", "responsive", "responz"),
    "hardcoded/demo data": ("na tvrdo", "hardcoded", "demo", "mock"),
    "security concern": ("plaintext", "token", "cors", "security", "zraniteľ"),
    "testing gap": ("test", "netest", "testing", "protokol"),
    "missing depth": ("chýba", "missing", "nedotiahn", "surface", "povrchovo"),
}

SECURITY_THEMES = {
    "token/session handling": ("sessionstorage", "token", "jwt"),
    "plaintext/debug logging": ("plaintext", "console", "log"),
    "authorization coverage": ("role", "backend", "authorize", "access"),
    "injection/data safety": ("injection", "sql", "query"),
}

TESTING_THEMES = {
    "manual walkthrough only": ("prechod", "manual", "v rýchlosti", "klik"),
    "limited test evidence": ("nevidel", "neviem", "bez", "missing"),
    "found defects": ("chyb", "bug", "issue"),
}


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def sentiment_score(text: str) -> float:
    lowered = text.lower()
    positive = sum(lowered.count(token) for token in POSITIVE_WORDS)
    negative = sum(lowered.count(token) for token in NEGATIVE_WORDS)
    total = positive + negative
    if total == 0:
        return 0.0
    return round((positive - negative) / total, 3)


def recurring_themes(texts: list[str], themes: dict[str, tuple[str, ...]]) -> str:
    counter: Counter[str] = Counter()
    for text in texts:
        lowered = text.lower()
        for label, keywords in themes.items():
            if any(keyword in lowered for keyword in keywords):
                counter[label] += 1
    return serialize_list(f"{label} ({count})" for label, count in counter.most_common())


def build_self_report_join(root: Path, student_ids: tuple[str, ...]) -> list[dict[str, object]]:
    csv_path = root / "GenAI SE Data Anonymized.csv"
    rows = load_csv_rows(csv_path)
    by_student = {normalize_student_id(row.get("Meno")): row for row in rows if normalize_student_id(row.get("Meno"))}

    joined_rows: list[dict[str, object]] = []
    for student_id in student_ids:
        row = by_student.get(student_id)
        if not row:
            joined_rows.append(
                {
                    "student_id": student_id,
                    "self_report_found": "no",
                    "used_tools_models": "",
                    "general_evaluation_of_genai": "",
                    "average_weekly_hours": "",
                    "created_functionality": "",
                    "level_of_elaboration": "",
                    "ui_rating": "",
                    "code_quality_rating": "",
                    "security_rating": "",
                    "open_text_summary": "",
                }
            )
            continue

        joined_rows.append(
            {
                "student_id": student_id,
                "self_report_found": "yes",
                "used_tools_models": header_lookup(
                    row,
                    "Ktoré nástroje a modely LLM ste najviac využívali pri vytváraní projektu na tomto predmete?",
                ),
                "general_evaluation_of_genai": header_lookup(
                    row, "Ako celkovo hodnotíte nástroje GenAI a ich využitie pri vývoji softvéru?"
                ),
                "average_weekly_hours": header_lookup(
                    row, "Koľko hodín týždenne ste v priemere venovali projektu na tomto predmete?"
                ),
                "created_functionality": header_lookup(row, "Vytvorená funkcionalita"),
                "level_of_elaboration": header_lookup(row, "Detailnosť rozpracovania"),
                "ui_rating": header_lookup(row, "Používateľské rozhranie"),
                "code_quality_rating": header_lookup(row, "Kvalita zdrojového kódu"),
                "security_rating": header_lookup(row, "Bezpečnosť"),
                "open_text_summary": header_lookup(row, "Zhrnutie opíšte silné a slabé stránky vášho riešenia"),
            }
        )
    return joined_rows


def build_peer_eval_summary(root: Path, student_ids: tuple[str, ...]) -> list[dict[str, object]]:
    csv_path = root / "GenAI in SE Data Testing.csv"
    rows = load_csv_rows(csv_path)
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in rows:
        evaluated = normalize_student_id(
            header_lookup(row, "Autor hodnoteného projektu meno a priezvisko")
        )
        if evaluated in student_ids:
            grouped[evaluated].append(row)

    summary_rows: list[dict[str, object]] = []
    for student_id in student_ids:
        student_reviews = grouped.get(student_id, [])
        evaluator_ids = [
            normalize_student_id(header_lookup(review, "Hodnotiteľ meno a priezvisko")) or ""
            for review in student_reviews
        ]
        functionality_texts = [header_lookup(review, "Funkcionalita stručne opíšte funkcionalitu") for review in student_reviews]
        ux_texts = [header_lookup(review, "Hodnotenie používateľského zážitku stručne opíšte") for review in student_reviews]
        code_texts = [header_lookup(review, "Kvalita zdrojového kódu vyhodnoťte kvalitu") for review in student_reviews]
        security_texts = [header_lookup(review, "Bezpečnosť vyhodnoťte riešenie") for review in student_reviews]
        testing_texts = [header_lookup(review, "Testovanie uveďte ako ste postupovali") for review in student_reviews]
        summary_texts = [header_lookup(review, "Zhrnutie opíšte silné a slabé stránky riešenia") for review in student_reviews]

        all_texts = functionality_texts + ux_texts + code_texts + security_texts + testing_texts + summary_texts
        sentiments = [sentiment_score(text) for text in all_texts if text]
        mean_sentiment = round(average(sentiments) or 0.0, 3)

        summary_rows.append(
            {
                "student_id": student_id,
                "number_of_peer_reviews": len(student_reviews),
                "evaluator_ids": serialize_list(evaluator_ids),
                "key_recurring_strengths": recurring_themes(all_texts, STRENGTH_THEMES),
                "key_recurring_weaknesses": recurring_themes(all_texts, WEAKNESS_THEMES),
                "average_sentiment": mean_sentiment,
                "recurring_security_concerns": recurring_themes(security_texts + summary_texts, SECURITY_THEMES),
                "recurring_testability_concerns": recurring_themes(testing_texts + summary_texts, TESTING_THEMES),
                "functionality_notes": serialize_list(text[:220].strip() for text in functionality_texts if text),
                "ux_notes": serialize_list(text[:220].strip() for text in ux_texts if text),
                "code_quality_notes": serialize_list(text[:220].strip() for text in code_texts if text),
                "security_notes": serialize_list(text[:220].strip() for text in security_texts if text),
                "strengths_weaknesses_notes": serialize_list(text[:220].strip() for text in summary_texts if text),
            }
        )

    summary_rows.sort(key=lambda row: row["student_id"])
    return summary_rows
