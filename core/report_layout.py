"""Typography and table layout shared by the PDF and DOCX report writers.

Every report page is A4 portrait and set in Times New Roman. Tables use a
booktabs-style look (strong top/bottom rules, a tinted header band, hairline
row separators, no vertical lines). A table that is too wide for the portrait
text block is never moved to a landscape page: its columns are split into
consecutive groups that each repeat the identifying first column.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Sequence

REPORT_FONT_FAMILY = "Times New Roman"

# Palette (hex without '#', shared by both writers).
INK = "1A1A1A"
HEADING_INK = "1F3A5F"
MUTED_INK = "5B6470"
RULE_STRONG = "1F2937"
RULE_HAIRLINE = "D5DAE1"
HEADER_FILL = "E9EEF4"
ZEBRA_FILL = "F7F9FB"

# Cell padding (points) on each side, used by the width planner and both writers.
CELL_PAD_X = 4.0
CELL_PAD_Y = 2.5

# Beyond this many columns a table is split even when the text would fit;
# narrower columns than this read as a wall of wrapped fragments.
MAX_COLUMNS_PER_GROUP = 7
SQUEEZE_COLUMN_LIMIT = 5

_WINDOWS_FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

# (regular, bold, italic, bold-italic) — Times New Roman first, then the
# metric-compatible Liberation Serif shipped in the Docker image (fonts-liberation).
_PDF_FONT_CANDIDATES: tuple[tuple[str, tuple[str, str, str, str]], ...] = (
    (
        "TimesNewRoman",
        tuple(os.path.join(_WINDOWS_FONT_DIR, name) for name in ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")),
    ),
    (
        "TimesNewRoman",
        tuple(
            f"/usr/share/fonts/truetype/msttcorefonts/{name}"
            for name in ("Times_New_Roman.ttf", "Times_New_Roman_Bold.ttf", "Times_New_Roman_Italic.ttf", "Times_New_Roman_Bold_Italic.ttf")
        ),
    ),
    (
        "TimesNewRoman",
        tuple(
            f"/Library/Fonts/{name}"
            for name in ("Times New Roman.ttf", "Times New Roman Bold.ttf", "Times New Roman Italic.ttf", "Times New Roman Bold Italic.ttf")
        ),
    ),
    (
        "LiberationSerif",
        tuple(
            f"/usr/share/fonts/truetype/liberation/{name}"
            for name in (
                "LiberationSerif-Regular.ttf",
                "LiberationSerif-Bold.ttf",
                "LiberationSerif-Italic.ttf",
                "LiberationSerif-BoldItalic.ttf",
            )
        ),
    ),
)


@dataclass(frozen=True)
class PdfFonts:
    regular: str
    bold: str
    italic: str
    bold_italic: str


_BUILTIN_TIMES = PdfFonts("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic")
_registered_pdf_fonts: PdfFonts | None = None


def register_pdf_fonts() -> PdfFonts:
    """Register a Times New Roman family with reportlab and return its face names.

    Falls back to Liberation Serif (metric-compatible), then matplotlib's DejaVu
    Serif, and finally to the built-in Type 1 Times, which lacks subscript
    digits and Turkish letters.
    """
    global _registered_pdf_fonts
    if _registered_pdf_fonts is not None:
        return _registered_pdf_fonts

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = list(_PDF_FONT_CANDIDATES)
    fallback = _matplotlib_serif_candidate()
    if fallback is not None:
        candidates.append(fallback)
    for family, paths in candidates:
        if not all(os.path.exists(path) for path in paths):
            continue
        faces = PdfFonts(family, f"{family}-Bold", f"{family}-Italic", f"{family}-BoldItalic")
        try:
            for face, path in zip((faces.regular, faces.bold, faces.italic, faces.bold_italic), paths):
                if face not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(face, path))
            pdfmetrics.registerFontFamily(
                faces.regular,
                normal=faces.regular,
                bold=faces.bold,
                italic=faces.italic,
                boldItalic=faces.bold_italic,
            )
        except Exception:
            continue
        _registered_pdf_fonts = faces
        return faces

    _registered_pdf_fonts = _BUILTIN_TIMES
    return _BUILTIN_TIMES


def _matplotlib_serif_candidate() -> tuple[str, tuple[str, str, str, str]] | None:
    """DejaVu Serif bundled with matplotlib: a last Unicode-capable serif for bare CI hosts."""
    try:
        import matplotlib

        font_dir = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
    except Exception:
        return None
    names = ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSerif-Italic.ttf", "DejaVuSerif-BoldItalic.ttf")
    return ("DejaVuSerif", tuple(os.path.join(font_dir, name) for name in names))


def text_width(text: str, size: float, *, bold: bool = False) -> float:
    """Width of ``text`` in points when set in the report face."""
    if not text:
        return 0.0
    try:
        from reportlab.pdfbase.pdfmetrics import stringWidth

        faces = register_pdf_fonts()
        return float(stringWidth(text, faces.bold if bold else faces.regular, size))
    except Exception:
        # Times averages roughly half an em per character.
        return len(text) * size * (0.55 if bold else 0.5)


# --- Header wording -----------------------------------------------------------------

_UNIT_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("_percent", "(%)"),
    ("_pct", "(%)"),
    ("_celsius", "(°C)"),
    ("_c", "(°C)"),
    ("_k", "(K)"),
    ("_mg", "(mg)"),
    ("_deg", "(°)"),
    ("_nm", "(nm)"),
    ("_cm1", "(cm⁻¹)"),
)
_ACRONYMS = {"id", "dtg", "tga", "dsc", "dta", "xrd", "ftir", "uv", "vis", "fwhm", "doi", "url", "utc", "cif", "hkl"}
_SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "per", "the", "to", "vs", "via", "with"}
_SNAKE_HEADER = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)+$")


def humanize_header(header: Any) -> str:
    """Turn machine keys such as ``onset_temperature`` into ``Onset Temperature``.

    Headers that are already reader-facing (contain spaces or capitals) are
    returned untouched, so curated labels like ``Mass Loss (%)`` survive.
    """
    text = str(header or "").strip()
    if not _SNAKE_HEADER.match(text):
        return text
    unit = ""
    for suffix, label in _UNIT_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)]
            unit = label
            break
    words = [word for word in text.split("_") if word]
    rendered: list[str] = []
    for index, word in enumerate(words):
        if word in _ACRONYMS:
            rendered.append(word.upper())
        elif index > 0 and word in _SMALL_WORDS:
            rendered.append(word)
        else:
            rendered.append(word[:1].upper() + word[1:])
    label = " ".join(rendered)
    return f"{label} {unit}".strip()


def title_case(text: str) -> str:
    """Headline-style capitalisation that leaves acronyms, formulas and file names alone."""
    words = str(text or "").split(" ")
    output: list[str] = []
    for index, word in enumerate(words):
        bare = word.strip("()[]:,;")
        if not bare or not bare.isalpha() or not bare.islower():
            output.append(word)
            continue
        if 0 < index < len(words) - 1 and bare in _SMALL_WORDS:
            output.append(word)
            continue
        output.append(word.replace(bare, bare[:1].upper() + bare[1:], 1))
    return " ".join(output)


# --- Column planning ------------------------------------------------------------------

_NUMERIC_CELL = re.compile(r"^[-+±]?(?:\d+(?:[.,]\d+)?|\.\d+)(?:[eE][-+]?\d+)?\s*%?$")
_MISSING_CELL = {"", "n/a", "na", "—", "-", "not recorded", "none"}


def is_numeric_column(values: Sequence[str]) -> bool:
    seen_number = False
    for value in values:
        cleaned = str(value or "").strip()
        if cleaned.lower() in _MISSING_CELL:
            continue
        if not _NUMERIC_CELL.match(cleaned):
            return False
        seen_number = True
    return seen_number


@dataclass(frozen=True)
class ColumnGroup:
    """A slice of a table's columns laid out to fit one portrait text width."""

    columns: tuple[int, ...]
    widths: tuple[float, ...]


