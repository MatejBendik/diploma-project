from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from .paths import OUTPUT_ROOT
from typing import Iterable, Sequence

try:
    from PIL import Image, ImageDraw, ImageFont
except ModuleNotFoundError as exc:  # pragma: no cover - environment guard
    raise SystemExit(
        "Missing dependency: Pillow. Install the project charts extra "
        "with: pip install -e '.[charts]'."
    ) from exc


BG = (255, 255, 255)
PANEL = (255, 255, 255)
TEXT = (17, 24, 39)
MUTED = (75, 85, 99)
SUBTLE = (100, 116, 139)
GRID = (226, 232, 240)
AXIS = (148, 163, 184)
BLUE = (37, 99, 235)
CYAN = (8, 145, 178)
GREEN = (22, 163, 74)
RED = (220, 38, 38)
AMBER = (217, 119, 6)
PURPLE = (124, 58, 237)
SLATE = (100, 116, 139)
LIGHT_GRAY = (229, 231, 235)
WHITE = (255, 255, 255)

SUCCESS_COLOR = GREEN
FAIL_COLOR = RED
NOT_RUN_COLOR = (156, 163, 175)
TOOL_MISSING_COLOR = AMBER
SECURITY_COLOR = PURPLE

STEP_LABELS = {
    "install": "Inštalácia",
    "build": "Build / kontrola",
    "lint": "Lint",
    "test": "Testy",
    "runtime": "Runtime smoke",
    "security_audit": "Dependency audit",
    "execution_disabled": "Spúšťanie vypnuté",
}

STATUS_LABELS = {
    "failed": "Zlyhanie",
    "tool_missing": "Nástroj chýbal",
    "not_run": "Nespustené",
    "success": "Úspech",
    "": "Bez stavu",
}

ECOSYSTEM_LABELS = {
    "node": "Node.js",
    "dotnet": ".NET",
    "python": "Python",
    "java-maven": "Java / Maven",
    "docker-compose": "Docker Compose",
    "unknown": "Neznáme",
}

FAILURE_LABELS = {
    "vulnerabilities_found": "Nájdené zraniteľnosti",
    "typescript_or_type_error": "Typová alebo kompilačná chyba",
    "command_failed": "Príkaz zlyhal",
    "lint_errors": "Lint chyby",
    "runtime_start_failed": "Runtime štart zlyhal",
    "dependency_install_failed": "Inštalácia závislostí zlyhala",
    "missing_module": "Chýbajúci modul",
    "jdk_incompatible": "Nekompatibilná JDK verzia",
    "test_failures": "Zlyhané testy",
    "install_or_previous_step_failed": "Predchádzajúci krok zlyhal",
    "dockerfile_build_disabled": "Dockerfile build vypnutý",
    "none": "Žiadne",
    "": "Bez kategórie",
}


@dataclass(frozen=True)
class ChartInfo:
    filename: str
    title: str
    description: str


@dataclass
class TechnicalData:
    input_dir: Path
    source_dir: Path
    metadata: dict[str, object]
    units: list[dict[str, str]]
    execution: list[dict[str, str]]
    matrix: list[dict[str, str]]
    docker: list[dict[str, str]]
    quality: list[dict[str, str]]
    security: list[dict[str, str]]
    summary: list[dict[str, str]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate presentation-ready PNG charts from technical artifact analysis CSV outputs."
    )
    parser.add_argument(
        "--input-dir",
        default=OUTPUT_ROOT / "docker_batch_10",
        help="Directory containing raw/*.csv or direct technical_*.csv files.",
    )
    parser.add_argument(
        "--output-dir",
        default="",
        help="Directory for generated PNG files. Defaults to <input-dir>/charts.",
    )
    parser.add_argument("--max-students", type=int, default=30, help="Max students in the student profile chart.")
    parser.add_argument("--width", type=int, default=1600, help="Base image width in pixels.")
    parser.add_argument("--height", type=int, default=1000, help="Base image height in pixels.")
    return parser.parse_args()


def read_rows(source_dir: Path, filename: str) -> list[dict[str, str]]:
    path = source_dir / filename
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_data(input_dir: Path) -> TechnicalData:
    input_dir = input_dir.resolve()
    source_dir = input_dir / "raw" if (input_dir / "raw").exists() else input_dir
    metadata: dict[str, object] = {}
    for name in ("docker_batch_metadata.json", "docker_batch_10_metadata.json"):
        path = input_dir / name
        if path.exists():
            metadata = json.loads(path.read_text(encoding="utf-8"))
            break
    return TechnicalData(
        input_dir=input_dir,
        source_dir=source_dir,
        metadata=metadata,
        units=read_rows(source_dir, "technical_project_units.csv"),
        execution=read_rows(source_dir, "technical_execution_results.csv"),
        matrix=read_rows(source_dir, "technical_build_matrix.csv"),
        docker=read_rows(source_dir, "technical_docker_environment_analysis.csv"),
        quality=read_rows(source_dir, "technical_code_quality.csv"),
        security=read_rows(source_dir, "technical_security_findings.csv"),
        summary=read_rows(source_dir, "technical_artifact_summary.csv"),
    )


def to_int(value: object, default: int = 0) -> int:
    try:
        if value in (None, ""):
            return default
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def to_float(value: object, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value))
    except (TypeError, ValueError):
        return default


def yes(value: object) -> bool:
    return str(value).strip().lower() in {"yes", "true", "1", "áno", "ano"}


def label(mapping: dict[str, str], value: object) -> str:
    key = str(value or "")
    return mapping.get(key, key.replace("_", " ").strip().capitalize() or "Neznáme")


