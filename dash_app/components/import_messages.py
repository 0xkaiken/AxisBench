"""Readable, localized versions of import and dataset validation messages.

``core`` records warnings as fixed English sentences for provenance and reports.
On screen a first-time user should read what the message means for them, in
their language. Known messages map to plain copy; messages that ask for no
action before an analysis has run are dropped; anything else passes through
unchanged so no real warning is ever hidden.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from utils.i18n import normalize_ui_locale, translate_ui

_IMPORT_REVIEW_PREFIX = "Import review: "

# Facts about the run context, not problems with the file: before the first
# analysis they are always true, so showing them only reads as an error.
_DROP_PATTERNS = (
    re.compile(r"processing context is required", re.IGNORECASE),
    re.compile(r"^Import heuristics were partially inferred", re.IGNORECASE),
    re.compile(r"workflow template id is required", re.IGNORECASE),
    # The user just picked the columns in the wizard; echoing that back is noise.
    re.compile(r"^Column mapping was supplied manually", re.IGNORECASE),
    # Vendor sniffing found no brand marker; nothing for the user to do.
    re.compile(r"vendor detection remained generic", re.IGNORECASE),
)

_WAVELENGTH_MISSING = re.compile(
    r"wavelength (?:metadata was not found|was not provided|is not recorded)", re.IGNORECASE
)

_USER_FILLABLE_FIELDS = ("sample_name",)

_FIELD_LIST = re.compile(r"^Recommended metadata missing: (?P<fields>.+?)\.?$")
_SIGNAL_UNSURE = re.compile(
    r"signal column (?:'(?P<a>[^']*)' had low pattern match score|was inferred by numeric fallback as '(?P<b>[^']*)')",
    re.IGNORECASE,
)


def _field_label(loc: str, field: str) -> str:
    key = f"import_msg.field.{field}"
    label = translate_ui(loc, key)
    return field.replace("_", " ") if label == key else label


def friendly_message(message: str, locale: str | None = None) -> str | None:
    """Return the on-screen text for one warning, or ``None`` to hide it."""
    loc = normalize_ui_locale(locale)
    text = str(message or "").strip()
    if not text:
        return None
    if text.startswith(_IMPORT_REVIEW_PREFIX):
        text = text[len(_IMPORT_REVIEW_PREFIX):].strip()
    if any(pattern.search(text) for pattern in _DROP_PATTERNS):
        return None
    if _WAVELENGTH_MISSING.search(text):
        return translate_ui(loc, "import_msg.wavelength_missing")
    if text.startswith("Sample mass is not recorded"):
        return translate_ui(loc, "import_msg.mass_missing")
    if text.startswith("Heating rate is not recorded"):
        return translate_ui(loc, "import_msg.rate_missing")
    if text.startswith("Import heuristics require review"):
        return translate_ui(loc, "import_msg.review_required")
    match = _FIELD_LIST.match(text)
    if match:
        fields = [item.strip() for item in match.group("fields").split(",") if item.strip()]
        # Only fields the import form lets the user fill are worth a note;
        # mass and heating rate already have their own, more specific line.
        fields = [item for item in fields if item in _USER_FILLABLE_FIELDS]
        if not fields:
            return None
        labels = ", ".join(_field_label(loc, item) for item in fields)
        return translate_ui(loc, "import_msg.metadata_missing", fields=labels)
    match = _SIGNAL_UNSURE.search(text)
    if match:
        return translate_ui(loc, "import_msg.signal_column_unsure", column=match.group("a") or match.group("b") or "")
    return text


def dataset_status_label(status: str | None, locale: str | None = None) -> str:
    """Plain wording for a dataset's validation status.

    "warn" only carries notes (e.g. an optional field left blank) and the
    analysis runs, so it reads as ready; "fail" means a blocking issue.
    """
    loc = normalize_ui_locale(locale)
    token = str(status or "").lower()
    if token in {"pass", "warn"}:
        return translate_ui(loc, "dash.home.validation_status_ready")
    if token == "fail":
        return translate_ui(loc, "dash.home.validation_status_problem")
    return translate_ui(loc, "dash.home.validation_status_check")


def friendly_messages(messages: Iterable[object] | None, locale: str | None = None) -> list[str]:
    """Translate a list of warnings in order, dropping the hidden ones."""
    out: list[str] = []
    for item in messages or []:
        text = friendly_message(str(item), locale)
        if text:
            out.append(text)
    return out
