# WSI Anomaly Heatmap Visualizer

Current development version: **1.2.1-dev.1**. Development builds show the version beside the title; the **About** dialog always shows it and has an **Open Log Folder** button. Desktop builds use the project icon from `assets/` and the reproducible PyInstaller configuration in `packaging/`.

Double-click **Start_Viewer.bat** to open the application. Keep the `.venv` directory alongside the source files. The launcher window logs each step; if `.venv` is missing, it prints the commands to create it.

## Project layout

```
app.py                  Entry point: main window, toolbar, shortcuts, startup, APP_VERSION
engine.py               CSV reconstruction, scoring and rendering (no Qt)
src/
  wsi_tab.py            One WSI tab: inputs, thresholds, building, results, saving
  slide_view.py         Slide image view: layers, zoom, fit, pan, notice card
  native_controls.py    Toggle switch, number and threshold fields, bottom notice
  native_dialogs.py     Message (info, warning, error), Keyboard Help and About dialogs
  wsi_data.py           Image reading, WSI name matching, CSV checks (no Qt)
  heatmap_export.py     Anomaly percentage, saved PNGs, settings CSV (no Qt)
  image_captions.py     WSI name and threshold captions drawn on saved PNGs
  file_tasks.py         Background jobs in the thread pool
  preview_defaults.py   Dev preview sample from local_paths.json
  app_logging.py        Rolling per-user log file
  ui_theme.py           Stylesheet: every colour and shape
packaging/              Installer build scripts, PyInstaller spec, Inno Setup script
assets/                 App icon
```

`app.py` adds `src/` to the import path, so its modules import each other by name. Modules marked "no Qt" never import Qt widgets and can be tested without a window.

## Windows installer

The release build is a self-contained Windows application; recipients do not need Python installed. Build installers only from the stable `main` branch. From the project root, run:

```powershell
.\packaging\build_installer.ps1
```

Alternatively, double-click **build_windows.bat**. It first checks for uncommitted, staged or new files and stops without changing anything if it finds any (gitignored files such as `tests/` do not count). From any other branch it switches to `main`, builds, and returns to the branch you started on; on `main` it builds directly. A detached checkout is refused. The build requires the project virtual environment with PyInstaller, Inno Setup 6, and access to drive `Y:`. PyInstaller staging files are written under `build/`; the distributable setup executable is written to `Y:\users\Vedavyas\__AiraTox_Tools\WSI_Threshold_Viewer`. The installer uses a per-user installation by default, creates Start menu and optional desktop shortcuts, and registers an uninstaller in Windows Settings.

## Release workflow

Experiment and test on `dev`, using a development version such as `1.1.0-dev.1`. Merge successful changes into `main`, set one stable version consistently across the application and packaging metadata, and build the installer only from `main` or its release tag. The build script rejects development versions and mismatched application/installer versions.

Stable releases use Semantic Versioning:

| Version change | Purpose |
| -------------- | ------- |
| `1.0.0` | First stable installer release |
| Patch (`1.0.1`) | Fixes and small refinements |
| Minor (`1.1.0`) | Backward-compatible new functionality |
| Major (`2.0.0`) | Compatibility-breaking changes |

Tag each stable release as `vX.Y.Z` and create a matching GitHub Release containing the setup executable, its SHA-256 checksum and release notes. After releasing, advance `dev` to the next planned version with the `-dev` suffix.

Source builds with a development version (containing `-dev`) include **Refresh Preview** in the toolbar. It restarts the preview to load saved code changes, preserving window size, position and maximized state. Open inputs and settings reset. Wait for processing to finish before refreshing. This action is excluded from stable versions and packaged executables.

Those development source builds also automatically load a sample WSI at startup and after Refresh: the first base image, tissue mask and mapping CSV with matching WSI names in the sample folder. Set that folder as `dev_preview_masks_folder_windows` in `local_paths.json` (copy `local_paths.example.json`; the copy is not committed). Without it, the project's `Masks` folder is used. If no complete sample is found, the preview remains open for manual loading. Stable versions and packaged executables do not auto-load a sample.

