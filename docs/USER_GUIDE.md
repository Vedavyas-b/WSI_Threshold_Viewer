# User Guide

[Overview](../README.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md) · [Testing](TESTING.md)

## Install and open

Run the supplied `WSI_Anomaly_Heatmap_Visualizer_Setup_<version>.exe`, then open
**WSI Anomaly Heatmap Visualizer** from Windows Search or its shortcut. The
installed application includes its dependencies; you do not need Python or the
source code. **About** shows the version and has an **Open Log Folder** button.

The window opens at 1400 × 940, or at 90% of the screen when that is smaller, so
the same image fits the same way on every launch. Settings are kept while tabs
are open; they are not restored after a restart.

## Tabs

Each tab holds one WSI (two in [Compare](#compare)). Open a tab with **New WSI
Tab** or Ctrl+T. When every tab is closed, the workspace shows **No WSI Tabs
Open** with how to open one.

- Clicking a tab only switches to it.
- A dot before the name shows the tab's state: grey while its WSI is being
  prepared, teal once its heatmap is shown.
- Hover over a loaded tab to show a copy button that copies its full WSI name,
  even when the label is shortened. The tooltip shows the full name.
- Right-click a tab for **Copy WSI Name**, **Copy File Paths** (base image,
  tissue mask and mapping CSV), **Close Tab** and **Close Other Tabs**. Tabs
  that are still processing stay open.

## Load a WSI

Use **Load Base Image**, **Load Tissue Mask** and **Load Mapping CSV** in the
sidebar's **Inputs** section.

| Input | Format |
| --- | --- |
| Base image | PNG, JPEG or TIFF. Raw SVS reading is not included in this version. |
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
- **Navigation.** **Link Zoom and Pan** starts on for the same WSI and off for
  another WSI. Click a place in either image before typing a zoom percentage;
  **Fit (F)** fits both. The L / U shortcuts act on the last focused image's
  thresholds, and Enter in a threshold field returns focus to its image.
- **Keeping work.** The right image keeps its WSI and thresholds when Compare is
  turned off and on. Each WSI builds its own distance map; the same WSI reuses
  one, and identical settings share one render.
- **Tab.** The tab shows a teal split-view icon before its name and is named
  `left vs right` for two WSIs. A long name is shortened in the middle of each
  WSI name (for example `11a639ce…160216 vs 6e3c923e…143918`) and fades out under
  the copy button on hover. The tooltip lists the full left and right names.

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

**Export Settings CSV** writes one row per setting for each tab with a heatmap
(in Compare, a row for each image with that image's files) and confirms when it
is done.

- Each row records the thresholds and opacity the shown heatmap was made with. A
  threshold typed just before exporting, or one that cannot be used (such as an
  upper threshold below the lower one), is not recorded until its heatmap has
  rendered; the confirmation says when that happened.
- The cutoff and mapping settings are included in every row.
- If the file cannot be written (for example, because it is open in Excel), a
  message explains what to do.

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
  (App, Load, Build, Render, Save or Export) and message.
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
| F1 | Open Keyboard Help |

Opacity shortcuts apply at once, without the 180 ms wait used for typed
changes. If a calculation is running, the latest requested opacity renders right
after it finishes, without queuing the values in between.
