# User Guide

[Overview](../README.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md) · [Testing](TESTING.md)

## Install and open

Run the supplied `WSI_Anomaly_Heatmap_Visualizer_Setup_<version>.exe`, then open
**WSI Anomaly Heatmap Visualizer** from Windows Search or its shortcut. The
installed application includes its dependencies; you do not need Python or the
source code. **About** shows the version and has an **Open Log Folder** button.

The window opens at 1400 × 940, or at 90% of the screen when that is smaller, so
the same image fits the same way on every launch. Settings are kept while tabs
are open; they are not restored after a restart. To keep or pass on a view, export
it as a [shared view](#share-a-view).

**Your name.** At your first view or CSV export the app asks for your name, which it adds to the
views and settings you export so others can see who shared them. It is saved on
this computer for your Windows account, kept across updates and reinstalls, and
reused for later exports. **Cancel** stops that export; you can keep viewing and
opening shared views without entering a name. Change it
with **Edit Your Name…** in **About**.

## Tabs

Each tab holds one WSI (two in [Compare](#compare)). Open a tab with **New WSI
Tab** or Ctrl+T. When every tab is closed, the workspace shows **No WSI Tabs
Open** with how to open one.

- Clicking a tab only switches to it.
- The active loaded tab always shows a copy button; inactive loaded tabs show it
  on hover. It copies the full WSI name even when the label is shortened. The
  tooltip shows the full name.
- Right-click a tab for **Copy WSI Name**, **Copy File Paths** (base image,
  tissue mask and mapping CSV), **Duplicate Tab**, **Close Tab** and **Close
  Other Tabs**. Tabs that are still processing stay open and cannot be duplicated.
- **Duplicate Tab** opens an independent copy beside the chosen tab, keeping
  its loaded inputs, heatmap, thresholds, opacity, Compare settings, zoom/pan
  and sidebar state. You can replace any input or change settings in the copy
  without affecting the original. The copy uses the same WSI name with no
  duplicate suffix or imported/modified badge; no input files are copied on disk.
- A teal arrow into a tray marks a view opened from a shared file; see
  [Share a view](#share-a-view).

## Load a WSI

Use **Load Base Image / WSI**, **Load Tissue Mask** and **Load Mapping CSV** in the
sidebar's **Inputs** section.

| Input | Format |
| --- | --- |
| Base image | PNG, JPEG or TIFF; the optional WSI source preview also reads SVS and NDPI. |
| Tissue mask | Grayscale image with the same dimensions as the base image |
| Mapping CSV | The inference CSV for the same WSI |

- The files can be in separate folders, but their WSI names must match. The
  check ignores case, known image and slide extensions, the CSV extension and
  the tissue mask suffix `_mask`, so `slide.svs.png`, `slide.svs_mask.png` and
  `slide.csv` match. It checks filenames, not the image contents.
- A tissue mask or mapping CSV from another WSI is rejected before it replaces
  anything. A base image from another WSI starts the tab over: the tab clears
  its tissue mask and mapping CSV and keeps the thresholds. Use this to switch
  WSI without opening a new tab.
- Images load in the background. A small popup at the bottom confirms each
  loaded file, and loaded buttons show a green tick and their full path on hover.
- Loading all three inputs builds the distance map automatically. **Build
  Heatmap** stays available to build again.

All studies use fixed settings: patch size 224, stride 112, analysis
magnification 40 and mask magnification 2.5. They have no editable controls or
experiment JSON loader. A CSV alone cannot establish its coordinate scale, and
matching dimensions do not prove slide identity: check the displayed filenames.

For the optional direct-WSI preview, use **Load Base Image / WSI** to select the
original SVS or NDPI, then provide its existing tissue mask and mapping CSV.
Either image or mask can be selected first. The WSI must report a 40x objective
and contain a stored level near the current 2.5x analysis scale (within 1% in
both dimensions and reported downsample). Its dimensions must exactly match
the mask. Use masks for the uncropped, unrotated slide; matching filenames and
dimensions alone do not establish alignment. No mask generation or resampling
is performed. Unsupported geometry is rejected; the PNG workflow remains.

The analysis image provides a fast overview. In Stage 2, zooming beyond its
available screen-pixel resolution requests higher-resolution WSI regions in
the background. The overview stays visible while detail loads. Panning reuses
cached regions and requests newly visible ones without rebuilding the heatmap.
Display scaling is included when choosing a resolution level. Between stored
levels, the finer level is reduced in the background to about one pixel per
screen pixel, reducing the amount of downscaling during painting. The percentage
still describes zoom relative to the analysis image, not microscope magnification.

Anomaly colours are a separate transparent layer above the WSI detail. They
retain the original analysis resolution: zooming does not create finer anomaly
predictions. Reduce opacity or switch off **Show Overlay** to inspect tissue
clearly; opacity 1 covers masked tissue with opaque anomaly colours. CSV
scoring/patch counts remain the same. Reader colour differences can change the
appearance relative to an IFR PNG. Shared views retain the original
WSI path and read it again against the saved mask on import. The recipient needs
the WSI-capable preview and OpenSlide dependencies.

The two panes share a bounded decoded-image cache (128 MiB). Visible detail
items are limited to 64 per pane and released when a pane is hidden. Extremely
large viewports may use a coarser level to stay within that limit. Each shown
WSI is opened once for detail reads and closed when no pane shows it. On a
read error the loader retries once using a fresh slide connection. If that also
fails, only the unreadable regions are paused; other regions continue loading.
Failed regions are tried again after five seconds, for at most three failed
jobs per tile (two read attempts per job). If that budget is exhausted, automatic
retries stop for those tiles and a notice asks you to reload the input. This
also bounds retries for permanent native decoding errors, which OpenSlide may
report in the same way as network errors. A WSI with changed pyramid geometry,
an allocation failure or another unexpected exception stops detail reads with
a notice. Reloading the input creates a fresh source and retry budget.
When changing resolution, visible previous tiles remain beneath incoming detail
within the same 64-item limit, then are released once replacements have arrived.
Shared-drive responsiveness is not yet measured. Analysis arrays and overlays
need additional memory beyond the tile cache.

**Save Visualization PNG** still exports the analysis-resolution composite,
not a high-resolution screenshot of the current tile viewport. Exported scores,
thresholds and navigation retain their existing meaning. Raster PNG viewing
uses the previous display path.

From source, install the optional dependencies with
`.venv\Scripts\python.exe -m pip install -r requirements-wsi.txt`, then run
`Start_Viewer.bat`. Large analysis images may require several GB of RAM; WSI
analysis levels above 120 million pixels are rejected. The installer and its
bundled native-library licences have not yet been validated for this preview.

## Thresholds and the heatmap

The **Lower Threshold** and **Upper Threshold** fields start empty, showing
`e.g. 500` and `e.g. 580` as examples. Until both are entered, a **No
Thresholds Entered** card over the slide explains the next step.

1. Type a value and press Enter. Enter moves to the other threshold while it is
   empty.
2. Once both are filled, Enter builds the heatmap and returns focus to the
   image. Leaving a field also commits its value.

Changing thresholds recolours the cached map without rerunning inference. Equal
thresholds give a binary cutoff.

**Overlay Opacity** is applied when you press Enter or leave the field, not on
each keystroke. **Show Overlay (H)** switches immediately between the cached base
and heatmap images, without another render. Threshold and opacity changes
refresh the cached heatmap in the background, even while the overlay is hidden;
a newly requested heatmap must finish rendering before it can be shown.

Controls are available only when they can be used:

| Control | Needs |
| --- | --- |
| Threshold fields | The distance map |
| **Show Overlay**, **Overlay Opacity**, **Save Visualization PNG**, **Export Settings CSV** | A heatmap |
| **Build Heatmap** | All three inputs and, once the distance map is ready, both thresholds (hover over it to see what is missing) |
| **Fit (F)** | A base image |

Keyboard shortcuts follow the same rules.

## View and zoom

Use the arrow beside the sidebar, or **Ctrl+B**, to slide the sidebar closed or
open. Its controls keep their sizes and values. The slide gains the released
space: Fit follows the viewport, while manual zoom and the image centre are
preserved where the image bounds allow. Each tab keeps its own drawer state.

The sidebar starts with **View**: **Compare (C)**, **Show Overlay (H)**, **Link
Zoom and Pan** (in Compare), then the zoom percentage and **Fit (F)**. Below it
come **Heatmap** (thresholds, opacity and **Build Heatmap**) and **Results**.

- New images open fitted to the workspace. Fit follows window and tab size
  changes until you zoom; **Fit (F)** restores it.
- To zoom to a place, click it in the image, then type a zoom percentage and
  press Enter or leave the field. That place is centred where the image bounds
  allow. Without a selected place, the current view centre is kept. Dragging to
  pan does not select a place, and Fit clears the selection.
- Leaving the zoom field without changing the value keeps Fit active.
- The percentage also updates on Ctrl+wheel zoom and on Fit. 100% is the base
  image's native pixel scale, not the slide's microscope magnification.

## Compare

Turn on **Compare (C)** at any time, even in a new tab. A loaded WSI moves to
the left.

- **Empty sides.** An empty left side shows **Load a WSI** with its three load
  buttons. The right side shows **Add a WSI to Compare**: load another WSI's
  three files there, or click **Use the Same WSI as Left** to compare the same
  WSI at other thresholds. A cleared left side offers **Use the Same WSI as
  Right**: the right keeps its thresholds and heatmap, the left shows the same
  WSI with empty thresholds, and zoom and pan are linked. Each side offers the
  other side's WSI only while there is one to use.
- **Files.** While Compare is on, each image loads and replaces its files from
  the chips under its name (**Base Image**, **Tissue Mask**, **Mapping CSV**),
  and the sidebar's **Inputs** section is hidden. A tick marks a loaded file,
  which turns teal on hover and shows its path; a missing one is a dashed
  **+ Tissue Mask** to click.
- **Clearing.** The × beside an image's chips clears that side so another WSI can
  be loaded there. Clearing the left image also clears the right one when it
  shows the same WSI; another WSI on the right stays.
- **Same files.** Loading the left WSI's own three files on the right works like
  **Use the Same WSI as Left**: both sides share one WSI, its distance map is not
  built twice, and the right thresholds start empty. The same applies the other
  way round, reusing the right's distance map.
- **Thresholds.** The sidebar holds both images' thresholds under **LEFT** and
  **RIGHT**. The right image starts with empty thresholds and asks for them. For
  another WSI, **Same Thresholds for Both** judges both slides by the left
  thresholds. Opacity and overlay visibility are shared.
- **Navigation.** **Link Zoom and Pan** starts on for the same WSI and can be
  switched off. For different WSIs or an empty side, it is off and disabled,
  including when opening a shared view. Click a place in either image before typing a zoom percentage;
  **Fit (F)** fits both. The L / U shortcuts act on the last focused image's
  thresholds, and Enter in a threshold field returns focus to its image.
- **Keeping work.** The right image keeps its WSI and thresholds when Compare is
  turned off and on. Each WSI builds its own distance map; the same WSI reuses
  one, and identical settings share one render.
- **Tab.** The tab shows a teal split-view icon before its name and is named
  `left vs right` for two WSIs. A long name is shortened in the middle of each
  WSI name (for example `11a639ce…160216 vs 6e3c923e…143918`). Space is reserved
  for the copy and close buttons so hovering and switching tabs keep the title
  layout stable. The tooltip lists the full left and right names.

## Results

The **Results** panel shows a small table headed by the WSI name, with its
**Anomaly** percentage (to two decimals, for example 33.41%) and **Patches**, the
non-overlapping patch count. In Compare there is one column per image.

- The anomaly percentage counts label-0 patches whose normalized score is above
  the fixed cutoff of 0.25. It is a patch count, not a pixel area.
- Non-overlapping patches are distinct CSV coordinates on a fixed
  224-pixel-spaced subgrid (every second row and column, starting at `1_1`). See
  the [Developer Guide](DEVELOPER_GUIDE.md#results) for the exact rules.

While the distance map is being built, the panel shows the percentage of the
mapping CSV processed and the elapsed time; blur and QC cleanup is the last step.
Rendering after a threshold or opacity change shows its percentage and elapsed
time; in Compare the percentage covers every image being rendered. Image loading
is shorter and shows the elapsed time with an activity bar.

## Save and export

**Save Visualization PNG** (Ctrl+S) saves the active tab's full composite at
base-image resolution, with the current overlay opacity.

- A white band above the image names the WSI and the lower and upper thresholds,
  so the PNG explains itself wherever it is opened. The caption's size follows
  the image's shorter side, so a wide slide gets the same heading size as a
  square one.
- The suggested name records the same, for example `slide_LT500_UT580.png`. A
  comparison places the left image beside the right one, each under its own
  caption, and names both: `slide_A_LT500_UT580_B_LT510_UT590.png` or
  `slideA_vs_slideB_LT500_UT580.png`.
- The PNG carries no metadata, and no other files are written.
- The save dialog opens in the folder you last saved to (the Pictures folder the
  first time), not the WSI's folder. An existing file is never replaced: saving
  again adds `_1`, `_2`, and so on. The confirmation repeats the thresholds and
  names the file when a number was added.

**Export ▾** in the toolbar offers **This View…** (Ctrl+E), which saves the current
tab as a [shared view](#share-a-view), and **All Tabs as CSV…**, which writes one
row per setting for each tab with a heatmap (in Compare, a row for each image with
that image's files) and confirms when it is done.

- The suggested CSV filename is `WSI_Results_YourName_YYYY-MM-DD.csv`; you can
  change it in the save dialog. Unsupported filename characters are replaced.
- Each CSV row records the thresholds and opacity the shown heatmap was made with,
  and its results at those settings (`anomaly_percent`, `nonoverlapping_patches`).
  A threshold typed just before exporting, or one that cannot be used (such as an
  upper threshold below the lower one), is not recorded until its heatmap has
  rendered; the confirmation says when that happened.
- The cutoff and mapping settings are included in every row, with your name and
  the export time (`exported_by`, `exported_at`, in UTC).
- If the file cannot be written (for example, because it is open in Excel), a
  message explains what to do.

## Share a view

A shared view is a small `.wsiview` file that holds one tab: its input files, mode,
thresholds, opacity, overlay, Compare options, zoom and position, and its results.
It does not contain the images or the CSV; whoever opens it needs access to the
same files on the network share.

**Export.** Choose **Export ▾ → This View…** (Ctrl+E). The tab needs all its inputs,
a built distance map and valid thresholds (in Compare, on both sides); typed values
are applied first, and a message says what is still missing.

- The suggested name is `SlideName_YourName_YYYY-MM-DD.wsiview`, or
  `SlideA_vs_SlideB_YourName_YYYY-MM-DD.wsiview`. The dialog opens in the folder of
  your last view, and an existing file is never replaced (`_1`, `_2`, … are added).
- Each file is recorded by its network share and its place inside it, so a
  colleague who maps the same share as another drive letter (`Z:` instead of `Y:`)
  still opens it. Files on your own disk are exported with a warning, because others
  cannot open them.

**Open.** Double-click a `.wsiview` file, choose **Open View…** (Ctrl+O), or drag it
onto the window. A summary shows who shared it and when, and each image's WSI,
thresholds and result; **Open** reuses the current tab if it has no loaded inputs,
otherwise it opens a new tab. Other tabs stay as they are. If all tabs are closed,
one tab is created. If the app is already open, a double-clicked file opens there.

- The images load and the heatmaps are rebuilt from the shared files, with
  progress; the settings stay locked until the view is ready. Then the zoom and
  position are restored (Fit adapts to your window).
- If a file cannot be found, the summary lists it: connect the network drive and
  **Retry**, or **Locate…** the file yourself (it must have the same WSI name).
- If a file changed since the view was shared, or a rebuilt result differs from
  the shared one (for example `shared 33.41%, now 31.02%`), a message says so.
- The tab shows a teal arrow into a tray before its name. Its tooltip says which
  file it came from, who shared it and when. An **M** to the right of the name
  means **Modified**: settings or inputs differ from the imported or last exported
  view. Returning all settings to that state removes the M. Zoom and pan alone
  are browsing and do not mark it modified.
- Exporting **This View…** successfully removes the M and records your current
  name in a new copy. CSV and PNG exports do not clear it. Changes made while
  a view export is running remain marked if they were not included in that export.
- Closing a modified imported view offers **Export Updated View…**, **Discard
  Changes** or **Cancel**. Cancelling or failing an export keeps the tab open.
  This also applies to Close Other Tabs, closing the app and Refresh Preview.
  Ordinary tabs and unchanged imported views close without this prompt.
- Replacing or clearing a file removes the imported icon, but unexported edits
  keep their M and close protection.

A `.wsiview` file is indented JSON: open it in Notepad (right-click → **Open
with**) to read it. **Open View…** also accepts the same content saved as `.json`.

## Messages

Warnings, notices and errors open in the app's own dialog: a heading, a short
explanation of what to do next, and any file path or files to check. Errors are
described in plain words (a moved or deleted file, a file open in another
program, a disconnected drive, a CSV row that cannot be read); the technical
details go to the [log file](#log-file). For something unexpected, the message
asks you to try again and send the log file.

Large slides can use a lot of memory, especially with several tabs. Close unused
tabs to release their images. Loading new inputs and closing a tab wait until its
background work finishes, and the app asks you to wait if you close it while
images are still being processed.

## Log file

The app keeps a readable log of what it does: start and close, files loaded and
saved with their sizes and counts, notes, and errors with full details. Data
values such as distances are never logged.

- Logs are stored per user in `%LOCALAPPDATA%\WSIAnomalyHeatmapVisualizer\logs\`,
  never in the project folder or on a network share. The installed app writes
  `wsi_viewer.log`.
- Each file rolls over at 1 MB and keeps three older files, so the logs stay
  under about 4 MB.
- Each run starts with a header showing the date and version. Each line shows the
  time, level (blank for information, `NOTE`, `WARN`, `ERROR` or `CRASH`), area
  (App, Load, Build, Render, Save, Export or Import) and message.
- If the log folder cannot be created, the app still runs, without a log file.
- **Open Log Folder** in **About** opens the folder in File Explorer, so the log
  can be attached when reporting a problem.

## Keyboard and mouse

Click the image first. Threshold shortcuts are suspended while editing text or
numbers. **Keyboard Help** (F1) lists the same shortcuts.

| Input | Action |
| --- | --- |
| L / Shift+L | Decrease / increase the lower threshold by 1 |
| U / Shift+U | Decrease / increase the upper threshold by 1 |
| H | Show / hide the overlay |
| C | Turn Compare on / off |
| Shift+< / Shift+> | Decrease / increase opacity by 5 percentage points (Shift+comma / Shift+period) |
| F | Fit the image to the workspace |
| Ctrl+wheel | Zoom |
| Touchpad scroll / wheel / drag | Pan without changing zoom |
| Shift+wheel | Pan horizontally |
| Ctrl+T / Ctrl+W | New / close tab |
| Ctrl+Tab / Ctrl+Shift+Tab | Next / previous tab |
| Ctrl+S | Save the visualization as PNG |
| Ctrl+E | Export this view as a `.wsiview` file |
| Ctrl+O | Open a shared view |
| Ctrl+B | Show / hide the sidebar |
| F1 | Open Keyboard Help |

Opacity shortcuts apply at once, without the 180 ms wait used for typed
changes. If a calculation is running, the latest requested opacity renders right
after it finishes, without queuing the values in between.
