"""Spreadsheet export hardening against formula injection.

Excel reads a cell whose text begins with ``=``, ``+``, ``-`` or ``@`` as a
formula, and openpyxl stores any ``=``-prefixed string as a formula cell by
default. Sample names, dataset keys, peak labels and branding fields all come
from the user, so an exported report can carry a formula that runs on the
machine that opens it.

The two formats need different treatment:

* **XLSX** keeps a cell type. Rewriting formula-typed cells as strings leaves
  the text the reader sees unchanged, so nothing has to be escaped.
* **CSV** has no cell types. A leading apostrophe is prepended instead, the
  conventional ``defusedcsv`` behaviour: spreadsheet software reads the value
  as text.

Only strings are touched; numbers keep their native type.
"""

from __future__ import annotations

from typing import Any, Iterable, Iterator, Mapping

# '=' and '@' always open a formula. '+' and '-' only do so when what follows
# is not a plain number, which keeps ordinary negative values readable.
_ALWAYS_DANGEROUS = ("=", "@", "\t", "\r")
_SIGNED = ("+", "-")

_TEXT_PREFIX = "'"


def _is_number(text: str) -> bool:
    try:
        float(text)
    except (TypeError, ValueError):
        return False
    return True


def looks_like_formula(value: Any) -> bool:
    """True when spreadsheet software could read ``value`` as a formula."""
    if not isinstance(value, str) or not value:
        return False
    head = value[0]
    if head in _ALWAYS_DANGEROUS:
        return True
    if head in _SIGNED:
        return not _is_number(value)
    return False


def neutralize_csv_value(value: Any) -> Any:
    """Return ``value`` with a text prefix when it could run as a formula."""
    if looks_like_formula(value):
        return _TEXT_PREFIX + value
    return value


def neutralize_csv_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Copy of ``row`` with every dangerous string value prefixed."""
    return {key: neutralize_csv_value(value) for key, value in row.items()}


def neutralize_csv_rows(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """``rows`` ready for :class:`csv.DictWriter`."""
    return [neutralize_csv_row(row) for row in rows]


_SHEET_TITLE_FORBIDDEN = set('[]:*?/\\')


def safe_sheet_name(name: Any, *, fallback: str = "Sheet", max_length: int = 31) -> str:
    """A worksheet title Excel accepts, derived from arbitrary user text.

    Excel rejects ``[]:*?/\\`` in a title, caps it at 31 characters and does
    not allow a leading or trailing apostrophe. Dataset keys end up in sheet
    names, so a filename like ``sample:1.csv`` must not abort the export.
    """
    cleaned = "".join(
        "_" if character in _SHEET_TITLE_FORBIDDEN or ord(character) < 32 else character
        for character in str(name or "")
    )
    cleaned = cleaned.strip().strip("'").strip()
    return (cleaned or fallback)[:max_length]


def _iter_cells(worksheet) -> Iterator[Any]:
    """Yield the cells that actually exist on ``worksheet``.

    ``iter_rows`` materialises empty cells across the full rectangular range,
    which is wasteful on long peak tables. openpyxl keeps every populated cell
    in ``_cells``; fall back to the public iterator if that ever changes.
    """
    cells = getattr(worksheet, "_cells", None)
    if cells is not None:
        yield from cells.values()
        return
    for row in worksheet.iter_rows():  # pragma: no cover - defensive fallback
        yield from row


def force_text_cells(worksheet) -> int:
    """Rewrite formula-typed cells on ``worksheet`` as text; returns the count."""
    changed = 0
    for cell in _iter_cells(worksheet):
        if cell.data_type == "f":
            cell.data_type = "s"
            changed += 1
    return changed


def force_text_cells_in_workbook(workbook) -> int:
    """Apply :func:`force_text_cells` to every sheet; returns the total count."""
    return sum(force_text_cells(sheet) for sheet in workbook.worksheets)
