# Testing and Validation

[Overview](../README.md) · [User Guide](USER_GUIDE.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md)

Use these repeatable checks when reviewing a change or preparing an installer.
They describe expected behavior rather than a log of past test runs.

## Automated tests

The test suite lives in `tests/`, which is kept locally and is not part of the
repository. Run it on Windows from the project root:

```powershell
.venv\Scripts\python.exe -m unittest tests.test_zoom_fit tests.test_controls tests.test_logging_export tests.test_shared_views -v
```

| Module | Covers |
| --- | --- |
| `test_zoom_fit` | Default window size, Fit, typed zoom and Compare views sharing the fit |
| `test_controls` | Build Heatmap availability, shortcuts, tabs, Compare, saving PNGs, captions, the sidebar and dialogs |
| `test_logging_export` | Log files, crash logging, progress reporting and the settings CSV |
| `test_shared_views` | Share paths across drive letters, the `.wsiview` format and its checks, export and open round trips, the imported tab, missing and damaged files, handing files to the running app |

Set `WSI_TEST_HIDE=1` to run the windows off screen. The tests never start a real
render from their small sample heatmaps and never wait for a click.

For focused drag and wheel-pan timing, run
`.venv\Scripts\python.exe -m unittest tests.test_navigation_performance -v`.
Keep its windows visible and unobscured. It compares full and minimal viewport
updates on synthetic 3000 × 2000 heatmaps at 125% zoom, in Single and linked
Compare. After a warm-up it reports input-processing median/p95/max, paint-handler
timing, and repaint counts. Timings include Qt event processing, not display
presentation or compositor latency; they are advisory rather than hardware-dependent
pass limits. Test windows alone change update modes; the app's settings stay as-is.

Image navigation uses full viewport updates, smooth pixmap scaling,
and cached heatmaps. Showing or dismissing a centred notice keeps the same
update mode. Check these behaviors
with `python -m unittest tests.test_zoom_fit.HeatmapNavigation -v`.

For the sidebar drawer and Keyboard Help layout, run
`.venv\Scripts\python.exe -m unittest tests.test_sidebar_drawer -v`.
Check Ctrl+B and the arrow handle, fixed control sizes during the slide, rapid
reversal, Fit, manual zoom/pan, linked and independent Compare navigation, cached
heatmap identity, per-tab state, and no modified mark from opening/closing the
drawer. Keyboard Help should fit without scrolling on a sufficiently large
screen, retaining scroll access on smaller screens. Also try repeated transitions
locally and over Remote Desktop; automated timings do not measure remote display
delivery or prove its contribution to perceived lag.

For Compare toggling at manual zoom, run
`.venv\Scripts\python.exe -m unittest tests.test_zoom_fit.CompareNavigation -v`.
Check repeated off/on toggles preserve both centres and zoom levels, linked
views follow pans made in Single mode, and different WSIs retain independent
positions when Compare reopens.

Direct WSI Stage 1 has focused checks in `tests.test_wsi_sources`, using fake
OpenSlide objects and synthetic PNGs rather than real slide files. Run
`.venv\Scripts\python.exe -m unittest tests.test_wsi_sources -v`.
On Windows, also manually load each sample SVS with its existing mask/CSV in
both input orders, use Compare, and export/reopen a `.wsiview`. Check the same
analysis dimensions and CSV results as the PNG workflow; blended pixels need
not be identical. Check that a mismatched mask or unsupported level is rejected
and the existing loaded inputs remain available after a failed replacement.
Real WSI reads and GUI checks are run by the user, not the agent.

Stage 2 focused tests are `tests.test_wsi_tiles`: bounded geometry, resolution
selection including DPR and reduction between levels, overlap, independent
alpha overlay, unchanged RGB exports, stale results, hidden panes, linked
Compare/cache sharing and errors. Read recovery checks cover a transient
failure, a persistent failure with one retry only, fresh-handle reopening, no
duplicate reads of completed tiles, cancellation during retry backoff, geometry
changes without retry, one shared handle across jobs until the WSI is no longer
shown, replacing a broken shared handle, and pausing only failed tiles before
asking for them again. Zoom
checks cover retained detail until replacement and the shared 64-item limit.
Additional regressions cover retiring a source during a delayed open, deferring
close until all readers return, replacing a broken handle while another reader
still holds it, loading healthy regions after an unreadable first tile, stopping
after three failed jobs per tile and resetting only the recovered tile's budget.
These checks use fake readers and deterministic thread synchronization.
Run `.venv\Scripts\python.exe -m unittest tests.test_wsi_tiles tests.test_wsi_sources tests.test_zoom_fit.HeatmapNavigation tests.test_zoom_fit.CompareNavigation tests.test_sidebar_drawer -v`.
Workers use fake OpenSlide readers in these tests; no company slides are read.
Manually zoom a WSI to 200–400% with overlay hidden, wait for detail, pan, then
show the overlay and vary opacity. Compare with the PNG at the same analysis
zoom. Check boundaries stay attached, percentages/patch counts do not change,
and sidebar/Compare toggles preserve focus. Check shared-drive behavior on real
data before drawing performance conclusions. PNG exports remain analysis-level.
For a manual WSI pan trace, run `.venv\Scripts\python.exe tests\trace_pan.py`,
load a WSI with its mask/CSV, wait for detail at 200–400%, then drag with overlay
both off and on. The tracer watches the actual SlideView paint path, but does
not separately time native opens or tile decodes; its background-job count is
not a tile-job count. Compare cold and cached pans and note zoom, display
scaling, viewport and memory. Synthetic pan timings are not a WSI benchmark.

To look at every warning and notice dialog one after another, run:

