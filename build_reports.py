from __future__ import annotations

from collections import Counter, defaultdict

from .localization import localize_counter_text, localize_value
from .utils import average, counter_to_ranked_string, normalize_text, serialize_list


def index_by_student(rows: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    return {str(row["student_id"]): row for row in rows}


def group_by_student(rows: list[dict[str, object]]) -> dict[str, list[dict[str, object]]]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["student_id"])].append(row)
    return grouped


def reporting_quality_label(scores: list[int], lang: str = "en") -> str:
    mean_score = average([float(score) for score in scores if score is not None])
    if mean_score is None:
        return "no summaries available" if lang == "en" else "sumare nie su k dispozicii"
    if mean_score < 1.0:
        return (
            f"very weak (mean {mean_score:.2f}/3)"
            if lang == "en"
            else f"veľmi slabá (priemer {mean_score:.2f}/3)"
        )
    if mean_score < 2.0:
        return (
            f"mixed and often brief (mean {mean_score:.2f}/3)"
            if lang == "en"
            else f"zmiešaná a často stručná (priemer {mean_score:.2f}/3)"
        )
    if mean_score < 2.6:
        return (
            f"moderately informative (mean {mean_score:.2f}/3)"
            if lang == "en"
            else f"stredne informatívna (priemer {mean_score:.2f}/3)"
        )
    return (
        f"detailed and analytically useful (mean {mean_score:.2f}/3)"
        if lang == "en"
        else f"detailná a analyticky užitočná (priemer {mean_score:.2f}/3)"
    )


def extract_observed_tools(summary_rows: list[dict[str, object]], episode_rows: list[dict[str, object]]) -> set[str]:
    observed = set()
    for row in summary_rows:
        tools = str(row.get("tools_mentioned") or "")
        for item in tools.split(";"):
            cleaned = item.strip()
            if cleaned:
                observed.add(cleaned.lower())
    for row in episode_rows:
        source_file = str(row.get("source_file") or "").lower()
        if "copilot" in source_file:
            observed.add("github copilot")
        if "figma" in source_file:
            observed.add("figma")
    return observed


def self_report_consistency(
    self_report: dict[str, object] | None,
    summary_rows: list[dict[str, object]],
    profile: dict[str, object] | None,
    peer_row: dict[str, object] | None,
    lang: str = "en",
) -> str:
    if not self_report or self_report.get("self_report_found") != "yes":
        return (
            "Self-report row is missing, so consistency cannot be fully assessed."
            if lang == "en"
            else "Riadok self-report chýba, preto konzistenciu nie je možné plnohodnotne posúdiť."
        )

    observed_tools = extract_observed_tools(summary_rows, [])
    self_tools = normalize_text(str(self_report.get("used_tools_models") or "")).lower()
    tool_overlap = any(tool in self_tools for tool in observed_tools) if observed_tools else False
    solved_ratio = float(profile.get("proportion_solved_episodes") or 0.0) if profile else 0.0
    unresolved_ratio = float(profile.get("proportion_unresolved_episodes") or 0.0) if profile else 0.0
    peer_sentiment = float(peer_row.get("average_sentiment") or 0.0) if peer_row else 0.0

    if tool_overlap and solved_ratio >= 0.35 and peer_sentiment >= 0:
        return (
            "Self-report is broadly consistent with observed tool use and the external project evaluation."
            if lang == "en"
            else "Self-report je vo všeobecnosti konzistentný s pozorovaným použitím nástrojov aj s externým hodnotením projektu."
        )
    if tool_overlap or peer_sentiment >= 0:
        return (
            "Self-report is only partially aligned: some declared tools or strengths are visible, but the process evidence is thinner or more uneven."
            if lang == "en"
            else "Self-report je iba čiastočne zladený: niektoré deklarované nástroje alebo silné stránky sú viditeľné, ale procesné dôkazy sú tenšie alebo nerovnomernejšie."
        )
    if unresolved_ratio >= 0.3:
        return (
            "Self-report appears more optimistic than the communication evidence, which contains repeated unresolved or looping episodes."
            if lang == "en"
            else "Self-report pôsobí optimistickejšie než komunikačné logy, v ktorých sa opakujú nevyriešené alebo cyklické epizódy."
        )
    return (
        "Consistency is mixed and should be interpreted cautiously."
        if lang == "en"
        else "Konzistencia je zmiešaná a treba ju interpretovať opatrne."
    )


