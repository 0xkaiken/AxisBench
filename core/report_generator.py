"""Report generation for normalized MaterialScope result records."""

from __future__ import annotations

import csv
import io
import datetime
import os
import re
from typing import Any, Mapping, Optional, Union
from zoneinfo import ZoneInfo

from core.batch_runner import normalize_batch_summary_rows, summarize_batch_outcomes
from core.chemical_formula_formatting import format_chemical_formula_text
from core.export_safety import neutralize_csv_row
from core.mechanism_rules import tga_mechanism_signals
from core.methods_text import build_methods_text
from core.processing_schema import ensure_processing_payload
from core.xrd_reference_dossier import XRD_NO_VISUAL_ASSET_NOTE
from core.result_serialization import flatten_result_records, partition_results_by_status, split_valid_results
from core.scientific_sections import (
    build_tga_scientific_narrative,
    condense_warning_limitations,
    normalize_report_text,
    normalize_scientific_context,
    scientific_context_to_report_sections,
)
from core.literature_partitioning import partition_reference_ids
from core.report_precision import (
    DEFAULT_SIG_FIGS,
    format_quantity,
    format_significant_figures,
    resolve_sig_figs,
)
from core.report_layout import (
    CELL_PAD_X,
    CELL_PAD_Y,
    HEADER_FILL,
    HEADING_INK,
    INK,
    MUTED_INK,
    REPORT_FONT_FAMILY,
    RULE_HAIRLINE,
    RULE_STRONG,
    PRODUCT_NAME,
    ZEBRA_FILL,
    format_report_date,
    humanize_header,
    is_numeric_column,
    keeps_together,
    plan_table_columns,
    register_pdf_fonts,
    resolve_report_title,
    shows_product_mark,
    soft_break_chunk,
    title_case,
)
from core.report_vocabulary import (
    FIELD_LABELS,
    NOISE_FIELDS,
    field_label,
    field_unit,
    plain_text,
    readable_mapping,
    readable_value,
)
from core.xrd_display import xrd_candidate_display_name
from utils.reference_data import find_nearest_reference

try:
    from docx import Document
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.shared import Inches, Mm, Pt, RGBColor
    from docx.enum.section import WD_ORIENTATION
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "python-docx is required for DOCX report generation. Install it with: pip install python-docx"
    ) from exc


# Footer credit on reports that explicitly opt into a product mark.
PRODUCT_MARK_FOOTER = f"Generated with {PRODUCT_NAME}"

_MAIN_METADATA_KEYS = (
    "sample_name",
    "sample_mass",
    "heating_rate",
    "instrument",
    "vendor",
    "atmosphere",
    "display_name",
    "file_name",
    "import_confidence",
    "import_confidence_label",
    "inferred_analysis_type",
)

_APPENDIX_METADATA_KEYWORDS = (
    "hash",
    "delimiter",
    "decimal",
    "header",
    "row",
    "start",
    "import",
    "warning",
    "heuristic",
    "inferred",
    "parser",
    "dialect",
    "encoding",
)

_PAPER_DISPLAY_LABEL_OVERRIDES = {
    "tga_polymers_comparison.xlsx": "PMMA sample",
    "tga_cuso4_5h2o_dehydration.csv": "CuSO4·5H2O sample",
    "tga_caco3_decomposition.csv": "CaCO3 sample",
}

_BULLET_SECTION_TITLES = {
    "Scientific Interpretation",
    "Primary Scientific Interpretation",
    "Evidence Supporting This Interpretation",
    "Alternative Explanations",
    "Uncertainty and Methodological Limits",
    "Recommended Follow-Up Experiments",
    "Literature Comparison",
    "Relevant References",
    "Alternative or Non-Validating References",
    "Supporting References",
    "Contradictory or Alternative References",
    "Recommended Follow-Up Literature Checks",
}
_MARKDOWN_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_BARE_URL_PATTERN = re.compile(r"(https?://[^\s)]+)")


def _set_cell_bg(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(child)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    for child in tr_pr.findall(qn("w:tblHeader")):
        tr_pr.remove(child)
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def _set_row_cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.insert(0, OxmlElement("w:cantSplit"))


def _docx_border(tag: str, *, size: int, color: str, val: str = "single"):
    element = OxmlElement(tag)
    element.set(qn("w:val"), val)
    element.set(qn("w:sz"), str(size))
    element.set(qn("w:space"), "0")
    element.set(qn("w:color"), color)
    return element


def _set_docx_booktabs_borders(table) -> None:
    """Strong top/bottom rules, hairline row separators, no vertical lines."""
    tbl_pr = table._tbl.tblPr
    for tag in ("w:tblBorders", "w:tblCellMar"):
        for child in tbl_pr.findall(qn(tag)):
            tbl_pr.remove(child)
    borders = OxmlElement("w:tblBorders")
    borders.append(_docx_border("w:top", size=12, color=RULE_STRONG))
    borders.append(_docx_border("w:left", size=0, color="auto", val="nil"))
    borders.append(_docx_border("w:bottom", size=12, color=RULE_STRONG))
    borders.append(_docx_border("w:right", size=0, color="auto", val="nil"))
    borders.append(_docx_border("w:insideH", size=4, color=RULE_HAIRLINE))
    borders.append(_docx_border("w:insideV", size=0, color="auto", val="nil"))
    tbl_pr.append(borders)

    margins = OxmlElement("w:tblCellMar")
    for side, value in (("top", CELL_PAD_Y), ("left", CELL_PAD_X + 1), ("bottom", CELL_PAD_Y), ("right", CELL_PAD_X + 1)):
        margin = OxmlElement(f"w:{side}")
        margin.set(qn("w:w"), str(int(value * 20)))
        margin.set(qn("w:type"), "dxa")
        margins.append(margin)
    tbl_pr.append(margins)


def _set_docx_header_rule(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    borders.append(_docx_border("w:bottom", size=8, color=RULE_STRONG))
    tc_pr.append(borders)


def _set_docx_fixed_widths(table, widths_pt: list[float]) -> None:
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(int(sum(widths_pt) * 20)))
    tbl_w.set(qn("w:type"), "dxa")
    for index, column in enumerate(table.columns):
        if index < len(widths_pt):
            column.width = Pt(widths_pt[index])
    for row in table.rows:
        for index, cell in enumerate(row.cells):
            if index < len(widths_pt):
                cell.width = Pt(widths_pt[index])


def _docx_section_text_width_inches(section) -> float:
    width = float(section.page_width.inches) - float(section.left_margin.inches) - float(section.right_margin.inches)
    return max(width, 1.0)


def _docx_text_width_pt(doc: Document) -> float:
    return _docx_section_text_width_inches(doc.sections[-1]) * 72.0


def _write_docx_cell(cell, text: str, *, size: float, bold: bool = False, align=None, color: str | None = None) -> None:
    paragraph = cell.paragraphs[0]
    paragraph.text = ""
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.line_spacing = 1.0
    fmt.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.LEFT
    run = paragraph.add_run(text)
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def _keep_docx_table_together(table, *, whole: bool) -> None:
    """Chain rows with keep-with-next: whole short tables, otherwise just the head and two rows."""
    rows = list(table.rows)
    chained = rows[:-1] if whole else rows[:3]
    for row in chained:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.keep_with_next = True


def _add_docx_table(
    doc: Document,
    headers: list[str],
    rows: list[list[Any]],
    *,
    key_value: bool = False,
    compact: bool = False,
) -> None:
    """Booktabs-style table sized to the portrait text block; wide tables split by column."""
    if not headers:
        return
    header_labels = [normalize_report_text(humanize_header(header)) for header in headers]
    body = [
        [normalize_report_text(_format_value(value)) for value in row][: len(headers)] + [""] * max(0, len(headers) - len(row))
        for row in rows
    ]
    size = 9.0 if compact else 9.5
    available = _docx_text_width_pt(doc)
    if key_value:
        groups = [(tuple(range(len(headers))), (available * 0.34, available * 0.66))]
    else:
        groups = [
            (group.columns, group.widths)
            for group in plan_table_columns(header_labels, body, available_width=available, body_size=size)
        ]
    numeric = [False if key_value else is_numeric_column([row[index] for row in body]) for index in range(len(headers))]

    for group_index, (columns, widths) in enumerate(groups):
        if len(groups) > 1:
            note = doc.add_paragraph()
            note.paragraph_format.keep_with_next = True
            note.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            note.paragraph_format.space_before = Pt(6 if group_index else 0)
            note.paragraph_format.space_after = Pt(2)
            note_run = note.add_run(
                f"Part {group_index + 1} of {len(groups)}; the first column repeats in every part."
                if group_index == 0
                else f"Part {group_index + 1} of {len(groups)} (continued)."
            )
            note_run.italic = True
            note_run.font.size = Pt(8.5)
            note_run.font.color.rgb = RGBColor.from_string(MUTED_INK)
        table = doc.add_table(rows=1, cols=len(columns))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_docx_booktabs_borders(table)
        header_row = table.rows[0]
        _set_repeat_table_header(header_row)
        _set_row_cant_split(header_row)
        for position, column in enumerate(columns):
            cell = header_row.cells[position]
            _write_docx_cell(
                cell,
                header_labels[column],
                size=size,
                bold=True,
                align=WD_ALIGN_PARAGRAPH.RIGHT if numeric[column] else WD_ALIGN_PARAGRAPH.LEFT,
                color=HEADING_INK,
            )
            _set_cell_bg(cell, HEADER_FILL)
            _set_docx_header_rule(cell)
        for row_index, row_values in enumerate(body):
            row = table.add_row()
            _set_row_cant_split(row)
            for position, column in enumerate(columns):
                cell = row.cells[position]
                _write_docx_cell(
                    cell,
                    row_values[column],
                    size=size,
                    align=WD_ALIGN_PARAGRAPH.RIGHT if numeric[column] else WD_ALIGN_PARAGRAPH.LEFT,
                    color=MUTED_INK if key_value and position == 0 else None,
                )
                if row_index % 2 == 1:
                    _set_cell_bg(cell, ZEBRA_FILL)
        _set_docx_fixed_widths(table, list(widths))
        _keep_docx_table_together(table, whole=keeps_together(body))


def _add_docx_spacer(doc: Document, points: float = 6.0) -> None:
    paragraph = doc.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    fmt.line_spacing = Pt(points)


def _strip_theme_fonts(r_pr) -> None:
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if r_fonts.get(qn(attribute)) is not None:
            del r_fonts.attrib[qn(attribute)]
    for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        r_fonts.set(qn(attribute), REPORT_FONT_FAMILY)
    color = r_pr.find(qn("w:color"))
    if color is not None:
        for attribute in ("w:themeColor", "w:themeShade", "w:themeTint"):
            if color.get(qn(attribute)) is not None:
                del color.attrib[qn(attribute)]


def _configure_docx_document(doc: Document) -> None:
    """A4 portrait page, Times New Roman in every style, academic heading hierarchy."""
    for section in doc.sections:
        section.orientation = WD_ORIENTATION.PORTRAIT
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.left_margin = section.right_margin = Mm(25)
        section.top_margin = Mm(25)
        section.bottom_margin = Mm(22)
        section.header_distance = Mm(11)
        section.footer_distance = Mm(10)

    defaults = doc.styles.element.find(qn("w:docDefaults"))
    r_pr_default = defaults.find(qn("w:rPrDefault")) if defaults is not None else None
    r_pr = r_pr_default.find(qn("w:rPr")) if r_pr_default is not None else None
    if r_pr is not None:
        _strip_theme_fonts(r_pr)
    for style in doc.styles:
        if style.type in (WD_STYLE_TYPE.PARAGRAPH, WD_STYLE_TYPE.CHARACTER, WD_STYLE_TYPE.TABLE):
            style.font.name = REPORT_FONT_FAMILY
            _strip_theme_fonts(style.element.get_or_add_rPr())

    normal = doc.styles["Normal"]
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.widow_control = True

    heading_specs = {
        "Title": (22, True, False, 0, 6),
        "Heading 1": (15, True, False, 18, 6),
        "Heading 2": (12.5, True, False, 12, 4),
        "Heading 3": (11.5, True, True, 10, 3),
        "Heading 4": (11, False, True, 8, 2),
    }
    for name, (size, bold, italic, before, after) in heading_specs.items():
        style = doc.styles[name]
        style.font.size = Pt(size)
        style.font.bold = bold
        style.font.italic = italic
        style.font.color.rgb = RGBColor.from_string(INK if name == "Heading 4" else HEADING_INK)
        fmt = style.paragraph_format
        fmt.space_before = Pt(before)
        fmt.space_after = Pt(after)
        fmt.keep_with_next = True
        fmt.line_spacing = 1.0
        fmt.alignment = WD_ALIGN_PARAGRAPH.CENTER if name == "Title" else WD_ALIGN_PARAGRAPH.LEFT
        if name == "Title":
            p_pr = style.element.get_or_add_pPr()
            for child in p_pr.findall(qn("w:pBdr")):
                p_pr.remove(child)

    bullet = doc.styles["List Bullet"]
    bullet.paragraph_format.space_after = Pt(3)
    bullet.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    doc.styles["Intense Quote"].font.color.rgb = RGBColor.from_string(MUTED_INK)

    style_names = {style.name for style in doc.styles}
    if "Caption" in style_names:
        caption = doc.styles["Caption"]
    else:
        caption = doc.styles.add_style("Caption", WD_STYLE_TYPE.PARAGRAPH)
        caption.base_style = normal
    caption.font.name = REPORT_FONT_FAMILY
    caption.font.size = Pt(9.5)
    caption.font.bold = False
    caption.font.italic = False
    caption.font.color.rgb = RGBColor.from_string(INK)
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(3)
    caption.paragraph_format.space_after = Pt(10)

    if "Hyperlink" not in style_names:
        hyperlink = doc.styles.add_style("Hyperlink", WD_STYLE_TYPE.CHARACTER)
        hyperlink.font.name = REPORT_FONT_FAMILY
        hyperlink.font.color.rgb = RGBColor(0x1F, 0x4E, 0x9A)
        hyperlink.font.underline = True


def _docx_append_field(paragraph, instruction: str, *, size: float = 9.0, color: str = MUTED_INK) -> None:
    def field_run(*elements):
        run = paragraph.add_run()
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor.from_string(color)
        for element in elements:
            run._r.append(element)

    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    field_run(begin)
    field_run(instr)
    field_run(separate)
    field_run(placeholder)
    field_run(end)


def _docx_append_page_number(paragraph, *, size: float = 9.0, color: str = MUTED_INK) -> None:
    for text, field in (("Page ", "PAGE"), (" of ", "NUMPAGES")):
        run = paragraph.add_run(text)
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor.from_string(color)
        _docx_append_field(paragraph, field, size=size, color=color)


def _apply_docx_page_furniture(doc: Document, title: str, *, product_mark: bool = False) -> None:
    """Running title in the header and 'Page X of Y' in the footer; the cover page stays clean.

    ``product_mark`` puts the product credit in front of the page number.
    """
    for section in doc.sections:
        section.different_first_page_header_footer = True
        header = section.header
        para = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
        para.text = ""
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        run = para.add_run(normalize_report_text(title))
        run.italic = True
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor.from_string(MUTED_INK)
        _docx_bottom_rule(para, RULE_HAIRLINE, size=4)

        footer = section.footer
        fpara = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        fpara.text = ""
        fpara.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if product_mark:
            mark_run = fpara.add_run(f"{PRODUCT_MARK_FOOTER}  ·  ")
            mark_run.font.size = Pt(9)
            mark_run.font.color.rgb = RGBColor.from_string(MUTED_INK)
        _docx_append_page_number(fpara)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    doc.add_heading(title_case(normalize_report_text(text)), level=level)


def _presentation_text(value: Any) -> str:
    return format_chemical_formula_text(normalize_report_text(value))


def _append_docx_hyperlink(paragraph, *, url: str, text: str) -> None:
    clean_url = normalize_report_text(url)
    clean_text = _presentation_text(text)
    if not clean_url or not clean_text:
        return
    relationship_id = paragraph.part.relate_to(clean_url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)
    run = OxmlElement("w:r")
    run_properties = OxmlElement("w:rPr")
    style = OxmlElement("w:rStyle")
    style.set(qn("w:val"), "Hyperlink")
    run_properties.append(style)
    run.append(run_properties)
    text_element = OxmlElement("w:t")
    text_element.text = clean_text
    run.append(text_element)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _append_docx_text_with_links(paragraph, text: str) -> None:
    clean_text = _presentation_text(text)
    if not clean_text:
        return

    def append_plain(segment: str) -> None:
        cursor = 0
        for url_match in _BARE_URL_PATTERN.finditer(segment):
            if url_match.start() > cursor:
                paragraph.add_run(segment[cursor:url_match.start()])
            url = url_match.group(1)
            _append_docx_hyperlink(paragraph, url=url, text=url)
            cursor = url_match.end()
        if cursor < len(segment):
            paragraph.add_run(segment[cursor:])

    cursor = 0
    for match in _MARKDOWN_LINK_PATTERN.finditer(clean_text):
        if match.start() > cursor:
            append_plain(clean_text[cursor:match.start()])
            _append_docx_hyperlink(paragraph, url=match.group(2), text=match.group(1))
        cursor = match.end()
    if cursor < len(clean_text):
        append_plain(clean_text[cursor:])


def _doi_url(value: Any) -> str:
    cleaned = normalize_report_text(value)
    if not cleaned:
        return ""
    if cleaned.lower().startswith(("http://", "https://")):
        return cleaned
    return f"https://doi.org/{cleaned}"


def _citation_link_markup(citation: Mapping[str, Any]) -> str:
    doi = normalize_report_text(citation.get("doi") or "")
    url = normalize_report_text(citation.get("url") or "")
    if doi:
        return normalize_report_text(f"DOI: [{doi}]({_doi_url(doi)}).")
    if url:
        return normalize_report_text(f"Link: [Open paper]({url}).")
    return ""


def _add_key_value_table(doc: Document, data: dict) -> None:
    _add_docx_table(doc, ["Parameter", "Value"], [[key, value] for key, value in data.items()], key_value=True)


def _add_results_table(doc: Document, headers: list[str], rows: list[list]) -> None:
    _add_docx_table(doc, headers, rows)


def _format_value(value):
    """Generic cell formatter using the documented default precision.

    PR-23: integral values are exact and render as integers; floats render at
    ``DEFAULT_SIG_FIGS`` significant figures (the global default for unknown
    quantities); numeric-looking strings are echoed verbatim instead of being
    re-interpreted as measured values (e.g. dataset versions like "2026.03").
    """
    if value is None:
        return "N/A"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, list):
        return "; ".join(_format_value(item) for item in value) if value else "N/A"
    if isinstance(value, dict):
        return ", ".join(f"{key}={_format_value(item)}" for key, item in value.items()) if value else "N/A"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return normalize_report_text(value)
    try:
        return format_significant_figures(float(value), DEFAULT_SIG_FIGS)
    except (TypeError, ValueError):
        return normalize_report_text(value)


def _format_field_value(field_key: Any, value: Any) -> str:
    """Format a table value under the sig-fig policy, keyed by its field.

    ``field_key`` may be a raw record key (``"total_mass_loss_percent"``) or a
    humanized label carrying a unit (``"Tg Midpoint (°C)"``). Non-numeric
    values defer to ``_format_value``; numeric values resolve their precision
    through the field -> unit -> default chain in ``core.report_precision``.
    """
    if isinstance(value, bool) or isinstance(value, int) or isinstance(value, str):
        return _format_value(value)
    numeric = _safe_float(value)
    if numeric is None:
        return _format_value(value)
    return format_significant_figures(numeric, resolve_sig_figs(field=field_key))


