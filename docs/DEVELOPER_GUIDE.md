# Developer Guide

[Overview](../README.md) · [User Guide](USER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md) · [Testing](TESTING.md)

## Source preview

Create the Windows environment once from the project folder:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then double-click **Start_Viewer.bat**. Keep `.venv` alongside the source files.
The launcher window logs each step and prints these commands if `.venv` is
missing. Keep it open while the viewer runs; after a dependency change, install
`requirements.txt` into `.venv` again.

## Branches and preview behavior

Experiment on **dev** and merge approved changes into **main**. The version
decides how a source run behaves:

| Source version | Behavior |
| --- | --- |
| `1.2.1-dev.1` | Development preview when running unfrozen source |
| `1.2.0` | Stable behavior, including when launched with the same BAT |

A development version (containing `-dev`) adds, in source runs only:

- **Version tag** beside the title.
- **Refresh Preview** in the toolbar (R). It restarts the preview to load saved
  code changes, keeping the window size, position and maximized state. Open
  inputs and settings reset. Wait for processing to finish before refreshing.
- **Sample auto-load** at startup and after Refresh: the first base image,
  tissue mask and mapping CSV with matching WSI names in the sample folder. Set
  that folder as `dev_preview_masks_folder_windows` in `local_paths.json` (copy
  `local_paths.example.json`; the copy is not committed). Without it, the
  project's `Masks` folder is used. If no complete sample is found, the preview
  stays open for manual loading.
  To always open a particular slide instead, set all three
  `dev_preview_base_windows`, `dev_preview_mask_windows` and
  `dev_preview_csv_windows` paths in `local_paths.json`. These take precedence
  over folder discovery. Use `_linux` instead of `_windows` for Linux paths.

Stable versions and packaged executables include none of these. Source runs
write `wsi_viewer-dev.log` and also print the log lines in the launcher window.

## Architecture

| File | Responsibility |
| --- | --- |
| [app.py](../app.py) | Entry point: main window, toolbar, shortcuts, startup, `APP_VERSION` |
| [engine.py](../engine.py) | CSV reconstruction, scoring and rendering (no Qt) |
| [wsi_tab.py](../src/wsi_tab.py) | One WSI tab: inputs, thresholds, building, Compare, results, saving; the tab bar |
| [slide_view.py](../src/slide_view.py) | Slide image view: layers, zoom, fit, pan, notice card |
| [native_controls.py](../src/native_controls.py) | Toggle switch, number and threshold fields, bottom notice |
| [native_dialogs.py](../src/native_dialogs.py) | Message (info, warning, error, with optional buttons), name, Keyboard Help and About dialogs |
| [wsi_data.py](../src/wsi_data.py) | Image reading, WSI name matching, CSV checks (no Qt) |
| [heatmap_export.py](../src/heatmap_export.py) | Anomaly percentage, saved PNGs, settings CSV (no Qt) |
| [image_captions.py](../src/image_captions.py) | WSI name and threshold captions drawn on saved PNGs |
| [view_file.py](../src/view_file.py) | Shared view files (`.wsiview`): writing, reading, checking, locating inputs (no Qt) |
| [share_paths.py](../src/share_paths.py) | Paths on network shares, whatever each computer's drive letter (no Qt) |
| [single_instance.py](../src/single_instance.py) | One window per user; a later launch hands its files to it |
| [file_tasks.py](../src/file_tasks.py) | Background jobs in the thread pool, and plain error messages |
| [icons.py](../src/icons.py) | Ring icons (tick, warning, info) drawn for the screen's scaling |
| [preview_defaults.py](../src/preview_defaults.py) | Dev preview sample from `local_paths.json` |
| [app_logging.py](../src/app_logging.py) | Rolling per-user log file and crash logging |
| [ui_theme.py](../src/ui_theme.py) | Stylesheet: every colour and shape |
| [packaging/](../packaging) | Installer build scripts, PyInstaller spec, Inno Setup script |
| [assets/](../assets) | App icon |

`app.py` adds `src/` to the import path, so its modules import each other by
name. Modules marked "no Qt" never import Qt widgets and can be tested without a
window.

Image loading, reconstruction and recolouring run in background workers. Each
tab caches the rendered heatmap of each side together with the settings it was
made with; unchanged settings reuse it without starting a worker, and
**All Tabs as CSV** reports those recorded settings.