```powershell
.venv\Scripts\python.exe tests\show_dialogs.py
```

## Review checks

Load a matching base image, tissue mask and mapping CSV, then check:

| Check | Expected result |
| --- | --- |
| Load a tissue mask from another WSI | Rejected with **WSI Names Do Not Match**; the existing inputs stay |
| Enter both thresholds and press Enter | The heatmap builds and focus returns to the image |
| Zoom into a heatmap and drag diagonally, in Single and linked Compare | No stale strips; the overlay stays aligned, zoom stays fixed, and both linked views follow |
| Compare different WSIs, including a shared view saved with navigation linked | Link Zoom and Pan is off and disabled; Same Thresholds for Both remains available |
| Edit an imported threshold, then restore its original value | M appears after the name, then disappears; copied WSI name stays unchanged |
| Close a modified imported view | Export Updated View, Discard Changes and Cancel; cancelled or failed export keeps the tab open |
| Enter an upper threshold below the lower one | No heatmap is drawn for it; the Results panel explains why |
| Change a threshold, then export at once | The CSV holds the thresholds of the heatmap on screen, and the confirmation says a heatmap does not show its latest thresholds yet |
| Save a PNG twice | The second file gets `_1`; both carry the WSI name and thresholds in their caption |
| Turn on Compare, click **Use the Same WSI as Left** | The right shows the same WSI with empty thresholds; zoom and pan are linked |
| Clear the left side in Compare with another WSI on the right | **Use the Same WSI as Right** appears; clicking it keeps the right's thresholds and heatmap |
| Compare two WSIs with long names | The tab reads like `11a639ce…160216 vs 6e3c923e…143918`; the tooltip lists both full names |
| Close the app while a WSI is processing | A **Please Wait** notice; the app stays open |
| Export ▾ → This View…, then open it with **Open View…** | A new tab with the arrow-into-tray mark, the same thresholds, opacity, overlay and zoom |
| Open a shared view with an empty current tab | Reuses that tab; creates one if all tabs were closed |
| Open a shared view with partial inputs or a hidden right WSI | Opens a new tab and preserves the existing inputs |
| Open that view after changing a threshold in its source tab | Unaffected: the file holds the exported settings |
| Open a view whose CSV was moved | **Some Files Were Not Found** lists it; **Locate…** accepts only a file with the same WSI name |

## Windows installation and upgrade

On a Windows computer, with the built installer:

1. Install it. Setup needs no administrator rights and offers a desktop shortcut.
2. Open the app from the Start menu. **About** shows the stable version and no
   version tag appears beside the title; **Refresh Preview** is absent.
3. Load a sample WSI, build a heatmap, save a PNG and export the settings CSV.
4. Open **About → Open Log Folder**: `wsi_viewer.log` lists those steps.
5. Export a view, then double-click the `.wsiview` file: it opens in a new tab. With
   the app already open, a second double-click opens in the same window.
6. On another computer, or with the share mapped to another drive letter, open the
   same view: its files are found.
7. Install the same or a newer version over it: setup upgrades in place, and the
   saved name is kept.
8. Uninstall from Windows Settings: program files, shortcuts and the `.wsiview`
   registration are removed.

## Known limits

- Direct SVS/NDPI reading requires the optional OpenSlide dependencies and the
  supported analysis geometry; other inputs use a PNG, JPEG or TIFF base image.
- The WSI name check compares filenames, not image contents, and matching
  dimensions do not prove two files belong to one slide.
- A CSV alone cannot establish its coordinate scale; the fixed mapping settings
  (patch 224, stride 112, magnifications 40 and 2.5) are assumed.
- Large slides can use a lot of memory, especially with several tabs open.
- Settings are kept only while tabs are open; nothing is restored after restart.

## Windows memory recording

The memory recorder is a local developer tool under the ignored `tests/`
directory; it is not included in a fresh checkout. When that tool is available,
run `.\.venv\Scripts\python.exe -B tests\trace_memory.py` from the project
folder. A separate recorder samples a dedicated viewer process every 200ms,
including during loading/rendering. Type checkpoint labels in the terminal.
Close the viewer normally to save the final summary. No inputs open automatically.
Reports stay under the ignored tests/memory_reports directory. For repeatable
sessions, mark the empty baseline, loaded inputs, completed heatmap, first and
repeated pans, same-slide and different-slide Compare, and closed tabs after a
15-second wait. Repeat comparable load/build/close cycles five times, then
compare against the PNG workflow in a fresh process. Check for a stable plateau
rather than requiring memory to return exactly to baseline: caches and native
allocators may retain memory. Process peaks cover brief spikes between samples;
sampled private-memory maxima and system minima can miss very short changes.
The report includes working set, private/committed bytes, process lifetime peaks,
system memory headroom and named checkpoints. It measures the remote app process
when run over Remote Desktop; other users can affect system-wide headroom.

## Duplicate tab

Local focused checks: `.\.venv\Scripts\python.exe -m unittest tests.test_duplicate_tab -v`.
They use synthetic arrays, with no real input files or WSI reads. The checks
cover duplication from an inactive tab, adjacent placement, cache reuse without
reconstruction, replacing every input independently, settings/navigation/sidebar
preservation, same-WSI and different-WSI Compare, a hidden right pane, empty tabs,
busy/import guards and ordinary duplicate tabs from imported views. The existing
tab-menu layout check in tests.test_controls.TabNames is updated for the action.

Manually right-click a loaded tab, duplicate it and replace the mask, CSV and
base image in separate copies. Verify the originals retain their inputs and
heatmaps. Also duplicate a Compare tab with different thresholds and a manually
panned image; verify the copy starts at the same view with no duplicate suffix
or import/modified marker. Close either tab and continue working in the other.
