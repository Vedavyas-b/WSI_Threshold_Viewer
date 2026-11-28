# Testing and Validation

[Overview](../README.md) · [Getting Started](GETTING_STARTED.md) · [User Guide](USER_GUIDE.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md)

Use these repeatable checks when reviewing a change or preparing an installer.
They describe expected behavior rather than a log of past test runs.

## Two-monitor compare on one screen

Development builds run from source (`Start_Viewer.bat`, which passes `--preview`)
always show the Dual badge at the end of the **Compare** row, even with one
monitor. With Compare on, clicking it makes that tab a Dual tab and opens the
second window maximized on the same screen, so it can be tried without a second
monitor. Switch between the windows with Alt+Tab or place them with Win+arrow keys.

Check with several tabs, for example five Compare tabs with Dual on for the first
and third:

- Only the Dual tabs appear in the second window's strip, in the main window's
  order; turning Dual on for the second puts it between them.
- Picking a tab in either window (click, Ctrl+Tab) picks it in the other; Ctrl+Tab
  in the second window steps through the Dual tabs only.
- On a tab without Dual, the last Dual tab's image fades under **Compare Tab
  Selected** (or **Single-Image Tab Selected**) and its sidebar fades to disabled;
  a Dual tab fades it all back.
- Turning Dual off for the last Dual tab closes the window; closing the window
  turns Dual off everywhere.
- Both windows line up: header, tab row, image area and every sidebar row.

Release builds, or `app.py` run without `--preview`, show the badge only with a
second monitor in Extend mode; with one monitor it is hidden but keeps its room.
A final check needs a real second display.

## Screenshots for the guides

The screenshots in [Getting Started](GETTING_STARTED.md) are taken by a capture
script that, like the tests, is kept locally and is not part of the repository:
`ignore\tools\capture_screenshots.py`, with its notes in
`ignore\CAPTURING_SCREENSHOTS.md`. It loads small synthetic demonstration files,
never patient slides, and keeps user settings separate. Run it on a visible
Windows desktop without `WSI_TEST_HIDE`; `--replace` archives the previous set:

```
.venv\Scripts\python.exe ignore\tools\capture_screenshots.py --replace
```

The captures simulate monitor availability; they do not replace testing on a
real second display.

## Automated tests

The test suite lives in `tests/`, which is kept locally and is not part of the
repository; it must be present locally to run these commands. Run them on
Windows from the project root, in a `.venv` set up from `requirements.txt`.

Set `WSI_TEST_HIDE=1` to run the windows off screen. The tests never start a real
render from their small sample heatmaps and never wait for a click. They use
synthetic arrays, temporary TXT/CSV/PNG files and mocked OpenSlide readers; no
real slide or company dataset is read.

Tests that measure text (the no-tabs card's width in `test_empty_workspace`, the
toolbar collection name in `test_windows_and_collection_label`) need the screen:
off screen, Qt has no fonts to measure with, so they fail there. Run them with the
variable cleared, `set "WSI_TEST_HIDE="` (in cmd it stays set for that window).

### Core application

```powershell
.venv\Scripts\python.exe -m unittest tests.test_zoom_fit tests.test_controls tests.test_logging_export tests.test_shared_views tests.test_duplicate_tab tests.test_threshold_sliders_and_reset tests.test_normalized_mapping tests.test_pane_titles tests.test_second_monitor tests.test_zoomed_png -v
```