def _report_date_text(branding: dict | None) -> str:
    """Report date in the chosen day/month order (``branding["date_format"]``).

    The date is the reader's calendar day: ``branding["timezone"]`` when the
    export route knows the user's time zone, the host's local zone otherwise.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    zone_name = str((branding or {}).get("timezone") or "").strip()
    try:
        local = now.astimezone(ZoneInfo(zone_name)) if zone_name else now.astimezone()
    except Exception:  # unknown zone name, or no tz database on this host
        local = now.astimezone()
    return format_report_date(local, (branding or {}).get("date_format"))


def _truncate_report_text(value: Any, *, max_chars: int = 320) -> str:
    text = normalize_report_text(value)
    if len(text) <= max_chars:
        return text
    return f"{text[: max_chars - 1]}…"


def _compact_collection_value(value: Any, *, max_items: int = 6, max_chars: int = 320) -> str:
    if value in (None, "", [], {}):
        return "N/A"
    if isinstance(value, Mapping):
        items = list(value.items())
        fragments: list[str] = []
        for key, item in items[:max_items]:
            if isinstance(item, Mapping):
                token = f"{key}=[{len(item)} fields]"
            elif isinstance(item, list):
                token = f"{key}=[{len(item)} items]"
            else:
                token = f"{key}={_format_value(item)}"
            fragments.append(_truncate_report_text(token, max_chars=max_chars))
        if len(items) > max_items:
            fragments.append(f"…(+{len(items) - max_items})")
        return _truncate_report_text("; ".join(fragments), max_chars=max_chars)
    if isinstance(value, list):
        if not value:
            return "N/A"
        if all(not isinstance(item, (list, dict, tuple, set)) for item in value):
            preview = "; ".join(_format_value(item) for item in value[:max_items])
            if len(value) > max_items:
                preview = f"{preview}; …(+{len(value) - max_items})"
            return _truncate_report_text(preview, max_chars=max_chars)
        return _truncate_report_text(f"[{len(value)} items]", max_chars=max_chars)
    return _truncate_report_text(_format_value(value), max_chars=max_chars)


def _compact_xrd_evidence_for_table(value: Any, *, max_chars: int = 320) -> str:
    if not isinstance(value, Mapping):
        return _compact_collection_value(value, max_chars=max_chars)
    tokens: list[str] = []
    for key in (
        "shared_peak_count",
        "weighted_overlap_score",
        "coverage_ratio",
        "mean_delta_position",
        "unmatched_major_peak_count",
    ):
        if value.get(key) not in (None, ""):
            tokens.append(f"{key}={_format_value(value.get(key))}")
    if value.get("matched_peak_pairs") is not None:
        tokens.append(f"matched_peak_pairs={len(value.get('matched_peak_pairs') or [])}")
    if value.get("unmatched_observed_peaks") is not None:
        tokens.append(f"unmatched_observed={len(value.get('unmatched_observed_peaks') or [])}")
    if value.get("unmatched_reference_peaks") is not None:
        tokens.append(f"unmatched_reference={len(value.get('unmatched_reference_peaks') or [])}")
    if not tokens:
        return _compact_collection_value(value, max_chars=max_chars)
    return _truncate_report_text("; ".join(tokens), max_chars=max_chars)


def _format_table_cell_value(*, analysis_type: str, header: str, value: Any, max_chars: int = 320) -> str:
    header_key = str(header or "").strip().lower()
    normalized_type = str(analysis_type or "").upper()
    if normalized_type == "XRD" and header_key == "evidence":
        return _compact_xrd_evidence_for_table(value, max_chars=max_chars)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # Known quantities (e.g. peak_temperature, area, d_spacing) resolve
        # through the sig-fig policy; unknown numeric fields get the default.
        return _format_field_value(header, value)
    return _compact_collection_value(value, max_chars=max_chars)


def _record_title(record: dict) -> str:
    dataset_key = record.get("dataset_key")
    if dataset_key:
        return normalize_report_text(f"{record['analysis_type']} - {dataset_key}")
    return normalize_report_text(record["analysis_type"])


def _record_headers(record: dict) -> list[str]:
    rows = record.get("rows") or []
    if not rows:
        return []
    first_row = rows[0]
    return list(first_row.keys())


def _humanize_key(key: str) -> str:
    replacements = {
        "id": "ID", "ids": "IDs", "utc": "UTC", "dsc": "DSC", "tga": "TGA", "dtg": "DTG", "dta": "DTA",
        "xrd": "XRD", "ftir": "FTIR", "fwhm": "FWHM", "doi": "DOI", "url": "URL", "cif": "CIF",
    }
    words = str(key).replace("_", " ").split()
    return " ".join(replacements.get(word.lower(), word.capitalize()) for word in words)


def _table_payload(payload: dict | None) -> dict[str, str]:
    table_rows: dict[str, str] = {}
    for key, value in (payload or {}).items():
        if value in (None, "", [], {}):
            continue
        table_rows[_humanize_key(key)] = _format_field_value(key, value)
    return table_rows


def _plain_label(key: Any, *, analysis_type: Any = "") -> str:
    """Body-table label for a record field: plain words, with the stored unit."""
    text = str(key)
    label = title_case(field_label(text, analysis_type)) if text in FIELD_LABELS else _humanize_key(text)
    unit = field_unit(text, analysis_type)
    return f"{label} ({unit})" if unit and f"({unit})" not in label else label


def _plain_cell(field_key: Any, value: Any) -> str:
    """A body-table value: numbers under the sig-fig policy, codes as plain words."""
    if isinstance(value, str):
        return normalize_report_text(plain_text(readable_value(value))) or "N/A"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (list, tuple)):
        return "; ".join(_plain_cell(field_key, item) for item in value) if value else "N/A"
    if isinstance(value, Mapping):
        return readable_mapping(value) or "N/A"
    return _format_field_value(field_key, value)


def _plain_table_payload(payload: Mapping[str, Any] | None, *, analysis_type: Any = "") -> dict[str, str]:
    """Reader-facing key/value rows: plumbing fields dropped, labels and values in plain English.

    Keys that are already labels (contain a space or a capital) are kept as written.
    """
    table_rows: dict[str, str] = {}
    for key, value in (payload or {}).items():
        if value in (None, "", [], {}) or key in NOISE_FIELDS:
            continue
        text_key = str(key)
        is_field = text_key == text_key.lower() and " " not in text_key
        label = _plain_label(text_key, analysis_type=analysis_type) if is_field else text_key
        table_rows[label] = _plain_cell(text_key, value)
    return table_rows


def _compact_table_payload(payload: Mapping[str, Any] | None, *, max_chars: int = 220) -> dict[str, str]:
    table_rows: dict[str, str] = {}
    for key, value in (payload or {}).items():
        if value in (None, "", [], {}):
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            table_rows[_humanize_key(key)] = _format_field_value(key, value)
        else:
            table_rows[_humanize_key(key)] = _compact_collection_value(value, max_chars=max_chars)
    return table_rows


_APPENDIX_REPEAT_NOTE = "Each value is listed once: a row already shown in an earlier table of this record is not repeated."


def _appendix_row_identity(label: Any, value: Any) -> tuple[str, str]:
    """Identity of a table row for repeat detection, tolerant of list-separator and prefix differences."""
    key = " ".join(str(label).lower().split())
    if key.startswith("xrd "):
        key = key[4:]
    text = " ".join(str(value).replace(";", ",").split())
    return key, text.rstrip(".").lower()


def _drop_repeated_rows(sections: list[tuple[str, dict[str, str]]]) -> list[tuple[str, dict[str, str]]]:
    """Keep the first occurrence of every (label, value) row; drop sections left empty.

    The audit appendix is assembled from overlapping sources (method context,
    validation checks, provenance, library summary), which used to print the
    same fact four or five times.
    """
    seen: set[tuple[str, str]] = set()
    kept_sections: list[tuple[str, dict[str, str]]] = []
    for title, payload in sections:
        kept: dict[str, str] = {}
        for label, value in (payload or {}).items():
            identity = _appendix_row_identity(label, value)
            if identity in seen:
                continue
            seen.add(identity)
            kept[label] = value
        if kept:
            kept_sections.append((title, kept))
    return kept_sections


def _safe_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _dataset_label(dataset_key: str | None, datasets: dict) -> str:
    if not dataset_key:
        return "N/A"
    dataset = datasets.get(dataset_key)
    if dataset is None:
        return dataset_key
    metadata = getattr(dataset, "metadata", {}) or {}
    names = _preferred_name_candidates(metadata.get("display_name"), metadata.get("sample_name"))
    return normalize_report_text(next((name for name in names if name), None) or metadata.get("file_name") or dataset_key)


_DATA_FILE_SUFFIX = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,5}$")


def _looks_like_file_name(value: Any) -> bool:
    text = str(value or "").strip()
    return bool(text) and " " not in text and bool(_DATA_FILE_SUFFIX.search(text))


def _preferred_name_candidates(display_name: Any, *sample_names: Any) -> list[Any]:
    """Name candidates in reader order: a display name the user typed, then the sample name.

    The importer fills ``display_name`` with the uploaded file name when the
    user gives none; a recorded sample name ("Calcite (RRUFF R040070)") reads
    better than that file name, so the file-like display name goes last.
    """
    if _looks_like_file_name(display_name):
        return [*sample_names, display_name]
    return [display_name, *sample_names]


def _paper_display_label(dataset_key: str | None, datasets: dict, *, record: dict | None = None) -> str:
    def normalized_lookup_key(value: Any) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        return os.path.basename(raw).lower()

    def paperize_fallback(value: Any) -> str:
        raw = str(value or "").strip()
        if not raw:
            return ""
        base = os.path.basename(raw)
        stem, ext = os.path.splitext(base)
        if ext.lower() in {".csv", ".xlsx", ".xls", ".txt"}:
            cleaned = stem.replace("_", " ").replace("-", " ")
            cleaned = " ".join(cleaned.split())
            lowered = cleaned.lower()
            for prefix in ("tga ", "dsc ", "dta ", "kissinger ", "ofw ", "friedman ", "kas ", "vyazovkin "):
                if lowered.startswith(prefix):
                    cleaned = cleaned[len(prefix):]
                    break
            if cleaned:
                suffix = "" if cleaned.lower().endswith("sample") else " sample"
                return normalize_report_text(f"{cleaned}{suffix}")
        return normalize_report_text(raw)

    if dataset_key and dataset_key in datasets:
        metadata = getattr(datasets[dataset_key], "metadata", {}) or {}
        summary = (record or {}).get("summary") or {}
        candidates = [
            *_preferred_name_candidates(metadata.get("display_name"), metadata.get("sample_name"), summary.get("sample_name")),
            metadata.get("file_name"),
            dataset_key,
        ]
    else:
        metadata = (record or {}).get("metadata") or {}
        summary = (record or {}).get("summary") or {}
        candidates = [
            *_preferred_name_candidates(metadata.get("display_name"), metadata.get("sample_name"), summary.get("sample_name")),
            metadata.get("file_name"),
            dataset_key,
            (record or {}).get("dataset_key"),
        ]

    for value in candidates:
        if value in (None, ""):
            continue
        lookup = normalized_lookup_key(value)
        if lookup in _PAPER_DISPLAY_LABEL_OVERRIDES:
            return normalize_report_text(_PAPER_DISPLAY_LABEL_OVERRIDES[lookup])
    for value in candidates:
        if value not in (None, ""):
            return paperize_fallback(value)
    return "Unnamed dataset"


def _xrd_best_candidate_name(summary: dict[str, Any]) -> str:
    return str(
        summary.get("top_candidate_display_name_unicode")
        or summary.get("top_phase_display_name_unicode")
        or xrd_candidate_display_name(summary, target="unicode")
        or "N/A"
    )


def _xrd_best_candidate_score(summary: dict[str, Any]) -> Any:
    value = summary.get("top_candidate_score")
    if value in (None, ""):
        value = summary.get("top_phase_score")
    return value


def _xrd_has_best_candidate(summary: dict[str, Any]) -> bool:
    return _xrd_best_candidate_name(summary) != "N/A"


def _main_conditions_payload(dataset_key: str, dataset, records: list[dict] | None = None) -> dict[str, str]:
    metadata = getattr(dataset, "metadata", {}) or {}
    def value_or_not_recorded(value: Any) -> str:
        if value in (None, "", [], {}):
            return "Not recorded"
        return _format_value(value)

    if _dataset_analysis_type(dataset_key, dataset, records) == "XRD":
        source_wavelength, analysis_wavelength = _xrd_wavelengths(dataset_key, dataset, records)
        if source_wavelength is not None:
            wavelength = f"{format_significant_figures(source_wavelength, 5)} (recorded in source)"
        elif analysis_wavelength is not None:
            wavelength = f"{format_significant_figures(analysis_wavelength, 5)} (assumed; not recorded in source)"
        else:
            wavelength = "Not recorded"
        payload = {
            "Dataset": value_or_not_recorded(_dataset_label(dataset_key, {dataset_key: dataset})),
            "Source File": value_or_not_recorded(metadata.get("file_name") or metadata.get("display_name")),
            "Sample Name": value_or_not_recorded(metadata.get("sample_name")),
            "Instrument": value_or_not_recorded(metadata.get("instrument")),
            "Vendor": value_or_not_recorded(metadata.get("vendor")),
            "Radiation Wavelength (Å)": wavelength,
        }
        extent = _dataset_axis_extent(dataset)
        if extent is not None:
            axis_min, axis_max, points = extent
            payload["2θ Range (°)"] = f"{axis_min:.2f}–{axis_max:.2f}"
            payload["Data Points"] = str(points)
            if points > 1:
                payload["Mean Step (°)"] = f"{(axis_max - axis_min) / (points - 1):.3f}"
        return payload

    if _dataset_analysis_type(dataset_key, dataset, records) in {"FTIR", "RAMAN"}:
        payload = {
            "Dataset": value_or_not_recorded(_dataset_label(dataset_key, {dataset_key: dataset})),
            "Source File": value_or_not_recorded(metadata.get("file_name") or metadata.get("display_name")),
            "Sample Name": value_or_not_recorded(metadata.get("sample_name")),
            "Instrument": value_or_not_recorded(metadata.get("instrument")),
            "Vendor": value_or_not_recorded(metadata.get("vendor")),
        }
        extent = _dataset_axis_extent(dataset)
        if extent is not None:
            axis_min, axis_max, points = extent
            unit = _spectral_axis_unit(dataset_key, dataset, records)
            payload[f"Spectral Range ({unit})" if unit else "Spectral Range"] = f"{axis_min:.0f}–{axis_max:.0f}"
            payload["Data Points"] = str(points)
        return payload

    return {
        "Dataset": value_or_not_recorded(_dataset_label(dataset_key, {dataset_key: dataset})),
        "Source File": value_or_not_recorded(metadata.get("file_name") or metadata.get("display_name")),
        "Sample Name": value_or_not_recorded(metadata.get("sample_name")),
        "Sample Mass": value_or_not_recorded(metadata.get("sample_mass")),
        "Heating Rate": value_or_not_recorded(metadata.get("heating_rate")),
        "Instrument": value_or_not_recorded(metadata.get("instrument")),
        "Vendor": value_or_not_recorded(metadata.get("vendor")),
        "Atmosphere": value_or_not_recorded(metadata.get("atmosphere")),
    }


def _appendix_dataset_metadata(metadata: dict | None) -> dict[str, str]:
    metadata = metadata or {}
    appendix_payload = {}
    for key, value in metadata.items():
        if value in (None, "", [], {}):
            continue
        lower = str(key).lower()
        if key in _MAIN_METADATA_KEYS:
            continue
        if any(token in lower for token in _APPENDIX_METADATA_KEYWORDS):
            appendix_payload[key] = value
    return _table_payload(appendix_payload)


def _record_key_results(record: dict) -> dict[str, str]:
    summary = record.get("summary") or {}
    analysis_type = str(record.get("analysis_type") or "").upper()
    if analysis_type == "TGA":
        keep = ("step_count", "total_mass_loss_percent", "residue_percent", "sample_name", "sample_mass", "heating_rate", "dtg_per_min_basis", "dtg_per_min_withheld_reason")
    elif analysis_type == "DSC":
        keep = (
            "peak_count",
            "glass_transition_count",
            "tg_midpoint",
            "tg_onset",
            "tg_endset",
            "delta_cp",
            "heat_flow_step",
            "delta_cp_basis",
            "sample_name",
            "sample_mass",
            "heating_rate",
        )
    elif analysis_type in {"FTIR", "RAMAN"}:
        # How the library search was served (package id, request id, cache
        # state) is audit detail: it is listed in Appendix A, not here.
        keep = (
            "match_status",
            "top_match_name",
            "top_match_score",
            "confidence_band",
            "candidate_count",
            "library_provider",
            "library_version",
            "caution_message",
            "peak_count",
            "spectral_axis_unit_effective",
            "spectral_axis_role_effective",
            "converted_to_absorbance",
            "sample_name",
        )
    elif analysis_type == "XRD":
        table = {
            "Accepted Match Status": summary.get("match_status"),
            "Best Candidate": _xrd_best_candidate_name(summary),
            "Best Candidate Score": _xrd_best_candidate_score(summary),
            "Confidence Band": summary.get("confidence_band"),
            "Shared Peaks": summary.get("top_candidate_shared_peak_count"),
            "Coverage Ratio": summary.get("top_candidate_coverage_ratio"),
            "Caution": summary.get("caution_message"),
            "Best Candidate Below Threshold Because": summary.get("top_candidate_reason_below_threshold"),
        }
        if summary.get("matching_blocked_reason"):
            table["Matching Blocked Reason"] = summary.get("matching_blocked_reason")
        if summary.get("wavelength_gate_excluded_candidates") or summary.get("wavelength_gate_excluded_peaks"):
            table["Wavelength Gate Excluded Candidates"] = summary.get("wavelength_gate_excluded_candidates")
            table["Wavelength Gate Excluded Peaks"] = summary.get("wavelength_gate_excluded_peaks")
        if summary.get("scherrer_status") not in (None, "", "disabled"):
            table["Scherrer Status"] = summary.get("scherrer_status")
            if summary.get("scherrer_status") == "computed":
                table["Scherrer Computed Peaks"] = summary.get("scherrer_computed_count")
                if summary.get("scherrer_median_nm") is not None:
                    table["Scherrer Median (nm)"] = format_quantity(
                        summary.get("scherrer_median_nm"), field="scherrer_median_nm"
                    )
                table["Scherrer Range (nm)"] = (
                    f"{format_quantity(summary.get('scherrer_min_nm'), field='scherrer_min_nm')} – "
                    f"{format_quantity(summary.get('scherrer_max_nm'), field='scherrer_max_nm')}"
                    if summary.get("scherrer_min_nm") is not None
                    else None
                )
            else:
                table["Scherrer Withheld Reason"] = summary.get("scherrer_withheld_reason")
            assumptions = summary.get("scherrer_assumptions")
            if isinstance(assumptions, dict):
                table["Scherrer Wavelength (angstrom)"] = assumptions.get("wavelength_angstrom")
                table["Scherrer Shape Factor K"] = assumptions.get("shape_factor_k")
                table["Scherrer FWHM Units"] = assumptions.get("fwhm_units")
                table["Scherrer Instrumental Broadening"] = assumptions.get("instrumental_broadening_status")
        return _plain_table_payload(table, analysis_type=analysis_type)
    else:
        keep = tuple(summary.keys())
    return _plain_table_payload({key: summary.get(key) for key in keep}, analysis_type=analysis_type)


def _record_metric_snapshot(record: dict) -> str:
    summary = record.get("summary") or {}
    analysis_type = str(record.get("analysis_type") or "").upper()
    if analysis_type == "TGA":
        parts = [
            f"total mass loss {format_quantity(summary.get('total_mass_loss_percent'), field='total_mass_loss_percent')}%",
            f"residue {format_quantity(summary.get('residue_percent'), field='residue_percent')}%",
            f"step count {_format_value(summary.get('step_count'))}",
        ]
        # PR-17: residual mass at declared targets (withheld points keep
        # their explicit reason instead of a number).
        for point in summary.get("residual_mass_points") or []:
            if not isinstance(point, dict):
                continue
            target = format_quantity(point.get("target_temperature"), field="target_temperature")
            if point.get("withheld_reason"):
                parts.append(f"residual@{target} °C withheld ({readable_value(point['withheld_reason'])})")
            else:
                parts.append(
                    f"residual@{target} °C "
                    f"{format_quantity(point.get('residual_mass_percent'), field='residual_mass_percent')}%"
                )
        dpm_basis = summary.get("dtg_per_min_basis")
        if dpm_basis == "beta_traceable":
            parts.append("DTG %/min computed (traceable heating rate)")
        elif dpm_basis == "withheld":
            parts.append(f"DTG %/min withheld ({readable_value(summary.get('dtg_per_min_withheld_reason') or 'heating rate not traceable')})")
        return ", ".join(parts)
    if analysis_type == "DSC":
        snapshot = [f"peak count {_format_value(summary.get('peak_count'))}"]
        if summary.get("tg_midpoint") is not None:
            snapshot.append(f"Tg midpoint {format_quantity(summary.get('tg_midpoint'), field='tg_midpoint')} °C")
        return ", ".join(snapshot)
    if analysis_type in {"FTIR", "RAMAN"}:
        match_status = str(summary.get("match_status") or "").strip().lower()
        top_score = format_quantity(summary.get("top_match_score"), field="top_match_score")
        library = _library_phrase(summary)
        if match_status == "matched":
            top_match = summary.get("top_match_name") or "an unnamed reference"
            similarity = _similarity_phrase(summary.get("confidence_band"))
            return f"best match {top_match} (score {top_score}{similarity}){library}"
        if match_status == "library_unavailable":
            return "reference library unavailable, so no match was attempted"
        return f"no library match (best score {top_score}, below the acceptance threshold){library}"
    if analysis_type == "XRD":
        match_status = str(summary.get("match_status") or "").strip().lower()
        top_score = format_quantity(_xrd_best_candidate_score(summary), field="top_candidate_score")
        library = _library_phrase(summary)
        if match_status == "matched":
            confidence = _confidence_phrase(summary.get("confidence_band"))
            return f"phase match {_xrd_best_candidate_name(summary)} (score {top_score}{confidence}){library}"
        if _xrd_has_best_candidate(summary):
            shared_peaks = _format_integerish(summary.get("top_candidate_shared_peak_count"))
            reason = summary.get("top_candidate_reason_below_threshold") or "evidence below the acceptance threshold"
            return (
                f"best candidate {_xrd_best_candidate_name(summary)} (score {top_score}, {shared_peaks} shared peaks), "
                f"not accepted as a phase match: {readable_value(reason)}"
            )
        if match_status == "not_run":
            return "phase matching not run"
        return f"no accepted phase match (best score {top_score}){library}"

    parts = []
    for key, value in summary.items():
        if key in {"sample_name", "sample_mass", "heating_rate"}:
            continue
        parts.append(f"{_humanize_key(key)} {_format_value(value)}")
        if len(parts) >= 3:
            break
    return ", ".join(parts) if parts else "Key metrics not available"


def _library_phrase(summary: Mapping[str, Any]) -> str:
    """ ", RRUFF library" when the reference library is named, else nothing."""
    provider = str(summary.get("library_provider") or "").strip()
    return f", {readable_value(provider)} library" if provider else ""


def _confidence_phrase(confidence_band: Any) -> str:
    band = str(confidence_band or "").strip().lower()
    if not band or band in {"no_match", "not_recorded"}:
        return ""
    return f", {readable_value(band)} confidence"


def _similarity_phrase(similarity_band: Any) -> str:
    """FTIR/Raman wording: the band is a similarity-score threshold, not a confidence."""
    band = str(similarity_band or "").strip().lower()
    if not band or band in {"no_match", "not_recorded"}:
        return ""
    return f", {readable_value(band)} similarity"


def _record_confidence_note(record: dict) -> str:
    grouped = condense_warning_limitations(
        record.get("scientific_context"),
        validation=record.get("validation"),
        max_data_warnings=2,
        max_method_limits=2,
    )
    data_warnings = [plain_text(item) for item in grouped.get("data_completeness_warnings") or [] if plain_text(item)]
    method_limits = [plain_text(item) for item in grouped.get("methodological_limitations") or [] if plain_text(item)]
    if data_warnings:
        return data_warnings[0]
    if method_limits:
        return method_limits[0]

    status = ((record.get("validation") or {}).get("status") or "").lower()
    if status == "pass":
        return "Validation checks did not flag material data-quality issues."
    if status == "warn":
        return "Validation generated warnings; interpret with moderate caution."
    if status == "fail":
        return "Validation failed; interpretation is not suitable for definitive conclusions."
    return "No explicit confidence constraints were recorded."


def _record_compact_rows(record: dict, *, max_rows: int = 5) -> tuple[list[str], list[list[str]]] | None:
    rows = record.get("rows") or []
    if not rows:
        return None
    analysis_type = str(record.get("analysis_type") or "").upper()
    if analysis_type == "TGA":
        return None
    if analysis_type == "XRD":
        return _xrd_candidate_mini_table(record, max_rows=max_rows)
    if analysis_type in {"FTIR", "RAMAN"}:
        return _spectral_candidate_mini_table(record, max_rows=max_rows)

    headers = [header for header in _record_headers(record) if header not in NOISE_FIELDS]
    if not headers:
        return None

    def cell(header: str, value: Any) -> str:
        return _plain_cell(header, value) if isinstance(value, str) else _format_field_value(header, value)

    if len(rows) <= max_rows:
        return (
            headers,
            [[cell(header, row.get(header)) for header in headers] for row in rows],
        )

    top_headers = headers[: min(5, len(headers))]
    top_rows = [[cell(header, row.get(header)) for header in top_headers] for row in rows[:max_rows]]
    return top_headers, top_rows


def _spectral_candidate_mini_table(record: dict, *, max_rows: int = 5) -> tuple[list[str], list[list[str]]] | None:
    """Ranked library candidates of an FTIR or Raman search, by name and evidence (ids stay in the appendix)."""
    matrix: list[list[str]] = []
    for row in (record.get("rows") or [])[:max_rows]:
        evidence = dict(row.get("evidence") or {})
        matrix.append(
            [
                _format_integerish(row.get("rank")),
                _format_value(row.get("candidate_name") or row.get("display_name")),
                format_quantity(row.get("normalized_score"), field="normalized_score"),
                _plain_cell("confidence_band", row.get("confidence_band")),
                _format_integerish(evidence.get("shared_peak_count")),
                format_quantity(evidence.get("peak_overlap_ratio"), field="coverage_ratio"),
                _plain_cell("library_provider", row.get("library_provider") or row.get("provider")),
            ]
        )
    if not matrix:
        return None
    return ["Rank", "Candidate", "Score", "Similarity Band", "Shared Peaks", "Peak Overlap", "Library"], matrix


def _xrd_candidate_mini_table(record: dict, *, max_rows: int = 5) -> tuple[list[str], list[list[str]]] | None:
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return None
    rows = record.get("rows") or []
    if not rows:
        return None

    summary = record.get("summary") or {}
    matrix: list[list[str]] = []
    for row in rows[:max_rows]:
        evidence = dict(row.get("evidence") or {})
        matrix.append(
            [
                _format_integerish(row.get("rank")),
                xrd_candidate_display_name(row, target="unicode") or _format_value(row.get("candidate_name")),
                _format_value(row.get("formula") or row.get("chemical_formula") or row.get("pretty_formula")),
                format_quantity(row.get("normalized_score"), field="normalized_score"),
                _plain_cell("confidence_band", row.get("confidence_band") or summary.get("match_status")),
                _format_integerish(evidence.get("shared_peak_count")),
                format_quantity(evidence.get("coverage_ratio"), field="coverage_ratio"),
                _plain_cell("library_provider", row.get("provider") or row.get("library_provider") or row.get("source_provider")),
            ]
        )
    if not matrix:
        return None
    return ["Rank", "Candidate", "Formula", "Score", "Status", "Shared Peaks", "Coverage", "Provider"], matrix


def _xrd_peak_assignment_matrix(record: dict) -> tuple[str, list[str], list[list[str]]] | None:
    """Observed peaks against the top-ranked reference: the evidence behind the score.

    Every observed peak appears once, in angular order, either paired with the
    reference reflection it matched or marked unassigned, so a reader can check
    the phase call line by line instead of trusting an aggregate score.
    """
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return None
    rows = [row for row in (record.get("rows") or []) if isinstance(row, Mapping)]
    if not rows:
        return None
    top = rows[0]
    evidence = top.get("evidence") if isinstance(top.get("evidence"), Mapping) else {}
    pairs = [item for item in (evidence.get("matched_peak_pairs") or []) if isinstance(item, Mapping)]
    unmatched = [item for item in (evidence.get("unmatched_observed_peaks") or []) if isinstance(item, Mapping)]
    if not pairs and not unmatched:
        return None

    def cell(value: Any, field: str) -> str:
        return "–" if value in (None, "") else format_quantity(value, field=field)

    entries: list[tuple[float, list[str]]] = []
    for item in pairs:
        entries.append(
            (
                _safe_float(item.get("observed_position")) or 0.0,
                [
                    cell(item.get("observed_position"), "position"),
                    cell(item.get("observed_d_spacing"), "d_spacing"),
                    cell(item.get("observed_intensity"), "relative_intensity"),
                    cell(item.get("reference_position"), "position"),
                    cell(item.get("reference_d_spacing"), "d_spacing"),
                    cell(item.get("delta_position"), "mean_delta_position"),
                    "matched",
                ],
            )
        )
    for item in unmatched:
        entries.append(
            (
                _safe_float(item.get("position")) or 0.0,
                [
                    cell(item.get("position"), "position"),
                    cell(item.get("d_spacing"), "d_spacing"),
                    cell(item.get("intensity"), "relative_intensity"),
                    "–",
                    "–",
                    "–",
                    "unassigned",
                ],
            )
        )
    entries.sort(key=lambda entry: entry[0])
    candidate = xrd_candidate_display_name(top, target="unicode") or _format_value(top.get("candidate_name"))
    return (
        f"Observed Peaks vs. Reference ({candidate})",
        ["Obs. 2θ (°)", "Obs. d (Å)", "Obs. Intensity", "Ref. 2θ (°)", "Ref. d (Å)", "Δ2θ (°)", "Assignment"],
        [row for _position, row in entries],
    )


def _xrd_candidate_consensus_note(record: dict) -> str:
    """One sentence on whether the ranked candidates agree on a composition.

    Open databases hold many entries for one phase, so a ranked list that is all
    the same formula is stronger evidence for that composition than its top
    score alone suggests; a mixed list means the composition is still open.
    """
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return ""
    formulas: list[str] = []
    for row in record.get("rows") or []:
        if not isinstance(row, Mapping):
            continue
        formula = str(
            row.get("formula_unicode") or row.get("formula_pretty") or row.get("formula") or row.get("chemical_formula") or ""
        ).strip()
        if formula:
            formulas.append(normalize_report_text(formula))
    if len(formulas) < 2:
        return ""
    distinct = list(dict.fromkeys(formula.replace(" ", "") for formula in formulas))
    if len(distinct) == 1:
        return (
            f"All {len(formulas)} ranked candidates share the composition {distinct[0]}, so the compositional "
            "assignment is consistent across the ranked set even though individual database entries differ."
        )
    return (
        f"The {len(formulas)} ranked candidates span {len(distinct)} distinct compositions "
        f"({', '.join(distinct[:4])}{', …' if len(distinct) > 4 else ''}); the composition is not settled by ranking alone."
    )


def _format_integerish(value: Any) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return _format_value(value)
    if numeric.is_integer():
        return str(int(numeric))
    return format_significant_figures(numeric, DEFAULT_SIG_FIGS)


def _xrd_candidate_curated_rows(record: dict, *, max_rows: int = 25) -> tuple[list[str], list[list[str]]] | None:
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return None
    rows = record.get("rows") or []
    if not rows:
        return None

    matrix: list[list[str]] = []
    for row in rows[:max_rows]:
        evidence = dict(row.get("evidence") or {})
        matrix.append(
            [
                _format_integerish(row.get("rank")),
                xrd_candidate_display_name(row, target="unicode") or _format_value(row.get("candidate_name")),
                _format_value(row.get("formula") or row.get("chemical_formula") or row.get("pretty_formula")),
                format_quantity(row.get("normalized_score"), field="normalized_score"),
                _format_value(row.get("confidence_band") or row.get("match_status")),
                _format_integerish(evidence.get("shared_peak_count")),
                format_quantity(evidence.get("coverage_ratio"), field="coverage_ratio"),
                _format_value(row.get("provider") or row.get("library_provider") or row.get("source_provider")),
            ]
        )
    if not matrix:
        return None
    return ["Rank", "Candidate", "Formula", "Score", "Status", "Shared Peaks", "Coverage", "Provider"], matrix


def _tga_major_events(record: dict, *, limit: int = 3) -> list[list[str]]:
    if str(record.get("analysis_type") or "").upper() != "TGA":
        return []

    scored: list[tuple[float, dict]] = []
    for row in (record.get("rows") or []):
        if not isinstance(row, dict):
            continue
        loss = _safe_float(row.get("mass_loss_percent"))
        scored.append((loss if loss is not None else float("-inf"), row))

    scored.sort(key=lambda item: item[0], reverse=True)
    top = [row for _, row in scored[:limit] if row]

    output = []
    for idx, row in enumerate(top, start=1):
        output.append(
            [
                f"Event {idx}",
                format_quantity(row.get("midpoint_temperature"), field="midpoint_temperature"),
                format_quantity(row.get("mass_loss_percent"), field="mass_loss_percent"),
                format_quantity(row.get("residual_percent"), field="residual_percent"),
            ]
        )
    return output


_XRD_EVIDENCE_SUMMARY_ROWS = 5


def _appendix_full_rows(record: dict) -> tuple[list[str], list[list[str]]] | None:
    """The closing appendix table, unless an earlier appendix table already shows the same rows."""
    is_xrd = str(record.get("analysis_type") or "").upper() == "XRD"
    if is_xrd and len(record.get("rows") or []) <= _XRD_EVIDENCE_SUMMARY_ROWS:
        return None  # the candidate evidence summary lists every candidate
    return _record_full_rows(record)


def _record_full_rows(record: dict) -> tuple[list[str], list[list[str]]] | None:
    if str(record.get("analysis_type") or "").upper() == "XRD":
        return _xrd_candidate_curated_rows(record)

    headers = _record_headers(record)
    if not headers:
        return None
    analysis_type = str(record.get("analysis_type") or "").upper()
    rows = [
        [
            _format_table_cell_value(
                analysis_type=analysis_type,
                header=header,
                value=row.get(header),
            )
            for header in headers
        ]
        for row in (record.get("rows") or [])
    ]
    if not rows:
        return None
    return headers, rows


def _select_record_for_dataset(records: list[dict], dataset_key: str, analysis_type: str | None) -> dict | None:
    candidates = [record for record in records if record.get("dataset_key") == dataset_key]
    if not candidates:
        return None
    if analysis_type:
        normalized = analysis_type.upper()
        filtered = [record for record in candidates if str(record.get("analysis_type") or "").upper() == normalized]
        if filtered:
            stable = [record for record in filtered if record.get("status") == "stable"]
            return stable[0] if stable else filtered[0]
    stable = [record for record in candidates if record.get("status") == "stable"]
    return stable[0] if stable else candidates[0]


def _comparison_dataset_label(dataset_key: str, datasets: dict, records: list[dict], analysis_type: str | None) -> str:
    record = _select_record_for_dataset(records, dataset_key, analysis_type)
    return _paper_display_label(dataset_key, datasets, record=record)


def _comparison_missing_metadata(selected: list[str], datasets: dict, *, analysis_type: str | None = None) -> list[str]:
    normalized = str(analysis_type or "").upper()
    if normalized == "TGA":
        required = (("heating_rate", "heating rate"), ("atmosphere", "atmosphere"))
    elif normalized == "XRD":
        required = (("xrd_wavelength_angstrom", "wavelength"), ("xrd_axis_unit", "xrd axis unit"))
    else:
        required = (("heating_rate", "heating rate"),)
    missing: list[str] = []
    for key, label in required:
        if any(not ((getattr(datasets.get(dataset_key), "metadata", {}) or {}).get(key)) for dataset_key in selected):
            missing.append(label)
    return missing


def _comparison_limitation_sentence(*, missing_metadata: list[str], excluded_labels: list[str], partial: bool) -> str:
    fragments = []
    if excluded_labels:
        fragments.append(
            "comparable metrics are not yet available for "
            + (excluded_labels[0] if len(excluded_labels) == 1 else f"{', '.join(excluded_labels[:-1])}, and {excluded_labels[-1]}")
        )
    if missing_metadata:
        fragments.append(
            "key metadata are incomplete, including "
            + (missing_metadata[0] if len(missing_metadata) == 1 else f"{', '.join(missing_metadata[:-1])}, and {missing_metadata[-1]}")
        )
    if not fragments:
        return ""
    scope = "partial rather than comprehensive" if partial else "comparative rather than definitive"
    return f"Because {'; '.join(fragments)}, this interpretation should be treated as {scope}."


def _build_tga_comparison_interpretation(
    metrics: list[dict[str, Any]],
    *,
    excluded_labels: list[str],
    missing_metadata: list[str],
) -> str:
    def behavior_from_metric(metric: dict[str, Any]) -> str:
        signals = metric.get("signals") or {}
        class_inference = signals.get("material_class_inference") or {}
        class_type = str(class_inference.get("material_class") or "")
        mass_balance = signals.get("mass_balance_assessment") or {}
        if str(mass_balance.get("status") or "") in {"strong_match", "plausible_match"}:
            pathway = str(mass_balance.get("pathway") or "").strip()
            if pathway:
                return f"mass balance is consistent with near-complete {pathway}"
            if class_type == "hydrate_salt":
                return "mass balance is consistent with near-complete dehydration to an expected anhydrous residue"
            if class_type == "carbonate_inorganic":
                return "mass balance is consistent with near-complete decarbonation to a stable oxide-rich residue"
            if class_type == "hydroxide_to_oxide":
                return "mass balance is consistent with dehydroxylation toward a stable oxide residue"
            if class_type == "oxalate_multistage_inorganic":
                return "mass balance is consistent with a multistage gas-loss conversion to a stable residue"
            if class_type == "generic_inorganic_salt_or_mineral":
                return "mass balance is consistent with conversion to an expected stable inorganic residue"
        if float(metric["mass_loss"]) >= 90.0 and float(metric["residue"]) <= 10.0:
            return "metrics indicate extensive decomposition over the recorded range"
        return "metrics indicate partial conversion with retained residue, requiring class-specific context for mechanistic assignment"

    def pathway_from_metric(metric: dict[str, Any]) -> str | None:
        signals = metric.get("signals") or {}
        class_inference = signals.get("material_class_inference") or {}
        class_type = str(class_inference.get("material_class") or "")
        mass_balance = signals.get("mass_balance_assessment") or {}
        if str(mass_balance.get("status") or "") not in {"strong_match", "plausible_match"}:
            return None
        specific_pathway = str(mass_balance.get("pathway") or "").strip()
        if specific_pathway:
            return specific_pathway
        if class_type == "hydrate_salt":
            return "dehydration toward an anhydrous inorganic end-product"
        if class_type == "carbonate_inorganic":
            return "decarbonation toward an oxide-rich inorganic end-product"
        if class_type == "hydroxide_to_oxide":
            return "dehydroxylation toward an oxide end-product"
        if class_type == "oxalate_multistage_inorganic":
            return "multistage oxalate gas-loss conversion toward a stable inorganic end-product"
        if class_type == "generic_inorganic_salt_or_mineral":
            return "class-consistent conversion toward a stable inorganic end-product"
        return "class-consistent conversion toward a stable end-product"

    if len(metrics) >= 2:
        mass_losses = [float(item["mass_loss"]) for item in metrics]
        residues = [float(item["residue"]) for item in metrics]
        step_counts = [int(item["step_count"]) for item in metrics]
        highest_loss = max(metrics, key=lambda item: float(item["mass_loss"]))
        lowest_loss = min(metrics, key=lambda item: float(item["mass_loss"]))

        text = (
            "Across the reportable TGA datasets, total mass loss spans "
            f"{format_quantity(min(mass_losses), field='total_mass_loss_percent')}% to "
            f"{format_quantity(max(mass_losses), field='total_mass_loss_percent')}%, "
            f"final residue spans {format_quantity(min(residues), field='residue_percent')}% to "
            f"{format_quantity(max(residues), field='residue_percent')}%, "
            f"and resolved step counts range from {min(step_counts)} to {max(step_counts)}. "
            f"{highest_loss['dataset']} shows the highest overall mass-loss extent, whereas {lowest_loss['dataset']} retains comparatively higher residue."
        )
        chemistry_entries = []
        for metric in metrics:
            pathway = pathway_from_metric(metric)
            if pathway:
                chemistry_entries.append((metric["dataset"], pathway))
        if len(chemistry_entries) >= 2:
            first_name, first_pathway = chemistry_entries[0]
            second_name, second_pathway = chemistry_entries[1]
            text = (
                f"{text} Chemistry-aware interpretation indicates {first_name} is consistent with {first_pathway}, "
                f"while {second_name} is consistent with {second_pathway}. "
                "The compared TGA datasets differ not only in total mass loss and final residue, but also in the chemistry "
                "of the expected final solid products. A higher residue may reflect retention of a stable inorganic end-product "
                "rather than incomplete conversion. Accordingly, these runs should be interpreted as different transformation "
                "pathways, not simply as different degrees of decomposition."
            )
        elif len(chemistry_entries) == 1:
            only_name, only_pathway = chemistry_entries[0]
            text = (
                f"{text} For {only_name}, class-aware mass-balance evidence is consistent with {only_pathway}. "
                "Even when residue differs across runs, higher residue does not automatically indicate less complete conversion; "
                "it can reflect retention of a different stable solid end-product."
            )
        else:
            text = (
                f"{text} Residue differences should be interpreted with pathway context: higher residue does not automatically "
                "mean less complete conversion and may reflect different stable end-products."
            )
    elif len(metrics) == 1:
        only = metrics[0]
        behavior = behavior_from_metric(only)
        pathway = pathway_from_metric(only)
        chemistry_tail = ""
        if pathway:
            chemistry_tail = (
                f" The inferred pathway is {pathway}; retained residue should therefore be interpreted with end-product chemistry "
                "rather than as a simple proxy for decomposition completeness."
            )
        text = (
            f"Within the current comparison workspace, only {only['dataset']} produced reportable TGA summary metrics. "
            f"That dataset shows total mass loss of {format_quantity(only['mass_loss'], field='total_mass_loss_percent')}%, "
            f"final residue of {format_quantity(only['residue'], field='residue_percent')}%, "
            f"and {int(only['step_count'])} resolved decomposition steps; {behavior}.{chemistry_tail}"
        )
    else:
        text = "None of the selected datasets currently provide reportable TGA comparison metrics."

    limitation = _comparison_limitation_sentence(
        missing_metadata=missing_metadata,
        excluded_labels=excluded_labels,
        partial=len(metrics) <= 1 or bool(excluded_labels),
    )
    return f"{text} {limitation}".strip()


def _build_generic_comparison_interpretation(
    analysis_type: str,
    metrics: list[dict[str, Any]],
    *,
    excluded_labels: list[str],
    missing_metadata: list[str],
) -> str:
    if len(metrics) >= 2:
        text = (
            f"The {analysis_type} comparison shows measurable differences across the selected datasets. "
            "Review key metrics together with method context before drawing definitive mechanistic conclusions."
        )
    elif len(metrics) == 1:
        text = f"Only one {analysis_type} dataset currently has reportable metrics, so cross-dataset interpretation remains partial."
    else:
        text = f"No {analysis_type} metrics were available for comparison interpretation."

    limitation = _comparison_limitation_sentence(
        missing_metadata=missing_metadata,
        excluded_labels=excluded_labels,
        partial=len(metrics) <= 1 or bool(excluded_labels),
    )
    return f"{text} {limitation}".strip()


def _build_comparison_payload(comparison_workspace: dict | None, datasets: dict, records: list[dict]) -> dict[str, Any] | None:
    comparison_workspace = comparison_workspace or {}
    selected = comparison_workspace.get("selected_datasets") or []
    if not selected:
        return None

    analysis_type = str(comparison_workspace.get("analysis_type") or "N/A")
    normalized_analysis = analysis_type.upper()

    overview = {
        "Analysis Type": analysis_type,
        "Compared Datasets": ", ".join(
            _comparison_dataset_label(dataset_key, datasets, records, normalized_analysis)
            for dataset_key in selected
        ),
        "Saved Figure": comparison_workspace.get("figure_key") or "Not recorded",
    }

    metric_headers: list[str]
    metric_rows: list[list[str]] = []
    reportable_metric_records: list[dict[str, Any]] = []
    excluded_dataset_labels: list[str] = []
    missing_metadata = _comparison_missing_metadata(selected, datasets, analysis_type=normalized_analysis)

    if normalized_analysis == "TGA":
        metric_headers = ["Dataset", "Total Mass Loss (%)", "Final Residue (%)", "Step Count"]
        for dataset_key in selected:
            dataset_name = _comparison_dataset_label(dataset_key, datasets, records, normalized_analysis)
            record = _select_record_for_dataset(records, dataset_key, normalized_analysis)
            summary = (record or {}).get("summary") or {}
            mass_loss = _safe_float(summary.get("total_mass_loss_percent"))
            residue = _safe_float(summary.get("residue_percent"))
            step_count_raw = summary.get("step_count")
            step_count = int(step_count_raw) if isinstance(step_count_raw, (int, float)) else None
            if mass_loss is None or residue is None or step_count is None:
                excluded_dataset_labels.append(dataset_name)
                continue
            payload = {
                "dataset": dataset_name,
                "mass_loss": mass_loss,
                "residue": residue,
                "step_count": step_count,
                "signals": tga_mechanism_signals(
                    summary,
                    (record or {}).get("rows") or [],
                    metadata=(record or {}).get("metadata") or {},
                    dataset_key=str(dataset_key),
                ),
            }
            reportable_metric_records.append(payload)
            metric_rows.append(
                [
                    dataset_name,
                    format_quantity(mass_loss, field="total_mass_loss_percent"),
                    format_quantity(residue, field="residue_percent"),
                    _format_value(step_count),
                ]
            )
        interpretation = _build_tga_comparison_interpretation(
            reportable_metric_records,
            excluded_labels=excluded_dataset_labels,
            missing_metadata=missing_metadata,
        )
    else:
        metric_headers = ["Dataset", "Primary Metrics"]
        for dataset_key in selected:
            dataset_name = _comparison_dataset_label(dataset_key, datasets, records, normalized_analysis)
            record = _select_record_for_dataset(records, dataset_key, normalized_analysis)
            if record is None:
                excluded_dataset_labels.append(dataset_name)
                continue
            metric = _record_metric_snapshot(record or {})
            reportable_metric_records.append({"dataset": dataset_name})
            metric_rows.append([dataset_name, metric])
        interpretation = _build_generic_comparison_interpretation(
            analysis_type,
            reportable_metric_records,
            excluded_labels=excluded_dataset_labels,
            missing_metadata=missing_metadata,
        )

    appendix_overview = _table_payload(
        {
            "saved_at": comparison_workspace.get("saved_at"),
            "notes": comparison_workspace.get("notes"),
            "batch_run_id": comparison_workspace.get("batch_run_id"),
            "batch_template_label": comparison_workspace.get("batch_template_label"),
            "batch_template_id": comparison_workspace.get("batch_template_id"),
            "batch_completed_at": comparison_workspace.get("batch_completed_at"),
        }
    )

    return {
        "overview": _table_payload(overview),
        "metric_headers": metric_headers,
        "metric_rows": metric_rows,
        "interpretation": interpretation,
        "reportable_count": len(reportable_metric_records),
        "missing_metadata": missing_metadata,
        "excluded_labels": excluded_dataset_labels,
        "excluded_note": (
            "Excluded from metric comparison (pending or not reportable): "
            + ", ".join(excluded_dataset_labels)
            if excluded_dataset_labels
            else ""
        ),
        "appendix_overview": appendix_overview,
        "appendix_batch_rows": _comparison_batch_rows(comparison_workspace),
    }


def _build_executive_summary_intro(records: list[dict], datasets: dict, comparison_payload: dict[str, Any] | None) -> str:
    if not records:
        return "This report currently has no analyzable records."

    reportable_tga = [
        record for record in records
        if str(record.get("analysis_type") or "").upper() == "TGA"
        and _safe_float((record.get("summary") or {}).get("total_mass_loss_percent")) is not None
        and _safe_float((record.get("summary") or {}).get("residue_percent")) is not None
    ]
    families = {str(record.get("analysis_type") or "").upper() for record in records}
    if families and families <= {"DSC", "TGA", "DTA"}:
        main_line = "This report summarizes the processed thermal-analysis outputs for the selected datasets."
    else:
        main_line = "This report summarizes the processed characterization outputs for the selected datasets."
    if reportable_tga:
        lead = max(reportable_tga, key=lambda record: float((record.get("summary") or {}).get("total_mass_loss_percent") or 0.0))
        lead_summary = lead.get("summary") or {}
        lead_name = _dataset_label(lead.get("dataset_key"), datasets) if lead.get("dataset_key") else (lead.get("id") or "the leading dataset")
        main_line = (
            "This report summarizes thermogravimetric and related thermal-analysis outputs for the selected datasets. "
            f"Among the processed runs, {lead_name} shows total mass loss of approximately "
            f"{format_quantity(lead_summary.get('total_mass_loss_percent'), field='total_mass_loss_percent')}% "
            f"with final residue near {format_quantity(lead_summary.get('residue_percent'), field='residue_percent')}%."
        )

    limitation = "Interpretation is strongest for reportable runs and should be qualified by dataset completeness."
    if comparison_payload:
        limitation = _comparison_limitation_sentence(
            missing_metadata=comparison_payload.get("missing_metadata") or [],
            excluded_labels=comparison_payload.get("excluded_labels") or [],
            partial=(comparison_payload.get("reportable_count") or 0) <= 1 or bool(comparison_payload.get("excluded_labels")),
        ) or limitation
    return normalize_report_text(f"{main_line} {limitation}")


def _build_executive_summary_rows(records: list[dict], datasets: dict, comparison_payload: dict[str, Any] | None) -> list[list[str]]:
    rows: list[list[str]] = []

    for record in records:
        dataset_name = _dataset_label(record.get("dataset_key"), datasets)
        analysis_type = str(record.get("analysis_type") or "Analysis")
        status = str(record.get("status") or "unknown")
        interpretation_sections = scientific_context_to_report_sections(record.get("scientific_context"))
        interpretation_line = "No interpretation statement recorded."
        preferred_titles = ("Primary Scientific Interpretation", "Scientific Interpretation")
        for title, payload in interpretation_sections:
            if title in preferred_titles and isinstance(payload, dict) and payload:
                interpretation_line = plain_text(_lead_claim(record, payload))
                break
        rows.append(
            [
                dataset_name,
                f"{analysis_type} ({status})",
                _record_metric_snapshot(record),
                interpretation_line,
                _record_confidence_note(record),
            ]
        )

    if comparison_payload:
        excluded = comparison_payload.get("excluded_labels") or []
        compared = comparison_payload.get("reportable_count") or 0
        rows.append(
            [
                "Comparison Set",
                "Cross-dataset comparison",
                f"Reportable datasets: {compared}; pending/not reportable: {len(excluded)}",
                comparison_payload.get("interpretation") or "Comparison interpretation unavailable",
                comparison_payload.get("excluded_note") or "Comparative interpretation depends on metadata completeness and method parity.",
            ]
        )

    return rows


def _lead_claim(record: Mapping[str, Any], claims: Mapping[str, Any]) -> str:
    """The claim that best states a record's finding.

    For FTIR and Raman the first claim only restates the workflow; the
    claim about the match outcome that follows it is preferred.
    """
    values = list(claims.items())
    if str(record.get("analysis_type") or "").upper() in {"FTIR", "RAMAN"} and len(values) > 1:
        values = values[1:]
    return str(values[0][1]) if values else ""


def _xrd_conclusion_sentence(record: dict) -> str:
    """State the phase-screening outcome with the numbers that support it."""
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return ""
    summary = record.get("summary") or {}
    sample = _paper_display_label(record.get("dataset_key"), {}, record=record)
    status = str(summary.get("match_status") or "").strip().lower()
    if not _xrd_has_best_candidate(summary) or status == "not_run":
        return f"In XRD scope, no reference candidate could be ranked for {sample}; the pattern remains unassigned."
    candidate = _xrd_best_candidate_name(summary)
    details = [f"score {format_quantity(_xrd_best_candidate_score(summary), field='top_candidate_score')}"]
    shared = summary.get("top_candidate_shared_peak_count")
    peak_count = summary.get("peak_count")
    if shared not in (None, ""):
        shared_text = f"{_format_integerish(shared)} shared peaks"
        if peak_count not in (None, ""):
            shared_text = f"{_format_integerish(shared)} of {_format_integerish(peak_count)} observed peaks matched"
        details.append(shared_text)
    mean_delta = summary.get("top_candidate_mean_delta_position")
    if mean_delta not in (None, ""):
        details.append(f"mean |Δ2θ| {format_quantity(mean_delta, field='mean_delta_position')}°")
    confidence = _confidence_phrase(summary.get("confidence_band"))
    if confidence:
        details.append(confidence.lstrip(", "))
    evidence = ", ".join(details)
    if status == "matched":
        outcome = f"qualitative phase screening of {sample} retained {candidate} as the accepted candidate ({evidence})"
    else:
        outcome = f"{candidate} was the best-ranked candidate for {sample} but did not meet the acceptance threshold ({evidence})"
    consensus = _xrd_candidate_consensus_note(record)
    closing = "This is a screening-level assignment from peak positions, not a refined or quantitative phase analysis."
    return " ".join(part for part in (f"In XRD scope, {outcome}.", consensus, closing) if part)


def _spectral_conclusion_sentence(record: dict) -> str:
    """State the FTIR or Raman library-screening outcome with the numbers that support it."""
    analysis_type = str(record.get("analysis_type") or "").upper()
    if analysis_type not in {"FTIR", "RAMAN"}:
        return ""
    summary = record.get("summary") or {}
    sample = _paper_display_label(record.get("dataset_key"), {}, record=record)
    technique = "Raman" if analysis_type == "RAMAN" else "FTIR"
    status = str(summary.get("match_status") or "").strip().lower()
    score = format_quantity(summary.get("top_match_score"), field="top_match_score")
    library = str(summary.get("library_provider") or "").strip()
    library_text = f"the {readable_value(library)} library" if library else "the reference library"
    if status == "matched" and summary.get("top_match_name"):
        similarity = _similarity_phrase(summary.get("confidence_band"))
        return (
            f"In {technique} scope, the spectrum of {sample} best matches {summary.get('top_match_name')} "
            f"in {library_text} (score {score}{similarity}). "
            "A spectral library match is screening evidence, not a confirmed identification."
        )
    if status == "library_unavailable":
        return f"In {technique} scope, {library_text} was not available, so {sample} was not matched."
    if status:
        return (
            f"In {technique} scope, no reference spectrum in {library_text} passed the acceptance threshold "
            f"for {sample} (best score {score})."
        )
    return ""


def _build_final_conclusion_paragraph(records: list[dict], comparison_payload: dict[str, Any] | None) -> str:
    if not records:
        return "No validated analysis results were available to support a final scientific conclusion."

    def classify_tga_behavior(record: dict, mass_loss: float, residue: float, step_count: str) -> str:
        signals = tga_mechanism_signals(
            record.get("summary") or {},
            record.get("rows") or [],
            metadata=record.get("metadata") or {},
            dataset_key=str(record.get("dataset_key") or ""),
        )
        class_inference = signals.get("material_class_inference") or {}
        class_type = str(class_inference.get("material_class") or "")
        mass_balance = signals.get("mass_balance_assessment") or {}
        pathway = str(mass_balance.get("pathway") or "").strip()
        if str(mass_balance.get("status") or "") in {"strong_match", "plausible_match"}:
            if pathway:
                return f"behavior consistent with {pathway}"
            if class_type == "hydrate_salt":
                return "near-complete dehydration to an expected stable anhydrous residue"
            if class_type == "carbonate_inorganic":
                return "near-complete decarbonation to a stable oxide-rich residue"
            if class_type == "hydroxide_to_oxide":
                return "dehydroxylation toward an expected stable oxide residue"
            if class_type == "oxalate_multistage_inorganic":
                return "a multistage gas-loss conversion toward a stable final residue"
            if class_type == "generic_inorganic_salt_or_mineral":
                return "conversion to an expected stable inorganic residue"
        step_value = _safe_float(step_count)
        if mass_loss >= 90.0 and residue <= 10.0:
            return "near-complete decomposition with minimal residue"
        if residue >= 40.0 or mass_loss <= 60.0:
            return "partial decomposition with substantial residue-forming behavior"
        if step_value is not None and step_value >= 3:
            return "multi-step decomposition with notable residue retention"
        return "partial decomposition with moderate residue retention"

    tga_records = []
    for record in records:
        if str(record.get("analysis_type") or "").upper() != "TGA":
            continue
        summary = record.get("summary") or {}
        mass_loss = _safe_float(summary.get("total_mass_loss_percent"))
        residue = _safe_float(summary.get("residue_percent"))
        if mass_loss is None or residue is None:
            continue
        tga_records.append((record, mass_loss, residue, _format_value(summary.get("step_count"))))

    tga_conclusion = ""
    if len(tga_records) >= 2:
        low_residue = min(tga_records, key=lambda item: item[2])
        high_residue = max(tga_records, key=lambda item: item[2])
        low_name = _paper_display_label(low_residue[0].get("dataset_key"), {}, record=low_residue[0])
        high_name = _paper_display_label(high_residue[0].get("dataset_key"), {}, record=high_residue[0])
        low_behavior = classify_tga_behavior(low_residue[0], low_residue[1], low_residue[2], low_residue[3])
        high_behavior = classify_tga_behavior(high_residue[0], high_residue[1], high_residue[2], high_residue[3])
        tga_conclusion = (
            f"In TGA scope, {low_name} shows {low_behavior} "
            f"(mass loss {format_quantity(low_residue[1], field='total_mass_loss_percent')}%, "
            f"residue {format_quantity(low_residue[2], field='residue_percent')}%, step count {low_residue[3]}), "
            f"whereas {high_name} shows {high_behavior} "
            f"(mass loss {format_quantity(high_residue[1], field='total_mass_loss_percent')}%, "
            f"residue {format_quantity(high_residue[2], field='residue_percent')}%, step count {high_residue[3]})."
        )
    elif len(tga_records) == 1:
        only = tga_records[0]
        only_name = _paper_display_label(only[0].get("dataset_key"), {}, record=only[0])
        only_behavior = classify_tga_behavior(only[0], only[1], only[2], only[3])
        tga_conclusion = (
            f"In TGA scope, {only_name} shows {only_behavior} "
            f"(mass loss {format_quantity(only[1], field='total_mass_loss_percent')}%, "
            f"residue {format_quantity(only[2], field='residue_percent')}%, step count {only[3]})."
        )

    families: list[str] = []
    for record in records:
        analysis = str(record.get("analysis_type") or "").upper()
        if analysis in {"KISSINGER", "OZAWA-FLYNN-WALL", "FRIEDMAN", "KISSINGER-AKAHIRA-SUNOSE", "VYAZOVKIN"}:
            label = "kinetics"
        elif analysis == "PEAK DECONVOLUTION":
            label = "peak deconvolution"
        elif analysis in {"DSC", "TGA", "DTA"}:
            label = analysis
        elif analysis in {"XRD", "FTIR"}:
            label = analysis
        elif analysis == "RAMAN":
            label = "Raman"
        else:
            label = analysis.lower() or "other analyses"
        if label not in families:
            families.append(label)

    if not families:
        sentence = "The report compiles the available thermal-analysis outputs, but no reportable analysis family was available for synthesis."
    elif len(families) == 1:
        sentence = f"The report provides a focused synthesis of the {families[0]} findings and their methodological constraints."
    else:
        sentence = (
            "The report integrates findings across "
            + ", ".join(families[:-1])
            + f", and {families[-1]}, providing a multi-technique interpretation rather than a single-modality conclusion."
        )
    if tga_conclusion:
        sentence = f"{sentence} {tga_conclusion}"
    for record in records:
        record_conclusion = _xrd_conclusion_sentence(record) or _spectral_conclusion_sentence(record)
        if record_conclusion:
            sentence = f"{sentence} {record_conclusion}"

    limitation = "Metadata limitations reduce mechanistic certainty and the conclusions should be treated as condition-dependent."
    if comparison_payload:
        limitation = _comparison_limitation_sentence(
            missing_metadata=comparison_payload.get("missing_metadata") or [],
            excluded_labels=comparison_payload.get("excluded_labels") or [],
            partial=(comparison_payload.get("reportable_count") or 0) <= 1 or bool(comparison_payload.get("excluded_labels")),
        ) or limitation
    return normalize_report_text(f"{sentence} {limitation}")


def _analysis_family_label(analysis_type: str | None) -> str:
    normalized = str(analysis_type or "").upper()
    if normalized in {"KISSINGER", "OZAWA-FLYNN-WALL", "FRIEDMAN", "KISSINGER-AKAHIRA-SUNOSE", "VYAZOVKIN"}:
        return "Kinetics"
    if normalized == "PEAK DECONVOLUTION":
        return "Peak Deconvolution"
    return normalized or "Unknown"


def _capitalize_first(text: str) -> str:
    """Sentence-start capital for labels derived from file names ("polymer run" -> "Polymer run")."""
    return text[:1].upper() + text[1:] if text[:1].islower() else text


def _build_pdf_abstract_layout(records: list[dict], datasets: dict) -> tuple[str, list[str]]:
    if not records:
        return ("No analyzable records were available for abstract-level synthesis.", [])

    family_counts: dict[str, int] = {}
    for record in records:
        family = _analysis_family_label(record.get("analysis_type"))
        family_counts[family] = family_counts.get(family, 0) + 1
    family_phrase = ", ".join(f"{family} (n={count})" for family, count in family_counts.items())
    family_keys = {str(key).upper() for key in family_counts}
    if family_keys == {"XRD"}:
        record_phrase = "processed XRD characterization record" if len(records) == 1 else "processed XRD characterization records"
    elif family_keys and family_keys.issubset({"DSC", "TGA", "DTA", "KINETICS", "PEAK DECONVOLUTION"}):
        record_phrase = "processed thermal-analysis records"
    else:
        record_phrase = "processed materials characterization records"
    abstract = (
        f"This report presents a scientific synthesis of the {record_phrase}. "
        f"The analyzed families were {family_phrase}. "
        "Interpretations are evidence-linked and uncertainty-qualified at the analysis level."
    )

    def clean_sentence(text: str) -> str:
        cleaned = normalize_report_text(text).strip()
        while ".." in cleaned:
            cleaned = cleaned.replace("..", ".")
        cleaned = cleaned.rstrip(" ;,:")
        if cleaned and cleaned[-1] not in ".!?":
            cleaned = f"{cleaned}."
        return cleaned

    bullets: list[str] = []
    for record in records:
        dataset_name = _paper_display_label(record.get("dataset_key"), datasets, record=record)
        analysis_label = _analysis_family_label(record.get("analysis_type"))
        key_findings = _record_metric_snapshot(record) or "key findings were not fully reportable"
        primary_line = ""
        sections = scientific_context_to_report_sections(record.get("scientific_context"))
        for title, payload in sections:
            if title == "Primary Scientific Interpretation" and isinstance(payload, dict) and payload:
                primary_line = plain_text(_lead_claim(record, payload)).split(". ")[0]
                break
        if primary_line:
            bullet = f"{dataset_name} ({analysis_label}): {key_findings}. {primary_line}"
        else:
            bullet = f"{dataset_name} ({analysis_label}): {key_findings}"
        bullets.append(_capitalize_first(clean_sentence(bullet)))
    return normalize_report_text(abstract), bullets[:3]


_DIFFRACTION_AND_SPECTRAL_TYPES = {"XRD", "FTIR", "RAMAN"}


def _dataset_analysis_type(dataset_key: str, dataset, records: list[dict] | None) -> str:
    data_type = str(getattr(dataset, "data_type", "") or "").upper()
    if data_type and data_type != "UNKNOWN":
        return data_type
    for record in records or []:
        if record.get("dataset_key") == dataset_key:
            return str(record.get("analysis_type") or "").upper()
    return ""


def _dataset_axis_extent(dataset) -> tuple[float, float, int] | None:
    """(min, max, point count) of the measured axis, or None when it cannot be read."""
    try:
        axis = dataset.data["temperature"].dropna()
        if len(axis) == 0:
            return None
        return float(axis.min()), float(axis.max()), int(len(axis))
    except Exception:
        return None


def _xrd_wavelengths(dataset_key: str, dataset, records: list[dict] | None) -> tuple[float | None, float | None]:
    """(wavelength recorded in the source file, wavelength the analysis actually used), in Å."""
    metadata = getattr(dataset, "metadata", {}) or {}
    analysis_wavelength = None
    for record in records or []:
        if record.get("dataset_key") != dataset_key or str(record.get("analysis_type") or "").upper() != "XRD":
            continue
        method_context = (record.get("processing") or {}).get("method_context") or {}
        analysis_wavelength = _safe_float(method_context.get("xrd_wavelength_angstrom"))
        break
    return _safe_float(metadata.get("xrd_wavelength_angstrom")), analysis_wavelength


def _build_xrd_experimental_prose(dataset_key: str, dataset, datasets: dict, records: list[dict] | None) -> str:
    """Experimental paragraph for a diffraction pattern.

    Heating rate and atmosphere describe a thermal run; a diffractogram is
    characterised by its radiation, angular range and sampling instead.
    """
    metadata = getattr(dataset, "metadata", {}) or {}
    sample = _paper_display_label(dataset_key, datasets)
    source_file = metadata.get("file_name") or metadata.get("display_name") or "Not recorded"
    instrument = metadata.get("instrument") or "Not recorded"

    source_wavelength, analysis_wavelength = _xrd_wavelengths(dataset_key, dataset, records)
    missing = [label for key, label in (("file_name", "source file"), ("instrument", "instrument")) if metadata.get(key) in (None, "", [], {})]
    if source_wavelength is not None:
        radiation = f"Radiation wavelength: {format_significant_figures(source_wavelength, 5)} Å (recorded in the source metadata)."
    elif analysis_wavelength is not None:
        radiation = (
            f"Radiation wavelength: not recorded in the source file; the analysis assumed "
            f"{format_significant_figures(analysis_wavelength, 5)} Å, so d-spacings and the phase match depend on that assumption."
        )
        missing.append("radiation wavelength")
    else:
        radiation = "Radiation wavelength: Not recorded."
        missing.append("radiation wavelength")

    extent = _dataset_axis_extent(dataset)
    scan = ""
    if extent is not None:
        axis_min, axis_max, points = extent
        scan = f"The pattern spans {axis_min:.2f}–{axis_max:.2f}° 2θ ({points} points"
        if points > 1:
            scan += f", mean step {(axis_max - axis_min) / (points - 1):.3f}°"
        scan += "). "

    completeness = "Metadata completeness is adequate for qualitative phase screening."
    if missing:
        listed = missing[0] if len(missing) == 1 else f"{', '.join(missing[:-1])} and {missing[-1]}"
        completeness = f"Metadata completeness is limited; not recorded fields include {listed}."
    return normalize_report_text(
        f"{_capitalize_first(sample)} was analyzed from source file {source_file}. "
        f"Instrument: {instrument}. {radiation} {scan}{completeness}"
    )


def _spectral_axis_unit(dataset_key: str, dataset, records: list[dict] | None) -> str:
    """Axis unit of an FTIR or Raman spectrum, e.g. "cm⁻¹"."""
    for record in records or []:
        if record.get("dataset_key") == dataset_key:
            unit = (record.get("summary") or {}).get("spectral_axis_unit_effective")
            if unit:
                return normalize_report_text(unit)
    unit = str((getattr(dataset, "units", {}) or {}).get("temperature") or "").strip()
    return normalize_report_text(unit.replace("cm^-1", "cm⁻¹")) if unit else ""


def _build_spectral_experimental_prose(dataset_key: str, dataset, datasets: dict, records: list[dict] | None) -> str:
    """Experimental paragraph for an FTIR or Raman spectrum.

    Heating rate and atmosphere describe a thermal run; a spectrum is
    characterised by its axis range and sampling instead.
    """
    metadata = getattr(dataset, "metadata", {}) or {}
    sample = _paper_display_label(dataset_key, datasets)
    source_file = metadata.get("file_name") or metadata.get("display_name") or "Not recorded"
    instrument = metadata.get("instrument") or "Not recorded"
    missing = [label for key, label in (("file_name", "source file"), ("instrument", "instrument")) if metadata.get(key) in (None, "", [], {})]
    extent = _dataset_axis_extent(dataset)
    scan = ""
    if extent is not None:
        axis_min, axis_max, points = extent
        unit = _spectral_axis_unit(dataset_key, dataset, records)
        unit_text = f" {unit}" if unit else ""
        scan = f"The spectrum spans {axis_min:.0f}–{axis_max:.0f}{unit_text} ({points} points). "
    completeness = "Metadata completeness is adequate for library screening."
    if missing:
        listed = missing[0] if len(missing) == 1 else f"{', '.join(missing[:-1])} and {missing[-1]}"
        completeness = f"Metadata completeness is limited; not recorded fields include {listed}."
    return normalize_report_text(
        f"{_capitalize_first(sample)} was analyzed from source file {source_file}. "
        f"Instrument: {instrument}. {scan}{completeness}"
    )


def _build_experimental_prose_block(dataset_key: str, dataset, datasets: dict, records: list[dict] | None = None) -> str:
    analysis_type = _dataset_analysis_type(dataset_key, dataset, records)
    if analysis_type == "XRD":
        return _build_xrd_experimental_prose(dataset_key, dataset, datasets, records)
    if analysis_type in {"FTIR", "RAMAN"}:
        return _build_spectral_experimental_prose(dataset_key, dataset, datasets, records)
    metadata = getattr(dataset, "metadata", {}) or {}
    sample = _paper_display_label(dataset_key, datasets)
    source_file = metadata.get("file_name") or metadata.get("display_name") or "Not recorded"
    instrument = metadata.get("instrument") or "Not recorded"
    heating_rate = metadata.get("heating_rate")
    atmosphere = metadata.get("atmosphere") or "Not recorded"
    heating_rate_text = f"{_format_value(heating_rate)}" if heating_rate not in (None, "", [], {}) else "Not recorded"
    missing = []
    for key, label in (
        ("file_name", "source file"),
        ("instrument", "instrument"),
        ("heating_rate", "heating rate"),
        ("atmosphere", "atmosphere"),
    ):
        if metadata.get(key) in (None, "", [], {}):
            missing.append(label)
    completeness = "Metadata completeness is adequate for primary interpretation."
    if missing:
        completeness = (
            "Metadata completeness is limited; not recorded fields include "
            + (missing[0] if len(missing) == 1 else f"{', '.join(missing[:-1])}, and {missing[-1]}")
            + "."
        )
    return normalize_report_text(
        f"{_capitalize_first(sample)} was analyzed from source file {source_file}. "
        f"Instrument: {instrument}. Heating rate: {heating_rate_text}. Atmosphere: {atmosphere}. "
        f"{completeness}"
    )


def _paper_record_heading(record: dict, datasets: dict) -> str:
    analysis = _analysis_family_label(record.get("analysis_type"))
    label = _paper_display_label(record.get("dataset_key"), datasets, record=record)
    return normalize_report_text(f"{analysis}: {label}")


def _is_comparison_figure_caption(value: str) -> bool:
    lowered = str(value or "").lower()
    return "comparison workspace" in lowered or lowered.startswith("comparison ")


def _normalized_caption(value: Any) -> str:
    lowered = str(value or "").lower()
    chars = [char if char.isalnum() else " " for char in lowered]
    return " ".join("".join(chars).split())


def _record_identity_markers(record: dict) -> list[str]:
    metadata = record.get("metadata") or {}
    summary = record.get("summary") or {}
    dataset_key = record.get("dataset_key")
    raw_candidates = [
        dataset_key,
        os.path.basename(str(dataset_key or "")),
        metadata.get("file_name"),
        os.path.basename(str(metadata.get("file_name") or "")),
        metadata.get("display_name"),
        metadata.get("sample_name"),
        summary.get("sample_name"),
    ]
    markers: list[str] = []
    for candidate in raw_candidates:
        normalized = _normalized_caption(candidate)
        if not normalized:
            continue
        if normalized not in markers:
            markers.append(normalized)
        parts = [part for part in normalized.split() if len(part) >= 4]
        if len(parts) >= 2:
            phrase = " ".join(parts)
            if phrase not in markers:
                markers.append(phrase)
    return markers


def _record_identity_tokens(record: dict) -> set[str]:
    metadata = record.get("metadata") or {}
    summary = record.get("summary") or {}
    raw_candidates = [
        record.get("dataset_key"),
        metadata.get("file_name"),
        metadata.get("display_name"),
        metadata.get("sample_name"),
        summary.get("sample_name"),
    ]
    tokens: set[str] = set()
    for candidate in raw_candidates:
        for token in re.findall(r"[a-z0-9]+(?:[_-][a-z0-9]+)+", str(candidate or "").lower()):
            tokens.add(token)
    return tokens


def _caption_matches_record(caption: str, record: dict) -> bool:
    normalized_caption = _normalized_caption(caption)
    if not normalized_caption:
        return False
    for marker in _record_identity_markers(record):
        if len(marker) < 4:
            continue
        if marker in normalized_caption:
            return True
    return False


def _caption_explicitly_conflicts_record(caption: str, record: dict) -> bool:
    caption_tokens = set(re.findall(r"[a-z0-9]+(?:[_-][a-z0-9]+)+", str(caption or "").lower()))
    if not caption_tokens:
        return False
    record_tokens = _record_identity_tokens(record)
    if not record_tokens:
        return False
    return caption_tokens.isdisjoint(record_tokens)


def _record_figure_keys(record: dict) -> list[str]:
    keys = (record.get("artifacts") or {}).get("figure_keys")
    if isinstance(keys, list):
        return [str(item) for item in keys if item not in (None, "")]
    return []


def _record_primary_figure_key(record: dict) -> str | None:
    value = (record.get("artifacts") or {}).get("report_figure_key")
    if value in (None, ""):
        return None
    return str(value)


def select_record_figures(record: dict, figures: dict | None, used: set[str]) -> list[tuple[str, bytes]]:
    figures = figures or {}
    explicit: list[tuple[str, bytes]] = []
    matched: list[tuple[str, bytes]] = []
    safe_generic: list[tuple[str, bytes]] = []

    primary_key = _record_primary_figure_key(record)
    if (
        primary_key
        and primary_key in figures
        and primary_key not in used
        and not _is_comparison_figure_caption(primary_key)
        and not _caption_explicitly_conflicts_record(primary_key, record)
    ):
        used.add(primary_key)
        return [(primary_key, figures[primary_key])]

    preferred_keys = _record_figure_keys(record)
    for key in preferred_keys:
        if _is_comparison_figure_caption(key):
            continue
        if key in figures and key not in used:
            if _caption_explicitly_conflicts_record(key, record):
                continue
            # Artifact-linked figures are record-level intent; prioritize them.
            explicit.append((key, figures[key]))

    if explicit:
        for caption, _ in explicit:
            used.add(caption)
        return explicit

    for caption, png_bytes in figures.items():
        if caption in used:
            continue
        if _is_comparison_figure_caption(caption):
            continue
        if _caption_matches_record(caption, record):
            matched.append((caption, png_bytes))
            continue
        if not _caption_explicitly_conflicts_record(caption, record):
            safe_generic.append((caption, png_bytes))
    if matched:
        for caption, _ in matched:
            used.add(caption)
        return matched

    if safe_generic:
        for caption, _ in safe_generic:
            used.add(caption)
        return safe_generic
    return matched


def _figures_for_record(record: dict, figures: dict | None, used: set[str]) -> list[tuple[str, bytes]]:
    """Backward-compatible alias for record-scoped figure routing."""
    return select_record_figures(record, figures, used)


def select_comparison_figures(
    figures: dict | None,
    used: set[str],
    *,
    comparison_workspace: dict | None = None,
) -> list[tuple[str, bytes]]:
    figures = figures or {}
    comparison_workspace = comparison_workspace or {}
    matched: list[tuple[str, bytes]] = []

    preferred_key = comparison_workspace.get("figure_key")
    if preferred_key and preferred_key in figures and preferred_key not in used and _is_comparison_figure_caption(str(preferred_key)):
        matched.append((str(preferred_key), figures[preferred_key]))
        used.add(str(preferred_key))

    for caption, png_bytes in figures.items():
        if caption in used:
            continue
        if not _is_comparison_figure_caption(caption):
            continue
        matched.append((caption, png_bytes))
        used.add(caption)
    return matched


def _record_main_mini_table(record: dict) -> tuple[list[str], list[list[str]]] | None:
    summary = record.get("summary") or {}
    analysis = str(record.get("analysis_type") or "").upper()
    if analysis == "TGA":
        payload = [
            ["Total Mass Loss (%)", format_quantity(summary.get("total_mass_loss_percent"), field="total_mass_loss_percent")],
            ["Final Residue (%)", format_quantity(summary.get("residue_percent"), field="residue_percent")],
            ["Step Count", _format_value(summary.get("step_count"))],
        ]
    elif analysis == "DSC":
        # PR-9: label from the recorded basis.  A legacy or uncorrected
        # step is never presented with a J/(g·K) label.
        basis = str(summary.get("delta_cp_basis") or "legacy_unknown")
        step_units = summary.get("heat_flow_step_units")
        if basis == "beta_corrected":
            cp_row = ["Delta Cp (J/(g·K))", format_quantity(summary.get("delta_cp"), field="delta_cp")]
        elif basis == "legacy_unknown":
            cp_row = ["Delta Cp (unknown basis — legacy result)", "--"]
        else:
            cp_row = [
                f"Step height ({step_units or 'signal units'})",
                format_quantity(summary.get("heat_flow_step"), field="heat_flow_step"),
            ]
        payload = [
            ["Peak Count", _format_value(summary.get("peak_count"))],
            ["Tg Midpoint (°C)", format_quantity(summary.get("tg_midpoint"), field="tg_midpoint")],
            cp_row,
        ]
    elif analysis == "XRD":
        payload = [
            ["Peak Count", _format_value(summary.get("peak_count"))],
            ["Accepted Match Status", _plain_cell("match_status", summary.get("match_status"))],
            ["Best Candidate", _xrd_best_candidate_name(summary)],
            ["Best Candidate Score", format_quantity(_xrd_best_candidate_score(summary), field="top_candidate_score")],
            ["Confidence Band", _plain_cell("confidence_band", summary.get("confidence_band"))],
            ["Shared Peaks", _format_integerish(summary.get("top_candidate_shared_peak_count"))],
            ["Coverage Ratio", format_quantity(summary.get("top_candidate_coverage_ratio"), field="coverage_ratio")],
            [
                "Mean |Δ2θ| (°)",
                format_quantity(summary.get("top_candidate_mean_delta_position"), field="mean_delta_position"),
            ],
        ]
    elif analysis in {"FTIR", "RAMAN"}:
        # PR-18: surface the effective spectral basis instead of the first
        # three arbitrary summary keys.
        payload = [
            ["Peak Count", _format_value(summary.get("peak_count"))],
            ["Effective Axis", _format_value(summary.get("spectral_axis_unit_effective"))],
            ["Match Status", _plain_cell("match_status", summary.get("match_status"))],
        ]
        if str(summary.get("match_status") or "").strip().lower() == "matched":
            payload += [
                ["Best Match", _format_value(summary.get("top_match_name"))],
                ["Best Match Score", format_quantity(summary.get("top_match_score"), field="top_match_score")],
                ["Similarity Band", _plain_cell("confidence_band", summary.get("confidence_band"))],
            ]
    else:
        payload = []
        for key, value in summary.items():
            if key in {"sample_name", "sample_mass", "heating_rate"} or key in NOISE_FIELDS:
                continue
            payload.append([_plain_label(key, analysis_type=analysis), _plain_cell(key, value)])
            if len(payload) >= 3:
                break
    payload = [row for row in payload if str(row[1]).strip() not in {"N/A", "None", "", "--"}]
    if not payload:
        return None
    return ["Outcome", "Value"], payload


def _processing_step(processing: dict | None, key: str) -> dict:
    processing = processing or {}
    nested = processing.get("signal_pipeline") or {}
    if key in nested and isinstance(nested[key], dict):
        return nested[key]

    nested = processing.get("analysis_steps") or {}
    if key in nested and isinstance(nested[key], dict):
        return nested[key]

    value = processing.get(key)
    return value if isinstance(value, dict) else {}


def _format_processing_step(payload: dict | None) -> str:
    payload = payload or {}
    if not payload:
        return "Not recorded"

    method = readable_value(payload.get("method")) if payload.get("method") not in (None, "") else ""
    details = readable_mapping({key: value for key, value in payload.items() if key != "method"})

    if method and details:
        return f"{method} ({details})"
    if method:
        return method
    if details:
        return details
    return "Recorded"


def _reference_visibility(record: dict) -> str:
    analysis_type = record.get("analysis_type")
    if analysis_type not in {"DSC", "TGA"}:
        return "Not applicable"

    candidate_temperature = None
    rows = record.get("rows") or []
    summary = record.get("summary") or {}
    if analysis_type == "DSC":
        if rows:
            candidate_temperature = rows[0].get("peak_temperature")
        if candidate_temperature in (None, ""):
            candidate_temperature = summary.get("tg_midpoint")
    elif analysis_type == "TGA":
        if rows:
            candidate_temperature = rows[0].get("midpoint_temperature") or rows[0].get("onset_temperature")

    if candidate_temperature in (None, ""):
        return "No reference candidate recorded"

    try:
        candidate_temperature = float(candidate_temperature)
    except (TypeError, ValueError):
        return "Reference candidate could not be parsed"

    reference = find_nearest_reference(candidate_temperature, analysis_type=analysis_type)
    if reference is None:
        return (
            "No close reference match within 15.0 °C "
            f"(candidate {format_quantity(candidate_temperature, field='temperature')} °C)"
        )

    delta = candidate_temperature - reference.temperature_c
    delta_text = format_quantity(delta, field="temperature")
    if not delta_text.startswith("-"):
        delta_text = f"+{delta_text}"
    standard = f"; {reference.standard}" if reference.standard else ""
    return (
        f"{reference.name} ({format_quantity(reference.temperature_c, field='temperature')} °C, "
        f"ΔT {delta_text} °C{standard})"
    )


def _xrd_caution_note(summary_payload: dict[str, Any]) -> str:
    match_status = str(summary_payload.get("match_status") or "").strip().lower()
    confidence_band = str(summary_payload.get("confidence_band") or "").strip().lower()
    caution_message = str(summary_payload.get("caution_message") or "").strip()
    best_candidate = _xrd_best_candidate_name(summary_payload)
    reason = str(summary_payload.get("top_candidate_reason_below_threshold") or "").strip()
    if match_status == "not_run":
        return caution_message or "Phase matching was not run because no reference library candidates were available."
    if match_status == "no_match":
        if caution_message:
            return caution_message
        if best_candidate != "N/A":
            if reason:
                return (
                    f"A best-ranked candidate ({best_candidate}) was identified, but it did not meet the configured "
                    f"qualitative acceptance threshold. Primary limiting factors: {reason}. Interpret as a screening "
                    "result rather than a confirmed identification."
                )
            return (
                f"A best-ranked candidate ({best_candidate}) was identified, but evidence remained insufficient for an "
                "accepted qualitative phase call. Interpret as a screening result rather than a confirmed identification."
            )
        return "No candidate exceeded the minimum match threshold; treat as qualitative caution outcome."
    if match_status == "inconclusive":
        return caution_message or (
            f"A best-ranked candidate ({best_candidate}) was identified, but its match confidence is low, so phase "
            "identity was not confirmed. Interpret as a screening result rather than a confirmed identification."
        )
    if match_status == "matched" and confidence_band == "low":
        return caution_message or "An accepted candidate was retained, but confidence is low; review the peak-evidence table before interpretation."
    return "None"


def _domain_method_summary(record: dict) -> dict[str, str] | None:
    analysis_type = str(record.get("analysis_type") or "").upper()
    if analysis_type not in {"DSC", "TGA", "FTIR", "RAMAN", "XRD"}:
        return None

    processing = ensure_processing_payload(record.get("processing"), analysis_type=analysis_type) if record.get("processing") else {}
    method_context = processing.get("method_context") or {}

    if analysis_type == "DSC":
        summary = {
            "Template": processing.get("workflow_template_label") or processing.get("workflow_template") or "Not recorded",
            "Sign Convention": method_context.get("sign_convention_label") or readable_value(processing.get("sign_convention")) or "Not recorded",
            "Smoothing": _format_processing_step(_processing_step(processing, "smoothing")),
            "Baseline": _format_processing_step(_processing_step(processing, "baseline")),
            "Peak Analysis Context": _format_processing_step(_processing_step(processing, "peak_detection")),
            "Glass Transition Context": _format_processing_step(_processing_step(processing, "glass_transition")),
            "Reference Check": _reference_visibility(record),
        }
        return _table_payload(summary)

    if analysis_type == "TGA":
        summary = {
            "Template": processing.get("workflow_template_label") or processing.get("workflow_template") or "Not recorded",
            "Declared Unit Mode": method_context.get("tga_unit_mode_label") or "Not recorded",
            "Resolved Unit Mode": method_context.get("tga_unit_mode_resolved_label") or "Not recorded",
            "Smoothing": _format_processing_step(_processing_step(processing, "smoothing")),
            "Step Analysis Context": _format_processing_step(_processing_step(processing, "step_detection")),
            "Reference Check": _reference_visibility(record),
        }
        return _table_payload(summary)

    summary_payload = record.get("summary") or {}
    if analysis_type == "XRD":
        summary = {
            "Template": processing.get("workflow_template_label") or processing.get("workflow_template") or "Not recorded",
            "Axis Normalization": _format_processing_step(_processing_step(processing, "axis_normalization")),
            "Smoothing": _format_processing_step(_processing_step(processing, "smoothing")),
            "Baseline": _format_processing_step(_processing_step(processing, "baseline")),
            "Peak Detection": _format_processing_step(_processing_step(processing, "peak_detection")),
            "Match Metric": readable_value(method_context.get("xrd_match_metric")) or "Not recorded",
            "Tolerance (deg)": _format_value(method_context.get("xrd_match_tolerance_deg")),
            "Minimum Score": _format_value(method_context.get("xrd_match_minimum_score")),
        }
        return _table_payload(summary)

    summary = {
        "Template": processing.get("workflow_template_label") or processing.get("workflow_template") or "Not recorded",
        "Smoothing": _format_processing_step(_processing_step(processing, "smoothing")),
        "Baseline": _format_processing_step(_processing_step(processing, "baseline")),
        "Normalization": _format_processing_step(_processing_step(processing, "normalization")),
        "Peak Detection": _format_processing_step(_processing_step(processing, "peak_detection")),
        "Similarity Matching": _format_processing_step(_processing_step(processing, "similarity_matching")),
        "Match Status": readable_value(summary_payload.get("match_status")) or "Not recorded",
        "Similarity Band": readable_value(summary_payload.get("confidence_band")) or "Not recorded",
    }
    return _table_payload(summary)


def _generic_method_summary(processing: dict | None) -> dict[str, str]:
    processing = processing or {}
    return _table_payload(
        {
            "analysis_type": processing.get("analysis_type"),
            "workflow_template": processing.get("workflow_template"),
            "method": processing.get("method"),
        }
    )


def _processing_sections(processing: dict | None) -> list[tuple[str, dict[str, str]]]:
    processing = processing or {}
    if not processing:
        return []

    sections: list[tuple[str, dict[str, str]]] = []
    method_context = _compact_table_payload(
        {
            key: value
            for key, value in (processing.get("method_context") or {}).items()
            if not str(key).endswith("plot_settings")  # figure cosmetics, not analysis method
        }
    )
    if method_context:
        sections.append(("Method Context", method_context))

    signal_pipeline = processing.get("signal_pipeline")
    if not isinstance(signal_pipeline, dict) or not signal_pipeline:
        signal_pipeline = {
            key: processing.get(key)
            for key in ("smoothing", "baseline")
            if isinstance(processing.get(key), dict)
        }
    signal_payload = _compact_table_payload(signal_pipeline)
    if signal_payload:
        sections.append(("Signal Pipeline", signal_payload))

    analysis_steps = processing.get("analysis_steps")
    if not isinstance(analysis_steps, dict) or not analysis_steps:
        analysis_steps = {
            key: processing.get(key)
            for key in ("glass_transition", "peak_detection", "step_detection")
            if isinstance(processing.get(key), dict)
        }
    step_payload = _compact_table_payload(analysis_steps)
    if step_payload:
        sections.append(("Analysis Steps", step_payload))

    return sections


def _validation_sections(validation: dict | None, analysis_type: str | None = None) -> list[tuple[str, dict[str, str]]]:
    validation = validation or {}
    if not validation:
        return []

    sections: list[tuple[str, dict[str, str]]] = []
    summary = _table_payload(
        {
            "status": validation.get("status"),
            "issue_count": len(validation.get("issues") or []),
            "warning_count": len(validation.get("warnings") or []),
        }
    )
    if summary:
        sections.append(("Data Validation", summary))

    issue_payload = _table_payload({"issues": validation.get("issues")})
    if issue_payload:
        sections.append(("Validation Issues", issue_payload))

    warning_payload = _table_payload({"warnings": validation.get("warnings")})
    if warning_payload:
        sections.append(("Validation Warnings", warning_payload))

    checks = validation.get("checks")
    if isinstance(checks, Mapping) and str(analysis_type or "").upper() in _DIFFRACTION_AND_SPECTRAL_TYPES:
        # The loader stores every measured axis under "temperature"; relabel it for non-thermal data.
        checks = {
            (f"axis_{key[len('temperature_'):]}" if str(key).startswith("temperature_") else key): value
            for key, value in checks.items()
            if not (str(key).startswith("temperature_scale") or key == "temperature_unit_source")
        }
    checks_payload = _table_payload(checks)
    if checks_payload:
        sections.append(("Validation Checks", checks_payload))

    return sections


def _provenance_sections(provenance: dict | None) -> list[tuple[str, dict[str, str]]]:
    provenance = provenance or {}
    if not provenance:
        return []

    primary_keys = (
        "saved_at_utc",
        "dataset_key",
        "source_data_hash",
        "vendor",
        "instrument",
        "analyst_name",
        "app_version",
        "analysis_event_count",
    )
    sections: list[tuple[str, dict[str, str]]] = []

    summary = _table_payload({key: provenance.get(key) for key in primary_keys})
    if summary:
        sections.append(("Provenance", summary))

    remaining = {
        key: value
        for key, value in provenance.items()
        if key not in primary_keys and value not in (None, "", [], {})
    }
    context_payload = _table_payload(remaining)
    if context_payload:
        sections.append(("Provenance Context", context_payload))

    return sections


# Methodology entries that the per-technique method summary already states in plain rows.
_METHOD_SUMMARY_COVERS = frozenset({"workflow_template", "signal_pipeline", "analysis_steps", "matching_context"})


def _record_main_sections(record: dict) -> list[tuple[str, dict[str, Any]]]:
    """Body sections of one record, in plain English (raw codes stay in Appendix A)."""
    context_sections = scientific_context_to_report_sections(record.get("scientific_context"))
    analysis_type = str(record.get("analysis_type") or "").upper()

    methodology_payload: dict[str, Any] = {}
    ordered_sections: list[tuple[str, dict[str, Any]]] = []

    domain_summary = _domain_method_summary(record)
    for title, payload in context_sections:
        if title == "Methodology":
            if analysis_type != "XRD" and isinstance(payload, dict):
                methodology_payload.update(
                    {
                        key: value
                        for key, value in payload.items()
                        if not (domain_summary is not None and key in _METHOD_SUMMARY_COVERS)
                    }
                )
            continue
        if title == "Warnings and Limitations":
            continue
        ordered_sections.append((title, _plain_table_payload(payload, analysis_type=analysis_type) if isinstance(payload, dict) else {}))

    if domain_summary is None:
        domain_summary = _generic_method_summary(record.get("processing"))
    methodology_payload.update(domain_summary or {})

    sections: list[tuple[str, dict[str, Any]]] = []
    if methodology_payload:
        sections.append(("Methodology", _plain_table_payload(methodology_payload, analysis_type=analysis_type)))

    if analysis_type == "TGA":
        tga_narrative = build_tga_scientific_narrative(
            summary=record.get("summary") or {},
            rows=record.get("rows") or [],
            metadata=record.get("metadata") or {},
            validation=record.get("validation") or {},
        )
        if tga_narrative:
            ordered_sections = [
                section for section in ordered_sections
                if section[0] != "Primary Scientific Interpretation"
            ]
            insert_index = 1 if (ordered_sections and ordered_sections[0][0] == "Equations and Formulation") else 0
            ordered_sections.insert(
                insert_index,
                (
                    "Primary Scientific Interpretation",
                    {f"Observation {idx}": line for idx, line in enumerate(tga_narrative, start=1)},
                ),
            )

    section_priority = {
        "Equations and Formulation": 10,
        "Primary Scientific Interpretation": 20,
        "Evidence Supporting This Interpretation": 30,
        "XRD Candidate Literature Check": 34,
        "Thermal Literature Search Summary": 34,
        "Literature Comparison": 35,
        "Supporting References": 36,
        "Relevant References": 36,
        "Relevant Papers": 36,
        "Contradictory or Alternative References": 37,
        "Alternative or Non-Validating References": 37,
        "Alternative or Non-Validating Papers": 37,
        "Alternative Explanations": 40,
        "Uncertainty and Methodological Limits": 50,
        "Recommended Follow-Up Literature Checks": 55,
        "Recommended Follow-Up Experiments": 60,
        "Scientific Interpretation": 70,
        "Fit Quality": 80,
    }
    ordered_sections.extend(
        (title, _plain_table_payload(payload, analysis_type=analysis_type))
        for title, payload in _literature_main_sections(record)
    )
    ordered_sections.sort(key=lambda item: section_priority.get(item[0], 999))
    sections.extend(ordered_sections)

    grouped = condense_warning_limitations(
        record.get("scientific_context"),
        validation=record.get("validation"),
        max_data_warnings=3,
        max_method_limits=2,
    )
    warning_payload: dict[str, Any] = {}
    for group, label in (
        ("data_completeness_warnings", "Data Completeness Warnings"),
        ("methodological_limitations", "Methodological Limitations"),
    ):
        items = [plain_text(item) for item in grouped.get(group) or []]
        if any(items):
            warning_payload[label] = [item for item in items if item]
    if warning_payload:
        sections.append(("Warnings and Limitations", warning_payload))
    return sections


def _citation_lookup(record: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for item in record.get("citations") or []:
        if not isinstance(item, Mapping):
            continue
        citation_id = normalize_report_text(item.get("citation_id") or "")
        if not citation_id:
            continue
        lookup[citation_id] = dict(item)
    return lookup


def _literature_demo_enabled() -> bool:
    token = (
        os.getenv("MATERIALSCOPE_INCLUDE_DEMO_LITERATURE")
        or os.getenv("THERMOANALYZER_INCLUDE_DEMO_LITERATURE")
        or ""
    )
    return token.strip().lower() in {"1", "true", "yes", "on"}


def _citation_is_fixture(citation: Mapping[str, Any]) -> bool:
    provenance = dict(citation.get("provenance") or {})
    provider_id = normalize_report_text(provenance.get("provider_id") or "").lower()
    result_source = normalize_report_text(provenance.get("result_source") or "").lower()
    provider_scope = [
        normalize_report_text(item).lower()
        for item in (provenance.get("provider_scope") or [])
        if normalize_report_text(item)
    ]
    return provider_id == "fixture_provider" or result_source == "fixture_search" or "fixture_provider" in provider_scope


def _literature_fixture_state(record: Mapping[str, Any]) -> dict[str, bool]:
    context = dict(record.get("literature_context") or {})
    provider_scope = [
        normalize_report_text(item).lower()
        for item in (context.get("provider_scope") or [])
        if normalize_report_text(item)
    ]
    citations = [dict(item) for item in (record.get("citations") or []) if isinstance(item, Mapping)]
    fixture_from_scope = "fixture_provider" in provider_scope
    fixture_citations = [citation for citation in citations if _citation_is_fixture(citation)]
    fixture_detected = fixture_from_scope or bool(fixture_citations)
    fixture_only = fixture_detected and (not citations or len(fixture_citations) == len(citations))
    return {
        "fixture_detected": fixture_detected,
        "fixture_only": fixture_only,
    }


def _comparison_is_fixture(
    comparison: Mapping[str, Any],
    *,
    citations_by_id: Mapping[str, Mapping[str, Any]],
) -> bool:
    citation_ids = [
        normalize_report_text(token)
        for token in (comparison.get("citation_ids") or [])
        if normalize_report_text(token)
    ]
    cited_rows = [dict(citations_by_id[citation_id]) for citation_id in citation_ids if citation_id in citations_by_id]
    if cited_rows:
        return all(_citation_is_fixture(citation) for citation in cited_rows)

    provider_id = normalize_report_text(comparison.get("provider_id") or "").lower()
    return provider_id == "fixture_provider"


def _citation_report_line(citation: Mapping[str, Any]) -> str:
    if _citation_is_fixture(citation):
        title = normalize_report_text(citation.get("title") or "Fixture citation metadata")
        access_class = normalize_report_text(citation.get("access_class") or "metadata_only")
        return normalize_report_text(
            f"Development/demo fixture citation only: {title}. Access class: {access_class}. "
            "This is not an authoritative bibliographic reference."
        )
    citation_text = _presentation_text(citation.get("citation_text") or citation.get("title") or "Citation not recorded")
    access_class = normalize_report_text(citation.get("access_class") or "metadata_only")
    link_markup = _citation_link_markup(citation)
    suffix = f" {link_markup}" if link_markup else ""
    return normalize_report_text(f"{citation_text} Access class: {access_class}.{suffix}")


def _citation_appendix_line(citation: Mapping[str, Any]) -> str:
    if _citation_is_fixture(citation):
        title = normalize_report_text(citation.get("title") or "Fixture citation metadata")
        access_class = normalize_report_text(citation.get("access_class") or "metadata_only")
        provenance = dict(citation.get("provenance") or {})
        provider_id = normalize_report_text(provenance.get("provider_id") or "fixture_provider")
        result_source = normalize_report_text(provenance.get("result_source") or "fixture_search")
        return normalize_report_text(
            f"Development/demo fixture citation only: {title}. Access class: {access_class}. "
            f"Provider: {provider_id}. Result source: {result_source}. "
            "DOI/URL text is intentionally omitted from authoritative citation display."
        )
    citation_text = _presentation_text(citation.get("citation_text") or citation.get("title") or "Citation not recorded")
    access_class = normalize_report_text(citation.get("access_class") or "metadata_only")
    license_note = normalize_report_text(citation.get("source_license_note") or "not recorded")
    provenance = dict(citation.get("provenance") or {})
    provider_id = normalize_report_text(provenance.get("provider_id") or "")
    result_source = normalize_report_text(provenance.get("result_source") or "")
    # The link follows the reference directly so a long line can never truncate it away;
    # provider scope and request ids are already in the literature context table.
    segments = [citation_text]
    doi = normalize_report_text(citation.get("doi") or "")
    url = normalize_report_text(citation.get("url") or "")
    if doi:
        segments.append(_doi_url(doi))
    elif url:
        segments.append(url)
    segments.append(f"Access: {access_class.replace('_', ' ')}.")
    if license_note and license_note != "not recorded":
        segments.append(f"License note: {license_note.replace('_', ' ')}.")
    if provider_id:
        segments.append(f"Provider: {provider_id}.")
    if result_source:
        segments.append(f"Result source: {result_source}.")
    return normalize_report_text(" ".join(segments))


def _literature_main_sections(record: Mapping[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    comparisons = [dict(item) for item in (record.get("literature_comparisons") or []) if isinstance(item, Mapping)]
    context = dict(record.get("literature_context") or {})
    analysis_type = str(record.get("analysis_type") or "").upper()
    all_citations_by_id = _citation_lookup(record)
    fixture_state = _literature_fixture_state(record)
    if fixture_state["fixture_only"]:
        return []
    citations_by_id = {
        citation_id: citation
        for citation_id, citation in all_citations_by_id.items()
        if not _citation_is_fixture(citation)
    }
    reportable_xrd_comparisons = [
        item
        for item in comparisons
        if not _comparison_is_fixture(item, citations_by_id=all_citations_by_id)
    ]
    if not comparisons and not citations_by_id:
        return []

    if analysis_type == "XRD" and (
        normalize_report_text(context.get("query_text") or "")
        or any(normalize_report_text(item.get("paper_title") or "") for item in reportable_xrd_comparisons)
    ):
        if not reportable_xrd_comparisons and not citations_by_id:
            return []
        sections: list[tuple[str, dict[str, Any]]] = []
        candidate_name = (
            normalize_report_text(context.get("candidate_display_name") or "")
            or normalize_report_text(context.get("candidate_name") or "")
            or normalize_report_text((record.get("summary") or {}).get("top_candidate_display_name_unicode") or "")
            or normalize_report_text((record.get("summary") or {}).get("top_candidate_name") or "")
            or "Not recorded"
        )
        candidate_context = {
            "Candidate": candidate_name,
            "Query Text": normalize_report_text(context.get("query_text") or "Not recorded"),
            "Accepted Match Status": normalize_report_text(context.get("match_status_snapshot") or (record.get("summary") or {}).get("match_status") or "Not recorded"),
            "Confidence Band": normalize_report_text(context.get("confidence_band_snapshot") or (record.get("summary") or {}).get("confidence_band") or "Not recorded"),
            "Authoritative Note": "Literature provides contextual evidence around the top-ranked candidate and does not override XRD screening.",
        }
        sections.append(("XRD Candidate Literature Check", candidate_context))

        relevant_payload: dict[str, Any] = {}
        alternative_payload: dict[str, Any] = {}
        for item in reportable_xrd_comparisons:
            title = normalize_report_text(item.get("paper_title") or item.get("claim_text") or f"Paper {len(relevant_payload) + len(alternative_payload) + 1}")
            journal = normalize_report_text(item.get("paper_journal") or "")
            year = normalize_report_text(item.get("paper_year") or "n.d.")
            link = _citation_link_markup({"doi": item.get("paper_doi"), "url": item.get("paper_url")})
            posture = normalize_report_text(item.get("validation_posture") or "non_validating")
            access_class = normalize_report_text(item.get("access_class") or "metadata_only")
            note = normalize_report_text(item.get("comparison_note") or item.get("rationale") or "No comparison note recorded.")
            # Provider and request ids stay in the appendix; the body reads as a reference line.
            source = f"{journal} ({year})" if journal else f"({year})"
            line = f"{source}. {note} Access: {access_class.replace('_', ' ')}."
            if link:
                line = f"{line} {link}"
            if posture == "related_support":
                relevant_payload[title] = normalize_report_text(line)
            else:
                alternative_payload[title] = normalize_report_text(line)

        if not relevant_payload and reportable_xrd_comparisons:
            relevant_payload["Note"] = "No paper met the threshold for candidate-related support; literature remains contextual and non-definitive."
        sections.append(("Relevant Papers", relevant_payload))

        if not alternative_payload and reportable_xrd_comparisons:
            alternative_payload["Note"] = "No alternative or non-validating papers were retained beyond the contextual candidate check."
        sections.append(("Alternative or Non-Validating Papers", alternative_payload))

        follow_up_checks: dict[str, Any] = {}
        if not reportable_xrd_comparisons:
            follow_up_checks["Check 1"] = "No bibliographic papers were retained for the top-ranked candidate; consider broadening candidate labels or searching additional metadata providers."
        if normalize_report_text(context.get("match_status_snapshot") or "").lower() == "no_match":
            follow_up_checks["Check 2"] = "The XRD screen accepted no phase match; literature does not validate a phase call and confirmatory experiments may still be required."
        if context.get("metadata_only_evidence"):
            follow_up_checks["Check 3"] = "The retained paper set is metadata- or abstract-heavy; broader open-access evidence could refine candidate-level context."
        if follow_up_checks:
            sections.append(("Recommended Follow-Up Literature Checks", follow_up_checks))
        return sections

    sections: list[tuple[str, dict[str, Any]]] = []
    comparison_payload: dict[str, Any] = {}
    if analysis_type in {"DSC", "DTA", "TGA"} and normalize_report_text(context.get("query_text") or ""):
        thermal_context = {
            "Search Focus": _presentation_text(context.get("query_display_title") or context.get("candidate_display_name") or context.get("candidate_name") or "Not recorded"),
            "Search Mode": normalize_report_text(context.get("query_display_mode") or "Thermal / interpretation"),
            "Query Text": _presentation_text(context.get("query_text") or "Not recorded"),
            "Authoritative Note": "Literature provides context around the recorded thermal interpretation and does not validate or override the current result.",
        }
        if normalize_report_text(context.get("query_rationale") or ""):
            thermal_context["Query Rationale"] = _presentation_text(context.get("query_rationale"))
        if context.get("low_specificity_retrieval"):
            thermal_context["Retrieval Note"] = (
                "Real literature results were found, but the retained set is low-specificity and mostly metadata/abstract-level; direct validation remains unavailable."
            )
        evidence_specificity = normalize_report_text(context.get("evidence_specificity_summary") or "").lower()
        if evidence_specificity == "abstract_backed":
            thermal_context["Evidence Basis"] = (
                "At least one retained source includes accessible abstract-level evidence; interpretation remains non-validating but is better grounded than metadata-only retrieval."
            )
        elif evidence_specificity == "mixed_metadata_and_abstract":
            thermal_context["Evidence Basis"] = (
                "The retained source set mixes metadata-only and accessible abstract evidence; interpretation remains cautious, but it is not purely metadata-based."
            )
        elif evidence_specificity == "oa_backed":
            thermal_context["Evidence Basis"] = (
                "At least one retained source includes accessible open text; the interpretation remains cautious and non-validating."
            )
        sections.append(("Thermal Literature Search Summary", thermal_context))

    for item in comparisons:
        claim_id = normalize_report_text(item.get("claim_id") or f"C{len(comparison_payload) + 1}")
        label = normalize_report_text(item.get("support_label") or "related_but_inconclusive")
        confidence = normalize_report_text(item.get("confidence") or "low")
        rationale = _presentation_text(item.get("rationale") or "No literature rationale recorded.")
        citation_ids = [
            normalize_report_text(token)
            for token in (item.get("citation_ids") or [])
            if normalize_report_text(token) and normalize_report_text(token) in citations_by_id
        ]
        citation_note = f" Citations: {', '.join(citation_ids)}." if citation_ids else " No accessible citation was retained for this claim."
        comparison_payload[f"{claim_id} ({label}, {confidence})"] = normalize_report_text(f"{rationale}{citation_note}")
    if comparison_payload:
        sections.append(("Literature Comparison", comparison_payload))

    supporting_ids, alternative_ids = partition_reference_ids(
        comparisons,
        citations_by_id=citations_by_id,
        context={**context, "analysis_type": analysis_type},
        analysis_type=analysis_type,
    )

    supporting_payload = {
        citation_id: _citation_report_line(citations_by_id[citation_id])
        for citation_id in supporting_ids
        if citation_id in citations_by_id
    }
    if not supporting_payload and comparisons:
        supporting_payload["Note"] = (
            "No supporting accessible references were retained for this run; evidence is limited and remains non-definitive."
        )
    if supporting_payload:
        sections.append(
            ("Relevant References", supporting_payload)
            if analysis_type in {"DSC", "DTA", "TGA"}
            else ("Supporting References", supporting_payload)
        )

    alternative_payload = {
        citation_id: _citation_report_line(citations_by_id[citation_id])
        for citation_id in alternative_ids
        if citation_id in citations_by_id
    }
    if not alternative_payload and comparisons:
        alternative_payload["Note"] = (
            "No contradictory accessible references were retained, but the current comparison still remains qualitative and cautionary."
        )
    if alternative_payload:
        sections.append(
            ("Alternative or Non-Validating References", alternative_payload)
            if analysis_type in {"DSC", "DTA", "TGA"}
            else ("Contradictory or Alternative References", alternative_payload)
        )

    follow_up_checks: dict[str, Any] = {}
    if any(not (item.get("citation_ids") or []) for item in comparisons):
        follow_up_checks["Check 1"] = (
            "At least one claim remained citation-limited; additional confirmatory experiments may be required before stronger literature alignment is inferred."
        )
    if any(str(item.get("confidence") or "").lower() == "low" for item in comparisons):
        follow_up_checks["Check 2"] = (
            "Low-confidence literature outcomes should be treated as screening context only, not as confirmation."
        )
    citation_access_classes = {
        normalize_report_text(item.get("access_class") or "")
        for item in citations_by_id.values()
    }
    if context.get("metadata_only_evidence") or citation_access_classes == {"metadata_only"}:
        follow_up_checks["Check 3"] = (
            "Some literature reasoning relies on metadata or abstract-level evidence only; broader open-access or user-provided documents could refine the comparison."
        )
    if context.get("low_specificity_retrieval"):
        follow_up_checks["Check 3b"] = (
            "The retained real-literature set is low-specificity and may reflect neighboring materials/process papers rather than direct thermal validation."
        )
    evidence_specificity = normalize_report_text(context.get("evidence_specificity_summary") or "").lower()
    if evidence_specificity in {"abstract_backed", "mixed_metadata_and_abstract"}:
        follow_up_checks["Check 3c"] = (
            "At least one retained source includes accessible abstract-level evidence; interpretation is better grounded than metadata-only retrieval but remains non-validating."
        )
    elif evidence_specificity == "oa_backed":
        follow_up_checks["Check 3c"] = (
            "At least one retained source includes accessible open text; interpretation remains cautious and does not override the current result."
        )
    if context.get("restricted_content_used") is False:
        follow_up_checks["Check 4"] = (
            "Closed-access full text was intentionally excluded from reasoning; the system remains legal-safe by design."
        )
    if follow_up_checks:
        sections.append(("Recommended Follow-Up Literature Checks", follow_up_checks))

    return sections


def _is_literature_summary_copy(key: Any) -> bool:
    """Context fields that only restate the match result or the query's display form."""
    name = str(key)
    return (
        name.endswith("_snapshot")
        or name.startswith(("candidate_", "query_display_"))
        or name in {"result_id", "analysis_type", "surfaced_comparison_count", "fixture_fallback_allowed"}
    )


