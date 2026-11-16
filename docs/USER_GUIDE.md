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

Configure the WSI path-list TXT and mapping folder, then find the slide using
the top search bar. Library search loads its SVS/NDPI, automatically generates or
reuses the mask, and selects the corresponding CSV together.

Expand **Manual Inputs** to load a legacy PNG/base image, supply or replace
a tissue mask, or load/replace its mapping CSV. All three file controls stay
inside this section. It slides open; thresholds,
opacity and results remain outside it. In Compare, the sidebar identifies the
selected left or right image, and its input controls target that image.

| Input | Format |
| --- | --- |
| Base image (Manual Inputs) | PNG, JPEG or TIFF only |
| WSI (Slide Library) | SVS or NDPI; automatic tissue-mask generation |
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

For direct WSI viewing, select the original SVS/NDPI through library search;
its matching CSV is loaded automatically. When no explicit mask is
loaded, the app generates a tissue mask automatically in the background. The
input button/chip reads **Generated mask**; it can still be clicked to replace
the mask manually. An existing manually supplied mask is preserved when loading
a matching WSI. PNG/JPEG/TIFF inputs retain the manual-mask workflow.

During WSI loading, the sidebar shows the current stage and **Cancel Loading**.
Cancellation takes effect between image operations. Failed/cancelled replacements
retain previous inputs; **Retry WSI Loading** retries an unchanged request.
Empty/all-foreground generated masks require explicit acceptance. No reference
mask is needed. Generation and reconstruction jobs run one at a time, while
other tabs remain usable. Duplicate tabs reuse immutable mask pixels; unused
masks have a separate bounded 128 MiB session cache, cleared on app exit.

 The WSI must report a 40x objective
and contain a stored level near the current 2.5x analysis scale (within 1% in
both dimensions and reported downsample). Its dimensions must exactly match
the mask. Use masks for the uncropped, unrotated slide; matching filenames and
dimensions alone do not establish alignment. Masks are never resized or cropped
to force a match. Unsupported geometry is rejected; the PNG workflow remains.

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
`.venv\Scripts\python.exe -m pip install -r requirements-wsi.txt -r requirements-masks.txt`, then run
`Start_Viewer.bat`. Large analysis images and generation temporaries add memory beyond the cache; WSI
analysis levels above 120 million pixels are rejected. The installer and its
bundled native-library licences have not yet been validated for this preview.

## Slide library and search

In the right sidebar's **Slide Library (Shared Across Tabs)**, use **Select WSI Path List (.txt)…** and select the folder
containing the mapping CSVs. The TXT contains one SVS/NDPI path per line; quoted
paths, blank lines and `#` comment lines are supported. Relative paths resolve
from the TXT's folder. CSVs match by slide filename without the WSI extension,
case-insensitively, in the selected folder only. The app does not search subfolders.

The library is **session only**, including dev preview: closing the app clears
these two selections and the index. Open tabs retain their selected inputs when
you change/reload the library. **Reload Library** picks up changes to the TXT or
mapping filenames. Indexing is in the background and does not open the WSIs.

Search is disabled until both a valid TXT list and mapping folder finish indexing.
It shows "Select WSI TXT and Mapping Folder" while setup is incomplete. Missing
individual CSVs do not disable search; their slides remain visible but cannot open.
The sidebar shows **95/100 WSIs matched · 5 missing**, for example. **View
Missing** lists the affected slides (also any ambiguous mappings). This checks
filenames, not CSV contents or WSI availability; actual files are checked on open.

Use the search row or **Ctrl+F**, then type any part of a slide's name/UUID. Up to
six ranked matches show CSV availability and folder hints for duplicate names.
Matching text is highlighted; the supplied dropdown opens/closes smoothly.
Choose a row by clicking or with arrows and Enter. Enter without an explicit
selection opens only a unique match. Ambiguous names keep suggestions open.
Escape dismisses the popup. Typing searches the memory index without disk reads.

Selecting a slide with a missing/ambiguous CSV explains the problem without
opening a tab. A valid selection reuses a completely empty tab, otherwise opens
a new Single tab: read WSI, generate/reuse mask, reconstruct CSV, then render
when thresholds are valid. Repeated selection focuses a matching pending/open
view rather than duplicating it; different CSVs/manual masks remain independent.
The request retains its original files even if the library changes while loading.
Cancel/retry and generated-mask review work as with manual WSI loading.

Newly searched slides start with blank lower and upper thresholds. Enter both
values before building the heatmap; thresholds are never inherited from another
slide. Opacity and overlay preferences can carry over. Existing loaded tabs keep
their settings when selected again.
Search is in the top toolbar with a compact width; **Menu ▾** and **Help ▾**
are on the right. Menu contains opening/saving and the Export submenu; Help
contains Keyboard Help and About. A **+** on the tab row opens a new tab. User name/save-folder preferences keep their existing persistence behavior.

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

