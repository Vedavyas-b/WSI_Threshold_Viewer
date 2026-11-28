# Developer Guide

[Overview](../README.md) · [Getting Started](GETTING_STARTED.md) · [User Guide](USER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md) · [Testing](TESTING.md)

## Source preview

Create the Windows environment once from the project folder:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` also covers direct SVS/NDPI viewing (OpenSlide:
`openslide-python`, `openslide-bin`). Every slide uses a supplied mask, and
SciPy and scikit-image are not runtime requirements. The build preflight imports
the app and dependencies while blocking SciPy and scikit-image. The spec retains
OpenSlide native binaries and dependency metadata/licence files; frozen bundle
and installer smoke tests are still required before release.

Then double-click **Start_Viewer.bat**. Keep `.venv` alongside the source files.
The launcher window logs each step and prints these commands if `.venv` is
missing. Keep it open while the viewer runs; after a dependency change, install
`requirements.txt` into `.venv` again.

## Branches and preview behavior

Automatic-mask experiments remain on **dev**. The supplied-mask release is
promoted from **release/1.4.1** to **main**. Source preview tools depend on the
development version or an explicit `--preview` launch:

| Source version | Behavior |
| --- | --- |
| `1.4.1-dev.N` | Development preview when running unfrozen source |
| `1.4.1` | Stable release; the BAT enables source-only preview tools via `--preview` |

Source runs with a development version (containing `-dev`) or `--preview` enable
the preview features below. The version tag beside the title is shown only for
development versions; packaged builds never enable preview tools.
- **Refresh Preview** at the end of **Menu ▾** (R). It restarts the preview to load saved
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
| [app.py](../app.py) | Entry point: main window, top bar (search, Menu, Help), shortcuts, library opening, startup, `APP_VERSION`; the two windows minimize and restore together (`companion_window.follow_minimize`) |
| [engine.py](../engine.py) | CSV reconstruction, scoring and rendering (no Qt) |
| [wsi_tab.py](../src/wsi_tab.py) | One WSI tab: inputs, WSI and library loading, thresholds, building, Compare, results, saving; the tab bar |
| [slide_view.py](../src/slide_view.py) | Slide image view: layers, WSI detail tiles, zoom, fit, pan, notice card; `zoom_to` and `fit(animate=True)` glide (one `glide`, landing exactly) |
| [native_controls.py](../src/native_controls.py) | Toolbar menus, sidebar card and drawer, toggle switch, number and threshold fields, the Zoom bar (`MagnificationBar`: magnification readout, Fit and 2.5x–40x), Manual Inputs disclosure, bottom notice |
| [native_dialogs.py](../src/native_dialogs.py) | Message (info, warning, error, with optional buttons), name, mapping issues, Keyboard Help and About dialogs |
| [wsi_data.py](../src/wsi_data.py) | Image reading, WSI name matching, CSV checks (no Qt) |
| [wsi_source.py](../src/wsi_source.py) | OpenSlide analysis-level selection and source identity for SVS/NDPI (no Qt) |
| [wsi_tiles.py](../src/wsi_tiles.py) | Background detail-tile reads, shared slide handles and the bounded tile cache |
| [run_folder.py](../src/run_folder.py) | Finding a run folder's slide list, mapping folder and heatmap folder (no Qt) |
| [run_names.py](../src/run_names.py) | The names a run's settings file, organ settings file, heatmap and mapping folders are found by: built in, plus the user's (no Qt) |
| [run_names_dialog.py](../src/run_names_dialog.py) | Run Folder Names: editing the added names, and offering a run's own folders or files when one is missing |
| [analysis_settings.py](../src/analysis_settings.py) | Magnification and stride of a mapping run, read from its `config_knn*.json` (no Qt) |
| [slide_library.py](../src/slide_library.py) | WSI path-list parsing, CSV filename index and search ranking (no Qt) |
| [library_controller.py](../src/library_controller.py) | Window-wide library state and background indexing |
| [library_controls.py](../src/library_controls.py) | Slide Library sidebar controls and coverage status |
| [library_search.py](../src/library_search.py) | Top-bar search field and suggestion popup: every match, six rows at a time, scrolled by wheel and arrows; an empty search lists every slide |
| [slide_picker.py](../src/slide_picker.py) | Empty Compare pane card: pane library search, Open Tabs dropdown, Manual Inputs |
| [workspace_loading.py](../src/workspace_loading.py) | Loading card over the workspace or one Compare pane |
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
| [title_bar.py](../src/title_bar.py) | White window and dialog title bars on Windows 11 (ignored elsewhere) |
| [packaging/](../packaging) | Installer build scripts, PyInstaller spec, Inno Setup script |
| [assets/](../assets) | App icon |

`app.py` adds `src/` to the import path, so its modules import each other by
name. Modules marked "no Qt" never import Qt widgets and can be tested without a
window.

Image loading, reconstruction and recolouring run in background workers. Each
window also has a single-worker analysis pool for WSI loading and library
reconstruction, separate from the two-worker detail-tile pool. Each
tab caches the rendered heatmap of each side together with the thresholds it was
made with; unchanged thresholds reuse it without starting a worker, and
**All Tabs as CSV** reports those recorded thresholds.

The heatmap is an RGBA layer (`engine.render_layer`): colours inside the tissue
mask, clear outside, with no opacity. `SlideView` draws it over the image with
`QGraphicsItem.setOpacity`, so an opacity change is applied while drawing and
needs no render or pixmap conversion. **Save Visualization PNG** builds the single
image with `engine.blend` at the current opacity; it gives the same pixels as the
earlier combined render (`base*(1-opacity) + heat*opacity` inside the mask).
`WsiTab.visualization(full)` makes that picture for Save, Save Full-Resolution and
Copy View: zoomed in, only the part in view is cut out before blending; without
`full` (Ctrl+S, Ctrl+Shift+C) the slide and heatmap are first made smaller together
(`heatmap_export.shrunk`: the slide averaged, the heatmap by whole pixels) so the
picture's longest side is at most `VIEW_SIDE_LIMIT` (2560, split between the two
images in Compare). Copy View puts it on the clipboard as a `QImage`.
The opacity field shows percent; views, saved view files and the settings CSV
keep it from 0 to 1.

**Show Difference** (Compare, the same WSI on both sides) draws another RGBA layer
on the right view (`DIFFERENCE_SIDE`); the left keeps its heatmap as the reference. `engine.agreement_codes` gives each pixel a group as one byte:
anomalous on a side when its score at that side's thresholds is above
`ANOMALY_CUTOFF` (0.25), so both, left only, right only, blurred on either side, or
none; it returns the pixel counts too. `engine.agreement_colours` colours the groups
the Show choice names (`DIFFERENCE_SHOWN`; blur always grey), so another choice is a
recolour, not a new comparison. The switch is `WsiTab.difference`, in
`compare_options`, the card holding Compare's own options, shown only in Compare;
`difference_side()` is the pane under the map while it is on, and `pane_layer(pane)`
/ `show_pane_layer(pane)` give and draw what each image shows (`rendered` keeps both
heatmaps and the map before drawing either, since the map is current only once both
keys are). Turning it on notifies which image is the reference; the Show rows
(`DifferenceChoices`, Only in reference / Only in this image) carry the same line.
The choices are `native_controls.DifferenceChoices`, slim rows with each choice's
share, shown while Difference is chosen; the second window builds its own card and
rows (`WsiTab.new_difference_picker`) and follows the tab through
`sync_difference_picker`. Each image's overlay is shown or hidden by the eye in its
title row (`pane_info.PaneInfoBar.eye`, `native_controls.OverlayEye`) through
`WsiTab.set_pane_overlay`; the hidden `show_overlay` switch stays as H's, for the
selected image, and follows it. `WsiTab.preview` does the work in
the same worker after any heatmap that changed, keyed by both heatmaps' cache keys
(`cache_key_diff`) and the choice (`diff_layer_choice`), so toggling the switch
reuses it and only new thresholds or inputs compare again, and
`forget_difference` drops it with either heatmap. While a handle is dragged,
`render_difference_preview` draws a coarse one from the same coarse inputs as the
heatmap preview. Saving a picture still uses the heatmaps.

**Light and dark mode** (`ui_theme`) follow SCN Marker's approach. The app's style
sheet (`STYLE`) and painted controls are written in the light colours, and light
mode uses them unchanged. `SHADES` names every one of them with its dark
counterpart; `themed(css)` translates a style sheet colour by colour (`STYLE_ROLES`
names a colour that has another job in a rule, such as `#1d2939` as the tooltip
background, or `#e2e8f0` as the grey around the slide), and painted controls call
`shade(colour[, name])` while painting. `apply_theme(app, dark, animated=True)`
restyles every window with the `themedStyle` property (the main windows and the
second window), sets Qt's palette for dark mode (and puts the light one back exactly),
calls `refresh_theme()` on widgets that keep colours ready-made (the slide view's
background, the source dropdown, the Show panel, Results' HTML) and repaints the
title bars (`title_bar`, with Windows' dark caption buttons in dark mode).
`MoonToggle` beside Help (and in the second window's header) switches it through
`app.set_dark_mode`, which saves `display/theme`; `main()` applies a saved dark mode
before the first window. A new colour must be added to `SHADES` with its dark value.
Slides, heatmaps, the difference map, icons and saved pictures (`image_captions`)
never follow the mode.

## Messages

| Message | Where |
| --- | --- |
| The next step | The **Results** panel in the sidebar |
| Loading progress and **Cancel Loading** | The loading card over the workspace (`workspace_loading.py`) |
| Confirmation (file loaded, PNG saved, settings exported) | The small notice at the bottom of the window |
| A problem that needs the user's attention | A `MessageDialog` (info, warning or error) |

Errors reach the dialog as plain advice from `plain_message` in
[file_tasks.py](../src/file_tasks.py). Input checks raise `ValueError` with a
message written for the user; other errors are described by what the user can
do, and their exception and traceback go to the log only.

## Shared views

A `.wsiview` file is indented UTF-8 JSON (schema 1 for mask files; schema 2, from older versions, also carries mask assets). The writer and the
checks live in [view_file.py](../src/view_file.py); the window gathers the tab's
state with `WsiTab.view_state()` and adds the file entries in the background.

| Field | Contents |
| --- | --- |
| `format`, `schema_version` | `wsi-anomaly-heatmap-view`, `1` or `2` |
| `app_version`, `exported_by`, `exported_at` | Exporting app version, the user's name, UTC time |
| `created_by`, `created_at`, `edits` | From 1.5.1: who first exported the view and when, and each later export that changed it (`by`, `at`, `changes` in words; see `view_file.history_of`, `next_history`, `describe_changes`). Files without them count `exported_by` as the creator |
| `mode`, `active_pane` | `single` or `compare`; `left` or `right` |
| `analysis` | Patch size, mask magnification and anomaly cutoff (must match the app's), and the left image's magnification and stride (newer views also give each pane its own `analysis`: `magnification`, `stride`; `view_file.pane_analysis` falls back to this one for older files) |
| `display` | `opacity` (0 to 1), `show_overlay` |
| `comparison` | `link_zoom_and_pan`, `same_thresholds` (Compare only) |
| `panes` | One per image: `side`, `files`, `thresholds`, `view` (`fit`, `zoom_percent`, `center` as image fractions), `results` (`anomaly_percent`, `anomaly_score` from 1.5.1, `nonoverlapping_patches`), optional `show_overlay`, optional `title` (from 1.5.1; a label, not compared as an edit) and, for schema-2 mask assets, `mask_provenance` |

Each of `base`, `mask` and `mapping_csv` in `files` records `share`
(`\\server\share`), `path` (inside the share, `/`-separated), `as_saved`, `size`
and `modified`. [share_paths.py](../src/share_paths.py) finds the share of a path
from the Windows drive mappings (`WNetGetConnectionW`) or the Linux mount table,
and on opening tries, in order: a drive mapped to the same share, the share's UNC
path, and `as_saved`. Files on a local disk have no share and are exported with a
warning. `SHARE_ALIASES` lists shares read as another (`cl002` → `cl006`):
`share_paths.aliased` rewrites a Linux, UNC or mapped-drive path on one, and
`candidates`, `linux_path_on_windows` and `slide_library.read_slide_list` apply it,
so WSI lists and views naming cl002 open the files on cl006.

Reading refuses files over 1 MB, other formats, newer schema versions, other
analysis settings, non-finite numbers, an upper threshold below the lower one, and
values outside their ranges; unknown extra fields are allowed. Writing goes to a
`.partial` file that is then renamed. Schema 1 falls back to a direct write where
the share refuses the rename; schema 2 must be published atomically.

**Schema 2 (mask assets).** Older versions saved some masks inside the view
rather than as a file on the share. Such a view still opens, and exporting it
again creates a new
`<view>.wsiview.assets.<id>` directory beside the view and writes each distinct
saved mask there as `<pixel hash>.mask.png`, reading it back to verify the
pixels before the view JSON is published. The pane's `files.mask` entry adds a
`relative` path, which must be a plain forward-slash path inside that directory.
`mask_provenance` records `origin` (`generated`), `profile`, `analysis_size`,
dependency versions and a SHA-256 `pixel_hash`. Import verifies the dimensions
and hash before building; a missing or changed asset must be located again.
A failed export removes only the files it created.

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

The fixed values the user guide lists under *Fixed values* live in one place each:
`PATCH_SIZE` (224) and `MASK_MAGNIFICATION` (2.5) in `src/analysis_settings.py`,
`ANOMALY_CUTOFF` in `src/heatmap_export.py` (0.25), and `DEFAULT_OPACITY` (0.6) and
the `e.g. 500` / `e.g. 580` threshold examples in `src/wsi_tab.py`.

The magnification and stride belong to each mapping run, so each `Slide` keeps its own
(`Slide.analysis`, an `analysis_settings.Analysis`; `DEFAULT` is 40x and 112).
`analysis_settings.settings_for` reads them from the run's `config_knn.json` (beside the
CSV, else one folder up), using the highest magnification of a list (`highest`);
`Slide.analysis_source` is that file, `FROM_VIEW` for a view's, or None
when set by hand. A config that leaves them out but names its `organ` takes them from
its organ settings file (`run_config` → `organ_settings`): a `run_names.ORGAN_FILES`
name (`*_ivfpq*.json`) beside the config or in the CSV's folder (`search_folders`;
paths written in the config are never opened), the organ's own top-level keys only.
Unreadable files and ones without the organ are passed over; two that disagree give
nothing, with a reason naming both. `settings_for` then puts the file in the note
(`Slide.analysis_note`), which `analysis_tip` and the load log show. With a config, `WsiTab.show_analysis` greys out the other
magnifications and turns Stride off. Without one, a slide starts with the window's
last chosen values (`Window.run_settings`). `WsiTab.set_analysis` changes one side
only: `own_slide` splits a slide shared by both sides, the window's starting point is
updated, and only that slide is rebuilt. Its values and distance map from before are
kept in `WsiTab.run_settings_trial` while the build runs; a failed build
(`WsiTab.error`) puts that side back (`restore_run_settings`), redrawing only its
heatmap (rebuilding when it had no map, or its inputs changed since). The right side's
fields always show (`analysis_slide`). Collection loads read the config in their worker
and pass the values to `load_supplied_study`; manual loads read it with the CSV check;
`start_build` passes `parameters(slide.analysis)` to `engine.reconstruct`. View files
and the settings CSV record each image's values, and a view with other fixed values
is refused when opened. `analysis_settings.thresholds_for` reads the run's thresholds
(`run_thresholds`: `th_lower`/`th_upper` with `custom_th` true and `threshold_in_percentile`
not true; with `custom_th` not true, the organ settings file's `thresholds`, and the
source names that file and organ);
`WsiTab.fill_config_thresholds` puts them in the empty fields of the sides showing a
slide, on collection loads (read in the worker), reloads with a new CSV and manual
CSV loads, and `hint_run_settings` gives one notice for what the config lacks.
`wsi_data.input_name` names a heatmap mask by its WSI folder for the name check.
A WSI read directly needs a reported objective only: its 2.5x
level is chosen from it, whatever the run's magnification.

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

CSVs from the rare-normal-suppression pipeline have no `Labels` column; they give
`laplacian_label` (0 clean, 1 blurred). `engine.mapping_labels` reads it as label 0
or `BLUR_LABEL` (3), so these files follow the rules above: blurred patches are
zero contributions, grey, and left out of the anomaly percentage and score. Any
other value refuses the row. Their `distance` column is used as it is (it equals
`distance_remapped`); `ood`, `distance_raw`, `distance_remapped` and
`rare_normal_vote` are ignored. A CSV with both columns uses `Labels`. A CSV with
neither (older runs: `Imgs, ood, distance`) gets no label column from
`mapping_labels` (None) and every patch is read as label 0: no blur or QC.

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


## Supplied-mask release pipeline

### Run folder

The collection has one input in the UI, a **run folder**. `run_folder.resolve_run_folder`
looks in the chosen folder and its own subfolders (never deeper) for the slide list
named like its folder (`<list>\\<list>.txt`; else the only `.txt`, with a `note`), and
beside it the mapping and heatmap folders found by name (`run_names`, below). Only
those names are used, so a run's threshold-analysis folders (`mapping_470_718`,
`Airadesk_470_718`) are never read. A list not named
like its folder that names none of the mapping CSVs' WSIs gives way to the run settings
file's `test_wsi_list_txt` when that one does (`run_slide_list`; a Linux path is read through
`share_paths`). The settings file is looked for as the run's settings are: in the mapping
folder, then beside the list (`config_slide_list((mapping, place))`), and the note and
messages name it. Without one the folder is refused; when only a `.json` with run
settings under another name could correct the list, `MissingRunPart(SETTINGS_FILES, ...)`
offers it in Run Folder Names, as a missing folder is. `CollectionController.choose_run` turns that into the existing
inputs (`list_file`, `mask_folder` = the heatmap folder, `mapping_folder`;
`image_folder` stays empty), so indexing, reload, cancelling and disk checks below
work unchanged; `run_error` says why a folder could not be used, `clear()` forgets it.

