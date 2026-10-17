from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from .paths import OUTPUT_ROOT
from typing import Iterable, Sequence

from PIL import ImageDraw

from .generate_technical_charts import (
    AMBER,
    AXIS,
    BLUE,
    CYAN,
    FAIL_COLOR,
    GREEN,
    GRID,
    MUTED,
    NOT_RUN_COLOR,
    PURPLE,
    RED,
    SLATE,
    SUBTLE,
    SUCCESS_COLOR,
    TEXT,
    WHITE,
    Fonts,
    add_panel,
    draw_horizontal_bars,
    draw_legend,
    fmt_number,
    label,
    make_canvas,
    nice_ticks,
    save_chart,
    text_height,
    text_width,
)


ECOSYSTEM_LABELS = {
    "node": "Node.js",
    "python": "Python",
    "java-maven": "Java / Maven",
    "dotnet": ".NET",
    "docker-compose": "Docker Compose",
    "unknown": "Neznáme",
}

RUNTIME_STATUS_LABELS = {
    "failed": "Runtime zlyhal",
    "launch_process_missing": "Chýba launch proces",
    "process_alive_http_unreachable": "Proces beží, HTTP nedostupné",
    "http_reachable": "HTTP dostupné",
    "not_run": "Runtime nespustený",
}

DIAGNOSTIC_LABELS = {
    "runtime_http_reachable": "HTTP dostupné",
    "missing_default_launch_process": "Chýba predvolený launch proces",
    "graceful_exit_without_server": "Proces skončil úspešne bez servera",
    "probe_port_mismatch": "Sonda minula reálny port",
    "database_or_persistence_startup_error": "Databáza / perzistencia pri štarte",
    "missing_environment_or_secret": "Chýbajúca konfigurácia alebo secret",
    "module_import_error": "Chýbajúci modul / import",
    "javascript_runtime_error": "JavaScript runtime chyba",
    "runtime_exception": "Runtime výnimka",
    "process_alive_http_unknown": "Proces beží, HTTP príčina nejasná",
    "container_exited_without_logs": "Kontajner skončil bez logov",
    "runtime_not_attempted": "Runtime nebol skúšaný",
    "other": "Iné / nerozpoznané",
}

DIAGNOSTIC_COLORS = {
    "runtime_exception": RED,
    "database_or_persistence_startup_error": RED,
    "missing_environment_or_secret": (190, 24, 93),
    "module_import_error": (185, 28, 28),
    "javascript_runtime_error": (220, 38, 38),
    "container_exited_without_logs": (245, 158, 11),
    "graceful_exit_without_server": (245, 158, 11),
    "missing_default_launch_process": (180, 83, 9),
    "probe_port_mismatch": CYAN,
    "process_alive_http_unknown": BLUE,
    "runtime_not_attempted": NOT_RUN_COLOR,
    "runtime_http_reachable": GREEN,
    "other": SLATE,
}

COMMON_PROBED_PORTS = {80, 3000, 5000, 8000, 8080}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Diagnose runtime outcomes from tool-assisted validation outputs.")
    parser.add_argument(
        "--input-dir",
        default=OUTPUT_ROOT / "tool_assisted_full_cohort_merged",
        help="Directory containing raw/tool_validation_*.csv.",
    )
    parser.add_argument(
        "--output-dir",
        default="",
        help="Directory for diagnostics. Defaults to <input-dir>/runtime_diagnostics.",
    )
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=1000)
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: Sequence[dict[str, object]], fields: Sequence[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def combined_step_text(steps: Sequence[dict[str, str]]) -> str:
    return "\n".join(f"{row.get('stdout_tail', '')}\n{row.get('stderr_tail', '')}" for row in steps)


def runtime_logs(steps: Sequence[dict[str, str]]) -> str:
    return "\n".join(
        f"{row.get('stdout_tail', '')}\n{row.get('stderr_tail', '')}"
        for row in steps
        if row.get("step") == "runtime_logs"
    ).strip()


def runtime_state(steps: Sequence[dict[str, str]]) -> dict[str, object]:
    for row in steps:
        if row.get("step") != "runtime_state":
            continue
        text = row.get("stdout_tail", "").strip()
        if not text:
            continue
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {}
    return {}


def extract_ports(text: str) -> list[int]:
    patterns = [
        r"port\s+([0-9]{2,5})",
        r"localhost:([0-9]{2,5})",
        r"0\.0\.0\.0:([0-9]{2,5})",
        r"127\.0\.0\.1:([0-9]{2,5})",
        r"http://[^:\s]+:([0-9]{2,5})",
        r"listening on\s+([0-9]{2,5})",
    ]
    ports: list[int] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            port = int(match.group(1))
            if 1 <= port <= 65535 and port not in ports:
                ports.append(port)
    return ports


def evidence_snippet(text: str, patterns: Iterable[str], fallback: str = "") -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for pattern in patterns:
        rx = re.compile(pattern, flags=re.IGNORECASE)
        for line in lines:
            if rx.search(line):
                return line[:280]
    return fallback[:280]


def has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE) is not None


