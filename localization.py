from __future__ import annotations

import re
from typing import Sequence

LANGUAGES: tuple[str, ...] = ("en", "sk")

CSV_SCHEMAS: dict[str, list[str]] = {
    "dataset_manifest.csv": ["student_id", "week", "file_type", "original_path", "normalized_role"],
    "student_week_availability.csv": [
        "student_id",
        "week",
        "week_present",
        "summary_file_count",
        "communication_file_count",
        "supplementary_file_count",
        "image_file_count",
        "other_file_count",
        "primary_summary_paths",
        "primary_communication_paths",
        "supplementary_paths",
        "image_paths",
        "artifact_root",
        "possible_repo_roots",
    ],
    "weekly_summary_table.csv": [
        "student_id",
        "week",
        "source_file",
        "summary_quality_score",
        "tools_mentioned",
        "models_mentioned",
        "benefits_mentioned",
        "problems_mentioned",
        "trust_or_skepticism_signal",
        "mentions_manual_fixing",
        "mentions_prompting_problem",
        "mentions_verification",
        "freeform_notes",
    ],
    "communication_episodes.csv": [
        "student_id",
        "week",
        "episode_id",
        "source_file",
        "task_type",
        "prompt_style",
        "ai_role",
        "iteration_count_estimate",
        "extra_context_needed",
        "verification_present",
        "outcome",
        "loop_flag",
        "loop_type",
        "manual_takeover",
        "notes",
    ],
    "student_communication_profiles.csv": [
        "student_id",
        "dominant_task_types",
        "dominant_prompt_styles",
        "total_episodes",
        "mean_iterations_per_episode",
        "number_of_loop_episodes",
        "number_of_episodes_with_explicit_verification",
        "number_of_episodes_needing_extra_context",
        "proportion_explanation_use",
        "proportion_code_generation_use",
        "proportion_solved_episodes",
        "proportion_unresolved_episodes",
    ],
    "repo_metrics.csv": [
        "student_id",
        "artifact_root",
        "artifact_git_available",
        "commit_count",
        "unique_author_count",
        "anonymized_authors",
        "first_commit_date",
        "last_commit_date",
        "commit_span_days",
        "files_changed_count",
        "weekly_commit_summary",
        "activity_pattern",
    ],
    "project_stack_summary.csv": [
        "student_id",
        "artifact_root",
        "possible_repo_roots",
        "project_description",
        "main_stack",
        "frontend_stack",
        "backend_stack",
        "database_stack",
        "major_technologies",
        "frontend_backend_split",
        "static_file_count",
        "top_file_extensions",
        "run_instructions_present",
        "run_instructions",
        "likely_runnable",
        "evidence_notes",
    ],
    "weekly_code_churn.csv": [
        "student_id",
        "iso_week",
        "inferred_course_week",
        "commit_count",
        "files_changed_count",
        "total_added_lines",
        "total_deleted_lines",
        "code_added_lines",
        "code_deleted_lines",
        "noncode_added_lines",
        "noncode_deleted_lines",
        "top_changed_extensions",
        "first_commit_date",
        "last_commit_date",
        "attribution_basis",
    ],
    "communication_code_link_estimates.csv": [
        "student_id",
        "week",
        "episode_id",
        "source_file",
        "task_type",
        "prompt_style",
        "attribution_level",
        "episode_count_same_week",
        "weekly_commit_count",
        "weekly_code_added_lines",
        "weekly_code_deleted_lines",
        "estimated_code_added_lines_share",
        "estimated_code_deleted_lines_share",
        "evidence_quality",
        "caveat",
        "episode_excerpt",
    ],
    "self_report_join.csv": [
        "student_id",
        "self_report_found",
        "used_tools_models",
        "general_evaluation_of_genai",
        "average_weekly_hours",
        "created_functionality",
        "level_of_elaboration",
        "ui_rating",
        "code_quality_rating",
        "security_rating",
        "open_text_summary",
    ],
    "peer_eval_summary.csv": [
        "student_id",
        "number_of_peer_reviews",
        "evaluator_ids",
        "key_recurring_strengths",
        "key_recurring_weaknesses",
        "average_sentiment",
        "recurring_security_concerns",
        "recurring_testability_concerns",
        "functionality_notes",
        "ux_notes",
        "code_quality_notes",
        "security_notes",
        "strengths_weaknesses_notes",
    ],
}