#### Run folder names

`run_names.BUILT_IN` holds the built-in names per kind (`settings_files`:
`config_knn*.json`; `organ_files`: `*_ivfpq*.json`; `heatmap_folders`:
`Heatmap_AiraDesk`, `AiraDesk_ann`; `mapping_folders`: `mapping`). A user's added names are kept in
`%APPDATA%\WSIAnomalyHeatmapVisualizer\run_names.json` (`names_file`); `added()` reads
it again when its size or time changes, checks each entry (`problem`: a name, not a
path; `.json` for the file kinds (`FILE_KINDS`), which may use `*`/`?`; exact folder
names; a names file without `organ_files` adds none) and
drops the rest, and a broken file is logged and adds nothing. `names(kind)` is built
in first, then added; `rank(kind, name)` gives the order, so a built-in name always
wins. Added names never replace built-in ones. `analysis_settings.configs_in`,
`analysis_settings.organ_files`, `slide_collection.heatmap_folder` and
`run_folder.named_child` all read them.

`resolve_run_folder` raises `MissingRunPart` (a `ValueError`) for a missing heatmap or
mapping folder, with `kind`, `place` and `choices` (that run's other subfolders). A
`RunFolder` records `settings_file` (beside the CSVs, else beside the slide list, as
`config_path` looks) and, without one, `settings_choices`: `.json` files there that
`read_config` accepts. `RunFolder.warning` is the box's amber line (the list's
`note`, else `NO_SETTINGS`).