## Messages

| Message | Where |
| --- | --- |
| The next step or a progress update | The **Results** panel in the sidebar |
| Confirmation (file loaded, PNG saved, settings exported) | The small notice at the bottom of the window |
| A problem that needs the user's attention | A `MessageDialog` (info, warning or error) |

Errors reach the dialog as plain advice from `plain_message` in
[file_tasks.py](../src/file_tasks.py). Input checks raise `ValueError` with a
message written for the user; other errors are described by what the user can
do, and their exception and traceback go to the log only.

## Shared views

A `.wsiview` file is indented UTF-8 JSON (schema 1 for manual masks, schema 2 for generated-mask assets). The writer and the
checks live in [view_file.py](../src/view_file.py); the window gathers the tab's
state with `WsiTab.view_state()` and adds the file entries in the background.

| Field | Contents |
| --- | --- |
| `format`, `schema_version` | `wsi-anomaly-heatmap-view`, `1` or `2` |
| `app_version`, `exported_by`, `exported_at` | Exporting app version, the user's name, UTC time |
| `mode`, `active_pane` | `single` or `compare`; `left` or `right` |
| `analysis` | Patch size, stride, magnifications and anomaly cutoff; must match the app's |
| `display` | `opacity` (0 to 1), `show_overlay` |
| `comparison` | `link_zoom_and_pan`, `same_thresholds` (Compare only) |
| `panes` | One per image: `side`, `files`, `thresholds`, `view` (`fit`, `zoom_percent`, `center` as image fractions), `results` (`anomaly_percent`, `nonoverlapping_patches`) |

Each of `base`, `mask` and `mapping_csv` in `files` records `share`
(`\\server\share`), `path` (inside the share, `/`-separated), `as_saved`, `size`
and `modified`. [share_paths.py](../src/share_paths.py) finds the share of a path
from the Windows drive mappings (`WNetGetConnectionW`) or the Linux mount table,
and on opening tries, in order: a drive mapped to the same share, the share's UNC
path, and `as_saved`. Files on a local disk have no share and are exported with a
warning.

Reading refuses files over 1 MB, other formats, newer schema versions, other
analysis settings, non-finite numbers, an upper threshold below the lower one, and
values outside their ranges; unknown extra fields are allowed. Writing goes to a
`.partial` file that is then renamed, falling back to a direct write where the
share refuses the rename for schema 1. Schema 2 requires atomic publication.
Generated masks are binary PNGs in a new companion assets directory, referenced
by validated relative paths. Provenance includes dimensions, profile/dependency
versions and a canonical pixel hash; import verifies exact pixels before build.
No automatic regeneration is performed for missing or changed assets.

Opening a view reads and locates it in the background, shows a summary, then
reuses the current idle tab when neither side has inputs, or creates a new tab:
`WsiTab.start_import()` loads the images in a worker, sets the
mode and settings, builds the distance maps and renders; `finish_import()` restores
each side's navigation with linking paused, then compares the results. A failure
removes the tab. The tab's `imported` details drive the tab bar's imported icon and
tooltip.

The installer registers `.wsiview` for the current user. The app listens on a
local channel per user (`single_instance.py`): a second launch, such as a
double-clicked file while the app is open, sends its file paths there and exits.
Refresh Preview never hands over, since its new window starts while the old one
closes.

The user's name is stored with `QSettings` (`user/name`), and the last view folder
as `views/folder`; neither is tied to the app version.

## Calculations

### Reconstruction

For original inference CSVs, reconstruction follows `knn_ood_multi_input.py`:

- Average overlapping raw distances, treating labels 3, 4 and 5 as zero
  contributions.
- Skip patches with negative origins.
- Normalize after averaging.
- Colour with JET; grey blur and QC areas using a 15×15 closing kernel for two
  iterations; leave everything outside the tissue mask transparent.

Equal lower and upper thresholds use a binary cutoff. The saved `ood` column is
not used for recalculation.

For threshold-analysis CSVs containing `new_Labels`, the viewer uses those
updated labels for blur, QC and the anomaly percentage. It averages all raw
distances as in `threshold_analysis.py`, without zeroing blur and QC distances.
Saved `ood` and `new_ood` scores are recalculated from raw distances at the
current thresholds.