| Module | Covers |
| --- | --- |
| `test_zoom_fit` | Default window size, Fit, typed zoom, heatmap navigation and Compare navigation (`HeatmapNavigation`, `CompareNavigation`). Its typed-zoom tests use the zoom percentage field, which the Zoom bar replaced |
| `test_zoom_magnification` | The Zoom bar: the magnification readout, Fit and 2.5x to 40x (never taking focus), a magnification gliding to the place clicked or keeping the centre, Fit and F gliding back, F mid-glide landing on Fit, dragging stopping a glide, linked images gliding together |
| `test_threshold_sliders_and_reset` | The threshold slider (steps that suit the track, normalized distances, examples inside the track), wheel rules, the different-scales note, the anomaly score in Results, Esc in fields, Reset for shared views |
| `test_pane_titles` | The title row over each image (Enter and Esc, never widening the window), titles in Results, saved PNG captions, shared views and the modified state |
| `test_zoomed_png` | Save Visualization PNG following the view: the whole slide at Fit, the visible region when zoomed (cropped, enlarged, `_zoom` name) |
| `test_second_monitor` | Compare across two monitors (a second screen is pretended): the right image moving to its own window by itself and back, following tabs, Compare off, closing, a lost second screen, the window's layout, the right thresholds moving over and back, and the shared controls kept in step |
| `test_normalized_mapping` | Normalized mapping CSVs, plain and with `new_Labels`: loading, anomaly percentage and anomaly score |
| `test_run_names` | Run Folder Names: the built-in names, added names adding to them (never replacing), names refused (paths, `*` in folder names, repeats), a broken or hand-edited names file, a missing heatmap or mapping folder naming the run's folders to add, a settings file under another name offered and then read (magnification, stride, thresholds), and the dialog adding, checking, removing and saving names |
| `test_run_folder` | The run folder (and the WSI name check reading a heatmap mask's folder, SSIM blur masks, Blur %, a run folder per Compare side, the source chip and Choose Run Folder keeping the image): finding its slide list (named like its folder, or the only one), mapping and heatmap folders, heatmaps as masks by the not-black rule, the collection and disk check, the drop zone, no gap under the box, the loading card fitting in the box |
| `test_run_and_ssim_fixes` | SSIM blur in every organ's `Blur_Mask`; a shared view keeping its SSIM blur (read again on opening, one warning when the mask is gone, none without SSIM); the view file's `ssim_blur` entry checked, located and refused when invalid; a stale slide list corrected by the run settings file in the mapping folder or beside the list, a settings file under another name offered, and messages naming the run's own settings file |
| `test_review_fixes` | A shared WSI split when either side gets a new file, Copy View to the clipboard, Clear Collection, the new-tab hint naming the search |
| `test_share_alias` | Slide paths on cl002 read from cl006: Linux, UNC and mapped-drive paths, Linux paths on Windows, WSI lists and shared-view entries |
| `test_run_settings` | Magnification and stride, and thresholds from the config (`custom_th`, percentiles, typed thresholds kept): reading `config_knn.json` (beside the CSV or the mapping folder, lists, unusable files), patch placement at 5x to 40x, locked fields with a config, the dropdown panel, rebuilding on a change, one setting for every tab, going back after a failed change, the right image's own fields, views, edit history and the settings CSV |
| `test_organ_settings` | The organ settings file (`*_ivfpq*.json`): thresholds, magnification (the highest) and stride for the config's `organ`, found beside the config or in mapping only (never at a path the config names), the config's own values first, top-level keys only, the organ in any letter case, names added in Run Folder Names, and a reason (never silence) for no file, no organ, unusable values and two files that disagree |
| `test_recent_side_runs` | Runs opened before for a Compare side: kept newest first, one per run, the last five, never the main collection; offered in the empty side's card (an Opened Before section like Open Tabs) and the side chip's menu (with the main collection to switch back to), long names shortened with the full name as tooltip; the card's long title shortened; a click in the card's search listing every slide, never focus landing by itself; used without reading the folder again; the main collection and a side's own run refused with a notice |
| `test_difference_map` | Show Difference: the agreement map's colours (both, left only, right only, neither clear), the 0.25 cutoff matching the anomaly score, equal thresholds, blur grey and left out, only tissue of both masks, other sizes refused, bands matching one pass, one group coloured with blur kept; the switch drawing it on the right image with the shares in its Show panel, a Show choice drawing one group without comparing again, kept for new thresholds and back to All when off, Compare's options in one card shown only in Compare, the switch drawing on the right image with the left as the reference (notice, reference line, Only in reference / Only in this image), Only in this image in green, each image's eye hiding only its own overlay with H following the selected image, reused when turned on again, made again for new thresholds, turned off by another WSI, kept with Compare off, a missing distance map explained, and the coarse map while a handle is dragged |
| `test_heatmap_listing_progress` | A run folder's load: the bar moving in even steps while each WSI's heatmap is looked up (N/M WSI folders checked), only forward, the lookups' share of the bar, the same collection as before, an unchanged reload still moving then ending, a missing heatmap folder an error rather than a crash, listing with and without counting finding the same heatmaps |
| `test_dark_mode` | Light mode exactly as before (the style sheet and every colour unchanged), every style colour with a dark one, a colour with two jobs told apart, the moon beside Help starting light, every window switching and back with the choice remembered (never written to the real settings), the palette put back, painted parts following, saved pictures unchanged |
| `test_rns_mapping` | Rare-normal-suppression CSVs with `laplacian_label` instead of `Labels`: same map, blur and labels as the `Labels` format, blurred patches left out of percentage and score, invalid values named by row |
| `test_controls` | Build Heatmap availability, shortcuts, tabs, Compare sides, saving PNGs, captions, the sidebar and dialogs |
| `test_logging_export` | Log files, crash logging, progress reporting and the settings CSV |
| `test_shared_views` | Share paths across drive letters, the `.wsiview` format and its checks, export and open round trips, the imported tab, missing and damaged files, handing files to the running app |
| `test_duplicate_tab` | Duplication from an inactive tab, adjacent placement, cache reuse without reconstruction, independent input replacement, preserved settings/navigation/sidebar, same- and different-WSI Compare, a hidden right pane, empty tabs, busy/import guards, duplicates of imported views |

### Sidebar and navigation

```powershell
.venv\Scripts\python.exe -m unittest tests.test_sidebar_drawer tests.test_sidebar_scroll tests.test_zoom_fit.HeatmapNavigation tests.test_zoom_fit.CompareNavigation -v
```

| Module | Covers |
| --- | --- |
| `test_sidebar_drawer` | Ctrl+B and the arrow handle, fixed control sizes during the slide, rapid reversal, Fit and manual zoom/pan, linked and independent Compare, cached heatmap identity, per-tab state, no modified mark; Keyboard Help fits without scrolling on a large screen and scrolls on smaller ones |
| `test_sidebar_scroll` | The 5 px inset hover scrollbar, overflow-only visibility, stable card and viewport geometry, content-only scrolling, hidden WSI view scrollbars with preserved navigation ranges |

`CompareNavigation` also checks that repeated Compare off/on toggles preserve
both centres and zoom levels, that linked views follow pans made in Single mode,
and that different WSIs keep independent positions.

### Direct WSI reading and detail tiles

```powershell
.venv\Scripts\python.exe -m unittest tests.test_wsi_sources tests.test_wsi_tiles -v
```

| Module | Covers |
| --- | --- |
| `test_wsi_sources` | Analysis-level selection and geometry checks with fake OpenSlide objects, both input orders, rejected mismatched masks and unsupported levels, inputs kept after a failed replacement |
| `test_wsi_tiles` | Bounded geometry, resolution selection including display scaling and reduction between levels, overlap, the separate overlay layer, unchanged RGB exports, stale results, hidden panes, linked Compare and cache sharing; read recovery (one retry with a fresh handle, no duplicate reads, cancellation during backoff, one shared handle per shown WSI, replacing a broken handle, pausing only failed tiles, at most three failed jobs per tile); retained detail during zoom and the shared 64-item limit |

### WSI loading and older shared views

```powershell
.venv\Scripts\python.exe -m unittest tests.test_generated_views tests.test_loading_progress tests.test_workspace_loading -v
```

| Module | Covers |
| --- | --- |
| `test_generated_views` | Older views' portable single and Compare mask assets, corruption, missing assets, atomic schema-2 publication, schema-1 compatibility, per-pane overlay visibility round trips |
| `test_loading_progress` | Determinate progress signals, monotonic completed steps, cached masks, failure before completion, library reconstruction progress, simultaneous stage and fraction signals |
| `test_workspace_loading` | The loading card's visibility without sidebar scrolling, centred and pane-scoped layout, real progress, cancel/error cleanup, resize, unchanged pixels and transforms, no opacity effect on WSI views, fades between phases, no flash after fast completion |

These checks do not measure real-slide memory or timing.

### Slide library and search

```powershell
.venv\Scripts\python.exe -m unittest tests.test_slide_library tests.test_library_workflow tests.test_library_indicators tests.test_library_focus tests.test_search_suggestions tests.test_mapping_issues_dialog tests.test_button_focus -v
```

| Module | Covers |
| --- | --- |
| `test_slide_library` | TXT parsing, filename coverage, missing and ambiguous mappings, duplicate slide names, ranking |
| `test_library_workflow` | Session reset, mirrored sidebar controls, coalesced stale reloads, search keyboard/focus/animation, no file access per query, 10k-name timing (advisory), request and default snapshots, tab reuse and focus, manual overrides, cancellation/retry, CSV checks before expensive work |
| `test_library_indicators` | Selected paths and input indicators, search readiness after Load Collection, missing matches and coverage warnings |
| `test_library_focus` | Focus returning to the current image after choosing or cancelling a selector |
| `test_search_suggestions` | Found/missing/ambiguous statuses, aligned right-hand labels, matching search and popup widths, narrow-field elision, full-name tooltips |
| `test_mapping_issues_dialog` | Light palette, wrapped and selectable issue rows, no horizontal scroll, screen bounds, clearing the View Missing launcher on dismissal |
| `test_button_focus` | Mouse versus keyboard focus on push and tool buttons, plain-area and other-button clicks, popup focus restoration, unaffected text entry |

### Compare inputs and pane cards

```powershell
.venv\Scripts\python.exe -m unittest tests.test_compare_inputs tests.test_compare_library tests.test_input_pickers -v
```

| Module | Covers |
| --- | --- |
| `test_compare_inputs` | Open Tabs eligibility (Single-mode only), independent reuse without source reads, stale selections, per-pane zoom and overlay with switch animation, one CSV control in each Manual Inputs, selected-pane replacement and ticks, missing-chip labels, threshold messages naming one or both sides, rendering a valid side while the other waits, threshold-gated zoom |
| `test_compare_library` | The pane card's sections and setup guidance, every match listed and scrolling, missing CSV refusal, keyboard selection, Escape and ambiguity, loading left or right without a new tab, preserved other-side inputs/zoom/thresholds/opacity/overlay, stale results, mask review rejection, cancellation/retry with the original CSV, shared threshold edits, the independent top search and its Ctrl+F |
| `test_input_pickers` | Raster-only Manual Inputs wording and filters, rejecting a typed WSI path, inputs unchanged on rejection, no direct WSI controls, indicator and replacement chips, retained shared-view WSI support |

### Performance and tracing tools

- `.venv\Scripts\python.exe -m unittest tests.test_navigation_performance -v`
  compares full and minimal viewport updates on synthetic 3000 × 2000 heatmaps
  at 125% zoom, in Single and linked Compare. Keep its windows visible and
  unobscured. After a warm-up it reports input-processing median/p95/max,
  paint-handler timing and repaint counts. Timings include Qt event processing,
  not display presentation, and are advisory rather than pass limits.
- `.venv\Scripts\python.exe tests\trace_pan.py` traces a manual WSI pan: load a
  WSI, wait for detail at 200–400%, then drag with the overlay off and on. It
  watches the SlideView paint path but does not time native opens or tile
  decodes. Note zoom, display scaling, viewport and memory; synthetic pan timings
  are not a WSI benchmark.
- `.venv\Scripts\python.exe tests\show_dialogs.py` shows every warning and notice
  dialog one after another.

`test_memory_monitor` covers the memory recorder's report calculations, not the
app.

## Manual checks with real slides

Run these on Windows with real data. Measure memory and shared-drive
responsiveness separately before drawing performance conclusions.

**Dark mode.** Click the moon beside Help: the whole window fades to dark, the
title bar too (Windows 11). Look over every part in dark mode: the tab row, the
sidebar (switches, fields, the Show panel, the drop zone, the loading card),
Compare's pane cards and search lists, menus, dialogs, tooltips, the copy notice
and a Dual tab's second window (it switches too, and its header still lines up
with the main one). Slides, heatmaps and the difference map look the same as in
light mode; a saved PNG is identical in both modes. Close and start the app: it
opens in the mode you left. Light mode looks exactly as before.

