"""Shared figure artifact UI helpers for Dash analysis pages.

This module intentionally stays UI/pure-helper only. Page modules own Dash
callbacks and API orchestration for registering and fetching figures.
"""

from __future__ import annotations

import re
from typing import Any

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import Output, html

from utils.i18n import translate_ui


FIGURE_ARTIFACT_PREVIEW_TILES = 6
FIGURE_ARTIFACT_PREVIEW_MAX_EDGE = 320
GENERIC_FIGURE_I18N_PREFIX = "dash.analysis.figure"
# Match core.plotting apply_materialscope_plot_theme heights (~520–620px) so titles,
# subtitles, legends, and the Plotly modebar are not clipped inside the card host.
RESULT_GRAPH_STYLE = {"height": "560px", "minHeight": "560px", "width": "100%"}


def _classes(*values: str | None) -> str:
    return " ".join(str(v).strip() for v in values if str(v or "").strip())


def result_graph_class(*values: str | None) -> str:
    """Return the standard class list for browser-visible analysis graphs."""
    return _classes("ta-plot", "ms-result-graph", *values)


# Direct-manipulation edits the plot studio (assets/plot_studio.js) builds on:
# labels, arrows and shapes can be dragged, titles retyped in place.
RESULT_GRAPH_EDITS = {
    "annotationPosition": True,
    "annotationTail": True,
    # Text is edited in the studio popover (click a label), not Plotly's inline editor.
    "annotationText": False,
    "shapePosition": True,
    # Titles are edited in the studio format panel: Plotly's in-place editor
    # shows "Click to enter …" placeholders for every empty title slot.
    "titleText": False,
    "axisTitleText": False,
    "legendPosition": True,
    "legendText": False,
    "colorbarPosition": False,
    "colorbarTitleText": False,
}
_RESULT_MODEBAR_REMOVE = [
    "lasso2d",
    "select2d",
    "autoScale2d",
    "toggleSpikelines",
    "hoverCompareCartesian",
    "hoverClosestCartesian",
]


def result_graph_config(config: dict[str, Any] | None = None) -> dict[str, Any]:
    """One Plotly config for every result graph.

    Pages may still choose the export filename and scale; everything else
    (modebar, editing, scroll behaviour) is shared so all analyses behave alike.
    Drawing tools live in the plot studio toolbar, not the modebar.
    """
    page = dict(config or {})
    export = dict(page.get("toImageButtonOptions") or {})
    return {
        "displaylogo": False,
        "responsive": True,
        # The plot studio toolbar replaces the modebar (zoom, pan, reset, export).
        "displayModeBar": False,
        "scrollZoom": False,
        "doubleClick": "reset",
        "modeBarButtonsToRemove": list(_RESULT_MODEBAR_REMOVE),
        "edits": dict(RESULT_GRAPH_EDITS),
        "toImageButtonOptions": {
            "format": "png",
            "filename": str(export.get("filename") or "axisbench_figure"),
            "scale": export.get("scale") or 3,
        },
    }


def prepare_result_graph_figure(fig: Any) -> Any:
    """Give a page's figure the shared result look and a collision-free label layout.

    Also records how to redraw it in the other UI theme (``meta.ms_theme_variant``)
    so the plot studio can export a light image from the dark app and vice versa.
    """
    from core.figure_layout import harmonize_result_figure

    if isinstance(fig, go.Figure):
        authored = go.Figure(fig)
        harmonize_result_figure(fig)
        variant = theme_variant(fig, authored)
        if variant:
            meta = getattr(fig.layout, "meta", None)
            fig.update_layout(meta={**(meta if isinstance(meta, dict) else {}), "ms_theme_variant": variant})
    update_layout = getattr(fig, "update_layout", None)
    if callable(update_layout):
        update_layout(autosize=True)
    return fig


