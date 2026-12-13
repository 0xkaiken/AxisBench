"""Saved-method downloads and read-only reproducibility checks for the six analysis pages."""

from __future__ import annotations

import json
import re
from urllib.parse import quote

import dash_bootstrap_components as dbc
import httpx
from dash import MATCH, Dash, Input, Output, State, dcc, html
from dash.exceptions import PreventUpdate

from core.axis_labels import canonical_unit_label
from core.recipe import recipe_json
from dash_app import api_client
from dash_app.i18n import t


def method_download(record: dict, loc: str, *, check: bool = False) -> html.A:
    # Neither download may read from the editable draft or a newer template.
    payload = json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) if check else recipe_json(record)
    stem = re.sub(r"[^\w.-]+", "_", str(record.get("dataset_key") or "axisbench"))[:100]
    kind = "check" if check else "recipe"
    label = t(loc, "dash.check.download" if check else "dash.method.download")
    return html.A(
        [html.I(className="bi bi-download", **{"aria-hidden": "true"}), label],
        download=f"{stem}.{kind}.json",
        href="data:application/json;charset=utf-8," + quote(payload),
        className=f"{kind}-download",
    )


def _catalog(info: dict, loc: str) -> str:
    def label(value: str) -> str:
        key = f"dash.check.library.{value}"
        text = t(loc, key)
        return text if text != key else value.replace("_", " ")

    source = label(str(info.get("library_result_source") or "unknown"))
    mode = info.get("library_access_mode")
    return f"{source} ({label(str(mode))})" if mode else source


def recorded_library(processing: dict, recipe: dict | None, loc: str) -> html.Div | None:
    if processing.get("analysis_type") not in {"FTIR", "RAMAN", "XRD"}:
        return None
    # Old recipes predate the library snapshot; use that result's own context.
    info = (recipe or {}).get("reference_library") or processing.get("method_context") or {}
    return html.Div([
        html.Strong(t(loc, "dash.check.recorded_library", name=_catalog(info, loc))),
        html.P(t(loc, "dash.check.rank_hint")),
    ], className="method-library")


def recipe_check(result_id: str, processing: dict, loc: str) -> html.Div:
    run = str((processing.get("method_context") or {}).get("batch_run_id") or "")
    # A file can be reanalyzed under the same result ID. A late response
    # must target the original execution, not the new method on screen.
    scope = {"result": result_id, "run": run, "locale": loc}
    return html.Div([
        html.Div([
            dbc.Button(
                [html.I(className="bi bi-arrow-repeat me-2", **{"aria-hidden": "true"}), t(loc, "dash.check.run")],
                id={"type": "verify-recipe", **scope}, color="secondary", size="sm", n_clicks=0,
            ),
            html.Span(t(loc, "dash.check.hint")),
        ], className="recipe-check-action"),
        dcc.Loading(
            html.Div(id={"type": "recipe-evidence", **scope}, role="status", className="recipe-evidence"),
            custom_spinner=html.Span(t(loc, "dash.check.busy"), role="status", className="recipe-check-busy"),
            show_initially=False,
        ),
    ], key=f"{result_id}:{run}:{loc}", className="recipe-check")


def _basis_value(key: str, value, loc: str) -> str:
    if value in (None, "", "unknown", "unspecified", "not recorded"):
        return t(loc, "dash.home.meta_unknown")
    if key.endswith("_unit"):
        return value if value == "%T" else canonical_unit_label(value)
    formats = {
        "sample_mass": "dash.home.meta_mass_fmt", "heating_rate": "dash.home.meta_rate_fmt",
        "xrd_wavelength_angstrom": "dash.home.meta_wavelength_fmt",
    }
    return t(loc, formats[key], value=value) if key in formats else str(value).replace("_", " ")


_FIELD_LABELS = {
    "min_mass_loss": "dash.analysis.tga.processing.step.min_mass",
    "window_celsius": "dash.analysis.tga.processing.smooth.window_c",
    "polyorder": "dash.analysis.tga.processing.smooth.polyorder",
    "window_deg": "dash.analysis.xrd.smoothing.window",
    "smoothing_window_deg": "dash.analysis.xrd.baseline.smoothing_window",
    "distance_deg": "dash.analysis.xrd.peak.distance",
    "xrd_wavelength_angstrom": "dash.home.label_xrd_wavelength",
    "laser_wavelength_nm": "dash.analysis.raman.depth.laser_wavelength",
    "tga_unit_mode_declared": "dash.analysis.metric.tga_unit_mode",
    "workflow_template_id": "dash.compare.batch_label_template",
    "method": "dash.analysis.jump.method",
    "axis_unit": "dash.check.axis",
    "signal_unit": "dash.check.signal",
    "sample_mass": "dash.home.meta_sample_mass",
    "heating_rate": "dash.home.meta_heating_rate",
    "xrd_axis_unit": "dash.check.diffraction_axis",
    "smoothed": "dash.compare.basis.smoothed",
    "corrected": "dash.compare.basis.corrected",
    "baseline": "dash.method.baseline",
    "dtg_per_min": "dash.method.dtg_per_min",
}