**Slide library.** Select a TXT with SVS and NDPI paths, a mask folder, and a
mapping folder missing some CSVs. Click **Load Collection**. Check the coverage
count and **View Issues**; unique,
ambiguous and missing-CSV searches; Ctrl+F, arrows, mouse and Escape; layout at a
screen edge and at 125% and 150% display scaling. Open two slides, change the
TXT and click **Reload Collection**: only the TXT should be indexed. Add and
remove files from the selected folders, then reload and check the counts. Click
Reload again without changes and check the no-change notice. Test a failed
reload, then close and restart the app and confirm the collection selections
are empty. During a load of a large mask folder, click **Cancel Loading**: the
button shows Cancelling…, then Load or Reload Collection; the previous collection
and the teal dots stay, and a second load is faster for the masks already checked.
While it loads, the bar waits at 0% while folders are listed, then moves steadily
(no long holds followed by jumps), and the percentage matches the bar's fill. Load
a run folder on the shared drive: the bar moves while the card reads **N/M WSI
folders checked**, instead of waiting at 0% and jumping to the end.
Choose a folder before loading: its button shows a teal dot centred on the text's
middle (check at 100%, 125% and 150% display scaling), not an amber mark.

**Supplied masks.** Open a slide through the library. Check the stage progress,
the threshold prompt and normal results. Try Cancel/Retry, replacing the mask
manually, Duplicate Tab and both Compare sides. Open a WSI or base image alone
with Manual Inputs: it shows and zooms, and no mask is made for it. If you have
a view shared by an older version with a mask assets folder, copy both to
another location and reopen it; a missing or changed mask asks you to locate it.