HEADER_TRANSLATIONS_SK = {
    "student_id": "id_studenta",
    "week": "tyzden",
    "file_type": "typ_suboru",
    "original_path": "povodna_cesta",
    "normalized_role": "normalizovana_rola",
    "week_present": "tyzden_pritomny",
    "summary_file_count": "pocet_sumarov",
    "communication_file_count": "pocet_komunikacnych_suborov",
    "supplementary_file_count": "pocet_doplnkovych_suborov",
    "image_file_count": "pocet_obrazkov",
    "other_file_count": "pocet_inych_suborov",
    "primary_summary_paths": "cesty_hlavnych_sumarov",
    "primary_communication_paths": "cesty_hlavnej_komunikacie",
    "supplementary_paths": "cesty_doplnkovych_suborov",
    "image_paths": "cesty_obrazkov",
    "artifact_root": "koren_artifaktov",
    "possible_repo_roots": "mozne_korene_repozitara",
    "source_file": "zdrojovy_subor",
    "summary_quality_score": "skore_kvality_sumara",
    "tools_mentioned": "spomenute_nastroje",
    "models_mentioned": "spomenute_modely",
    "benefits_mentioned": "spomenute_prinosy",
    "problems_mentioned": "spomenute_problemy",
    "trust_or_skepticism_signal": "signal_dovery_alebo_skepsy",
    "mentions_manual_fixing": "spomina_manualne_opravy",
    "mentions_prompting_problem": "spomina_problem_s_promptovanim",
    "mentions_verification": "spomina_verifikaciu",
    "freeform_notes": "volne_poznamky",
    "episode_id": "id_epizody",
    "task_type": "typ_ulohy",
    "prompt_style": "styl_promptu",
    "ai_role": "rola_ai",
    "iteration_count_estimate": "odhad_poctu_iteracii",
    "extra_context_needed": "potrebny_dodatocny_kontext",
    "verification_present": "pritomna_verifikacia",
    "outcome": "vysledok",
    "loop_flag": "indikator_cyklu",
    "loop_type": "typ_cyklu",
    "manual_takeover": "miera_manualneho_prevzatia",
    "notes": "poznamky",
    "dominant_task_types": "dominantne_typy_uloh",
    "dominant_prompt_styles": "dominantne_styly_promptov",
    "total_episodes": "celkovy_pocet_epizod",
    "mean_iterations_per_episode": "priemer_iteracii_na_epizodu",
    "number_of_loop_episodes": "pocet_cyklickych_epizod",
    "number_of_episodes_with_explicit_verification": "pocet_epizod_s_explicitnou_verifikaciou",
    "number_of_episodes_needing_extra_context": "pocet_epizod_vyzadujucich_dodatocny_kontext",
    "proportion_explanation_use": "podiel_pouzitia_na_vysvetlovanie",
    "proportion_code_generation_use": "podiel_pouzitia_na_generovanie_kodu",
    "proportion_solved_episodes": "podiel_vyriesenych_epizod",
    "proportion_unresolved_episodes": "podiel_nevyriesenych_epizod",
    "artifact_git_available": "git_dostupny_v_artifaktoch",
    "commit_count": "pocet_commitov",
    "unique_author_count": "pocet_unikatnych_autorov",
    "anonymized_authors": "anonymizovani_autori",
    "first_commit_date": "datum_prveho_commitu",
    "last_commit_date": "datum_posledneho_commitu",
    "commit_span_days": "rozsah_commitov_v_dnoch",
    "files_changed_count": "pocet_zmenenych_suborov",
    "weekly_commit_summary": "tyzdenny_suhrn_commitov",
    "activity_pattern": "vzorec_aktivity",
    "project_description": "opis_projektu",
    "main_stack": "hlavny_stack",
    "frontend_stack": "frontend_stack",
    "backend_stack": "backend_stack",
    "database_stack": "databazovy_stack",
    "major_technologies": "hlavne_technologie",
    "frontend_backend_split": "rozdelenie_frontend_backend",
    "static_file_count": "staticky_pocet_suborov",
    "top_file_extensions": "najcastejsie_pripony_suborov",
    "run_instructions_present": "pritomne_pokyny_na_spustenie",
    "run_instructions": "pokyny_na_spustenie",
    "likely_runnable": "pravdepodobne_spustitelne",
    "evidence_notes": "poznamky_k_dokazom",
    "iso_week": "iso_tyzden",
    "inferred_course_week": "odhadnuty_kurzovy_tyzden",
    "total_added_lines": "celkovo_pridane_riadky",
    "total_deleted_lines": "celkovo_odstranene_riadky",
    "code_added_lines": "pridane_riadky_kodu",
    "code_deleted_lines": "odstranene_riadky_kodu",
    "noncode_added_lines": "pridane_riadky_mimo_kodu",
    "noncode_deleted_lines": "odstranene_riadky_mimo_kodu",
    "top_changed_extensions": "najcastejsie_menene_pripony",
    "attribution_basis": "zaklad_priradenia",
    "attribution_level": "uroven_priradenia",
    "episode_count_same_week": "pocet_epizod_v_tom_istom_tyzdni",
    "weekly_commit_count": "pocet_commitov_v_tyzdni",
    "weekly_code_added_lines": "tyzdenne_pridane_riadky_kodu",
    "weekly_code_deleted_lines": "tyzdenne_odstranene_riadky_kodu",
    "estimated_code_added_lines_share": "odhad_podielu_pridanych_riadkov",
    "estimated_code_deleted_lines_share": "odhad_podielu_odstranenych_riadkov",
    "evidence_quality": "kvalita_dokazu",
    "caveat": "metodicka_poznamka",
    "episode_excerpt": "ukazka_epizody",
    "self_report_found": "najdeny_self_report",
    "used_tools_models": "pouzite_nastroje_a_modely",
    "general_evaluation_of_genai": "vseobecne_hodnotenie_genai",
    "average_weekly_hours": "priemerne_tyzdenne_hodiny",
    "created_functionality": "vytvorena_funkcionalita",
    "level_of_elaboration": "uroven_rozpracovania",
    "ui_rating": "hodnotenie_ui",
    "code_quality_rating": "hodnotenie_kvality_kodu",
    "security_rating": "hodnotenie_bezpecnosti",
    "open_text_summary": "otvorene_textove_zhrnutie",
    "number_of_peer_reviews": "pocet_peer_review",
    "evaluator_ids": "id_hodnotitelov",
    "key_recurring_strengths": "klucove_opakujuce_sa_silne_stranky",
    "key_recurring_weaknesses": "klucove_opakujuce_sa_slabiny",
    "average_sentiment": "priemerny_sentiment",
    "recurring_security_concerns": "opakujuce_sa_bezpecnostne_obavy",
    "recurring_testability_concerns": "opakujuce_sa_obavy_o_testovatelnost",
    "functionality_notes": "poznamky_k_funkcionalite",
    "ux_notes": "poznamky_k_ux",
    "code_quality_notes": "poznamky_k_kvalite_kodu",
    "security_notes": "poznamky_k_bezpecnosti",
    "strengths_weaknesses_notes": "poznamky_k_silnym_a_slabym_strankam",
}