def _literature_appendix_sections(record: Mapping[str, Any]) -> list[tuple[str, dict[str, str]]]:
    sections: list[tuple[str, dict[str, str]]] = []
    fixture_state = _literature_fixture_state(record)
    if fixture_state["fixture_only"] and not _literature_demo_enabled():
        return [
            (
                "Development / Demo Literature Output",
                {
                    "Status": (
                        "Fixture/demo-only literature output was excluded from the report by default because it is not a real bibliographic source."
                    )
                },
            )
        ]

    context = dict(record.get("literature_context") or {})
    if context:
        context_payload = _table_payload(
            {key: value for key, value in context.items() if not _is_literature_summary_copy(key)}
        )
        candidate_label = (
            normalize_report_text(context.get("candidate_display_name") or "")
            or normalize_report_text(context.get("candidate_name") or "")
            or normalize_report_text((record.get("summary") or {}).get("top_candidate_display_name_unicode") or "")
            or normalize_report_text((record.get("summary") or {}).get("top_candidate_name") or "")
        )
        if candidate_label:
            context_payload["Candidate Label"] = candidate_label
        reason = normalize_report_text(context.get("no_results_reason") or "").lower()
        query_status = normalize_report_text(context.get("provider_query_status") or "").lower()
        real_literature_available = bool(context.get("real_literature_available"))
        source_count = int(context.get("source_count") or 0)
        citation_count = int(context.get("citation_count") or 0)
        if (
            str(record.get("analysis_type") or "").upper() == "XRD"
            and not real_literature_available
            and source_count == 0
            and citation_count == 0
        ):
            if reason == "quota_exhausted" or query_status == "quota_exhausted":
                context_payload["Real Literature Search Outcome"] = (
                    "The literature provider's daily usage budget was exhausted, so no bibliographic papers were retrieved in this run."
                )
            elif reason == "invalid_api_key" or query_status == "invalid_api_key":
                context_payload["Real Literature Search Outcome"] = (
                    "The literature provider rejected the configured API key, so no bibliographic papers were retrieved in this run."
                )
            elif reason == "provider_unavailable" or query_status == "provider_unavailable":
                context_payload["Real Literature Search Outcome"] = (
                    "The configured real provider could not return usable bibliographic results for this candidate in the current run."
                )
            elif reason == "request_failed" or query_status == "request_failed":
                context_payload["Real Literature Search Outcome"] = (
                    "A request reached the configured real provider, but it did not return a usable bibliographic response for this candidate-centered query."
                )
            elif reason == "not_configured" or query_status == "not_configured":
                context_payload["Real Literature Search Outcome"] = (
                    "A live real-provider client was not configured for this environment, so no bibliographic papers were retrieved for the candidate-centered query."
                )
            elif reason == "query_too_narrow" or query_status == "query_too_narrow":
                context_payload["Real Literature Search Outcome"] = (
                    "The candidate-centered XRD query was too narrow to retrieve usable bibliographic metadata in this run; a clearer candidate label or formula may be required."
                )
            else:
                context_payload["Real Literature Search Outcome"] = (
                    "A real provider query completed but did not return suitable bibliographic results for the candidate-centered XRD search. "
                    "This does not imply that the phase is absent from the literature."
                )
            context_payload["Authoritative Note"] = (
                "XRD accepted match status remains authoritative; literature absence does not validate or invalidate the phase call."
            )
        title = "Literature Comparison Context"
        if fixture_state["fixture_only"]:
            title = "Development / Demo Literature Output"
        sections.append((title, context_payload))

    comparisons_payload = {}
    for item in record.get("literature_comparisons") or []:
        if not isinstance(item, Mapping):
            continue
        claim_id = normalize_report_text(item.get("claim_id") or f"C{len(comparisons_payload) + 1}")
        label = normalize_report_text(item.get("support_label") or "related_but_inconclusive")
        confidence = normalize_report_text(item.get("confidence") or "low")
        rationale = normalize_report_text(item.get("rationale") or "No literature rationale recorded.")
        citations = ", ".join(
            normalize_report_text(token)
            for token in (item.get("citation_ids") or [])
            if normalize_report_text(token)
        )
        comparisons_payload[f"{claim_id} ({label})"] = normalize_report_text(
            f"confidence={confidence}; citations={citations or 'none'}; {rationale}"
        )
    if comparisons_payload:
        sections.append(
            (
                "Demo Literature Comparison Outcomes" if fixture_state["fixture_only"] else "Literature Comparison Outcomes",
                comparisons_payload,
            )
        )

    citations_payload = {}
    for citation_id, citation in _citation_lookup(record).items():
        if _citation_is_fixture(citation) and not _literature_demo_enabled():
            continue
        citations_payload[citation_id] = _citation_appendix_line(citation)
    if citations_payload:
        sections.append(
            (
                "Demo Literature Citations" if fixture_state["fixture_only"] else "Literature Citations",
                citations_payload,
            )
        )
    return sections


