"""Import page -- modality-first, multi-step import wizard with rich dataset cards."""

from __future__ import annotations

from urllib.parse import parse_qs

import dash
import dash_bootstrap_components as dbc
from dash import ALL, Input, Output, State, callback, clientside_callback, dcc, html

from core.example_runs import TECHNIQUES, example_run
from dash_app.components.chrome import page_header
from dash_app.components.data_preview import (
    dataset_table,
    mapping_plot,
    metadata_list,
    metric_cards,
    original_columns_list,
    quick_plot,
    stats_table,
)
from dash_app.components.import_messages import dataset_status_label, friendly_messages
from dash_app.components.page_guidance import (
    page_intro,
    prereq_or_empty_help,
)
from dash_app.components.run_examples import add_example, example_figure, example_panel, signal_strip
from dash_app.components.stepper import stepper_indicator
from dash_app.components.xrd_wavelength import (
    DEFAULT_XRD_TUBE,
    resolve_wavelength_source,
    tube_for_wavelength,
    wavelength_for_tube,
    xrd_tube_options,
)
from dash_app.import_preview import (
    build_import_preview,
    decode_base64_content,
    load_raw_preview_dataframe,
    mapped_signal,
    pasted_file,
)
from dash_app.paths import app_href
from utils.i18n import TRANSLATIONS, normalize_ui_locale, translate_ui

dash.register_page(__name__, path="/", title="Import - AxisBench")

_NONE_VALUE = "__NONE__"

_MODALITY_OPTIONS = TECHNIQUES
_ANALYSIS_PAGE_PATHS = {token: f"/{token.lower()}" for token in _MODALITY_OPTIONS}

# Mapping-step fields each technique actually uses. Everything else is hidden
# so an XRD or FTIR user is never asked for a heating rate or DSC polarity.
_MAPPING_FIELDS_BY_MODALITY = {
    "DSC": {"time", "mass", "rate", "sign", "temp_scale"},
    "TGA": {"time", "mass", "rate", "temp_scale"},
    "DTA": {"time", "mass", "rate", "sign", "temp_scale"},
    "FTIR": set(),
    "RAMAN": set(),
    "XRD": {"wavelength"},
}


def _loc(locale_data: str | None) -> str:
    return normalize_ui_locale(locale_data)


def _modality_axis_label(loc: str, modality: str) -> str:
    tok = (modality or "").strip().upper()
    if not tok:
        return translate_ui(loc, "dash.home.axis_column_generic")
    key = f"dash.home.modality_axis.{tok.lower()}"
    if key in TRANSLATIONS:
        return translate_ui(loc, key)
    return translate_ui(loc, "dash.home.axis_column_generic")


def _modality_signal_label(loc: str, modality: str) -> str:
    tok = (modality or "").strip().upper()
    if not tok:
        return translate_ui(loc, "dash.home.signal_column_generic")
    key = f"dash.home.modality_signal.{tok.lower()}"
    if key in TRANSLATIONS:
        return translate_ui(loc, key)
    return translate_ui(loc, "dash.home.signal_column_generic")


def _modality_desc(loc: str, modality: str) -> str:
    tok = (modality or "").strip().upper()
    if not tok:
        return ""
    key = f"dash.home.modality_desc.{tok.lower()}"
    if key in TRANSLATIONS:
        return translate_ui(loc, key)
    return ""