VALUE_TRANSLATIONS_SK = {
    "summary": "sumár",
    "communication": "komunikácia",
    "supplementary": "doplnok",
    "artifact": "artifakt",
    "repo-meta": "repo meta",
    "image": "obrázok",
    "other": "iné",
    "yes": "áno",
    "no": "nie",
    "none": "žiadne",
    "unknown": "neznáme",
    "mixed": "zmiešané",
    "skeptical": "skeptické",
    "trusting": "dôverujúce",
    "neutral/unknown": "neutrálne / neisté",
    "faster implementation": "rýchlejšia implementácia",
    "planning support": "podpora plánovania",
    "code generation": "generovanie kódu",
    "explanation/learning": "vysvetľovanie / učenie",
    "design/prototyping": "dizajn / prototypovanie",
    "idea generation": "generovanie nápadov",
    "misunderstood prompt": "nepochopený prompt",
    "wrong or unusable output": "nesprávny alebo nepoužiteľný výstup",
    "incomplete output": "neúplný výstup",
    "reprompting needed": "potrebné opakované promptovanie",
    "hallucination/trust issue": "halucinácia alebo problém dôvery",
    "context limitation": "obmedzenie kontextu",
    "requirements/specification": "požiadavky / špecifikácia",
    "project planning": "plánovanie projektu",
    "feature implementation": "implementácia funkcionality",
    "bug fixing": "oprava chýb",
    "testing/debugging": "testovanie / debugging",
    "UI redesign": "UI redizajn",
    "authentication/authorization issue": "problém autentifikácie / autorizácie",
    "database/schema/RLS issue": "problém databázy / schémy / RLS",
    "refactor": "refaktoring",
    "deployment/runtime issue": "problém nasadenia / runtime",
    "translation/i18n": "preklad / i18n",
    "unclear": "nejasné",
    "short prompt": "krátky prompt",
    "detailed task prompt": "detailný zadávací prompt",
    "instruction-pack": "balík inštrukcií",
    "debug prompt": "debug prompt",
    "follow-up clarification": "doplňujúce spresnenie",
    "agent orchestration": "orchestrácia agentov",
    "explanation": "vysvetlenie",
    "planning": "plánovanie",
    "design/specification": "dizajn / špecifikácia",
    "translation/content rewrite": "preklad / prepis obsahu",
    "file path": "cesta k súboru",
    "DB schema": "DB schéma",
    "stack trace": "stack trace",
    "screenshot": "screenshot",
    "example output": "ukážkový výstup",
    "repo context": "kontext repozitára",
    "visual check": "vizuálna kontrola",
    "build/run": "build / spustenie",
    "manual testing": "manuálne testovanie",
    "test suite": "testovacia sada",
    "repo check": "kontrola repozitára",
    "solved": "vyriešené",
    "partially solved": "čiastočne vyriešené",
    "unresolved": "nevyriešené",
    "regression/new bug": "regresia / nová chyba",
    '"done" claimed but still broken': 'AI tvrdí "hotovo", ale problém pretrváva',
    "fix introduces new bug": "oprava vytvorí novú chybu",
    "reprompt-paste loop": "cyklus reprompt-paste",
    "repeated reprompting": "opakované repromptovanie",
    "same issue returns": "vracia sa rovnaký problém",
    "low": "nízka",
    "medium": "stredná",
    "high": "vysoká",
    "no-git": "bez gitu",
    "no-history": "bez histórie",
    "minimal": "minimálna",
    "bursty": "nárazová",
    "continuous": "priebežná",
    "partial/unclear": "čiastočné / nejasné",
    "Documented": "zdokumentované",
    "npm scripts": "npm skripty",
    "Docker Compose": "Docker Compose",
    "broad functionality": "široká funkcionalita",
    "professional UI": "profesionálne UI",
    "modular/readable code": "modulárny / čitateľný kód",
    "role support": "podpora rolí",
    "responsive presentation": "responzívne rozhranie",
    "responsive/layout issues": "problémy s rozložením / responzivitou",
    "hardcoded/demo data": "natvrdo / demo dáta",
    "security concern": "bezpečnostná obava",
    "testing gap": "medzera v testovaní",
    "missing depth": "chýbajúca hĺbka",
    "token/session handling": "práca s tokenom / session",
    "plaintext/debug logging": "plaintext / debug logovanie",
    "authorization coverage": "pokrytie autorizácie",
    "injection/data safety": "injection / dátová bezpečnosť",
    "manual walkthrough only": "iba manuálny priechod",
    "limited test evidence": "obmedzené dôkazy o testovaní",
    "found defects": "nájdené chyby",
    "week_estimate": "odhad podľa týždňa",
    "weekly_git_match": "zhoda s git týždňom",
    "no_matching_git_week": "bez zhody s git týždňom",
    "git numstat by ISO commit week; course week inferred from each student's chronological commit weeks": "git numstat podľa ISO týždňa commitu; kurzový týždeň je odvodený z chronologických commit týždňov každého študenta",
    "Prompt-level causal attribution is not available without explicit commit-to-prompt links; this row distributes weekly code churn across same-week communication episodes.": "Kauzálne priradenie na úrovni konkrétneho promptu nie je bez explicitných väzieb commit-prompt dostupné; tento riadok rozdeľuje týždenný code churn medzi komunikačné epizódy v rovnakom týždni.",
}

