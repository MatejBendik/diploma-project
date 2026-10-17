from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from .paths import OUTPUT_ROOT
from typing import Sequence

from PIL import Image, ImageDraw

from .generate_technical_charts import (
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
    ChartInfo,
    Fonts,
    add_panel,
    draw_footer,
    draw_header,
    draw_horizontal_bars,
    draw_legend,
    fmt_number,
    label,
    make_canvas,
    nice_ticks,
    save_chart,
    text_height,
    text_width,
    wrap_text,
)


ECOSYSTEM_LABELS = {
    "node": "Node.js",
    "python": "Python",
    "java-maven": "Java / Maven",
    "dotnet": ".NET",
    "docker-compose": "Docker Compose",
    "unknown": "Neznáme",
}
SUPPORTED_ECOSYSTEMS = ("node", "python", "java-maven", "dotnet")
RUNTIME_ORDER = ("failed", "launch_process_missing", "process_alive_http_unreachable", "http_reachable")
RUNTIME_LABELS = {
    "http_reachable": "HTTP dostupné",
    "process_alive_http_unreachable": "Proces beží, HTTP nedostupné",
    "failed": "Runtime zlyhal",
    "launch_process_missing": "Chýba launch proces",
}
RUNTIME_COLORS = {
    "http_reachable": GREEN,
    "process_alive_http_unreachable": CYAN,
    "failed": RED,
    "launch_process_missing": (217, 119, 6),
}
ZAP_ALERT_LABELS = {
    "Storable and Cacheable Content": "Uložiteľný a cacheovateľný obsah",
    "Permissions Policy Header Not Set": "Chýba hlavička Permissions-Policy",
    'Server Leaks Information via "X-Powered-By" HTTP Response Header Field(s)': "Server zverejňuje hlavičku X-Powered-By",
    "Cross-Domain Misconfiguration": "Nesprávna cross-domain konfigurácia",
    "CSP: Failure to Define Directive with No Fallback": "CSP direktíva bez fallbacku",
    "Content Security Policy (CSP) Header Not Set": "Chýba hlavička CSP",
    "X-Content-Type-Options Header Missing": "Chýba hlavička X-Content-Type-Options",
    "Cross-Origin-Embedder-Policy Header Missing or Invalid": "Chýba alebo je neplatná hlavička COEP",
    "Cross-Origin-Opener-Policy Header Missing or Invalid": "Chýba alebo je neplatná hlavička COOP",
    "Missing Anti-clickjacking Header": "Chýba ochrana proti clickjackingu",
}


@dataclass(frozen=True)
class ToolData:
    input_dir: Path
    units: list[dict[str, str]]
    steps: list[dict[str, str]]
    alerts: list[dict[str, str]]
    metadata: dict[str, object]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate PNG charts from tool-assisted validation CSV outputs.")
    parser.add_argument(
        "--input-dir",
        default=OUTPUT_ROOT / "tool_assisted_full_cohort_merged",
        help="Merged tool-assisted validation output directory.",
    )
    parser.add_argument(
        "--matrix-dir",
        default=OUTPUT_ROOT / "docker_full_cohort_merged",
        help="Original Docker matrix output used by the comparison chart.",
    )
    parser.add_argument("--output-dir", default="", help="Defaults to <input-dir>/charts.")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=1000)
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_tool_data(input_dir: Path) -> ToolData:
    input_dir = input_dir.resolve()
    raw = input_dir / "raw" if (input_dir / "raw").exists() else input_dir
    metadata_path = input_dir / "tool_validation_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
    return ToolData(
        input_dir=input_dir,
        units=read_csv(raw / "tool_validation_units.csv"),
        steps=read_csv(raw / "tool_validation_steps.csv"),
        alerts=read_csv(raw / "tool_validation_zap_alerts.csv"),
        metadata=metadata,
    )


def matrix_success_units(matrix_dir: Path) -> set[str]:
    matrix_dir = matrix_dir.resolve()
    raw = matrix_dir / "raw" if (matrix_dir / "raw").exists() else matrix_dir
    rows = read_csv(raw / "technical_build_matrix.csv")
    return {
        row.get("unit_id", "")
        for row in rows
        if row.get("step") == "build" and row.get("status") == "success" and row.get("unit_id")
    }