def _spectral_appendix_summary_sections(record: dict) -> list[tuple[str, dict[str, str]]]:
    """How an FTIR or Raman library search was served: the identifiers the report body leaves out."""
    if str(record.get("analysis_type") or "").upper() not in {"FTIR", "RAMAN"}:
        return []
    summary = record.get("summary") or {}
    library_payload = _table_payload(
        {
            "Match Status": summary.get("match_status"),
            "Top Match ID": summary.get("top_match_id"),
            "Caution Code": summary.get("caution_code"),
            "Library Provider": summary.get("library_provider"),
            "Library Package": summary.get("library_package"),
            "Library Version": summary.get("library_version"),
            "Library Sync Mode": summary.get("library_sync_mode"),
            "Library Cache Status": summary.get("library_cache_status"),
            "Library Access Mode": summary.get("library_access_mode"),
            "Library Request ID": summary.get("library_request_id"),
            "Library Result Source": summary.get("library_result_source"),
            "Library Provider Scope": summary.get("library_provider_scope"),
            "Library Offline Limited Mode": summary.get("library_offline_limited_mode"),
            "Library Reference Package Count": summary.get("library_reference_package_count"),
            "Library Reference Candidate Count": summary.get("library_reference_candidate_count"),
        }
    )
    return [("Library Search Context", library_payload)] if library_payload else []