def _field_label(path: str, loc: str) -> str:
    # Keep the unabridged path in the JSON. On the page use the same names
    # and units as the controls, including the step for ambiguous settings.
    field = path.removeprefix("parameters.").removeprefix("method_context.")
    section = ""
    if field.startswith(("signal_pipeline.", "analysis_steps.")):
        step, _, field = field.partition(".")[2].partition(".")
        step_key = f"dash.method.{step}"
        section = t(loc, step_key)
        if section == step_key:
            section = step.replace("_", " ")
        if not field:
            return section
    if path == "xrd_wavelength_angstrom":
        return t(loc, "dash.home.meta_wavelength")
    key = _FIELD_LABELS.get(field, f"dash.check.field.{field}")
    label = t(loc, key)
    if label == key:
        label = field.replace("_", " ").replace(".", " / ")
    return f"{section}: {label}" if section else label


def _method_evidence(differences: list, loc: str) -> list:
    if not differences:
        return []

    def value(diff, side):
        if diff["status"] == f"missing_{side}":
            return t(loc, "dash.check.missing_setting")
        return json.dumps(diff[side], ensure_ascii=False, sort_keys=True)

    rows = []
    for diff in differences:
        rows.append(html.Div([
            html.Dt(_field_label(diff["path"], loc), title=diff["path"]),
            html.Dd(t(loc, "dash.check.method_values", saved=value(diff, "left"), recipe=value(diff, "right"))),
        ]))
    return [
        html.Strong([html.I(className="bi bi-exclamation-triangle me-2", **{"aria-hidden": "true"}),
                     t(loc, "dash.check.method_changed")]),
        html.Dl(rows),
    ]


def _basis_evidence(report: dict, loc: str) -> list:
    basis = report.get("measurement_basis") or {}
    before, now = basis.get("recorded", {}), basis.get("local", {})
    if report["measurement_status"] == "exact":
        return [html.P([
            html.Span(f"{_field_label(key, loc)}: {_basis_value(key, before[key], loc)}")
            for key in ("axis_unit", "signal_unit", "xrd_wavelength_angstrom") if before.get(key)
        ], className="recipe-counts")]

    rows = []
    for key in report["changed_fields"]:
        label = _field_label(key, loc)
        if key in before and key in now:
            detail = t(loc, "dash.check.was_now", before=_basis_value(key, before[key], loc),
                       now=_basis_value(key, now[key], loc))
        elif index := report["first_different_sample"].get(key):
            detail = t(loc, "dash.check.first_difference", index=index)
        else:
            detail = t(loc, "dash.check.changed")
        rows.append(html.Div([html.Dt(label), html.Dd(detail)]))
    return [html.Dl(rows)] if rows else []


def _evidence(report: dict, loc: str) -> html.Div:
    status = report["measurement_status"]
    event = "steps" if report["analysis_type"] == "TGA" else "peaks"
    icon = "check2-circle" if status == "exact" else "exclamation-triangle"
    children = [
        *_method_evidence(report["method_differences"], loc),
        html.Strong([
            html.I(className=f"bi bi-{icon} me-2", **{"aria-hidden": "true"}),
            t(loc, f"dash.check.{status}"),
        ]),
        html.P([
            html.Span(f"{t(loc, 'dash.check.positions')}: {report['sample_count']}"),
            html.Span(f"{t(loc, 'dash.check.curves')}: {len(report['curve_names'])}"),
            html.Span(f"{t(loc, f'dash.check.{event}')}: {report['event_count']}"),
        ], className="recipe-counts"),
    ]
    children.extend(_basis_evidence(report, loc))
    if report["unavailable_fields"]:
        names = ", ".join(_field_label(field, loc) for field in report["unavailable_fields"])
        children.append(html.P(t(loc, "dash.check.unavailable_fields", names=names)))
    if library := report.get("library"):
        verdict = {True: "same", False: "changed", None: "missing"}[library["rankings_equal"]]
        children.extend([
            html.Strong(t(loc, "dash.check.local_library", name=_catalog(library["local"], loc))),
            html.P(t(loc, f"dash.check.ranking_{verdict}")),
        ])
    children.append(method_download(report, loc, check=True))
    return html.Div(children, className=f"recipe-verdict is-{report['status']}")


def register_recipe_check(app: Dash) -> None:
    scope = {"result": MATCH, "run": MATCH, "locale": MATCH}

    @app.callback(
        Output({"type": "recipe-evidence", **scope}, "children"),
        Input({"type": "verify-recipe", **scope}, "n_clicks"),
        State({"type": "verify-recipe", **scope}, "id"),
        State("project-id", "data"),
        prevent_initial_call=True,
    )
    def verify(n_clicks, target, project_id):
        if not n_clicks or not project_id:
            raise PreventUpdate
        loc = target["locale"]
        try:
            report = api_client.result_verify(project_id, target["result"])
        except httpx.HTTPStatusError as exc:
            message = {400: "invalid", 404: "refresh", 409: "input_changed"}.get(exc.response.status_code, "failed")
            return dbc.Alert(t(loc, f"dash.check.{message}"), color="warning")
        except httpx.RequestError:
            return dbc.Alert(t(loc, "dash.check.failed"), color="warning")
        if report["batch_run_id"] != target["run"] or report["result_id"] != target["result"]:
            return dbc.Alert(t(loc, "dash.check.refresh"), color="warning")
        return _evidence(report, loc)
