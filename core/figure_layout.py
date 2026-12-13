"""One layout pass for every analysis result figure.

Every modality page builds its own Plotly figure, and each used to place its
own labels (text-mode marker traces, peak annotations, ``add_vline`` captions)
with page-specific spacing rules. Those rules broke down in dense regions:
onset/endset captions printed on top of each other and point labels landed on
the curve they describe.

``harmonize_result_figure`` takes whatever the page produced and:

* applies one visual language (framed axes, minor ticks, fonts, grid, legend);
* collects every data label and places it with a collision search against the
  plotted curves, markers, the legend and the other labels. A label that cannot
  be placed without touching something is dropped rather than drawn on top of
  it (its marker stays, and the hover still carries the value);
* moves vertical-guide captions into a staggered band above the plot area, so
  they can never cover the data.

The same pass runs again before a figure is rendered to PNG. Annotations a user
moved or wrote in the plot studio are named ``ms-user*`` and are never touched.
``dash_app/assets/plot_studio.js`` ports the placement search to the browser,
where it re-runs with measured sizes whenever the plot is resized.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Iterable

import plotly.graph_objects as go

AUTO_LABEL = "ms-auto-label"
AUTO_GUIDE = "ms-auto-guide"
USER_PREFIX = "ms-user"

DEFAULT_VIEW_WIDTH = 1000
DEFAULT_VIEW_HEIGHT = 560

FONT_FAMILY = "'Host Grotesk', 'IBM Plex Sans', 'Helvetica Neue', Arial, sans-serif"
LABEL_FONT_SIZE = 11
GUIDE_FONT_SIZE = 11
# Host Grotesk's line box is about 1.3x its size; this gap keeps stacked guide rows clear.
GUIDE_ROW_GAP = 8
TITLE_FONT_SIZE = 16

STYLE = {
    "light": {
        "ink": "#1C1A1A",
        "muted": "#5F5C56",
        "axis": "#3F3D39",
        "grid": "#EDEBE6",
        "paper": "#FFFFFF",
        "plot": "#FFFFFF",
        "label_bg": "rgba(255,255,255,0.88)",
        "legend_bg": "rgba(255,255,255,0.92)",
        "legend_border": "#D9D6CF",
        "hover_bg": "#FFFFFF",
    },
    "dark": {
        "ink": "#EEEDEA",
        "muted": "#AAA69F",
        "axis": "#A29E97",
        "grid": "#2C2B28",
        "paper": "#1A1917",
        "plot": "#1A1917",
        "label_bg": "rgba(26,25,23,0.88)",
        "legend_bg": "rgba(26,25,23,0.92)",
        "legend_border": "#45423E",
        "hover_bg": "#22211E",
    },
}

# Margins around the plot area, in px. The top margin is computed.
_MARGIN_L = 76
_MARGIN_R = 28
_MARGIN_B = 60
_LEGEND_BELOW_EXTRA = 30

_CELL = 4  # occupancy grid resolution in px
_HARD = 3  # occupancy weight of a primary curve cell
_SOFT = 1  # occupancy weight of a faint curve / guide-line cell


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _seq(values: Any) -> list[Any]:
    """List view of a trace array attribute (tuple, list or numpy array; never truth-tested)."""
    if values is None:
        return []
    if isinstance(values, str):
        return [values]
    try:
        return list(values)
    except TypeError:
        return [values]


def _plain(fig_part: Any) -> Any:
    to_plotly_json = getattr(fig_part, "to_plotly_json", None)
    return to_plotly_json() if callable(to_plotly_json) else fig_part


def text_width(text: str, size: float) -> float:
    """Conservative pixel width of ``text`` in a proportional sans font."""
    width = 0.0
    for ch in str(text):
        if ch in "W@%" or (not ch.isascii() and unicodedata.east_asian_width(ch) in ("W", "F")):
            width += 1.0
        elif ch in "Mm":
            width += 0.90
        elif ch in " .,:;'|!il":
            width += 0.30
        elif ch in "°()[]-":
            width += 0.40
        elif ch.isupper() or ch == "w":
            width += 0.70
        elif ch.isdigit():
            width += 0.66  # Host Grotesk figures are wide
        else:
            width += 0.58
    return width * size + 4.0


def _strip_markup(text: str) -> str:
    out: list[str] = []
    depth = 0
    for ch in str(text or ""):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _hex_to_rgb(color: str) -> tuple[int, int, int] | None:
    value = str(color or "").strip()
    if value.startswith("#") and len(value) in (4, 7):
        if len(value) == 4:
            value = "#" + "".join(c * 2 for c in value[1:])
        try:
            return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)
        except ValueError:
            return None
    if value.startswith("rgb"):
        inner = value[value.find("(") + 1 : value.find(")")]
        parts = [p.strip() for p in inner.split(",")]
        try:
            return int(float(parts[0])), int(float(parts[1])), int(float(parts[2]))
        except (IndexError, ValueError):
            return None
    return None


def readable_color(color: Any, theme: str) -> str:
    """Shift a series color so text drawn in it keeps contrast on the plot background."""
    rgb = _hex_to_rgb(color) if isinstance(color, str) else None
    if rgb is None:
        return STYLE[theme]["ink"]
    r, g, b = rgb
    luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    if theme == "light" and luminance > 0.55:
        factor = 0.55 / luminance
        r, g, b = (int(c * factor) for c in (r, g, b))
    elif theme == "dark" and luminance < 0.45:
        mix = 0.45
        r, g, b = (int(c + (255 - c) * mix) for c in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


# Series colors below this contrast against the plot background are shifted
# (hue kept) until they reach it. Pages pick their palettes for a white plot,
# so dark ink such as ``#0F172A`` disappears on the dark theme: there the bar is
# the WCAG text level. On light only near-invisible ink (a dark-theme color on
# white) is corrected, so deliberately faint reference lines stay faint.
MIN_SERIES_CONTRAST = {"dark": 4.5, "light": 2.0}


def _parse_color(color: Any) -> tuple[int, int, int, float | None] | None:
    """``(r, g, b, alpha)`` for hex / rgb() / rgba() strings; alpha is None when absent."""
    if not isinstance(color, str):
        return None
    value = color.strip().lower()
    named = {"black": (0, 0, 0), "white": (255, 255, 255)}
    if value in named:
        return (*named[value], None)
    if value.startswith("rgba"):
        inner = value[value.find("(") + 1 : value.find(")")]
        parts = [p.strip() for p in inner.split(",")]
        try:
            return int(float(parts[0])), int(float(parts[1])), int(float(parts[2])), float(parts[3])
        except (IndexError, ValueError):
            return None
    rgb = _hex_to_rgb(value)
    return (*rgb, None) if rgb else None


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = _relative_luminance(a), _relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def series_color_for_theme(color: Any, theme: str) -> Any:
    """Return ``color`` shifted to reach ``MIN_SERIES_CONTRAST`` on the theme's plot background.

    Hue and saturation are kept, only lightness moves (up on dark, down on
    light), and alpha is preserved. Colors that already contrast enough, and
    values that are not a single color (arrays, colorscales), come back as is.
    """
    import colorsys

    parsed = _parse_color(color)
    bg = _hex_to_rgb(STYLE[theme]["plot"])
    if parsed is None or bg is None:
        return color
    r, g, b, alpha = parsed
    target = MIN_SERIES_CONTRAST[theme]
    if contrast_ratio((r, g, b), bg) >= target:
        return color
    h, lightness, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    step = 0.03 if theme == "dark" else -0.03
    rgb = (r, g, b)
    for _ in range(40):
        lightness = min(1.0, max(0.0, lightness + step))
        rgb = tuple(int(round(c * 255)) for c in colorsys.hls_to_rgb(h, lightness, sat))
        if contrast_ratio(rgb, bg) >= target or lightness in (0.0, 1.0):
            break
    if alpha is None:
        return "#{:02X}{:02X}{:02X}".format(*rgb)
    return f"rgba({rgb[0]},{rgb[1]},{rgb[2]},{alpha:g})"


# Trace attributes holding a single series color, as dotted paths.
TRACE_COLOR_PATHS = ("line.color", "marker.color", "textfont.color")


def _get_path(obj: Any, path: str) -> Any:
    for part in path.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


def _set_path(obj: Any, path: str, value: Any) -> None:
    parts = path.split(".")
    for part in parts[:-1]:
        obj = getattr(obj, part)
    setattr(obj, parts[-1], value)


def ensure_series_contrast(fig: go.Figure, theme: str) -> None:
    """Shift every single-color trace attribute that would vanish on the theme's background."""
    for trace in fig.data:
        for path in TRACE_COLOR_PATHS:
            try:
                current = _get_path(trace, path)
            except (AttributeError, ValueError):
                continue
            if not isinstance(current, str):
                continue
            shifted = series_color_for_theme(current, theme)
            if shifted != current:
                _set_path(trace, path, shifted)