def available_students(data: TechnicalData) -> list[str]:
    if isinstance(data.metadata.get("selected_students"), list):
        return [str(item) for item in data.metadata["selected_students"]]  # type: ignore[index]
    students = sorted(
        {
            row.get("student_id", "")
            for rows in (data.summary, data.units, data.execution, data.security)
            for row in rows
            if row.get("student_id")
        }
    )
    return students


def unit_build_outcomes(data: TechnicalData) -> dict[str, str]:
    execution_source = data.matrix or data.execution
    by_unit: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in execution_source:
        if row.get("step") == "build":
            by_unit[row.get("unit_id", "")].append(row)
    outcomes: dict[str, str] = {}
    for unit in data.units:
        unit_id = unit.get("unit_id", "")
        rows = by_unit.get(unit_id, [])
        if any(row.get("status") == "success" for row in rows):
            outcomes[unit_id] = "success"
        elif any(row.get("status") not in {"not_run", "tool_missing", ""} for row in rows):
            outcomes[unit_id] = "failed"
        else:
            outcomes[unit_id] = "not_run"
    return outcomes


def count_units_with_step(rows: Sequence[dict[str, str]], step: str, *, status: str | None = None, attempted: bool = False) -> int:
    selected = [row for row in rows if row.get("step") == step]
    if attempted:
        selected = [row for row in selected if row.get("status") not in {"not_run", "tool_missing", ""}]
    if status is not None:
        selected = [row for row in selected if row.get("status") == status]
    return len({row.get("unit_id", "") for row in selected if row.get("unit_id")})


def find_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


class Fonts:
    def __init__(self) -> None:
        self.title = find_font(42, bold=True)
        self.subtitle = find_font(23)
        self.body = find_font(23)
        self.body_bold = find_font(23, bold=True)
        self.small = find_font(18)
        self.small_bold = find_font(18, bold=True)
        self.axis = find_font(19)
        self.tick = find_font(17)


def make_canvas(width: int, height: int) -> Image.Image:
    return Image.new("RGB", (width, height), BG)


def text_bbox(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int, int, int]:
    return draw.textbbox((0, 0), text, font=font)


def text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = text_bbox(draw, text, font)
    return box[2] - box[0]


def text_height(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = text_bbox(draw, text, font)
    return box[3] - box[1]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word]).strip()
        if not current or text_width(draw, candidate, font) <= max_width:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines or [""]


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int],
    max_width: int,
    line_gap: int = 6,
) -> int:
    x, y = xy
    for line in wrap_text(draw, text, font, max_width):
        draw.text((x, y), line, font=font, fill=fill)
        y += text_height(draw, line, font) + line_gap
    return y


def draw_header(
    draw: ImageDraw.ImageDraw,
    fonts: Fonts,
    title: str,
    subtitle: str,
    meta: str,
    width: int,
) -> int:
    # Titles, explanations, sample metadata and sources belong in the document
    # caption. Keeping them out of the bitmap leaves more space for the data.
    return 28


def draw_footer(draw: ImageDraw.ImageDraw, fonts: Fonts, text: str, width: int, height: int) -> None:
    return None


def save_chart(image: Image.Image, output: Path) -> None:
    image.save(output, format="PNG", dpi=(300, 300), optimize=True)


def add_panel(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int]) -> None:
    draw.rounded_rectangle(box, radius=18, fill=PANEL, outline=GRID, width=1)


def blend(color: tuple[int, int, int], alpha: float, base: tuple[int, int, int] = WHITE) -> tuple[int, int, int]:
    alpha = max(0.0, min(1.0, alpha))
    return tuple(int(base[i] * (1 - alpha) + color[i] * alpha) for i in range(3))


def nice_ticks(max_value: float, count: int = 5) -> list[float]:
    if max_value <= 0:
        return [0, 1]
    raw_step = max_value / count
    magnitude = 10 ** math.floor(math.log10(raw_step))
    residual = raw_step / magnitude
    if residual <= 1:
        step = magnitude
    elif residual <= 2:
        step = 2 * magnitude
    elif residual <= 5:
        step = 5 * magnitude
    else:
        step = 10 * magnitude
    limit = math.ceil(max_value / step) * step
    ticks = []
    value = 0.0
    while value <= limit + step * 0.5:
        ticks.append(value)
        value += step
    return ticks


def fmt_number(value: float) -> str:
    if abs(value - round(value)) < 0.001:
        return str(int(round(value)))
    return f"{value:.1f}"


def chart_meta(data: TechnicalData) -> str:
    students = available_students(data)
    unit_count = len(data.units)
    if data.metadata.get("duration_seconds"):
        duration = to_float(data.metadata["duration_seconds"])
        return f"Vzorka: {len(students)} študentov, {unit_count} projektových jednotiek, beh {duration:.1f} s"
    return f"Vzorka: {len(students)} študentov, {unit_count} projektových jednotiek"