def _collect_color_changes(before: Any, after: Any, out: dict[str, str]) -> None:
    from core.figure_layout import _parse_color

    if isinstance(before, dict) and isinstance(after, dict):
        for key in before.keys() & after.keys():
            if key not in ("template", "meta"):
                _collect_color_changes(before[key], after[key], out)
    elif isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        for a, b in zip(before, after):
            _collect_color_changes(a, b, out)
    elif isinstance(before, str) and isinstance(after, str) and before != after:
        if _parse_color(before) and _parse_color(after):
            out.setdefault(before.strip().lower(), after)


def theme_variant(fig: go.Figure, authored: go.Figure) -> dict[str, Any] | None:
    """How ``fig`` (already harmonized) looks in the other theme.

    ``authored`` is the page's figure before harmonizing: its series colors are
    the ones the page chose, before any contrast shift for the current theme.
    Returns the layout color substitutions, the per-trace series colors and the
    Plotly template of the other theme, computed by harmonizing ``authored`` for it.
    The browser applies these to its own copy of the figure, so labels a user
    moved or added in the plot studio keep their place in the export.
    """
    from core.figure_layout import STYLE, TRACE_COLOR_PATHS, _get_path, _set_path, harmonize_result_figure
    from core.plotting import PLOT_THEME

    meta = getattr(fig.layout, "meta", None)
    tone = (meta.get("ms_harmonized") or {}).get("theme") if isinstance(meta, dict) else None
    if tone not in STYLE:
        return None
    other = "light" if tone == "dark" else "dark"
    twin = authored
    twin.layout.template = PLOT_THEME[other]["template"]
    # A series the page drew in the theme's ink is drawn in the other theme's
    # ink: shifting it for contrast alone leaves the main curve a washed-out grey.
    ink = PLOT_THEME[tone]["text"].lower()
    for trace in twin.data:
        for path in TRACE_COLOR_PATHS:
            try:
                value = _get_path(trace, path)
            except (AttributeError, ValueError):
                continue
            if isinstance(value, str) and value.strip().lower() == ink:
                _set_path(trace, path, PLOT_THEME[other]["text"])
    harmonize_result_figure(twin, theme=other)

    colors: dict[str, str] = {}
    before_layout, after_layout = fig.layout.to_plotly_json(), twin.layout.to_plotly_json()
    # One source colour maps to one target. In the light theme the page and the
    # hover box are both white but differ in the dark theme, so the backgrounds
    # are recorded first; otherwise layout key order decided which won.
    for key in ("paper_bgcolor", "plot_bgcolor"):
        _collect_color_changes(before_layout.get(key), after_layout.get(key), colors)
    _collect_color_changes(before_layout, after_layout, colors)
    # Inline colors in titles/subtitles (``<span style='color:…'>``) are text, not attributes.
    for key in ("subtle_text", "text"):
        colors.setdefault(PLOT_THEME[tone][key].lower(), PLOT_THEME[other][key])

    def series_colors(figure: go.Figure) -> list[dict[str, str]]:
        out = []
        for trace in figure.data:
            entry = {}
            for path in TRACE_COLOR_PATHS:
                try:
                    value = _get_path(trace, path)
                except (AttributeError, ValueError):
                    continue
                if isinstance(value, str):
                    entry[path] = value
            out.append(entry)
        return out

    return {
        "from": tone,
        "to": other,
        "colors": colors,
        # The browser swaps a trace color only while it still equals the
        # ``from_traces`` value, so a color the user picked in the studio stays.
        "from_traces": series_colors(fig),
        "traces": series_colors(twin),
        "template": twin.layout.template.to_plotly_json(),
    }


_INLINE_COLOR_RE = re.compile(r"color:\s*(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\))")


def _recolor(value: Any, colors: dict[str, str]) -> Any:
    if isinstance(value, str):
        hit = colors.get(value.strip().lower())
        if hit:
            return hit
        if "color:" not in value:
            return value
        return _INLINE_COLOR_RE.sub(
            lambda m: f"color:{colors[m.group(1).lower()]}" if m.group(1).lower() in colors else m.group(0),
            value,
        )
    if isinstance(value, (list, tuple)):
        return [_recolor(item, colors) for item in value]
    if isinstance(value, dict):
        return {k: v if k in ("template", "meta") else _recolor(v, colors) for k, v in value.items()}
    return value