def infer_theme(fig: go.Figure) -> str:
    rgb = _hex_to_rgb(str(getattr(fig.layout, "paper_bgcolor", "") or ""))
    if rgb and sum(rgb) / 3 < 100:
        return "dark"
    template = getattr(fig.layout, "template", None)
    tpl_bg = getattr(getattr(template, "layout", None), "paper_bgcolor", None) if template is not None else None
    rgb = _hex_to_rgb(str(tpl_bg or ""))
    if rgb and sum(rgb) / 3 < 100:
        return "dark"
    return "light"


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------


class _Axis:
    def __init__(self, lo: float, hi: float, px0: float, span: float, *, log: bool, flip: bool) -> None:
        # ``lo``/``hi`` are range endpoints in axis units (log10 for log axes),
        # in the order Plotly draws them left→right / bottom→top.
        self.lo = lo
        self.hi = hi
        self.px0 = px0
        self.span = span
        self.log = log
        self.flip = flip  # screen y grows downwards

    def to_px(self, value: float) -> float | None:
        v = value
        if self.log:
            if value <= 0:
                return None
            v = math.log10(value)
        if self.hi == self.lo:
            return None
        frac = (v - self.lo) / (self.hi - self.lo)
        return self.px0 + (1.0 - frac if self.flip else frac) * self.span