def diagnose(unit: dict[str, str], steps: Sequence[dict[str, str]]) -> dict[str, object]:
    status = unit.get("runtime_status", "")
    ecosystem = unit.get("ecosystem", "")
    all_text = combined_step_text(steps)
    logs = runtime_logs(steps)
    state = runtime_state(steps)
    exit_code = state.get("ExitCode", "")
    ports = extract_ports(logs or all_text)
    evidence = ""

    if status == "http_reachable":
        category = "runtime_http_reachable"
        evidence = f"HTTP status {unit.get('http_status') or 'n/a'} na porte {unit.get('target_port') or 'n/a'}."
    elif status == "launch_process_missing":
        category = "missing_default_launch_process"
        evidence = "Obraz vznikol, ale buildpack neurčil predvolený spustiteľný proces."
    elif status == "process_alive_http_unreachable":
        unusual_ports = [port for port in ports if port not in COMMON_PROBED_PORTS]
        if unusual_ports:
            category = "probe_port_mismatch"
            evidence = f"Log naznačuje port {unusual_ports[0]}, ktorý nebol medzi bežnými sondovanými portmi."
        else:
            category = "process_alive_http_unknown"
            evidence = evidence_snippet(
                logs or all_text,
                [r"started", r"listening", r"server", r"port", r"tomcat", r"vite", r"next"],
                "Proces zostal bežať, ale HTTP sonda nenašla odpoveď.",
            )
    elif status == "failed":
        if str(exit_code) == "0" and not logs:
            category = "graceful_exit_without_server"
            evidence = "Kontajner skončil s exit code 0 bez runtime logov; pravdepodobne nebežal dlho bežiaci HTTP server."
        elif has(r"(SQLite|Sqlite|sqlite|EnsureCreated|RelationalDatabaseCreator|database is locked)", all_text):
            category = "database_or_persistence_startup_error"
            evidence = evidence_snippet(all_text, [r"SQLite|Sqlite|sqlite", r"EnsureCreated", r"RelationalDatabaseCreator"])
        elif has(r"(ECONNREFUSED|connection refused|Npgsql|Postgres|PostgreSQL|MySQL|MongoDB|Redis|Prisma|database)", all_text):
            category = "database_or_persistence_startup_error"
            evidence = evidence_snippet(all_text, [r"ECONNREFUSED|connection refused", r"Npgsql|Postgres|PostgreSQL", r"Prisma", r"database"])
        elif has(r"(\.env|environment variable|env var|process\.env|not configured|configuration|secret|JWT|API[_-]?KEY|SUPABASE|DATABASE_URL|ConnectionStrings)", all_text):
            category = "missing_environment_or_secret"
            evidence = evidence_snippet(all_text, [r"\.env|environment variable|process\.env", r"secret|JWT|API[_-]?KEY", r"SUPABASE|DATABASE_URL|ConnectionStrings"])
        elif has(r"(ModuleNotFoundError|ImportError|Cannot find module|ERR_MODULE_NOT_FOUND)", all_text):
            category = "module_import_error"
            evidence = evidence_snippet(all_text, [r"ModuleNotFoundError|ImportError", r"Cannot find module|ERR_MODULE_NOT_FOUND"])
        elif ecosystem == "node" and has(r"(npm ERR|node:internal|vite|next|react-scripts|TypeError|ReferenceError|SyntaxError)", all_text):
            category = "javascript_runtime_error"
            evidence = evidence_snippet(all_text, [r"npm ERR", r"node:internal", r"TypeError|ReferenceError|SyntaxError", r"vite|next|react-scripts"])
        elif has(r"(Traceback|Exception|Unhandled|Error:|System\.)", all_text):
            category = "runtime_exception"
            evidence = evidence_snippet(all_text, [r"Traceback", r"Exception|Unhandled", r"Error:", r"System\."])
        elif not logs:
            category = "container_exited_without_logs"
            evidence = f"Kontajner skončil s exit code {exit_code or 'n/a'} bez zachytených runtime logov."
        else:
            category = "other"
            evidence = evidence_snippet(all_text, [r"error", r"failed", r"exit", r"warn"], logs[:280])
    else:
        category = "runtime_not_attempted"
        evidence = "Runtime krok nebol vykonaný, pretože build neprešiel alebo jednotka nebola podporovaná."

    return {
        "student_id": unit.get("student_id", ""),
        "unit_id": unit.get("unit_id", ""),
        "project_root": unit.get("project_root", ""),
        "ecosystem": ecosystem,
        "build_status": unit.get("build_status", ""),
        "runtime_status": status,
        "diagnostic_category": category,
        "diagnostic_label": DIAGNOSTIC_LABELS.get(category, category),
        "exit_code": exit_code,
        "detected_ports": ";".join(str(port) for port in ports),
        "evidence": evidence,
    }