DIRECT_TRANSLATION_FIELDS = {
    "normalized_role",
    "week_present",
    "trust_or_skepticism_signal",
    "mentions_manual_fixing",
    "mentions_prompting_problem",
    "mentions_verification",
    "task_type",
    "prompt_style",
    "ai_role",
    "extra_context_needed",
    "verification_present",
    "outcome",
    "loop_flag",
    "loop_type",
    "manual_takeover",
    "artifact_git_available",
    "activity_pattern",
    "frontend_backend_split",
    "run_instructions_present",
    "likely_runnable",
    "self_report_found",
    "attribution_level",
    "evidence_quality",
    "attribution_basis",
    "caveat",
}

SEMICOLON_TRANSLATION_FIELDS = {
    "tools_mentioned",
    "models_mentioned",
    "benefits_mentioned",
    "problems_mentioned",
    "dominant_task_types",
    "dominant_prompt_styles",
    "anonymized_authors",
    "main_stack",
    "frontend_stack",
    "backend_stack",
    "database_stack",
    "major_technologies",
    "key_recurring_strengths",
    "key_recurring_weaknesses",
    "recurring_security_concerns",
    "recurring_testability_concerns",
}

COUNT_SUFFIX_RE = re.compile(r"^(?P<label>.+?) \((?P<count>\d+)(?P<suffix> [^)]+)?\)$")
AUTHOR_RE = re.compile(r"^author_(?P<index>\d+) \((?P<count>\d+) commits\)$")


