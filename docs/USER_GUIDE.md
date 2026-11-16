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

## The window

The top bar holds the slide search field, **Menu ▾** and **Help ▾**:

| Menu | Items |
| --- | --- |
| **Menu ▾** | **New WSI Tab** (Ctrl+T), **Open Saved View…** (Ctrl+O), **Export ▸** (**This View…** Ctrl+E, **All Tabs as CSV…**), **Save Visualization PNG…** (Ctrl+S) |
| **Help ▾** | **Keyboard Help** (F1), **About** |

A **+** at the end of the tab row also opens a new tab. Menu items that cannot
be used yet are disabled; their shortcuts follow the same rules.

The sidebar on the right shows, from the top: **Slide Library (Shared Across
Tabs)**, **View**, **Current Slide Inputs** (with **Manual Inputs**), **Heatmap**
and **Results**. Use the arrow beside it, or **Ctrl+B**, to slide it closed or
open; see [View and zoom](#view-and-zoom).

## Tabs

Each tab holds one WSI (two in [Compare](#compare)). Open a tab with **+**,
**Menu ▾ → New WSI Tab** or Ctrl+T. When every tab is closed, the workspace
shows **No WSI Tabs Open** with how to open one.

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
  Duplicates share an automatically generated mask in memory rather than
  generating it again.
- A teal arrow into a tray marks a view opened from a shared file; see
  [Share a view](#share-a-view).

## Open a slide from the library

The slide library is the usual way to open a WSI. It finds the slide's SVS/NDPI
file, generates its tissue mask and loads its mapping CSV in one step.

### Set up the library

In the sidebar's **Slide Library (Shared Across Tabs)**:

1. **Select WSI Path List (.txt)**: a text file with one SVS or NDPI path per
   line. Quoted paths, blank lines and `#` comment lines are allowed; relative
   paths resolve from the TXT's folder.
2. **Select Mapping Folder**: the folder holding the mapping CSVs. A CSV matches
   a slide when its filename, without extensions, equals the slide's filename,
   ignoring case. Only that folder is searched, not its subfolders.

Either can be selected first. A loaded list or folder turns green with a tick.
Once both are indexed, the sidebar reports coverage, for example **95/100 WSIs
matched · 5 missing**, and the folder indicator turns to a warning when CSVs are
missing or ambiguous. **View Missing** lists the affected slides; names and
paths can be selected and copied, and Close, Enter, Escape or clicking outside
closes the list. Coverage is based on filenames only; CSV contents and WSI
availability are checked when a slide opens.

**Reload Library** picks up changes to the TXT or the mapping filenames.
Indexing runs in the background and does not open any WSI. The library is shared
by all tabs and is **session only**: closing the app clears both selections.
Changing or reloading it never changes slides that are already open.

### Search

Click the search field in the top bar or press **Ctrl+F**, then type any part of
a slide's name or ID. The search is disabled, showing **Select WSI TXT and Mapping
Folder**, until both selections are indexed; slides with missing CSVs stay
searchable but cannot open.

- Up to six ranked matches appear, with the matching text highlighted and the
  mapping status on the right: green **CSV found**, amber **CSV missing** or
  **CSV ambiguous**. Slides that share a filename show their folder underneath.
  Long names are shortened in the middle; hover for the full name and path.
- Choose a match with the mouse, or with the arrow keys and Enter. Enter without
  a selection opens only a unique match; when several slides match, the list
  stays open. Escape closes the list.
- Searching uses the in-memory index and does not read any files.

### What opening does

Choosing a slide whose CSV is missing or ambiguous explains the problem and
opens nothing. Otherwise the slide opens in the current tab if that tab is
completely empty, or in a new tab:

1. The WSI's analysis level is read.
2. A tissue mask is generated, or reused if this session already generated it
   (see [Automatic tissue masks](#automatic-tissue-masks)).
3. The mapping CSV is checked and the distance map is built.

Choosing a slide that is already open or still loading switches to that tab
instead of opening it twice. A tab with a different CSV or a manually supplied
mask counts as a different view. A request keeps the files it started with even
if the library changes while it loads. The search clears once the slide opens;
a failed or cancelled load keeps the query, and text typed during loading is
kept.

New slides start with empty lower and upper thresholds, so a heatmap appears
only after you enter both; thresholds are never copied from another slide.
Opacity and overlay visibility are taken from the current tab.

## Automatic tissue masks

When a WSI opens without a supplied mask, the app generates its tissue mask in
the background from the stored analysis level. No reference mask or CSV value is
used to generate it.

- The sidebar's mask button reads **Generated Mask — Replace…** and the Compare
  chip reads **Generated Mask**. Click either to replace it with a mask file.
- A generated mask that is empty or covers the whole image is shown for review
  (**Review Generated Mask**) and is used only if you accept it.
- Generated masks are kept for the session: unused ones stay in a 128 MiB cache,
  so reopening the slide does not generate it again. The cache clears when the app
  closes.
- One slide is prepared at a time; other tabs stay usable meanwhile.

### WSI requirements

The WSI must report a 40x objective and contain a stored level near the 2.5x
analysis scale (within 1% in both dimensions and in the reported downsample).
Levels above 120 million pixels are rejected. A supplied mask must exactly match
that level's dimensions; masks are never resized or cropped to force a match.
Matching filenames and dimensions alone do not prove alignment, so use masks
made for the uncropped, unrotated slide.

From source, direct WSI viewing and mask generation need the optional
dependencies:
`.venv\Scripts\python.exe -m pip install -r requirements-wsi.txt -r requirements-masks.txt`.
Large analysis images and mask generation need memory beyond the caches
described here. The installer and its bundled native-library licences have not
yet been validated for this workflow.

## Loading progress

Slide reading, mask generation and mapping reconstruction show a centred card
over a softly faded workspace, with the current stage, elapsed time and a
percentage of completed steps. A single native image read cannot report progress
of its own, so the bar holds until it finishes. In Compare, a load into one side
covers only that side.

**Cancel Loading** on the card stops after the current operation; it cannot
interrupt a native read midway. A failed or cancelled load keeps any inputs that
were already there, and **Retry WSI Loading** in the sidebar repeats the same
request. Routine threshold and opacity updates refresh the heatmap without the
card.

## Manual Inputs

Expand **Manual Inputs** under **Current Slide Inputs** to load raster files
yourself, or to replace one input of a loaded slide. It contains **Load Base
Image**, **Load Tissue Mask** and **Load Mapping CSV**; thresholds, opacity and
results stay outside it. In Compare, the sidebar names the selected side (LEFT or
RIGHT) and its buttons act on that side. Click an image to select its side.

| Input | Format |
| --- | --- |
| Base image | PNG, JPEG or TIFF (use the slide library for SVS/NDPI) |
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

## WSI detail

The analysis image gives a fast overview. Zooming beyond its resolution
requests higher-resolution regions of the WSI in the background; the overview
stays visible while they load. Panning reuses cached regions and requests newly
visible ones without rebuilding the heatmap. Display scaling is included when
choosing a resolution level, and between stored levels the finer level is
reduced to about one pixel per screen pixel. The zoom percentage still describes
zoom relative to the analysis image, not microscope magnification.

Anomaly colours are a separate transparent layer above the WSI detail. They keep
the analysis resolution: zooming does not create finer anomaly predictions.
Reduce opacity or switch off **Show Overlay** to inspect tissue clearly; opacity 1
covers masked tissue with opaque anomaly colours. Scores and patch counts do not
change. The slide reader's colours can differ slightly from an IFR PNG.

Both panes share a 128 MiB cache of decoded regions. Each pane shows at most 64
regions and releases them when hidden; very large viewports may use a coarser
level to stay within that limit. When changing resolution, previous regions stay
beneath incoming ones until they are replaced. Each shown WSI is opened once and
closed when no pane shows it.

On a read error the app retries once with a fresh connection. If that also fails,
only the unreadable regions are paused and tried again after five seconds, for at
most three failed attempts per region; other regions keep loading. After that, a
notice asks you to reload the input, which starts a fresh retry budget. A WSI
whose pyramid changed, an allocation failure or another unexpected error stops
detail reading with a notice. Responsiveness on shared drives has not yet been
measured.

**Save Visualization PNG** still saves the analysis-resolution composite, not a
high-resolution screenshot of the current view.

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
| **Show Overlay**, **Overlay Opacity**, **Save Visualization PNG…**, **Export → All Tabs as CSV…** | A heatmap |
| **Build Heatmap** | All three inputs and, once the distance map is ready, both thresholds (hover over it to see what is missing) |
| Typed zoom and Ctrl+wheel zoom | Both thresholds committed for that image, with upper ≥ lower |
| **Fit (F)** | A base image |

Keyboard shortcuts follow the same rules. Clearing a threshold locks zoom again;
automatic fitting and restoring a shared view still position the image.

## View and zoom

Use the arrow beside the sidebar, or **Ctrl+B**, to slide the sidebar closed or
open. Its controls keep their sizes and values. The slide gains the released
space: Fit follows the viewport, while manual zoom and the image centre are
preserved where the image bounds allow. Each tab keeps its own drawer state.

The **View** section holds **Compare (C)**, **Show Overlay (H)**, **Link Zoom and
Pan** (in Compare), then the zoom percentage and **Fit (F)**.

- New images open fitted to the workspace. Fit follows window and tab size
  changes until you zoom; **Fit (F)** restores it.
- To zoom to a place, click it in the image, then type a zoom percentage and
  press Enter or leave the field. That place is centred where the image bounds
  allow. Without a selected place, the current view centre is kept. Dragging to
  pan does not select a place, and Fit clears the selection.
- The zoom field shows a plain number while you edit it and adds **%** again
  after Enter or when you leave it. Leaving it without changing the value keeps
  Fit active. Scrolling over the field changes neither zoom nor the sidebar.
- The percentage also updates on Ctrl+wheel zoom and on Fit. 100% is the base
  image's native pixel scale, not the slide's microscope magnification.

## Compare

Turn on **Compare (C)** at any time, even in a new tab. A loaded WSI moves to
the left.

### Fill an empty side

Each empty side shows a card near the top of its pane with three parts:

- **Slide Library**: type a WSI name or ID. Every match is listed with its CSV
  status; up to seven rows show at once in a floating list that scrolls for the
  rest and does not move the controls below. A line under the field gives the
  number of matches. Arrow Down moves into the list and Enter confirms a selected
  or unique match. Escape closes the list, clears the query and leaves the field.
  The search is disabled, with an explanation, until the library is set up.
  **Ctrl+F** always goes to the top search, not to this field.
- **Open Tabs**: the **Use Slide from Tab** dropdown lists loaded Single-mode tabs
  (**No Open Tabs Available** when there are none). Choosing one copies its
  inputs and committed thresholds without reading the WSI again. Compare tabs are
  not listed, and repeated names get a tab number.
  **Use the Same WSI as Left** (or **as Right**) appears here while the other
  side has a slide; see below.
- **Manual Inputs**: load a base image, tissue mask and mapping CSV for that side.

A library slide loads into that side only, without opening a tab. The other side
keeps its inputs, thresholds, navigation and overlay setting, and the tab's
opacity is kept. Cancelling, a failure or a rejected mask review leaves both
sides as they were; **Retry WSI Loading** keeps the same side and CSV. A copied
slide is independent: changing either tab does not change the other.

### Working with two sides

- **Same WSI.** **Use the Same WSI as Left** shows the left WSI on the right
  with empty thresholds, to compare it at other thresholds; zoom and pan are
  linked. A cleared left side offers **Use the Same WSI as Right**: the right
  keeps its thresholds and heatmap, and the left shows the same WSI with empty
  thresholds. Loading the left WSI's own three files on the right works the same
  way: both sides share one WSI and its distance map is not built twice.
- **Files.** Each image shows chips under its name. Raster inputs show **Base
  Image**, **Tissue Mask** and **Mapping CSV**; a slide from the library shows
  **WSI Loaded** (an indicator only) and **Generated Mask**. A green tick marks a
  loaded file; click a chip to load or replace that input. **Current Slide
  Inputs** in the sidebar acts on the selected side.
- **Clearing.** The × beside an image's chips clears that side so another WSI can
  be loaded there. The other side stays loaded, including when both sides show
  the same WSI.
- **Thresholds.** The sidebar holds both images' thresholds under **LEFT** and
  **RIGHT**. The right image starts with empty thresholds and asks for them. For
  another WSI, **Same Thresholds for Both** judges both slides by the left
  thresholds. Each side is evaluated separately: a side with valid thresholds
  renders while the other still waits, and the Results message names the side
  that needs thresholds.
- **Selected side.** Click an image to select it. The zoom field, **Show
  Overlay** and **H** then apply to that image; each side keeps its own overlay
  visibility, which shared views, Duplicate Tab and saved PNGs keep. Opacity is
  shared.
- **Navigation.** **Link Zoom and Pan** starts on for the same WSI and can be
  switched off. For different WSIs or an empty side, it is off and disabled,
  including when opening a shared view. Click a place in either image before
  typing a zoom percentage; **Fit (F)** fits both. The L / U shortcuts act on the
  selected image's thresholds, and Enter in a threshold field returns focus to
  its image.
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

## Save and export

**Menu ▾ → Save Visualization PNG…** (Ctrl+S) saves the active tab's full
composite at analysis resolution, with the current overlay opacity.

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

**Menu ▾ → Export** offers **This View…** (Ctrl+E), which saves the current tab as
a [shared view](#share-a-view), and **All Tabs as CSV…**, which writes one row per
setting for each tab with a heatmap (in Compare, a row for each image with that
image's files) and confirms when it is done.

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
It does not contain the WSI, images or the CSV; whoever opens it needs access to
the same files on the network share.

**Generated masks.** A view whose mask was generated automatically also gets a
`<view>.wsiview.assets.<id>` folder beside it, holding the exact masks (both, in
Compare, when they differ). **Share the `.wsiview` and its assets folder
together** and keep them side by side. On opening, the app checks each mask's
dimensions and pixels; a missing or changed mask offers **Locate…** or **Cancel**
and is never generated again silently. Views with supplied masks refer to the
mask file on the share like any other input.

**Export.** Choose **Menu ▾ → Export → This View…** (Ctrl+E). The tab needs all its
inputs, a built distance map and valid thresholds (in Compare, on both sides);
typed values are applied first, and a message says what is still missing.

- The suggested name is `SlideName_YourName_YYYY-MM-DD.wsiview`, or
  `SlideA_vs_SlideB_YourName_YYYY-MM-DD.wsiview`. The dialog opens in the folder of
  your last view, and an existing file is never replaced (`_1`, `_2`, … are added).
- Each file is recorded by its network share and its place inside it, so a
  colleague who maps the same share as another drive letter (`Z:` instead of `Y:`)
  still opens it. Files on your own disk are exported with a warning, because others
  cannot open them.

**Open.** Double-click a `.wsiview` file, choose **Menu ▾ → Open Saved View…**
(Ctrl+O), or drag it onto the window. A summary shows who shared it and when, and
each image's WSI, thresholds and result; **Open** reuses the current tab if it has
no loaded inputs, otherwise it opens a new tab. Other tabs stay as they are. If
all tabs are closed, one tab is created. If the app is already open, a
double-clicked file opens there. Views of SVS/NDPI slides need the optional WSI
dependencies.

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
with**) to read it. **Open Saved View…** also accepts the same content saved as
`.json`.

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
numbers. **Keyboard Help** (F1) lists the heatmap, application and navigation
shortcuts.

| Input | Action |
| --- | --- |
| L / Shift+L | Decrease / increase the lower threshold by 1 |
| U / Shift+U | Decrease / increase the upper threshold by 1 |
| H | Show / hide the selected image's overlay |
| C | Turn Compare on / off |
| Shift+< / Shift+> | Decrease / increase opacity by 5 percentage points (Shift+comma / Shift+period) |
| F | Fit the image to the workspace |
| Ctrl+wheel | Zoom |
| Touchpad scroll / wheel / drag | Pan without changing zoom |
| Shift+wheel | Pan horizontally |
| Ctrl+F | Search the slide library |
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

Buttons do not keep a focus ring after a mouse click or after a popup or dialog
closes. Keyboard focus (Tab and Shift+Tab) stays visible.