- **Empty sides.** Each empty side shows a card with **Slide Library** search,
  an **Open Tabs** dropdown for Single-mode tabs, and **Manual Inputs**. The
  floating suggestion lists scroll over the controls below. Use the search to
  load another WSI, or click **Use the Same WSI as Left** to compare the same
  WSI at other thresholds. A cleared left side offers **Use the Same WSI as
  Right**: the right keeps its thresholds and heatmap, the left shows the same
  WSI with empty thresholds, and zoom and pan are linked. Each side offers the
  other side's WSI only while there is one to use.
- **Files.** While Compare is on, each image loads and replaces its files from
  the chips under its name (**Base Image**, **Tissue Mask**, **Mapping CSV**),
  and from **Current Slide Inputs** for the selected pane. A green tick marks a
  loaded file. Missing inputs keep the same rounded chip and label without the
  tick; click to load them. The sidebar mapping button uses the same loaded
  background/tick as the other inputs.
- **Clearing.** The × beside an image's chips clears that side so another WSI can
  be loaded there. The other side stays loaded, including when both sides
  show the same WSI.
- **Same files.** Loading the left WSI's own three files on the right works like
  **Use the Same WSI as Left**: both sides share one WSI, its distance map is not
  built twice, and the right thresholds start empty. The same applies the other
  way round, reusing the right's distance map.
- **Thresholds.** The sidebar holds both images' thresholds under **LEFT** and
  **RIGHT**. The right image starts with empty thresholds and asks for them. For
  another WSI, **Same Thresholds for Both** judges both slides by the left
  thresholds. Opacity is shared; overlay visibility belongs to each pane.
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

Slide loading, mask generation and mapping reconstruction show progress over
the workspace. Routine threshold and opacity updates refresh the heatmap without
a loading card or dimming transition.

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
same WSI and CSV files on the network share. For generated masks, export also
creates a uniquely named `<view>.wsiview.assets.<id>` folder beside the view.
**Share the `.wsiview` and its assets folder together**, preserving their relative
layout. This folder contains the exact binary masks, including both masks in
Compare when different. The importer verifies mask dimensions and pixel hashes;
missing assets offer Locate/Cancel and are never regenerated silently. Existing
manual-mask views remain readable and keep ordinary shared-file references.

**Export.** Choose **Menu ▾ → Export → This View…** (Ctrl+E). The tab needs all its inputs,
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


### Compare with already opened slides

An empty Compare pane shows a card with three parts. **Slide Library** searches
the uploaded TXT and shows CSV availability; selecting a result loads it into that
empty pane,
generates or reuses its mask and reads the matching CSV without creating a tab.
**Open Tabs** has a **Use Slide from Tab** dropdown listing loaded Single-mode tabs
(**No Open Tabs Available** when there are none); choosing one reuses its inputs and
committed thresholds without rereading the WSI. **Use the Same WSI as Left/Right**
appears there while the other side has a slide. **Manual Inputs** at the bottom
loads a base image, mask and CSV directly. The copied input state is independent;
changing either tab does not replace the other's inputs. Only Single-mode tabs
are listed; Compare tabs are excluded. Names that repeat include a tab-number
hint, without a Left/Right suffix. Without library setup, Open Tabs stays usable;
the disabled library search explains which sidebar selections are required.

Click an image pane to make the zoom field and overlay switch reflect that
pane. **H** and **Show Overlay** affect only that image. Switching panes animates
the overlay switch normally and does not change either image's stored visibility.
Shared views, Duplicate Tab and visualization PNGs retain each pane's visibility;
older shared views use their existing common visibility setting for both panes.

The zoom field shows a plain number while editing and restores **%** after Enter
or focus loss. Scrolling over this field changes neither zoom nor sidebar position.


Zoom entry and Ctrl+wheel zoom are enabled only after that pane has committed
lower and upper thresholds with upper >= lower. Clearing either threshold locks
zoom again. Compare evaluates each side separately (or uses the shared pair when
Same Thresholds is on). Automatic image fitting and saved-view restoration still
position the image normally.

WSI loading and automatic masks use a percentage progress bar with named stages.
It advances as read/mask steps finish; library loading also includes CSV
reconstruction and mask application. The percentage represents completed work
stages, not elapsed time or bytes read. A single native image decode cannot
report intermediate progress, so the bar holds until that operation finishes.


