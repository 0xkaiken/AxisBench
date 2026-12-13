# Working with signals

Start AxisBench with `python -m dash_app.server` after [installing it](../README.md#run-locally).
The links here use the default local port. On a shared server use the same paths on your own host.

## Compare two runs without changing a project

Open the [TGA example](http://127.0.0.1:8050/app/compare?example=TGA). Both traces
start near 100% mass and end near 31.8%. The second mass-loss step in B occurs
at a temperature 16 °C higher than in A. Comparing only the final residue
would miss the change.

1. Leave `synthetic_tga_a.csv` as **Reference run**. Choose **Difference**.
2. Enter `320` in **From** and `360` in **To**. Press Tab to apply the last bound.
   The display should report **81 aligned points**. Run A has a sample every
   0.5 °C in this interval, including both endpoints.
3. Choose **Download aligned CSV**. At 340 °C the raw mass fractions are
   `67.134761%` in A and `82.464934%` in B. The difference is
   **+15.330173 percentage points** (B minus A), not a relative increase of 15.33%.
4. Choose B as the reference. The difference at 340 °C is now `-15.330173 pp`.
   Switch to **Mean ± SD**: the mean is `74.7998475%` and the sample standard
   deviation is about `10.84007 pp`. The shading shows the spread of these
   two deliberately different signals, not a confidence interval.

### Six teaching pairs

Each link opens a read-only comparison. These signals are synthetic, not
instrument measurements, calibration standards or library references.
The A and B **runs** are separate files. The A and B **markers** on the
landing page select two positions in a single file.

| Technique | What changes in B |
| --- | --- |
| [DSC](http://127.0.0.1:8050/app/compare?example=DSC) | The melting peak moves from 246 to 254 °C. |
| [TGA](http://127.0.0.1:8050/app/compare?example=TGA) | The main step moves from 332 to 348 °C. |
| [DTA](http://127.0.0.1:8050/app/compare?example=DTA) | The exotherm at 452 °C broadens. |
| [FTIR](http://127.0.0.1:8050/app/compare?example=FTIR) | The 1728 cm⁻¹ dip in transmittance becomes shallower. |
| [Raman](http://127.0.0.1:8050/app/compare?example=RAMAN) | The 1352 cm⁻¹ band grows. |
| [XRD](http://127.0.0.1:8050/app/compare?example=XRD) | The strongest reflection shifts from 26.64 to 26.82 degrees 2θ. |

On the [landing page](http://127.0.0.1:8050/), click a trace or choose
**Measure this sample**. The two markers snap to Run A's actual CSV samples;
arrow keys step through points in acquisition order, including descending FTIR.
**Open in AxisBench** takes you to the same sample in **Import Runs**.
Switch to B for a preview with A dotted. Only **Add to project** imports it.

## Analyze a measurement

- **Example:** [open the TGA sample](http://127.0.0.1:8050/app/?example=TGA),
  choose **Run A**, **Add to project**, then **Go to TGA analysis**. Select
  **Open Run tab** and **Run TGA Analysis**. With the default settings, check
  **Table** for three steps near 118, 332 and 482 °C. Estimated plateau
  losses need not sum to the exact endpoint difference. Review **Quality**
  before interpreting the result: a successful run can still have warnings.
- **Instrument file:** select the technique first, upload the file, then check
  the worksheet, axes, units and mapped trace. Confirm the thermal scale and
  DSC/DTA polarity where needed. Do not infer an X-ray wavelength from an
  intensity column, or enter an assumed heating rate to remove a warning.
- **Spreadsheet:** choose **Paste from a spreadsheet** at Upload. Paste at
  least two numeric columns and two data rows, preferably with distinct headers
  and units. Tabs, commas and semicolons work. Use tabs for decimal commas.
  Choose **Use this table**, then check the mapped preview. For more than
  1 MB, upload a file. The preview can thin a large drawing, but the import
  reads the full table. Check the channel and the number of valid pairs.

Use **Quality**, **Figure**, **Table** and **Method** to jump around a result.
Reopening a result does not execute the current draft. Use `Ctrl+K` or
`Cmd+K` outside a text field to find another page; arrows select, Enter opens,
Escape closes.

## Compare project data

In **Compare Workspace**, select a technique, at least two distinct runs and a
reference. **Raw import** uses the imported samples. **Best available** prefers
a complete corrected curve, then a smoothed curve, then raw. Check the basis
and processing method before interpreting the differences. Matching units
alone do not establish that two scans are comparable.

- **Difference** subtracts the reference from each other run. Positive values
  mean the other signal is higher. For percentage signals, the differences
  and SD are in percentage points (`pp`), while the mean stays in percent.
- **Overlay** keeps each native grid. For arithmetic AxisBench intersects the
  recorded extents and requested bounds, then linearly interpolates the other
  curves onto measured reference positions. It never extrapolates. Changing
  reference can change the grid and statistics when sampling differs.
- Mean difference, mean absolute error (MAE), root mean squared error (RMSE)
  and Pearson correlation weight each position equally. Correlation is omitted
  for a constant signal or fewer than three points. The mean and sample SD
  include the reference. The CSV includes all signals, signed deltas, mean and
  sample SD regardless of plot view.
- If arithmetic is withheld, check for mixed bases, units, polarities, axis
  roles, XRD wavelengths, non-finite data, repeated or reversing positions,
  or fewer than two reference points in the overlap. Try **Raw import** if
  only some runs have been processed. **Full range** clears the bounds.
- **Save Compare Workspace** keeps the runs, reference, basis, view, interval
  and notes. **Run batch on selected runs** actually executes analyses. Use
  **Recipe run-diff** to check what was declared for two saved results, not
  to compare the measured signal values.

## Verify a saved result

In **Method**, choose **Download recipe (JSON)**, **Verify recipe**, then
**Download verification (JSON)**. On Run A the two downloads are
`synthetic_tga_a.csv.recipe.json` and `synthetic_tga_a.csv.check.json`.
The check uses the saved recipe, not unsaved changes in the controls.
AxisBench reprocesses the saved input using local resources only, without writing a result,
changing history, replacing a figure or querying a cloud catalog. On a hosted
installation, "local" means the server, not your browser.

| Evidence | Meaning |
| --- | --- |
| `status` | Overall method and measurement check. `exact` requires no method differences and exact measurements. It does not establish calibration, sample identity or scientific validity. |
| `method_differences` | Each difference has an exact parameter path. `left` is the recorded run, `right` is the recipe. Any difference makes `status` equal to `different`, even when the numbers match. |
| `measurement_status: exact` | The checked units, samples, processing outputs and events agree exactly. For TGA Run A, expect 1,551 positions, two processed curves and three steps. |
| `measurement_status: different` | Read `changed_fields` and the recorded and local values under `measurement_basis`. `first_different_sample` gives the first **one-based** position per changed array, not a source-file line. |
| `measurement_status: unavailable` | Evidence is missing. Check `unavailable_fields`, for example when the working curves belong to a newer execution. A count of recomputed positions alone does not demonstrate a match. |
| `library.rankings_equal` | For FTIR, Raman and XRD, candidate order, scores and match decision are checked separately. `false` can coexist with exact processing. `null` means at least one search had no ranked candidates; it is not agreement. |

For example, changing a minimum mass-loss threshold from `0.5` to `0.501`
can leave all three steps intact. Expect `status: different` alongside
`measurement_status: exact`. By contrast, relabeling the same DTA numbers
from µV to mV changes the measurement itself. If both the saved method and
measurements match but the candidate order changes, compare the recorded and
local catalogs before interpreting a match.

Two hashes answer different questions:

- `recipe_sha256` covers the exact downloaded recipe bytes. For example, run
  `python -c "import hashlib,pathlib,sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())" synthetic_tga_a.csv.recipe.json`
  in the download directory and compare the output to the verification file.
- `dataset_content_hash` covers the standardized data frame, **not** the
  original file bytes. New identities use fixed LF row separators. An older
  Windows digest is accepted only if the actual current rows reproduce the
  CRLF digest (`verified_legacy_crlf: true`). `recorded_content_hash` is
  the digest expected by the recipe. Units are checked separately.

### What gets replayed

The versioned recipe records the input identity, application and template
versions, processing steps and declared method context. For example, **Auto**
is a TGA choice; interpreting the input as percent is an outcome. An XRD
width in degrees can resolve to a different point count on a coarser scan.
The run keeps both; the method comparison uses the requested width. Older
point-based methods retain their counts. Changing a declared wavelength or
threshold is a real method change. A peak count, normalization outcome or
catalog request ID is not.

Strict replay uses the recorded settings, not today's template defaults.
Missing required declarations, invalid algorithms, unsupported schema
versions, contradictory identities and incompatible techniques stop replay.
If the rows changed, restore the original input to verify it.

For API clients, `POST /workspace/{project_id}/results/{result_id}/verify`
is the read-only check. `POST /workspace/{project_id}/results/{result_id}/replay`
with `{}` saves a separate result on success. An explicit input mismatch
override on replay is recorded in provenance; verification never uses it.
Only one working curve set is retained per technique and dataset. Archive
the project before rerunning if you need to verify the prior state later.

## Keep the right figure

The plot editor, report image and analysis recipe serve different purposes:

1. Jump to **Figure**. Use **Format plot** to adjust a curve or axis and the
   toolbar to add a label. Undo and Redo affect the drawing, not the
   measurements.
2. To send a standalone graphic, choose **Export image**, then the format,
   size and theme. SVG keeps vector text and lines. **Journal 1 column**
   at 300 dpi gives a 1,003 × 756 pixel PNG. Downloading it does not
   replace the figure in your report.
3. Choose **Snapshot** to keep an extra image, or **Report figure** to
   update the primary image for this result. Wait for confirmation and
   check the preview before leaving. Reopening the result preserves the
   saved image, not an editable history of every drawing action.
4. In [Report Center](http://127.0.0.1:8050/app/export), open **Generate
   Report**, choose the results and figure theme, and download the PDF or
   DOCX. An older image without the requested theme appears as captured.
   To refresh it, use **Report figure** on the analysis page and generate
   the report again.

## Reopen your work

In [Project Workspace](http://127.0.0.1:8050/app/project), choose **Prepare &
Download Archive (.axisbench)**. The action requires a saved result, figure
or history entry. Local autosave helps with restarts; it is not a portable
backup. Keep original instrument files and the paired JSON downloads too.

To restore, back up any current work first. Upload the archive, check the
filename, then choose **Load Selected Project** and **Continue loading**.
Loading replaces the current workspace rather than merging the projects.
Check the dataset and result counts, reopen a saved result and verify its
recipe. The archive keeps captured source bytes, working curves, results,
history, saved comparisons and report images, including saved theme variants.
Optional derived CSVs are not required for restoration. Older `.scopezip`
and `.thermozip` files still open, but cannot supply evidence never recorded.

Before sharing a result, review instrument conditions, units, processing
choices and warnings. Reproducing a curve does not validate a kinetic model
or confirm a material or phase. FTIR, Raman and XRD rankings are candidates
for expert review, not definitive identifications.

<details>
<summary>Regression checklist for maintainers</summary>

These are the cases to check before trusting a result:

- **Import:** intensity and counts occur in both Raman and diffraction files. Guessing the technique from the signal alone can replace a Raman shift with an angle. Preview and final import must agree. An explicit spectral unit and an inferred one must remain distinguishable; neither is a Celsius default. Real diffraction files must retain their angle and wavelength.
- **Paste and mapping:** a missing header, a ragged clipboard row, a repeated column, a stale worksheet or a previous file's mapping can shift every value. A tab-separated decimal comma must not split an XRD pair into four numbers. A generated column number is not a unit. Preview the chosen columns before saving. Changing the source must not carry a previous scale confirmation forward.
- **Examples:** a preview must not create a dataset. The downloaded CSV, probe and imported run must use the same samples. Teaching signals need identifiable names even after export. No inferred mass or heating rate should become a user declaration.
- **Recovery:** an analysis can succeed in memory while an array or peak prevents the journal from updating. A fresh server must restore the latest result, typed thermal events, original bytes, polarity, derived curves, later edits and the reason a derivative was withheld. Restoring only the pre-analysis snapshot or losing precision on the next save is a failure.
- **Recipes:** a slow redraw must not make the previous file's method or report figure available for a newly selected run. Changing the draft must not change a saved recipe. Windows and Unix record separators must not cause false input mismatches. Verify older Windows hashes against the live rows, not metadata. A changed value or reordered sample must still fail strict replay; never rewrite the original instrument bytes or the old recipe.
- **Replay integrity:** contradictory input identities, an unknown hash method, a fractional schema version, a missing or malformed processing section, or a technique that cannot use the input must not fall through to defaults. A second import with the same filename must not replace a replay. The source figure and its alternate themes must survive both automatic capture and later edits to a replay.
- **Method reuse:** a batch run after a single run must not promote the previous catalog request, calibration result, peak count or inferred mass mode to a user setting. A real edit (including a declared wavelength, unit mode, matching threshold or custom reference) must survive even when a processor also writes that field. Unknown parameter groups, an invalid template identity, an empty context or an omitted method must not silently select a default during replay.
- **Measurement basis:** identical numeric rows can mean different things in microvolts and millivolts. Check the recorded axis and signal units even for thermal states without unit fields. Missing evidence is not agreement. Distinguish a change in polarity, heating rate or X-ray wavelength from a change in catalog coverage.
- **Processor fallbacks:** an unknown algorithm, an extra option, a boolean passed as a window length, a non-finite number or a broken interval must not quietly run a different computation. Do not interpret old resolved fields as new inputs. The same XRD width in degrees may span different point counts on different scans; a point-count setting without a physical width must still count as an edit. Likewise, a decision to skip an already-applied mass normalization is an outcome, not a change in what the user requested.
- **Smoothing:** Savitzky-Golay needs an order and a window. Gaussian needs a sigma, not the window from the previous filter. A template's Celsius window must not override a Gaussian sigma. A resolved XRD point count without the angular setting that produced it is incomplete, unlike an older recipe that specified points directly.
- **Verification:** an old result must not be compared with a newer run's working arrays. Missing curves are not a match. Compare actual samples, not just counts, axes or peaks; distinguish an altered curve from an altered event table. A local check must not save a new result, modify history, overwrite figures, use a mismatch override or send measurements to a cloud library. Catalog changes may alter the ranking without changing a single processed sample. Two empty rankings do not establish a match.
- **Run differences:** changing either input must invalidate a pending or visible comparison. Reversing the ordered pair must also reverse the reported parameter values.
- **Project archives:** retaining a result table but dropping the working curve can silently replace a processed comparison with a raw one. Preserve converted axes, units, peaks, derivative provenance and analysis state for every technique, including with the optional derived CSVs switched off. Do not serialize live processor objects, reuse stale CSV references on re-export, or change how older files open. A failed journal transfer must leave the original recoverable.
- **Alignment:** sorting a heating/cooling loop, dropping duplicate coordinates, filling non-finite values or extrapolating outside the overlap can invent a signal. Handle descending scans, unequal grids and partial overlap explicitly. Reject ambiguous axes and windows with too few reference points.
- **Comparability:** unlike units, roles, techniques, polarities or processing bases can make a subtraction meaningless. Keep the native traces visible when arithmetic is unavailable. A constant signal has no Pearson correlation. A replicate spread is not a confidence interval.
- **Provenance:** a saved, mass-normalized DSC curve cannot borrow its raw mW unit. Inverted transmittance is not raw transmittance. A Raman shift and absolute wavenumber can share units. A change of X-ray wavelength can move reflections even on an identical angle grid. Neither a sorted analysis result nor a selected range should hide a multi-pass input.
- **Statistics:** an invalid or empty window, one shared position, a repeated run, an absent reference, mismatched array lengths and non-finite arithmetic must not yield plausible numbers. Reference samples have equal weight, not equal intervals. The spread includes the reference. Percentage differences use percentage points, not percent change.
- **Export:** differences must point in the selected direction. The file needs to retain the reference, sample positions, units, source bases and actual values behind the figure. A stale selection must not export a previous result.

</details>