def draw_stacked_by_ecosystem(
    rows: Sequence[tuple[str, Counter[str]]],
    categories: Sequence[str],
    output: Path,
    *,
    width: int,
    height: int,
) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    top = 28
    add_panel(draw, (46, top, width - 46, height - 84))
    legend = [(DIAGNOSTIC_LABELS.get(cat, cat), DIAGNOSTIC_COLORS.get(cat, SLATE)) for cat in categories]
    legend_y = draw_legend(draw, fonts, legend, 88, top + 24, width - 176)
    chart_left = 430
    chart_right = width - 130
    chart_top = legend_y + 28
    chart_bottom = height - 165
    max_total = max((sum(counter.values()) for _, counter in rows), default=1) or 1
    ticks = nice_ticks(max_total)
    axis_max = max(ticks)
    for tick in ticks:
        x = chart_left + int(tick / axis_max * (chart_right - chart_left))
        draw.line((x, chart_top - 8, x, chart_bottom), fill=GRID, width=1)
        text = fmt_number(tick)
        draw.text((x - text_width(draw, text, fonts.tick) // 2, chart_bottom + 12), text, font=fonts.tick, fill=SUBTLE)
    draw.line((chart_left, chart_bottom, chart_right, chart_bottom), fill=AXIS, width=1)
    x_label = "Počet úspešne zostavených obrazov"
    draw.text(
        ((chart_left + chart_right - text_width(draw, x_label, fonts.axis)) // 2, chart_bottom + 44),
        x_label,
        font=fonts.axis,
        fill=MUTED,
    )
    available = chart_bottom - chart_top
    gap = 20
    bar_h = max(38, min(68, (available - gap * (len(rows) - 1)) // max(1, len(rows))))
    y = chart_top + max(0, (available - (bar_h * len(rows) + gap * (len(rows) - 1))) // 2)
    for row_label, counter in rows:
        draw.text((86, y + bar_h // 2 - 13), row_label, font=fonts.body_bold, fill=TEXT)
        x = chart_left
        total = sum(counter.values())
        for category in categories:
            value = counter.get(category, 0)
            segment_w = int(value / axis_max * (chart_right - chart_left))
            if value:
                draw.rectangle((x, y, x + max(2, segment_w), y + bar_h), fill=DIAGNOSTIC_COLORS.get(category, SLATE))
                if segment_w >= 26:
                    text = str(value)
                    draw.text(
                        (x + segment_w // 2 - text_width(draw, text, fonts.small_bold) // 2, y + bar_h // 2 - 10),
                        text,
                        font=fonts.small_bold,
                        fill=WHITE,
                    )
            x += segment_w
        draw.rounded_rectangle((chart_left, y, chart_right, y + bar_h), radius=8, outline=GRID, width=1)
        draw.text((chart_right + 18, y + bar_h // 2 - 10), str(total), font=fonts.small, fill=SUBTLE)
        y += bar_h + gap
    save_chart(image, output)


def write_readme(output_dir: Path, diagnostics: Sequence[dict[str, object]], command: str) -> None:
    total_success_images = sum(1 for row in diagnostics if row["build_status"] == "success")
    counter = Counter(str(row["diagnostic_category"]) for row in diagnostics if row["build_status"] == "success")
    python_rows = [
        row
        for row in diagnostics
        if row["ecosystem"] == "python" and row["build_status"] == "success"
    ]
    python_counter = Counter(str(row["diagnostic_category"]) for row in python_rows)
    lines = [
        "# Runtime diagnostika tool-assisted analýzy",
        "",
        "Tento priečinok dopĺňa pôvodnú runtime klasifikáciu o hrubú diagnostiku príčin. Nejde o manuálne potvrdené root-cause zistenia; kategórie vznikajú z exit kódu, Docker inspect stavu, HTTP sondy a zachytených tail logov.",
        "",
        "Stručne: pôvodný graf vedel povedať, či bol obraz HTTP dostupný, či proces bežal alebo či runtime zlyhal. Táto nadstavba ide o krok ďalej a snaží sa vysvetliť, čo sa za daným stavom pravdepodobne skrýva.",
        "",
        "## Kľúčové zistenia",
        "",
        f"- Diagnostika sa vzťahuje na {total_success_images} úspešne zostavených obrazov.",
        f"- Python: {len(python_rows)} úspešne zostavených obrazov; {python_counter.get('graceful_exit_without_server', 0)} skončilo s exit code 0 bez runtime logov.",
        "- To znamená, že Python problém v tejto vzorke nevyzerá primárne ako klasický crash s tracebackom, ale ako nesplnenie očakávania, že kontajner bude dlho bežiaca HTTP služba.",
        "- Chýbajúci launch proces je samostatná kategória: obraz vznikol, ale buildpack neurčil predvolený proces. Je to dobrý kandidát na ďalšiu analýzu run instructions a frontend/backend charakteru jednotiek.",
        "- Pri stave `process_alive_http_unreachable` sa oplatí sledovať porty v logoch. Ak aplikácia vypíše napríklad neštandardný port, môže ísť skôr o limit sondy než o pád aplikácie.",
        "",
        "## Čo znamenajú runtime stavy",
        "",
        "### HTTP dostupné",
        "",
        "`HTTP dostupné` znamená, že kontajner zostal bežať a HTTP sonda dostala odpoveď zo služby. Nemusí ísť iba o stav `200 OK`; aj `401`, `403`, `404` alebo `500` dokazujú, že na danom porte odpovedá HTTP server.",
        "",
        "Príklad z dát: `aejxc-02-frontend` odpovedal na porte `8080` so statusom `200`, preto sa nad ním dal spustiť aj OWASP ZAP Baseline scan.",
        "",
        "### Proces beží, HTTP nedostupné",
        "",
        "`Proces beží, HTTP nedostupné` znamená, že kontajner po štarte nespadol, ale HTTP sonda nenašla odpovedajúcu službu. Môže to znamenať neštandardný port, dlhší štart aplikácie, iný protokol, závislosť od externej služby alebo limit našej sondy.",
        "",
        "Príklad z dát: `ahujk-02-backend` bol Java/Spring Boot proces, ktorý podľa logov spustil Tomcat na porte `5174`. Naša sonda kontrolovala bežné porty ako `8080`, `3000`, `8000`, `5000` a `80`, takže tento prípad diagnostika označila ako `Sonda minula reálny port`.",
        "",
        "### Runtime zlyhal",
        "",
        "`Runtime zlyhal` znamená, že obraz sa podarilo vytvoriť, launch proces existoval a kontajner sa pokúsil spustiť, ale aplikácia počas štartu spadla alebo skončila tak, že nevznikla bežiaca služba. Toto je silnejší negatívny signál než chýbajúci launch proces, pretože tu už aplikácia reálne dostala pokus o štart.",
        "",
        "Typické príčiny sú chýbajúca databáza, chýbajúci `.env`, chýbajúci secret, chýbajúci modul, chybný import alebo výnimka pri inicializácii aplikácie.",
        "",
        "Príklady z dát:",
        "",
        "- `erhwi-01-project_backend`: Node backend spadol na `connect ECONNREFUSED 127.0.0.1:5432`, teda očakával PostgreSQL databázu, ktorá v experimente nebežala.",
        "- `aejxc-01-root`: .NET backend skončil na SQLite chybe `unable to open database file`, čiže problém bol pri perzistencii/databázovom súbore.",
        "- `cgelk-02-frontend`: Node frontend hlásil `ERR_MODULE_NOT_FOUND` pre balík `@vitejs/plugin-react`, čiže runtime štart narazil na chýbajúci modul.",
        "",
        "### Chýba launch proces",
        "",
        "`Chýba launch proces` znamená, že produkčný builder vytvoril obraz, ale neurčil predvolený proces, ktorý sa má po spustení kontajnera vykonať. Inak povedané: projekt je zabalený do obrazu, ale obraz nevie, či má spustiť napríklad `npm start`, `node server.js`, `python app.py`, `java -jar app.jar` alebo `dotnet App.dll`.",
        "",
        "Typický príklad pri Node.js je `package.json`, ktorý obsahuje iba build skript:",
        "",
        "```json",
        "{",
        "  \"scripts\": {",
        "    \"build\": \"vite build\"",
        "  }",
        "}",
        "```",
        "",
        "Taký projekt môže ísť zostaviť, ale kontajner nemá jasný defaultný štartovací príkaz. Často ide o statický frontend, knižnicu, prototyp alebo projekt bez run instructions. V našich dátach je to veľmi časté pri Node.js jednotkách.",
        "",
        "### Proces skončil úspešne bez servera",
        "",
        "`Proces skončil úspešne bez servera` znamená, že launch proces existoval a kontajner sa spustil, ale proces skončil s `exit code 0` a nezostal bežať žiadny HTTP server. Z pohľadu operačného systému to vyzerá úspešne, ale z pohľadu dynamickej analýzy to nie je dostupná webová aplikácia.",
        "",
        "Príklady podobného správania:",
        "",
        "```bash",
        "python seed.py",
        "python manage.py migrate",
        "python main.py",
        "```",
        "",
        "Ak takýto príkaz iba pripraví dáta, vypíše informáciu alebo ukončí skript, kontajner skončí korektne, ale HTTP sonda nemá čo testovať.",
        "",
        "Dôležité zistenie pre Python: všetkých 19 úspešne zostavených Python obrazov skončilo práve takto. Preto nejde primárne o dôkaz, že Python aplikácie mali 100 % chybový crash. Presnejšie je povedať, že z dostupných repozitárov a automatickej buildpack konfigurácie nevznikla dlho bežiaca HTTP služba.",
        "",
        "### Runtime nespustený",
        "",
        "`Runtime nespustený` znamená, že sa projekt do runtime fázy vôbec nedostal. Dôvodom je zlyhaný build alebo nepodporovaný typ jednotky. Tento stav nehovorí nič priame o tom, či by aplikácia fungovala po manuálnom nastavení.",
        "",
        "## Ako čítať nové diagnostické kategórie",
        "",
        "Diagnostické kategórie sú odvodené z logov a stavov kontajnera. Majú pomôcť pri interpretácii, ale nenahrádzajú manuálny debugging konkrétneho projektu.",
        "",
        "- **Databáza / perzistencia pri štarte**: aplikácia spadla pri databáze alebo súborovej perzistencii, napríklad PostgreSQL na `127.0.0.1:5432` alebo SQLite súbor.",
        "- **Chýbajúca konfigurácia alebo secret**: logy naznačujú chýbajúci `.env`, premennú prostredia, API kľúč, JWT secret alebo connection string.",
        "- **Chýbajúci modul / import**: aplikácia sa nespustila, lebo chýbal runtime modul alebo vstupný súbor, napríklad `Cannot find module` alebo `ERR_MODULE_NOT_FOUND`.",
        "- **Sonda minula reálny port**: proces bežal a logy naznačili port mimo bežnej sady sondovaných portov.",
        "- **Proces beží, HTTP príčina nejasná**: kontajner zostal bežať, ale z tail logov nebolo možné spoľahlivo určiť, prečo HTTP sonda nedostala odpoveď.",
        "",
        "## Počty podľa kategórie",
        "",
    ]
    for category, count in counter.most_common():
        lines.append(f"- {DIAGNOSTIC_LABELS.get(category, category)}: {count}.")
    lines.extend(
        [
            "",
            "## Grafy",
            "",
            "### Diagnostické kategórie runtime výsledkov",
            "![Diagnostické kategórie runtime výsledkov](01_runtime_diagnostic_categories.png)",
            "",
            "Graf ukazuje, čo sa stalo po úspešnom vytvorení obrazu: či služba odpovedala, chýbal launch proces, proces skončil bez servera, aplikácia padla na databáze alebo sonda nenašla HTTP službu.",
            "",
            "### Diagnostika podľa ekosystému",
            "![Diagnostika podľa ekosystému](02_runtime_diagnostics_by_ecosystem.png)",
            "",
            "Graf rozkladá rovnaké kategórie podľa Node.js, Python, Java/Maven a .NET. Je vhodný na vysvetlenie, prečo nestačí povedať iba `runtime failed`.",
            "",
            "### Python runtime diagnostika",
            "![Python runtime diagnostika](03_python_runtime_diagnostics.png)",
            "",
            "Graf izoluje Python prípady. V aktuálnych dátach všetky úspešne zostavené Python obrazy skončili s exit code 0 bez runtime logov, čiže skôr ako krátko bežiaci proces než ako webová služba.",
            "",
            "## Regenerovanie",
            "",
            "```bash",
            command,
            "```",
            "",
            "## Výstupy",
            "",
            "- `runtime_diagnostics_units.csv`: diagnostika po jednotlivých projektových jednotkách.",
            "- `runtime_diagnostics_summary.csv`: agregácia podľa ekosystému, runtime stavu a diagnostickej kategórie.",
            "",
        ]
    )
    (output_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    input_dir = Path(args.input_dir).resolve()
    raw = input_dir / "raw" if (input_dir / "raw").exists() else input_dir
    output_dir = (Path(args.output_dir) if args.output_dir else input_dir / "runtime_diagnostics").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    units = read_csv(raw / "tool_validation_units.csv")
    steps = read_csv(raw / "tool_validation_steps.csv")
    if not units or not steps:
        raise SystemExit(f"Missing tool validation CSV files under {raw}")
    steps_by_unit: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in steps:
        steps_by_unit[row.get("unit_id", "")].append(row)

    diagnostics = [diagnose(unit, steps_by_unit.get(unit.get("unit_id", ""), [])) for unit in units]
    write_csv(
        output_dir / "runtime_diagnostics_units.csv",
        diagnostics,
        [
            "student_id",
            "unit_id",
            "project_root",
            "ecosystem",
            "build_status",
            "runtime_status",
            "diagnostic_category",
            "diagnostic_label",
            "exit_code",
            "detected_ports",
            "evidence",
        ],
    )

    summary_counter = Counter(
        (row["ecosystem"], row["runtime_status"], row["diagnostic_category"])
        for row in diagnostics
        if row["build_status"] == "success"
    )
    summary_rows = [
        {
            "ecosystem": ecosystem,
            "runtime_status": runtime_status,
            "diagnostic_category": category,
            "diagnostic_label": DIAGNOSTIC_LABELS.get(str(category), str(category)),
            "count": count,
        }
        for (ecosystem, runtime_status, category), count in sorted(summary_counter.items())
    ]
    write_csv(
        output_dir / "runtime_diagnostics_summary.csv",
        summary_rows,
        ["ecosystem", "runtime_status", "diagnostic_category", "diagnostic_label", "count"],
    )

    success_diagnostics = [row for row in diagnostics if row["build_status"] == "success"]
    category_counter = Counter(str(row["diagnostic_category"]) for row in success_diagnostics)
    category_order = [
        "database_or_persistence_startup_error",
        "missing_environment_or_secret",
        "module_import_error",
        "javascript_runtime_error",
        "runtime_exception",
        "container_exited_without_logs",
        "graceful_exit_without_server",
        "missing_default_launch_process",
        "probe_port_mismatch",
        "process_alive_http_unknown",
        "runtime_http_reachable",
    ]
    category_rows = [
        (DIAGNOSTIC_LABELS[category], category_counter.get(category, 0), str(category_counter.get(category, 0)))
        for category in category_order
        if category_counter.get(category, 0)
    ]
    draw_horizontal_bars(
        category_rows,
        output_dir / "01_runtime_diagnostic_categories.png",
        title="",
        subtitle="",
        x_label="Počet úspešne zostavených obrazov",
        meta="",
        width=max(1200, args.width),
        height=max(900, args.height),
        colors=[DIAGNOSTIC_COLORS.get(category, SLATE) for category in category_order if category_counter.get(category, 0)],
    )

    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for row in success_diagnostics:
        grouped[str(row["ecosystem"])][str(row["diagnostic_category"])] += 1
    ecosystem_order = ["node", "python", "java-maven", "dotnet"]
    stacked_categories = [category for category in category_order if any(grouped[eco].get(category, 0) for eco in ecosystem_order)]
    draw_stacked_by_ecosystem(
        [(label(ECOSYSTEM_LABELS, eco), grouped[eco]) for eco in ecosystem_order],
        stacked_categories,
        output_dir / "02_runtime_diagnostics_by_ecosystem.png",
        width=max(1200, args.width),
        height=max(900, args.height),
    )

    python_counter = Counter(
        str(row["diagnostic_category"])
        for row in success_diagnostics
        if row["ecosystem"] == "python"
    )
    python_rows = [
        (DIAGNOSTIC_LABELS[category], python_counter.get(category, 0), str(python_counter.get(category, 0)))
        for category in category_order
        if python_counter.get(category, 0)
    ]
    draw_horizontal_bars(
        python_rows,
        output_dir / "03_python_runtime_diagnostics.png",
        title="",
        subtitle="",
        x_label="Počet úspešne zostavených Python obrazov",
        meta="",
        width=max(1200, args.width),
        height=820,
        colors=[DIAGNOSTIC_COLORS.get(category, SLATE) for category in category_order if python_counter.get(category, 0)],
    )

    command = f"{sys.executable} -m analysis.generate_runtime_diagnostics --input-dir {input_dir} --output-dir {output_dir}"
    write_readme(output_dir, diagnostics, command)
    print(f"Generated runtime diagnostics in {output_dir}")
    print(f"- {output_dir / 'runtime_diagnostics_units.csv'}")
    print(f"- {output_dir / 'runtime_diagnostics_summary.csv'}")
    print(f"- {output_dir / 'README.md'}")


if __name__ == "__main__":
    main()