def figure_in_other_theme(fig: go.Figure) -> tuple[str, go.Figure] | None:
    """``fig`` redrawn in the other UI theme, as ``(theme, figure)``.

    Server-side twin of ``applyThemeVariant`` in ``assets/plot_studio.js``: it
    applies the ``meta.ms_theme_variant`` that ``prepare_result_graph_figure``
    recorded. ``None`` when the figure carries no variant.
    """
    from core.figure_layout import _get_path, _set_path

    meta = getattr(fig.layout, "meta", None)
    variant = meta.get("ms_theme_variant") if isinstance(meta, dict) else None
    if not isinstance(variant, dict) or variant.get("to") not in ("light", "dark"):
        return None
    colors = {str(k).lower(): str(v) for k, v in (variant.get("colors") or {}).items()}
    layout = _recolor(fig.layout.to_plotly_json(), colors)
    layout["template"] = variant.get("template") or {}
    twin = go.Figure(data=fig.data, layout=layout)
    targets = variant.get("traces") or []
    sources = variant.get("from_traces") or []
    for index, trace in enumerate(twin.data):
        target = targets[index] if index < len(targets) and isinstance(targets[index], dict) else {}
        source = sources[index] if index < len(sources) and isinstance(sources[index], dict) else {}
        for path, color in target.items():
            now = _get_path(trace, path)
            # Swap only colors the server set, so a color picked in the studio stays.
            if isinstance(now, str) and source.get(path) and now.lower() == str(source[path]).lower():
                _set_path(trace, path, color)
    return str(variant["to"]), twin


def primary_report_figure_label(analysis_type: str, dataset_key: str | None, result_id: str | None) -> str:
    dk = str(dataset_key or "").strip() or str(result_id or "").strip() or "dataset"
    return f"{str(analysis_type or 'ANALYSIS').upper()} Analysis - {dk}"


def snapshot_figure_label(
    analysis_type: str,
    dataset_key: str | None,
    result_id: str | None,
    stamp: str,
) -> str:
    dk = str(dataset_key or "").strip() or str(result_id or "").strip() or "dataset"
    clean_stamp = str(stamp or "").strip()
    suffix = f" - {clean_stamp}" if clean_stamp else ""
    return f"{str(analysis_type or 'ANALYSIS').upper()} Snapshot - {dk}{suffix}"


def figure_action_metadata(
    action: str,
    *,
    analysis_type: str,
    dataset_key: str | None,
    result_id: str | None,
    snapshot_stamp: str = "",
) -> dict[str, Any]:
    clean_action = str(action or "").strip().lower()
    if clean_action == "snapshot":
        return {
            "action": "snapshot",
            "label": snapshot_figure_label(analysis_type, dataset_key, result_id, snapshot_stamp),
            "replace": False,
            "success_key": "snapshot_ok",
        }
    if clean_action == "report":
        return {
            "action": "report",
            "label": primary_report_figure_label(analysis_type, dataset_key, result_id),
            "replace": True,
            "success_key": "report_ok",
        }
    return {}


def figure_action_from_trigger(
    triggered_id: str | None,
    *,
    snapshot_button_id: str,
    report_button_id: str,
) -> str | None:
    if triggered_id == snapshot_button_id:
        return "snapshot"
    if triggered_id == report_button_id:
        return "report"
    return None


def figure_action_running(modality_id: str) -> list[tuple[Any, Any, Any]]:
    """``running=`` spec for a modality's snapshot / report-figure callback.

    Rendering and registering a figure takes a few seconds. Without this the
    buttons stay clickable and every repeat click re-renders, re-registers and
    logs another "Figure Captured" history event; the previous status is hidden
    meanwhile so a repeat of the same message still reads as new. The callback
    must be triggered by the buttons only: on a cleared result the running end
    value would re-enable them.
    """
    prefix = str(modality_id).strip()
    return [
        (Output(f"{prefix}-figure-save-snapshot-btn", "disabled"), True, False),
        (Output(f"{prefix}-figure-use-report-btn", "disabled"), True, False),
        (Output(f"{prefix}-figure-artifact-status", "style"), {"visibility": "hidden"}, {"visibility": "visible"}),
    ]


