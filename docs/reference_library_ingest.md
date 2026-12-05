# Reference Library Ingest

Local ingest tooling writes provider-normalized packages under `build/reference_library_ingest/<provider>/<package_id>/` and then turns those packages into the runtime mirror format under `build/reference_library_mirror/`.

## Install

```bash
python -m pip install -r requirements.txt
```

`pymatgen` is only needed for COD and Materials Project XRD generation. `mp-api` is only needed when you fetch Materials Project records live. `pyreadr` is only needed when you ingest raw OpenSpecy bundle formats.

## Provider CLIs

### COD

Recorded/local fixtures:

```bash
python tools/ingest_cod.py \
  --manifest tests/fixtures/reference_library_ingest/cod_records.json \
  --output-root build/reference_library_ingest \
  --generated-at 2026-03-14T00:00:00Z \
  --provider-dataset-version 2026.03.fixture
```

Live by COD id:

```bash
python tools/ingest_cod.py --source-id 1001 --source-id 1002
```

Whole database from the bulk archive (`https://www.crystallography.net/archives/cod-cifs-mysql.txz`,
about 18.5 GB). The archive is streamed member by member and never extracted:

```bash
python tools/ingest_cod.py --archive cod-cifs-mysql.txz --workers 4 --timeout-seconds 180 --chunk-size 2000
```

### Materials Project

Recorded/local fixtures:

```bash
python tools/ingest_materials_project.py \
  --input-json tests/fixtures/reference_library_ingest/materials_project_records.json \
  --output-root build/reference_library_ingest \
  --generated-at 2026-03-14T00:00:00Z \
  --provider-dataset-version 2026.03.fixture
```

Live by material id:

```bash
set MP_API_KEY=...
python tools/ingest_materials_project.py --material-id mp-149 --material-id mp-22862
```

Every non-deprecated material (~154k). The API response is cached in `--cache-jsonl`, so a rerun does not hit the API again:

```bash
python tools/ingest_materials_project.py --all --cache-jsonl build/mp_all.jsonl --workers 4 --timeout-seconds 180
```

### OpenSpecy

Recorded/local JSON export:

```bash
python tools/ingest_openspecy.py \
  --input-json tests/fixtures/reference_library_ingest/openspecy/records.json \
  --output-root build/reference_library_ingest
```

Raw RDS bundle (the OpenSpecy `raw.rds` library from OSF; `rdata` reads the S3 `OpenSpecy` object that `pyreadr` cannot):

```bash
python tools/ingest_openspecy.py --input-rds path/to/raw.rds --exclude-license "cc by-nc"
```

NIR spectra are skipped (no NIR module). Use `--exclude-license "cc by-nc"` when you want a catalog that excludes non-commercial-only records; the summary reports how many were skipped.

### ROD

Recorded/local fixtures:

```bash
python tools/ingest_rod.py \
  --manifest tests/fixtures/reference_library_ingest/rod_records.json \
  --output-root build/reference_library_ingest
```

Live by ROD id:

```bash
python tools/ingest_rod.py --source-id 2001 --source-id 2002
```

A mirrored download (`<id>.jdx` spectra plus `<id>.rod` records, which carry the mineral names):

```bash
python tools/ingest_rod.py --jcamp-dir rod/jdx --rod-dir rod/rod
```

### RRUFF

One CLI covers all three RRUFF modalities. The modality comes from each file name:
processed Raman spectra become `RAMAN`, infrared files become `FTIR`, powder `DIF`
peak tables become `XRD`. Raw Raman spectra are skipped. DIF peaks are re-indexed
from d-spacing to `--wavelength-angstrom` so they line up with COD and Materials
Project patterns.

Local zips or extracted folders from `https://www.rruff.net/zipped_data_files/`:

```bash
python tools/ingest_rruff.py \
  --archive path/to/raman_excellent_unoriented.zip \
  --archive path/to/infrared_RAW.zip \
  --archive path/to/powder_DIF.zip
```

Download the default archive set (about 500 MB; list in `provider_sources.json`):

```bash
python tools/ingest_rruff.py --download-defaults --download-dir build/rruff_downloads
```