def _xrd_appendix_summary_sections(record: dict) -> list[tuple[str, dict[str, str]]]:
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return []
    summary = record.get("summary") or {}
    sections: list[tuple[str, dict[str, str]]] = []

    library_payload = _table_payload(
        {
            "Accepted Match Status": summary.get("match_status"),
            "Caution Code": summary.get("caution_code"),
            "Reference Candidate Count": summary.get("reference_candidate_count"),
            "Library Provider": summary.get("library_provider"),
            "Library Package": summary.get("library_package"),
            "Library Version": summary.get("library_version"),
            "Library Sync Mode": summary.get("library_sync_mode"),
            "Library Cache Status": summary.get("library_cache_status"),
            "Library Access Mode": summary.get("library_access_mode"),
            "Library Request ID": summary.get("library_request_id"),
            "Library Result Source": summary.get("library_result_source"),
            "Library Provider Scope": summary.get("library_provider_scope"),
            "Library Offline Limited Mode": summary.get("library_offline_limited_mode"),
            "Top Candidate Provider": summary.get("top_candidate_provider"),
            "Top Candidate Package": summary.get("top_candidate_package"),
            "Top Candidate Version": summary.get("top_candidate_version"),
        }
    )
    if library_payload:
        sections.append(("XRD Library and Access Context", library_payload))

    provenance_payload = _table_payload(
        {
            "Provider Candidate Counts": summary.get("xrd_provider_candidate_counts"),
            "XRD Coverage Tier": summary.get("xrd_coverage_tier"),
            "XRD Coverage Warning": summary.get("xrd_coverage_warning_message"),
            "XRD Provenance State": summary.get("xrd_provenance_state"),
            "XRD Provenance Warning": summary.get("xrd_provenance_warning"),
            "Match Tolerance (deg)": summary.get("match_tolerance_deg"),
            "Weighted Overlap Score": summary.get("top_candidate_weighted_overlap_score"),
            "Mean Delta Position": summary.get("top_candidate_mean_delta_position"),
            "Unmatched Major Peak Count": summary.get("top_candidate_unmatched_major_peak_count"),
            "Candidate Count": summary.get("candidate_count"),
        }
    )
    if provenance_payload:
        sections.append(("XRD Match and Provenance Context", provenance_payload))
    return sections