### Results

- **Anomaly percentage**: label-0 patches with a normalized score greater than
  the fixed cutoff of 0.25, as a share of all label-0 patches. It uses all
  overlapping input patches, not pixel area. Results are cached per threshold
  pair and recalculated when a rebuild replaces the patch data.
- **Non-overlapping patches**: distinct CSV coordinates on the fixed
  224-pixel-spaced subgrid starting at `1_1` (every second row and column of the
  112-pixel-stride input). Missing CSV patches are not invented; duplicate
  coordinates and skipped negative-origin border patches are excluded. This is a
  selected subset of the existing CSV, not a new extraction or tissue-area
  estimate.

### Name matching

Inputs in a tab must have matching WSI names. The check ignores case, known image
and slide extensions, the CSV extension and the tissue mask suffix `_mask`.
Reconstruction checks the names again. It compares filenames, not image contents.

## Logging

Logs are written per user to `%LOCALAPPDATA%\WSIAnomalyHeatmapVisualizer\logs\`:
`wsi_viewer.log` for the installed app and `wsi_viewer-dev.log` for source runs.
Files roll over at 1 MB and keep three backups. Exports log under **Export**,
opened views under **Import**. Unexpected errors are logged with
their full details by [app_logging.py](../src/app_logging.py). See the
[User Guide](USER_GUIDE.md#log-file) for the line format.

## Machine-specific paths

`local_paths.json` holds paths for one computer and is not committed; copy
`local_paths.example.json` to create it. A `<key>_windows` or `<key>_linux`
entry is preferred over the plain key, so one file can serve both systems.


## Automatic mask loading

`tissue_masks.py` holds the compatibility algorithm and immutable binary results;
`mask_session.py` owns live leases and a separate 128 MiB idle LRU. `wsi_loading.py`
captures source identity before analysis reads and returns a transactional base/
lease result. No CSV thresholds or reference masks affect tissue generation.
Each window has a single-worker analysis pool for WSI loading/generation and
distance reconstruction, separate from the detail-tile pool. Staged signals and
cooperative cancellation keep the GUI responsive. Results are applied only if
the request token, Slide and input revision still match. Duplicates clone leases
without file reads; replacement, clear and tab/window close release ownership.
Install optional `requirements-wsi.txt` and `requirements-masks.txt` for this
source workflow. Installer bundling/licence and loaded-memory checks remain
pending. Session library setup and toolbar consolidation are implemented.


## Session slide library

slide_library.py parses TXT paths and indexes immediate CSV filenames into
immutable snapshots; lookup/ranking does no file IO. library_controller.py owns
a separate one-worker indexing pool and coalesces reloads using revision guards.
No library configuration is written to QSettings or local_paths.json. Each
right-card LibraryControls mirrors the window controller; changes do not touch
Slide objects or imported modification tracking.

library_search.py adapts the supplied SearchBox/SuggestionPopup: painted soft
shadow, 170ms height animation, six visible rows, escaped highlights, explicit
keyboard/mouse selection and path-based identities. The toolbar groups commands
under Menu and Help beside search. Ctrl+F focuses the main search. Missing mappings are indicated by filename coverage only.

Window.open_library_slide resolves current index identity, coalesces pending
requests and focuses only matching WSI/CSV/generated-profile views. New requests
snapshot files and display preferences. New search loads start with blank LT/UT
and disable shared thresholds for the destination Compare pane.
WsiTab.start_library_load uses the existing single analysis worker and request/
revision guards. wsi_loading.load_library_study validates CSV first, reads WSI/
obtains mask, reconstructs/QC-cleans, and checks source/CSV freshness before
transactional UI publication. Failure/cancellation releases mask leases and leaves
a retryable empty tab. Rendering remains on the existing preview pipeline.


## Workspace interaction

`slide_picker.py` provides responsive empty-pane cards, floating scrollable
library matches and an Open Tabs popup restricted to Single-mode sources.
Clearing a pane retains the surviving pane and its mask ownership, even when
they share a Slide. `workspace_loading.py` displays real preparation progress
without applying graphics effects to large WSI views. Routine heatmap render
jobs suppress the loading veil; zoom gating retains saved navigation anchors.
