"""Report figures follow the theme chosen for the report, not the app theme at capture time.

A result figure is stored as a PNG of what the user saw, so a figure captured
while the app was dark used to land dark in every report. The capture now also
stores the other theme, and the report picks by ``figure_theme``.

Checked failure modes:

* a figure captured in the dark app is embedded dark in a light report (the
  reported bug), or the dark report gets the light image;
* the stored "light" variant still has a dark background, or its main curve is
  drawn in ink that vanishes on white;
* the matplotlib fallback, which ignores the theme, is stored as a themed variant;
* a figure that is replaced keeps the variant of the figure it replaced, so the
  report shows an older run;
* variant PNGs show up as extra figures (project figure count, result figure
  list, a second image in the report);
* a figure stored before variants existed breaks the export instead of being
  embedded as captured and reported back;
* a saved project loses its variants.
"""

from __future__ import annotations

import base64
import io

import plotly.graph_objects as go
import plotly.io as pio
import pytest
from fastapi.testclient import TestClient

import core.figure_render as figure_render
from backend.exports import _selected_figures
from core.figure_layout import contrast_ratio, prepare_for_export
from core.figure_render import png_tone, render_plotly_figure_png, stored_figure_for_theme, theme_variant_key
from core.plotting import apply_materialscope_plot_theme
from dash_app.components.analysis_page import render_theme_variant_pngs
from dash_app.components.figure_artifacts import figure_in_other_theme, prepare_result_graph_figure
from dash_app.server import create_combined_app
from synthetic_samples import sample_for

LABEL = "XRD Analysis - calcite.csv"
INK = {"light": "#1C1A1A", "dark": "#EEEDEA"}


def _solid_png(rgb: tuple[int, int, int]) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (64, 40), rgb).save(buffer, format="PNG")
    return buffer.getvalue()


DARK_PNG = _solid_png((26, 25, 23))
LIGHT_PNG = _solid_png((255, 255, 255))