def _record_appendix_matrix_sections(record: dict) -> list[tuple[str, list[str], list[list[str]]]]:
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return []
    rows = record.get("rows") or []
    if not rows:
        return []

    matrix: list[list[str]] = []
    for row in rows[:_XRD_EVIDENCE_SUMMARY_ROWS]:
        evidence = dict(row.get("evidence") or {})
        matrix.append(
            [
                _format_value(row.get("rank")),
                xrd_candidate_display_name(row, target="unicode") or _format_value(row.get("candidate_name")),
                format_quantity(row.get("normalized_score"), field="normalized_score"),
                _format_value(row.get("confidence_band")),
                _format_value(evidence.get("shared_peak_count")),
                format_quantity(evidence.get("coverage_ratio"), field="coverage_ratio"),
                format_quantity(evidence.get("weighted_overlap_score"), field="weighted_overlap_score"),
                format_quantity(evidence.get("mean_delta_position"), field="mean_delta_position"),
                _format_value(evidence.get("unmatched_major_peak_count")),
                _format_value(len(evidence.get("matched_peak_pairs") or [])),
                _format_value(len(evidence.get("unmatched_observed_peaks") or [])),
                _format_value(len(evidence.get("unmatched_reference_peaks") or [])),
            ]
        )
    if not matrix:
        return []
    return [
        (
            "Candidate Evidence Summary",
            [
                "Rank",
                "Candidate",
                "Score",
                "Status",
                "Shared Peaks",
                "Coverage",
                "Weighted Overlap",
                "Mean ΔPos",
                "Unmatched Major",
                "Matched Pairs",
                "Unmatched Obs",
                "Unmatched Ref",
            ],
            matrix,
        )
    ]


def _reference_source_sections(record: dict, *, max_rows: int = 5) -> list[tuple[str, dict[str, str]]]:
    """Who contributed each top library match and how they ask to be cited.

    Open Specy records name their contributing organization and, for many libraries,
    the citation that library asks for; both travel into the report so the original
    source is credited, not only the aggregating library.
    """
    if str(record.get("analysis_type") or "").upper() not in {"FTIR", "RAMAN", "XRD"}:
        return []
    payload: dict[str, str] = {}
    for row in (record.get("rows") or [])[:max_rows]:
        if not isinstance(row, Mapping):
            continue
        metadata = row.get("reference_metadata") if isinstance(row.get("reference_metadata"), Mapping) else {}
        parts = [
            normalize_report_text(row.get("library_provider") or metadata.get("provider") or ""),
            normalize_report_text(metadata.get("source_organization") or ""),
            normalize_report_text(metadata.get("source_citation") or ""),
            normalize_report_text(metadata.get("source_url") or ""),
        ]
        parts = [part for part in parts if part and part.upper() != "<NA>"]
        if len(parts) < 2:  # nothing beyond the provider name, which the match table already shows
            continue
        name = xrd_candidate_display_name(row, target="unicode") or normalize_report_text(row.get("candidate_name") or "")
        payload[f"#{_format_integerish(row.get('rank'))} {name}".strip()] = " · ".join(parts)
    return [("Reference Data Sources", payload)] if payload else []


def _record_appendix_sections(
    record: dict, *, already_reported_metadata: list[dict[str, str]] | None = None
) -> list[tuple[str, dict[str, str]]]:
    sections: list[tuple[str, dict[str, str]]] = []
    sections.extend(_reference_source_sections(record))
    sections.extend(_processing_sections(record.get("processing")))
    sections.extend(_xrd_appendix_summary_sections(record))
    sections.extend(_spectral_appendix_summary_sections(record))
    sections.extend(_validation_sections(record.get("validation"), record.get("analysis_type")))
    sections.extend(_provenance_sections(record.get("provenance")))
    metadata_payload = _appendix_dataset_metadata(record.get("metadata") or {})
    if metadata_payload and metadata_payload not in (already_reported_metadata or []):
        sections.append(("Dataset Metadata (Technical)", metadata_payload))
    review_payload = _table_payload(record.get("review"))
    if review_payload:
        sections.append(("Internal Review Context", review_payload))
    sections.extend(_literature_appendix_sections(record))

    context = normalize_scientific_context(record.get("scientific_context"))
    validation_warnings = {
        normalize_report_text(item).strip().rstrip(".").lower()
        for item in ((record.get("validation") or {}).get("warnings") or [])
    }
    extra_warnings = [
        normalize_report_text(item)
        for item in (context.get("warnings") or [])
        if normalize_report_text(item).strip().rstrip(".").lower() not in validation_warnings
    ]
    context_warnings = {f"Warning {idx}": item for idx, item in enumerate(extra_warnings, start=1)}
    if context_warnings:
        sections.append(("Scientific Context Warnings (Extended)", context_warnings))
    context_limits = {f"Limitation {idx}": normalize_report_text(item) for idx, item in enumerate(context.get("limitations") or [], start=1)}
    if context_limits:
        sections.append(("Scientific Context Limitations (Extended)", context_limits))
    return _drop_repeated_rows(sections)


def _xrd_reference_dossiers(record: dict) -> list[dict[str, Any]]:
    if str(record.get("analysis_type") or "").upper() != "XRD":
        return []
    payload = (record.get("report_payload") or {}).get("xrd_reference_dossiers") or []
    return [dict(item) for item in payload if isinstance(item, Mapping)]


def _xrd_reference_dossier_overview_payload(dossier: Mapping[str, Any]) -> dict[str, str]:
    overview = dict(dossier.get("candidate_overview") or {})
    return _table_payload(
        {
            "rank": dossier.get("rank"),
            "candidate": overview.get("display_name_unicode") or overview.get("display_name"),
            "scientific_formula": overview.get("formula_unicode") or overview.get("formula"),
            "raw_label": overview.get("raw_label"),
            "candidate_id": overview.get("candidate_id"),
            "source_id": overview.get("source_id"),
            "provider": overview.get("provider"),
            "package": overview.get("package"),
            "package_version": overview.get("package_version"),
            "confidence_band": overview.get("confidence_band"),
            "match_status": overview.get("match_status"),
            "candidate_score": overview.get("candidate_score"),
        }
    )


def _xrd_reference_dossier_match_payload(dossier: Mapping[str, Any]) -> dict[str, str]:
    evidence = dict(dossier.get("match_evidence") or {})
    return _table_payload(
        {
            "shared_peak_count": evidence.get("shared_peak_count"),
            "weighted_overlap_score": evidence.get("weighted_overlap_score"),
            "coverage_ratio": evidence.get("coverage_ratio"),
            "mean_delta_position": evidence.get("mean_delta_position"),
            "unmatched_major_peak_count": evidence.get("unmatched_major_peak_count"),
            "matched_peak_pair_count": evidence.get("matched_peak_pair_count"),
            "unmatched_observed_count": evidence.get("unmatched_observed_count"),
            "unmatched_reference_count": evidence.get("unmatched_reference_count"),
            "reason_below_threshold": evidence.get("reason_below_threshold"),
            "caution_note": evidence.get("caution_note"),
        }
    )


def _xrd_reference_dossier_metadata_payload(dossier: Mapping[str, Any]) -> dict[str, str]:
    metadata = dict(dossier.get("reference_metadata") or {})
    return _table_payload(
        {
            "provider": metadata.get("provider"),
            "package_id": metadata.get("package_id"),
            "package_version": metadata.get("package_version"),
            "provider_dataset_version": metadata.get("provider_dataset_version"),
            "hosted_dataset_version": metadata.get("hosted_dataset_version"),
            "hosted_published_at": metadata.get("hosted_published_at"),
            "published_at": metadata.get("published_at"),
            "generated_at": metadata.get("generated_at"),
            "last_updated": metadata.get("last_updated"),
            "canonical_material_key": metadata.get("canonical_material_key"),
            "space_group": metadata.get("space_group"),
            "symmetry": metadata.get("symmetry"),
            "formula": metadata.get("formula_unicode") or metadata.get("formula_pretty") or metadata.get("formula"),
            "phase_name": metadata.get("phase_name"),
            "display_name": metadata.get("display_name_unicode") or metadata.get("display_name"),
            "source_url": metadata.get("source_url"),
            "provider_url": metadata.get("provider_url"),
            "attribution": metadata.get("attribution"),
        }
    )


def _xrd_reference_peak_display_payload(dossier: Mapping[str, Any]) -> dict[str, str]:
    reference_peaks = dict(dossier.get("reference_peaks") or {})
    displayed = int(reference_peaks.get("displayed_peak_count") or 0)
    total = int(reference_peaks.get("total_peak_count") or 0)
    truncated = int(reference_peaks.get("truncated_count") or 0)
    selection_policy = str(reference_peaks.get("selection_policy") or "").strip()
    readable_policy = ""
    if selection_policy == "matched_and_major_then_fill_to_top_20_by_intensity":
        readable_policy = "Matched and major peaks were prioritized, then remaining slots were filled by descending intensity."
    return _table_payload(
        {
            "displayed_reference_peaks": displayed,
            "total_reference_peaks": total,
            "truncated_reference_peaks": truncated,
            "selection_policy": readable_policy or selection_policy,
        }
    )


def _xrd_dossier_is_primary(dossier: Mapping[str, Any]) -> bool:
    rank = _safe_float(dossier.get("rank"))
    return rank is None or rank <= 1