def draw_horizontal_bars(
    rows: Sequence[tuple[str, float, str]],
    output: Path,
    *,
    title: str,
    subtitle: str,
    x_label: str,
    meta: str,
    width: int = 1600,
    height: int = 1000,
    colors: Sequence[tuple[int, int, int]] | None = None,
    footer: str = "",
) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    top = draw_header(draw, fonts, title, subtitle, meta, width)
    panel = (46, top, width - 46, height - 84)
    add_panel(draw, panel)

    if not rows:
        draw.text((90, top + 70), "Nie sú dostupné dáta pre tento graf.", font=fonts.body, fill=MUTED)
        draw_footer(draw, fonts, footer, width, height)
        save_chart(image, output)
        return

    label_left = 86
    chart_left = 430
    chart_right = width - 150
    chart_top = top + 90
    chart_bottom = height - 160
    max_value = max(value for _, value, _ in rows) or 1
    ticks = nice_ticks(max_value)
    axis_max = max(ticks) or max_value

    for tick in ticks:
        x = chart_left + int((tick / axis_max) * (chart_right - chart_left))
        draw.line((x, chart_top - 8, x, chart_bottom), fill=GRID, width=1)
        tick_text = fmt_number(tick)
        draw.text((x - text_width(draw, tick_text, fonts.tick) // 2, chart_bottom + 14), tick_text, font=fonts.tick, fill=SUBTLE)
    draw.line((chart_left, chart_bottom, chart_right, chart_bottom), fill=AXIS, width=1)
    draw.text(
        ((chart_left + chart_right - text_width(draw, x_label, fonts.axis)) // 2, chart_bottom + 46),
        x_label,
        font=fonts.axis,
        fill=MUTED,
    )

    available_height = chart_bottom - chart_top
    gap = 16 if len(rows) <= 8 else 10
    bar_h = max(18, min(54, (available_height - gap * (len(rows) - 1)) // max(1, len(rows))))
    total_rows_h = bar_h * len(rows) + gap * (len(rows) - 1)
    y = chart_top + max(0, (available_height - total_rows_h) // 2)
    palette = colors or [BLUE, CYAN, GREEN, AMBER, PURPLE, SLATE, RED]

    for index, (row_label, value, value_label) in enumerate(rows):
        color = palette[index % len(palette)]
        center_y = y + bar_h // 2
        draw_wrapped(draw, (label_left, y - 2), row_label, fonts.body, TEXT, chart_left - label_left - 30, line_gap=2)
        bar_w = int((value / axis_max) * (chart_right - chart_left))
        draw.rounded_rectangle((chart_left, y, chart_left + max(2, bar_w), y + bar_h), radius=8, fill=color)
        label_text = value_label or fmt_number(value)
        label_x = chart_left + bar_w + 14
        if label_x + text_width(draw, label_text, fonts.body_bold) > width - 65:
            label_x = chart_left + max(8, bar_w - text_width(draw, label_text, fonts.small_bold) - 12)
            label_font = fonts.small_bold
            label_fill = WHITE
        else:
            label_font = fonts.body_bold
            label_fill = TEXT
        draw.text((label_x, center_y - text_height(draw, label_text, label_font) // 2), label_text, font=label_font, fill=label_fill)
        y += bar_h + gap

    draw_footer(draw, fonts, footer, width, height)
    save_chart(image, output)


def draw_vertical_bars(
    rows: Sequence[tuple[str, float, str]],
    output: Path,
    *,
    title: str,
    subtitle: str,
    y_label: str,
    meta: str,
    width: int = 1600,
    height: int = 1000,
    colors: Sequence[tuple[int, int, int]] | None = None,
    footer: str = "",
) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    top = draw_header(draw, fonts, title, subtitle, meta, width)
    panel = (46, top, width - 46, height - 84)
    add_panel(draw, panel)
    if not rows:
        draw.text((90, top + 70), "Nie sú dostupné dáta pre tento graf.", font=fonts.body, fill=MUTED)
        draw_footer(draw, fonts, footer, width, height)
        save_chart(image, output)
        return

    chart_left = 126
    chart_right = width - 86
    chart_top = top + 58
    chart_bottom = height - 235
    max_value = max(value for _, value, _ in rows) or 1
    ticks = nice_ticks(max_value)
    axis_max = max(ticks) or max_value
    for tick in ticks:
        y = chart_bottom - int((tick / axis_max) * (chart_bottom - chart_top))
        draw.line((chart_left, y, chart_right, y), fill=GRID, width=1)
        tick_text = fmt_number(tick)
        draw.text((chart_left - 18 - text_width(draw, tick_text, fonts.tick), y - 9), tick_text, font=fonts.tick, fill=SUBTLE)
    draw.line((chart_left, chart_top, chart_left, chart_bottom), fill=AXIS, width=1)
    draw.line((chart_left, chart_bottom, chart_right, chart_bottom), fill=AXIS, width=1)
    draw.text((chart_left, chart_top - 42), y_label, font=fonts.axis, fill=MUTED)

    palette = colors or [BLUE, CYAN, GREEN, AMBER, PURPLE, SLATE, RED]
    gap = max(26, int((chart_right - chart_left) * 0.02))
    bar_w = max(42, (chart_right - chart_left - gap * (len(rows) + 1)) // max(1, len(rows)))
    x = chart_left + gap
    for index, (row_label, value, value_label) in enumerate(rows):
        color = palette[index % len(palette)]
        bar_h = int((value / axis_max) * (chart_bottom - chart_top))
        y0 = chart_bottom - bar_h
        draw.rounded_rectangle((x, y0, x + bar_w, chart_bottom), radius=8, fill=color)
        label_text = value_label or fmt_number(value)
        value_y = y0 - 34
        value_fill = TEXT
        if value_y < chart_top + 4:
            value_y = y0 + 10
            value_fill = WHITE
        draw.text(
            (x + (bar_w - text_width(draw, label_text, fonts.body_bold)) // 2, value_y),
            label_text,
            font=fonts.body_bold,
            fill=value_fill,
        )
        label_lines = wrap_text(draw, row_label, fonts.axis, bar_w + 30)
        label_y = chart_bottom + 18
        for line in label_lines[:3]:
            draw.text((x + (bar_w - text_width(draw, line, fonts.axis)) // 2, label_y), line, font=fonts.axis, fill=MUTED)
            label_y += 24
        x += bar_w + gap

    draw_footer(draw, fonts, footer, width, height)
    save_chart(image, output)


def draw_legend(
    draw: ImageDraw.ImageDraw,
    fonts: Fonts,
    items: Sequence[tuple[str, tuple[int, int, int]]],
    x: int,
    y: int,
    max_width: int,
) -> int:
    cursor_x = x
    cursor_y = y
    for text, color in items:
        item_w = 26 + text_width(draw, text, fonts.small) + 30
        if cursor_x + item_w > x + max_width:
            cursor_x = x
            cursor_y += 32
        draw.rounded_rectangle((cursor_x, cursor_y + 3, cursor_x + 18, cursor_y + 21), radius=4, fill=color)
        draw.text((cursor_x + 26, cursor_y), text, font=fonts.small, fill=MUTED)
        cursor_x += item_w
    return cursor_y + 30


def draw_stacked_build_by_ecosystem(data: TechnicalData, output: Path, width: int, height: int) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    title = "Build výsledok podľa ekosystému"
    subtitle = "Každá projektová jednotka je zaradená podľa toho, či jej build/check prešiel aspoň v jednom Docker prostredí."
    top = draw_header(draw, fonts, title, subtitle, chart_meta(data), width)
    panel = (46, top, width - 46, height - 84)
    add_panel(draw, panel)
    outcomes = unit_build_outcomes(data)
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for unit in data.units:
        ecosystem = unit.get("ecosystem", "unknown") or "unknown"
        grouped[ecosystem][outcomes.get(unit.get("unit_id", ""), "not_run")] += 1
    rows = sorted(grouped.items(), key=lambda item: sum(item[1].values()), reverse=True)
    if not rows:
        draw.text((90, top + 70), "Nie sú dostupné dáta pre tento graf.", font=fonts.body, fill=MUTED)
        draw_footer(draw, fonts, "Zdroj: technical_project_units.csv + technical_build_matrix.csv", width, height)
        save_chart(image, output)
        return

    legend_y = draw_legend(
        draw,
        fonts,
        [("Build zlyhal", FAIL_COLOR), ("Nespustené / bez vhodného prostredia", NOT_RUN_COLOR), ("Build úspešný", SUCCESS_COLOR)],
        88,
        top + 26,
        width - 170,
    )
    chart_left = 410
    chart_right = width - 130
    chart_top = legend_y + 28
    chart_bottom = height - 165
    max_total = max(sum(counter.values()) for _, counter in rows) or 1
    ticks = nice_ticks(max_total)
    axis_max = max(ticks)
    for tick in ticks:
        x = chart_left + int((tick / axis_max) * (chart_right - chart_left))
        draw.line((x, chart_top - 8, x, chart_bottom), fill=GRID, width=1)
        tick_text = fmt_number(tick)
        draw.text((x - text_width(draw, tick_text, fonts.tick) // 2, chart_bottom + 12), tick_text, font=fonts.tick, fill=SUBTLE)
    draw.text(((chart_left + chart_right - text_width(draw, "Počet projektových jednotiek", fonts.axis)) // 2, chart_bottom + 42), "Počet projektových jednotiek", font=fonts.axis, fill=MUTED)

    available_height = chart_bottom - chart_top
    gap = 18
    bar_h = max(30, min(62, (available_height - gap * (len(rows) - 1)) // max(1, len(rows))))
    y = chart_top + max(0, (available_height - (bar_h * len(rows) + gap * (len(rows) - 1))) // 2)
    colors = {"success": SUCCESS_COLOR, "failed": FAIL_COLOR, "not_run": NOT_RUN_COLOR}
    order = ["failed", "not_run", "success"]
    for ecosystem, counter in rows:
        draw.text((86, y + bar_h // 2 - 13), label(ECOSYSTEM_LABELS, ecosystem), font=fonts.body_bold, fill=TEXT)
        x = chart_left
        total = sum(counter.values()) or 1
        for status in order:
            value = counter.get(status, 0)
            segment_w = int((value / axis_max) * (chart_right - chart_left))
            if value:
                draw.rectangle((x, y, x + max(segment_w, 2), y + bar_h), fill=colors[status])
                if segment_w > 34:
                    txt = str(value)
                    draw.text((x + segment_w // 2 - text_width(draw, txt, fonts.small_bold) // 2, y + bar_h // 2 - 10), txt, font=fonts.small_bold, fill=WHITE)
            x += segment_w
        draw.rounded_rectangle((chart_left, y, chart_right, y + bar_h), radius=8, outline=GRID, width=1)
        total_text = str(total)
        draw.text((chart_right + 18, y + bar_h // 2 - 11), total_text, font=fonts.small, fill=SUBTLE)
        y += bar_h + gap
    draw_footer(draw, fonts, "Zdroj: technical_project_units.csv + technical_build_matrix.csv", width, height)
    save_chart(image, output)


def draw_step_status_heatmap(data: TechnicalData, output: Path, width: int, height: int) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    title = "Kde sa pipeline láme: krok × stav"
    subtitle = "Heatmapa ukazuje počet Docker matrix krokov v jednotlivých stavoch; číslo v bunke je počet krokov."
    top = draw_header(draw, fonts, title, subtitle, chart_meta(data), width)
    panel = (46, top, width - 46, height - 84)
    add_panel(draw, panel)
    rows_source = data.matrix or data.execution
    steps_order = ["install", "build", "lint", "test", "runtime", "security_audit"]
    statuses_order = ["failed", "tool_missing", "not_run", "success"]
    counts = Counter((row.get("step", ""), row.get("status", "")) for row in rows_source)
    observed_steps = [step for step in steps_order if any(counts.get((step, status), 0) for status in statuses_order)]
    observed_steps += sorted({step for step, _ in counts if step not in observed_steps and step})
    max_count = max(counts.values()) if counts else 1
    if not observed_steps:
        draw.text((90, top + 70), "Nie sú dostupné dáta pre tento graf.", font=fonts.body, fill=MUTED)
        draw_footer(draw, fonts, "Zdroj: technical_build_matrix.csv alebo technical_execution_results.csv", width, height)
        save_chart(image, output)
        return

    table_left = 330
    table_top = top + 92
    cell_w = (width - table_left - 120) // len(statuses_order)
    cell_h = min(92, max(58, (height - table_top - 180) // len(observed_steps)))
    status_colors = {"success": SUCCESS_COLOR, "failed": FAIL_COLOR, "not_run": NOT_RUN_COLOR, "tool_missing": TOOL_MISSING_COLOR}

    draw.text((92, table_top - 60), "Krok", font=fonts.body_bold, fill=TEXT)
    for col, status in enumerate(statuses_order):
        x = table_left + col * cell_w
        header = label(STATUS_LABELS, status)
        draw_wrapped(draw, (x + 10, table_top - 70), header, fonts.small_bold, TEXT, cell_w - 20)
    for row_index, step in enumerate(observed_steps):
        y = table_top + row_index * cell_h
        step_name = label(STEP_LABELS, step)
        draw_wrapped(draw, (92, y + 20), step_name, fonts.body_bold, TEXT, table_left - 120, line_gap=2)
        for col, status in enumerate(statuses_order):
            value = counts.get((step, status), 0)
            alpha = 0.15 + 0.75 * (value / max_count if max_count else 0)
            fill = blend(status_colors.get(status, SLATE), alpha if value else 0.08)
            x = table_left + col * cell_w
            draw.rectangle((x, y, x + cell_w - 8, y + cell_h - 8), fill=fill, outline=WHITE)
            txt = str(value)
            font = fonts.body_bold if value else fonts.body
            draw.text(
                (x + (cell_w - 8 - text_width(draw, txt, font)) // 2, y + (cell_h - 8 - text_height(draw, txt, font)) // 2),
                txt,
                font=font,
                fill=TEXT if alpha < 0.65 else WHITE,
            )
    draw.text((table_left, height - 142), "Stav kroku", font=fonts.axis, fill=MUTED)
    draw_footer(draw, fonts, "Zdroj: technical_build_matrix.csv alebo technical_execution_results.csv", width, height)
    save_chart(image, output)


def draw_student_profile(data: TechnicalData, output: Path, width: int, base_height: int, max_students: int) -> None:
    students = available_students(data)
    unit_counter = Counter(row.get("student_id", "") for row in data.units if row.get("student_id"))
    execution_source = data.matrix or data.execution
    build_success_counter: Counter[str] = Counter()
    runtime_success_counter: Counter[str] = Counter()
    for step, target in (("build", build_success_counter), ("runtime", runtime_success_counter)):
        seen: set[tuple[str, str]] = set()
        for row in execution_source:
            if row.get("step") == step and row.get("status") == "success":
                key = (row.get("student_id", ""), row.get("unit_id", ""))
                if key[0] and key not in seen:
                    target[key[0]] += 1
                    seen.add(key)
    security_counter = Counter(row.get("student_id", "") for row in data.security if row.get("student_id"))
    rows = []
    for student in students:
        rows.append(
            (
                student,
                unit_counter.get(student, 0),
                build_success_counter.get(student, 0),
                runtime_success_counter.get(student, 0),
                security_counter.get(student, 0),
            )
        )
    rows.sort(key=lambda item: (item[1] + item[4], item[1], item[4], item[0]), reverse=True)
    limited = rows[:max_students]
    height = max(base_height, 260 + len(limited) * 58 + 130)
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    omitted = len(rows) - len(limited)
    subtitle = "Porovnanie jednotiek, úspešných buildov, runtime smoke a security signálov na úrovni študenta."
    if omitted > 0:
        subtitle += f" Zobrazených je {len(limited)} najvýraznejších študentov, {omitted} ďalších je skrytých."
    top = draw_header(draw, fonts, "Profil študentov podľa technických signálov", subtitle, chart_meta(data), width)
    panel = (46, top, width - 46, height - 84)
    add_panel(draw, panel)
    if not limited:
        draw.text((90, top + 70), "Nie sú dostupné dáta pre tento graf.", font=fonts.body, fill=MUTED)
        draw_footer(draw, fonts, "Zdroj: technical_artifact_summary.csv + technical_build_matrix.csv + technical_security_findings.csv", width, height)
        save_chart(image, output)
        return
    legend_y = draw_legend(
        draw,
        fonts,
        [
            ("Detegované jednotky", BLUE),
            ("Build úspešný", SUCCESS_COLOR),
            ("Runtime smoke úspešný", CYAN),
            ("Security nálezy", SECURITY_COLOR),
        ],
        90,
        top + 28,
        width - 180,
    )
    chart_left = 360
    chart_right = width - 112
    chart_top = legend_y + 20
    max_value = max(max(item[1:]) for item in limited) or 1
    ticks = nice_ticks(max_value)
    axis_max = max(ticks)
    chart_bottom = height - 165
    for tick in ticks:
        x = chart_left + int((tick / axis_max) * (chart_right - chart_left))
        draw.line((x, chart_top - 8, x, chart_bottom), fill=GRID, width=1)
        tick_text = fmt_number(tick)
        draw.text((x - text_width(draw, tick_text, fonts.tick) // 2, chart_bottom + 12), tick_text, font=fonts.tick, fill=SUBTLE)
    draw.text(((chart_left + chart_right - text_width(draw, "Počet signálov / jednotiek", fonts.axis)) // 2, chart_bottom + 42), "Počet signálov / jednotiek", font=fonts.axis, fill=MUTED)
    colors = [BLUE, SUCCESS_COLOR, CYAN, SECURITY_COLOR]
    row_h = max(44, min(60, (chart_bottom - chart_top) // len(limited)))
    bar_h = 9
    for row_index, item in enumerate(limited):
        student, *values = item
        y = chart_top + row_index * row_h + 4
        draw.text((90, y + 11), student, font=fonts.body_bold, fill=TEXT)
        for metric_index, value in enumerate(values):
            by = y + metric_index * (bar_h + 2)
            bar_w = int((value / axis_max) * (chart_right - chart_left))
            draw.rounded_rectangle((chart_left, by, chart_left + max(2, bar_w), by + bar_h), radius=4, fill=colors[metric_index])
            if value:
                draw.text((chart_left + bar_w + 8, by - 5), str(value), font=fonts.tick, fill=SUBTLE)
        draw.line((86, y + row_h - 4, chart_right, y + row_h - 4), fill=(241, 245, 249), width=1)
    draw_footer(draw, fonts, "Zdroj: technical_artifact_summary.csv + technical_build_matrix.csv + technical_security_findings.csv", width, height)
    save_chart(image, output)


def draw_scatter_code_vs_tests(data: TechnicalData, output: Path, width: int, height: int) -> None:
    fonts = Fonts()
    image = make_canvas(width, height)
    draw = ImageDraw.Draw(image)
    title = "Testovateľnosť voči veľkosti kódu"
    subtitle = "Každý bod je projektová jednotka: os X ukazuje zdrojové LOC, os Y počet testovacích súborov, farba build výsledok."
    top = draw_header(draw, fonts, title, subtitle, chart_meta(data), width)
    panel = (46, top, width - 46, height - 84)
    add_panel(draw, panel)
    outcomes = unit_build_outcomes(data)
    points = []
    for row in data.quality:
        unit_id = row.get("unit_id", "")
        loc = to_float(row.get("total_source_loc"))
        tests = to_float(row.get("test_file_count"))
        points.append((unit_id, loc, tests, outcomes.get(unit_id, "not_run")))
    if not points:
        draw.text((90, top + 70), "Nie sú dostupné dáta pre tento graf.", font=fonts.body, fill=MUTED)
        draw_footer(draw, fonts, "Zdroj: technical_code_quality.csv + technical_build_matrix.csv", width, height)
        save_chart(image, output)
        return
    legend_y = draw_legend(
        draw,
        fonts,
        [("Build zlyhal", FAIL_COLOR), ("Nespustené", NOT_RUN_COLOR), ("Build úspešný", SUCCESS_COLOR)],
        94,
        top + 20,
        width - 188,
    )
    chart_left = 150
    chart_right = width - 105
    chart_top = legend_y + 40
    chart_bottom = height - 170
    max_x = max(loc for _, loc, _, _ in points) or 1
    max_y = max(tests for _, _, tests, _ in points) or 1
    x_ticks = nice_ticks(max_x, count=6)
    y_ticks = nice_ticks(max_y, count=5)
    x_max = max(x_ticks) or max_x
    y_max = max(y_ticks) or max_y
    for tick in x_ticks:
        x = chart_left + int((tick / x_max) * (chart_right - chart_left))
        draw.line((x, chart_top, x, chart_bottom), fill=GRID, width=1)
        text = fmt_number(tick)
        draw.text((x - text_width(draw, text, fonts.tick) // 2, chart_bottom + 14), text, font=fonts.tick, fill=SUBTLE)
    for tick in y_ticks:
        y = chart_bottom - int((tick / y_max) * (chart_bottom - chart_top))
        draw.line((chart_left, y, chart_right, y), fill=GRID, width=1)
        text = fmt_number(tick)
        draw.text((chart_left - 18 - text_width(draw, text, fonts.tick), y - 9), text, font=fonts.tick, fill=SUBTLE)
    draw.line((chart_left, chart_bottom, chart_right, chart_bottom), fill=AXIS, width=1)
    draw.line((chart_left, chart_top, chart_left, chart_bottom), fill=AXIS, width=1)
    draw.text(((chart_left + chart_right - text_width(draw, "Zdrojové riadky kódu (LOC)", fonts.axis)) // 2, chart_bottom + 48), "Zdrojové riadky kódu (LOC)", font=fonts.axis, fill=MUTED)
    draw.text((66, chart_top - 34), "Počet testovacích súborov", font=fonts.axis, fill=MUTED)
    colors = {"success": SUCCESS_COLOR, "failed": FAIL_COLOR, "not_run": NOT_RUN_COLOR}
    for unit_id, loc, tests, outcome in points:
        x = chart_left + int((loc / x_max) * (chart_right - chart_left))
        y = chart_bottom - int((tests / y_max) * (chart_bottom - chart_top))
        radius = 8 if outcome == "success" else 7
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=colors.get(outcome, SLATE), outline=WHITE, width=2)
    outliers = sorted(points, key=lambda item: (item[2], item[1]), reverse=True)[:6]
    for unit_id, loc, tests, outcome in outliers:
        if not unit_id:
            continue
        x = chart_left + int((loc / x_max) * (chart_right - chart_left))
        y = chart_bottom - int((tests / y_max) * (chart_bottom - chart_top))
        label_text = unit_id[:24]
        draw.text((min(x + 12, chart_right - 170), max(chart_top, y - 11)), label_text, font=fonts.tick, fill=MUTED)
    draw_footer(draw, fonts, "Zdroj: technical_code_quality.csv + technical_build_matrix.csv", width, height)
    save_chart(image, output)


def generate_funnel(data: TechnicalData, output: Path, width: int, height: int) -> ChartInfo:
    execution_source = data.matrix or data.execution
    unit_count = len(data.units)
    build_config = sum(1 for row in data.units if yes(row.get("has_build_config")))
    build_attempted = count_units_with_step(execution_source, "build", attempted=True)
    build_success = count_units_with_step(execution_source, "build", status="success")
    runtime_success = count_units_with_step(execution_source, "runtime", status="success")
    test_success = count_units_with_step(execution_source, "test", status="success")
    lint_success = count_units_with_step(execution_source, "lint", status="success")

    def pct(value: int, denom: int = unit_count) -> str:
        return "0.0%" if denom == 0 else f"{value / denom * 100:.1f}%"

    rows = [
        ("Detegované projektové jednotky", unit_count, f"{unit_count}"),
        ("Majú build/check konfiguráciu", build_config, f"{build_config} ({pct(build_config)})"),
        ("Build/check reálne spustený", build_attempted, f"{build_attempted} ({pct(build_attempted)})"),
        ("Build/check úspešný aspoň raz", build_success, f"{build_success} ({pct(build_success)})"),
        ("Runtime smoke úspešný", runtime_success, f"{runtime_success} ({pct(runtime_success)})"),
        ("Testy úspešné", test_success, f"{test_success} ({pct(test_success)})"),
        ("Lint úspešný", lint_success, f"{lint_success} ({pct(lint_success)})"),
    ]
    draw_horizontal_bars(
        rows,
        output,
        title="Od detekcie projektu po úspešné overenie",
        subtitle="Funnel ukazuje, koľko projektových jednotiek sa dostalo z detekcie až po úspešný build, runtime smoke, testy a lint.",
        x_label="Počet projektových jednotiek",
        meta=chart_meta(data),
        width=width,
        height=height,
        colors=[SLATE, BLUE, CYAN, GREEN, AMBER, PURPLE, (14, 165, 233)],
        footer="Zdroj: technical_project_units.csv + technical_build_matrix.csv",
    )
    return ChartInfo(
        output.name,
        "Od detekcie projektu po úspešné overenie",
        "Najlepšie ukazuje metodický posun: už nerozlišujeme iba, či existuje konfigurácia, ale aj či sa reálne podarila spustiť v štandardizovanom kontajneri.",
    )


def generate_ecosystem_outcome(data: TechnicalData, output: Path, width: int, height: int) -> ChartInfo:
    draw_stacked_build_by_ecosystem(data, output, width, height)
    return ChartInfo(
        output.name,
        "Build výsledok podľa ekosystému",
        "Porovnáva stacky medzi sebou. Na standupe sa hodí na vysvetlenie, že úspešnosť nie je jednotná naprieč Node, .NET, Python, Java/Maven a Compose jednotkami.",
    )


def generate_failure_categories(data: TechnicalData, output: Path, width: int, height: int) -> ChartInfo:
    source = data.matrix or data.execution
    counter = Counter(
        row.get("failure_category", "")
        for row in source
        if row.get("failure_category") not in {"", "none", None} and row.get("status") not in {"success", "not_run"}
    )
    top = counter.most_common(10)
    rows = [(label(FAILURE_LABELS, key), count, str(count)) for key, count in top]
    draw_horizontal_bars(
        rows,
        output,
        title="Najčastejšie technické zlyhania v Docker matrixe",
        subtitle="Normalizované kategórie zlyhaní ukazujú, čo najčastejšie bráni úspešnému buildu, testom, runtime smoke alebo dependency auditu.",
        x_label="Počet krokov so zlyhaním",
        meta=chart_meta(data),
        width=width,
        height=height,
        colors=[RED, AMBER, PURPLE, BLUE, CYAN, SLATE],
        footer="Zdroj: technical_build_matrix.csv alebo technical_execution_results.csv",
    )
    return ChartInfo(
        output.name,
        "Najčastejšie technické zlyhania",
        "Dáva učiteľom rýchly prehľad, či dominujú chýbajúce lokálne nástroje, dependency problémy, typové chyby, testy alebo bezpečnostný audit.",
    )


def generate_step_heatmap(data: TechnicalData, output: Path, width: int, height: int) -> ChartInfo:
    draw_step_status_heatmap(data, output, width, height)
    return ChartInfo(
        output.name,
        "Krok × stav heatmapa",
        "Kompaktná mapa celej execution pipeline: inštalácia, build, lint, test, runtime a dependency audit.",
    )


def generate_student_profile(data: TechnicalData, output: Path, width: int, height: int, max_students: int) -> ChartInfo:
    draw_student_profile(data, output, width, height, max_students)
    return ChartInfo(
        output.name,
        "Profil študentov podľa technických signálov",
        "Ukazuje, ktorí študenti majú viac jednotiek, úspešné build/runtime kroky alebo bezpečnostné nálezy. Pri celej kohorte zobrazí len najvýraznejších.",
    )


def generate_docker_readiness(data: TechnicalData, output: Path, width: int, height: int) -> ChartInfo:
    unit_count = len(data.units)
    dockerfile_present = sum(1 for row in data.docker if yes(row.get("dockerfile_present")))
    compose_present = sum(1 for row in data.docker if yes(row.get("docker_compose_present")))
    compose_success = sum(1 for row in data.docker if row.get("compose_check_status") == "success")
    matrix_attempted = sum(1 for row in data.docker if yes(row.get("container_matrix_attempted")))
    matrix_success = sum(1 for row in data.docker if to_int(row.get("container_matrix_success_count")) > 0)
    build_config = sum(1 for row in data.units if yes(row.get("has_build_config")))

    def pct(value: int) -> str:
        return "0.0%" if unit_count == 0 else f"{value / unit_count * 100:.1f}%"

    rows = [
        ("Build/check konfigurácia", build_config, f"{build_config} ({pct(build_config)})"),
        ("Dockerfile detegovaný", dockerfile_present, f"{dockerfile_present} ({pct(dockerfile_present)})"),
        ("Compose súbor detegovaný", compose_present, f"{compose_present} ({pct(compose_present)})"),
        ("Compose config úspešný", compose_success, f"{compose_success} ({pct(compose_success)})"),
        ("Matrix spustený", matrix_attempted, f"{matrix_attempted} ({pct(matrix_attempted)})"),
        ("Matrix build úspešný", matrix_success, f"{matrix_success} ({pct(matrix_success)})"),
    ]
    draw_vertical_bars(
        rows,
        output,
        title="Docker pripravenosť vs. štandardizovaný build matrix",
        subtitle="Graf oddeľuje infraštruktúrne signály Dockerfile/Compose od reálneho úspechu v jednotnom kontajnerovom matrixe.",
        y_label="Počet projektových jednotiek",
        meta=chart_meta(data),
        width=width,
        height=height,
        colors=[BLUE, SLATE, CYAN, GREEN, AMBER, PURPLE],
        footer="Zdroj: technical_project_units.csv + technical_docker_environment_analysis.csv",
    )
    return ChartInfo(
        output.name,
        "Docker pripravenosť vs. matrix",
        "Dobré na vysvetlenie, že Dockerfile/Compose prítomnosť je iba pripravenosť, kým matrix success je reálne technické overenie.",
    )


def generate_code_vs_tests(data: TechnicalData, output: Path, width: int, height: int) -> ChartInfo:
    draw_scatter_code_vs_tests(data, output, width, height)
    return ChartInfo(
        output.name,
        "Testovateľnosť voči veľkosti kódu",
        "Scatter plot hľadá vzťah medzi veľkosťou kódu, počtom testovacích súborov a build výsledkom.",
    )


def write_index(output_dir: Path, data: TechnicalData, charts: Sequence[ChartInfo], command_hint: str) -> None:
    students = available_students(data)
    unit_count = len(data.units)
    execution_source = data.matrix or data.execution
    build_success = count_units_with_step(execution_source, "build", status="success")
    build_attempted = count_units_with_step(execution_source, "build", attempted=True)
    failure_counter = Counter(
        row.get("failure_category", "")
        for row in execution_source
        if row.get("failure_category") not in {"", "none", None} and row.get("status") not in {"success", "not_run"}
    )
    top_failure = failure_counter.most_common(1)
    lines = [
        "# Technické grafy z CSV výstupov",
        "",
        "Tento adresár obsahuje opakovateľne generované PNG grafy z technickej analýzy artefaktov.",
        "",
        "## Ako regenerovať",
        "",
        "```bash",
        command_hint,
        "```",
        "",
        "## Rýchly súhrn dát",
        f"- Študenti vo vzorke: {len(students)}.",
        f"- Detegované projektové jednotky: {unit_count}.",
        f"- Build/check spustený: {build_attempted}; úspešný aspoň raz: {build_success}.",
        f"- Security nálezy: {len(data.security)} redaktovaných záznamov.",
    ]
    if top_failure:
        lines.append(f"- Najčastejšia kategória zlyhania: {label(FAILURE_LABELS, top_failure[0][0])} ({top_failure[0][1]} krokov).")
    lines.extend(["", "## Grafy"])
    for chart in charts:
        lines.extend(
            [
                "",
                f"### {chart.title}",
                f"![{chart.title}]({chart.filename})",
                "",
                chart.description,
            ]
        )
    lines.extend(
        [
            "",
            "## Poznámka k interpretácii",
            "",
            "Grafy zobrazujú technické signály z finálnych `artifacts/`. Security grafy kombinujú statický scan a dependency audit; nejde o dynamický penetračný test bežiacej aplikácie. Runtime smoke znamená iba krátke overenie, že proces nespadol okamžite.",
            "",
        ]
    )
    (output_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir) if args.output_dir else input_dir / "charts"
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    data = load_data(input_dir)

    if not any([data.units, data.execution, data.matrix, data.docker, data.quality, data.security, data.summary]):
        raise SystemExit(f"No technical CSV outputs found in {data.source_dir}")

    width = max(1100, args.width)
    height = max(780, args.height)
    charts = [
        generate_funnel(data, output_dir / "01_execution_funnel.png", width, height),
        generate_ecosystem_outcome(data, output_dir / "02_build_outcome_by_ecosystem.png", width, height),
        generate_failure_categories(data, output_dir / "03_top_failure_categories.png", width, height),
        generate_step_heatmap(data, output_dir / "04_step_status_heatmap.png", width, height),
        generate_student_profile(data, output_dir / "05_student_technical_profile.png", width, height, args.max_students),
        generate_docker_readiness(data, output_dir / "06_docker_readiness_matrix.png", width, height),
        generate_code_vs_tests(data, output_dir / "07_code_size_vs_tests.png", width, height),
    ]
    command_hint = (
        f"{sys.executable} -m analysis.generate_technical_charts "
        f"--input-dir {data.input_dir} --output-dir {output_dir}"
    )
    write_index(output_dir, data, charts, command_hint)
    print(f"Generated {len(charts)} charts in {output_dir}")
    for chart in charts:
        print(f"- {output_dir / chart.filename}")


if __name__ == "__main__":
    main()