RRUFF has no formal open license. Its terms ask for a citation of Lafuente et al.
(2015), which the package `license_text` carries. Confirm redistribution terms with
the RRUFF project before publishing these packages to the hosted library.

### JARVIS-DFT

Computes XRD patterns from the NIST JARVIS-DFT 3D structure dump (CC-BY-4.0). The
dump URL and date are pinned in `provider_sources.json`. By default, structures more
than 0.1 eV/atom above the convex hull are skipped.

```bash
python tools/ingest_jarvis.py --download --download-dir build/jarvis_downloads
python tools/ingest_jarvis.py \
  --input-json tests/fixtures/reference_library_ingest/jarvis/dft_3d_records.json \
  --output-root build/reference_library_ingest
```

`--max-ehull -1` keeps every structure. `--jid` and `--limit` restrict the run.

## Parallel ingest and failure logs

Every provider CLI shares one checkpointed loop (`tools/library_ingest/runner.py`).
`--workers N` computes patterns in a process pool, `--timeout-seconds` caps a single
record (POSIX only), and every failed record is appended to
`<job-state-root>/<provider>/<version>.failures.jsonl` so ingest counts can be audited.

## Hosted catalog format

`tools/publish_hosted_library.py` streams normalized packages in two passes (dedupe
keys first, then the surviving entries) and writes artifact format 2: `entries.jsonl`
plus flat `arrays/*.npy` with an `offsets.npy` index. The server loads them into one
`HostedCandidateIndex` per modality. XRD search computes a score upper bound for every
candidate and scores exactly until no remaining bound can reach the top results, so
it returns the true best matches over the whole corpus.

The merged per-modality arrays, and the per-peak arrays XRD search derives from them
(peak owner, comparison values for each wavelength, their sort order), are written
once to `$MATERIALSCOPE_HOME/libraries/index-cache/` and memory-mapped, so the page
cache holds them instead of the process heap. The kernel can drop those pages under
memory pressure rather than kill the app, and a restart reuses the cache while the
datasets are unchanged. The bound is computed in slices of about two million peaks,
so a search's temporaries do not grow with the corpus. With the full catalog the
cache takes about 3 GB for the arrays plus about 3 GB per XRD wavelength layout in
use; entry metadata (names, sources, licenses) stays in memory.
`MATERIALSCOPE_LIBRARY_INDEX_CACHE` moves the cache, and `off` keeps everything in
memory as before.

### Same-sample enrichment

RRUFF publishes one physical sample (`R050100`) as Raman, infrared and powder-XRD
records. Only the Raman and infrared files carry the chemical formula, and OpenSpecy
re-publishes many RRUFF spectra without one. While writing each dataset, the publish
step copies a formula to an entry that lacks one when the entry belongs to the same
RRUFF sample (a RRUFF record id, or a RRUFF record URL) and every RRUFF record of that
sample agrees on it. The copy is marked `formula_source: rruff_same_sample`, and the
app says so under the formula. Nothing is inferred from a mineral name.

OpenSpecy names are cleaned on the way: raw file-name tails are dropped
(`Aegirine__r040054__raman__…` -> `Aegirine`), RRUFF species names are restored when
only punctuation differs (`Clinoptiloliteca` -> `Clinoptilolite-Ca`), and unambiguous
polymer abbreviations are spelled out (`Pp` -> `Polypropylene (PP)`). The original
name is kept in `source_candidate_name`.

`python -m tools.enrich_hosted_library --hosted-root <root> [--write]` applies the
same enrichment to an already published library directory.

## Build Mirror

Normalized packages are now the primary input:

```bash
python tools/build_reference_library_mirror.py \
  --normalized-root build/reference_library_ingest \
  --output build/reference_library_mirror
```

The legacy seed path still works when the normalized root is empty:

```bash
python tools/build_reference_library_mirror.py \
  --source resources/reference_library_seed.json \
  --output build/reference_library_mirror
```

## Test Fixtures

`tests/test_reference_library_ingest.py` and `tests/test_library_ingest_rruff_jarvis.py` use tiny hand-written CIF, JSON, JCAMP, and RRUFF-style text fixtures under `tests/fixtures/reference_library_ingest/`. The tests do not call live network endpoints.