def _column_extents(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    body_size: float,
    header_size: float,
    available_width: float,
    measure: Callable[..., float],
) -> tuple[list[float], list[float]]:
    """Per column: (narrowest width without breaking a word, comfortable one-line width)."""
    pad = 2 * CELL_PAD_X
    longest_word_cap = available_width * 0.22
    natural_cap = available_width * 0.62
    minimums: list[float] = []
    naturals: list[float] = []
    sample = list(rows[:60])
    for index, header in enumerate(headers):
        header_text = str(header or "")
        min_word = max((measure(word, header_size, bold=True) for word in header_text.split()), default=0.0)
        natural = measure(header_text, header_size, bold=True)
        for row in sample:
            if index >= len(row):
                continue
            cell = str(row[index] or "")
            natural = max(natural, measure(cell, body_size))
            for word in cell.split():
                min_word = max(min_word, measure(word, body_size))
        minimum = min(min_word, longest_word_cap) + pad
        minimums.append(max(minimum, 28.0))
        naturals.append(max(min(natural + pad, natural_cap), minimums[-1]))
    return minimums, naturals


def _distribute(minimums: list[float], naturals: list[float], available_width: float) -> tuple[float, ...]:
    total_natural = sum(naturals)
    if total_natural <= available_width:
        # Everything fits on one line: fill the text block in proportion to content.
        scale = available_width / total_natural if total_natural else 1.0
        return tuple(width * scale for width in naturals)
    # Share the width by content volume, but keep every column at least as wide as
    # its longest word (so "Analysis" never breaks mid-word). When even those floors
    # do not fit, they are relaxed to a fifth of the width and long tokens wrap.
    floors = list(minimums) if sum(minimums) <= available_width else [min(m, available_width * 0.2) for m in minimums]
    if sum(floors) >= available_width:
        return tuple(available_width * floor / sum(floors) for floor in floors)
    widths = [available_width * natural / total_natural for natural in naturals]
    for _ in range(len(widths)):
        short = [index for index, width in enumerate(widths) if width < floors[index] - 0.01]
        if not short:
            break
        deficit = sum(floors[index] - widths[index] for index in short)
        for index in short:
            widths[index] = floors[index]
        donors = [index for index in range(len(widths)) if index not in short and widths[index] > floors[index]]
        spare = sum(widths[index] - floors[index] for index in donors)
        for index in donors:
            widths[index] -= deficit * (widths[index] - floors[index]) / spare
    return tuple(widths)