`run_names_dialog.RunNamesDialog` edits the added names per kind (`KindSection`:
built-in names, added rows with Remove, a checked field, and the run's `choices` as
chips) and writes them with `run_names.save` (a temporary file, then replaced).
`offer_missing_part` opens it for a `MissingRunPart`; `offer_settings_file` for a run
with `settings_choices`, once per folder a session (`OFFERED`). Both are queued
(`QTimer.singleShot`) after the drop or picker: `CollectionControls.use_run` then tries
the folder again (`CollectionController.names_changed`), and `WsiTab.side_run` does
the same for a Compare side. Menu > Run Folder Names… calls `names_changed` too.

A heatmap folder standing for the mask folder (`slide_collection.heatmap_folder`, by
name) is listed by `scan_heatmaps`: each WSI folder's `heatmap\<wsi>\Anomaly.png`, else
`heatmap\heatmap_0.png` (`wsi_heatmap`; `mask_pixels.heatmap_wsi_name` recognises
both and names their WSI), keyed in the
folder's state by its path inside the folder (`file_key`, as every file has the same
name) and grouped by its WSI folder (`heatmap_wsi`). Its files are never opened while
indexing (`input_check` gives no check). When a slide opens, `mask_pixels.read_tissue_mask`
reads such a file by the not-black rule (`read_heatmap_mask`: any RGB channel non-zero
is tissue, 255), and any other mask as before (`read_binary_mask`).