def ordered_figure_preview_keys(figure_artifacts: dict | None) -> list[str]:
    """Prefer report figure first, then remaining registered keys, deduped."""
    fa = figure_artifacts if isinstance(figure_artifacts, dict) else {}
    keys = [str(k).strip() for k in (fa.get("figure_keys") or []) if isinstance(k, str) and str(k).strip()]
    primary = str(fa.get("report_figure_key") or "").strip()
    ordered: list[str] = []
    if primary:
        ordered.append(primary)
    for key in keys:
        if key not in ordered:
            ordered.append(key)
    return ordered


def figure_artifact_count(figure_artifacts: dict | None) -> int:
    return len(ordered_figure_preview_keys(figure_artifacts))


def figure_artifact_button_labels(
    loc: str,
    *,
    i18n_prefix: str = GENERIC_FIGURE_I18N_PREFIX,
) -> tuple[str, str, str]:
    return (
        translate_ui(loc, f"{i18n_prefix}.btn_snapshot"),
        translate_ui(loc, f"{i18n_prefix}.btn_report"),
        translate_ui(loc, f"{i18n_prefix}.artifacts_details_summary"),
    )


def figure_action_status_alert(
    loc: str,
    *,
    i18n_prefix: str = GENERIC_FIGURE_I18N_PREFIX,
    action: str | None = None,
    status: str,
    figure_key: str | None = None,
    reason: str | None = None,
    class_prefix: str = "ms",
) -> dbc.Alert:
    clean_status = str(status or "").strip().lower()
    clean_action = str(action or "").strip().lower()
    if clean_status == "ok":
        key_name = "snapshot_ok" if clean_action == "snapshot" else "report_ok"
        return dbc.Alert(
            translate_ui(loc, f"{i18n_prefix}.{key_name}", figure_key=str(figure_key or "")),
            color="success",
            className=_classes("py-1 mb-0 small ms-figure-inline-alert", f"{class_prefix}-figure-inline-alert"),
        )
    if clean_status == "error":
        return dbc.Alert(
            translate_ui(loc, f"{i18n_prefix}.artifact_error", reason=str(reason or "")),
            color="danger",
            className=_classes("py-1 mb-0 small ms-figure-inline-alert", f"{class_prefix}-figure-inline-alert"),
        )
    return dbc.Alert(
        translate_ui(loc, f"{i18n_prefix}.artifact_skip", reason=str(reason or "")),
        color="secondary" if clean_status == "skipped" else "warning",
        className=_classes("py-1 mb-0 small ms-figure-inline-alert", f"{class_prefix}-figure-inline-alert"),
    )


