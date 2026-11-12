# WSI Anomaly Heatmap Visualizer

Current development version: **1.1.0-dev.2**. The toolbar and **About** dialog display the version and application identity. Desktop builds use the project icon from `assets/` and the reproducible PyInstaller configuration in `packaging/`.

Double-click **Start_Viewer.bat** to open the application. Keep the `.venv` directory alongside the source files.

## Windows installer

The release build is a self-contained Windows application; recipients do not need Python installed. Build installers only from the stable `main` branch. From the project root, run:

```powershell
.\packaging\build_installer.ps1
```

Alternatively, double-click **build_windows.bat**. From a clean `dev` or `main` checkout, it switches to `main`, builds, and returns to `dev`. The build requires the project virtual environment with PyInstaller, Inno Setup 6, and access to drive `Y:`. PyInstaller staging files are written under `build/`; the distributable setup executable is written to `Y:\users\Vedavyas\__AiraTox_Tools\WSI_Threshold_Viewer`. The installer uses a per-user installation by default, creates Start menu and optional desktop shortcuts, and registers an uninstaller in Windows Settings.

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

Source builds with a development version (containing `-dev`) include **Refresh preview** in the toolbar. It restarts the preview to load saved code changes, preserving window size, position and maximized state. Open inputs and settings reset. Wait for processing to finish before refreshing. This action is excluded from stable versions and packaged executables.

Those development source builds also automatically load a sample WSI at startup and after Refresh: the first base image, tissue mask and mapping CSV with matching WSI names in the sample folder. Set that folder as `dev_preview_masks_folder_windows` in `local_paths.json` (copy `local_paths.example.json`; the copy is not committed). Without it, the project's `Masks` folder is used. If no complete sample is found, the preview remains open for manual loading. Stable versions and packaged executables do not auto-load a sample.

Each tab holds one WSI. Clicking a loaded tab selects it and copies its full WSI name to the clipboard, even when the tab label is shortened. Load a base thumbnail (PNG/JPEG/TIFF), a grayscale tissue mask, and its mapping CSV. Base and mask dimensions must match. Raw SVS reading is not included in this version.

Use the three individual input buttons to select the base image, tissue mask and mapping CSV. These files can be in separate folders; their WSI names must match. A small bottom popup confirms each successful file load. Loaded buttons also show their full file paths on hover.

All studies use fixed internal settings: patch size 224, stride 112, analysis magnification 40, and mask magnification 2.5. These settings have no editable UI controls or experiment JSON loader. Loading all three inputs builds the heatmap automatically; **Build / rebuild heatmap** remains available. A CSV alone cannot establish its coordinate scale. Do not assume that matching dimensions prove slide identity: check the displayed filenames.

Thresholds start at LT=500 and UT=580 and are always edited independently. Numeric fields accept decimal values; sliders provide coarse adjustment. Press Enter after typing LT or UT to apply it immediately; leaving the field also commits the value. Sliders update live. Changing thresholds recolours the cached map without rerunning inference, including changes made while reconstruction is running.

## Keyboard shortcuts

Click the image first. Threshold shortcuts are suspended while editing text or numbers.

| Shortcut                       | Action                                    |
| ------------------------------ | ----------------------------------------- |
| L / Shift+L                    | Decrease / increase LT by 1               |
| U / Shift+U                    | Decrease / increase UT by 1                |
| H / h                          | Toggle overlay                            |
| C / c                          | Toggle threshold comparison               |
| Shift+< / Shift+>              | Decrease / increase opacity by 5 percentage points (Shift+comma / Shift+period) |
| R / r (dev only)               | Refresh development source preview        |
| F                              | Fit image                                 |
| Ctrl+T / Ctrl+W                | New / close tab                           |
| Ctrl+Tab / Ctrl+Shift+Tab      | Next / previous tab                       |
| Ctrl+wheel                     | Zoom                                      |
| Touchpad scroll / wheel / drag | Pan without changing zoom                 |
| Shift+wheel                    | Pan horizontally                          |
| F1                             | Open keyboard shortcuts                   |
| Ctrl+S                         | Save visualization as PNG                 |

Overlay visibility switches immediately between cached base and heatmap images, without the threshold debounce or another render. Threshold and opacity changes refresh the cached heatmap in the background, even while the overlay is hidden. A newly requested heatmap must finish rendering before it can be shown.