In the sidebar, `collection_controls.RunDropZone` is the run folder box: a QPushButton
painted as a grey dashed box (its own `#runDropZone` style rule, so the general
button min-height does not squeeze it), clicked to pick a folder or with a folder
dropped on it (`dropped`). Its status mark sits in its top-right corner; its second line (`set_lines(...,
warning)`) names the slide list or, in amber, a warning or `run_error`, so nothing is
added under it. Its width is ignored by the layout (shortened names), so it never
widens the sidebar. The loading card over it is compact (`CollectionLoadingOverlay(compact=True)`:
no title, tighter spacing), so it fits inside the box and the sidebar does not move
while loading. **Clear Collection** is always shown and only enabled when there
is something to clear, so the section never changes height. **Clear
Collection** confirms with a notice.

### SSIM blur

`RunFolder.blur_folders` are every organ's `ssim_blur\<organ>\Blur_Mask` beside the slide
list, by organ name, when a deployment run has them (`run_folder.ssim_blur_folders`;
`blur_folder` is the first). `CollectionController.applied_run` is the run of the last
successful load; `blur_mask(slide)` names a slide's `<wsi>.png` in the first of them that
has it (`run_folder.blur_mask_path`, checked in the load worker). `load_supplied_study(blur_path=...)`
reads it (`mask_pixels.read_blur_mask`: not black and not transparent, cut or padded
to the tissue mask) and `supplied_loading.qc_blur` makes the grey area: the CSV's
blur closed as before, plus the SSIM blur, inside the tissue. `Slide.ssim_blur` keeps
it, so every rebuild (`start_build`) adds it again, and `Slide.ssim_path` the file it was
read from. `WsiTab.blur_percentage` (cached
per blur and mask) is the grey share of the tissue, shown as **Blur %** in Results,
`blur_percent` in the settings CSV and in shared views' results, only for slides with
SSIM blur.