def _wizard_steps(loc: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for i in range(1, 7):
        out.append(
            {
                "label": translate_ui(loc, f"dash.home.stepper.step{i}_label"),
                "description": translate_ui(loc, f"dash.home.stepper.step{i}_desc"),
            }
        )
    return out


def _mapping_options(columns: list[str], loc: str) -> list[dict[str, str]]:
    return [{"label": translate_ui(loc, "dash.home.mapping_none"), "value": _NONE_VALUE}] + [
        {"label": column, "value": column}
        for column in columns
    ]


def _build_metrics(datasets: list[dict], loc: str) -> html.Div:
    if not datasets:
        return html.Div(translate_ui(loc, "dash.examples.empty"), className="run-shelf-empty")
    vendors = {item.get("vendor", "Generic") for item in datasets}
    by_type = {
        token: sum(1 for item in datasets if item.get("data_type") == token)
        for token in _MODALITY_OPTIONS
    }
    return html.Div(
        [
            html.Span(f"{translate_ui(loc, 'dash.home.metric_loaded_runs')}: {len(datasets)}"),
            *(html.Strong(f"{token} {n}") for token, n in by_type.items() if n),
            html.Span(f"{translate_ui(loc, 'dash.home.metric_vendors')}: {len(vendors)}"),
            dcc.Link(translate_ui(loc, "nav.compare"), href=app_href("/compare")) if len(datasets) > 1 else None,
        ],
        className="run-shelf-counts",
    )


def _modality_select_buttons() -> html.Div:
    return html.Div(
        [
            html.Button(
                [
                    html.Strong(token),
                    html.Small(
                        _modality_desc("en", token).split(" - ")[0],
                        id={"type": "modality-desc", "modality": token},
                    ),
                    html.Span(className="signal-strip", style={"maskImage": signal_strip(token)}, **{"aria-hidden": "true"}),
                    html.I(className="bi bi-arrow-up-right", **{"aria-hidden": "true"}),
                ],
                id={"type": "modality-select", "modality": token},
                type="button",
                className="modality-btn",
            )
            for token in _MODALITY_OPTIONS
        ],
        className="technique-list",
    )


def _validation_status_badge(status: str, loc: str) -> html.Span:
    color_map = {
        "pass": "success",
        "pass_with_review": "info",
        "warn": "warning",
        "fail": "danger",
    }
    color = color_map.get(status, "secondary")
    badge_key = f"dash.home.validation_badge.{status}"
    if badge_key in TRANSLATIONS:
        label = translate_ui(loc, badge_key)
    else:
        label = translate_ui(loc, "dash.home.validation_badge.unknown")
    return dbc.Badge(label, color=color, className="fs-6")


def _confidence_label(confidence: str | None, loc: str) -> str:
    """Detection confidence (high / medium / review) in the user's words."""
    key = f"dash.home.confidence_value.{str(confidence or 'review').lower()}"
    return translate_ui(loc, key) if key in TRANSLATIONS else str(confidence or "")


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

layout = html.Div(
    [
        # -- Stores --
        dcc.Store(id="import-wizard-step", data=0),
        dcc.Store(id="import-selected-modality", data=""),
        dcc.Store(id="pending-upload-files", data=[]),
        dcc.Store(id="pending-import-preview"),
        dcc.Store(id="mapping-plotted"),
        dcc.Store(id="import-review-data"),
        dcc.Store(id="home-refresh", data=0),

        html.Div(id="home-hero-slot", children=page_header(translate_ui("en", "dash.home.title"), translate_ui("en", "dash.home.caption"))),
        html.Div(page_intro("import", locale="en"), id="home-guidance-slot", className="mb-2"),

        # -- Wizard stepper indicator --
        html.Div(stepper_indicator(_wizard_steps("en"), 0), id="wizard-stepper-display"),

        # =============================================
        # STEP 1: Modality Selection
        # =============================================
        html.Div(
            id="wizard-step-1",
            children=[
                html.Div(
                    [
                        html.Section(
                            [
                                html.Div(
                                    [
                                        html.H3(translate_ui("en", "dash.home.step1_title"), id="home-step1-title", className="import-heading"),
                                        html.A(translate_ui("en", "dash.examples.jump"), id="example-jump", href="#example-lab"),
                                    ],
                                    className="technique-heading",
                                ),
                                html.P(translate_ui("en", "dash.home.step1_intro"), id="home-step1-intro"),
                                _modality_select_buttons(),
                            ],
                            className="technique-picker",
                        ),
                        example_panel(),
                        html.Div(id="modality-select-status", role="status"),
                    ],
                    id="import-start",
                    className="import-start",
                ),
            ],
        ),

        # =============================================
        # STEP 2: File Upload
        # =============================================
        html.Div(
            id="wizard-step-2",
            children=[
                dbc.Card(
                    dbc.CardBody(
                        [
                            html.Div(
                                [
                                    html.H3(id="step2-title", className="import-heading"),
                                    html.Div(id="step2-modality-badge"),
                                ],
                                className="d-flex align-items-center gap-3 mb-3",
                            ),
                            dcc.Upload(
                                id="file-upload",
                                children=html.Div(
                                    [
                                        html.I(className="bi bi-cloud-arrow-up fs-1 d-block mb-2 text-muted"),
                                        html.Div(id="home-upload-caption", className="text-center"),
                                    ],
                                    className="text-center py-4",
                                ),
                                className="upload-zone",
                                multiple=True,
                            ),
                            html.Details(
                                [
                                    html.Summary(id="paste-title"),
                                    html.Label(id="paste-help", htmlFor="paste-text"),
                                    dbc.Textarea(id="paste-text", rows=5, spellCheck=False, wrap="off"),
                                    html.Div(id="paste-error", role="alert"),
                                    html.Div(
                                        [
                                            dbc.Button(id="paste-queue", color="primary"),
                                            dbc.Button(id="paste-clear", color="secondary", outline=True),
                                        ],
                                        className="d-flex flex-wrap gap-2 mt-2",
                                    ),
                                ],
                                id="paste-panel",
                            ),
                            html.Div(id="upload-status", role="status", className="mt-3"),
                            html.Label(id="pending-label", htmlFor="pending-file-select", className="visually-hidden"),
                            dbc.Select(id="pending-file-select", className="mt-3"),
                            html.Div(id="pending-file-help", className="small text-muted mt-2"),
                        ]
                    ),
                    className="mb-4",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Button("", id="step2-prev-btn", color="secondary", outline=True),
                            width="auto",
                        ),
                        dbc.Col(
                            dbc.Button("", id="step2-next-btn", color="primary", disabled=True),
                            width="auto",
                        ),
                    ],
                    className="g-2",
                ),
            ],
            style={"display": "none"},
        ),

        # =============================================
        # STEP 3: Raw Preview
        # =============================================
        html.Div(
            id="wizard-step-3",
            children=[
                dbc.Card(
                    dbc.CardBody(
                        [
                            html.H5(id="home-step3-title", children="", className="mb-3"),
                            html.Div(id="mapping-preview-status", className="mb-3"),
                            html.Div(id="mapping-preview-table"),
                        ]
                    ),
                    className="mb-4",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Button("", id="step3-prev-btn", color="secondary", outline=True),
                            width="auto",
                        ),
                        dbc.Col(
                            dbc.Button("", id="step3-next-btn", color="primary", disabled=True),
                            width="auto",
                        ),
                    ],
                    className="g-2",
                ),
            ],
            style={"display": "none"},
        ),

        # =============================================
        # STEP 4: Column Mapping
        # =============================================
        html.Div(
            id="wizard-step-4",
            children=[
                dbc.Card(
                    dbc.CardBody(
                        [
                            html.H5(id="home-step4-title", children="", className="mb-3"),
                            html.P(id="home-step4-intro", children="", className="text-muted"),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label(id="mapping-sheet-label", html_for="mapping-sheet-select"),
                                            dbc.Select(id="mapping-sheet-select"),
                                        ],
                                        md=4,
                                    ),
                                ],
                                className="g-3",
                                id="mapping-sheet-row",
                                style={"display": "none"},
                            ),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label(id="mapping-axis-label", html_for="mapping-temp-select"),
                                            dbc.Select(id="mapping-temp-select"),
                                        ],
                                        md=4,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label(id="mapping-signal-label", html_for="mapping-signal-select"),
                                            dbc.Select(id="mapping-signal-select"),
                                        ],
                                        md=4,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label(id="home-mapping-time-label", html_for="mapping-time-select"),
                                            dbc.Select(id="mapping-time-select"),
                                        ],
                                        md=4,
                                        id="mapping-time-col",
                                    ),
                                ],
                                className="g-3",
                            ),
                            dcc.Loading(html.Div(id="mapping-live"), delay_show=250, type="dot"),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label(id="home-mapping-sample-name-label", html_for="mapping-sample-name", className="mt-3"),
                                            dbc.Input(id="mapping-sample-name", type="text"),
                                        ],
                                        md=4,
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label(id="home-mapping-sample-mass-label", html_for="mapping-sample-mass", className="mt-3"),
                                            dbc.Input(id="mapping-sample-mass", type="number"),
                                        ],
                                        md=4,
                                        id="mapping-mass-col",
                                    ),
                                    dbc.Col(
                                        [
                                            dbc.Label(id="mapping-rate-label", html_for="mapping-heating-rate", className="mt-3"),
                                            # PR-9: no fabricated default; an
                                            # untouched control yields None.
                                            dbc.Input(id="mapping-heating-rate", type="number", placeholder="e.g. 10"),
                                        ],
                                        md=4,
                                        id="mapping-rate-col",
                                    ),
                                ],
                                className="g-3",
                            ),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label(id="home-mapping-xrd-label", html_for="mapping-xrd-wavelength", className="mt-3"),
                                            html.Label(id="mapping-tube-label", htmlFor="mapping-xrd-wavelength-preset", className="visually-hidden"),
                                            dbc.InputGroup(
                                                [
                                                    dbc.Select(
                                                        id="mapping-xrd-wavelength-preset",
                                                        options=xrd_tube_options("en"),
                                                        value=DEFAULT_XRD_TUBE,
                                                    ),
                                                    dbc.Input(
                                                        id="mapping-xrd-wavelength",
                                                        type="number",
                                                        step=0.0001,
                                                        min=0,
                                                        value=wavelength_for_tube(DEFAULT_XRD_TUBE),
                                                    ),
                                                ]
                                            ),
                                            html.Small(id="home-mapping-xrd-hint", className="text-muted"),
                                        ],
                                        md=6,
                                    ),
                                ],
                                className="g-3",
                                id="xrd-wavelength-row",
                            ),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Label(
                                                id="mapping-sign-convention-label",
                                                html_for="mapping-sign-convention",
                                                className="mt-3",
                                            ),
                                            dbc.Select(
                                                id="mapping-sign-convention",
                                                options=[],
                                                value="exo_up",
                                                persistence=True,
                                                persistence_type="session",
                                            ),
                                            html.Small(
                                                className="form-text text-muted d-block",
                                                id="mapping-sign-convention-hint",
                                            ),
                                        ],
                                        md=4,
                                    ),
                                ],
                                className="g-3",
                                id="sign-convention-row",
                            ),
                            dbc.Row(
                                [
                                    dbc.Col(
                                        [
                                            dbc.Checkbox(
                                                id="mapping-temp-scale-confirmed",
                                                label="",
                                                value=False,
                                                className="mt-3",
                                            ),
                                        ],
                                        md=6,
                                    ),
                                ],
                                className="g-3",
                                id="temp-scale-confirm-row",
                            ),
                        ]
                    ),
                    className="mb-4",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Button("", id="step4-prev-btn", color="secondary", outline=True),
                            width="auto",
                        ),
                        dbc.Col(
                            dbc.Button("", id="step4-next-btn", color="primary", disabled=True),
                            width="auto",
                        ),
                    ],
                    className="g-2",
                ),
            ],
            style={"display": "none"},
        ),

        # =============================================
        # STEP 5: Unit / Metadata Review
        # =============================================
        html.Div(
            id="wizard-step-5",
            children=[
                dbc.Card(
                    dbc.CardBody(
                        [
                            html.H5(id="home-step5-title", children="", className="mb-3"),
                            html.Div(id="review-unit-status"),
                            html.Div(id="review-metadata-summary"),
                            html.Div(id="review-warnings-list"),
                        ]
                    ),
                    className="mb-4",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Button("", id="step5-prev-btn", color="secondary", outline=True),
                            width="auto",
                        ),
                        dbc.Col(
                            dbc.Button("", id="step5-next-btn", color="primary"),
                            width="auto",
                        ),
                    ],
                    className="g-2",
                ),
            ],
            style={"display": "none"},
        ),

        # =============================================
        # STEP 6: Validation Summary + Confirm
        # =============================================
        html.Div(
            id="wizard-step-6",
            children=[
                dbc.Card(
                    dbc.CardBody(
                        [
                            html.H5(id="home-step6-title", children="", className="mb-3"),
                            html.Div(id="validation-summary-status"),
                            html.Div(id="validation-summary-warnings"),
                            html.Div(id="validation-summary-details"),
                            html.Hr(className="my-3"),
                            dbc.Button(
                                "",
                                id="import-mapped-btn",
                                color="success",
                                size="lg",
                                className="w-100",
                            ),
                        ]
                    ),
                    className="mb-4",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Button("", id="step6-prev-btn", color="secondary", outline=True),
                            width="auto",
                        ),
                    ],
                    className="g-2",
                ),
            ],
            style={"display": "none"},
        ),

        # =============================================
        # Loaded Datasets Panel (always visible)
        # =============================================
        html.Div(
            [
                html.H3(translate_ui("en", "dash.home.loaded_datasets_title"), id="home-loaded-title", className="import-heading"),
                html.Div(id="import-metrics"),
            ],
            className="run-shelf-heading",
        ),
        dbc.Row(
            [
                dbc.Col(
                    [
                        dbc.Card(
                            dbc.CardBody(
                                [
                                    html.Div(id="datasets-table"),
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                [
                                                    dbc.Label(id="home-active-dataset-label", html_for="active-dataset-select"),
                                                    dbc.Select(
                                                        id="active-dataset-select",
                                                        className="ta-dataset-select",
                                                    ),
                                                ],
                                                md=8,
                                                className="min-width-0",
                                            ),
                                            dbc.Col(
                                                dbc.Button(
                                                    "",
                                                    id="remove-dataset-btn",
                                                    color="secondary",
                                                    className="ta-btn-remove",
                                                ),
                                                md=4,
                                                className="d-flex align-items-start justify-content-md-end ta-loaded-dataset-actions flex-shrink-0",
                                            ),
                                        ],
                                        className="g-2 align-items-start",
                                    ),
                                    html.Div(id="dataset-action-status", className="mt-3"),
                                ]
                            ),
                            className="mb-4",
                        ),
                    ],
                    md=6,
                ),
                dbc.Col(
                    [
                        dbc.Card(
                            dbc.CardBody([html.Div(id="dataset-detail-panel")]),
                            className="mb-4",
                        ),
                    ],
                    md=6,
                ),
            ],
            className="run-shelf",
            id="loaded-runs",
        ),
    ],
    className="import-page",
)