Each tab holds one WSI. When every tab is closed, the workspace shows **No WSI Tabs Open** with how to open a new tab (**New WSI Tab** or Ctrl+T). Clicking a tab only switches to it. Hover over a loaded tab to show a copy button that copies its full WSI name, even when the tab label is shortened; the tooltip shows the full name. Right-click a tab for **Copy WSI Name**, **Copy File Paths** (base image, tissue mask and mapping CSV), **Close Tab** and **Close Other Tabs**; tabs that are still processing stay open. A dot before the name shows the tab's state: grey while its WSI is being prepared, teal once its heatmap is shown. Load a base image (PNG/JPEG/TIFF), a grayscale tissue mask, and its mapping CSV. Base image and tissue mask dimensions must match. Raw SVS reading is not included in this version.

Use **Load Base Image**, **Load Tissue Mask** and **Load Mapping CSV** to select the inputs. These files can be in separate folders; their WSI names must match. Images load in the background. A small bottom popup confirms each successful file load, and loaded buttons show a green tick and their full file paths on hover. To switch WSI without opening a new tab, load a base image from another WSI: the tab clears its previous tissue mask and mapping CSV and keeps the thresholds.

All studies use fixed internal settings: patch size 224, stride 112, analysis magnification 40, and mask magnification 2.5. These settings have no editable UI controls or experiment JSON loader. Loading all three inputs builds the distance map automatically; **Build Heatmap** remains available. A CSV alone cannot establish its coordinate scale. Do not assume that matching dimensions prove slide identity: check the displayed filenames.

The threshold fields start empty, showing `e.g. 500` and `e.g. 580` as examples, and are always edited independently. Until both are entered, a **No Thresholds Entered** card over the slide explains the next step. Type a value and press Enter: Enter moves to the other threshold while it is empty, and once both are filled it builds the heatmap and returns focus to the image. Leaving a field also commits its value. Changing thresholds recolours the cached map without rerunning inference.

Controls are available only when they can be used. The threshold fields unlock when the distance map is ready. **Show Overlay**, **Overlay Opacity**, **Save Visualization PNG** and **Export Settings CSV** need a heatmap; **Build Heatmap** needs all three inputs and, once the distance map is ready, both thresholds (hover over it to see what is missing); **Fit (F)** needs a base image. Keyboard shortcuts follow the same rules.

The sidebar starts with **View**: **Compare (C)**, **Show Overlay (H)**, **Link Zoom and Pan** (in Compare), then the zoom percentage and **Fit (F)**. Below it come **Heatmap** (thresholds, opacity and **Build Heatmap**) and **Results**.

## Keyboard shortcuts

Click the image first. Threshold shortcuts are suspended while editing text or numbers.

| Shortcut                       | Action                                    |
| ------------------------------ | ----------------------------------------- |
| L / Shift+L                    | Decrease / increase LT by 1               |
| U / Shift+U                    | Decrease / increase UT by 1                |
| H / h                          | Show / hide overlay                       |
| C / c                          | Turn Compare on / off                     |
| Shift+< / Shift+>              | Decrease / increase opacity by 5 percentage points (Shift+comma / Shift+period) |
| R / r (dev only)               | Refresh development source preview        |
| F                              | Fit image                                 |
| Ctrl+T / Ctrl+W                | New / close tab                           |
| Ctrl+Tab / Ctrl+Shift+Tab      | Next / previous tab                       |
| Ctrl+wheel                     | Zoom                                      |
| Touchpad scroll / wheel / drag | Pan without changing zoom                 |
| Shift+wheel                    | Pan horizontally                          |
| F1                             | Open Keyboard Help                        |
| Ctrl+S                         | Save visualization as PNG                 |

Overlay visibility switches immediately between cached base and heatmap images, without the threshold debounce or another render. Threshold and opacity changes refresh the cached heatmap in the background, even while the overlay is hidden. A newly requested heatmap must finish rendering before it can be shown.