A shared view records each side's SSIM blur mask as an optional pane entry
`ssim_blur` (a file entry, as the inputs; older versions ignore it, the format version
is unchanged). Opening reads it again in the import worker
(`WsiTab.shared_ssim_blur`, `view_file.locate_ssim_blur`); when it is not found or not
readable the view opens without it and the warnings say so. `finish_import` also
compares the shared `blur_percent` with the rebuilt one.

### A run folder per Compare side

An empty side's card (`slide_picker.PaneSlideCard`) has its own `RunDropZone`.
`WsiTab.choose_pane_run` resolves the folder, then reads its slides in the pane's
loading card (`run_folder.index_run`: the same `index_input` / `combine_collection`
as the window's collection) into a `run_folder.SideRun` (run + snapshot). The card
then searches that snapshot (`PaneLibrarySearch.use_snapshot`), and the WSI the other
side shows is found by name (`SideRun.find`) and opened with
`start_pane_library_load(..., side=SideRun)`: mapping folder and SSIM blur from the
side's run, and no collection stamp, so Reload Collection does not follow it. The
card is part of the right pane, so in Dual it is in the second window too.

Each `SideRun` read with slides is kept by `WsiTab.remember_run` in
`run_folder._recent_runs` (`remember_side_run`: newest first, one per run by
`same_run` on the mapping folder, `RECENT_LIMIT` 5; module state, so for every tab and
window until the app closes, never saved). Never the main collection
(`main_collection_folder`: the library's applied mapping folder). Every card
(`PaneSlideCard.cards`, a `WeakSet`) lists them in its **Opened Before** section, an
`OpenedRunsPicker` (an `OpenTabsPicker`: names elided in the middle by the list, the
name alone as the tooltip, only when shortened; `set_runs` leaves an open list alone
when nothing changed), shown only with runs (`refresh_recent`, on `refresh`,
`showEvent` and `refresh_all_recent`; the page re-centres the card). A side chip's
menu lists, under Choose Run Folder…, the main collection while the side shows
another run (`main_collection_side`: the library's `applied_run` and the snapshot
already read), then the runs opened before (`fill_source_menu`, as it opens, with
`slide_picker.run_menu_actions`: names elided to the menu's width; the menu's own
tooltips stay off, as Qt would show every item's text, and `show_name_tip` shows the
whole name only for a shortened one, kept as the action's data). An
`OpenTabsPicker` row's hover colour clears when the pointer leaves the list. A chosen one is
passed as `known` to `choose_pane_run` / `switch_pane_run`, which then skip
`resolve_run_folder` and `index_run`. `choose_pane_run` refuses the main collection's
folder and `switch_pane_run` the side's own run (`same_run`), each with a notice;
notices shorten long names (`short_name`). `SourceChip` lives in `native_controls`.

The card's search title is one line elided in the middle (`set_collection_title`,
again on resize), so a long run name never widens the card. The card's search lists
every slide (`listing()`) when its field is clicked or tabbed into with nothing typed
(`listing_wanted`: never when focus lands there by itself, as when the second window
opens), as the main search does; a click outside it, Esc, or its window moving or
losing focus closes the list. The list's scroll bar is off while it animates
(`animate_list`) and back as needed once it has its height (`finish_animation`).

Over a side's image, `pane_caption` shows one `SourceChip`, a small Menu-style button
(`#sourceChip` rule; a grey Run / Files prefix and the name drawn in `paintEvent`,
amber for Inputs missing): the slide's `run_name`, else Manual inputs or Saved view, with a `ToolbarMenu` attached by `setMenu`, as Menu
and Help attach theirs (Qt opens and closes it with the system's menu animation, and a
click on the open chip closes it); chip and menu share one width: the chip is at
least `SourceChip.MIN_WIDTH` (240 px) on every side, wider only for a long run name,
and the menu takes the chip's width as it opens (`fit_menu_width`): **Choose Run Folder…**
(`pick_pane_run`; with an image shown, `switch_pane_run` reads the run, finds the WSI
by name and loads only its heatmap mask, CSV, settings, thresholds and SSIM blur in
the worker, keeping the image; the side gets its own Slide via `own_slide`) and
**Replace Base Image / Tissue Mask / Mapping CSV…** (`load`). A file chosen by hand
clears `run_name`. Its box is
72 px (`RunDropZone(height=72)`), and `PanePlaceholder` balances the caption above the
card with a spacer that can shrink to nothing, not a fixed margin: with Manual Inputs
open the card then never makes the pane (and the window's minimum height) taller than
the screen, which pushed the other side's card down. Below `PanePlaceholder.COMPACT_BELOW`
(760 px of pane height: a laptop screen or a small window) the card is compact
(`PaneSlideCard.set_compact`): its gaps shrink to 60 %, its margins are smaller and its
box is 56 px, painted as one row (+ beside the two lines). The page's height follows
the window, not the card, so it cannot switch back and forth.

### Indexing

`slide_collection.py` indexes source images or a WSI TXT with mask/CSV folders.
Image headers classify RGB/RGBA versus L/1; source/mask/CSV identities and
ambiguities are independent. Each input (base-image folder, WSI list, mask folder,
mapping folder) is indexed on its own (`index_input`), and `combine_collection`
matches them in memory. Selection only stages paths. **Load Collection** starts
one background job that reads the selected inputs in order; inside it,
`check_files` checks image files `CHECK_WORKERS` (4) at a time and caches each
answer by path, size and time (`CollectionController.file_checks`), so unchanged
files are not opened again. Unreadable image files are skipped and listed in the
status rather than failing their folder. `CollectionController._build` first
lists every input (`list_input`: names, sizes and times; the WSI list's hash and
lines), then indexes with that listing, so nothing is listed twice. Its progress
is weighted by real work: each file still to open counts 1 (`files_to_open`), a
list line `LINE_WORK`, and matching takes the last `MATCH_SHARE`. A run's heatmap
folder is listed last: its WSI folders are read first (`heatmap_wsi_folders`), and
looking up each one's heatmap counts `HEATMAP_WORK` (`scan_heatmaps`' `checked`),
since for a run folder that lookup is most of the load and nothing is opened
afterwards. Other folder listings only count the files found. Both loading
cards use `workspace_loading.GlidingBar`, which glides to each value; the
percentages beside it read its fill (`percent()`), never the latest report.
Later **Reload Collection** lists the loaded inputs, compares them with the
collection (`changed_since`) and reindexes only affected inputs, reusing the other
indexes. A successful result replaces the collection atomically. A failed reload
keeps the previous collection available. While loading, the same button is
**Cancel Loading**: `cancel()` sets an event that the job checks for every listed
file, list line and checked image; the job raises `CancelledError`, nothing it read
is published, and the previous load errors are restored. The pickers use nonblocking
`QFileDialog.open()` calls. Configuration is session-only.

`collection_controls.py` supplies the run folder box, compact readiness status,
View Issues and Clear Collection. Top search and Compare pane search use the same
collection; requests capture paths and defaults. Pending/loaded matching includes
source, mask and CSV. New search loads start with empty thresholds.

`supplied_loading.py` validates all three files, preserves binary supplied mask
pixels, reconstructs with existing QC rules and checks file freshness before
transactional publication. `load_manual_base` supports source-first selection
without a mask. Cancellation is cooperative between native operations.
`mask_pixels.py` reads tissue masks (`read_tissue_mask`) and verifies the mask
assets of older schema-2 views. The frozen
spec excludes SciPy and scikit-image.

## Compare pane cards and loading card

[slide_picker.py](../src/slide_picker.py) builds the card shown on an empty
Compare side: a pane library search with floating, scrollable results (every
match; seven rows visible), an Open Tabs dropdown limited to Single-mode tabs,
and Manual Inputs. `WsiTab.open_library_in_pane` loads into that side only and
leaves the other side, its thresholds and its mask ownership unchanged.

[workspace_loading.py](../src/workspace_loading.py) draws the loading card over
the workspace or one pane, with real stage and step progress and **Cancel
Loading**. It does not apply graphics effects to large WSI views, and routine
threshold renders do not show it.