@callback(
    Output("home-hero-slot", "children"),
    Output("home-guidance-slot", "children"),
    Output("home-step1-title", "children"),
    Output("home-step1-intro", "children"),
    Output("step2-title", "children"),
    Output("home-upload-caption", "children"),
    Output("step2-prev-btn", "children"),
    Output("step2-next-btn", "children"),
    Output("home-step3-title", "children"),
    Output("step3-prev-btn", "children"),
    Output("step3-next-btn", "children"),
    Output("home-step4-title", "children"),
    Output("home-step4-intro", "children"),
    Output("step4-prev-btn", "children"),
    Output("step4-next-btn", "children"),
    Output("home-step5-title", "children"),
    Output("step5-prev-btn", "children"),
    Output("step5-next-btn", "children"),
    Output("home-step6-title", "children"),
    Output("step6-prev-btn", "children"),
    Output("import-mapped-btn", "children"),
    Output("home-loaded-title", "children"),
    Output("home-mapping-time-label", "children"),
    Output("home-mapping-sample-name-label", "children"),
    Output("home-mapping-sample-mass-label", "children"),
    Output("home-mapping-xrd-label", "children"),
    Output("mapping-xrd-wavelength-preset", "options"),
    Output("home-mapping-xrd-hint", "children"),
    Output("home-active-dataset-label", "children"),
    Output("remove-dataset-btn", "children"),
    Output("paste-title", "children"),
    Output("paste-help", "children"),
    Output("paste-queue", "children"),
    Output("paste-clear", "children"),
    Output("pending-label", "children"),
    Output("mapping-tube-label", "children"),
    Output("mapping-sign-convention-label", "children"),
    Output("mapping-sign-convention", "options"),
    Output("mapping-sign-convention-hint", "children"),
    Output("mapping-temp-scale-confirmed", "label"),
    Input("ui-locale", "data"),
    prevent_initial_call=False,
)
def render_home_locale_chrome(locale_data):
    loc = _loc(locale_data)
    hero = page_header(
        translate_ui(loc, "dash.home.title"),
        translate_ui(loc, "dash.home.caption"),
    )
    guidance = page_intro("import", locale=loc)
    upload_caption = [
        translate_ui(loc, "dash.home.upload_drop"),
        html.A(translate_ui(loc, "dash.home.upload_browse"), className="ta-link-emphasis"),
    ]
    return (
        hero,
        guidance,
        translate_ui(loc, "dash.home.step1_title"),
        translate_ui(loc, "dash.home.step1_intro"),
        translate_ui(loc, "dash.home.step2_title"),
        upload_caption,
        translate_ui(loc, "dash.home.btn_back"),
        translate_ui(loc, "dash.home.btn_next_preview"),
        translate_ui(loc, "dash.home.step3_title"),
        translate_ui(loc, "dash.home.btn_back"),
        translate_ui(loc, "dash.home.btn_next_map"),
        translate_ui(loc, "dash.home.step4_title"),
        translate_ui(loc, "dash.home.step4_intro"),
        translate_ui(loc, "dash.home.btn_back"),
        translate_ui(loc, "dash.home.btn_next_review"),
        translate_ui(loc, "dash.home.step5_title"),
        translate_ui(loc, "dash.home.btn_back"),
        translate_ui(loc, "dash.home.btn_next_confirm"),
        translate_ui(loc, "dash.home.step6_title"),
        translate_ui(loc, "dash.home.btn_back"),
        translate_ui(loc, "dash.home.btn_confirm_import"),
        translate_ui(loc, "dash.home.loaded_datasets_title"),
        translate_ui(loc, "dash.home.label_time_optional"),
        translate_ui(loc, "dash.home.label_sample_name"),
        translate_ui(loc, "dash.home.label_sample_mass"),
        translate_ui(loc, "dash.home.label_xrd_wavelength"),
        xrd_tube_options(loc),
        translate_ui(loc, "dash.xrd.wavelength_preset.hint"),
        translate_ui(loc, "dash.home.label_active_dataset"),
        translate_ui(loc, "dash.home.btn_remove"),
        translate_ui(loc, "dash.paste.title"),
        translate_ui(loc, "dash.paste.help"),
        translate_ui(loc, "dash.paste.queue"),
        translate_ui(loc, "dash.paste.clear"),
        translate_ui(loc, "dash.paste.pending"),
        translate_ui(loc, "dash.mapping.tube"),
        translate_ui(loc, "dash.mapping.polarity"),
        [{"label": translate_ui(loc, f"dash.mapping.{value}"), "value": value} for value in ("exo_up", "endo_up", "unknown")],
        translate_ui(loc, "dash.mapping.hint"),
        translate_ui(loc, "dash.mapping.scale"),
    )


@callback(
    Output({"type": "modality-desc", "modality": ALL}, "children"),
    Input("ui-locale", "data"),
    prevent_initial_call=False,
)
def render_home_modality_descriptions(locale_data):
    loc = _loc(locale_data)
    return [_modality_desc(loc, token).split(" - ")[0] for token in _MODALITY_OPTIONS]


@callback(
    Output("example-technique", "value"),
    Output("import-start", "className"),
    Input("url", "search"),
)
def open_example_link(search):
    technique = parse_qs((search or "").lstrip("?")).get("example", [""])[0].upper()
    if technique in TECHNIQUES:
        return technique, "import-start import-start--sample"
    return "DSC", "import-start"


@callback(
    Output("example-title", "children"),
    Output("example-jump", "children"),
    Output("example-variant", "options"),
    Output("example-source", "children"),
    Output("example-add", "children"),
    Output("example-download", "children"),
    Output("example-compare", "children"),
    Output("example-explore", "children"),
    Input("ui-locale", "data"),
)
def example_labels(locale):
    loc = _loc(locale)
    return (
        translate_ui(loc, "dash.examples.title"),
        translate_ui(loc, "dash.examples.jump"),
        [{"label": translate_ui(loc, "dash.examples.run", run=run), "value": run} for run in ("A", "B")],
        translate_ui(loc, "dash.examples.synthetic"),
        translate_ui(loc, "dash.examples.add"),
        translate_ui(loc, "dash.examples.download"),
        translate_ui(loc, "dash.examples.compare"),
        translate_ui(loc, "nav.explore"),
    )


@callback(
    Output("example-preview", "figure"),
    Output("example-caption", "children"),
    Output("example-compare", "href"),
    Input("example-technique", "value"),
    Input("example-variant", "value"),
    Input("ui-theme", "data"),
    Input("ui-locale", "data"),
)
def preview_example(technique, variant, theme, locale):
    if technique not in TECHNIQUES or variant not in ("A", "B"):
        raise dash.exceptions.PreventUpdate
    figure, caption = example_figure(technique, variant, theme, _loc(locale))
    return figure, caption, app_href(f"/compare?example={technique}")


@callback(
    Output("example-file", "data"),
    Input("example-download", "n_clicks"),
    State("example-technique", "value"),
    State("example-variant", "value"),
    prevent_initial_call=True,
)
def download_example(clicks, technique, variant):
    if not clicks or technique not in TECHNIQUES or variant not in ("A", "B"):
        raise dash.exceptions.PreventUpdate
    sample = example_run(technique, variant)
    return dcc.send_bytes(sample.csv, sample.filename)


