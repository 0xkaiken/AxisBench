"""Chemical formulas as real subscripts and superscripts in the page's own text font.

Unicode subscript digits (₂, ₈) and superscripts (³⁺) are small, uneven glyphs in
most fonts and nearly unreadable in a monospace one. Formulas are instead
rendered as ``<sub>``/``<sup>`` elements, the same typography LaTeX would give,
without loading a math renderer or changing font.
"""

from __future__ import annotations

import html as html_lib
import re
from typing import Any

from dash import html

from core.xrd_display import format_scientific_formula_text

_MARKUP_RE = re.compile(r"<(sub|sup|i)>(.*?)</\1>", re.IGNORECASE)
_TAGS = {"sub": html.Sub, "sup": html.Sup, "i": html.I}


_ESCAPED_ITALIC_RE = re.compile(r"&lt;(/?)i&gt;", re.IGNORECASE)


def formula_html(value: Any) -> str:
    """The formula as safe HTML for a markdown table cell; "" when there is none.

    The catalog text is escaped first, so only the ``<sub>``/``<sup>`` this
    module adds and RRUFF's own ``<i>`` survive as markup.
    """
    if value in (None, ""):
        return ""
    escaped = _ESCAPED_ITALIC_RE.sub(r"<\1i>", html_lib.escape(str(value), quote=True))
    return format_scientific_formula_text(escaped, target="html") or ""


def _children(markup: str) -> list[Any]:
    children: list[Any] = []
    position = 0
    for match in _MARKUP_RE.finditer(markup):
        if match.start() > position:
            children.append(markup[position : match.start()])
        children.append(_TAGS[match.group(1).lower()](match.group(2)))
        position = match.end()
    if position < len(markup):
        children.append(markup[position:])
    return children


def formula_component(value: Any, *, class_name: str = "") -> Any:
    """``value`` as a formula span; plain text that carries no counts or charges stays as it is."""
    # Dash escapes text children itself, so the unescaped markup is safe here.
    markup = format_scientific_formula_text(value, target="html") or ""
    return html.Span(_children(markup), className=f"chem-formula {class_name}".strip())