def field_label(field: str, lang: str) -> str:
    if lang == "sk":
        return HEADER_TRANSLATIONS_SK.get(field, field)
    return field


def translate_label(label: str, lang: str) -> str:
    if lang != "sk":
        return label
    return VALUE_TRANSLATIONS_SK.get(label, label)


def _translate_counted_item(item: str, lang: str) -> str:
    cleaned = item.strip()
    if not cleaned or lang != "sk":
        return cleaned
    author_match = AUTHOR_RE.fullmatch(cleaned)
    if author_match:
        return f"autor_{author_match.group('index')} ({author_match.group('count')} commitov)"
    match = COUNT_SUFFIX_RE.fullmatch(cleaned)
    if not match:
        return translate_label(cleaned, lang)
    label = translate_label(match.group("label"), lang)
    suffix = match.group("suffix") or ""
    if suffix.strip() == "commits":
        suffix = " commitov"
    return f"{label} ({match.group('count')}{suffix})"


def _translate_semicolon_value(text: str, lang: str) -> str:
    if lang != "sk" or not text.strip():
        return text
    parts = [part.strip() for part in text.split(";")]
    return "; ".join(_translate_counted_item(part, lang) for part in parts if part)


def _localize_freeform_notes(text: str, lang: str) -> str:
    if lang != "sk":
        return text
    parts = [part.strip() for part in text.split(" | ")]
    localized: list[str] = []
    for part in parts:
        if part == "empty summary file":
            localized.append("prázdny súbor so sumárom")
        elif part.startswith("word_count="):
            localized.append(part.replace("word_count=", "počet_slov=", 1))
        elif part.startswith("problem_signals="):
            localized.append(
                "signály_problémov=" + _translate_semicolon_value(part.split("=", 1)[1], lang)
            )
        else:
            localized.append(part)
    return " | ".join(localized)