def build_figure_artifact_surface(
    modality_id: str,
    *,
    figure_host_class: str = "mb-0",
    control_slot_id: str | None = None,
    control_slot_class: str = "",
    card_body_class: str = "",
    surface_class: str = "",
    artifacts_open: bool = False,
) -> html.Div:
    """Return a figure card that wraps the existing ``<modality>-result-figure`` slot."""
    prefix = str(modality_id).strip()
    controls: list[Any] = []
    if control_slot_id:
        controls.append(
            html.Div(
                id=control_slot_id,
                className=_classes(
                    "ms-figure-toolbar__overlay flex-grow-1 d-flex align-items-center",
                    f"{prefix}-figure-toolbar__overlay",
                    control_slot_class,
                ),
                style={"minWidth": "min(100%, 12.5rem)"},
            )
        )
    controls.append(
        dbc.ButtonGroup(
            [
                dbc.Button(
                    id=f"{prefix}-figure-save-snapshot-btn",
                    color="secondary",
                    size="sm",
                    outline=True,
                    disabled=True,
                    className="text-nowrap",
                ),
                dbc.Button(
                    id=f"{prefix}-figure-use-report-btn",
                    color="primary",
                    size="sm",
                    disabled=True,
                    className="text-nowrap",
                ),
            ],
            className=_classes(
                "ms-figure-toolbar__actions flex-shrink-0 align-self-center",
                f"{prefix}-figure-toolbar__actions",
            ),
        )
    )

    return html.Div(
        [
            dbc.Card(
                dbc.CardBody(
                    [
                        html.Div(
                            id=f"{prefix}-result-figure",
                            tabIndex=-1,
                            className=_classes("ms-figure-host", f"{prefix}-figure-host", figure_host_class),
                        ),
                        html.Div(
                            controls,
                            className=_classes(
                                "ms-figure-toolbar d-flex flex-wrap align-items-stretch gap-2 pt-2 mt-2 border-top border-secondary-subtle",
                                f"{prefix}-figure-toolbar",
                            ),
                        ),
                        html.Div(
                            id=f"{prefix}-figure-artifact-status",
                            className=_classes(
                                "ms-figure-artifact-status small mt-2 text-muted",
                                f"{prefix}-figure-artifact-status",
                            ),
                        ),
                    ],
                    className=_classes("ms-figure-shell-body", f"{prefix}-figure-shell-body", card_body_class),
                ),
                className="ms-result-figure-shell shadow-sm mb-0",
            ),
            html.Details(
                [
                    html.Summary(
                        [
                            html.Span(className="ta-details-chevron"),
                            html.Span(
                                id=f"{prefix}-figure-artifacts-summary",
                                className=_classes(
                                    "ms-1 small text-muted ms-figure-artifacts-summary-label",
                                    f"{prefix}-artifacts-summary-label",
                                ),
                            ),
                        ],
                        className=_classes(
                            "ta-details-summary py-1 ms-figure-artifacts-disclosure-summary",
                            f"{prefix}-artifacts-disclosure-summary",
                        ),
                    ),
                    html.Div(
                        id=f"{prefix}-result-figure-artifacts",
                        className=_classes(
                            "ta-details-body mt-2 small text-muted ms-figure-artifacts-body",
                            f"{prefix}-artifacts-body",
                        ),
                    ),
                ],
                className=_classes("ta-ms-details ms-figure-artifacts-disclosure mb-0 mt-2", f"ta-{prefix}-artifacts-disclosure"),
                open=artifacts_open,
            ),
        ],
        className=_classes("ms-figure-surface", f"{prefix}-figure-surface", surface_class),
    )