Typed overlay opacity is applied when committed with Enter or by leaving the field, rather than on each keystroke. Enter returns focus to the active image. Opacity keyboard shortcuts bypass the 180 ms debounce. If a calculation is already running, the latest requested opacity renders immediately after it finishes, without queuing intermediate shortcut values.

New images open fitted to the workspace. Fit follows window and tab size changes until you manually zoom; **Fit (F)** restores this behavior. The window opens at 1400 x 940, or at 90% of the screen when that is smaller, so the same image fits the same way on every launch. The editable zoom percentage and **Fit (F)** button sit in the sidebar's **View** section. Click a location on the image, then type a zoom value and press Enter or leave the field to zoom with that location centred where image bounds allow; leaving the field without changing the value keeps Fit active. Dragging to pan does not select a new zoom location. Fit clears the selection; without a selection, typed zoom keeps the current view centre. The field also updates on Ctrl+wheel zoom and fit. 100% is the base image's native pixel scale, not the original slide's microscope magnification.

**Save Visualization PNG** in the top toolbar exports the active WSI tab's full composite at base-image resolution, with the current overlay opacity. A white band above the image names the WSI and the lower and upper thresholds used, so the PNG explains itself wherever it is opened. The caption's size follows the image's shorter side, so a wide slide gets the same size of heading as a square one. The suggested name records the same, for example `slide_LT500_UT580.png`; the PNG carries no metadata and no other files are written. The save dialog opens in the folder you last saved to (the Pictures folder the first time), not the WSI's folder. An existing file is never replaced: saving again adds `_1`, `_2`, and so on. The confirmation popup repeats the thresholds that were saved and names the file when a number was added. **Export Settings CSV** writes one row per setting for each tab with a heatmap and confirms when it is done. Each row records the thresholds and opacity that the shown heatmap was made with, so a threshold typed just before exporting (or one that cannot be used, such as an upper threshold below the lower one) is not recorded until its heatmap has rendered, and the confirmation says when that happened. If the file cannot be written (for example, because it is open in Excel), it explains why. Settings are retained while tabs are open, not automatically restored after restart.

For original inference CSVs, reconstruction follows `knn_ood_multi_input.py`: average overlapping raw distances, treating labels 3/4/5 as zero contributions; skip negative origins; normalize after averaging; use JET, grey blur/QC with a 15x15 closing kernel for two iterations, and transparency outside the tissue mask. Reported anomaly percentage is based on label-0 patches with normalized scores greater than the fixed cutoff of 0.25, not pixel area. The cutoff and mapping settings remain included in settings exports. Overlay opacity remains adjustable. Equal thresholds use a binary cutoff. The previously saved `ood` column is not used for recalculation.

Large slides can consume substantial RAM, especially with several tabs. Close unused tabs to release their arrays. Image loading, reconstruction and recolouring run in background workers. New inputs and tab closing are blocked while their worker is running.

During reconstruction, the Results panel shows the percentage of the mapping CSV processed and the elapsed time; blur/QC cleanup is the last step. Heatmap rendering after a threshold or opacity change also shows its percentage and elapsed time; with Compare on, the percentage covers every image being rendered. Image loading is shorter and shows the elapsed time with an activity bar.

For threshold-analysis CSVs containing `new_Labels`, the viewer uses those updated labels for blur/QC and anomaly percentage. It averages all raw distances as in `threshold_analysis.py`, without zeroing blur/QC distances. Saved `ood` and `new_ood` scores are recalculated from raw distances at the current LT/UT.

Inputs in a tab must have matching WSI names. The check ignores case, known image/slide extensions, the CSV extension, and the tissue mask suffix `_mask` (for example `slide.svs.png`, `slide.svs_mask.png`, and `slide.csv`). A tissue mask or mapping CSV from another WSI is rejected before replacing existing inputs; a base image from another WSI starts that tab over, as described above. Reconstruction also checks the names. This checks filenames, not the identity of the image contents.

