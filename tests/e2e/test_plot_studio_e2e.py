"""Result figures: collision-free labels on every modality, and the plot studio tools.

Failure modes this guards against:

* titles obscured by the toolbar, wrapped legends covering ticks or labels
  left at desktop positions when the plot shrinks;
* a studio edit (text, arrow) that undo/redo cannot step through exactly once;
* studio edits that are visible on screen but missing from the registered
  report figure (the Dash figure prop not kept in sync);
* a long filename losing the replicate number in the exported image or
  in the separately rendered report figure.

Artifacts: per-modality label geometry JSON + figure screenshot, and for the
studio flow the history trace, the exported PNG and the report figure PNG.
"""

from __future__ import annotations

import base64
import io
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from e2e_helpers import CallbackTracker, import_via_wizard, login, run_analysis
from PIL import Image, ImageChops

_TESTS_DIR = Path(__file__).resolve().parents[1]
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from synthetic_samples import _SAMPLE_BUILDERS  # noqa: E402

_CASES = [("DSC", "dsc"), ("TGA", "tga"), ("DTA", "dta"), ("FTIR", "ftir"), ("RAMAN", "raman"), ("XRD", "xrd")]

# Visible text and controls in graph pixels, measured from the DOM.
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
  const title = gd.querySelector('.ms-studio-caption') || gd.querySelector('.gtitle');
  const tools = gd.querySelector('.ms-studio');
  return {
    studio: !!gd.__msStudio,
    host: box(gd.closest('.ms-result-graph').getBoundingClientRect()),
    title: title && box(title.getBoundingClientRect()),
    toolbar: tools && box(tools.getBoundingClientRect()),
    buttons: [...gd.querySelectorAll('.ms-studio__btn')].map(b => box(b.getBoundingClientRect())),
    axis: box(gd.querySelector('.xtitle').getBoundingClientRect()),
    ticks: [...gd.querySelectorAll('.xtick text')].map(t => box(t.getBoundingClientRect())),
    plot: [s.l, s.t, s.l + s.w, s.t + s.h],
    texts: texts,
    legend: legend && gd._fullLayout.showlegend !== false ? box(legend.getBoundingClientRect()) : null,
    legendInside: !!(gd._fullLayout.legend && gd._fullLayout.legend.yref === 'paper'),
  };
}"""


def _overlap(a, b, pad=0.5):
    return not (a[2] - pad <= b[0] or b[2] - pad <= a[0] or a[3] - pad <= b[1] or b[3] - pad <= a[1])


def _write_sample(tmp_path: Path, modality: str, filename: str | None = None) -> Path:
    file_name, builder = _SAMPLE_BUILDERS[modality]
    path = tmp_path / (filename or file_name)
    path.write_text(builder().to_csv(index=False), encoding="utf-8", newline="")
    return path


def _open_result(page, live_server, tmp_path, modality, slug, user, *, filename=None):
    login(page, live_server, user=user)
    import_via_wizard(page, _write_sample(tmp_path, modality, filename), modality=modality)
    run_analysis(page, live_server, slug)
    sel = f"#{slug}-result-figure .ms-result-graph .js-plotly-plot"
    page.wait_for_selector(sel, state="visible", timeout=30000)
    # The studio attaches and lays labels out at the real size after first draw.
    page.wait_for_function(
        "sel => { const gd = document.querySelector(sel); return gd && gd.__msStudio && gd.__msStudio.base; }",
        arg=sel,
        timeout=20000,
    )
    page.wait_for_timeout(600)
    return sel


def _check_geometry(geo):
    assert geo["studio"], "plot studio did not attach"
    labels = [t for t in geo["texts"] if t["name"] in ("ms-auto-label", "ms-auto-guide")]
    assert labels, "expected at least one data label on the synthetic sample"

    collisions = []
    if _overlap(geo["title"], geo["toolbar"]):
        collisions.append(("title", "toolbar"))
    if geo["legend"] and _overlap(geo["legend"], geo["axis"]):
        collisions.append(("legend", "axis"))
    for tick in geo["ticks"]:
        if _overlap(tick, geo["axis"]):
            collisions.append(("tick", "axis"))
    for box in (geo["title"], geo["toolbar"], *geo["buttons"]):
        left, top, right, bottom = geo["host"]
        assert left - 1 <= box[0] < box[2] <= right + 1, (box, geo["host"])
        assert top - 1 <= box[1] < box[3] <= bottom + 1, (box, geo["host"])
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
    return {"labels": sorted(t["text"] for t in labels), "collisions": collisions, "plot": plot}


@pytest.mark.parametrize(("modality", "slug"), _CASES, ids=[c[1] for c in _CASES])
def test_result_figure_text_never_collides(page, page_errors, live_server, tmp_path, e2e_artifact, modality, slug):
    sel = _open_result(page, live_server, tmp_path, modality, slug, f"e2e-layout-{slug}")
    desktop = _check_geometry(page.evaluate(_GEOMETRY_JS, sel))
    figure = page.locator(f"#{slug}-result-figure")
    screenshot = figure.screenshot()
    page.set_viewport_size({"width": 375, "height": 812})
    page.wait_for_function(
        """sel => {
            const g = document.querySelector(sel);
            return g && g.clientWidth < 375 && Math.abs(g._fullLayout.width - g.clientWidth) < 1;
        }""",
        arg=sel,
    )
    page.locator(sel).evaluate("g => g.__msStudio.layoutBusy")
    mobile = _check_geometry(page.evaluate(_GEOMETRY_JS, sel))
    assert page_errors == []
    out_dir = e2e_artifact({"modality": modality, **desktop, "mobile": mobile})
    (out_dir / "figure.png").write_bytes(screenshot)
    figure.screenshot(path=str(out_dir / "mobile.png"))


def test_plot_studio_edit_undo_export_and_report(page, page_errors, live_server, tmp_path, e2e_artifact):
    slug = "tga"
    filename = "calcium-oxalate_10Kmin_dry-nitrogen_60ml-min_batch-124_replicate-02.csv"
    sel = _open_result(page, live_server, tmp_path, "TGA", slug, "e2e-studio", filename=filename)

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

    # A correctly sized file used to contain a near-flat strip of data under
    # the guide captions. Measure the actual plotting frame in the vector copy.
    dialog = page.locator(f"{sel} .ms-studio-panel--export")
    dialog.locator("select[aria-label='Format']").select_option("svg")
    with page.expect_download() as download:
        dialog.get_by_role("button", name="Download", exact=True).click()
    svg_path = out_dir / "export.svg"
    download.value.save_as(str(svg_path))
    svg = ET.parse(svg_path).getroot()
    frame = svg.find(".//{*}clipPath[@class='plotclip']/{*}rect")
    plot_fraction = float(frame.attrib["height"]) / float(svg.attrib["viewBox"].split()[3])
    assert plot_fraction >= 1 / 3
    assert float(svg.attrib["width"]) == pytest.approx(321)
    assert float(svg.attrib["height"]) == pytest.approx(242)
    assert "E2E note" in "".join(svg.itertext())
    # An SVG can contain the entire filename but clip the replicate number.
    title = page.evaluate("""source => {
        const svg = new DOMParser().parseFromString(source, 'image/svg+xml').documentElement;
        svg.style.cssText = 'position:fixed;left:-10000px;top:0';
        document.body.appendChild(svg);
        try {
            const canvas = svg.getBoundingClientRect();
            const text = svg.querySelector('.gtitle');
            const r = text.getBoundingClientRect();
            return {text: text.textContent, left: r.left - canvas.left, top: r.top - canvas.top,
                    right: canvas.right - r.right};
        } finally { svg.remove(); }
    }""", svg_path.read_text(encoding="utf-8"))
    assert filename in title["text"]
    assert min(title["left"], title["top"], title["right"]) >= -1, title

    # The report figure is rendered server-side from the synced Dash figure prop.
    preview = page.locator(f"#{slug}-result-figure-artifacts img").first
    original = preview.get_attribute("src")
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
        """([slug, old]) => {
            const src = document.querySelector('#' + slug + '-result-figure-artifacts img')?.src;
            return src && src !== old;
        }""",
        arg=[slug, original],
        timeout=30000,
    )
    src = preview.get_attribute("src")
    assert src.startswith("data:image/png;base64,")
    report_png = base64.b64decode(src.split(",", 1)[1])
    (out_dir / "report_figure.png").write_bytes(report_png)
    # The server draws this copy independently of the browser's SVG. Check
    # for a title with clear space around it, not an exact font or line count.
    image = Image.open(io.BytesIO(report_png)).convert("L")
    header = image.crop((0, 0, image.width, image.height // 10))
    ink = ImageChops.difference(header, Image.new("L", header.size, image.getpixel((0, 0))))
    bounds = ink.point(lambda value: 255 if value > 64 else 0).getbbox()
    assert bounds and bounds[0] > 0 and bounds[1] > 0 and bounds[2] <= image.width - 2, (bounds, image.size)

    # Opening the saved result must not auto-capture the unedited graph over
    # the report. Read the preview again from the server after callbacks settle.
    tracker = CallbackTracker(page)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector(sel, timeout=30000)
    tracker.wait_idle(quiet_ms=400)
    assert not tracker.http_errors
    page.reload(wait_until="domcontentloaded")
    assert preview.get_attribute("src", timeout=30000) == src, "reopening changed the saved report figure"
    assert page_errors == []

    e2e_artifact(
        {"history": trace, "export_width_px": width, "plot_fraction": round(plot_fraction, 2),
         "svg_title": title, "report_title_bounds": bounds,
         "report_figure_registered": True, "report_figure_preserved": True},
        page=page,
    )