@callback(
    Output("modality-select-status", "children", allow_duplicate=True),
    Output("home-refresh", "data", allow_duplicate=True),
    Input("example-add", "n_clicks"),
    State("project-id", "data"),
    State("example-technique", "value"),
    State("example-variant", "value"),
    State("home-refresh", "data"),
    State("ui-locale", "data"),
    running=[(Output("example-add", "disabled"), True, False)],
    prevent_initial_call=True,
)
def import_example(clicks, project_id, technique, variant, refresh, locale):
    if not clicks or technique not in TECHNIQUES or variant not in ("A", "B"):
        raise dash.exceptions.PreventUpdate
    loc = _loc(locale)
    if not project_id:
        return dbc.Alert(translate_ui(loc, "dash.home.prereq_workspace_import_body"), color="warning"), dash.no_update
    try:
        dataset = add_example(project_id, technique, variant)
    except Exception as exc:
        return dbc.Alert(translate_ui(loc, "dash.home.import_failed", error=str(exc)), color="danger"), dash.no_update
    label = "Raman" if technique == "RAMAN" else technique
    return (
        dbc.Alert(
            [
                html.Strong(translate_ui(loc, "dash.home.import_done_title", name=dataset["key"])),
                html.Div(
                    dbc.Button(translate_ui(loc, "dash.home.import_done_cta", technique=label),
                               color="primary", href=app_href(_ANALYSIS_PAGE_PATHS[technique])),
                    className="ta-import-next",
                ),
            ],
            className="example-success", color="success", dismissable=True,
        ),
        int(refresh or 0) + 1,
    )


# ---------------------------------------------------------------------------
# Step 1: Modality Selection
# ---------------------------------------------------------------------------