def _xrd_dossier_blocks(dossier: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """Key/value blocks of one candidate dossier, each fact stated once.

    The top-ranked candidate gets the full record. Lower-ranked candidates are
    comparison material, so they keep identity, match evidence and reference
    metadata and leave out the structure and attribution blocks.
    """
    blocks = [
        ("Candidate Overview", _xrd_reference_dossier_overview_payload(dossier)),
        ("Match Evidence Summary", _xrd_reference_dossier_match_payload(dossier)),
        ("Reference Metadata", _xrd_reference_dossier_metadata_payload(dossier)),
    ]
    if _xrd_dossier_is_primary(dossier):
        blocks.append(("Structure / Visual Evidence", _xrd_structure_visual_payload(dossier)))
        blocks.append(("Provenance / Attribution", _xrd_provenance_payload(dossier)))
    return dict(_drop_repeated_rows(blocks))


def _xrd_reference_peak_matrix(dossier: Mapping[str, Any]) -> tuple[list[str], list[list[str]], list[str]]:
    reference_peaks = dict(dossier.get("reference_peaks") or {})
    headers = ["Peak #", "2θ", "d-spacing", "Relative Intensity", "Matched", "Major"]
    display_rows = [item for item in (reference_peaks.get("display_rows") or []) if isinstance(item, Mapping)]
    listed_rows = display_rows
    if not _xrd_dossier_is_primary(dossier):
        # A lower-ranked candidate is judged by the reflections that carried its score.
        listed_rows = [item for item in display_rows if item.get("matched") or item.get("major")]
    rows = [
        [
            _format_value(item.get("peak_number")),
            format_quantity(item.get("position"), field="position"),
            format_quantity(item.get("d_spacing"), field="d_spacing"),
            format_quantity(item.get("relative_intensity"), field="relative_intensity"),
            _format_value(item.get("matched")),
            _format_value(item.get("major")),
        ]
        for item in listed_rows
    ]
    displayed = int(reference_peaks.get("displayed_peak_count") or len(display_rows) or 0)
    total = int(reference_peaks.get("total_peak_count") or len(display_rows) or 0)
    notes: list[str] = []
    if len(listed_rows) < len(display_rows):
        notes.append(
            f"Showing the {len(listed_rows)} matched or major reference peaks of {total or len(display_rows)}; "
            "the full list is given for the top-ranked candidate only."
        )
        return headers, rows, notes
    if total > displayed > 0:
        notes.append(f"Showing {displayed} of {total} reference peaks.")
        notes.append("Remaining peaks omitted from visible table by display policy.")
    elif total and not rows:
        notes.append(f"{total} reference peaks were available, but none were selected for display.")
    policy = _xrd_reference_peak_display_payload(dossier).get("Selection Policy")
    if policy:
        notes.append(policy)
    return headers, rows, notes


def _xrd_structure_visual_payload(dossier: Mapping[str, Any]) -> dict[str, str]:
    structure = dict(dossier.get("structure_payload") or {})
    metadata = dict(dossier.get("reference_metadata") or {})
    source_assets = [dict(item) for item in (dossier.get("source_assets") or []) if isinstance(item, Mapping)]
    availability = normalize_report_text(structure.get("availability") or "none").replace("_", " ")
    payload = _table_payload(
        {
            "availability_state": availability,
            "formula": structure.get("formula_unicode") or metadata.get("formula_unicode") or structure.get("formula") or metadata.get("formula_pretty") or metadata.get("formula"),
            "formula_raw": structure.get("formula") or metadata.get("formula"),
            "space_group": structure.get("space_group") or metadata.get("space_group"),
            "symmetry": structure.get("symmetry") or metadata.get("symmetry"),
            "source_url": structure.get("source_url") or metadata.get("source_url"),
            "provider_url": structure.get("provider_url") or metadata.get("provider_url"),
            "linked_source_count": structure.get("source_asset_count") or len(source_assets),
            "embeddable_visual_asset_count": structure.get("rendered_asset_count"),
            "notes": structure.get("notes") or metadata.get("attribution"),
        }
    )
    if not source_assets:
        payload["Fallback Note"] = normalize_report_text(XRD_NO_VISUAL_ASSET_NOTE)
    return payload


def _xrd_asset_label(dossier: Mapping[str, Any], asset: Mapping[str, Any], *, index: int) -> str:
    label = normalize_report_text(asset.get("label") or f"Asset {index}")
    provider = normalize_report_text(
        (dossier.get("candidate_overview") or {}).get("provider")
        or (dossier.get("reference_metadata") or {}).get("provider")
        or ""
    )
    if provider and label in {"Source Reference", "Provider Reference", "Reference Image", "Crystal Structure Asset"}:
        return normalize_report_text(f"{provider} {label}")
    return label


def _xrd_source_asset_matrix(dossier: Mapping[str, Any]) -> tuple[list[str], list[list[str]]]:
    rows: list[list[str]] = []
    for index, asset in enumerate((dossier.get("source_assets") or []), start=1):
        if not isinstance(asset, Mapping):
            continue
        location = normalize_report_text(
            asset.get("url")
            or asset.get("artifact_key")
            or "Not recorded"
        )
        rows.append(
            [
                _xrd_asset_label(dossier, asset, index=index),
                _format_value(asset.get("kind")).replace("_", " "),
                _format_value(asset.get("available")),
                location,
            ]
        )
    return ["Label", "Type", "Available", "Link / Asset"], rows


def _xrd_source_asset_lines(dossier: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    for index, asset in enumerate((dossier.get("source_assets") or []), start=1):
        if not isinstance(asset, Mapping):
            continue
        location = str(asset.get("url") or asset.get("artifact_key") or "").strip()
        if not location:
            continue
        lines.append(f"{_xrd_asset_label(dossier, asset, index=index)}: {location}")
    return lines


def _xrd_provenance_payload(dossier: Mapping[str, Any]) -> dict[str, str]:
    provenance = dict(dossier.get("provenance") or {})
    return _table_payload(
        {
            "provider": provenance.get("provider"),
            "package": provenance.get("package"),
            "package_version": provenance.get("package_version"),
            "library_request_id": provenance.get("library_request_id"),
            "candidate_id": provenance.get("candidate_id"),
            "source_id": provenance.get("source_id"),
            "raw_label": provenance.get("raw_label"),
            "attribution": provenance.get("attribution"),
        }
    )


def _xrd_renderable_assets(dossier: Mapping[str, Any], figures: dict | None) -> list[tuple[str, bytes]]:
    rendered: list[tuple[str, bytes]] = []
    if not isinstance(figures, Mapping):
        return rendered
    for asset in dossier.get("source_assets") or []:
        if not isinstance(asset, Mapping):
            continue
        artifact_key = str(asset.get("artifact_key") or "").strip()
        if not artifact_key:
            continue
        png_bytes = figures.get(artifact_key)
        if isinstance(png_bytes, (bytes, bytearray)):
            rendered.append((str(asset.get("label") or artifact_key), bytes(png_bytes)))
    return rendered


def _render_docx_matrix_table(doc: Document, headers: list[str], rows: list[list[Any]], *, heading: str | None = None, heading_level: int = 3) -> None:
    if not headers or not rows:
        return
    if heading:
        doc.add_paragraph(title_case(normalize_report_text(heading)), style=f"Heading {heading_level}")
    _add_results_table(doc, headers, rows)
    _add_docx_spacer(doc)


def _add_docx_figure(doc: Document, png_bytes: bytes, *, label: str, caption: str, width_inches: float = 5.6) -> None:
    """Picture kept on the same page as its caption: bold label, plain caption text."""
    try:
        doc.add_picture(io.BytesIO(png_bytes), width=Inches(width_inches))
        picture_paragraph = doc.paragraphs[-1]
    except Exception:
        picture_paragraph = doc.add_paragraph()
        missing_run = picture_paragraph.add_run("Figure image could not be embedded and was skipped.")
        missing_run.italic = True
        missing_run.font.color.rgb = RGBColor.from_string(MUTED_INK)
    picture_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    picture_paragraph.paragraph_format.keep_with_next = True
    picture_paragraph.paragraph_format.space_before = Pt(6)
    picture_paragraph.paragraph_format.space_after = Pt(0)
    caption_paragraph = doc.add_paragraph(style="Caption")
    label_run = caption_paragraph.add_run(f"{normalize_report_text(label)}. " if label else "")
    label_run.bold = True
    caption_paragraph.add_run(_presentation_text(caption))


def _render_xrd_reference_dossier_docx(doc: Document, dossier: Mapping[str, Any], *, figures: dict | None) -> None:
    rank = _format_value(dossier.get("rank"))
    doc.add_paragraph(normalize_report_text(f"Candidate Reference Dossier — Rank #{rank}"), style="Heading 3")
    blocks = _xrd_dossier_blocks(dossier)

    def add_block(title: str) -> None:
        if blocks.get(title):
            doc.add_paragraph(title, style="Heading 4")
            _add_key_value_table(doc, blocks[title])
            _add_docx_spacer(doc)

    for title in ("Candidate Overview", "Match Evidence Summary", "Reference Metadata"):
        add_block(title)

    headers, rows, notes = _xrd_reference_peak_matrix(dossier)
    if rows or notes:
        doc.add_paragraph("Reference Peaks", style="Heading 4")
    if rows:
        _render_docx_matrix_table(doc, headers, rows)
    for note in notes:
        doc.add_paragraph(normalize_report_text(note))
    if rows or notes:
        _add_docx_spacer(doc)

    asset_lines = _xrd_source_asset_lines(dossier)
    if not _xrd_dossier_is_primary(dossier):
        for line in asset_lines:
            _append_docx_text_with_links(doc.add_paragraph(), normalize_report_text(line))
        if asset_lines:
            _add_docx_spacer(doc)
        return

    add_block("Structure / Visual Evidence")
    if asset_lines:
        doc.add_paragraph("Linked Source and Provider Assets", style="Heading 4")
    for line in asset_lines:
        _append_docx_text_with_links(doc.add_paragraph(), normalize_report_text(line))
    rendered_assets = _xrd_renderable_assets(dossier, figures)
    if rendered_assets:
        for label, png_bytes in rendered_assets:
            _add_docx_figure(doc, png_bytes, label="", caption=label, width_inches=4.6)
    else:
        doc.add_paragraph(normalize_report_text(XRD_NO_VISUAL_ASSET_NOTE))
    _add_docx_spacer(doc)

    add_block("Provenance / Attribution")


def _render_xrd_reference_dossier_pdf(
    story,
    dossier: Mapping[str, Any],
    *,
    figures: dict | None,
    add_heading,
    add_kv_table,
    add_matrix_table,
    add_paragraph,
    add_figure,
    note_style,
    spacer_factory,
) -> None:
    rank = _format_value(dossier.get("rank"))
    add_heading(f"Candidate Reference Dossier — Rank #{rank}", level=3)
    blocks = _xrd_dossier_blocks(dossier)

    def add_block(title: str) -> None:
        if blocks.get(title):
            add_heading(title, level=3)
            add_kv_table(blocks[title], compact=True)
            story.append(spacer_factory(1, 4))

    for title in ("Candidate Overview", "Match Evidence Summary", "Reference Metadata"):
        add_block(title)

    headers, rows, notes = _xrd_reference_peak_matrix(dossier)
    if rows or notes:
        add_heading("Reference Peaks", level=3)
    if rows:
        add_matrix_table(headers, rows, compact=True)
    for note in notes:
        story.append(spacer_factory(1, 2))
        add_paragraph(note, note_style)
    if rows or notes:
        story.append(spacer_factory(1, 4))

    asset_lines = _xrd_source_asset_lines(dossier)
    if not _xrd_dossier_is_primary(dossier):
        for line in asset_lines:
            add_paragraph(line)
        story.append(spacer_factory(1, 6))
        return

    add_block("Structure / Visual Evidence")
    if asset_lines:
        add_heading("Linked Source and Provider Assets", level=3)
    for line in asset_lines:
        add_paragraph(line)
    rendered_assets = _xrd_renderable_assets(dossier, figures)
    if rendered_assets:
        for label, png_bytes in rendered_assets:
            add_figure(png_bytes, label="", caption=label, max_height_ratio=0.26)
    else:
        add_paragraph(XRD_NO_VISUAL_ASSET_NOTE)
    story.append(spacer_factory(1, 4))

    add_block("Provenance / Attribution")
    story.append(spacer_factory(1, 2))


def _render_record_mapping(doc: Document, title: str, payload: dict | None) -> None:
    payload = payload or {}
    if not payload:
        return

    doc.add_paragraph(title_case(normalize_report_text(title)), style="Heading 3")
    if title in _BULLET_SECTION_TITLES:
        for key, value in payload.items():
            paragraph = doc.add_paragraph(style="List Bullet")
            if title not in {"Scientific Interpretation", "Alternative Explanations", "Recommended Follow-Up Experiments"}:
                label_run = paragraph.add_run(f"{_presentation_text(key)}: ")
                label_run.bold = True
            _append_docx_text_with_links(paragraph, normalize_report_text(value))
        _add_docx_spacer(doc)
        return

    if title == "Warnings and Limitations":
        for group, values in payload.items():
            doc.add_paragraph(normalize_report_text(group), style="Heading 4")
            if isinstance(values, list):
                for item in values:
                    paragraph = doc.add_paragraph(style="List Bullet")
                    _append_docx_text_with_links(paragraph, normalize_report_text(item))
            else:
                paragraph = doc.add_paragraph(style="List Bullet")
                _append_docx_text_with_links(paragraph, normalize_report_text(values))
        _add_docx_spacer(doc)
        return

    _add_key_value_table(doc, {key: _format_value(value) for key, value in payload.items()})
    _add_docx_spacer(doc)


def _render_docx_matrix_section(doc: Document, title: str, headers: list[str], rows: list[list[Any]]) -> None:
    _render_docx_matrix_table(doc, headers, rows, heading=title, heading_level=3)


def _render_main_record_docx(
    doc: Document,
    record: dict,
    *,
    figures: dict | None = None,
    used_figures: set[str] | None = None,
) -> None:
    if used_figures is None:
        used_figures = set()
    doc.add_paragraph(_paper_record_heading(record, {}), style="Heading 2")

    primary_key = _record_primary_figure_key(record)
    matched_figures = select_record_figures(record, figures, used_figures)
    if not matched_figures and primary_key and figures is not None and primary_key not in figures:
        doc.add_paragraph(
            normalize_report_text(
                f"Report figure unavailable: expected image for '{primary_key}' was not found in the export figure bundle."
            ),
            style="Intense Quote",
        )
        _add_docx_spacer(doc)

    for index, (caption, png_bytes) in enumerate(matched_figures, start=1):
        _add_docx_figure(doc, png_bytes, label=f"Figure {index}", caption=caption)

    key_results = _record_key_results(record)
    if key_results:
        _render_record_mapping(doc, "Key Results", key_results)

    consensus_note = _xrd_candidate_consensus_note(record)
    if consensus_note:
        doc.add_paragraph(consensus_note)
    peak_assignment = _xrd_peak_assignment_matrix(record)
    if peak_assignment:
        _render_docx_matrix_section(doc, *peak_assignment)

    for title, payload in _record_main_sections(record):
        _render_record_mapping(doc, title, payload)

    major_events = _tga_major_events(record)
    if major_events:
        _render_docx_matrix_section(
            doc,
            "Major Decomposition Events",
            ["Event", "Midpoint Temperature (°C)", "Mass Loss (%)", "Final Residue (%)"],
            major_events,
        )
    else:
        compact = _record_compact_rows(record)
        if compact:
            headers, rows = compact
            title = "Top Candidates" if str(record.get("analysis_type") or "").upper() == "XRD" else "Compact Key Table"
            _render_docx_matrix_section(doc, title, headers, rows)


def _render_appendix_docx(
    doc: Document,
    *,
    records: list[dict],
    datasets: dict,
    comparison_payload: dict[str, Any] | None,
    figures: dict | None,
) -> None:
    dataset_sections = []
    for dataset_key, dataset in datasets.items():
        payload = _appendix_dataset_metadata(getattr(dataset, "metadata", {}) or {})
        if payload:
            dataset_sections.append((dataset_key, payload))

    record_sections = []
    for record in records:
        sections = _record_appendix_sections(
            record, already_reported_metadata=[payload for _key, payload in dataset_sections]
        )
        matrix_sections = _record_appendix_matrix_sections(record)
        dossiers = _xrd_reference_dossiers(record)
        full_rows = _appendix_full_rows(record)
        if sections or matrix_sections or dossiers or full_rows:
            record_sections.append((record, sections, matrix_sections, dossiers, full_rows))

    comparison_has_content = bool(comparison_payload and (comparison_payload.get("appendix_overview") or comparison_payload.get("appendix_batch_rows")))
    if not (dataset_sections or record_sections or comparison_has_content):
        return

    _add_heading(doc, "Appendix A — Reproducibility and Audit Trail", level=1)

    if dataset_sections:
        doc.add_paragraph("Dataset Import and Metadata Technical Details", style="Heading 2")
        for dataset_key, payload in dataset_sections:
            doc.add_paragraph(_dataset_label(dataset_key, datasets), style="Heading 3")
            _add_key_value_table(doc, payload)
            _add_docx_spacer(doc)

    if comparison_has_content:
        doc.add_paragraph("Comparison Workspace Technical Context", style="Heading 2")
        if comparison_payload.get("appendix_overview"):
            _add_key_value_table(doc, comparison_payload["appendix_overview"])
            _add_docx_spacer(doc)
        batch_rows = comparison_payload.get("appendix_batch_rows") or []
        if batch_rows:
            batch_totals = summarize_batch_outcomes(batch_rows)
            _add_key_value_table(
                doc,
                {
                    "Batch Total": batch_totals["total"],
                    "Saved": batch_totals["saved"],
                    "Blocked": batch_totals["blocked"],
                    "Failed": batch_totals["failed"],
                },
            )
            _add_docx_spacer(doc)
            _render_docx_matrix_section(
                doc,
                "Batch Summary",
                ["Run", "Sample", "Template", "Execution", "Validation", "Calibration", "Reference", "Result ID", "Error ID", "Reason"],
                [
                    [
                        _format_value(row.get("dataset_key")),
                        _format_value(row.get("sample_name")),
                        _format_value(row.get("workflow_template")),
                        _format_value(row.get("execution_status")),
                        _format_value(row.get("validation_status")),
                        _format_value(row.get("calibration_state")),
                        _format_value(row.get("reference_state")),
                        _format_value(row.get("result_id")),
                        _format_value(row.get("error_id")),
                        _format_value(row.get("failure_reason")),
                    ]
                    for row in batch_rows
                ],
            )

    for record, sections, matrix_sections, dossiers, full_rows in record_sections:
        doc.add_paragraph(_record_title(record), style="Heading 2")
        if len(sections) > 1:
            note_run = doc.add_paragraph().add_run(_APPENDIX_REPEAT_NOTE)
            note_run.italic = True
            note_run.font.color.rgb = RGBColor.from_string(MUTED_INK)
        for title, payload in sections:
            _render_record_mapping(doc, title, payload)
        for title, headers, rows in matrix_sections:
            _render_docx_matrix_section(doc, title, headers, rows)
        for dossier in dossiers:
            _render_xrd_reference_dossier_docx(doc, dossier, figures=figures)
        if full_rows:
            headers, rows = full_rows
            table_title = (
                "Curated Candidate Table"
                if str(record.get("analysis_type") or "").upper() == "XRD"
                else "Full Raw Data Table"
            )
            _render_docx_matrix_section(doc, table_title, headers, rows)


def _lab_profile(branding: dict | None) -> dict | None:
    """Lab report profile injected for Lab plans (``branding["lab_profile"]``)."""
    profile = (branding or {}).get("lab_profile")
    if not isinstance(profile, dict) or not (profile.get("lab_name") or "").strip():
        return None
    return profile


def _accent_rgb(profile: dict) -> tuple[int, int, int]:
    raw = str(profile.get("accent_color") or "").lstrip("#")
    try:
        if len(raw) == 6:
            return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except ValueError:
        pass
    return (0xC9, 0x40, 0x1A)


def _lab_footer_text(profile: dict, branding: dict | None = None) -> str:
    footer = (profile.get("footer_text") or "").strip()
    if footer:
        return footer
    prepared = f"Prepared by {profile.get('lab_name')}"
    return f"{prepared} with {PRODUCT_NAME}" if shows_product_mark(branding) else prepared


def _docx_bottom_rule(paragraph, hex_color: str, *, size: int = 8) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    for child in p_pr.findall(qn("w:pBdr")):
        p_pr.remove(child)
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), hex_color)
    borders.append(bottom)
    p_pr.append(borders)


def _apply_docx_lab_profile(doc: Document, branding: dict | None) -> None:
    """Running lab header and footer on every page of a Lab-plan report."""
    profile = _lab_profile(branding)
    if profile is None:
        return
    rgb = _accent_rgb(profile)
    hex_color = "%02X%02X%02X" % rgb
    for index, section in enumerate(doc.sections):
        if index > 0 and section.header.is_linked_to_previous:
            continue  # inherits the first section's lab header and footer
        header = section.header
        para = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
        para.text = ""
        name_run = para.add_run(normalize_report_text(profile.get("lab_name") or ""))
        name_run.bold = True
        name_run.font.size = Pt(9)
        name_run.font.color.rgb = RGBColor(*rgb)
        institution = (profile.get("institution") or "").strip()
        if institution:
            inst_run = para.add_run(normalize_report_text(f"   {institution}"))
            inst_run.font.size = Pt(9)
            inst_run.font.color.rgb = RGBColor(0x5D, 0x64, 0x6E)
        _docx_bottom_rule(para, hex_color)

        footer = section.footer
        fpara = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        fpara.text = ""
        fpara.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fpara.add_run(f"{normalize_report_text(_lab_footer_text(profile, branding))}  ·  ")
        frun.font.size = Pt(8)
        frun.font.color.rgb = RGBColor(0x5D, 0x64, 0x6E)
        _docx_append_page_number(fpara, size=8)


def _add_cover_page(doc: Document, branding: dict | None, license_state: dict | None) -> None:
    branding = branding or {}
    profile = _lab_profile(branding)
    accent = "%02X%02X%02X" % _accent_rgb(profile) if profile is not None else HEADING_INK

    top_gap = doc.add_paragraph()
    top_gap.paragraph_format.space_before = Pt(150)

    if branding.get("logo_bytes"):
        try:
            doc.add_picture(io.BytesIO(branding["logo_bytes"]), width=Inches(1.4))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        except Exception:
            pass

    title = resolve_report_title(branding, "AxisBench Professional Report")
    title_para = doc.add_paragraph(style="Title")
    title_para.paragraph_format.space_after = Pt(10)
    title_run = title_para.add_run(normalize_report_text(title))
    title_run.font.color.rgb = RGBColor.from_string(accent)
    _docx_bottom_rule(title_para, accent, size=12)

    subtitle_bits = [branding.get("company_name"), branding.get("lab_name")]
    subtitle = " | ".join(bit for bit in subtitle_bits if bit)
    if subtitle:
        subtitle_para = doc.add_paragraph()
        subtitle_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle_para.paragraph_format.space_before = Pt(8)
        subtitle_run = subtitle_para.add_run(normalize_report_text(subtitle))
        subtitle_run.italic = True
        subtitle_run.font.size = Pt(13)

    analyst = branding.get("analyst_name") or "Analyst not specified"
    cover_lines = [
        f"Analyst: {analyst}",
        f"Date: {_report_date_text(branding)}",
    ]
    if license_state and license_state.get("status") in {"trial", "activated"}:
        sku = (license_state.get("license") or {}).get("sku", "Professional")
        cover_lines.append(f"License status: {license_state['status']} ({sku})")

    doc.add_paragraph().paragraph_format.space_before = Pt(36)
    for text in cover_lines:
        line = doc.add_paragraph()
        line.alignment = WD_ALIGN_PARAGRAPH.CENTER
        line.paragraph_format.space_after = Pt(3)
        run = line.add_run(normalize_report_text(text))
        run.font.size = Pt(10.5)
        run.font.color.rgb = RGBColor.from_string(MUTED_INK)

    doc.add_page_break()


def generate_docx_report(
    results: dict,
    datasets: dict,
    figures: Optional[dict] = None,
    file_path_or_buffer: Optional[Union[str, io.BytesIO]] = None,
    branding: Optional[dict] = None,
    comparison_workspace: Optional[dict] = None,
    license_state: Optional[dict] = None,
    figure_export_warnings: Optional[list[str]] = None,
    include_methods: bool = False,
) -> bytes:
    """Generate a DOCX report from normalized stable/experimental records."""
    valid_results, issues = split_valid_results(results)
    stable_results, experimental_results = partition_results_by_status(valid_results)
    all_records = stable_results + experimental_results
    comparison_payload = _build_comparison_payload(comparison_workspace, datasets, all_records)
    executive_rows = _build_executive_summary_rows(all_records, datasets, comparison_payload)
    executive_intro = _build_executive_summary_intro(all_records, datasets, comparison_payload)
    final_conclusion = _build_final_conclusion_paragraph(all_records, comparison_payload)
    used_figures: set[str] = set()

    doc = Document()
    _configure_docx_document(doc)
    _add_cover_page(doc, branding, license_state)

    _add_heading(doc, "Executive Summary", level=1)
    if executive_intro:
        doc.add_paragraph(normalize_report_text(executive_intro))
        _add_docx_spacer(doc)
    if executive_rows:
        _add_results_table(
            doc,
            ["Dataset / Set", "Analysis Type", "Key Metrics", "Scientific Interpretation", "Confidence / Limitation"],
            executive_rows,
        )
    else:
        doc.add_paragraph("No analysis results were available for executive summarization.")
    _add_docx_spacer(doc)

    _add_heading(doc, "Experimental Conditions", level=1)
    if not datasets:
        doc.add_paragraph("No dataset metadata available.")
    else:
        for dataset_key, dataset in datasets.items():
            doc.add_paragraph(_dataset_label(dataset_key, datasets), style="Heading 2")
            payload = _main_conditions_payload(dataset_key, dataset, all_records)
            if payload:
                _add_key_value_table(doc, payload)
            else:
                doc.add_paragraph("No reader-facing experimental metadata available.")
            _add_docx_spacer(doc)

    methods = build_methods_text(all_records) if include_methods else None
    if methods and not methods.empty:
        _add_heading(doc, "Methods", level=1)
        for paragraph in methods.paragraphs:
            doc.add_paragraph(normalize_report_text(paragraph))
        if methods.references:
            doc.add_paragraph("Methods References", style="Heading 2")
            for entry in methods.references:
                doc.add_paragraph(normalize_report_text(entry), style="List Bullet")
        _add_docx_spacer(doc)

    if comparison_payload:
        _add_heading(doc, "Comparison Overview", level=1)
        if comparison_payload.get("overview"):
            _add_key_value_table(doc, comparison_payload["overview"])
            _add_docx_spacer(doc)
        if comparison_payload.get("metric_rows"):
            _add_results_table(doc, comparison_payload["metric_headers"], comparison_payload["metric_rows"])
            _add_docx_spacer(doc)
        if comparison_payload.get("excluded_note"):
            doc.add_paragraph("Comparison Coverage Note", style="Heading 2")
            doc.add_paragraph(normalize_report_text(comparison_payload["excluded_note"]))
            _add_docx_spacer(doc)
        if comparison_payload.get("interpretation"):
            doc.add_paragraph("Comparison Interpretation", style="Heading 2")
            doc.add_paragraph(normalize_report_text(comparison_payload["interpretation"]))
            _add_docx_spacer(doc)
        comparison_figures = select_comparison_figures(
            figures,
            used_figures,
            comparison_workspace=comparison_workspace,
        )
        if comparison_figures:
            doc.add_paragraph("Comparison Figures", style="Heading 2")
            for index, (caption, png_bytes) in enumerate(comparison_figures, start=1):
                _add_docx_figure(doc, png_bytes, label=f"Comparison Figure {index}", caption=caption)

    export_warn = [str(item) for item in (figure_export_warnings or []) if str(item).strip()]
    if export_warn:
        _add_heading(doc, "Figure Export Notes", level=1)
        doc.add_paragraph(
            normalize_report_text(
                "The following issues were detected while assembling figures for this export. "
                "Narrative sections may still be complete without embedded plots."
            )
        )
        for line in export_warn:
            doc.add_paragraph(normalize_report_text(line), style="List Bullet")
        _add_docx_spacer(doc)

    _add_heading(doc, "Stable Analyses", level=1)
    if not stable_results:
        doc.add_paragraph("No stable analysis results available.")
    else:
        for record in stable_results:
            _render_main_record_docx(doc, record, figures=figures, used_figures=used_figures)

    if experimental_results:
        _add_heading(doc, "Experimental Analyses", level=1)
        doc.add_paragraph("These results are included for reference but remain outside the stable workflow guarantee.")
        for record in experimental_results:
            _render_main_record_docx(doc, record, figures=figures, used_figures=used_figures)

    report_notes = (branding or {}).get("report_notes")
    if report_notes:
        _add_heading(doc, "Analyst Notes", level=1)
        doc.add_paragraph(str(report_notes))

    if issues:
        _add_heading(doc, "Skipped Records", level=1)
        for issue in issues:
            doc.add_paragraph(issue, style="List Bullet")

    if figures:
        remaining = [
            (caption, png_bytes)
            for caption, png_bytes in figures.items()
            if caption not in used_figures and not _is_comparison_figure_caption(str(caption))
        ]
        if remaining:
            _add_heading(doc, "Additional Figures", level=1)
            for index, (caption, png_bytes) in enumerate(remaining, start=1):
                _add_docx_figure(doc, png_bytes, label=f"Additional Figure {index}", caption=caption)

    if final_conclusion:
        _add_heading(doc, "Final Conclusion", level=1)
        doc.add_paragraph(normalize_report_text(final_conclusion))
        _add_docx_spacer(doc)

    _render_appendix_docx(doc, records=all_records, datasets=datasets, comparison_payload=comparison_payload, figures=figures)
    _apply_docx_page_furniture(
        doc,
        resolve_report_title(branding, "AxisBench Professional Report"),
        product_mark=shows_product_mark(branding),
    )
    _apply_docx_lab_profile(doc, branding)

    buffer = io.BytesIO()
    doc.save(buffer)
    docx_bytes = buffer.getvalue()

    if isinstance(file_path_or_buffer, str):
        with open(file_path_or_buffer, "wb") as fh:
            fh.write(docx_bytes)
    elif isinstance(file_path_or_buffer, io.BytesIO):
        file_path_or_buffer.write(docx_bytes)
        file_path_or_buffer.seek(0)

    return docx_bytes


def _comparison_batch_rows(comparison_workspace: dict | None) -> list[dict]:
    comparison_workspace = comparison_workspace or {}
    return normalize_batch_summary_rows(comparison_workspace.get("batch_summary") or [])


def generate_csv_summary(
    results: dict,
    file_path_or_buffer: Optional[Union[str, io.StringIO]] = None,
) -> str:
    """Generate a flat CSV summary from normalized result records."""
    valid_results, _ = split_valid_results(results)
    flat_rows = flatten_result_records(valid_results)

    fieldnames = [
        "result_id",
        "status",
        "analysis_type",
        "dataset_key",
        "section",
        "row_index",
        "field",
        "value",
    ]

    str_buffer = io.StringIO()
    writer = csv.DictWriter(str_buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in flat_rows:
        # Values carry user-supplied names; CSV has no cell types, so a
        # formula-looking string is prefixed before it reaches the file.
        writer.writerow(neutralize_csv_row(row))
    csv_str = str_buffer.getvalue()

    if isinstance(file_path_or_buffer, str):
        with open(file_path_or_buffer, "w", newline="", encoding="utf-8") as fh:
            fh.write(csv_str)
    elif isinstance(file_path_or_buffer, io.StringIO):
        file_path_or_buffer.write(csv_str)
        file_path_or_buffer.seek(0)

    return csv_str


def pdf_export_available() -> bool:
    """Return whether reportlab is installed for PDF export."""
    try:  # pragma: no cover - availability depends on environment
        import reportlab  # noqa: F401
    except ImportError:
        return False
    return True


def _configure_pdf_font(styles) -> str | None:
    """Register the Times New Roman family (or its fallback) and apply it to ``styles``."""
    try:  # pragma: no cover - optional dependency path
        faces = register_pdf_fonts()
    except Exception:
        return None
    for style_name in ("Normal", "BodyText", "Title", "Heading1", "Heading2", "Heading3", "Heading4"):
        if style_name in styles:
            styles[style_name].fontName = faces.regular
    return faces.regular


def _insert_soft_breaks(value: Any, *, chunk: int = 20, max_chars: int | None = None) -> str:
    text = normalize_report_text(_format_value(value))
    if max_chars and len(text) > max_chars:
        text = f"{text[: max_chars - 1]}…"
    if not text:
        return ""
    tokens = text.split(" ")
    wrapped_tokens: list[str] = []
    for token in tokens:
        if len(token) <= chunk:
            wrapped_tokens.append(token)
            continue
        pieces = [token[i : i + chunk] for i in range(0, len(token), chunk)]
        wrapped_tokens.append("​".join(pieces))
    return " ".join(wrapped_tokens)


def _pdf_escape(text: Any) -> str:
    from xml.sax.saxutils import escape

    return escape(str(text or ""))


def _pdf_markup(value: Any) -> str:
    """Escape text for a reportlab Paragraph and turn markdown/bare links into live links."""
    text = _presentation_text(value)
    if not text:
        return ""

    def link(url: str, label: str) -> str:
        return f'<a href="{_pdf_escape(url)}" color="#1F4E9A">{_pdf_escape(label)}</a>'

    def plain(segment: str) -> str:
        out: list[str] = []
        cursor = 0
        for match in _BARE_URL_PATTERN.finditer(segment):
            out.append(_pdf_escape(segment[cursor : match.start()]))
            out.append(link(match.group(1), match.group(1)))
            cursor = match.end()
        out.append(_pdf_escape(segment[cursor:]))
        return "".join(out)

    parts: list[str] = []
    cursor = 0
    for match in _MARKDOWN_LINK_PATTERN.finditer(text):
        parts.append(plain(text[cursor : match.start()]))
        parts.append(link(match.group(2), match.group(1)))
        cursor = match.end()
    parts.append(plain(text[cursor:]))
    return "".join(parts)


def _pdf_table_style(colors, *, rows: int, zebra: bool, numeric_columns: list[int]):
    from reportlab.platypus import TableStyle

    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), CELL_PAD_X),
        ("RIGHTPADDING", (0, 0), (-1, -1), CELL_PAD_X),
        ("TOPPADDING", (0, 0), (-1, -1), CELL_PAD_Y),
        ("BOTTOMPADDING", (0, 0), (-1, -1), CELL_PAD_Y + 0.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{HEADER_FILL}")),
        ("LINEABOVE", (0, 0), (-1, 0), 0.9, colors.HexColor(f"#{RULE_STRONG}")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(f"#{RULE_STRONG}")),
        ("LINEBELOW", (0, -1), (-1, -1), 0.9, colors.HexColor(f"#{RULE_STRONG}")),
    ]
    if rows > 2:
        commands.append(("LINEBELOW", (0, 1), (-1, -2), 0.25, colors.HexColor(f"#{RULE_HAIRLINE}")))
    if zebra and rows > 2:
        commands.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(f"#{ZEBRA_FILL}")]))
    for column in numeric_columns:
        commands.append(("ALIGN", (column, 0), (column, -1), "RIGHT"))
    return TableStyle(commands)


def _pdf_cell_styles(paragraph_style, header_style):
    from reportlab.lib.styles import ParagraphStyle

    cell = ParagraphStyle("ReportCell", parent=paragraph_style, alignment=0, spaceBefore=0, spaceAfter=0)
    key = ParagraphStyle("ReportKeyCell", parent=cell, textColor=f"#{MUTED_INK}")
    header = ParagraphStyle("ReportHeaderCell", parent=header_style, alignment=0, spaceBefore=0, spaceAfter=0)
    header_right = ParagraphStyle("ReportHeaderCellRight", parent=header, alignment=2)
    cell_right = ParagraphStyle("ReportCellRight", parent=cell, alignment=2)
    return cell, key, header, header_right, cell_right