Typed overlay opacity is applied when committed with Enter or by leaving the field, rather than on each keystroke. Enter returns focus to the active image. Opacity keyboard shortcuts bypass the 180 ms debounce. If a calculation is already running, the latest requested opacity renders immediately after it finishes, without queuing intermediate shortcut values.

New images open fitted to the workspace. Fit follows window and tab size changes until you manually zoom; **Fit** or **F** restores this behavior. The editable zoom percentage and **Fit** button sit at the right of the **Slide image** bar above the image workspace. Click a location on the image, then type a zoom value and press Enter or leave the field to zoom with that location centred where image bounds allow. Dragging to pan does not select a new zoom location. Fit clears the selection; without a selection, typed zoom keeps the current view centre. The field also updates on Ctrl+wheel zoom and fit. 100% is the loaded thumbnail's native pixel scale, not the original slide's microscope magnification.

**Save visualization PNG** in the top toolbar exports the active WSI tab's full composite at base-image resolution, with the current overlay opacity. Its suggested name includes the study, LT and UT values. Each PNG also contains embedded analysis metadata and is accompanied by a readable `_metadata.csv` containing source filenames, thresholds, opacity, anomaly results and mapping parameters. Settings export writes one row per open tab. Settings are retained while tabs are open, not automatically restored after restart.

For original inference CSVs, reconstruction follows `knn_ood_multi_input.py`: average overlapping raw distances, treating labels 3/4/5 as zero contributions; skip negative origins; normalize after averaging; use JET, grey blur/QC with a 15x15 closing kernel for two iterations, and transparency outside the tissue mask. Reported anomaly percentage is based on label-0 patches with normalized scores greater than the fixed cutoff of 0.25, not pixel area. The cutoff and mapping settings remain included in settings exports. Overlay opacity remains adjustable. Equal thresholds use a binary cutoff. The previously saved `ood` column is not used for recalculation.

Large slides can consume substantial RAM, especially with several tabs. Close unused tabs to release their arrays. Image loading is synchronous; reconstruction and recolouring run in background workers. New inputs and tab closing are blocked while their worker is running.

During reconstruction and heatmap rendering, the Results panel shows the current operation, elapsed time and an animated activity bar. The bar indicates ongoing work rather than a percentage complete. Blur/QC cleanup also runs in the reconstruction worker to keep the interface responsive.

For threshold-analysis CSVs containing `new_Labels`, the viewer uses those updated labels for blur/QC and anomaly percentage. It averages all raw distances as in `threshold_analysis.py`, without zeroing blur/QC distances. Saved `ood` and `new_ood` scores are recalculated from raw distances at the current LT/UT.

Inputs in a tab must have matching WSI names. The check ignores case, known image/slide extensions, the CSV extension, and the tissue mask suffix `_mask` (for example `slide.svs.png`, `slide.svs_mask.png`, and `slide.csv`). Mismatched selections are rejected before replacing existing inputs; reconstruction also checks the names. This checks filenames, not the identity of the image contents.

The Results panel reports **Non-overlapping patches**: distinct CSV coordinates on the fixed 224-pixel-spaced subgrid starting at `1_1` (every second row and column of the 112-pixel-stride input). Missing CSV patches are not invented; duplicate coordinates and skipped negative-origin border patches are excluded. This is a selected non-overlapping subset of the existing CSV, not a new extraction or tissue-area estimate. PNG metadata exports this count as `number_of_patches`, alongside `total_csv_patches` and the counting method. Heatmap reconstruction and anomaly percentage continue using the original overlapping input patches.

## Compare thresholds

Enable **Compare thresholds** above the image to show settings A and B side by side for the same WSI. B starts as a copy of A on first use and retains its edits when comparison is toggled off and on. Each side has independent lower and upper thresholds; opacity and overlay visibility are shared. Both heatmaps reuse the same reconstructed distance map, and editing one setting reuses the other setting's cached render. Results show the shared non-overlapping patch count and separate anomaly percentages.

Zooming or panning either image synchronizes the other. Click a location in either image before typing a shared zoom percentage; **Fit / F** fits both views. L / U threshold shortcuts act on the last focused image's setting. Enter in a threshold field returns focus to its corresponding image. Comparison PNG export places A on the left and B on the right at original thumbnail resolution and includes both settings in its filename and metadata. Settings CSV export includes a row for each active setting.