@callback(
    Output("import-selected-modality", "data"),
    Output("import-wizard-step", "data", allow_duplicate=True),
    Output("modality-select-status", "children"),
    Input({"type": "modality-select", "modality": ALL}, "n_clicks"),
    State({"type": "modality-select", "modality": ALL}, "id"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def select_modality(_clicks, ids, locale_data):
    loc = _loc(locale_data)
    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate
    triggered = ctx.triggered_id
    if not isinstance(triggered, dict):
        raise dash.exceptions.PreventUpdate
    modality = triggered.get("modality", "")
    if modality not in _MODALITY_OPTIONS:
        raise dash.exceptions.PreventUpdate
    status = dbc.Alert(
        translate_ui(loc, "dash.home.modality_selected", modality=modality, desc=_modality_desc(loc, modality)),
        color="success",
        dismissable=True,
    )
    return modality, 1, status


# ---------------------------------------------------------------------------
# Wizard Navigation (step visibility)
# ---------------------------------------------------------------------------

@callback(
    Output("wizard-stepper-display", "children"),
    Output("wizard-step-1", "style"),
    Output("wizard-step-2", "style"),
    Output("wizard-step-3", "style"),
    Output("wizard-step-4", "style"),
    Output("wizard-step-5", "style"),
    Output("wizard-step-6", "style"),
    Output("step2-modality-badge", "children"),
    Output("mapping-axis-label", "children"),
    Output("mapping-signal-label", "children"),
    Output("mapping-rate-label", "children"),
    Output("mapping-sheet-label", "children"),
    Input("import-wizard-step", "data"),
    Input("ui-locale", "data"),
    State("import-selected-modality", "data"),
    prevent_initial_call=False,
)
def update_wizard_visibility(step, locale_data, modality):
    loc = _loc(locale_data)
    step = int(step or 0)
    modality = modality or ""
    display = {"display": "block"}
    hidden = {"display": "none"}
    styles = [hidden] * 6
    if 0 <= step < 6:
        styles[step] = display

    stepper = stepper_indicator(_wizard_steps(loc), step)
    badge = dbc.Badge(modality, color="secondary", className="fs-6 ta-palette-badge") if modality else ""
    axis_label = _modality_axis_label(loc, modality)
    signal_label = _modality_signal_label(loc, modality)
    rate_label = translate_ui(loc, "dash.home.heating_rate_label")

    return (
        stepper,
        styles[0], styles[1], styles[2], styles[3], styles[4], styles[5],
        badge,
        axis_label,
        signal_label,
        rate_label,
        translate_ui(loc, "dash.home.sheet_label"),
    )


@callback(
    Output("mapping-time-col", "style"),
    Output("mapping-mass-col", "style"),
    Output("mapping-rate-col", "style"),
    Output("sign-convention-row", "style"),
    Output("temp-scale-confirm-row", "style"),
    Input("import-selected-modality", "data"),
    prevent_initial_call=False,
)
def show_mapping_fields_for_modality(modality):
    """Show only the mapping fields the selected technique uses."""
    fields = _MAPPING_FIELDS_BY_MODALITY.get(str(modality or "").upper(), {"time", "mass", "rate", "sign", "temp_scale"})
    return tuple(
        {} if name in fields else {"display": "none"}
        for name in ("time", "mass", "rate", "sign", "temp_scale")
    )


@callback(
    Output("import-wizard-step", "data", allow_duplicate=True),
    Input("step2-prev-btn", "n_clicks"),
    Input("step2-next-btn", "n_clicks"),
    Input("step3-prev-btn", "n_clicks"),
    Input("step3-next-btn", "n_clicks"),
    Input("step4-prev-btn", "n_clicks"),
    Input("step4-next-btn", "n_clicks"),
    Input("step5-prev-btn", "n_clicks"),
    Input("step5-next-btn", "n_clicks"),
    Input("step6-prev-btn", "n_clicks"),
    State("import-wizard-step", "data"),
    prevent_initial_call=True,
)
def navigate_wizard(c2p, c2n, c3p, c3n, c4p, c4n, c5p, c5n, c6p, step):
    ctx = dash.callback_context
    if not ctx.triggered:
        raise dash.exceptions.PreventUpdate
    step = int(step or 0)
    triggered_id = ctx.triggered_id
    step_map = {
        "step2-prev-btn": 0, "step2-next-btn": 2,
        "step3-prev-btn": 1, "step3-next-btn": 3,
        "step4-prev-btn": 2, "step4-next-btn": 4,
        "step5-prev-btn": 3, "step5-next-btn": 5,
        "step6-prev-btn": 4,
    }
    target = step_map.get(triggered_id)
    if target is None:
        raise dash.exceptions.PreventUpdate
    return target


# ---------------------------------------------------------------------------
# Step 2: File Upload
# ---------------------------------------------------------------------------

@callback(
    Output("upload-status", "children"),
    Output("pending-upload-files", "data"),
    Output("pending-file-select", "value"),
    Input("file-upload", "contents"),
    State("file-upload", "filename"),
    State("pending-upload-files", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def collect_pending_uploads(contents_list, filenames, pending_files, locale_data):
    loc = _loc(locale_data)
    if not contents_list:
        return dash.no_update, dash.no_update, dash.no_update

    pending_files = list(pending_files or [])
    existing = {item["file_name"] for item in pending_files}
    added = []
    for content, file_name in zip(contents_list, filenames):
        _, content_string = content.split(",", 1)
        if file_name in existing:
            continue
        existing.add(file_name)
        pending_files.append({"file_name": file_name, "file_base64": content_string})
        added.append(file_name)

    if not added:
        return dbc.Alert(translate_ui(loc, "dash.home.upload_queued_dup"), color="secondary", className="ta-palette-alert"), pending_files, dash.no_update

    return (
        dbc.Alert(
            translate_ui(loc, "dash.home.upload_queued_ok", files=", ".join(added)),
            color="secondary",
            dismissable=True,
            className="ta-palette-alert",
        ),
        pending_files,
        added[0],
    )


@callback(
    Output("paste-error", "children"),
    Output("paste-text", "value"),
    Output("upload-status", "children", allow_duplicate=True),
    Output("pending-upload-files", "data", allow_duplicate=True),
    Output("pending-file-select", "value", allow_duplicate=True),
    Input("paste-queue", "n_clicks"),
    Input("paste-clear", "n_clicks"),
    State("paste-text", "value"),
    State("import-selected-modality", "data"),
    State("pending-upload-files", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
    running=[(Output("paste-queue", "disabled"), True, False)],
)
def queue_paste(_add, _clear, text, modality, pending, locale):
    if dash.ctx.triggered_id == "paste-clear":
        return "", "", dash.no_update, dash.no_update, dash.no_update
    loc = _loc(locale)
    try:
        item = pasted_file(text, modality, loc)
    except ValueError as exc:
        return str(exc), dash.no_update, dash.no_update, dash.no_update, dash.no_update
    name = item["file_name"]
    items = list(pending or [])
    if not any(file["file_name"] == name for file in items):
        items.append(item)
    message = dbc.Alert(translate_ui(loc, "dash.home.upload_queued_ok", files=name), color="secondary")
    return "", "", message, items, name


@callback(
    Output("pending-file-select", "options"),
    Output("pending-file-help", "children"),
    Input("pending-upload-files", "data"),
    Input("ui-locale", "data"),
)
def pending_file_options(pending_files, locale_data):
    loc = _loc(locale_data)
    items = pending_files or []
    options = [{"label": item["file_name"], "value": item["file_name"]} for item in items]
    help_text = (
        translate_ui(loc, "dash.home.pending_help_empty")
        if not items
        else translate_ui(loc, "dash.home.pending_help_count", count=len(items))
    )
    return options, help_text


# ---------------------------------------------------------------------------
# Steps 3-4: Preview + Column Mapping (modality-aware)
# ---------------------------------------------------------------------------

@callback(
    Output("pending-import-preview", "data"),
    Output("mapping-preview-status", "children"),
    Output("mapping-preview-table", "children"),
    Output("mapping-temp-select", "options"),
    Output("mapping-temp-select", "value"),
    Output("mapping-signal-select", "options"),
    Output("mapping-signal-select", "value"),
    Output("mapping-time-select", "options"),
    Output("mapping-time-select", "value"),
    Output("mapping-sample-name", "value"),
    Output("mapping-sample-mass", "value"),
    Output("mapping-heating-rate", "value"),
    Output("mapping-xrd-wavelength", "value"),
    Output("xrd-wavelength-row", "style"),
    Input("pending-file-select", "value"),
    Input("import-selected-modality", "data"),
    Input("mapping-sheet-select", "value"),
    State("pending-upload-files", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=False,
)
def build_pending_preview(selected_file, modality, selected_sheet, pending_files, locale_data):
    loc = _loc(locale_data)
    modality = modality or ""
    empty_options = _mapping_options([], loc)
    empty_result = (
        None,
        prereq_or_empty_help(
            translate_ui(loc, "dash.home.prereq_select_file_body"),
            tone="secondary",
            title=translate_ui(loc, "dash.home.prereq_select_file_title"),
            locale=loc,
        ),
        "",
        empty_options, _NONE_VALUE,
        empty_options, _NONE_VALUE,
        empty_options, _NONE_VALUE,
        "", None, None, None,
        {"display": "none"},
    )

    if not selected_file:
        return empty_result

    pending = next((item for item in (pending_files or []) if item["file_name"] == selected_file), None)
    if pending is None:
        return empty_result

    try:
        preview = build_import_preview(
            pending["file_name"],
            pending["file_base64"],
            modality=modality or None,
            sheet_name=selected_sheet if dash.ctx.triggered_id == "mapping-sheet-select" else None,
        )
    except Exception as exc:
        return (
            None,
            dbc.Alert(translate_ui(loc, "dash.home.preview_failed", error=str(exc)), color="danger"),
            "",
            empty_options, _NONE_VALUE,
            empty_options, _NONE_VALUE,
            empty_options, _NONE_VALUE,
            "", None, None, None,
            {"display": "block" if modality == "XRD" else "none"},
        )

    guessed = preview.get("guessed_mapping") or {}
    columns = preview["columns"]
    options = _mapping_options(columns, loc)

    suggested_type = str(
        guessed.get("inferred_analysis_type")
        or guessed.get("data_type")
        or modality
        or "DSC"
    ).upper()
    if suggested_type not in set(_MODALITY_OPTIONS):
        suggested_type = modality or "DSC"

    # The original lives in the queue. Avoid re-sending a second copy with
    # every subsequent review, sheet, and confirmation callback.
    preview.pop("file_base64")
    preview_rows = preview.pop("preview_rows")
    table = dataset_table(preview_rows, columns, page_size=min(10, len(preview_rows)), table_id="raw-preview-table")

    confidence = (guessed.get("confidence") or {}).get("overall", "review")
    warnings = guessed.get("warnings") or []
    status_color = "secondary"
    status_text = translate_ui(
        loc,
        "dash.home.preview_status",
        file=preview["file_name"],
        rows=preview["row_count"],
        dtype=suggested_type,
        conf=_confidence_label(confidence, loc),
    )
    if warnings:
        status_text += translate_ui(loc, "dash.home.preview_warnings_suffix", n=len(warnings))
    status = dbc.Alert(status_text, color=status_color, className="ta-palette-alert")

    def _pick(column_name: str | None) -> str:
        return column_name if column_name in columns else _NONE_VALUE

    xrd_style = {"display": "block"} if modality == "XRD" else {"display": "none"}

    return (
        preview,
        status,
        table,
        options, _pick(guessed.get("temperature")),
        options, _pick(guessed.get("signal")),
        options, _pick(guessed.get("time")) if "time" in _MAPPING_FIELDS_BY_MODALITY.get(modality, ()) else _NONE_VALUE,
        # PR-9/PR-13: mass and heating rate stay empty until the user types
        # them; a pre-filled value would be indistinguishable from a real
        # declaration downstream (fabricated β / mass provenance).
        # The XRD wavelength shows the file-parsed value when there is one,
        # otherwise the Cu Kα1 tube default; either way import records where
        # the value came from (parsed / preset / user), so a default is never
        # mistaken for a declared measurement.
        "", None, None, preview.get("xrd_wavelength_angstrom") or wavelength_for_tube(DEFAULT_XRD_TUBE),
        xrd_style,
    )


@callback(
    Output("mapping-sheet-select", "options"),
    Output("mapping-sheet-select", "value"),
    Output("mapping-sheet-row", "style"),
    Input("pending-import-preview", "data"),
    prevent_initial_call=False,
)
def sync_sheet_picker(preview):
    """Show the worksheet picker only when the workbook has >1 sheet."""
    sheet_names = [str(name) for name in ((preview or {}).get("sheet_names") or [])]
    options = [{"label": name, "value": name} for name in sheet_names]
    value = (preview or {}).get("sheet_name")
    style = {"display": "block"} if len(sheet_names) > 1 else {"display": "none"}
    return options, value, style


def _mapping_error(preview, axis, signal, time):
    columns = preview.get("columns", [])
    roles = [axis, signal]
    if time and time != _NONE_VALUE and "time" in _MAPPING_FIELDS_BY_MODALITY.get(preview.get("modality"), ()):
        roles.append(time)
    if not all(role in columns for role in roles):
        return "dash.home.import_axis_signal_required"
    if len(set(roles)) != len(roles):
        return "dash.mapping.distinct"
    if preview.get("fixed_pair") and [axis, signal] != columns:
        return "dash.mapping.fixed"
    return None


@callback(
    Output("mapping-live", "children"),
    Output("mapping-plotted", "data"),
    Input("pending-import-preview", "data"),
    Input("mapping-temp-select", "value"),
    Input("mapping-signal-select", "value"),
    Input("mapping-time-select", "value"),
    Input("ui-theme", "data"),
    Input("ui-locale", "data"),
    State("pending-upload-files", "data"),
    prevent_initial_call=True,
)
def preview_mapping(preview, axis, signal, time, theme, locale, pending):
    if not preview:
        return None, None
    loc = _loc(locale)
    issue = _mapping_error(preview, axis, signal, time)
    if issue:
        return dbc.Alert(translate_ui(loc, issue), color="warning"), None
    name, sheet, modality = preview["file_name"], preview["sheet_name"], preview["modality"]
    item = next((file for file in pending or [] if file["file_name"] == name), None)
    if not item:
        return None, None
    try:
        frame = load_raw_preview_dataframe(name, decode_base64_content(item["file_base64"]), sheet, modality)
        data = mapped_signal(frame, axis, signal)
    except (KeyError, ValueError, TypeError) as exc:
        return dbc.Alert(translate_ui(loc, "dash.home.preview_failed", error=str(exc)), color="danger"), None
    if not data:
        return dbc.Alert(translate_ui(loc, "dash.mapping.numeric"), color="warning"), None
    data["skipped"] += preview.get("bad_lines", 0)
    return mapping_plot(data, axis, signal, modality, theme, loc), [name, sheet, modality, axis, signal, time]


# Never let a new selection advance using the previous plot while a server
# round trip is in flight. Keep a failed preview reachable for its error text.
clientside_callback(
    """
    function(name, paste, preview, modality, sheet, axis, signal, time, plotted) {
        const current = preview && preview.file_name === name && preview.modality === modality;
        const mapped = [name, sheet, modality, axis, signal, time];
        return [!name || !!(paste || '').trim(), !current,
                !current || !plotted || !mapped.every((v, i) => (v ?? null) === plotted[i]),
                !!preview?.fixed_pair, !!preview?.fixed_pair];
    }
    """,
    Output("step2-next-btn", "disabled"),
    Output("step3-next-btn", "disabled"),
    Output("step4-next-btn", "disabled"),
    Output("mapping-temp-select", "disabled"),
    Output("mapping-signal-select", "disabled"),
    Input("pending-file-select", "value"),
    Input("paste-text", "value"),
    Input("pending-import-preview", "data"),
    Input("import-selected-modality", "data"),
    Input("mapping-sheet-select", "value"),
    Input("mapping-temp-select", "value"),
    Input("mapping-signal-select", "value"),
    Input("mapping-time-select", "value"),
    Input("mapping-plotted", "data"),
)

clientside_callback(
    "() => false",
    Output("mapping-temp-scale-confirmed", "value"),
    Input("pending-import-preview", "data"),
    Input("mapping-temp-select", "value"),
    prevent_initial_call=True,
)


# ---------------------------------------------------------------------------
# Step 5: Review units/metadata
# ---------------------------------------------------------------------------

@callback(
    Output("review-unit-status", "children"),
    Output("review-metadata-summary", "children"),
    Output("review-warnings-list", "children"),
    Output("import-review-data", "data"),
    Input("import-wizard-step", "data"),
    State("pending-import-preview", "data"),
    State("import-selected-modality", "data"),
    State("mapping-temp-select", "value"),
    State("mapping-signal-select", "value"),
    State("mapping-time-select", "value"),
    State("mapping-sample-name", "value"),
    State("mapping-sample-mass", "value"),
    State("mapping-heating-rate", "value"),
    State("mapping-xrd-wavelength", "value"),
    State("ui-locale", "data"),
    prevent_initial_call=False,
)
def build_review_data(
    step, preview, modality,
    temp_col, signal_col, time_col,
    sample_name, sample_mass, heating_rate, xrd_wavelength,
    locale_data,
):
    loc = _loc(locale_data)
    step = int(step or 0)
    if step != 4:
        raise dash.exceptions.PreventUpdate

    if not preview:
        return (
            prereq_or_empty_help(
                translate_ui(loc, "dash.home.prereq_no_preview_for_review_body"),
                title=translate_ui(loc, "dash.home.title_no_data"),
                locale=loc,
            ),
            "",
            "",
            None,
        )

    guessed = preview.get("guessed_mapping") or {}
    modality = modality or ""
    confidence = (guessed.get("confidence") or {}).get("overall", "review")
    warnings = guessed.get("warnings") or []
    if "time" not in _MAPPING_FIELDS_BY_MODALITY.get(modality.upper(), {"time"}):
        time_col = None

    # Build review display
    unit_rows = []
    if temp_col and temp_col != _NONE_VALUE:
        unit_rows.append(html.Tr([html.Td(translate_ui(loc, "dash.home.review_td_axis")), html.Td(temp_col)]))
    if signal_col and signal_col != _NONE_VALUE:
        unit_rows.append(html.Tr([html.Td(translate_ui(loc, "dash.home.review_td_signal")), html.Td(signal_col)]))
    if time_col and time_col != _NONE_VALUE:
        unit_rows.append(html.Tr([html.Td(translate_ui(loc, "dash.home.review_td_time")), html.Td(time_col)]))

    unit_table = dbc.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th(translate_ui(loc, "dash.home.review_th_role")),
                        html.Th(translate_ui(loc, "dash.home.review_th_column")),
                    ]
                )
            )
        ]
        + [html.Tbody(unit_rows)],
        bordered=True,
        size="sm",
        className="mt-2",
    )

    # Suspicious unit combos via modality specs
    spec_warnings = []
    if modality:
        try:
            from core.modality_specs import check_suspicious_unit_combo
            x_unit = guessed.get("inferred_x_unit", "")
            y_unit = guessed.get("inferred_signal_unit", "")
            spec_warnings = check_suspicious_unit_combo(modality, x_unit, y_unit)
        except ImportError:
            pass

    raw_warnings = list(warnings) + list(spec_warnings)
    if modality == "XRD" and xrd_wavelength not in (None, "", 0, 0.0):
        # The wavelength picked in the mapping step answers this one.
        raw_warnings = [w for w in raw_warnings if "wavelength metadata was not found" not in str(w)]
    all_warnings = friendly_messages(raw_warnings, loc)
    warning_items = []
    if all_warnings:
        for w in all_warnings:
            warning_items.append(html.Li(w, className="text-warning"))
        warning_list = html.Ul(warning_items, className="mt-2 ta-palette-warning-list")
    else:
        warning_list = html.P(translate_ui(loc, "dash.home.no_warnings"), className="ta-palette-success-text")

    # Confidence badge
    conf_color = {"high": "success", "medium": "warning", "review": "info"}.get(confidence, "secondary")
    conf_badge = dbc.Badge(translate_ui(loc, "dash.home.confidence_badge", value=_confidence_label(confidence, loc)), color=conf_color, className="me-2")

    # Metadata summary
    meta_items = []
    meta_items.append(
        html.Tr([html.Td(translate_ui(loc, "dash.home.meta_modality")), html.Td(dbc.Badge(modality, color="secondary", className="ta-palette-badge"))])
    )
    meta_items.append(
        html.Tr(
            [
                html.Td(translate_ui(loc, "dash.home.meta_sample_name")),
                html.Td(sample_name or translate_ui(loc, "dash.home.meta_unknown")),
            ]
        )
    )
    mass_display = (
        translate_ui(loc, "dash.home.meta_mass_fmt", value=sample_mass)
        if sample_mass
        else translate_ui(loc, "dash.home.meta_not_set")
    )
    if modality in {"DSC", "TGA", "DTA"}:
        meta_items.append(html.Tr([html.Td(translate_ui(loc, "dash.home.meta_sample_mass")), html.Td(mass_display)]))
    if modality in {"DSC", "TGA", "DTA"}:
        rate_display = (
            translate_ui(loc, "dash.home.meta_rate_fmt", value=heating_rate)
            if heating_rate
            else translate_ui(loc, "dash.home.meta_not_set")
        )
        meta_items.append(html.Tr([html.Td(translate_ui(loc, "dash.home.meta_heating_rate")), html.Td(rate_display)]))
    if modality == "XRD":
        wl_display = (
            translate_ui(loc, "dash.home.meta_wavelength_fmt", value=xrd_wavelength)
            if xrd_wavelength
            else translate_ui(loc, "dash.home.meta_not_set")
        )
        meta_items.append(html.Tr([html.Td(translate_ui(loc, "dash.home.meta_wavelength")), html.Td(wl_display)]))

    meta_table = dbc.Table(
        [
            html.Thead(
                html.Tr(
                    [
                        html.Th(translate_ui(loc, "dash.home.meta_th_field")),
                        html.Th(translate_ui(loc, "dash.home.meta_th_value")),
                    ]
                )
            )
        ]
        + [html.Tbody(meta_items)],
        bordered=True,
        size="sm",
        className="mt-2",
    )

    review_data = {
        "modality": modality,
        "confidence": confidence,
        "temp_col": temp_col,
        "signal_col": signal_col,
        "time_col": time_col,
        "sample_name": sample_name,
        "sample_mass": sample_mass,
        "heating_rate": heating_rate,
        "xrd_wavelength": xrd_wavelength,
        "warnings": all_warnings,
    }

    return (
        html.Div([conf_badge, html.Span(translate_ui(loc, "dash.home.label_unit_review")), unit_table]),
        html.Div([html.Strong(translate_ui(loc, "dash.home.label_metadata_summary")), meta_table]),
        html.Div([html.Strong(translate_ui(loc, "dash.home.label_warnings_flags")), warning_list]),
        review_data,
    )


# ---------------------------------------------------------------------------
# Step 6: Validation summary
# ---------------------------------------------------------------------------

@callback(
    Output("validation-summary-status", "children"),
    Output("validation-summary-warnings", "children"),
    Output("validation-summary-details", "children"),
    Input("import-wizard-step", "data"),
    State("import-review-data", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=False,
)
def build_validation_summary(step, review_data, locale_data):
    loc = _loc(locale_data)
    step = int(step or 0)
    if step != 5:
        raise dash.exceptions.PreventUpdate

    if not review_data:
        return (
            prereq_or_empty_help(
                translate_ui(loc, "dash.home.prereq_no_review_data_body"),
                title=translate_ui(loc, "dash.home.title_no_data"),
                locale=loc,
            ),
            "",
            "",
        )

    modality = review_data.get("modality", "")
    confidence = review_data.get("confidence", "review")
    warnings = review_data.get("warnings") or []
    temp_col = review_data.get("temp_col", "")
    signal_col = review_data.get("signal_col", "")

    # Determine validation status
    has_blocking = temp_col == _NONE_VALUE or signal_col == _NONE_VALUE
    if has_blocking:
        status = "fail"
    elif confidence == "review" or any("suspicious" in w.lower() or "unusual" in w.lower() for w in warnings):
        status = "pass_with_review"
    elif warnings:
        status = "warn"
    else:
        status = "pass"

    status_badge = _validation_status_badge(status, loc)
    vt_key = f"dash.home.validation_text.{status}"
    status_text = translate_ui(loc, vt_key) if vt_key in TRANSLATIONS else ""

    status_display = html.Div(
        [
            html.H6(translate_ui(loc, "dash.home.label_import_status"), className="d-inline me-2"),
            status_badge,
            html.P(status_text, className="mt-2"),
        ],
        className="mb-3",
    )

    warning_display = ""
    if warnings:
        items = [html.Li(w, className="text-warning") for w in warnings]
        warning_display = html.Div([html.Strong(translate_ui(loc, "dash.home.label_warnings_block")), html.Ul(items, className="mt-1 ta-palette-warning-list")])

    details = html.Div(
        [
            html.Strong(translate_ui(loc, "dash.home.label_summary")),
            html.Ul(
                [
                    html.Li(translate_ui(loc, "dash.home.summary_li_technique", value=modality)),
                    html.Li(translate_ui(loc, "dash.home.summary_li_axis", value=temp_col)),
                    html.Li(translate_ui(loc, "dash.home.summary_li_signal", value=signal_col)),
                    html.Li(translate_ui(loc, "dash.home.summary_li_confidence", value=_confidence_label(confidence, loc))),
                ]
            ),
        ]
    )

    return status_display, warning_display, details


# ---------------------------------------------------------------------------
# Confirm Import
# ---------------------------------------------------------------------------

@callback(
    Output("upload-status", "children", allow_duplicate=True),
    Output("pending-upload-files", "data", allow_duplicate=True),
    Output("pending-file-select", "value", allow_duplicate=True),
    Output("home-refresh", "data", allow_duplicate=True),
    Output("import-wizard-step", "data", allow_duplicate=True),
    Output("validation-summary-status", "children", allow_duplicate=True),
    Output("modality-select-status", "children", allow_duplicate=True),
    Input("import-mapped-btn", "n_clicks"),
    State("project-id", "data"),
    State("pending-import-preview", "data"),
    State("pending-upload-files", "data"),
    State("pending-file-select", "value"),
    State("import-selected-modality", "data"),
    State("mapping-temp-select", "value"),
    State("mapping-signal-select", "value"),
    State("mapping-time-select", "value"),
    State("mapping-sample-name", "value"),
    State("mapping-sample-mass", "value"),
    State("mapping-heating-rate", "value"),
    State("mapping-xrd-wavelength", "value"),
    State("mapping-xrd-wavelength-preset", "value"),
    State("mapping-sign-convention", "value"),
    State("mapping-temp-scale-confirmed", "value"),
    State("mapping-sheet-select", "value"),
    State("home-refresh", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def import_with_mapping(
    n_clicks,
    project_id,
    preview,
    pending_files,
    selected_file,
    modality,
    temp_col,
    signal_col,
    time_col,
    sample_name,
    sample_mass,
    heating_rate,
    xrd_wavelength,
    xrd_tube,
    sign_convention,
    temp_scale_confirmed,
    sheet_name,
    refresh_value,
    locale_data,
):
    loc = _loc(locale_data)
    if not n_clicks:
        raise dash.exceptions.PreventUpdate

    if not project_id:
        feedback = prereq_or_empty_help(
            translate_ui(loc, "dash.home.prereq_workspace_import_body"),
            title=translate_ui(loc, "dash.home.prereq_workspace_import_title"),
            locale=loc,
        )
        return (
            feedback,
            dash.no_update, dash.no_update, dash.no_update, dash.no_update, feedback,
            dash.no_update,
        )

    if not preview:
        feedback = prereq_or_empty_help(
            translate_ui(loc, "dash.home.prereq_preview_required_body"),
            tone="secondary",
            title=translate_ui(loc, "dash.home.prereq_preview_required_title"),
            locale=loc,
        )
        return (
            feedback,
            dash.no_update, dash.no_update, dash.no_update, dash.no_update, feedback,
            dash.no_update,
        )

    if temp_col == _NONE_VALUE or signal_col == _NONE_VALUE:
        return (
            dbc.Alert(translate_ui(loc, "dash.home.import_axis_signal_required"), color="secondary", className="ta-palette-alert"),
            dash.no_update, dash.no_update, dash.no_update, dash.no_update,
            dbc.Alert(translate_ui(loc, "dash.home.import_axis_signal_required"), color="secondary", className="ta-palette-alert"),
            dash.no_update,
        )

    pending = next((item for item in pending_files or [] if item["file_name"] == selected_file), None)
    issue = _mapping_error(preview, temp_col, signal_col, time_col)
    if (not pending or selected_file != preview.get("file_name") or modality != preview.get("modality")
            or (sheet_name or None) != preview.get("sheet_name")):
        issue = "dash.home.import_mapping_stale"
    if issue:
        feedback = dbc.Alert(translate_ui(loc, issue), color="warning")
        return (
            feedback,
            dash.no_update, dash.no_update, dash.no_update, dash.no_update,
            feedback,
            dash.no_update,
        )

    from dash_app.api_client import dataset_import as api_dataset_import

    data_type = modality or "DSC"
    # Values from fields hidden for this technique are never sent.
    used_fields = _MAPPING_FIELDS_BY_MODALITY.get(data_type, set())
    if "mass" not in used_fields:
        sample_mass = None
    if "time" not in used_fields:
        time_col = None
    if "temp_scale" not in used_fields:
        temp_scale_confirmed = False
    declared_sign_convention = sign_convention if data_type in {"DSC", "DTA"} else None
    # Wavelength provenance: the file-parsed value stays "parsed", a kept or
    # picked tube line is "preset", anything typed by hand is "user".
    xrd_wavelength_value = None
    xrd_wavelength_source = None
    if data_type == "XRD" and xrd_wavelength not in (None, "", 0, 0.0):
        try:
            xrd_wavelength_value = float(xrd_wavelength)
        except (TypeError, ValueError):
            xrd_wavelength_value = None
        if xrd_wavelength_value is not None:
            xrd_wavelength_source = resolve_wavelength_source(
                xrd_wavelength_value,
                tube=xrd_tube,
                parsed=(preview or {}).get("xrd_wavelength_angstrom"),
            )
    metadata = {
        "sample_name": (sample_name or "").strip(),
        "sample_mass": float(sample_mass) if sample_mass not in (None, "", 0, 0.0) else None,
        "heating_rate": float(heating_rate) if data_type not in {"XRD", "FTIR", "RAMAN"} and heating_rate not in (None, "", 0, 0.0) else None,
        # PR-9: provenance. Only an explicitly entered rate is trusted for
        # dimensional conversion.
        "heating_rate_source": (
            "user"
            if data_type not in {"XRD", "FTIR", "RAMAN"}
            and heating_rate not in (None, "", 0, 0.0)
            else "missing"
        ),
        "xrd_wavelength_angstrom": xrd_wavelength_value,
        "xrd_wavelength_source": xrd_wavelength_source,
        # PR-10: explicit user confirmation releases the K-vs-°C scale gate.
        "temperature_scale_confirmed": bool(temp_scale_confirmed),
    }
    if pending.get("source") == "paste":
        metadata["input_source"] = "paste"
    column_mapping = {
        "temperature": temp_col,
        "signal": signal_col,
    }
    if time_col and time_col != _NONE_VALUE:
        column_mapping["time"] = time_col

    try:
        result = api_dataset_import(
            project_id,
            preview["file_name"],
            pending["file_base64"],
            data_type=data_type,
            column_mapping=column_mapping,
            metadata=metadata,
            sign_convention=declared_sign_convention,
            sheet_name=sheet_name or None,
        )
    except Exception as exc:
        exc_msg = str(exc)
        hint = ""
        if "thermal-analysis bounds" in exc_msg or "Temperature range" in exc_msg:
            hint = translate_ui(loc, "dash.home.import_hint_wavenumber")
        elif "strictly increasing" in exc_msg:
            hint = translate_ui(loc, "dash.home.import_hint_monotonic")
        elif "Kelvin" in exc_msg or "temperature unit" in exc_msg.lower():
            hint = (
                " If the values really are in the recorded scale, tick the "
                "temperature-scale confirmation in the mapping step and import again."
            )
        return (
            dbc.Alert(translate_ui(loc, "dash.home.import_failed", error=exc_msg) + hint, color="danger", dismissable=True),
            dash.no_update, dash.no_update, dash.no_update, dash.no_update,
            dbc.Alert(translate_ui(loc, "dash.home.import_failed", error=exc_msg) + hint, color="danger", dismissable=True),
            dash.no_update,
        )

    remaining = [item for item in (pending_files or []) if item["file_name"] != selected_file]
    next_selected = remaining[0]["file_name"] if remaining else None
    ds = result.get("dataset", {})
    technique = str(ds.get("data_type") or data_type).upper()
    technique_label = "Raman" if technique == "RAMAN" else technique
    alert_children = [
        html.Strong(
            translate_ui(loc, "dash.home.import_done_title", name=ds.get("display_name", preview["file_name"])),
            className="d-block",
        ),
        html.Span(translate_ui(loc, "dash.home.import_done_next", technique=technique_label)),
    ]
    # PR-13: import warnings (dropped rows, mojibake, default sheet, ...)
    # are provenance the user must see, not a silent side channel — shown
    # here in plain language; the recorded English text stays on the dataset.
    notes = friendly_messages(ds.get("import_warnings") or [], loc)
    if data_type == "XRD" and xrd_wavelength_value is not None and xrd_wavelength_source != "parsed":
        notes.insert(0, translate_ui(loc, "dash.home.import_wavelength_assumed", value=f"{xrd_wavelength_value:g}"))
    if notes:
        alert_children.append(html.Div(translate_ui(loc, "dash.home.import_done_notes"), className="small mt-2"))
        alert_children.append(html.Ul([html.Li(item) for item in notes[:5]], className="mb-0 small"))
        if len(notes) > 5:
            alert_children.append(
                html.Small(
                    translate_ui(loc, "dash.home.import_warnings_more", n=len(notes) - 5),
                    className="text-muted",
                )
            )
    # No component id: this alert is rendered into three status slots.
    if technique in _ANALYSIS_PAGE_PATHS:
        alert_children.append(
            html.Div(
                dbc.Button(
                    translate_ui(loc, "dash.home.import_done_cta", technique=technique_label),
                    href=app_href(_ANALYSIS_PAGE_PATHS[technique]),
                    color="primary",
                ),
                className="ta-import-next",
            )
        )
    success_alert = dbc.Alert(
        alert_children,
        color="success",
        dismissable=True,
        className="ta-palette-alert",
    )
    return (
        success_alert,
        remaining,
        next_selected,
        int(refresh_value or 0) + 1,
        0,  # Reset wizard to step 0
        success_alert,
        success_alert,
    )


# ---------------------------------------------------------------------------
# Loaded Datasets Panel
# ---------------------------------------------------------------------------

@callback(
    Output("import-metrics", "children"),
    Output("datasets-table", "children"),
    Output("active-dataset-select", "options"),
    Output("active-dataset-select", "value"),
    Input("project-id", "data"),
    Input("home-refresh", "data"),
    Input("ui-theme", "data"),
    Input("ui-locale", "data"),
    prevent_initial_call=False,
)
def load_workspace_datasets(project_id, _refresh, _ui_theme, locale_data):
    loc = _loc(locale_data)
    if not project_id:
        return (
            "",
            prereq_or_empty_help(
                translate_ui(loc, "dash.home.prereq_workspace_import_body"),
                title=translate_ui(loc, "dash.home.prereq_workspace_import_title"),
                locale=loc,
            ),
            [],
            None,
        )

    from dash_app.api_client import workspace_datasets

    try:
        payload = workspace_datasets(project_id)
    except Exception as exc:
        error = html.P([translate_ui(loc, "dash.home.error_prefix"), " ", str(exc)], className="text-danger")
        return "", error, [], None

    datasets = payload.get("datasets", [])
    if not datasets:
        return (
            _build_metrics([], loc),
            prereq_or_empty_help(
                translate_ui(loc, "dash.home.prereq_no_datasets_body"),
                tone="secondary",
                title=translate_ui(loc, "dash.home.prereq_no_datasets_title"),
                locale=loc,
            ),
            [],
            None,
        )

    rows = [
        {
            "key": item.get("key"),
            "display_name": item.get("display_name"),
            "data_type": item.get("data_type"),
            "vendor": item.get("vendor"),
            "sample_name": item.get("sample_name"),
            "points": item.get("points"),
            "validation_status": dataset_status_label(item.get("validation_status"), loc),
        }
        for item in datasets
    ]
    columns = ["display_name", "data_type", "sample_name", "points", "validation_status", "vendor", "key"]
    table = dataset_table(
        rows,
        columns,
        table_id="datasets-summary-table",
        column_labels={column: translate_ui(loc, f"dash.home.datasets_col.{column}") for column in columns},
    )
    options = [{"label": item.get("display_name", item.get("key")), "value": item.get("key")} for item in datasets]
    return _build_metrics(datasets, loc), table, options, payload.get("active_dataset")


@callback(
    Output("home-refresh", "data", allow_duplicate=True),
    Input("active-dataset-select", "value"),
    State("project-id", "data"),
    State("home-refresh", "data"),
    prevent_initial_call=True,
)
def set_active_dataset(dataset_key, project_id, refresh_value):
    if not dataset_key or not project_id:
        raise dash.exceptions.PreventUpdate
    from dash_app.api_client import workspace_set_active_dataset

    workspace_set_active_dataset(project_id, dataset_key)
    return int(refresh_value or 0) + 1


@callback(
    Output("dataset-action-status", "children"),
    Output("home-refresh", "data", allow_duplicate=True),
    Input("remove-dataset-btn", "n_clicks"),
    State("active-dataset-select", "value"),
    State("project-id", "data"),
    State("home-refresh", "data"),
    State("ui-locale", "data"),
    prevent_initial_call=True,
)
def remove_dataset(n_clicks, dataset_key, project_id, refresh_value, locale_data):
    loc = _loc(locale_data)
    if not n_clicks or not dataset_key or not project_id:
        raise dash.exceptions.PreventUpdate

    from dash_app.api_client import workspace_delete_dataset

    try:
        workspace_delete_dataset(project_id, dataset_key)
    except Exception as exc:
        return dbc.Alert(translate_ui(loc, "dash.home.remove_fail", error=str(exc)), color="danger"), dash.no_update
    return dbc.Alert(translate_ui(loc, "dash.home.remove_ok", key=dataset_key), color="warning"), int(refresh_value or 0) + 1


@callback(
    Output("dataset-detail-panel", "children"),
    Input("project-id", "data"),
    Input("active-dataset-select", "value"),
    Input("home-refresh", "data"),
    Input("ui-theme", "data"),
    Input("ui-locale", "data"),
    prevent_initial_call=False,
)
def load_active_dataset_detail(project_id, dataset_key, _refresh, ui_theme, locale_data):
    loc = _loc(locale_data)
    if not project_id:
        return prereq_or_empty_help(
            translate_ui(loc, "dash.home.prereq_workspace_detail_body"),
            title=translate_ui(loc, "dash.home.prereq_workspace_import_title"),
            locale=loc,
        )
    if not dataset_key:
        return prereq_or_empty_help(
            translate_ui(loc, "dash.home.prereq_select_dataset_body"),
            tone="secondary",
            title=translate_ui(loc, "dash.home.prereq_select_dataset_title"),
            locale=loc,
        )

    from dash_app.api_client import workspace_dataset_data, workspace_dataset_detail

    try:
        detail = workspace_dataset_detail(project_id, dataset_key)
        data_payload = workspace_dataset_data(project_id, dataset_key)
    except Exception as exc:
        return html.P([translate_ui(loc, "dash.home.error_prefix"), " ", str(exc)], className="text-danger")

    rows = data_payload.get("rows", [])
    columns = data_payload.get("columns", [])
    preview_rows = rows[:10]

    return html.Div(
        [
            html.H5(detail.get("dataset", {}).get("display_name", dataset_key), className="mb-3"),
            metric_cards(detail),
            dbc.Accordion(
                [
                    dbc.AccordionItem(metadata_list(detail), title=translate_ui(loc, "dash.home.detail_metadata")),
                    dbc.AccordionItem(original_columns_list(detail), title=translate_ui(loc, "dash.home.detail_columns")),
                    dbc.AccordionItem(
                        dataset_table(preview_rows, columns, page_size=min(10, len(preview_rows) or 1), table_id="active-dataset-table"),
                        title=translate_ui(loc, "dash.home.detail_preview"),
                    ),
                    dbc.AccordionItem(stats_table(rows, columns), title=translate_ui(loc, "dash.home.detail_stats")),
                ],
                start_collapsed=True,
                always_open=True,
                className="mb-3",
            ),
            html.H6(translate_ui(loc, "dash.home.detail_quick_view"), className="mb-2"),
            html.Div(quick_plot(rows, detail, ui_theme=ui_theme), className="ms-figure-host"),
        ]
    )


@callback(
    Output("mapping-xrd-wavelength", "value", allow_duplicate=True),
    Output("mapping-xrd-wavelength-preset", "value"),
    Input("mapping-xrd-wavelength-preset", "value"),
    Input("mapping-xrd-wavelength", "value"),
    prevent_initial_call=True,
)
def sync_mapping_xrd_tube(tube, value):
    """Picking a tube fills its Kα1 line; typing a value selects the matching tube or Custom."""
    if dash.ctx.triggered_id == "mapping-xrd-wavelength-preset":
        preset = wavelength_for_tube(tube)
        return (preset if preset is not None else dash.no_update), dash.no_update
    return dash.no_update, tube_for_wavelength(value)