The library search clears after its slide and mapping open successfully, including
when an existing loaded tab is selected. Failed or cancelled loads keep the query.
Typing another query while a slide loads preserves the newer text.


The card sits near the top of the pane; search results float over it rather than
resizing it. Long slide names are shortened in the middle; hover an entry for its full
name/path.


Search suggestions show the slide name on the left and mapping availability on
the right: green **CSV found**, amber **CSV missing** or **CSV ambiguous**. The
search field has a wider preferred size, with a matching suggestion panel; it
still shrinks on smaller windows. Long names shorten before the status column,
and hovering shows their full name/path. Found means the indexed CSV filename
matches; CSV contents are validated when opening the slide.


**View Missing** opens a mapping-issues card with counts and one readable entry
per affected slide. Full names and paths can be selected and copied; long paths
wrap, and longer lists scroll vertically. Close, Enter, Escape or clicking outside
closes it and returns to the viewer.

Buttons throughout the app keep their normal hover and active states without
leaving a focus ring after mouse actions or popup/dialog dismissal. Clicking
elsewhere clears the old button focus. Tab/Shift+Tab and keyboard button operation
retain visible focus; text-field editing indicators are unchanged.


The mapping folder can be selected before the WSI TXT. A successfully indexed
folder gets the same green background and tick as a loaded WSI list. Until the
TXT is supplied this confirms the folder is loaded, without claiming slide
matches. Once both inputs are indexed, the status reports **17/17 WSIs matched**,
for example. Missing or ambiguous matches change the folder indicator to a warning;
search remains disabled until both inputs are ready.


Compare headers show all three input indicators. Raster inputs show **Base Image**,
**Tissue Mask** and **Mapping CSV**. Direct slide files show **WSI Loaded**; automatic
masks show **Generated Mask**. A supplied mask retains the **Tissue Mask** label.
The chips keep their loaded ticks. Base Image, Tissue Mask and Mapping CSV can
replace their corresponding inputs independently; WSI Loaded is an indicator.


The sidebar has one **Load Mapping CSV** control inside Manual Inputs. It and
the Compare header's Mapping CSV chip target the same input. Manual Inputs
contains the base-image, tissue-mask and CSV loading/replacement controls. Changing the
selected pane updates the mapping button's loaded tick and path tooltip.

Threshold prompts identify both images, only the left, or only the right as
appropriate. A valid Compare pane can render while the other awaits thresholds;
its results remain visible alongside the outstanding threshold instruction.


**Load Base Image** in Manual Inputs accepts raster images only (PNG/JPEG/TIFF).
Use the slide library for SVS/NDPI files. A Base Image chip opens the raster
picker; WSI Loaded is a source indicator and does not open a file picker.
Existing shared views retain support for both source types internally.


Direct **Open WSI** file picking has been removed from the menu, sidebar and
Compare placeholders. Use top library search for new tabs; the empty-pane card fills
an empty Compare pane from an open Single-mode tab or a library search result. **Manual Inputs** contains Base Image, Tissue Mask and Mapping CSV in
both the sidebar and empty-pane cards.


### Search the library inside Compare

Type a WSI name or ID in the empty pane's **Slide Library** field. Every match is
listed, with **CSV found**, **CSV missing** or **CSV ambiguous** on the right; up
to seven rows show at once in a floating panel and the list scrolls for the rest.
Opening suggestions does not move Open Tabs or Manual Inputs. The line below gives
the number of matches. Arrow Down moves into results; Enter confirms a selected or
unambiguous match. Missing/ambiguous CSVs explain the issue and open nothing.
Escape dismisses the suggestions, clears the query and removes focus from the
field on either side. A successful load clears the query too.

The chosen WSI/mask/CSV loads in the background into that pane only. The other
pane keeps its inputs, threshold settings, navigation and overlay preference;
the tab's shared opacity is retained. Cancel, failure or rejected mask review
leaves existing panes intact; Retry retains the original pane and mapping path.
Loading from a pane does not clear a newer query in the top search bar.


Compare library suggestions use the same rounded rows, soft shadow, highlighted
matches and smooth height transition as the main search. **Ctrl+F** belongs only
to the main search bar; Compare search has no separate Find shortcut. Click the
Compare field to type there, or use its existing arrow/Enter navigation.


### Loading on the slide workspace

Slide loading, mask generation and mapping reconstruction appear
in a centred card over a softly faded slide workspace. It shows the current
stage, elapsed time and measured percentage where available. **Cancel Loading**
appears for cancellable WSI pipelines; it stops after the current operation.

A Compare pane load covers only that pane, leaving the other usable. The overlay
fades away after completion, cancellation or failure without changing slide
navigation. Loading progress and Cancel are no longer below Results in the sidebar.