def peer_alignment_text(peer_row: dict[str, object] | None, lang: str = "en") -> str:
    if not peer_row or int(peer_row.get("number_of_peer_reviews") or 0) == 0:
        return (
            "No peer evaluations were matched to this student."
            if lang == "en"
            else "K tomuto študentovi sa nepodarilo priradiť žiadne peer hodnotenie."
        )
    strengths = localize_value("key_recurring_strengths", peer_row.get("key_recurring_strengths") or "none", lang)
    weaknesses = localize_value("key_recurring_weaknesses", peer_row.get("key_recurring_weaknesses") or "none", lang)
    return (
        f"Peer feedback highlights {strengths}; the main recurring weaknesses are {weaknesses}."
        if lang == "en"
        else f"Peer feedback zdôrazňuje {strengths}; hlavné opakujúce sa slabiny sú {weaknesses}."
    )


def build_student_case_profiles(
    summary_rows: list[dict[str, object]],
    episode_rows: list[dict[str, object]],
    communication_profiles: list[dict[str, object]],
    project_stack_rows: list[dict[str, object]],
    self_report_rows: list[dict[str, object]],
    peer_eval_rows: list[dict[str, object]],
    student_ids: tuple[str, ...],
    lang: str = "en",
) -> str:
    summary_by_student = group_by_student(summary_rows)
    profile_by_student = index_by_student(communication_profiles)
    stack_by_student = index_by_student(project_stack_rows)
    self_by_student = index_by_student(self_report_rows)
    peer_by_student = index_by_student(peer_eval_rows)

    title = "# Student Case Profiles" if lang == "en" else "# Profil prípadov študentov"
    lines = [title, ""]
    for student_id in student_ids:
        student_summaries = summary_by_student.get(student_id, [])
        profile = profile_by_student.get(student_id, {})
        stack = stack_by_student.get(student_id, {})
        self_report = self_by_student.get(student_id, {})
        peer_row = peer_by_student.get(student_id, {})

        quality_scores = [
            int(row["summary_quality_score"])
            for row in student_summaries
            if row.get("summary_quality_score") is not None
        ]
        loop_count = int(profile.get("number_of_loop_episodes") or 0)
        verification_count = int(profile.get("number_of_episodes_with_explicit_verification") or 0)
        description_fallback = (
            "Academic-information-system style project; README description was limited."
            if lang == "en"
            else "Projekt v štýle akademického informačného systému; opis v README bol obmedzený."
        )
        lines.extend(
            [
                f"## {student_id}",
                (
                    f"- Short project description: {stack.get('project_description') or description_fallback}"
                    if lang == "en"
                    else f"- Krátky opis projektu: {stack.get('project_description') or description_fallback}"
                ),
                (
                    f"- Stack: {localize_value('main_stack', stack.get('main_stack') or 'unknown', lang)}"
                    if lang == "en"
                    else f"- Stack: {localize_value('main_stack', stack.get('main_stack') or 'unknown', lang)}"
                ),
                (
                    f"- Weekly reporting quality: {reporting_quality_label(quality_scores, lang)}; summaries available for {len(student_summaries)} week(s)."
                    if lang == "en"
                    else f"- Kvalita týždenného reportovania: {reporting_quality_label(quality_scores, lang)}; dostupné sumáre pre {len(student_summaries)} týždeň(ov)."
                ),
                (
                    f"- Communication style: dominant task types = {localize_value('dominant_task_types', profile.get('dominant_task_types') or 'none', lang)}, dominant prompt styles = {localize_value('dominant_prompt_styles', profile.get('dominant_prompt_styles') or 'none', lang)}, total episodes = {profile.get('total_episodes') or 0}."
                    if lang == "en"
                    else f"- Štýl komunikácie: dominantné typy úloh = {localize_value('dominant_task_types', profile.get('dominant_task_types') or 'none', lang)}, dominantné štýly promptov = {localize_value('dominant_prompt_styles', profile.get('dominant_prompt_styles') or 'none', lang)}, celkový počet epizód = {profile.get('total_episodes') or 0}."
                ),
                (
                    f"- AI usage style: explanation share = {profile.get('proportion_explanation_use') or 0}, code-generation share = {profile.get('proportion_code_generation_use') or 0}, solved episode share = {profile.get('proportion_solved_episodes') or 0}."
                    if lang == "en"
                    else f"- Štýl využitia AI: podiel vysvetľovania = {profile.get('proportion_explanation_use') or 0}, podiel generovania kódu = {profile.get('proportion_code_generation_use') or 0}, podiel vyriešených epizód = {profile.get('proportion_solved_episodes') or 0}."
                ),
                (
                    f"- Loops and debugging dependence: {loop_count} loop episode(s); unresolved share = {profile.get('proportion_unresolved_episodes') or 0}."
                    if lang == "en"
                    else f"- Cykly a závislosť na debugovaní: {loop_count} cyklických epizód; podiel nevyriešených epizód = {profile.get('proportion_unresolved_episodes') or 0}."
                ),
                (
                    f"- Verification evidence: {verification_count} episode(s) with explicit verification; run instructions in artifacts = {localize_value('run_instructions_present', stack.get('run_instructions_present') or 'unknown', lang)}."
                    if lang == "en"
                    else f"- Dôkazy verifikácie: {verification_count} epizód s explicitnou verifikáciou; pokyny na spustenie v artifaktoch = {localize_value('run_instructions_present', stack.get('run_instructions_present') or 'unknown', lang)}."
                ),
                (
                    f"- Self-report vs observed behavior: {self_report_consistency(self_report, student_summaries, profile, peer_row, lang)}"
                    if lang == "en"
                    else f"- Self-report vs. pozorované správanie: {self_report_consistency(self_report, student_summaries, profile, peer_row, lang)}"
                ),
                (
                    f"- Peer feedback alignment: {peer_alignment_text(peer_row, lang)}"
                    if lang == "en"
                    else f"- Súlad s peer feedbackom: {peer_alignment_text(peer_row, lang)}"
                ),
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def build_cross_case_report(
    summary_rows: list[dict[str, object]],
    episode_rows: list[dict[str, object]],
    communication_profiles: list[dict[str, object]],
    project_stack_rows: list[dict[str, object]],
    self_report_rows: list[dict[str, object]],
    peer_eval_rows: list[dict[str, object]],
    student_ids: tuple[str, ...],
    lang: str = "en",
) -> str:
    task_counter = Counter(str(row["task_type"]) for row in episode_rows)
    style_counter = Counter(str(row["prompt_style"]) for row in episode_rows)
    loop_counter = Counter(str(row["loop_type"]) for row in episode_rows if row.get("loop_flag") == "yes")
    outcome_counter = Counter(str(row["outcome"]) for row in episode_rows)
    verification_counter = Counter(
        str(row["verification_present"]) for row in episode_rows if row.get("verification_present") != "none"
    )

    summary_by_student = group_by_student(summary_rows)
    self_by_student = index_by_student(self_report_rows)
    peer_by_student = index_by_student(peer_eval_rows)
    stack_by_student = index_by_student(project_stack_rows)

    if lang == "en":
        lines = [
            "# Cross-Case Report",
            "",
            "## Scope",
            f"- Cases included: full discovered anonymized cohort ({len(student_ids)} students).",
            "- The synthesis is based on heuristically segmented communication episodes, weekly summaries, repository artifacts, self-report CSV data, and peer evaluation CSV data.",
            "",
            "## Common Patterns",
            f"- Common prompting styles: {localize_counter_text(counter_to_ranked_string(style_counter, limit=5) or 'none detected', lang)}.",
            f"- Common task types delegated to AI: {localize_counter_text(counter_to_ranked_string(task_counter, limit=6) or 'none detected', lang)}.",
            f"- Observed loop patterns: {localize_counter_text(counter_to_ranked_string(loop_counter, limit=4) or 'few explicit loops captured', lang)}.",
            f"- Verification modes that appeared most often: {localize_counter_text(counter_to_ranked_string(verification_counter, limit=4) or 'explicit verification was often absent', lang)}.",
            f"- Outcome mix across episodes: {localize_counter_text(counter_to_ranked_string(outcome_counter, limit=5), lang)}.",
            "",
            "## Differences Between Students",
        ]
    else:
        lines = [
            "# Medziprípadová správa",
            "",
            "## Rozsah",
            f"- Zahrnuté prípady: celá objavená anonymizovaná kohorta ({len(student_ids)} študentov).",
            "- Syntetická správa vychádza z heuristicky segmentovaných komunikačných epizód, týždenných sumárov, repozitárových artifaktov, self-report CSV dát a peer evaluation CSV dát.",
            "",
            "## Spoločné vzorce",
            f"- Bežné štýly promptovania: {localize_counter_text(counter_to_ranked_string(style_counter, limit=5) or 'žiadne', lang)}.",
            f"- Bežné typy úloh delegovaných na AI: {localize_counter_text(counter_to_ranked_string(task_counter, limit=6) or 'žiadne', lang)}.",
            f"- Pozorované vzorce cyklov: {localize_counter_text(counter_to_ranked_string(loop_counter, limit=4) or 'málo explicitných cyklov', lang)}.",
            f"- Najčastejšie formy verifikácie: {localize_counter_text(counter_to_ranked_string(verification_counter, limit=4) or 'explicitná verifikácia často chýbala', lang)}.",
            f"- Zmes výsledkov naprieč epizódami: {localize_counter_text(counter_to_ranked_string(outcome_counter, limit=5), lang)}.",
            "",
            "## Rozdiely medzi študentmi",
        ]

    for student_id in student_ids:
        summaries = summary_by_student.get(student_id, [])
        quality_scores = [int(row["summary_quality_score"]) for row in summaries if row.get("summary_quality_score") is not None]
        mean_quality = average([float(score) for score in quality_scores]) or 0.0
        peer_sentiment = float(peer_by_student.get(student_id, {}).get("average_sentiment") or 0.0)
        stack = stack_by_student.get(student_id, {})
        lines.append(
            (
                f"- {student_id}: summary quality mean = {mean_quality:.2f}/3, stack = {localize_value('main_stack', stack.get('main_stack') or 'unknown', lang)}, peer sentiment = {peer_sentiment:.3f}."
                if lang == "en"
                else f"- {student_id}: priemer kvality sumárov = {mean_quality:.2f}/3, stack = {localize_value('main_stack', stack.get('main_stack') or 'unknown', lang)}, peer sentiment = {peer_sentiment:.3f}."
            )
        )

    lines.extend(["", "## Triangulation Notes" if lang == "en" else "## Poznámky k triangulácii"])

    missing_self = [
        student_id for student_id in student_ids if self_by_student.get(student_id, {}).get("self_report_found") != "yes"
    ]
    if missing_self:
        lines.append(
            (
                f"- Missing self-report data affects these cases: {serialize_list(missing_self)}."
                if lang == "en"
                else f"- Chýbajúce self-report dáta ovplyvňujú tieto prípady: {serialize_list(missing_self)}."
            )
        )
    if lang == "en":
        lines.extend(
            [
                "- Weekly summaries are clearly uneven in detail, so summaries were treated as reflective accounts rather than direct evidence of actual AI use.",
                "- Communication logs often show more iteration, prompt repair, and context supply than the weekly summaries explicitly acknowledge.",
                "- Repository artifacts are more stable for stack and runnable-structure inference than for claiming exact causal links between AI prompts and final implementation choices.",
                "- Git code churn can be summarized by commit week, but prompt-level line attribution is only an estimate unless a commit explicitly references a prompt or task.",
                "- Peer reviews offer an external quality lens, but they still reflect short testing sessions rather than full code audits.",
                "",
                "## Generalization Limits",
                "- The expanded cohort supports broader descriptive analysis, but heuristic labels still need validation before strong causal claims.",
                "- Episode boundaries, AI roles, and outcome labels are heuristic; ambiguous cases were left as partial, unclear, or null rather than force-classified.",
                "- Missing or weak summaries, differing repository histories, and heterogeneous project stacks limit direct student-to-student comparability.",
            ]
        )
    else:
        lines.extend(
            [
                "- Týždenné sumáre sú zreteľne nerovnomerné v detailnosti, preto boli brané ako reflexívne výpovede a nie ako priamy dôkaz skutočného využitia AI.",
                "- Komunikačné logy často ukazujú viac iterácií, opráv promptov a dopĺňania kontextu, než explicitne priznávajú týždenné sumáre.",
                "- Repozitárové artifakty sú stabilnejšie pre inferenciu stacku a spustiteľnosti než pre silné tvrdenia o presnom kauzálnom vzťahu medzi promptami a finálnou implementáciou.",
                "- Git code churn vieme zhrnúť podľa commit týždňa, ale priradenie riadkov ku konkrétnemu promptu je bez explicitného odkazu v commite iba odhad.",
                "- Peer reviews ponúkajú externú perspektívu na kvalitu, ale stále ide o výstupy z krátkeho testovania, nie o plnohodnotné code review alebo audit.",
                "",
                "## Limity zovšeobecnenia",
                "- Rozšírená kohorta umožňuje širšiu deskriptívnu analýzu, ale heuristické labely treba pred silnými kauzálnymi závermi validovať.",
                "- Hranice epizód, roly AI a označenia výsledkov sú heuristické; nejednoznačné prípady zostali ako čiastočné, nejasné alebo null namiesto násilnej klasifikácie.",
                "- Chýbajúce alebo slabé sumáre, odlišná repozitárová história a heterogénne technologické stacky obmedzujú priamu porovnateľnosť medzi študentmi.",
            ]
        )

    return "\n".join(lines).strip() + "\n"


def build_readme_analysis(
    summary_rows: list[dict[str, object]],
    repo_metric_rows: list[dict[str, object]],
    self_report_rows: list[dict[str, object]],
    student_ids: tuple[str, ...],
    lang: str = "en",
) -> str:
    missing_self = [row["student_id"] for row in self_report_rows if row.get("self_report_found") != "yes"]
    no_git_history = [
        row["student_id"]
        for row in repo_metric_rows
        if row.get("activity_pattern") in {"no-git", "no-history"}
        or row.get("artifact_git_available") == "no"
    ]
    empty_summaries = [row["student_id"] for row in summary_rows if int(row.get("summary_quality_score") or 0) == 0]

    if lang == "en":
        lines = [
            "# README_ANALYSIS",
            "",
            "## Scope",
            f"- This pipeline analyzes the full discovered anonymized cohort: {len(student_ids)} student folders.",
            "- Student folders are included when their directory name matches the anonymized five-letter ID format.",
            "- The analysis code is rooted in `analysis/`; source data are expected one directory above it.",
            "- Bilingual exports are written to `analysis/outputs/en/` and `analysis/outputs/sk/`.",
            "",
            "## Inputs",
            "- `anonymized_repos/<student_id>/artifacts/` for repository and project structure evidence.",
            "- `anonymized_repos/<student_id>/genai/` for weekly summaries, communication logs, and supplementary weekly files.",
            "- `GenAI SE Data Anonymized.csv` for self-report/questionnaire data.",
            "- `GenAI in SE Data Testing.csv` for peer evaluation data.",
            "",
            "## ID Mapping",
            "- Student identifiers are matched case-insensitively using anonymized IDs only.",
            "- Self-report matching uses the `Meno` column.",
            "- Peer evaluation matching uses the evaluator and evaluated-project identifier columns.",
            "- Emails and other personal columns are intentionally ignored in outputs.",
            "",
            "## Assumptions",
            "- Weekly folders are normalized from `genai/<week>/` to integer weeks 1-12 when the folder name matches `01`-`12`.",
            "- Summary and communication files are detected by filename hints and, for renamed text files, by lightweight content hints.",
            "- Other text files inside `genai/<week>/` are treated as supplementary weekly evidence unless they are clearly images.",
            "- Low-level `.git` internals and OS junk such as `.DS_Store` are excluded from the manifest because they are not analytically meaningful source data.",
            "- Episode segmentation, prompt-style coding, loop detection, and triangulation labels are heuristic and intentionally conservative.",
            "- Git LoC/churn is attributed reliably to commit weeks; prompt-level attribution is exported only as a week-based estimate.",
            "- Raw prompt excerpts are not exported; communication outputs contain analytic labels and compact metadata only.",
            "",
            "## Missing Data And Irregularities",
            f"- Missing self-report matches: {serialize_list(missing_self) or 'none'}.",
            f"- Repositories without usable git commit history: {serialize_list(no_git_history) or 'none'}.",
            f"- Cases with at least one very weak or empty summary file: {serialize_list(empty_summaries) or 'none'}.",
            "- Some weeks contain multiple communication files, supplementary notes, review files, images, or design artifacts instead of a single uniform export.",
            "",
            "## Limitations",
            "- The pipeline does not treat raw chat length or message count as a proxy for learning or productivity.",
            "- Outputs prioritize transparency and null values over forced interpretation when the source evidence is weak or ambiguous.",
            "- Repository artifact analysis can suggest development patterns, but it cannot prove that a specific final code segment originated from a specific AI interaction.",
            "- Prompt-to-LoC links should be interpreted as temporal proximity estimates, not causal proof.",
            "- Peer evaluation summaries are external impressions from short testing sessions and should be triangulated with process and artifact evidence.",
            "",
            "## How To Rerun",
            "```bash",
            "python3 -m analysis.run_pipeline",
            "```",
            "- Generated outputs are written to `analysis/outputs/en/` and `analysis/outputs/sk/`.",
        ]
    else:
        lines = [
            "# README_ANALYSIS",
            "",
            "## Rozsah",
            f"- Tento pipeline analyzuje celú objavenú anonymizovanú kohortu: {len(student_ids)} študentských priečinkov.",
            "- Študentské priečinky sú zahrnuté vtedy, keď názov priečinka zodpovedá anonymizovanému päťpísmenovému ID.",
            "- Analyticky kod ma koren v `analysis/`; zdrojove data sa ocakavaju o jeden priecinok vyssie.",
            "- Dvojjazycne exporty sa zapisuju do `analysis/outputs/en/` a `analysis/outputs/sk/`.",
            "",
            "## Vstupy",
            "- `anonymized_repos/<student_id>/artifacts/` ako dokaz o repozitari a strukture projektu.",
            "- `anonymized_repos/<student_id>/genai/` pre tyzdenne sumare, komunikacne logy a doplnkove tyzdenne subory.",
            "- `GenAI SE Data Anonymized.csv` pre self-report/dotaznikove data.",
            "- `GenAI in SE Data Testing.csv` pre peer evaluation data.",
            "",
            "## Mapovanie ID",
            "- Identifikatory studentov sa sparuju case-insensitive a pouzivaju sa iba anonymizovane ID.",
            "- Pre self-report sa pouziva stlpec `Meno`.",
            "- Pre peer evaluation sa pouzivaju stlpce s ID hodnotitela a hodnoteneho projektu.",
            "- Emailove a ine osobne stlpce sa vo vystupoch vedome ignoruju.",
            "",
            "## Predpoklady",
            "- Tyzdenne priecinky sa normalizuju z `genai/<week>/` na integer tyzdne 1-12, ak nazov priecinka zodpoveda `01`-`12`.",
            "- Summary a communication subory sa rozpoznavaju podla nazvovych hintov a pri premenovanych textovych suboroch aj podla jednoduchych obsahovych hintov.",
            "- Ostatne textove subory v `genai/<week>/` sa beru ako doplnkove tyzdenne dokazy, pokial nejde zjavne o obrazky.",
            "- Nizkourovnove `.git` internals a OS bordel ako `.DS_Store` su z manifestu vylucene, lebo nejde o analyticky zmysluplne zdrojove data.",
            "- Segmentacia epizod, kodovanie stylu promptov, detekcia loopov a triangulacne labely su heuristicke a zamerne konzervativne.",
            "- Git LoC/churn sa spolahlivo priraduje ku commit tyzdnom; priradenie ku promptom sa exportuje iba ako tyzdenny odhad.",
            "- Raw ukazky promptov sa neexportuju; komunikacne vystupy obsahuju len analyticke labely a kompaktne metadata.",
            "",
            "## Chybajuce data a nepravidelnosti",
            f"- Chybajuce zhody v self-report CSV: {serialize_list(missing_self) or 'ziadne'}.",
            f"- Repozitare bez pouzitelnej git historie: {serialize_list(no_git_history) or 'ziadne'}.",
            f"- Pripady s aspon jednym velmi slabym alebo prazdnym sumarom: {serialize_list(empty_summaries) or 'ziadne'}.",
            "- Niektore tyzdne obsahuju viac komunikacnych suborov, doplnkove poznamky, review subory, obrazky alebo dizajnove artefakty namiesto jedneho uniformneho exportu.",
            "",
            "## Limity",
            "- Pipeline nepouziva surovu dlzku chatu ani pocet sprav ako proxy pre ucenie alebo produktivitu.",
            "- Vystupy preferuju transparentnost a null hodnoty pred nasilnou interpretaciou tam, kde su dokazy slabe alebo nejednoznacne.",
            "- Analyza repozitarovych artifaktov vie naznacit vyvojove vzorce, ale nevie dokazat, ze konkretny finalny kus kodu vznikol z konkretnej AI interakcie.",
            "- Prepojenie promptov a LoC treba citat ako odhad temporalnej blizkosti, nie kauzalny dokaz.",
            "- Peer evaluation sumare su externe dojmy z kratkeho testovania a maju byt triangulovane s procesnymi a artifaktovymi dokazmi.",
            "",
            "## Ako pipeline spustit znovu",
            "```bash",
            "python3 -m analysis.run_pipeline",
            "```",
            "- Vygenerovane vystupy sa zapisuju do `analysis/outputs/en/` a `analysis/outputs/sk/`.",
        ]
    return "\n".join(lines).strip() + "\n"