class _Grid:
    def __init__(self, width: int, height: int) -> None:
        self.cols = max(1, int(math.ceil(width / _CELL)))
        self.rows = max(1, int(math.ceil(height / _CELL)))
        self.cells = bytearray(self.cols * self.rows)

    def mark(self, x: float, y: float, weight: int) -> None:
        c = int(x // _CELL)
        r = int(y // _CELL)
        if 0 <= c < self.cols and 0 <= r < self.rows:
            i = r * self.cols + c
            if self.cells[i] < weight:
                self.cells[i] = weight

    def segment(self, x0: float, y0: float, x1: float, y1: float, weight: int) -> None:
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) / (_CELL * 0.7)) + 1
        steps = min(steps, 4000)
        for k in range(steps + 1):
            t = k / steps
            self.mark(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, weight)

    def cost(self, box: tuple[float, float, float, float]) -> tuple[int, int]:
        """Return (hard_cells, soft_cells) touched by ``box`` (x0, y0, x1, y1)."""
        c0 = max(0, int(box[0] // _CELL))
        c1 = min(self.cols - 1, int(box[2] // _CELL))
        r0 = max(0, int(box[1] // _CELL))
        r1 = min(self.rows - 1, int(box[3] // _CELL))
        hard = soft = 0
        for r in range(r0, r1 + 1):
            row = self.cells[r * self.cols + c0 : r * self.cols + c1 + 1]
            for v in row:
                if v >= _HARD:
                    hard += 1
                elif v:
                    soft += 1
        return hard, soft


def _overlaps(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float = 0.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _inside(box: tuple[float, float, float, float], area: tuple[float, float, float, float]) -> bool:
    return box[0] >= area[0] and box[1] >= area[1] and box[2] <= area[2] and box[3] <= area[3]


# ---------------------------------------------------------------------------
# extraction
# ---------------------------------------------------------------------------


def _uses_main_axes(trace: Any) -> bool:
    return str(getattr(trace, "xaxis", None) or "x") == "x" and str(getattr(trace, "yaxis", None) or "y") == "y"


def _trace_visible(trace: Any) -> bool:
    visible = getattr(trace, "visible", None)
    return visible is None or visible is True


def _series_color(trace: Any) -> Any:
    textfont = getattr(trace, "textfont", None)
    color = getattr(textfont, "color", None) if textfont is not None else None
    if isinstance(color, str):
        return color
    marker = getattr(trace, "marker", None)
    color = getattr(marker, "color", None) if marker is not None else None
    if isinstance(color, str):
        return color
    line = getattr(trace, "line", None)
    color = getattr(line, "color", None) if line is not None else None
    return color if isinstance(color, str) else None


def _collect_text_traces(fig: go.Figure) -> list[dict[str, Any]]:
    """Turn ``markers+text`` traces into label records; the trace keeps its markers."""
    labels: list[dict[str, Any]] = []
    for trace in fig.data:
        mode = str(getattr(trace, "mode", "") or "")
        if "text" not in mode or not _uses_main_axes(trace):
            continue
        xs = _seq(getattr(trace, "x", None))
        ys = _seq(getattr(trace, "y", None))
        texts = getattr(trace, "text", None)
        if isinstance(texts, str):
            texts = [texts] * len(xs)
        texts = _seq(texts)
        color = _series_color(trace)
        size = getattr(getattr(trace, "textfont", None), "size", None)
        remaining = [part for part in mode.split("+") if part and part != "text"]
        if remaining:
            trace.mode = "+".join(remaining)
        else:
            # A text-only trace existed just to draw labels: nothing is left to draw.
            trace.mode = "none"
            trace.hoverinfo = "skip"
            trace.showlegend = False
        if not _trace_visible(trace):
            continue
        for x, y, text in zip(xs, ys, texts):
            clean = str(text or "").strip()
            if clean and _finite(x) is not None and _finite(y) is not None:
                labels.append({"x": float(x), "y": float(y), "text": clean, "color": color, "size": size})
    return labels


def _collect_annotations(fig: go.Figure) -> tuple[list[dict], list[dict], list[Any]]:
    """Split layout annotations into point labels, guide captions and untouched items."""
    points: list[dict[str, Any]] = []
    guides: list[dict[str, Any]] = []
    keep: list[Any] = []
    for ann in list(fig.layout.annotations or []):
        name = str(getattr(ann, "name", "") or "")
        if name.startswith(USER_PREFIX):
            keep.append(ann)
            continue
        xref = str(getattr(ann, "xref", None) or "x")
        yref = str(getattr(ann, "yref", None) or "y")
        text = str(getattr(ann, "text", "") or "").strip()
        font = getattr(ann, "font", None)
        color = getattr(font, "color", None) if font is not None else None
        if name == AUTO_GUIDE or (xref == "x" and yref in ("paper", "y domain") and name != AUTO_LABEL):
            x = _finite(getattr(ann, "x", None))
            if x is not None and text:
                guides.append({"x": x, "text": text, "color": color})
            continue
        if name == AUTO_LABEL or (xref == "x" and yref == "y"):
            x = _finite(getattr(ann, "x", None))
            y = _finite(getattr(ann, "y", None))
            if x is not None and y is not None and text:
                points.append({"x": x, "y": y, "text": text, "color": color, "size": getattr(font, "size", None)})
            continue
        keep.append(ann)
    return points, guides, keep


def _guide_shape_color(fig: go.Figure, x: float) -> Any:
    for shape in fig.layout.shapes or []:
        if str(getattr(shape, "type", "") or "") != "line":
            continue
        x0 = _finite(getattr(shape, "x0", None))
        x1 = _finite(getattr(shape, "x1", None))
        if x0 is not None and x1 is not None and abs(x0 - x) < 1e-9 and abs(x1 - x) < 1e-9:
            return getattr(getattr(shape, "line", None), "color", None)
    return None


# ---------------------------------------------------------------------------
# ranges
# ---------------------------------------------------------------------------


def _axis_type(axis: Any) -> str:
    return str(getattr(axis, "type", None) or "linear")


def _explicit_range(axis: Any) -> list[float] | None:
    rng = getattr(axis, "range", None)
    if rng is None or len(rng) != 2:
        return None
    lo, hi = _finite(rng[0]), _finite(rng[1])
    if lo is None or hi is None or lo == hi:
        return None
    return [lo, hi]


def _data_extent(fig: go.Figure, attr: str, *, log: bool) -> tuple[float, float] | None:
    lo = math.inf
    hi = -math.inf
    for trace in fig.data:
        if not _trace_visible(trace) or not _uses_main_axes(trace):
            continue
        for value in _seq(getattr(trace, attr, None)):
            v = _finite(value)
            if v is None or (log and v <= 0):
                continue
            v = math.log10(v) if log else v
            lo = min(lo, v)
            hi = max(hi, v)
    if not math.isfinite(lo) or not math.isfinite(hi):
        return None
    if lo == hi:
        pad = abs(lo) * 0.05 or 1.0
        return lo - pad, hi + pad
    return lo, hi


def _resolve_ranges(fig: go.Figure, *, label_headroom: bool) -> tuple[list[float], list[float], bool, bool] | None:
    """Pin both main axes to explicit ranges (Plotly draws exactly what we laid out)."""
    xaxis = fig.layout.xaxis
    yaxis = fig.layout.yaxis
    x_log = _axis_type(xaxis) == "log"
    y_log = _axis_type(yaxis) == "log"

    x_rng = _explicit_range(xaxis)
    if x_rng is None:
        extent = _data_extent(fig, "x", log=x_log)
        if extent is None:
            return None
        x_rng = [extent[0], extent[1]]
        if str(getattr(xaxis, "autorange", None)) == "reversed":
            x_rng = [extent[1], extent[0]]
        fig.update_xaxes(range=x_rng, autorange=False)

    y_rng = _explicit_range(yaxis)
    if y_rng is None:
        extent = _data_extent(fig, "y", log=y_log)
        if extent is None:
            return None
        span = extent[1] - extent[0]
        top_pad = 0.14 if label_headroom else 0.06
        y_rng = [extent[0] - span * 0.06, extent[1] + span * top_pad]
        if str(getattr(yaxis, "autorange", None)) == "reversed":
            y_rng = [y_rng[1], y_rng[0]]
        fig.update_yaxes(range=y_rng, autorange=False)
    return x_rng, y_rng, x_log, y_log


# ---------------------------------------------------------------------------
# placement
# ---------------------------------------------------------------------------


def _label_candidates(w: float, h: float) -> list[tuple[float, float]]:
    """Offsets of the label centre from its anchor, nearest first (screen px, y down)."""
    gap = 8.0
    hw, hh = w / 2.0, h / 2.0
    out: list[tuple[float, float]] = [
        (0.0, -(hh + gap)),
        (0.0, hh + gap),
        (hw + gap, -(hh + 2)),
        (-(hw + gap), -(hh + 2)),
        (hw + gap, hh + 2),
        (-(hw + gap), hh + 2),
    ]
    for lift in (18.0, 32.0, 48.0, 66.0):
        out.append((0.0, -(hh + gap + lift)))
        out.append((hw + gap + lift * 0.5, -(hh + gap + lift * 0.6)))
        out.append((-(hw + gap + lift * 0.5), -(hh + gap + lift * 0.6)))
        out.append((0.0, hh + gap + lift))
    return out


def _build_occupancy(
    fig: go.Figure,
    grid: _Grid,
    xa: _Axis,
    ya: _Axis,
    area: tuple[float, float, float, float],
) -> None:
    for trace in fig.data:
        if not _trace_visible(trace) or not _uses_main_axes(trace):
            continue
        mode = str(getattr(trace, "mode", "") or "lines")
        xs = _seq(getattr(trace, "x", None))
        ys = _seq(getattr(trace, "y", None))
        if not xs or len(xs) != len(ys):
            continue
        opacity = _finite(getattr(trace, "opacity", None))
        faint = opacity is not None and opacity < 0.5
        line = getattr(trace, "line", None)
        dash = str(getattr(line, "dash", "") or "") if line is not None else ""
        weight = _SOFT if faint or dash in ("dot", "dash") else _HARD
        stride = max(1, len(xs) // 3000)
        prev: tuple[float, float] | None = None
        for i in range(0, len(xs), stride):
            xv, yv = _finite(xs[i]), _finite(ys[i])
            if xv is None or yv is None:
                prev = None
                continue
            px, py = xa.to_px(xv), ya.to_px(yv)
            if px is None or py is None:
                prev = None
                continue
            if "lines" in mode and prev is not None:
                grid.segment(prev[0], prev[1], px, py, weight)
            if "markers" in mode:
                for dx in (-_CELL, 0, _CELL):
                    for dy in (-_CELL, 0, _CELL):
                        grid.mark(px + dx, py + dy, _HARD)
            prev = (px, py)
    # Vertical guide lines are soft obstacles: a label may sit near them but prefers not to.
    for shape in fig.layout.shapes or []:
        if str(getattr(shape, "type", "") or "") != "line":
            continue
        x0 = _finite(getattr(shape, "x0", None))
        x1 = _finite(getattr(shape, "x1", None))
        if x0 is None or x1 is None or x0 != x1 or str(getattr(shape, "xref", "x")) != "x":
            continue
        px = xa.to_px(x0)
        if px is not None:
            grid.segment(px, area[1], px, area[3], _SOFT)


def _legend_entries(fig: go.Figure) -> list[str]:
    names: list[str] = []
    for trace in fig.data:
        if getattr(trace, "showlegend", None) is False:
            continue
        name = str(getattr(trace, "name", "") or "").strip()
        if name and getattr(trace, "visible", None) is not False:
            names.append(_strip_markup(name))
    return names


def _place_legend(
    fig: go.Figure,
    grid: _Grid,
    area: tuple[float, float, float, float],
    theme: str,
) -> tuple[tuple[float, float, float, float] | None, bool]:
    """Put the legend in the emptiest inside corner, or below the plot when none is free.

    Returns the reserved box (for label collisions) and whether it went below.
    """
    style = STYLE[theme]
    names = _legend_entries(fig)
    if len(names) < 2:
        fig.update_layout(showlegend=False)
        return None, False
    if getattr(fig.layout, "showlegend", None) is False:
        return None, False
    lw = max(text_width(n, 11) for n in names) + 44
    lh = len(names) * 19 + 10
    inset = 8
    corners = {
        "top-right": (area[2] - inset - lw, area[1] + inset),
        "top-left": (area[0] + inset, area[1] + inset),
        "bottom-right": (area[2] - inset - lw, area[3] - inset - lh),
        "bottom-left": (area[0] + inset, area[3] - inset - lh),
    }
    best = None
    for key, (x0, y0) in corners.items():
        box = (x0, y0, x0 + lw, y0 + lh)
        if not _inside(box, area):
            continue
        hard, soft = grid.cost(box)
        if hard:
            continue
        if best is None or soft < best[0]:
            best = (soft, key, box)
    common = dict(
        bgcolor=style["legend_bg"],
        bordercolor=style["legend_border"],
        borderwidth=1,
        font=dict(size=11, color=style["ink"], family=FONT_FAMILY),
        itemsizing="constant",
        tracegroupgap=2,
        title=dict(text=""),
    )
    if best is not None:
        key = best[1]
        fig.update_layout(
            showlegend=True,
            legend=dict(
                common,
                orientation="v",
                xref="paper",
                yref="paper",
                x=1.0 if key.endswith("right") else 0.0,
                xanchor="right" if key.endswith("right") else "left",
                y=1.0 if key.startswith("top") else 0.0,
                yanchor="top" if key.startswith("top") else "bottom",
            ),
        )
        # Paper coordinates span the plot area, so the inset becomes a fraction of it.
        pw = area[2] - area[0]
        ph = area[3] - area[1]
        fx = inset / pw if pw else 0.0
        fy = inset / ph if ph else 0.0
        fig.update_layout(
            legend_x=(1.0 - fx) if key.endswith("right") else fx,
            legend_y=(1.0 - fy) if key.startswith("top") else fy,
        )
        return best[2], False
    fig.update_layout(
        showlegend=True,
        legend=dict(
            common,
            orientation="h",
            borderwidth=0,
            bgcolor="rgba(0,0,0,0)",
            xref="container",
            yref="container",
            x=0.5,
            xanchor="center",
            y=0.0,
            yanchor="bottom",
        ),
    )
    return None, True


def _place_guides(
    guides: list[dict[str, Any]],
    xa: _Axis,
    width: float,
    theme: str,
    fig: go.Figure,
) -> tuple[list[dict[str, Any]], int]:
    """Assign each guide caption to the lowest free row of the band above the plot."""
    row_h = GUIDE_FONT_SIZE + GUIDE_ROW_GAP
    rows: list[list[tuple[float, float]]] = []
    placed: list[dict[str, Any]] = []
    for guide in sorted(guides, key=lambda g: xa.to_px(g["x"]) or 0.0):
        px = xa.to_px(guide["x"])
        if px is None or px < xa.px0 - 1 or px > xa.px0 + xa.span + 1:
            continue
        w = text_width(guide["text"], GUIDE_FONT_SIZE)
        x0 = min(max(px - w / 2, 2.0), width - w - 2)
        span = (x0, x0 + w)
        row_index = None
        for idx, row in enumerate(rows):
            if all(span[1] + 6 <= a or b + 6 <= span[0] for a, b in row):
                row_index = idx
                break
        if row_index is None:
            if len(rows) >= 4:
                continue  # never stack captions deeper than four rows
            rows.append([])
            row_index = len(rows) - 1
        rows[row_index].append(span)
        color = guide.get("color") or _guide_shape_color(fig, guide["x"])
        placed.append(
            dict(
                name=AUTO_GUIDE,
                x=math.log10(guide["x"]) if xa.log and guide["x"] > 0 else guide["x"],
                xref="x",
                y=1.0,
                yref="paper",
                xanchor="center",
                yanchor="bottom",
                xshift=(x0 + w / 2) - px,
                yshift=3 + row_index * row_h,
                showarrow=False,
                text=guide["text"],
                font=dict(size=GUIDE_FONT_SIZE, color=readable_color(color, theme), family=FONT_FAMILY),
                bgcolor="rgba(0,0,0,0)",
            )
        )
    return placed, len(rows)


def _place_points(
    points: list[dict[str, Any]],
    grid: _Grid,
    xa: _Axis,
    ya: _Axis,
    area: tuple[float, float, float, float],
    blocked: list[tuple[float, float, float, float]],
    theme: str,
) -> list[dict[str, Any]]:
    style = STYLE[theme]
    anchors: list[tuple[float, float] | None] = []
    for point in points:
        px, py = xa.to_px(point["x"]), ya.to_px(point["y"])
        anchors.append((px, py) if px is not None and py is not None else None)
    # Every labelled marker is a hard obstacle for every label (including its own).
    marker_boxes = [(a[0] - 6, a[1] - 6, a[0] + 6, a[1] + 6) for a in anchors if a is not None]
    taken: list[tuple[float, float, float, float]] = list(blocked)
    placed: list[dict[str, Any]] = []
    for point, anchor in zip(points, anchors):
        if anchor is None:
            continue
        if not _inside((anchor[0], anchor[1], anchor[0], anchor[1]), area):
            continue
        size = _finite(point.get("size")) or LABEL_FONT_SIZE
        size = max(LABEL_FONT_SIZE, min(size, 13))
        text = point["text"]
        w = text_width(_strip_markup(text), size)
        h = size + 6
        best: tuple[float, int, tuple[float, float], tuple[float, float, float, float]] | None = None
        for order, (dx, dy) in enumerate(_label_candidates(w, h)):
            cx, cy = anchor[0] + dx, anchor[1] + dy
            box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if not _inside(box, area):
                continue
            if any(_overlaps(box, other, pad=2) for other in taken):
                continue
            if any(_overlaps(box, mk) for mk in marker_boxes):
                continue
            hard, soft = grid.cost(box)
            if hard:
                continue
            score = soft * 4 + order * 1.5 + math.hypot(dx, dy) * 0.05
            if best is None or score < best[0]:
                best = (score, order, (dx, dy), box)
        color = readable_color(point.get("color"), theme)
        if best is None:
            # No clean spot: hide the text, keep the marker. The browser retries at its real size.
            dx, dy, far, visible = 0.0, -(h / 2 + 8), False, False
        else:
            dx, dy = best[2]
            taken.append(best[3])
            far = math.hypot(dx, dy) > (h / 2 + 12)
            visible = True
        placed.append(
            dict(
                name=AUTO_LABEL,
                visible=visible,
                # Annotations on log axes are positioned in log10 units.
                x=math.log10(point["x"]) if xa.log else point["x"],
                y=math.log10(point["y"]) if ya.log else point["y"],
                xref="x",
                yref="y",
                text=text,
                showarrow=True,
                ax=dx,
                ay=dy,
                axref="pixel",
                ayref="pixel",
                xanchor="center",
                yanchor="middle",
                arrowhead=0,
                arrowwidth=0.9,
                arrowcolor=color if far else "rgba(0,0,0,0)",
                standoff=5,
                font=dict(size=size, color=color, family=FONT_FAMILY),
                bgcolor=style["label_bg"],
                borderpad=1,
            )
        )
    return placed


# ---------------------------------------------------------------------------
# styling
# ---------------------------------------------------------------------------


def _title_lines(fig: go.Figure) -> int:
    title = getattr(fig.layout, "title", None)
    text = str(getattr(title, "text", "") or "") if title is not None else ""
    if not text.strip():
        return 0
    return text.lower().count("<br") + 1


def _clamp_trace_styles(fig: go.Figure) -> None:
    for trace in fig.data:
        line = getattr(trace, "line", None)
        width = _finite(getattr(line, "width", None)) if line is not None else None
        # Zero is intentional for boundary traces that only define a filled band.
        if width is not None and width > 0:
            trace.line.width = max(0.8, min(width, 2.2))


_SUPERSCRIPT_TO_ASCII = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ", "0123456789+−=()n")
_SUBSCRIPT_TO_ASCII = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎", "0123456789+−=()")
_SCRIPT_RUN = re.compile(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ]+)|([₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎]+)")


def plotly_rich_scripts(text: Any) -> Any:
    """Unicode super/subscript runs (``W g⁻¹``) as Plotly ``<sup>``/``<sub>`` markup.

    The Unicode glyphs are small and uneven in most fonts; Plotly draws real
    scripts in the figure's own font, on screen and in exported images.
    """
    if not isinstance(text, str) or not text:
        return text

    def _replace(match: re.Match[str]) -> str:
        if match.group(1):
            return f"<sup>{match.group(1).translate(_SUPERSCRIPT_TO_ASCII)}</sup>"
        return f"<sub>{match.group(2).translate(_SUBSCRIPT_TO_ASCII)}</sub>"

    return _SCRIPT_RUN.sub(_replace, text)


def rich_script_titles(fig: go.Figure) -> None:
    """Apply :func:`plotly_rich_scripts` to the figure title and every axis title."""
    title = getattr(fig.layout, "title", None)
    if title is not None and title.text:
        title.text = plotly_rich_scripts(title.text)
    for key in list(fig.layout):
        if key.startswith(("xaxis", "yaxis")):
            axis_title = getattr(fig.layout[key], "title", None)
            if axis_title is not None and axis_title.text:
                axis_title.text = plotly_rich_scripts(axis_title.text)


def _apply_style(fig: go.Figure, theme: str) -> None:
    s = STYLE[theme]
    axis_common = dict(
        showline=True,
        mirror=True,
        linecolor=s["axis"],
        linewidth=1.1,
        ticks="outside",
        ticklen=5,
        tickwidth=1,
        tickcolor=s["axis"],
        minor=dict(ticks="outside", ticklen=3, tickcolor=s["axis"], nticks=2, showgrid=False),
        showgrid=True,
        gridcolor=s["grid"],
        gridwidth=1,
        zeroline=False,
        tickfont=dict(size=12, color=s["ink"], family=FONT_FAMILY),
        title_font=dict(size=13, color=s["ink"], family=FONT_FAMILY),
        title_standoff=10,
        automargin=False,
        showspikes=False,
    )
    fig.update_xaxes(**axis_common)
    fig.update_yaxes(**axis_common)
    fig.update_layout(
        font=dict(family=FONT_FAMILY, size=12, color=s["ink"]),
        paper_bgcolor=s["paper"],
        plot_bgcolor=s["plot"],
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor=s["hover_bg"],
            bordercolor=s["legend_border"],
            font=dict(size=12, family=FONT_FAMILY, color=s["ink"]),
            namelength=-1,
        ),
        title=dict(
            x=0,
            xref="container",
            xanchor="left",
            y=1,
            yref="container",
            yanchor="top",
            # Plotly moves the first line up when a subtitle is present,
            # including when it draws an off-screen copy for export.
            pad=dict(t=20 if _title_lines(fig) > 1 else 12, l=16),
            font=dict(size=TITLE_FONT_SIZE, color=s["ink"], family=FONT_FAMILY),
        ),
        dragmode="zoom",
        newshape=dict(line=dict(color=s["ink"], width=1.5)),
    )
    _clamp_trace_styles(fig)


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------


def _has_extra_axes(fig: go.Figure) -> bool:
    layout = fig.layout.to_plotly_json()
    return any(key.startswith(("xaxis", "yaxis")) and key not in ("xaxis", "yaxis") for key in layout)


def harmonize_result_figure(
    fig: go.Figure,
    *,
    theme: str | None = None,
    width: int | None = None,
    height: int | None = None,
) -> go.Figure:
    """Restyle ``fig`` in place and lay out its labels without collisions.

    ``width``/``height`` are the size the figure will be drawn at. The browser
    re-runs the placement at the real size; the defaults match the result card.
    """
    if not isinstance(fig, go.Figure):
        return fig
    tone = theme if theme in STYLE else infer_theme(fig)
    view_w = int(width or DEFAULT_VIEW_WIDTH)
    view_h = int(height or DEFAULT_VIEW_HEIGHT)

    _apply_style(fig, tone)
    rich_script_titles(fig)
    ensure_series_contrast(fig, tone)
    if _has_extra_axes(fig):
        # Multi-axis figures (secondary y, subplots) keep their own layout.
        fig.update_layout(height=None, autosize=True)
        return fig

    text_points = _collect_text_traces(fig)
    ann_points, guides, keep = _collect_annotations(fig)
    points = ann_points + text_points

    ranges = _resolve_ranges(fig, label_headroom=bool(points))

    # First pass for the band height: guide rows depend on the x mapping only.
    title_lines = _title_lines(fig)
    # Reserve the title band independently of the browser's toolbar.
    title_h = max(40, 16 + 20 * title_lines)
    plot_w = view_w - _MARGIN_L - _MARGIN_R
    guide_rows = 0
    guide_anns: list[dict[str, Any]] = []
    if ranges is not None:
        x_rng, y_rng, x_log, y_log = ranges
        xa = _Axis(x_rng[0], x_rng[1], _MARGIN_L, plot_w, log=x_log, flip=False)
        guide_anns, guide_rows = _place_guides(guides, xa, view_w, tone, fig)
    band_h = guide_rows * (GUIDE_FONT_SIZE + GUIDE_ROW_GAP) + (6 if guide_rows else 0)
    top = title_h + band_h + 10

    # Assign, don't update: update_layout merges arrays element-wise and an
    # empty list would leave the page's original annotations in place.
    fig.layout.annotations = [_plain(a) for a in keep]
    if ranges is None:
        fig.update_layout(margin=dict(l=_MARGIN_L, r=_MARGIN_R, t=top, b=_MARGIN_B), height=None, autosize=True)
        return fig

    x_rng, y_rng, x_log, y_log = ranges
    bottom = _MARGIN_B
    plot_h = view_h - top - bottom
    area = (float(_MARGIN_L), float(top), float(_MARGIN_L + plot_w), float(top + plot_h))
    xa = _Axis(x_rng[0], x_rng[1], area[0], plot_w, log=x_log, flip=False)
    ya = _Axis(y_rng[0], y_rng[1], area[1], plot_h, log=y_log, flip=True)

    grid = _Grid(view_w, view_h)
    _build_occupancy(fig, grid, xa, ya, area)
    legend_box, legend_below = _place_legend(fig, grid, area, tone)
    if legend_below:
        bottom += _LEGEND_BELOW_EXTRA
        plot_h = view_h - top - bottom
        area = (area[0], area[1], area[2], float(top + plot_h))
        ya = _Axis(y_rng[0], y_rng[1], area[1], plot_h, log=y_log, flip=True)
        grid = _Grid(view_w, view_h)
        _build_occupancy(fig, grid, xa, ya, area)

    blocked = [legend_box] if legend_box else []
    point_anns = _place_points(points, grid, xa, ya, area, blocked, tone)

    fig.layout.annotations = [_plain(a) for a in keep] + guide_anns + point_anns
    fig.update_layout(
        margin=dict(l=_MARGIN_L, r=_MARGIN_R, t=top, b=bottom, autoexpand=False),
        height=None,
        autosize=True,
    )
    meta = getattr(fig.layout, "meta", None)
    next_meta = dict(meta) if isinstance(meta, dict) else {}
    shown = sum(1 for ann in point_anns if ann.get("visible", True))
    next_meta["ms_harmonized"] = {"theme": tone, "labels": shown, "dropped": len(points) - shown}
    # Geometry the browser needs to redo the same layout at its real size.
    next_meta["ms_layout"] = {
        "title_h": title_h,
        "guide_row_h": GUIDE_FONT_SIZE + GUIDE_ROW_GAP,
        "bottom": bottom,
        "base_bottom": _MARGIN_B,
        "legend_below_extra": _LEGEND_BELOW_EXTRA,
        "legend": "below" if legend_below else ("inside" if legend_box else "none"),
    }
    fig.update_layout(meta=next_meta)
    return fig


def export_size(fig: go.Figure) -> tuple[int, int]:
    """Size to render a result figure at: the on-screen size the studio recorded, else the default."""
    meta = getattr(fig.layout, "meta", None)
    view = meta.get("ms_view") if isinstance(meta, dict) else None
    if isinstance(view, dict):
        w, h = _finite(view.get("width")), _finite(view.get("height"))
        if w and h and 300 <= w <= 4000 and 200 <= h <= 4000:
            return int(w), int(h)
    return DEFAULT_VIEW_WIDTH, DEFAULT_VIEW_HEIGHT


def _fit_report_title(fig: go.Figure, width: int) -> go.Figure:
    """Kaleido draws the Plotly title, not the browser's wrapping HTML caption."""
    meta = fig.layout.meta
    layout = meta.get("ms_layout") if isinstance(meta, dict) else None
    title = fig.layout.title
    if not isinstance(layout, dict) or not title.text:
        return fig

    size = title.font.size or TITLE_FONT_SIZE
    limit = width - (title.pad.l or 0) - (title.pad.r or 0) - 12
    original = re.split(r"<br\s*/?>", title.text, flags=re.I)
    rows = []
    for line in original:
        # Preserve the styled subtitle and chemical subscripts. Break between
        # filename components when possible, never inside a tag or entity.
        sub = re.search(r"font-size:\s*(\d{1,3})px", line)
        line_size = int(sub[1]) if sub else size
        if text_width(_strip_markup(line), line_size) <= limit:
            rows.append(line)
            continue
        row, split = "", 0
        for part in re.findall(r"<[^>]+>|&[#\w]+;|.", line, flags=re.S):
            while row and not part.startswith("<") and text_width(_strip_markup(row + part), line_size) > limit:
                cut = split if split > len(row) // 2 else len(row)
                rows.append(row[:cut])
                row, split = row[cut:], 0
            row += part
            if part in (" ", "_", "-"):
                split = len(row)
        rows.append(row)

    if len(rows) == len(original):
        return fig
    rendered = go.Figure(fig)
    rendered.layout.title.text = "<br>".join(rows)
    rendered.layout.title.pad.t = max(title.pad.t or 0, math.ceil(1.25 * size))
    # Only expand the title band. Keep the guide rows and the studio's edits.
    title_h = math.ceil(16 + len(rows) * 1.3 * size)
    rendered.layout.margin.t = (fig.layout.margin.t or 0) + max(0, title_h - (layout.get("title_h") or 40))
    rendered.layout.meta["ms_layout"]["title_h"] = title_h
    return rendered


def prepare_for_export(fig: go.Figure) -> tuple[go.Figure, int, int]:
    """Re-run the label pass for figures the browser never laid out, return render size."""
    width, height = export_size(fig)
    meta = getattr(fig.layout, "meta", None)
    if not (isinstance(meta, dict) and meta.get("ms_view")):
        harmonize_result_figure(fig, width=width, height=height)
    return _fit_report_title(fig, width), width, height


__all__: Iterable[str] = (
    "AUTO_GUIDE",
    "AUTO_LABEL",
    "USER_PREFIX",
    "harmonize_result_figure",
    "ensure_series_contrast",
    "export_size",
    "prepare_for_export",
    "readable_color",
    "text_width",
)