The Results panel shows a small table headed by the WSI name, with its **Anomaly** percentage (to two decimals, for example 33.41%) and **Patches**, the non-overlapping patch count (in Compare, one column per image). Non-overlapping patches are distinct CSV coordinates on the fixed 224-pixel-spaced subgrid starting at `1_1` (every second row and column of the 112-pixel-stride input). Missing CSV patches are not invented; duplicate coordinates and skipped negative-origin border patches are excluded. This is a selected non-overlapping subset of the existing CSV, not a new extraction or tissue-area estimate. Heatmap reconstruction and anomaly percentage continue using the original overlapping input patches.

## Compare

Turn on **Compare (C)** in the sidebar at any time, even in a new tab. A loaded WSI moves to the left; an empty left side shows **Load a WSI** with its three load buttons. The right side shows **Add a WSI to Compare**: load another WSI's base image, tissue mask and mapping CSV there, or click **Use the Same WSI as Left** to compare the same WSI at other thresholds. While Compare is on, each image loads and replaces its files from the chips under its name (**Base Image**, **Tissue Mask**, **Mapping CSV**: a tick marks a loaded one, which turns teal on hover and shows its path; a missing one is a dashed **+ Tissue Mask** to click), and the sidebar's Inputs section is hidden. The × beside an image's chips clears that side so another WSI can be loaded there instead of opening a new tab. Clearing the left image also clears the right one when it shows the same WSI; another WSI on the right stays. A cleared left side then also offers **Use the Same WSI as Right**: the right keeps its thresholds and heatmap, the left shows the same WSI with empty thresholds, and zoom and pan are linked. The right image keeps its WSI and thresholds when Compare is turned off and on. Loading the left WSI's own three files on the right works exactly like **Use the Same WSI as Left**: both sides share one WSI, its distance map is not built twice, and the right thresholds start empty. The same applies when the left side is loaded with the right side's files, which then reuses the right's distance map.

The sidebar holds the thresholds of both images under **LEFT** and **RIGHT**. The right image starts with empty thresholds, and its image asks for them. For another WSI, turn on **Same Thresholds for Both** to judge both slides by the left thresholds. **Link Zoom and Pan** starts on for the same WSI and off for another WSI. Opacity and overlay visibility are shared. Results show both images side by side under their WSI names, with each anomaly percentage and non-overlapping patch count. While Compare is on, the tab shows a teal split-view icon before its name (and says so in its tooltip); it is named `left vs right` when it compares two WSIs. A long name is shortened in the middle of each WSI name (for example `11a639ce…160216 vs 6e3c923e…143918`), so both stay recognisable, and the tooltip lists the full left and right names.

Each WSI builds its own distance map; the same WSI reuses one, and identical settings share one render. Click a location in either image before typing a zoom percentage; **Fit (F)** fits both views. L / U threshold shortcuts act on the last focused image's thresholds, and Enter in a threshold field returns focus to its image. The comparison PNG places the left image beside the right one, each under its own caption, and records both in its name, for example `slide_A_LT500_UT580_B_LT510_UT590.png` or `slideA_vs_slideB_LT500_UT580.png`. Settings CSV export includes a row for each image with a heatmap, with that image's files.

## Logging

The app keeps a readable log of what it does: start and close, files loaded and saved with their sizes and counts, notes, and errors with full details. Data values such as distances are never logged.

- Logs are stored per user in `%LOCALAPPDATA%\WSIAnomalyHeatmapVisualizer\logs\`, never in the project folder or on a network share. The installed app writes `wsi_viewer.log`; runs from source write `wsi_viewer-dev.log` and also print the lines in the launcher window.
- Each file rolls over at 1 MB and keeps three older files, so the logs stay under about 4 MB.
- Each run starts with a header showing the date and version. Each line shows the time, level (blank for information, `NOTE`, `WARN`, `ERROR` or `CRASH`), area (App, Load, Build, Render, Save or Export) and message.
- Unexpected errors are recorded with their full details. If the log folder cannot be created, the app still runs, without a log file.
- **Open Log Folder** in **About** opens the log folder in File Explorer, so the log can be attached when reporting a problem.
