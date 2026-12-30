# Browse a native collection

## Development

Build the sibling nwb-reader with `npm run build` before installing this
viewer. Run `npm ci` here on first use or after rebuilding that dependency
if npm installed a copy. Keep the sibling NicePool element built as below.

Run `npm run dev` (or `npm run dev:nwb`) for the saved 001261 NWB collection.
Run `npm run dev:zarr` for Zarr waveforms. Open the loopback URL Vite prints, then choose Open hosted collection.
Append `?demo` to skip the landing page. No analysis or copying is required. Use `PROFILE=1 npm run dev`
to log served data paths, HTTP status and ranges. Stop with Ctrl+C.

The toolbar shows the current collection. Open the Overlays menu to toggle
epochs, thresholds and peaks. Click outside or press Escape to dismiss it.
The Vue shell manages the panels and footer. TypeScript adapters render
waveforms, tables, inspector fields and NicePool. The viewer opens NWB only
on a sweep cache miss. It resolves saved response and command names through
the indexed reader, with discovery for unindexed inputs. The converted
sweeps are cached once in the viewer.

## Review workspace

Click the SanPy2 name to return home and resume or replace a collection.
File List opens a second view of the same catalog. Both lists share selection
and have independent searches and columns. Use the sweep toolbar to hide
the top list. Drag a divider to the edge to collapse its panel, then use
its toolbar button to restore the previous size. A focused divider supports
arrow keys to resize and Enter to collapse. The plots share a bottom time
axis and fill the remaining height. Long tables scroll independently.
Pooled analysis opens independently on the right. Other rail tools share
the left drawer.

Use the sweep toolbar to toggle the stacked dV/dt and current command plots
independently. Right-click Vm to choose one right-axis trace (dV/dt or
current command) or None. These controls reuse the loaded sweep and retain
the current time window. Click a file list header to sort, click again to
reverse, or click # to restore collection order.

Select a spike from the sweep toolbar or click a point or segment on Vm
or dV/dt. Double-click a feature or use Zoom to spike for a 20 ms view.
Previous and next preserve the window width. Escape or an empty plot
click clears the spike. Selected spike shows schema fields and saved issues.
Durations use ms and absolute times use seconds. Hover values for raw data.
The Overlays menu uses the run's spike schema. Width controls include both
endpoints. Missing coordinates suppress only the affected geometries.
 Metadata and parameter
panels read the selected recording's saved attributes and schemas on demand.
Options keeps two recordings open by default (range 1–8), each with up to
four decoded sweeps. Eviction closes the associated worker.

Right-click the list to change columns. The row number and filename stay
visible. Detection coverage is complete when at least one sweep succeeded
and none failed. Loader exclusions are counted separately.

With the included loopback servers, right-click a recording to reveal the
saved Zarr directory in Finder or Explorer, or open it on Linux. The action
uses the collection's relative recording link, never the original source.
Browser-picked folders and external hosting offer relative path copying.

## Open CG562

From the SanPy2 repository root with the browser dependencies installed, run

```sh
uv run --no-sync python scripts/native_analysis/browse_cg562.py
```

The launcher builds the browser and opens <http://127.0.0.1:8764/?demo>.
On first use it analyzes the three recordings in
`~/data/nwb/001261-draft/sub-CG562` and stores Zarr waveforms and results in
`tmp/native_analysis/cg562-zarr/`. The saved-collection notebook uses the same export.
Run `uv run --no-sync python scripts/native_analysis/browse_cg562.py --export-only`
to prepare the data without building or serving the site. Reuse checks the
collection summary, three selected runs and pooled tables. The launcher
preserves saved layouts and refuses to overwrite an incompatible export.
To regenerate after changing analysis or defaults, move the existing folder
aside first. Stop the server with Ctrl+C. Use `--no-open` to skip opening a tab.

Click a filename to inspect waveforms or go directly to **Pooled analysis**.
The recording key in the footer matches the NicePool legend. Use
**Full screen** on a small display or scroll horizontally within the workspace.

## Open another collection

Use **Open Local** on the running site. Alternatively, start the static
server from the SanPy2 repository after building once.

```sh
uv run --locked python -m http.server 8764 --bind 127.0.0.1 --directory examples/native-browser/dist
```

Open <http://127.0.0.1:8764/> and click **Open Local**. Choose the batch
folder containing the collection's `sanpy2.json`. Click a filename and
choose a sweep. Repeat Open Local to change datasets without copying files
or rebuilding. Chrome and Edge can read individual files from a read-only
directory handle. The fallback folder input enumerates files up front and
reads their contents on demand. Local data stays in the browser.

## Pooled analysis

Drag the vertical divider or use its arrow keys to change pane widths.
Choose a table in the left panel to load its schema and CSV into NicePool.
A selected run is required. Refresh table uses NicePool's replaceData to
preserve compatible workspace settings. Reopen the folder after external
changes when using the fallback folder input. Use NicePool's own JSON
control to copy a configuration. Each exported workspace becomes a named SanPy2 preset. Restore plots
reapplies that preset. Switching tables retains in-session plot changes.
New default plots have hover off. Controls open collapsed. At viewport widths
of 700 px or less NicePool can stack controls above plots even when collapsed.