def build_figure_artifacts_panel(
    figure_artifacts: dict | None,
    loc: str,
    *,
    previews: dict[str, str] | None = None,
    i18n_prefix: str = GENERIC_FIGURE_I18N_PREFIX,
    class_prefix: str = "ms",
    max_preview_tiles: int = FIGURE_ARTIFACT_PREVIEW_TILES,
) -> html.Div:
    """Render saved figure metadata and optional inline preview data URLs."""
    fa = figure_artifacts if isinstance(figure_artifacts, dict) else {}
    keys = [str(k).strip() for k in (fa.get("figure_keys") or []) if isinstance(k, str) and str(k).strip()]
    primary = str(fa.get("report_figure_key") or "").strip()
    status = str(fa.get("report_figure_status") or "").strip()
    err = str(fa.get("report_figure_error") or "").strip()

    panel_class = _classes("ms-figure-artifacts-panel", f"{class_prefix}-figure-artifacts-panel")
    if not keys and not primary and not status and not err:
        return html.Div(
            html.P(translate_ui(loc, f"{i18n_prefix}.artifacts_none"), className="small text-muted mb-0"),
            className=panel_class,
        )

    primary_line = html.P(
        translate_ui(loc, f"{i18n_prefix}.artifacts_primary", label=primary)
        if primary
        else translate_ui(loc, f"{i18n_prefix}.artifacts_primary_none"),
        className=_classes(
            "small mb-1 ms-figure-artifacts-primary-line",
            "text-body-secondary" if primary else "text-muted opacity-75",
            f"{class_prefix}-artifacts-primary-line",
        ),
    )

    ordered = ordered_figure_preview_keys(fa)
    preview_children: list[Any] = []
    if previews is not None:
        preview_keys = ordered[: max(0, int(max_preview_tiles))]
        if preview_keys:
            preview_children.append(
                html.Div(
                    translate_ui(loc, f"{i18n_prefix}.artifacts_previews_heading"),
                    className=_classes("small text-muted mb-1 fw-normal ms-figure-artifacts-previews-label", f"{class_prefix}-artifacts-previews-label"),
                )
            )
            cols: list[Any] = []
            for key in preview_keys:
                src = str((previews or {}).get(key) or "").strip()
                badge = "* " if key == primary else ""
                label_short = key if len(key) <= 48 else key[:45] + "..."
                if src:
                    tile = [
                        html.Img(
                            src=src,
                            alt=key,
                            className=_classes(
                                "img-fluid rounded border border-secondary-subtle mb-1 ms-figure-artifact-preview-img",
                                f"{class_prefix}-artifact-preview-img",
                            ),
                            style={"maxHeight": "72px", "objectFit": "contain", "opacity": 0.94},
                        ),
                        html.Div(badge + label_short, className="small text-muted text-break opacity-90"),
                    ]
                else:
                    tile = [
                        html.Div(
                            translate_ui(loc, f"{i18n_prefix}.artifacts_preview_missing"),
                            className="border border-secondary-subtle rounded d-flex align-items-center justify-content-center text-muted small mb-1 bg-body-secondary bg-opacity-25",
                            style={"height": "72px"},
                        ),
                        html.Div(badge + label_short, className="small text-muted text-break opacity-90"),
                    ]
                cols.append(dbc.Col(tile, xs=12, sm=6, md=4, className="mb-1"))
            preview_children.append(dbc.Row(cols, className=_classes("g-2 mb-0 ms-figure-artifact-preview-row", f"{class_prefix}-artifact-preview-row")))
        if len(ordered) > max_preview_tiles:
            preview_children.append(
                html.P(
                    translate_ui(loc, f"{i18n_prefix}.artifacts_previews_truncated", n=len(ordered) - max_preview_tiles),
                    className="small text-muted mb-1",
                )
            )

    meta_lines: list[Any] = []
    if status:
        meta_lines.append(
            html.P(
                translate_ui(loc, f"{i18n_prefix}.artifacts_status", status=status),
                className=_classes("small text-muted mb-1 ms-figure-artifacts-registry-status opacity-80", f"{class_prefix}-artifacts-registry-status"),
            )
        )
    if err:
        meta_lines.append(
            html.P(
                translate_ui(loc, f"{i18n_prefix}.artifacts_error", err=err),
                className="small text-danger mb-0",
            )
        )

    if keys:
        keys_block = html.Ul(
            [html.Li(html.Code(key), className="small") for key in keys],
            className=_classes("small mb-0 ps-3 ms-figure-artifacts-key-list", f"{class_prefix}-artifacts-key-list"),
        )
    else:
        keys_block = html.P(
            translate_ui(loc, f"{i18n_prefix}.artifacts_empty"),
            className="small text-muted mb-0 opacity-85",
        )

    registry = html.Details(
        [
            html.Summary(
                [
                    html.Span(className="ta-details-chevron"),
                    html.Span(
                        translate_ui(loc, f"{i18n_prefix}.artifacts_registry_summary"),
                        className=_classes("ms-1 small text-muted ms-figure-artifacts-registry-summary-label", f"{class_prefix}-artifacts-registry-summary-label"),
                    ),
                ],
                className="ta-details-summary py-1",
            ),
            html.Div([*meta_lines, keys_block], className="ta-details-body mt-2"),
        ],
        className=_classes("ta-ms-details mb-0 mt-1 ms-figure-artifacts-registry-disclosure", f"{class_prefix}-artifacts-registry-disclosure"),
        open=False,
    )

    return html.Div([primary_line, *preview_children, registry], className=panel_class)