def _captured_figure(app_theme: str) -> go.Figure:
    """A result figure as the capture callbacks receive it: built for the app theme, then JSON."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[10, 20, 30, 40], y=[5, 2600, 240, 30], mode="lines", name="Corrected",
                             line={"color": INK[app_theme], "width": 2}))
    fig.add_trace(go.Scatter(x=[20], y=[2600], mode="markers", name="Peaks", marker={"color": "#D97706"}))
    apply_materialscope_plot_theme(fig, {}, theme=app_theme, title="XRD Primary Diffractogram")
    return go.Figure(prepare_result_graph_figure(fig).to_plotly_json())


def _kaleido_works() -> bool:
    try:
        return pio.to_image(go.Figure(go.Scatter(x=[0, 1], y=[0, 1])), format="png", width=64, height=64)[:4] == b"\x89PNG"
    except Exception:
        return False


@pytest.mark.parametrize("app_theme", ["dark", "light"])
def test_other_theme_figure_swaps_background_and_keeps_the_main_curve_readable(app_theme):
    other = "light" if app_theme == "dark" else "dark"
    fig = _captured_figure(app_theme)

    theme, twin = figure_in_other_theme(fig)

    assert theme == other
    from core.plotting import PLOT_THEME

    assert str(twin.layout.paper_bgcolor).lower() == PLOT_THEME[other]["paper_bg"].lower()
    # The page drew the curve in the app theme's ink; on the other background it is that theme's ink.
    assert str(twin.data[0].line.color).lower() == INK[other].lower()
    background = tuple(int(PLOT_THEME[other]["plot_bg"][i:i + 2], 16) for i in (1, 3, 5))
    curve = tuple(int(str(twin.data[0].line.color)[i:i + 2], 16) for i in (1, 3, 5))
    assert contrast_ratio(curve, background) >= 7
    # The accent the page chose for both themes is left alone, and the source figure is untouched.
    assert str(twin.data[1].marker.color).upper() == "#D97706"
    assert str(fig.data[0].line.color).lower() == INK[app_theme].lower()


def test_figure_without_a_recorded_variant_has_no_other_theme():
    assert figure_in_other_theme(go.Figure(go.Scatter(x=[1, 2], y=[1, 2]))) is None
    assert render_theme_variant_pngs(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])), width=400, height=300) == {}


def test_matplotlib_fallback_is_not_stored_as_a_themed_variant(monkeypatch):
    monkeypatch.setenv(figure_render._FORCE_MPL_FALLBACK_ENV, "1")
    fig = _captured_figure("dark")

    png_bytes, render_meta = render_plotly_figure_png(fig, width=600, height=400)
    assert png_bytes and render_meta == "matplotlib_fallback"
    assert render_theme_variant_pngs(fig, width=600, height=400) == {}


def test_rendered_variant_of_a_dark_capture_is_a_light_image(monkeypatch):
    monkeypatch.delenv(figure_render._FORCE_MPL_FALLBACK_ENV, raising=False)
    if not _kaleido_works():
        pytest.skip("Kaleido cannot export here (no Chrome/Chromium).")
    fig, width, height = prepare_for_export(_captured_figure("dark"))

    on_screen, render_meta = render_plotly_figure_png(fig, width=width, height=height, scale=1)
    variants = render_theme_variant_pngs(fig, width=width, height=height)

    assert render_meta is None
    assert png_tone(on_screen) == "dark"
    assert list(variants) == ["light"]
    assert png_tone(variants["light"]) == "light"


def test_stored_figure_selection_by_theme():
    captured_dark = {LABEL: DARK_PNG, theme_variant_key(LABEL, "light"): LIGHT_PNG}
    assert stored_figure_for_theme(captured_dark, LABEL, "light") == (LIGHT_PNG, True)
    assert stored_figure_for_theme(captured_dark, LABEL, "dark") == (DARK_PNG, True)

    captured_light = {LABEL: LIGHT_PNG, theme_variant_key(LABEL, "dark"): DARK_PNG}
    assert stored_figure_for_theme(captured_light, LABEL, "light") == (LIGHT_PNG, True)
    assert stored_figure_for_theme(captured_light, LABEL, "dark") == (DARK_PNG, True)

    # Stored before variants existed: embedded as captured, flagged when it is the other theme.
    assert stored_figure_for_theme({LABEL: DARK_PNG}, LABEL, "light") == (DARK_PNG, False)
    assert stored_figure_for_theme({LABEL: LIGHT_PNG}, LABEL, "light") == (LIGHT_PNG, True)
    assert stored_figure_for_theme({LABEL: b"not a png"}, LABEL, "light") == (b"not a png", True)
    assert stored_figure_for_theme({}, LABEL, "light") == (None, False)


def test_report_figures_default_to_light_and_never_add_the_variant_as_a_second_figure():
    results = {"r1": {"id": "r1", "artifacts": {"figure_keys": [LABEL], "report_figure_key": LABEL}}}
    state = {"figures": {LABEL: DARK_PNG, theme_variant_key(LABEL, "light"): LIGHT_PNG}}

    assert _selected_figures(state, results, include_figures=True) == ({LABEL: LIGHT_PNG}, [])
    assert _selected_figures(state, results, include_figures=True, figure_theme="dark") == ({LABEL: DARK_PNG}, [])
    assert _selected_figures(state, results, include_figures=True, figure_theme="bogus") == ({LABEL: LIGHT_PNG}, [])
    assert _selected_figures(state, results, include_figures=False, figure_theme="dark") == (None, [])

    legacy = {"figures": {LABEL: DARK_PNG}}
    assert _selected_figures(legacy, results, include_figures=True, figure_theme="light") == ({LABEL: DARK_PNG}, [LABEL])


def _report_image_tones(pdf_base64: str) -> list[str | None]:
    pypdf = pytest.importorskip("pypdf")
    reader = pypdf.PdfReader(io.BytesIO(base64.b64decode(pdf_base64)))
    return [png_tone(image.data) for page in reader.pages for image in page.images]


def test_report_export_embeds_the_figure_in_the_requested_theme():
    """End to end through the API: capture in the dark app, export light and dark reports."""
    pytest.importorskip("reportlab")
    client = TestClient(create_combined_app())
    project_id = client.post("/workspace/new").json()["project_id"]
    sample_path, _ = sample_for("DSC")
    imported = client.post(
        "/dataset/import",
        json={
            "project_id": project_id,
            "file_name": sample_path.name,
            "file_base64": base64.b64encode(sample_path.read_bytes()).decode("ascii"),
            "data_type": "DTA",
        },
    )
    assert imported.status_code == 200, imported.text
    dataset_key = imported.json()["dataset"]["key"]
    run = client.post(
        "/analysis/run",
        json={"project_id": project_id, "dataset_key": dataset_key, "analysis_type": "DTA",
              "workflow_template_id": "dta.general"},
    )
    assert run.status_code == 200, run.text
    result_id = run.json()["result_id"]
    label = f"DTA Analysis - {dataset_key}"

    def register(png: bytes, variants: dict[str, bytes] | None, *, target=result_id):
        body = {"figure_png_base64": base64.b64encode(png).decode("ascii"), "figure_label": label, "replace": True}
        if variants is not None:
            body["theme_variants"] = {k: base64.b64encode(v).decode("ascii") for k, v in variants.items()}
        response = client.post(f"/workspace/{project_id}/results/{target}/figure", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    def export(theme: str | None) -> dict:
        body = {"selected_result_ids": [result_id], "include_figures": True}
        if theme is not None:
            body["figure_theme"] = theme
        response = client.post(f"/workspace/{project_id}/exports/report-pdf", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    figure_count = client.get(f"/workspace/{project_id}").json()["summary"]["figure_count"]

    # Captured while the app was dark; "bogus" is not a theme and must be ignored.
    registered = register(DARK_PNG, {"light": LIGHT_PNG, "bogus": LIGHT_PNG})
    assert registered["figure_keys"] == [label]
    assert client.get(f"/workspace/{project_id}").json()["summary"]["figure_count"] == figure_count

    for theme, tone in ((None, "light"), ("light", "light"), ("dark", "dark")):
        exported = export(theme)
        assert _report_image_tones(exported["artifact_base64"]) == [tone], theme
        assert exported["figure_theme_fallbacks"] == []

    shown = client.get(f"/workspace/{project_id}/results/{result_id}/figure", params={"figure_key": label})
    assert shown.content == DARK_PNG

    # A replay has its own report, even though Plot Studio sends the same
    # dataset-based label when the user later chooses "Use in report".
    base = f"/workspace/{project_id}/results"
    replay = client.post(f"{base}/{result_id}/replay", json={})
    assert replay.status_code == 200, replay.text
    replay_id = replay.json()["result_id"]
    replay_label = client.get(f"{base}/{replay_id}").json()["figure_artifacts"]["report_figure_key"]
    assert replay_label and replay_label != label
    assert register(LIGHT_PNG, None, target=replay_id)["figure_key"] == replay_label
    assert client.get(f"{base}/{replay_id}/figure", params={"figure_key": replay_label}).content == LIGHT_PNG
    assert client.get(f"{base}/{result_id}/figure", params={"figure_key": label}).content == DARK_PNG
    assert _report_image_tones(export("light")["artifact_base64"]) == ["light"]

    # Replaced by a capture without a variant: the old light image must not survive.
    register(DARK_PNG, None)
    exported = export("light")
    assert _report_image_tones(exported["artifact_base64"]) == ["dark"]
    assert exported["figure_theme_fallbacks"] == [label]


def test_saved_project_keeps_theme_variants():
    from core.project_io import load_project_archive, save_project_archive

    state = {
        "datasets": {},
        "results": {},
        "figures": {LABEL: DARK_PNG, theme_variant_key(LABEL, "light"): LIGHT_PNG},
    }
    restored = load_project_archive(io.BytesIO(save_project_archive(state)))

    assert restored["figures"] == state["figures"]