def _build_pdf_kv_table(
    payload: dict[str, Any],
    *,
    available_width: float,
    paragraph_style,
    header_style,
    colors,
    font_name: str | None = None,
    compact: bool = False,
):
    from reportlab.platypus import Paragraph, Table

    cell, key, header, _header_right, _cell_right = _pdf_cell_styles(paragraph_style, header_style)
    col_widths = [available_width * 0.34, available_width * 0.66]
    key_chunk = soft_break_chunk(col_widths[0], cell.fontSize)
    value_chunk = soft_break_chunk(col_widths[1], cell.fontSize)
    rows = [[Paragraph("Parameter", header), Paragraph("Value", header)]]
    for item_key, value in payload.items():
        rows.append(
            [
                Paragraph(_pdf_escape(_insert_soft_breaks(item_key, chunk=key_chunk)), key),
                Paragraph(_pdf_escape(_insert_soft_breaks(value, chunk=value_chunk, max_chars=420)), cell),
            ]
        )
    table = Table(rows, colWidths=col_widths, hAlign="CENTER", repeatRows=1)
    table.setStyle(_pdf_table_style(colors, rows=len(rows), zebra=True, numeric_columns=[]))
    return table


def _pdf_matrix_cells(
    headers: list[str],
    rows: list[list[Any]],
) -> tuple[list[str], list[list[str]]]:
    header_labels = [normalize_report_text(humanize_header(header)) for header in headers]
    body = [
        [normalize_report_text(_format_value(value)) for value in row][: len(headers)] + [""] * max(0, len(headers) - len(row))
        for row in (rows or [])
    ]
    return header_labels, body


def _build_pdf_matrix_table(
    headers: list[str],
    rows: list[list[Any]],
    *,
    available_width: float,
    paragraph_style,
    header_style,
    colors,
    font_name: str | None = None,
    compact: bool = False,
    columns: tuple[int, ...] | None = None,
    widths: tuple[float, ...] | None = None,
):
    """One booktabs table. Without an explicit column group, all columns share the width."""
    from reportlab.platypus import Paragraph, Table

    if not headers:
        return Table([])
    header_labels, body = _pdf_matrix_cells(headers, rows)
    if columns is None or widths is None:
        planned = plan_table_columns(
            header_labels,
            body,
            available_width=available_width,
            body_size=paragraph_style.fontSize,
            max_columns=max(len(headers), 1),
        )
        if len(planned) == 1:
            columns, widths = planned[0].columns, planned[0].widths
        else:
            columns = tuple(range(len(headers)))
            widths = tuple(available_width / len(headers) for _ in headers)
    cell, _key, header, header_right, cell_right = _pdf_cell_styles(paragraph_style, header_style)
    numeric = [is_numeric_column([row[column] for row in body]) for column in columns]

    matrix = [
        [
            Paragraph(
                _pdf_escape(_insert_soft_breaks(header_labels[column], chunk=soft_break_chunk(width, header.fontSize), max_chars=120)),
                header_right if numeric[position] else header,
            )
            for position, (column, width) in enumerate(zip(columns, widths))
        ]
    ]
    for row in body:
        matrix.append(
            [
                Paragraph(
                    _pdf_escape(_insert_soft_breaks(row[column], chunk=soft_break_chunk(width, cell.fontSize), max_chars=280)),
                    cell_right if numeric[position] else cell,
                )
                for position, (column, width) in enumerate(zip(columns, widths))
            ]
        )
    table = Table(matrix, colWidths=list(widths), hAlign="CENTER", repeatRows=1)
    table.setStyle(
        _pdf_table_style(
            colors,
            rows=len(matrix),
            zebra=True,
            numeric_columns=[position for position, flag in enumerate(numeric) if flag],
        )
    )
    return table


def _build_pdf_matrix_flowables(
    headers: list[str],
    rows: list[list[Any]],
    *,
    available_width: float,
    paragraph_style,
    header_style,
    note_style,
    colors,
    compact: bool = False,
) -> list:
    """Portrait-only matrix: a table too wide for the page is split into column groups."""
    from reportlab.platypus import KeepTogether, Paragraph, Spacer

    if not headers:
        return []
    header_labels, body = _pdf_matrix_cells(headers, rows)
    groups = plan_table_columns(header_labels, body, available_width=available_width, body_size=paragraph_style.fontSize)
    flowables: list = []
    for index, group in enumerate(groups):
        table = _build_pdf_matrix_table(
            headers,
            rows,
            available_width=available_width,
            paragraph_style=paragraph_style,
            header_style=header_style,
            colors=colors,
            compact=compact,
            columns=group.columns,
            widths=group.widths,
        )
        parts: list = []
        if len(groups) > 1:
            note = (
                f"Part {index + 1} of {len(groups)}; the first column repeats in every part."
                if index == 0
                else f"Part {index + 1} of {len(groups)} (continued)."
            )
            if index:
                parts.append(Spacer(1, 6))
            parts.append(Paragraph(_pdf_escape(note), note_style))
        parts.append(table)
        # Short tables move as a unit; long ones split by row with the header repeated.
        if keeps_together(body):
            flowables.append(KeepTogether(parts))
        else:
            flowables.extend(parts)
    return flowables


def _pdf_render_sections(record: dict) -> list[tuple[str, dict[str, Any]]]:
    """Return PDF-facing sections with redundant legacy scientific block removed."""
    allowed_titles = {
        "Primary Scientific Interpretation",
        "Evidence Supporting This Interpretation",
        "XRD Candidate Literature Check",
        "Thermal Literature Search Summary",
        "Literature Comparison",
        "Supporting References",
        "Relevant References",
        "Relevant Papers",
        "Contradictory or Alternative References",
        "Alternative or Non-Validating References",
        "Alternative or Non-Validating Papers",
        "Alternative Explanations",
        "Uncertainty and Methodological Limits",
        "Recommended Follow-Up Literature Checks",
        "Recommended Follow-Up Experiments",
    }
    output = []
    for title, payload in _record_main_sections(record):
        if title not in allowed_titles:
            continue
        output.append((title, payload))
    return output


_PDF_KEYED_BULLET_SECTIONS = {
    "Evidence Supporting This Interpretation",
    "Uncertainty and Methodological Limits",
    "Literature Comparison",
    "Supporting References",
    "Contradictory or Alternative References",
    "Relevant References",
    "Alternative or Non-Validating References",
    "XRD Candidate Literature Check",
    "Thermal Literature Search Summary",
    "Relevant Papers",
    "Alternative or Non-Validating Papers",
    "Recommended Follow-Up Literature Checks",
}


def generate_pdf_report(
    results: dict,
    datasets: dict,
    figures: Optional[dict] = None,
    file_path_or_buffer: Optional[Union[str, io.BytesIO]] = None,
    branding: Optional[dict] = None,
    comparison_workspace: Optional[dict] = None,
    license_state: Optional[dict] = None,
    figure_export_warnings: Optional[list[str]] = None,
    include_methods: bool = False,
) -> bytes:
    """Generate a scientific-paper-style PDF report: A4 portrait throughout, Times New Roman."""
    try:  # pragma: no cover - optional dependency
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.platypus import (
            BaseDocTemplate,
            Frame,
            Image,
            KeepTogether,
            PageBreak,
            PageTemplate,
            Paragraph,
            Spacer,
        )
        from reportlab.platypus.flowables import HRFlowable
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise ImportError("PDF export requires reportlab. Install it with: pip install reportlab") from exc

    valid_results, issues = split_valid_results(results)
    stable_results, experimental_results = partition_results_by_status(valid_results)
    all_records = stable_results + experimental_results
    comparison_payload = _build_comparison_payload(comparison_workspace, datasets, all_records)
    abstract_text, abstract_bullets = _build_pdf_abstract_layout(all_records, datasets)
    final_conclusion = _build_final_conclusion_paragraph(all_records, comparison_payload)

    side_margin = 22 * mm
    top_margin = 24 * mm
    bottom_margin = 22 * mm
    page_size = A4
    text_width = page_size[0] - (2 * side_margin)
    text_height = page_size[1] - top_margin - bottom_margin

    styles = getSampleStyleSheet()
    faces = register_pdf_fonts()
    _configure_pdf_font(styles)
    ink = colors.HexColor(f"#{INK}")
    heading_ink = colors.HexColor(f"#{HEADING_INK}")
    muted = colors.HexColor(f"#{MUTED_INK}")

    body_style = ParagraphStyle(
        'PaperBody',
        parent=styles['Normal'],
        fontName=faces.regular,
        fontSize=10.5,
        leading=14,
        alignment=TA_JUSTIFY,
        textColor=ink,
        spaceAfter=4,
    )
    bullet_style = ParagraphStyle(
        'PaperBullet',
        parent=body_style,
        alignment=TA_LEFT,
        leftIndent=13,
        bulletIndent=3,
        bulletFontName=faces.regular,
        spaceAfter=2.5,
    )
    small_style = ParagraphStyle('PaperSmall', parent=body_style, fontSize=8.5, leading=10.5, alignment=TA_LEFT, spaceAfter=0)
    note_style = ParagraphStyle('TableNote', parent=small_style, fontName=faces.italic, textColor=muted, spaceAfter=2, keepWithNext=1)
    caption_style = ParagraphStyle('FigureCaption', parent=small_style, fontSize=9.5, leading=12, alignment=TA_CENTER, spaceBefore=3, spaceAfter=10)
    table_header_style = ParagraphStyle('TableHeader', parent=small_style, fontName=faces.bold, textColor=heading_ink)
    meta_style = ParagraphStyle('TitleMeta', parent=small_style, fontName=faces.italic, fontSize=9.5, leading=12.5, alignment=TA_CENTER, textColor=muted)
    title_style = ParagraphStyle(
        'PaperTitle', parent=styles['Title'], fontName=faces.bold, fontSize=20, leading=25, alignment=TA_CENTER, textColor=heading_ink, spaceAfter=8
    )
    heading1 = ParagraphStyle(
        'PaperH1', parent=styles['Heading1'], fontName=faces.bold, fontSize=14.5, leading=18, textColor=heading_ink,
        spaceBefore=14, spaceAfter=6, keepWithNext=1,
    )
    heading2 = ParagraphStyle(
        'PaperH2', parent=styles['Heading2'], fontName=faces.bold, fontSize=12.5, leading=16, textColor=heading_ink,
        spaceBefore=10, spaceAfter=4, keepWithNext=1,
    )
    heading3 = ParagraphStyle(
        'PaperH3', parent=styles['Heading3'], fontName=faces.bold_italic, fontSize=11, leading=14, textColor=ink,
        spaceBefore=8, spaceAfter=3, keepWithNext=1,
    )

    report_title = resolve_report_title(branding, 'AxisBench Scientific Report')
    lab_profile = _lab_profile(branding)
    product_mark = shows_product_mark(branding)

    def _lab_page_decoration(canvas, page_doc) -> None:
        """Accent rule and lab name at the top of every Lab-plan page."""
        if lab_profile is None:
            return
        page_w, page_h = canvas._pagesize
        accent = colors.Color(*[c / 255 for c in _accent_rgb(lab_profile)])
        canvas.saveState()
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(1.2)
        top_y = page_h - top_margin + 14
        canvas.line(side_margin, top_y, page_w - side_margin, top_y)
        canvas.setFillColor(accent)
        canvas.setFont(faces.bold, 8.5)
        canvas.drawString(side_margin, top_y + 5, normalize_report_text(lab_profile.get('lab_name') or ''))
        canvas.setFillColor(muted)
        institution = (lab_profile.get('institution') or '').strip()
        if institution:
            canvas.setFont(faces.regular, 8.5)
            canvas.drawRightString(page_w - side_margin, top_y + 5, normalize_report_text(institution))
        canvas.restoreState()

    class _ReportCanvas(Canvas):
        """Adds the running header and 'Page X of Y' once the page count is known."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._page_states: list[dict] = []

        def showPage(self):  # noqa: N802 - reportlab API
            self._page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._page_states)
            for state in self._page_states:
                self.__dict__.update(state)
                self._draw_furniture(total)
                super().showPage()
            super().save()

        def _draw_furniture(self, total: int) -> None:
            page_w, _page_h = self._pagesize
            number = self._pageNumber
            self.saveState()
            if lab_profile is None and number > 1:
                header_y = page_size[1] - top_margin + 12
                self.setFont(faces.italic, 8.5)
                self.setFillColor(muted)
                self.drawRightString(page_w - side_margin, header_y + 4, normalize_report_text(report_title))
                self.setStrokeColor(colors.HexColor(f"#{RULE_HAIRLINE}"))
                self.setLineWidth(0.5)
                self.line(side_margin, header_y, page_w - side_margin, header_y)
            footer_y = bottom_margin - 14
            self.setFont(faces.regular, 8.5)
            self.setFillColor(muted)
            if lab_profile is not None:
                self.drawString(side_margin, footer_y, normalize_report_text(_lab_footer_text(lab_profile, branding)))
                self.drawRightString(page_w - side_margin, footer_y, f"Page {number} of {total}")
            elif product_mark:
                self.drawString(side_margin, footer_y, PRODUCT_MARK_FOOTER)
                self.drawRightString(page_w - side_margin, footer_y, f"Page {number} of {total}")
            else:
                self.drawCentredString(page_w / 2.0, footer_y, f"Page {number} of {total}")
            self.restoreState()

    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=page_size,
        leftMargin=side_margin,
        rightMargin=side_margin,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        pageCompression=0,
        title=normalize_report_text(report_title),
        author=normalize_report_text((branding or {}).get('analyst_name') or (PRODUCT_NAME if product_mark else '')),
    )
    doc.addPageTemplates(
        [
            PageTemplate(
                id='Portrait',
                pagesize=page_size,
                frames=[Frame(side_margin, bottom_margin, text_width, text_height, id='portrait_frame', leftPadding=0, rightPadding=0)],
                onPage=_lab_page_decoration,
            ),
        ]
    )

    story = []

    def add_heading(text: str, level: int = 1) -> None:
        style = heading1 if level == 1 else heading2 if level == 2 else heading3
        story.append(Paragraph(_pdf_markup(text), style))

    def add_paragraph(text: Any, style=None) -> None:
        markup = _pdf_markup(text)
        if markup:
            story.append(Paragraph(markup, style or body_style))

    def add_bullet(text: Any, *, label: str | None = None, style=None) -> None:
        markup = _pdf_markup(text)
        if label:
            markup = f"<b>{_pdf_markup(label)}:</b> {markup}"
        if markup:
            story.append(Paragraph(markup, style or bullet_style, bulletText="•"))

    def add_kv_table(payload: dict[str, Any], *, width: float = text_width, compact: bool = False) -> None:
        if not payload:
            return
        table = _build_pdf_kv_table(
            payload,
            available_width=width,
            paragraph_style=small_style,
            header_style=table_header_style,
            colors=colors,
            font_name=faces.regular,
            compact=compact,
        )
        story.append(KeepTogether([table]) if keeps_together([[key, _format_value(value)] for key, value in payload.items()], max_cell_chars=160) else table)

    def add_matrix_table(headers: list[str], rows: list[list[Any]], *, width: float = text_width, compact: bool = False) -> None:
        story.extend(
            _build_pdf_matrix_flowables(
                headers,
                rows,
                available_width=width,
                paragraph_style=small_style,
                header_style=table_header_style,
                note_style=note_style,
                colors=colors,
                compact=compact,
            )
        )

    def add_figure(png_bytes: bytes, *, label: str, caption: str, max_height_ratio: float = 0.36) -> None:
        try:
            img_reader = ImageReader(io.BytesIO(png_bytes))
            width_px, height_px = img_reader.getSize()
            if not width_px or not height_px:
                return
            scale = min(text_width * 0.94 / float(width_px), text_height * max_height_ratio / float(height_px))
            image = Image(io.BytesIO(png_bytes), width=float(width_px) * scale, height=float(height_px) * scale)
        except Exception:
            return
        label_markup = f"<b>{_pdf_escape(label)}.</b> " if label else ""
        story.append(KeepTogether([Spacer(1, 4), image, Paragraph(label_markup + _pdf_markup(caption), caption_style)]))

    used_figures: set[str] = set()

    def append_record_discussion(record: dict) -> None:
        add_heading(_paper_record_heading(record, datasets), level=2)

        primary_key = _record_primary_figure_key(record)
        matched_figures = select_record_figures(record, figures, used_figures)
        if not matched_figures and primary_key and figures is not None and primary_key not in figures:
            add_paragraph(
                f"Report figure unavailable: expected image for '{primary_key}' was not found in the export figure bundle."
            )
        for index, (caption, png_bytes) in enumerate(matched_figures, start=1):
            add_figure(png_bytes, label=f"Figure {index}", caption=caption)

        # Numbers first: the reader sees what was measured before how it is interpreted.
        mini_table = _record_main_mini_table(record)
        if mini_table:
            headers, rows = mini_table
            add_heading("Key Results", level=3)
            add_matrix_table(headers, rows, width=text_width * 0.62, compact=True)
            story.append(Spacer(1, 4))
        consensus_note = _xrd_candidate_consensus_note(record)
        if consensus_note:
            add_paragraph(consensus_note)
        peak_assignment = _xrd_peak_assignment_matrix(record)
        if peak_assignment:
            title, headers, rows = peak_assignment
            add_heading(title, level=3)
            add_matrix_table(headers, rows, compact=True)
            story.append(Spacer(1, 4))

        for title, payload in _pdf_render_sections(record):
            add_heading(title, level=3)
            for key, value in payload.items():
                add_bullet(value, label=str(key) if title in _PDF_KEYED_BULLET_SECTIONS else None)
            story.append(Spacer(1, 2))

    # Title block
    story.append(Paragraph(_pdf_markup(report_title), title_style))
    if branding:
        header_bits = [branding.get('company_name'), branding.get('lab_name'), branding.get('analyst_name')]
        meta_line = ' | '.join(bit for bit in header_bits if bit)
        if meta_line:
            story.append(Paragraph(_pdf_markup(meta_line), ParagraphStyle('TitleByline', parent=meta_style, fontName=faces.regular, fontSize=11, leading=14)))
    story.append(Paragraph(_pdf_markup(_report_date_text(branding)), meta_style))
    if license_state and license_state.get('status'):
        story.append(Paragraph(_pdf_markup(f"License: {license_state['status']}"), meta_style))
    if branding and branding.get('logo_bytes'):
        try:
            logo = Image(io.BytesIO(branding['logo_bytes']))
            logo._restrictSize(text_width * 0.25, text_height * 0.12)
            story.append(Spacer(1, 6))
            story.append(logo)
        except Exception:
            pass
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width='100%', thickness=0.9, color=heading_ink, spaceBefore=2, spaceAfter=6))

    add_heading('Abstract', level=1)
    add_paragraph(abstract_text)
    for bullet in abstract_bullets or []:
        label, separator, finding = bullet.partition("): ")
        if separator:
            add_bullet(finding, label=f"{label})")
        else:
            add_bullet(bullet)
    story.append(Spacer(1, 4))

    add_heading('Experimental', level=1)
    if not datasets:
        add_paragraph('No dataset metadata were available for experimental reporting.')
    else:
        for dataset_key, dataset in datasets.items():
            add_heading(_capitalize_first(_paper_display_label(dataset_key, datasets)), level=2)
            add_paragraph(_build_experimental_prose_block(dataset_key, dataset, datasets, all_records))

    methods = build_methods_text(all_records) if include_methods else None
    if methods and not methods.empty:
        add_heading('Methods', level=1)
        for paragraph in methods.paragraphs:
            add_paragraph(paragraph)
        if methods.references:
            add_heading('Methods References', level=2)
            for entry in methods.references:
                add_bullet(entry)

    add_heading('Results and Discussion', level=1)
    if comparison_payload:
        add_heading(f"{comparison_payload.get('overview', {}).get('Analysis Type', 'Cross-Dataset')} Comparison", level=2)
        if comparison_payload.get('overview'):
            compared = comparison_payload.get('overview', {}).get('Compared Datasets') or 'selected datasets'
            figure_ref = comparison_payload.get('overview', {}).get('Saved Figure') or 'Not recorded'
            add_paragraph(f"Comparison context includes {compared}. Saved comparison figure reference: {figure_ref}.")
        comparison_figures = select_comparison_figures(
            figures,
            used_figures,
            comparison_workspace=comparison_workspace,
        )
        for index, (caption, png_bytes) in enumerate(comparison_figures, start=1):
            add_figure(png_bytes, label=f"Comparison Figure {index}", caption=caption, max_height_ratio=0.35)
        if comparison_payload.get('metric_rows'):
            add_matrix_table(comparison_payload['metric_headers'], comparison_payload['metric_rows'], compact=True)
            story.append(Spacer(1, 4))
        if comparison_payload.get('excluded_note'):
            add_paragraph(comparison_payload['excluded_note'])
        if comparison_payload.get('interpretation'):
            add_paragraph(comparison_payload['interpretation'])

    export_warn = [str(item) for item in (figure_export_warnings or []) if str(item).strip()]
    if export_warn:
        add_heading('Figure Export Notes', level=2)
        add_paragraph('Figure embedding issues were detected; narrative text may still be complete without plots.')
        for line in export_warn:
            add_bullet(line)

    if stable_results:
        for record in stable_results:
            append_record_discussion(record)
    else:
        add_paragraph('No stable analysis results were available.')

    if experimental_results:
        add_heading('Exploratory Analyses (Experimental)', level=2)
        add_paragraph('These analyses remain exploratory and should be interpreted with additional caution.')
        for record in experimental_results:
            append_record_discussion(record)

    if figures:
        remaining = [
            (caption, png_bytes)
            for caption, png_bytes in figures.items()
            if caption not in used_figures and not _is_comparison_figure_caption(str(caption))
        ]
        if remaining:
            add_heading('Additional Figures', level=2)
        for index, (caption, png_bytes) in enumerate(remaining, start=1):
            add_figure(png_bytes, label=f"Additional Figure {index}", caption=caption, max_height_ratio=0.35)

    add_heading('Conclusion', level=1)
    add_paragraph(final_conclusion)

    if issues:
        add_heading('Data and Record Notes', level=2)
        for issue in issues:
            add_bullet(issue, style=ParagraphStyle('PaperSmallBullet', parent=bullet_style, fontSize=9, leading=11.5))

    dataset_sections = []
    for dataset_key, dataset in datasets.items():
        payload = _appendix_dataset_metadata(getattr(dataset, 'metadata', {}) or {})
        if payload:
            dataset_sections.append((dataset_key, payload))

    record_sections = []
    for record in all_records:
        sections = _record_appendix_sections(
            record, already_reported_metadata=[payload for _key, payload in dataset_sections]
        )
        matrix_sections = _record_appendix_matrix_sections(record)
        dossiers = _xrd_reference_dossiers(record)
        full_rows = _appendix_full_rows(record)
        if sections or matrix_sections or dossiers or full_rows:
            record_sections.append((record, sections, matrix_sections, dossiers, full_rows))

    comparison_has_content = bool(comparison_payload and (comparison_payload.get('appendix_overview') or comparison_payload.get('appendix_batch_rows')))
    if dataset_sections or record_sections or comparison_has_content:
        story.append(PageBreak())
        add_heading('Supplementary Technical Record (Appendix A)', level=1)

        if dataset_sections:
            add_heading('Dataset Import and Metadata Technical Details', level=2)
            for dataset_key, payload in dataset_sections:
                add_heading(_dataset_label(dataset_key, datasets), level=3)
                add_kv_table(payload, compact=True)
                story.append(Spacer(1, 4))

        if comparison_has_content:
            add_heading('Comparison Workspace Technical Context', level=2)
            if comparison_payload.get('appendix_overview'):
                add_kv_table(comparison_payload['appendix_overview'], compact=True)
                story.append(Spacer(1, 4))
            batch_rows = comparison_payload.get('appendix_batch_rows') or []
            if batch_rows:
                batch_totals = summarize_batch_outcomes(batch_rows)
                add_kv_table(
                    {
                        'Batch Total': batch_totals['total'],
                        'Saved': batch_totals['saved'],
                        'Blocked': batch_totals['blocked'],
                        'Failed': batch_totals['failed'],
                    },
                    compact=True,
                )
                story.append(Spacer(1, 4))
                add_heading('Batch Summary', level=3)
                add_matrix_table(
                    ['Run', 'Sample', 'Template', 'Execution', 'Validation', 'Calibration', 'Reference', 'Result ID', 'Error ID', 'Reason'],
                    [
                        [
                            _format_value(row.get('dataset_key')),
                            _format_value(row.get('sample_name')),
                            _format_value(row.get('workflow_template')),
                            _format_value(row.get('execution_status')),
                            _format_value(row.get('validation_status')),
                            _format_value(row.get('calibration_state')),
                            _format_value(row.get('reference_state')),
                            _format_value(row.get('result_id')),
                            _format_value(row.get('error_id')),
                            _format_value(row.get('failure_reason')),
                        ]
                        for row in batch_rows
                    ],
                    compact=True,
                )
                story.append(Spacer(1, 4))

        for record, sections, matrix_sections, dossiers, full_rows in record_sections:
            add_heading(_record_title(record), level=2)
            if len(sections) > 1:
                add_paragraph(_APPENDIX_REPEAT_NOTE, note_style)
            for title, payload in sections:
                add_heading(title, level=3)
                add_kv_table(payload, compact=True)
                story.append(Spacer(1, 4))
            for title, headers, rows in matrix_sections:
                add_heading(title, level=3)
                add_matrix_table(headers, rows, compact=True)
                story.append(Spacer(1, 4))
            for dossier in dossiers:
                _render_xrd_reference_dossier_pdf(
                    story,
                    dossier,
                    figures=figures,
                    add_heading=add_heading,
                    add_kv_table=add_kv_table,
                    add_matrix_table=add_matrix_table,
                    add_paragraph=add_paragraph,
                    add_figure=add_figure,
                    note_style=small_style,
                    spacer_factory=Spacer,
                )
            if full_rows:
                headers, rows = full_rows
                table_title = (
                    'Curated Candidate Table'
                    if str(record.get('analysis_type') or '').upper() == 'XRD'
                    else 'Full Raw Data Table'
                )
                add_heading(table_title, level=3)
                add_matrix_table(headers, rows, compact=True)
                story.append(Spacer(1, 4))

    doc.build(story, canvasmaker=_ReportCanvas)
    pdf_bytes = buffer.getvalue()

    if isinstance(file_path_or_buffer, str):
        with open(file_path_or_buffer, 'wb') as fh:
            fh.write(pdf_bytes)
    elif isinstance(file_path_or_buffer, io.BytesIO):
        file_path_or_buffer.write(pdf_bytes)
        file_path_or_buffer.seek(0)

    return pdf_bytes