**WSI detail.** Zoom a WSI to 200–400% with the overlay hidden, wait for detail
and pan, then show the overlay and vary opacity. Compare with the PNG at the same
analysis zoom: boundaries stay attached, percentages and patch counts do not
change, and sidebar and Compare toggles keep focus. PNG exports stay at analysis
resolution.

**Compare cards.** In an empty tab, turn on Compare and search from each side
with a short query; check that every match is listed and scrolls, that the
floating list does not move the controls below, and that **Use Slide from Tab**
and **Manual Inputs** work. Shrink the window and check the card still fits.

**Duplicate Tab.** Right-click a loaded tab, duplicate it and replace the mask,
CSV and base image in separate copies; the originals keep their inputs and
heatmaps. Duplicate a Compare tab with different thresholds and a panned image;
the copy starts at the same view with no suffix or import/modified mark.

**Sidebar drawer.** Open and close the drawer repeatedly, locally and over Remote
Desktop. Automated timings do not measure remote display delivery.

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
| **Menu ▾ → Export → This View…**, then open it with **Menu ▾ → Open Saved View…** | A new tab with the arrow-into-tray mark, the same thresholds, opacity, overlay and zoom |
| Open a shared view with an empty current tab | Reuses that tab; creates one if all tabs were closed |
| Open a shared view with partial inputs or a hidden right WSI | Opens a new tab and preserves the existing inputs |
| Open that view after changing a threshold in its source tab | Unaffected: the file holds the exported settings |
| Open a view whose CSV was moved | **Some Files Were Not Found** lists it; **Locate…** accepts only a file with the same WSI name |

