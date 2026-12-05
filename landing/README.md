# Landing bundle

Public surface served at `/` by `dash_app/public_surface.py` (default landing
directory; override with `MATERIALSCOPE_LANDING_DIR`). Assets are referenced as
`/landing/...` per [docs/landing-integration-contract.md](../docs/landing-integration-contract.md).

Static HTML, CSS, and JS with no build step. Links point to `/app/` and
`/auth/login`.

Local preview without the app server:

```bash
python -m http.server 8765 --bind 127.0.0.1
```

Then open `http://127.0.0.1:8765/landing/index.html`.

## Content notes

- Art in `art/` is generated: `python tools/landing-art/build_landing_art.py`
  rewrites every file there (NumPy + Pillow, seeded so reruns match).
- Theme: light by default on first visit. The nav toggle switches dark mode and
  stores the choice in `localStorage` (`ms-theme`).
- The Libraries section (`#data`) lists each open reference source with its
  license terms. Keep it aligned with `tools/library_ingest/provider_sources.json`
  and `THIRD_PARTY_NOTICES.md`.
- Per-technique counts in the HTML are a dated snapshot; `app.js` replaces them
  with live counts from `GET /health` when a reference catalog is loaded.
- `techniques/<slug>.html` are per-technique pages served at `/<slug>`
  (`TECHNIQUE_PAGES` in `dash_app/public_surface.py`).
- Traces on the page are generated in `app.js` from deterministic synthetic
  signals and labeled as synthetic.

## Fonts

- `fonts/Redaction-*.woff2`, `fonts/Redaction35-*.woff2`: Redaction by MCKL,
  SIL Open Font License 1.1 (`fonts/REDACTION-OFL.txt`).
- `fonts/HostGrotesk-Variable.woff2`: SIL Open Font License 1.1
  (`fonts/HOST-GROTESK-OFL.txt`).
- `fonts/ServerMono-Regular.woff2`: SIL Open Font License 1.1
  (`fonts/SERVER-MONO-OFL.txt`).
- The Dash app (`dash_app/assets/fonts/`) ships the same families.
