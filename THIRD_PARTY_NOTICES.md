# Third-Party Notices

AxisBench source code is distributed under the [MIT License](LICENSE). The items below are third-party data sources, fonts, or libraries referenced by, bundled with, or fetched through the project. They remain under their own licenses and terms.

## Runtime-fetched reference libraries

`tools/library_ingest/` and the reference-library features fetch data on demand from external scientific providers. Provider metadata and declared license identifiers live in `tools/library_ingest/provider_sources.json`:

| Provider | Content | Declared license / terms |
|---|---|---|
| COD (Crystallography Open Database) | XRD crystal-structure CIFs | CC0-1.0 |
| Materials Project | XRD structures | Materials Project Terms of Use |
| OpenSpecy | FTIR/Raman spectra | Mixed provenance; Open Specy asks that the library be treated as non-commercial. Contributing organization kept per record; free public pack at `/open-data/openspecy.zip`. Cite Cowger et al. (2021), Anal. Chem. 93, 7543 |
| ROD (Raman Open Database) | Raman/JCAMP-DX records | CC0-1.0 |
| RRUFF Project | Raman, infrared, and powder-DIF mineral records | RRUFF Project terms; citation of Lafuente et al. (2015) required |
| JARVIS-DFT (NIST) | XRD structures | CC-BY-4.0 |
| OpenAlex | Scholarly literature metadata | CC0 metadata |

These records are fetched on demand and remain governed by their own terms. `resources/reference_library_seed.json` is a starter seed of normalized reference entries that declares per-package license labels from the same providers.

## Bundled fonts

Both `dash_app/assets/fonts/` and `landing/fonts/` include open-licensed web fonts under the SIL Open Font License 1.1:

- **Redaction** by MCKL (`REDACTION-OFL.txt`)
- **Host Grotesk** (`HOST-GROTESK-OFL.txt`)
- **Server Mono** (`SERVER-MONO-OFL.txt`)

## Offline UI assets

Dash loads the following npm distribution assets locally, before the application stylesheet. No CDN is needed.

- [Bootstrap 5.3.6](https://github.com/twbs/bootstrap/tree/v5.3.6), MIT ([license](dash_app/assets/bootstrap-LICENSE.txt)). `dist/css/bootstrap.min.css`, without the source map reference.
- [Bootstrap Icons 1.11.3](https://github.com/twbs/icons/tree/v1.11.3), MIT ([license](dash_app/assets/bootstrap-icons-LICENSE.txt)). `font/bootstrap-icons.min.css` and `font/fonts/bootstrap-icons.woff2`, without the legacy WOFF fallback.

## Test fixtures

`tests/fixtures/reference_library_ingest/` contains small hand-written fixture files (minimal CIF/JCAMP-style records and JSON records pointing at `example.invalid`) authored for tests. They are not redistributed provider data.
