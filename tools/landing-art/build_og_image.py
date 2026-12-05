"""Social preview card for the landing page: landing/brand/og-image.png (1200x630).

Rendered with Playwright from the landing's own fonts, colours, logo and hero art,
so it matches the page. Rerun after a brand or copy change:

    python tools/landing-art/build_og_image.py
"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
LANDING = ROOT / "landing"
OUT = LANDING / "brand" / "og-image.png"

HTML = """<!doctype html>
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family: "Redaction"; src: url("{fonts}/Redaction-Bold.woff2"); font-weight: 700; }}
@font-face {{ font-family: "Redaction 35"; src: url("{fonts}/Redaction35-Bold.woff2"); font-weight: 700; }}
@font-face {{ font-family: "Host Grotesk"; src: url("{fonts}/HostGrotesk-Variable.woff2"); font-weight: 300 800; }}
@font-face {{ font-family: "Server Mono"; src: url("{fonts}/ServerMono-Regular.woff2"); }}
html, body {{ margin: 0; width: 1200px; height: 630px; overflow: hidden; background: #f4f1ea; color: #12161c; }}
.card {{ position: relative; box-sizing: border-box; width: 1200px; height: 630px; padding: 48px 80px; }}
.logo {{ width: 130px; display: block; }}
.techs {{ margin-top: 28px; font: 22px "Server Mono", monospace; letter-spacing: 0.06em; display: flex; gap: 14px; }}
.techs span {{ padding: 6px 14px; border-radius: 999px; }}
.t {{ background: #f6ddd1; color: #8a2a10; }}
.s {{ background: #dde4f6; color: #173a9c; }}
.d {{ background: #d6e9e4; color: #0f5249; }}
h1 {{ margin: 24px 0 0; font: 700 72px/1.02 "Redaction", serif; max-width: 1040px; }}
h1 em {{ font-style: normal; font-family: "Redaction 35", serif; color: #c9401a; }}
p {{ margin: 18px 0 0; font: 400 28px/1.35 "Host Grotesk", sans-serif; color: #3b4048; }}
.art {{ position: absolute; left: 0; bottom: 0; width: 1200px; height: 120px; object-fit: cover; object-position: top; }}
</style></head><body><div class="card">
<img class="logo" src="{brand}/axisbench-logo.svg" alt="">
<div class="techs"><span class="t">DSC</span><span class="t">TGA</span><span class="t">DTA</span><span class="s">FTIR</span><span class="s">Raman</span><span class="d">XRD</span></div>
<h1>Every peak, traced to its <em>source.</em></h1>
<p>Thermal, spectral and diffraction analysis in one project.</p>
<img class="art" src="{art}/hero-range.png" alt="">
</div></body></html>
"""


def main() -> None:
    html = HTML.format(
        fonts=(LANDING / "fonts").as_uri(),
        brand=(LANDING / "brand").as_uri(),
        art=(LANDING / "art").as_uri(),
    )
    page_file = OUT.with_suffix(".html")
    page_file.write_text(html, encoding="utf-8")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", chromium_sandbox=True)
            page = browser.new_page(viewport={"width": 1200, "height": 630})
            page.goto(page_file.as_uri())
            page.evaluate("document.fonts.ready")
            page.screenshot(path=str(OUT))
            browser.close()
    finally:
        page_file.unlink(missing_ok=True)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