def plan_table_columns(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    available_width: float,
    body_size: float,
    header_size: float | None = None,
    max_columns: int = MAX_COLUMNS_PER_GROUP,
    measure: Callable[..., float] = text_width,
) -> list[ColumnGroup]:
    """Fit a table into ``available_width`` points, splitting columns when needed.

    Returns one group when the whole table fits. Otherwise the first column is
    treated as the row identifier and repeated at the start of every group.
    """
    count = len(headers)
    if count == 0:
        return []
    header_size = header_size or body_size
    minimums, naturals = _column_extents(
        headers,
        rows,
        body_size=body_size,
        header_size=header_size,
        available_width=available_width,
        measure=measure,
    )
    # Narrow narrative tables (up to five columns) read better squeezed, with long
    # tokens soft-broken, than scattered across parts.
    squeezable = count <= SQUEEZE_COLUMN_LIMIT and sum(minimums) <= available_width * 1.6
    if count <= max_columns and (sum(minimums) <= available_width or squeezable):
        return [ColumnGroup(tuple(range(count)), _distribute(minimums, naturals, available_width))]

    key_width = min(minimums[0], available_width * 0.3)
    groups: list[list[int]] = []
    current: list[int] = [0]
    used = key_width
    for index in range(1, count):
        fits = used + minimums[index] <= available_width and len(current) < max_columns
        if not fits and len(current) > 1:
            groups.append(current)
            current = [0]
            used = key_width
        current.append(index)
        used += minimums[index]
    groups.append(current)

    planned: list[ColumnGroup] = []
    for group in groups:
        group_min = [key_width if column == 0 else minimums[column] for column in group]
        group_nat = [max(naturals[column], group_min[pos]) for pos, column in enumerate(group)]
        if group[0] == 0:
            group_nat[0] = min(group_nat[0], available_width * 0.3)
        planned.append(ColumnGroup(tuple(group), _distribute(group_min, group_nat, available_width)))
    return planned


def keeps_together(rows: Sequence[Sequence[str]], *, max_rows: int = 9, max_cell_chars: int = 90) -> bool:
    """Whether a table is short enough to move to the next page whole instead of splitting."""
    return len(rows) <= max_rows and all(len(str(cell or "")) <= max_cell_chars for row in rows for cell in row)


def soft_break_chunk(column_width: float, size: float) -> int:
    """Characters that fit on one line of a column, for breaking unspaced tokens (hashes, IDs)."""
    inner = max(column_width - 2 * CELL_PAD_X, 12.0)
    return max(6, int(inner / (size * 0.58)))


PRODUCT_NAME = "AxisBench"

# Titles the product writes (or wrote, before it was renamed) as its own
# default. Saved workspaces and the branding form carry them, so they are
# treated as "no title chosen".
_DEFAULT_REPORT_TITLES = frozenset(
    {
        "materialscope professional report",
        "materialscope scientific report",
        "materialscope report",
        "axisbench professional report",
        "axisbench profesyonel rapor",
        "axisbench scientific report",
        "axisbench report",
    }
)


def is_default_report_title(title: Any) -> bool:
    """True when ``title`` is empty or one of the product's own default titles."""
    token = str(title or "").strip().lower()
    return not token or token in _DEFAULT_REPORT_TITLES


def shows_product_mark(branding) -> bool:
    """Whether the report names the product.

    The export route sets ``branding["product_mark"]`` from the caller's plan:
    Free reports carry the name, paid plans export without it. Callers that do
    not say (desktop, direct use) keep the name.
    """
    return bool((branding or {}).get("product_mark", True))


def resolve_report_title(branding, default: str) -> str:
    """The user's report title, or ``default`` when none was deliberately set.

    ``default`` starts with the product name; it is dropped for reports that
    do not carry the product mark.
    """
    title = str((branding or {}).get("report_title") or "").strip()
    if not is_default_report_title(title):
        return title
    if shows_product_mark(branding):
        return default
    return default.removeprefix(f"{PRODUCT_NAME} ")


# Day-month-year is the default; month-day-year is the United States order.
REPORT_DATE_FORMATS = {"dmy": "%d.%m.%Y", "mdy": "%m/%d/%Y", "iso": "%Y-%m-%d"}
DEFAULT_REPORT_DATE_FORMAT = "dmy"


def normalize_report_date_format(value: Any) -> str:
    token = str(value or "").strip().lower()
    return token if token in REPORT_DATE_FORMATS else DEFAULT_REPORT_DATE_FORMAT


def format_report_date(day, date_format: Any = None) -> str:
    """``day`` (a ``date`` or ``datetime``) in the report's chosen date order."""
    return day.strftime(REPORT_DATE_FORMATS[normalize_report_date_format(date_format)])
