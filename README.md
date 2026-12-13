# AxisBench

**[English](README.md) · [Türkçe](README.tr.md)**

AxisBench is an MIT-licensed Python workbench for materials characterization. It brings DSC, TGA, DTA, FTIR, Raman, and XRD measurements into one workspace for import, processing, library matching, comparison, and report export.

This guide covers `axisbench-public`, which opens with an interactive signal explorer. The [default branch](https://github.com/0xkaiken/AxisBench/tree/main) opens the local dashboard directly. To try this version, [run it locally](#run-locally) and [compare two synthetic TGA runs](#try-it-without-an-instrument-file).

## What it does

- **Thermal analysis (DSC, TGA, DTA):** glass transition (`Tg`) construction, melting and crystallization peaks, enthalpy and `dCp` when signal units and heating rate are traceable, ISO 11358 mass-loss steps, DTG derivatives, residual mass at target temperatures, peak deconvolution, and multi-rate kinetics (Kissinger, Ozawa-Flynn-Wall, Kissinger-Akahira-Sunose, Friedman, Vyazovkin).
- **Spectroscopy (FTIR, Raman):** wavenumber/wavelength and transmittance/absorbance conversion, smoothing, baseline removal (AsLS, linear, rubberband, and more), normalization, band detection, region integration, and open spectral library matching (Open Specy, RRUFF, ROD).
- **Powder diffraction (XRD):** 2theta/d-spacing handling, smoothing and background removal, peak finding, qualitative phase screening against open reference patterns (COD, Materials Project, JARVIS-DFT, RRUFF), and optional Scherrer crystallite-size estimates.
- **Comparison and verification:** overlay runs, subtract a reference on a shared interval, inspect the mean and sample SD, or download aligned data. Verify a saved analysis against its input and recipe without changing the project. Method, measurement and library differences are reported separately.
- **Literature and exports:** live scholarly reference lookup through OpenAlex, batch templates, CSV/XLSX tables, editable plots with PNG/SVG/JPEG downloads, DOCX/PDF reports, and `.axisbench` project archives (older `.scopezip` and `.thermozip` archives also open).
- **Supported input formats:** CSV, TXT, TSV, XLSX, XLS, single-spectrum JCAMP-DX (`.jdx`, `.dx`, `.jcamp`), XY/DAT, and measured powder CIF files, with column mapping and import quality checks before analysis.

## Run locally

**Prerequisites:** Python 3.11+ and `pip`.

```bash
git clone --branch axisbench-public https://github.com/0xkaiken/AxisBench.git
cd AxisBench
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Install the package and start the server:

```bash
pip install -e .
python -m dash_app.server
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050) in your browser.

`python -m dash_app.server` runs a single process that serves the Dash UI, the landing pages, and the FastAPI backend on the same port. You do not need to launch a separate backend server.

## Try it without an instrument file

Both synthetic TGA runs end near 31.8% mass. Can you see where they differ?

1. Open the [read-only comparison](http://127.0.0.1:8050/app/compare?example=TGA). With A as **Reference run**, choose **Difference**. Set **From** to `320` and **To** to `360`, then press Tab.
2. Choose **Download aligned CSV**. At 340 °C, B retains **15.3302 percentage points** more mass than A. Switch the reference to B to reverse the sign. Neither run has been added to your project.
3. To analyze A, open the [TGA sample](http://127.0.0.1:8050/app/?example=TGA) and choose **Add to project**. Select **Go to TGA analysis**, **Open Run tab**, then **Run TGA Analysis**.
4. Open **Method** and select **Verify recipe**. With the default settings, expect 1,551 positions and three mass-loss steps. Download the recipe and verification JSON together to keep the settings and the evidence.

The [signal workflow guide](docs/signal-workflows.md) covers all six sample pairs, spreadsheet paste, comparing your own measurements, reading verification evidence and reopening projects.

## Development and tests

Install the development dependencies:

```bash
pip install -e ".[dev]"
```

Run the checks:

```bash
# Linter
ruff check . --output-format concise

# Unit and integration tests
python -m pytest tests/ --ignore=tests/e2e -q

# Browser E2E tests (Playwright uses installed Chrome locally)
python -m pytest tests/e2e -q
```

The browser suite writes screenshots, downloads and JSON under `tests/e2e/artifacts/`. CI uses Playwright's bundled Chromium. For server-side Plotly image rendering, install Chrome or Chromium where Kaleido can find it.

## Data, self-hosting, and optional services

- **Project archives:** in local mode, workspaces live in memory and local autosave journals. Download a `.axisbench` archive from the Project page before shutting down or moving machines, and keep original instrument files separately.
- **Reference libraries:** AxisBench works out of the box with its built-in sample/seed data and supports full local or self-hosted catalogs built from open providers (COD, Materials Project, JARVIS-DFT, Open Specy, ROD, RRUFF). See [docs/reference_library_ingest.md](docs/reference_library_ingest.md).
- **Self-hosted multi-user mode:** AxisBench includes a Dockerfile and optional Google OAuth authentication with per-user workspace isolation, shared lab workspaces, and an optional admin overview (`/app/admin`). See [docs/authentication-deployment.md](docs/authentication-deployment.md) and [docs/landing-integration-contract.md](docs/landing-integration-contract.md).
- **Optional API token:** for non-loopback local deployments without OAuth, pass `--token "YOUR_PRIVATE_TOKEN"` to `python -m dash_app.server` to protect API routes (`/health` stays unauthenticated).
- **Optional LLM report drafting:** reports are deterministic by default and require no LLM. To enable grounded Results and Discussion drafting, set `MATERIALSCOPE_LLM_ENABLED=1` and provide your own Anthropic key (`ANTHROPIC_API_KEY`). You can also set `MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD` as an operator spend cap.
- **Optional OpenAlex API key:** set `MATERIALSCOPE_OPENALEX_API_KEY` if you want higher OpenAlex rate limits for literature lookup.
- **Compatibility identifiers:** environment variables (`MATERIALSCOPE_*`, `THERMOANALYZER_*`), local storage filenames (`materialscope_users.db`, `~/.materialscope`), and legacy archive extensions remain unchanged for backward compatibility.

## Other interfaces

The repository also retains a legacy Streamlit Windows installer in [packaging/windows/README.md](packaging/windows/README.md) (port 8501) and an experimental backend-only Electron shell in [desktop/electron/README.md](desktop/electron/README.md). The primary web interface is the combined Dash + FastAPI server above.

## Scientific note

Analysis outputs support characterization workflows and do not replace expert review, particularly for qualitative FTIR, Raman, and XRD matching or kinetic interpretation.

## Contributing

Bug reports, pull requests, and documentation fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

AxisBench is licensed under the MIT License. See [LICENSE](LICENSE).

Third-party reference datasets, fonts, and library attributions are documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