Click a point to select its recording and sweep. File and FI summaries open
the first sweep. Orange dots show thresholds and purple marks the selected
spike. For a multiple selection the viewer follows only the primary row.
A selection without a primary source row leaves the current trace in place.

## Build once

The sibling mapmanager-web-components checkout must contain the built
`packages/nicepool/dist-element/nicepool-element.js` and its chunks.
Vite bundles the standalone element on demand. No separate Vue app is required.

Use a current Node and npm with the built sibling `nwb-reader/dist` present.
If starting from a fresh sibling checkout, build that package first following
its README. npm installs the local package snapshot. Repeat installation
and build after changes to the reader.

```sh
(cd examples/native-browser && npm ci && npm run build)
```

Vite bundles the HDF5 module worker. The build preserves any existing
`dist/data` folder. **Open hosted collection** reads `data/sanpy2.json`
relative to the page when you provide a hosted batch. Remote NWB files need
HTTP byte ranges and visible Content-Range headers. Use Open Local with
Python's simple server for NWB.

## Reader contract

[reader.ts](reader.ts) follows the [layout 2 links](../../docs/native-zarr-layout.md#discovery-for-static-clients)
and selected native schema 15 runs. The reader checks recording
`detection_coverage` and counts against sweep `detection_status` values.
Excluded sweeps remain viewable and do not reduce coverage. Only the index, collection CSV and row
schema are needed for browsing. The batch report and original source paths are
never used for navigation. [source.ts](source.ts) resolves access to files.
[waveforms.ts](waveforms.ts) reads one sweep at a time using Zarrita for
float64 arrays or @mapmanager/nwb-reader for standard NWB. Check the NWB
identifier, map sweep_number to sweep_id and pass the reader's opaque ID to
readSweep. Subtract the response start from both clocks and convert V and A
to mV and pA. Spike thresholds already use sweep-relative seconds and mV.
Changing recordings releases the previous NWB session.

Without a selected run, the viewer plots the recording and displays
“No analysis selected”. Successful quiet sweeps display “0 spikes detected”.
Failed sweeps display the saved error alongside their waveforms.
Regenerate batches with older analysis results before opening them.

## CG562 smoke test

With the demo running, use a second terminal in `examples/native-browser`.

```sh
npm run check
node check-local.mjs
```

The first command reads the last sweep of each recording. The second uses Chrome
to check 13, 27 and 19 threshold markers on sweep 15, all nine table counts,
workspace validation and refresh. The expected issue count comes from the
pooled issues CSV linked by the selected collection's `sanpy2.json`.
Pass local CG562 collection directories to
`node check-local.mjs` to exercise folder selection instead.

## Native NicePool defaults

Each workspace retains four plot definitions even for a single visible panel.
Use the role filter on each passive plot to switch from seal tests to stimulus
responses. The row count above the plots includes both roles.

| Table | Default measurements |
| --- | --- |
| file | Spike total, sweep total, successful and failed sweep counts by recording |
| sweeps | Spike count by sweep |
| spikes | Threshold, height, HW50 and upstroke |
| epochs | Current, start and stop times by role |
| passive | Resting Vm, input resistance, tau and fit RMSE by sweep |
| qc | Pre and post RMS, changes in mean voltage and RMS |
| fi_steps | Frequency, latency, first/last and first/second frequency ratios by current |
| fi | Observed rheobase, slope, maximum frequency and R² by recording |
| issues | Sweep by owner with filters for code and severity |

Issues without a sweep ID remain in the table and have no position on the sweep axis.

## Review saved 001261

From SanPy2 run `bash examples/native-browser/review.sh nwb` and open
http://127.0.0.1:8767/?demo. The launcher's static server supports HTTP
byte ranges, including the NWB reader's one-byte probe. It serves the
existing `tmp/native_analysis/001261-nwb` collection without analysis.
Use `zarr` instead of `nwb` for the original Zarr waveform collection.
Stop with Ctrl+C. Both use the collection's sanpy2.json as the only entry point.

Select a recording and use ↑ or ↓ in the list. Recording selection highlights
all matching pool rows while displaying the first available sweep. Explicit
sweep selection narrows the pool. Select a plot point for the reverse link.
Drag horizontally to zoom, then scroll with two fingers to pan. Fit resets.
The viewer caches four sweeps per cached recording. Raw dV/dt uses the
unfiltered voltage. Detection parameters load their schema when opened.

Run `node check-review.mjs` from this directory with the NWB site running
to exercise the Chrome workflow. For the Zarr-only reader check, start
`PORT=8764 bash review.sh zarr` and run
`npx --no-install esbuild check-lazy.ts --platform=node --format=esm --outfile=dist/lazy.mjs --bundle --packages=external && node dist/lazy.mjs`.
