"""Result figures: collision-free labels on every modality, and the plot studio tools.

Failure modes this guards against:

* data labels, guide captions (onset/endset) or the legend drawn on top of each
  other, or pushed outside the plot frame;
* a studio edit (text, arrow) that undo/redo cannot step through exactly once;
* studio edits that are visible on screen but missing from the registered
  report figure (the Dash figure prop not kept in sync);
* the export dialog failing to produce an image.

Artifacts: per-modality label geometry JSON + figure screenshot, and for the
studio flow the history trace, the exported PNG and the report figure PNG.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

import pytest
from e2e_helpers import import_via_wizard, login, run_analysis

_TESTS_DIR = Path(__file__).resolve().parents[1]
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from synthetic_samples import _SAMPLE_BUILDERS  # noqa: E402

_CASES = [("DSC", "dsc"), ("TGA", "tga"), ("DTA", "dta"), ("FTIR", "ftir"), ("RAMAN", "raman"), ("XRD", "xrd")]

# Visible text boxes (annotations + legend) in graph pixels, measured from the DOM.
_GEOMETRY_JS = """sel => {
  const gd = document.querySelector(sel);
  const root = gd.getBoundingClientRect();
  const s = gd._fullLayout._size;
  const box = r => [r.left - root.left, r.top - root.top, r.right - root.left, r.bottom - root.top].map(v => Math.round(v * 10) / 10);
  const anns = gd.layout.annotations || [];
  const texts = [];
  gd.querySelectorAll('g.annotation').forEach(node => {
    const a = anns[+node.getAttribute('data-index')] || {};
    const t = node.querySelector('.annotation-text-g') || node;
    const r = t.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && a.visible !== false && a.text) {
      texts.push({name: a.name || '', text: a.text, box: box(r)});
    }
  });
  const legend = gd.querySelector('.legend');
  return {
    studio: !!gd.__msStudio,
    plot: [s.l, s.t, s.l + s.w, s.t + s.h],
    texts: texts,
    legend: legend && gd._fullLayout.showlegend !== false ? box(legend.getBoundingClientRect()) : null,
    legendInside: !!(gd._fullLayout.legend && gd._fullLayout.legend.yref === 'paper'),
  };
}"""


def _overlap(a, b, pad=0.5):
    return not (a[2] - pad <= b[0] or b[2] - pad <= a[0] or a[3] - pad <= b[1] or b[3] - pad <= a[1])


def _write_sample(tmp_path: Path, modality: str) -> Path:
    file_name, builder = _SAMPLE_BUILDERS[modality]
    path = tmp_path / file_name
    path.write_text(builder().to_csv(index=False), encoding="utf-8", newline="")
    return path


def _open_result(page, live_server, tmp_path, modality, slug, user):
    login(page, live_server, user=user)
    import_via_wizard(page, _write_sample(tmp_path, modality), modality=modality)
    run_analysis(page, live_server, slug)
    sel = f"#{slug}-result-figure .js-plotly-plot"
    page.wait_for_selector(sel, state="visible", timeout=30000)
    # The studio attaches and lays labels out at the real size after first draw.
    page.wait_for_function(
        "sel => { const gd = document.querySelector(sel); return gd && gd.__msStudio && gd.__msStudio.base; }",
        arg=sel,
        timeout=20000,
    )
    page.wait_for_timeout(600)
    return sel


@pytest.mark.parametrize(("modality", "slug"), _CASES, ids=[c[1] for c in _CASES])
def test_result_figure_text_never_collides(page, page_errors, live_server, tmp_path, e2e_artifact, modality, slug):
    sel = _open_result(page, live_server, tmp_path, modality, slug, f"e2e-layout-{slug}")
    geo = page.evaluate(_GEOMETRY_JS, sel)

    assert geo["studio"], "plot studio did not attach"
    labels = [t for t in geo["texts"] if t["name"] in ("ms-auto-label", "ms-auto-guide")]
    assert labels, "expected at least one data label on the synthetic sample"

    collisions = []
    for i, a in enumerate(geo["texts"]):
        for b in geo["texts"][i + 1 :]:
            if _overlap(a["box"], b["box"]):
                collisions.append((a["text"], b["text"]))
        if geo["legend"] and _overlap(a["box"], geo["legend"]):
            collisions.append((a["text"], "legend"))
    assert collisions == []

    plot = geo["plot"]
    for t in geo["texts"]:
        if t["name"] == "ms-auto-label":
            x0, y0, x1, y1 = t["box"]
            assert x0 >= plot[0] - 1 and x1 <= plot[2] + 1 and y0 >= plot[1] - 1 and y1 <= plot[3] + 1, t
        if t["name"] == "ms-auto-guide":
            # Guide captions live in the band above the frame, never over the data.
            assert t["box"][3] <= plot[1] + 1, t
    assert page_errors == []

    out_dir = e2e_artifact(
        {"modality": modality, "labels": sorted(t["text"] for t in labels), "collisions": collisions},
        page=None,
    )
    page.locator(f"#{slug}-result-figure").screenshot(path=str(out_dir / "figure.png"))


def test_plot_studio_edit_undo_export_and_report(page, page_errors, live_server, tmp_path, e2e_artifact):
    slug = "tga"
    sel = _open_result(page, live_server, tmp_path, "TGA", slug, "e2e-studio")

    def history():
        return page.evaluate(
            """sel => { const gd = document.querySelector(sel); const s = gd.__msStudio;
              return {hist: s.hist.length, redo: s.redo.length,
                      user: (gd.layout.annotations || []).filter(a => String(a.name).startsWith('ms-user')).map(a => a.name + ':' + a.text)}; }""",
            sel,
        )

    def plot_box():
        return page.evaluate(
            "sel => { const gd = document.querySelector(sel); const s = gd._fullLayout._size; const r = gd.getBoundingClientRect(); return {x: r.left + s.l, y: r.top + s.t, w: s.w, h: s.h}; }",
            sel,
        )

    def tool(name):
        page.locator(f"{sel} .ms-studio__btn[data-tool='{name}']").click()
        return plot_box()

    trace = {"start": history()}
    assert trace["start"] == {"hist": 1, "redo": 0, "user": []}

    b = tool("text")
    page.mouse.click(b["x"] + b["w"] * 0.5, b["y"] + b["h"] * 0.4)
    page.keyboard.type("E2E note")
    page.keyboard.press("Enter")
    page.wait_for_timeout(800)
    trace["text"] = history()

    b = tool("arrow")
    page.mouse.move(b["x"] + b["w"] * 0.6, b["y"] + b["h"] * 0.3)
    page.mouse.down()
    page.mouse.move(b["x"] + b["w"] * 0.45, b["y"] + b["h"] * 0.55, steps=6)
    page.mouse.up()
    page.wait_for_timeout(800)
    trace["arrow"] = history()

    page.mouse.move(b["x"] + 5, b["y"] + 5)
    page.keyboard.press("Control+z")
    page.wait_for_timeout(700)
    trace["undo"] = history()
    page.keyboard.press("Control+y")
    page.wait_for_timeout(700)
    trace["redo"] = history()

    assert trace["text"] == {"hist": 2, "redo": 0, "user": ["ms-user-text:E2E note"]}
    assert trace["arrow"] == {"hist": 3, "redo": 0, "user": ["ms-user-text:E2E note", "ms-user-arrow:"]}
    assert trace["undo"] == {"hist": 2, "redo": 1, "user": ["ms-user-text:E2E note"]}
    assert trace["redo"] == trace["arrow"]

    out_dir = e2e_artifact({"history": trace}, page=None)

    # Export dialog: 1-column journal size at 300 dpi.
    tool("export")
    page.locator(f"{sel} .ms-studio-panel--export select[aria-label='Size']").select_option("col1")
    with page.expect_download() as download:
        page.locator(f"{sel} .ms-studio-panel--export button:has-text('Download')").click()
    export_path = out_dir / "export.png"
    download.value.save_as(str(export_path))
    png = export_path.read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width = int.from_bytes(png[16:20], "big")
    # 8.5 cm at 96 css px/in, scaled ×300/96 → ~1004 px wide.
    assert 990 <= width <= 1020, width

    # The report figure is rendered server-side from the synced Dash figure prop.
    page.click(f"#{slug}-figure-use-report-btn")
    page.wait_for_function(
        "slug => (document.getElementById(slug + '-figure-artifact-status') || {}).textContent.includes('Report figure updated')",
        arg=slug,
        timeout=30000,
    )
    # Edits reach the server only through set_props on the graph's Dash id.
    graph_id = page.evaluate("sel => (document.querySelector(sel).closest('.dash-graph') || {}).id || null", sel)
    assert graph_id == "tga-result-plot-graph"
    page.wait_for_function(
        "slug => document.querySelectorAll('#' + slug + '-result-figure-artifacts img').length > 0",
        arg=slug,
        timeout=30000,
    )
    src = page.evaluate("slug => document.querySelector('#' + slug + '-result-figure-artifacts img').src", slug)
    if src.startswith("data:image/png;base64,"):
        (out_dir / "report_figure.png").write_bytes(base64.b64decode(src.split(",", 1)[1]))
    assert page_errors == []

    assert (out_dir / "report_figure.png").exists(), "report figure preview was not a PNG data URL"
    e2e_artifact({"history": trace, "export_width_px": width, "report_figure_registered": True}, page=page)