def pct(value: int | float, denominator: int | float) -> float:
    return 0.0 if not denominator else float(value) / float(denominator) * 100


def minutes_label(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f} s"
    return f"{seconds / 60:.1f} min"


def write_metrics(path: Path, rows: Sequence[dict[str, object]]) -> None:
    fields = ["chart", "category", "series", "value", "denominator", "percent"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def draw_stacked_horizontal(
    rows: Sequence[tuple[str, Counter[str]]],
    series: Sequence[tuple[str, str, tuple[int, int, int]]],
    output: Path,
    *,
    x_label: str,
    width: int,
    height: int,
) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    top = draw_header(draw, fonts, "", "", "", width)
    add_panel(draw, (46, top, width - 46, height - 84))
    legend_y = draw_legend(draw, fonts, [(title, color) for _, title, color in series], 88, top + 24, width - 176)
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
    draw.text(
        ((chart_left + chart_right - text_width(draw, x_label, fonts.axis)) // 2, chart_bottom + 44),
        x_label,
        font=fonts.axis,
        fill=MUTED,
    )
    available = chart_bottom - chart_top
    gap = 20
    bar_h = max(38, min(68, (available - gap * (len(rows) - 1)) // max(1, len(rows))))
    total_h = bar_h * len(rows) + gap * (len(rows) - 1)
    y = chart_top + max(0, (available - total_h) // 2)
    for row_label, counter in rows:
        draw.text((86, y + bar_h // 2 - 13), row_label, font=fonts.body_bold, fill=TEXT)
        x = chart_left
        total = sum(counter.values())
        for key, _, color in series:
            value = counter.get(key, 0)
            segment_w = int(value / axis_max * (chart_right - chart_left))
            if value:
                draw.rectangle((x, y, x + max(2, segment_w), y + bar_h), fill=color)
                if segment_w >= 18:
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


def draw_grouped_rates(
    rows: Sequence[tuple[str, float, float]], output: Path, *, width: int, height: int
) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    top = draw_header(draw, fonts, "", "", "", width)
    add_panel(draw, (46, top, width - 46, height - 84))
    legend_y = draw_legend(
        draw,
        fonts,
        [("Docker matrix", BLUE), ("Produkčný nástroj", GREEN)],
        88,
        top + 24,
        width - 176,
    )
    chart_left = 420
    chart_right = width - 120
    chart_top = legend_y + 28
    chart_bottom = height - 165
    for tick in range(0, 101, 20):
        x = chart_left + int(tick / 100 * (chart_right - chart_left))
        draw.line((x, chart_top - 6, x, chart_bottom), fill=GRID, width=1)
        text = f"{tick}%"
        draw.text((x - text_width(draw, text, fonts.tick) // 2, chart_bottom + 12), text, font=fonts.tick, fill=SUBTLE)
    draw.line((chart_left, chart_bottom, chart_right, chart_bottom), fill=AXIS, width=1)
    draw.text(
        ((chart_left + chart_right - text_width(draw, "Úspešnosť buildu", fonts.axis)) // 2, chart_bottom + 44),
        "Úspešnosť buildu",
        font=fonts.axis,
        fill=MUTED,
    )
    row_h = (chart_bottom - chart_top) // max(1, len(rows))
    bar_h = min(26, max(18, row_h // 3))
    for index, (row_label, matrix_rate, tool_rate) in enumerate(rows):
        center = chart_top + index * row_h + row_h // 2
        draw.text((86, center - 13), row_label, font=fonts.body_bold, fill=TEXT)
        for offset, value, color in ((-bar_h - 4, matrix_rate, BLUE), (4, tool_rate, GREEN)):
            y = center + offset
            bar_w = int(value / 100 * (chart_right - chart_left))
            draw.rounded_rectangle((chart_left, y, chart_left + max(2, bar_w), y + bar_h), radius=6, fill=color)
            text = f"{value:.1f}%"
            x = chart_left + bar_w + 10
            if x + text_width(draw, text, fonts.small_bold) > width - 55:
                x = chart_left + bar_w - text_width(draw, text, fonts.small_bold) - 8
                fill = WHITE
            else:
                fill = TEXT
            draw.text((x, y + 2), text, font=fonts.small_bold, fill=fill)
    save_chart(image, output)


def build_chart_set(
    data: ToolData,
    matrix_dir: Path,
    output_dir: Path,
    width: int,
    height: int,
) -> tuple[list[ChartInfo], list[dict[str, object]]]:
    metrics: list[dict[str, object]] = []
    charts: list[ChartInfo] = []
    total = len(data.units)
    eligible = sum(row.get("eligible") == "yes" for row in data.units)
    build_success = sum(row.get("build_status") == "success" for row in data.units)
    runtime_started = sum(
        row.get("runtime_status") in {"failed", "process_alive_http_unreachable", "http_reachable"}
        for row in data.units
    )
    http_reachable = sum(row.get("runtime_status") == "http_reachable" for row in data.units)
    zap_completed = sum(row.get("zap_status") == "completed" for row in data.units)
    funnel = [
        ("Projektové jednotky", total, str(total)),
        ("Podporovaný produkčný builder", eligible, f"{eligible} ({pct(eligible, total):.1f}%)"),
        ("OCI obraz vytvorený", build_success, f"{build_success} ({pct(build_success, eligible):.1f}% z podporovaných)"),
        ("Runtime proces spustený", runtime_started, f"{runtime_started} ({pct(runtime_started, build_success):.1f}% z obrazov)"),
        ("HTTP dostupné", http_reachable, f"{http_reachable} ({pct(http_reachable, build_success):.1f}% z obrazov)"),
        ("ZAP Baseline dokončený", zap_completed, f"{zap_completed}"),
    ]
    draw_horizontal_bars(
        funnel,
        output_dir / "01_tool_validation_funnel.png",
        title="",
        subtitle="",
        x_label="Počet projektových jednotiek",
        meta="",
        width=width,
        height=height,
        colors=[SLATE, BLUE, PURPLE, (217, 119, 6), CYAN, GREEN],
    )
    charts.append(ChartInfo("01_tool_validation_funnel.png", "Prechod validačnou pipeline", "Pokles od inventára po dynamický ZAP scan."))
    for category, value, _ in funnel:
        metrics.append({"chart": "funnel", "category": category, "series": "count", "value": value, "denominator": total, "percent": pct(value, total)})

    build_grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for row in data.units:
        build_grouped[row.get("ecosystem", "unknown")][row.get("build_status", "not_run")] += 1
    ecosystem_order = sorted(build_grouped, key=lambda key: sum(build_grouped[key].values()), reverse=True)
    build_rows = [(label(ECOSYSTEM_LABELS, eco), build_grouped[eco]) for eco in ecosystem_order]
    draw_stacked_horizontal(
        build_rows,
        [("failed", "Build zlyhal", FAIL_COLOR), ("not_run", "Nespustené", NOT_RUN_COLOR), ("success", "Build úspešný", SUCCESS_COLOR)],
        output_dir / "02_tool_build_outcome_by_ecosystem.png",
        x_label="Počet projektových jednotiek",
        width=width,
        height=height,
    )
    charts.append(ChartInfo("02_tool_build_outcome_by_ecosystem.png", "Produkčný build podľa ekosystému", "Absolútne počty úspechov, zlyhaní a nepodporovaných jednotiek."))
    for eco in ecosystem_order:
        denominator = sum(build_grouped[eco].values())
        for status in ("success", "failed", "not_run"):
            value = build_grouped[eco][status]
            metrics.append({"chart": "build_by_ecosystem", "category": eco, "series": status, "value": value, "denominator": denominator, "percent": pct(value, denominator)})

    runtime_grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for row in data.units:
        if row.get("build_status") == "success" and row.get("ecosystem") in SUPPORTED_ECOSYSTEMS:
            runtime_grouped[row["ecosystem"]][row.get("runtime_status", "failed")] += 1
    runtime_rows = [(label(ECOSYSTEM_LABELS, eco), runtime_grouped[eco]) for eco in SUPPORTED_ECOSYSTEMS]
    draw_stacked_horizontal(
        runtime_rows,
        [(key, RUNTIME_LABELS[key], RUNTIME_COLORS[key]) for key in RUNTIME_ORDER],
        output_dir / "03_runtime_outcome_by_ecosystem.png",
        x_label="Počet úspešne zostavených obrazov",
        width=width,
        height=height,
    )
    charts.append(ChartInfo("03_runtime_outcome_by_ecosystem.png", "Runtime výsledok podľa ekosystému", "Rozlišuje chýbajúci launch proces, pád, živý proces bez HTTP a dostupnú službu."))
    for eco in SUPPORTED_ECOSYSTEMS:
        denominator = sum(runtime_grouped[eco].values())
        for status in RUNTIME_ORDER:
            value = runtime_grouped[eco][status]
            metrics.append({"chart": "runtime_by_ecosystem", "category": eco, "series": status, "value": value, "denominator": denominator, "percent": pct(value, denominator)})

    matrix_success = matrix_success_units(matrix_dir)
    comparison_rows: list[tuple[str, float, float]] = []
    for eco in SUPPORTED_ECOSYSTEMS:
        rows = [row for row in data.units if row.get("ecosystem") == eco]
        denominator = len(rows)
        matrix_count = sum(row.get("unit_id") in matrix_success for row in rows)
        tool_count = sum(row.get("build_status") == "success" for row in rows)
        matrix_rate = pct(matrix_count, denominator)
        tool_rate = pct(tool_count, denominator)
        comparison_rows.append((label(ECOSYSTEM_LABELS, eco), matrix_rate, tool_rate))
        metrics.extend(
            [
                {"chart": "matrix_vs_tool", "category": eco, "series": "docker_matrix", "value": matrix_count, "denominator": denominator, "percent": matrix_rate},
                {"chart": "matrix_vs_tool", "category": eco, "series": "production_tool", "value": tool_count, "denominator": denominator, "percent": tool_rate},
            ]
        )
    draw_grouped_rates(comparison_rows, output_dir / "04_matrix_vs_production_builder.png", width=width, height=height)
    charts.append(ChartInfo("04_matrix_vs_production_builder.png", "Docker matrix vs. produkčný builder", "Porovnáva úspešnosť rovnakých jednotiek v pôvodnom matrixe a v novej fáze."))

    duration_rows = []
    for eco in SUPPORTED_ECOSYSTEMS:
        for status, suffix in (("success", "úspech"), ("failed", "zlyhanie")):
            values = [float(row["build_duration_seconds"]) for row in data.units if row.get("ecosystem") == eco and row.get("build_status") == status and row.get("build_duration_seconds")]
            median_seconds = statistics.median(values) if values else 0.0
            duration_rows.append((f"{label(ECOSYSTEM_LABELS, eco)} – {suffix}", median_seconds / 60, minutes_label(median_seconds)))
            metrics.append({"chart": "median_build_duration", "category": eco, "series": status, "value": median_seconds, "denominator": len(values), "percent": ""})
    draw_horizontal_bars(
        duration_rows,
        output_dir / "05_median_build_duration.png",
        title="",
        subtitle="",
        x_label="Medián trvania buildu (minúty)",
        meta="",
        width=width,
        height=max(height, 1120),
        colors=[GREEN, RED] * 4,
    )
    charts.append(ChartInfo("05_median_build_duration.png", "Medián trvania buildu", "Medián obmedzuje vplyv extrémne pomalých projektov a ukazuje výpočtovú náročnosť stackov."))

    risk_counter = Counter(row.get("risk_code", "") for row in data.alerts)
    risk_rows = [
        ("High", risk_counter.get("3", 0), str(risk_counter.get("3", 0))),
        ("Medium", risk_counter.get("2", 0), str(risk_counter.get("2", 0))),
        ("Low", risk_counter.get("1", 0), str(risk_counter.get("1", 0))),
        ("Informational", risk_counter.get("0", 0), str(risk_counter.get("0", 0))),
    ]
    draw_horizontal_bars(
        risk_rows,
        output_dir / "06_zap_alerts_by_risk.png",
        title="",
        subtitle="",
        x_label="Počet agregovaných ZAP alertov",
        meta="",
        width=width,
        height=height,
        colors=[RED, (217, 119, 6), BLUE, SLATE],
    )
    charts.append(ChartInfo("06_zap_alerts_by_risk.png", "ZAP alerty podľa rizika", "Pasívne bezpečnostné signály zo 19 HTTP-dostupných aplikácií."))
    for risk, value, _ in risk_rows:
        metrics.append({"chart": "zap_risk", "category": risk, "series": "alerts", "value": value, "denominator": len(data.alerts), "percent": pct(value, len(data.alerts))})

    alert_counter = Counter(row.get("alert_name", "") for row in data.alerts if row.get("alert_name"))
    top_alerts = alert_counter.most_common(10)
    alert_rows = [(ZAP_ALERT_LABELS.get(name, name), count, str(count)) for name, count in top_alerts]
    draw_horizontal_bars(
        alert_rows,
        output_dir / "07_top_zap_alert_types.png",
        title="",
        subtitle="",
        x_label="Počet aplikácií s agregovaným alertom",
        meta="",
        width=width,
        height=max(height, 1250),
        colors=[PURPLE, BLUE, CYAN, (217, 119, 6), SLATE],
    )
    charts.append(ChartInfo("07_top_zap_alert_types.png", "Najčastejšie typy ZAP alertov", "Ukazuje dominantné chýbajúce hlavičky, CORS/CSP a informačné signály."))
    for name, count in top_alerts:
        metrics.append({"chart": "zap_alert_type", "category": name, "series": "applications", "value": count, "denominator": zap_completed, "percent": pct(count, zap_completed)})

    return charts, metrics


def write_readme(output_dir: Path, data: ToolData, charts: Sequence[ChartInfo], command: str) -> None:
    readme_path = output_dir / "README.md"
    if readme_path.exists():
        existing = readme_path.read_text(encoding="utf-8")
        if "<!-- curated-analysis-readme:" in existing:
            print(f"Preserved curated analysis guide: {readme_path}")
            return

    build = Counter(row.get("build_status", "") for row in data.units)
    runtime = Counter(row.get("runtime_status", "") for row in data.units)
    risk = Counter(row.get("risk_code", "") for row in data.alerts)
    lines = [
        "# Grafy tool-assisted produkčnej validácie",
        "",
        "PNG obsahujú iba dátovú plochu, legendu a osi. Nadpisy, metodické vysvetlenie a zdroje sú zámerne mimo bitmapy, aby boli vhodné pre LaTeX figure captions.",
        "",
        "## Regenerovanie",
        "",
        "```bash",
        command,
        "```",
        "",
        "## Kontrolné súčty",
        "",
        f"- Projektové jednotky: {len(data.units)}.",
        f"- Build: {dict(build)}.",
        f"- Runtime: {dict(runtime)}.",
        f"- ZAP alerty: {len(data.alerts)}; High {risk.get('3', 0)}, Medium {risk.get('2', 0)}, Low {risk.get('1', 0)}, Informational {risk.get('0', 0)}.",
        "- Spracované hodnoty použité v grafoch sú v `chart_metrics.csv`.",
        "",
        "## Grafy a interpretácia",
    ]
    for chart in charts:
        lines.extend(["", f"### {chart.title}", f"![{chart.title}]({chart.filename})", "", chart.description])
    lines.extend(
        [
            "",
            "## Metodická poznámka",
            "",
            "Build úspech dokazuje vytvorenie OCI obrazu, nie funkčnosť aplikácie. HTTP dostupnosť je silnejší dynamický smoke signál. OWASP ZAP Baseline používa spider a pasívne pravidlá; alerty bez manuálnej verifikácie neoznačujeme ako potvrdené zraniteľnosti.",
            "",
        ]
    )
    readme_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    input_dir = Path(args.input_dir)
    matrix_dir = Path(args.matrix_dir)
    output_dir = (Path(args.output_dir) if args.output_dir else input_dir / "charts").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    data = load_tool_data(input_dir)
    if not data.units:
        raise SystemExit(f"No tool_validation_units.csv found under {input_dir}")
    if len(data.units) != len({row.get("unit_id") for row in data.units}):
        raise SystemExit("Duplicate unit_id values detected in merged tool validation data")
    width = max(1200, args.width)
    height = max(820, args.height)
    charts, metrics = build_chart_set(data, matrix_dir, output_dir, width, height)
    write_metrics(output_dir / "chart_metrics.csv", metrics)
    command = (
        f"{sys.executable} -m analysis.generate_tool_assisted_charts "
        f"--input-dir {data.input_dir} --matrix-dir {matrix_dir.resolve()} --output-dir {output_dir}"
    )
    write_readme(output_dir, data, charts, command)
    print(f"Generated {len(charts)} charts in {output_dir}")
    for chart in charts:
        print(f"- {output_dir / chart.filename}")


if __name__ == "__main__":
    main()