def _localize_episode_notes(text: str, lang: str) -> str:
    if lang != "sk":
        return text
    parts = [part.strip() for part in text.split(" | ")]
    localized: list[str] = []
    for part in parts:
        if part.startswith("merged_turns="):
            localized.append(part.replace("merged_turns=", "zlúčené_interakcie=", 1))
        elif part.startswith("response_present="):
            value = part.split("=", 1)[1]
            localized.append(f"odpoveď_prítomná={translate_label(value, lang)}")
        elif part.startswith("prompt_word_count="):
            localized.append(part.replace("prompt_word_count=", "počet_slov_promptov=", 1))
        elif part.startswith("response_word_count="):
            localized.append(part.replace("response_word_count=", "počet_slov_odpovedí=", 1))
        else:
            localized.append(part)
    return " | ".join(localized)


def _localize_evidence_notes(text: str, lang: str) -> str:
    if lang != "sk":
        return text
    items = [item.strip() for item in text.split(";")]
    localized: list[str] = []
    for item in items:
        if not item:
            continue
        if item == "docker-compose present":
            localized.append("prítomný docker-compose")
        elif item.startswith("package.json in "):
            localized.append("package.json v " + item[len("package.json in ") :])
        elif item.startswith("pom.xml in "):
            localized.append("pom.xml v " + item[len("pom.xml in ") :])
        elif item.startswith(".NET project in "):
            localized.append(".NET projekt v " + item[len(".NET project in ") :])
        elif item == "No README-derived instructions detected.":
            localized.append("nezistené pokyny na spustenie z README")
        else:
            localized.append(item)
    return "; ".join(localized)


def localize_value(field: str, value: object, lang: str) -> object:
    if value is None or lang == "en":
        return value
    if not isinstance(value, str):
        return value
    if not value:
        return value

    if field in DIRECT_TRANSLATION_FIELDS:
        return translate_label(value, lang)
    if field in SEMICOLON_TRANSLATION_FIELDS:
        return _translate_semicolon_value(value, lang)
    if field == "freeform_notes":
        return _localize_freeform_notes(value, lang)
    if field == "notes":
        return _localize_episode_notes(value, lang)
    if field == "evidence_notes":
        return _localize_evidence_notes(value, lang)
    if field == "anonymized_authors":
        return _translate_semicolon_value(value, lang)
    return value


def localize_rows(
    rows: Sequence[dict[str, object]],
    fieldnames: Sequence[str],
    lang: str,
) -> tuple[list[str], list[dict[str, object]]]:
    localized_fieldnames = [field_label(field, lang) for field in fieldnames]
    localized_rows: list[dict[str, object]] = []
    for row in rows:
        localized_row: dict[str, object] = {}
        for field in fieldnames:
            localized_row[field_label(field, lang)] = localize_value(field, row.get(field), lang)
        localized_rows.append(localized_row)
    return localized_fieldnames, localized_rows


def localize_counter_text(text: str, lang: str) -> str:
    if not text or lang == "en":
        return text
    return _translate_semicolon_value(text, lang)
