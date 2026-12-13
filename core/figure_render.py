"""Shared Plotly-to-PNG rendering helpers with resilient fallbacks."""

from __future__ import annotations

import asyncio
import atexit
import io
import logging
import math
import os
import re
import threading
from typing import Any

import plotly.graph_objects as go
import plotly.io as pio

logger = logging.getLogger(__name__)

_FORCE_MPL_FALLBACK_ENV = "MATERIALSCOPE_FORCE_MPL_FIG_CAPTURE"
_DASH_RE = re.compile(r"<[^>]+>")
# Longest a render (or a browser start) may take before the browser is dropped.
_RENDER_TIMEOUT_SECONDS = 60.0


class _PersistentKaleido:
    """One headless browser kept open for every PNG this process renders.

    ``pio.to_image`` starts and stops a browser for each figure, about 2.5 s and
    most of an analysis run. Kaleido's own sync server cannot serve two threads
    at once (each caller takes whichever result comes next), so renders here go
    one at a time through a lock and each waits on its own future, with a
    timeout. A failed render closes the browser; the next one starts a new one,
    and the caller falls back to a one-shot render.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._browser: Any = None

    def render(self, fig_dict: dict[str, Any], opts: dict[str, Any], *, topojson: str | None, timeout: float) -> bytes:
        if not self._lock.acquire(timeout=timeout):
            raise TimeoutError("figure renderer busy")
        try:
            if self._browser is None:
                self._start(timeout)
            future = asyncio.run_coroutine_threadsafe(
                self._browser.calc_fig(fig_dict, opts=opts, topojson=topojson), self._loop
            )
            try:
                return future.result(timeout)
            except BaseException:
                future.cancel()
                self._stop()
                raise
        finally:
            self._lock.release()

    def close(self) -> None:
        if self._lock.acquire(timeout=_RENDER_TIMEOUT_SECONDS):
            try:
                self._stop()
            finally:
                self._lock.release()

    def _start(self, timeout: float) -> None:
        import kaleido

        async def open_browser() -> Any:
            browser = kaleido.Kaleido(n=1)
            await browser.open()
            return browser

        loop = asyncio.new_event_loop()
        thread = threading.Thread(target=loop.run_forever, name="kaleido-renderer", daemon=True)
        thread.start()
        self._loop, self._thread = loop, thread
        try:
            self._browser = asyncio.run_coroutine_threadsafe(open_browser(), loop).result(timeout)
        except BaseException:
            self._stop()
            raise

    def _stop(self) -> None:
        browser, loop, thread = self._browser, self._loop, self._thread
        self._browser = self._loop = self._thread = None
        if loop is None:
            return
        if browser is not None:
            try:
                asyncio.run_coroutine_threadsafe(browser.close(), loop).result(15)
            except Exception:  # noqa: BLE001 - a browser that will not close is abandoned
                logger.warning("Kaleido browser did not close cleanly", exc_info=True)
        loop.call_soon_threadsafe(loop.stop)
        if thread is not None:
            thread.join(5)
            if not thread.is_alive():
                loop.close()


_KALEIDO = _PersistentKaleido()
atexit.register(_KALEIDO.close)


def _kaleido_png(fig: go.Figure, *, width: int | None, height: int | None, scale: float | None) -> bytes:
    """``pio.to_image(fig, format="png", ...)`` on the persistent browser, with the same defaults."""
    from plotly.io._utils import validate_coerce_fig_to_dict

    fig_dict = validate_coerce_fig_to_dict(fig, True)
    layout = fig_dict.get("layout") or {}
    template_layout = (layout.get("template") or {}).get("layout") or {}
    width = width or layout.get("width") or template_layout.get("width") or pio.defaults.default_width
    height = height or layout.get("height") or template_layout.get("height") or pio.defaults.default_height
    opts = {"format": "png", "width": width, "height": height, "scale": scale or pio.defaults.default_scale}
    return _KALEIDO.render(fig_dict, opts, topojson=pio.defaults.topojson, timeout=_RENDER_TIMEOUT_SECONDS)


def _clean_text(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return _DASH_RE.sub("", re.sub(r"<br\s*/?>", "\n", text, flags=re.I)).strip()


def _dash_to_linestyle(dash: str | None) -> str:
    token = str(dash or "").strip().lower()
    if token in {"dash", "longdash"}:
        return "--"
    if token in {"dot", "longdashdot"}:
        return ":"
    if token == "dashdot":
        return "-."
    return "-"


def _to_float_list(values: Any) -> list[float]:
    if values is None:
        return []
    out: list[float] = []
    for item in list(values):
        try:
            num = float(item)
        except (TypeError, ValueError):
            return []
        if not math.isfinite(num):
            return []
        out.append(num)
    return out


def _matplotlib_fallback_png(fig: go.Figure, *, width: int | None, height: int | None) -> bytes | None:
    try:
        import matplotlib

        matplotlib.use("Agg", force=True)
        from matplotlib import pyplot as plt
    except Exception:
        return None

    width_px = int(width or fig.layout.width or 980)
    height_px = int(height or fig.layout.height or 560)
    width_in = max(width_px / 100.0, 4.0)
    height_in = max(height_px / 100.0, 3.0)

    figure = plt.figure(figsize=(width_in, height_in), dpi=120)
    axis = figure.add_subplot(1, 1, 1)
    plotted = 0
    legend_entries = 0

    for trace in list(fig.data):
        x = _to_float_list(getattr(trace, "x", None))
        y = _to_float_list(getattr(trace, "y", None))
        if not x or not y or len(x) != len(y):
            continue

        mode = str(getattr(trace, "mode", "lines") or "lines").lower()
        draw_markers = "markers" in mode
        color = getattr(getattr(trace, "line", None), "color", None) or getattr(getattr(trace, "marker", None), "color", None)
        if isinstance(color, (list, tuple, dict)):
            color = None
        width_px_line = getattr(getattr(trace, "line", None), "width", None)
        try:
            linewidth = float(width_px_line) if width_px_line is not None else 1.8
        except (TypeError, ValueError):
            linewidth = 1.8
        opacity = getattr(trace, "opacity", None)
        try:
            alpha = float(opacity) if opacity is not None else 1.0
        except (TypeError, ValueError):
            alpha = 1.0
        alpha = min(max(alpha, 0.1), 1.0)
        linestyle = _dash_to_linestyle(getattr(getattr(trace, "line", None), "dash", None))
        label = str(getattr(trace, "name", "") or "").strip()
        showlegend = getattr(trace, "showlegend", True)
        if not label or showlegend is False:
            label = None
        if label:
            legend_entries += 1

        axis.plot(
            x,
            y,
            linestyle=linestyle,
            marker="o" if draw_markers else None,
            markersize=3.2 if draw_markers else 0,
            linewidth=linewidth,
            color=color,
            alpha=alpha,
            label=label,
        )
        plotted += 1

    if plotted == 0:
        plt.close(figure)
        return None

    x_title = _clean_text(getattr(getattr(fig.layout, "xaxis", None), "title", None).text if getattr(getattr(fig.layout, "xaxis", None), "title", None) else "")
    y_title = _clean_text(getattr(getattr(fig.layout, "yaxis", None), "title", None).text if getattr(getattr(fig.layout, "yaxis", None), "title", None) else "")
    title = _clean_text(getattr(getattr(fig.layout, "title", None), "text", ""))
    if x_title:
        axis.set_xlabel(x_title)
    if y_title:
        axis.set_ylabel(y_title)
    if title:
        axis.set_title(title, fontsize=11)
    axis.grid(True, alpha=0.18, linewidth=0.7)
    if legend_entries > 0:
        axis.legend(loc="best", fontsize=8)
    figure.tight_layout()

    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=140)
    plt.close(figure)
    return buffer.getvalue()


def render_plotly_figure_png(
    fig: go.Figure,
    *,
    width: int | None = None,
    height: int | None = None,
    scale: float | None = None,
) -> tuple[bytes | None, str | None]:
    """Render a Plotly figure to PNG.

    Returns
    -------
    (png_bytes, render_mode_or_error)
        ``png_bytes`` is ``None`` only if every renderer failed.
        ``render_mode_or_error`` is:
          - ``None`` for Plotly/Kaleido success,
          - a renderer tag (for example ``matplotlib_fallback``) on fallback success,
          - an error message on failure.
    """
    force_fallback = os.getenv(_FORCE_MPL_FALLBACK_ENV, "").strip().lower() in {"1", "true", "yes"}
    primary_error: str | None = None

    if not force_fallback:
        try:
            return _kaleido_png(fig, width=width, height=height, scale=scale), None
        except ImportError:
            pass
        except Exception:  # noqa: BLE001 - the one-shot render below is the same engine without the kept browser
            logger.warning("Persistent Kaleido render failed; rendering one-shot", exc_info=True)
        try:
            # No explicit ``engine=`` argument: it is deprecated in Plotly 6+.
            # With kaleido installed (see requirements.txt) Plotly selects it
            # automatically for static PNG output.
            return pio.to_image(
                fig,
                format="png",
                width=width,
                height=height,
                scale=scale,
            ), None
        except Exception as exc:  # pragma: no cover - depends on runtime renderer availability.
            primary_error = str(exc)

    fallback_png = _matplotlib_fallback_png(fig, width=width, height=height)
    if fallback_png:
        return fallback_png, "matplotlib_fallback"

    if primary_error:
        return None, primary_error
    return None, "Figure rendering failed: neither Kaleido nor matplotlib fallback produced PNG bytes."


# --- Theme variants of a stored figure ---------------------------------------
#
# A result figure is stored as the PNG the user saw, under its figure key. When
# the capture could also draw it in the other UI theme, that PNG is stored next
# to it under ``theme_variant_key``. Reports pick by theme; everything else
# (figure lists, previews) only ever sees the plain key.

FIGURE_THEMES = ("light", "dark")
DEFAULT_REPORT_FIGURE_THEME = "light"
_THEME_VARIANT_MARK = "::theme="


def normalize_figure_theme(theme: Any) -> str:
    token = str(theme or "").strip().lower()
    return token if token in FIGURE_THEMES else DEFAULT_REPORT_FIGURE_THEME


def theme_variant_key(figure_key: str, theme: str) -> str:
    return f"{figure_key}{_THEME_VARIANT_MARK}{theme}"


def is_theme_variant_key(figure_key: Any) -> bool:
    return any(str(figure_key).endswith(f"{_THEME_VARIANT_MARK}{theme}") for theme in FIGURE_THEMES)


def png_tone(png_bytes: bytes | None) -> str | None:
    """``"light"`` or ``"dark"`` from the PNG's background, ``None`` if unreadable or transparent."""
    if not png_bytes:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(png_bytes)) as image:
            red, green, blue, alpha = image.convert("RGBA").getpixel((2, 2))
    except Exception:
        return None
    if alpha < 128:
        return None
    return "dark" if (0.2126 * red + 0.7152 * green + 0.0722 * blue) < 128 else "light"


def stored_figure_for_theme(figures: dict[str, bytes], figure_key: str, theme: str) -> tuple[bytes | None, bool]:
    """The stored PNG of ``figure_key`` for ``theme`` and whether it is in that theme.

    A figure captured before theme variants existed has one PNG; it is returned
    as it is, with ``False`` when its background is the other theme's.
    """
    png = figures.get(figure_key)
    variant = figures.get(theme_variant_key(figure_key, theme))
    if variant:
        return variant, True
    if png is None:
        return None, False
    other = "dark" if theme == "light" else "light"
    if theme_variant_key(figure_key, other) in figures:
        return png, True
    return png, png_tone(png) in (theme, None)