## Windows installation and upgrade

On a Windows computer, with the built installer:

1. Install it. Setup needs no administrator rights and offers a desktop shortcut.
2. Open the app from the Start menu. **About** shows the stable version and no
   version tag appears beside the title; **Refresh Preview** is absent from
   **Menu ▾**.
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

- Direct SVS/NDPI reading requires the supported analysis geometry; other
  inputs use a PNG, JPEG or TIFF base image. Check the installed app opens a
  library slide before distributing a build.
- The WSI name check compares filenames, not image contents, and matching
  dimensions do not prove two files belong to one slide.
- A CSV alone cannot establish its coordinate scale. Magnification and stride come
  from the run's `config_knn.json`, or from the sidebar when it has none; patch 224 and
  mask magnification 2.5 are assumed.
- Large slides can use a lot of memory, especially with several tabs open.
  Memory while loading a WSI has not yet been measured.
- Open tabs and library TXT/folder selections are session-only. User name and
  last export folders keep their per-user preferences.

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


## Supplied-mask release packaging preflight

Run without creating an installer or opening slides:

```cmd
.\.venv\Scripts\python.exe -m unittest tests.test_release_packaging tests.test_generated_views -v
.\.venv\Scripts\python.exe -B packaging\check_release_dependencies.py
```

The first command checks canonical saved-mask hashes and the mocked PyInstaller
manifest, including native WSI binaries/metadata and the SciPy/scikit-image
exclusions. The second imports actual Windows dependencies and the app under a
guard rejecting SciPy and scikit-image, then verifies a tiny synthetic mask.
It does not open the GUI, read a WSI or build an installer. Actual frozen-app
startup, native tile reading, bundled licence contents and install/uninstall
still require an explicitly authorized Windows build and smoke test. Stable
app/Inno/numeric versions will be synchronized at release finalization; current
dev versions intentionally fail the installer build guard.


## Candidate build verification and cancellation

```cmd
.\.venv\Scripts\python.exe -m unittest tests.test_release_artifacts tests.test_release_packaging tests.test_release_collection_ui -v
```

Artifact tests use fake EXE/DLL/metadata/TOC fixtures and do not build or execute
programs. The collection cancellation regression runs a bounded mock worker,
cancels it, changes collection configuration and checks Retry still uses the
original supplied mask/CSV paths. Actual frozen/native/installed cancellation
still needs manual acceptance; those flags remain false in the build report.
