# User Guide

[Overview](../README.md) · [Getting Started](GETTING_STARTED.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md) · [Testing](TESTING.md)

New to the app? Start with [Getting Started](GETTING_STARTED.md), a step-by-step
first session with screenshots; this guide is the complete reference.

## Install and open

Run the supplied `WSI_Anomaly_Heatmap_Visualizer_Setup_<version>.exe`, then open
**WSI Anomaly Heatmap Visualizer** from Windows Search or its shortcut. The
installed application includes its dependencies; you do not need Python or the
source code. **About** shows the version and has an **Open Log Folder** button.

The window opens at 1400 × 940, or at 90% of the screen when that is smaller, so
the same image fits the same way on every launch. Settings are kept while tabs
are open; they are not restored after a restart. To keep or pass on a view, export
it as a [shared view](#share-a-view).

**Your name.** At your first export (a view, the CSV, or **Export Updated View…**
when closing an edited shared view) the app asks for your name. It adds it to the
views and settings you export so others can see who created or edited them. It is
saved on this computer for your Windows account, kept across updates and
reinstalls, and reused for later exports. Opening and looking at shared views never
asks for a name. **Cancel** stops that export. Change it with **Edit Your Name…**
in **About**.

## The window

The top bar holds the window's slide collection, the slide search field, **Menu ▾**,
**Help ▾** and the moon button for dark mode:

| Menu | Items |
| --- | --- |
| **Menu ▾** | **New WSI Tab** (Ctrl+T), **Open Saved View…** (Ctrl+O), **New Window** (Ctrl+Shift+N), **Run Folder Names…**, **Export ▸** (**This View…** Ctrl+E, **All Tabs as CSV…**), **Save Visualization PNG…** (Ctrl+S), **Save Full-Resolution PNG…** (Ctrl+Shift+S), **Copy View** (Ctrl+Shift+C) |
| **Help ▾** | **Keyboard Help** (F1), **About** |

**Dark mode:** click the **moon** beside **Help ▾** (teal while dark mode is on). The
app starts light; your choice is remembered for the next start. Every window,
including the second window of a Dual tab, switches together with a short fade.
Slides, heatmaps, the difference map and saved or copied pictures look the same in
both modes. Windows' own file and folder pickers follow the Windows setting instead.

A **+** at the end of the tab row also opens a new tab. Every menu item can
be chosen at any time. **Save Visualization PNG…** and **Export** do not grey out
when they cannot run yet: they show a short message saying what is missing (see
[Thresholds and the heatmap](#thresholds-and-the-heatmap)). Their
shortcuts behave the same way.

The collection's name appears left of **Menu ▾**: the run folder, the mapping
folder's parent's parent (for `…\Merck_Coreset_Run_20x_224_40x_224\Augmentation_WSIs\mapping`
it reads **Merck_Coreset_Run_20x_224_40x_224**), with the same
marks as the sidebar (✓ loaded, a teal dot for changes not loaded yet, ! or ⚠
for issues). Long names are shortened in the middle, keeping
their start and end. It only shows the collection; hover over it for the loaded
folders. The window title starts with the same name. The version is in **About**.

Each window has one slide collection, shared by its tabs. To work with another
collection at the same time, open **Menu ▾ → New Window**: the new window has its
own collection and tabs, and the taskbar and Alt+Tab show each window's
collection name. A double-clicked `.wsiview` opens in the window used last. The
app closes when its last window closes. Each window holds its own slides in
memory, so several windows with large WSIs need more memory.

The sidebar on the right shows, from the top: **Slide Collection (Shared Across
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
  Other Tabs**. Tabs that are still processing stay open and cannot be duplicated;
  a short notice says why. A finished duplicate shows **Tab duplicated: *name***.
- **Duplicate Tab** opens an independent copy beside the chosen tab, keeping
  its loaded inputs, heatmap, thresholds, opacity, Compare settings, zoom/pan
  and sidebar state. You can replace any input or change settings in the copy
  without affecting the original. The copy uses the same WSI name with no
  duplicate suffix or imported/modified badge; no input files are copied on disk.
- A teal arrow into a tray marks a view opened from a shared file; see
  [Share a view](#share-a-view).

## Open a slide from the collection

In **Slide Collection (Shared Across Tabs)**, choose a **run folder**: the folder a
run wrote its results to. Click the grey dashed **Select Run Folder** box with the **+**,
or drag the folder from Explorer and drop it on the box. The run's inputs are found
in it, in the folder itself or one of its subfolders:

```
<run>\
  <list>\<list>.txt                                   the slide list, named like its folder
  <list>\mapping\                                    the mapping CSVs
  <list>\Heatmap_AiraDesk\<wsi>\heatmap\<wsi>\Anomaly.png   each WSI's heatmap
  <list>\config_knn*.json                            the run's settings
```

Older runs are read too: their heatmaps are in `AiraDesk_ann` instead of
`Heatmap_AiraDesk`, some as `<wsi>\heatmap\heatmap_0.png`. Only the run's own
`mapping` and heatmap folders are used. Threshold-analysis results kept in the same
run, such as `mapping_470_718` or `Airadesk_470_718`, are never read.

### Run Folder Names

The parts of a run are found by name, in any letter case:

| Part | Built-in names |
|---|---|
| Run settings file | `config_knn*.json` (`config_knn.json` first) |
| Organ settings file | `*_ivfpq*.json` (such as `organ_config_ivfpq.json`) |
| Heatmap folder | `Heatmap_AiraDesk`, then `AiraDesk_ann` |
| Mapping folder | `mapping` |

When a run uses another name, add it in **Menu ▾ → Run Folder Names…**: type it under
its part and click **Add**, then **Save**. The built-in names always stay; added names
only add to them, are kept on this computer (in
`%APPDATA%\WSIAnomalyHeatmapVisualizer\run_names.json`, for each Windows user) and apply
to every run folder and every window. A file name may use `*` (`custom_config*.json`);
folder names are exact. **Remove Added Names** goes back to the built-in names.

You are asked when it matters, without opening the menu:

- **A run folder without a heatmap or mapping folder** by these names opens Run
  Folder Names with the problem at the top and the run's own folders under that
  part: click one to add it (for example `Heatmap_v2`), then **Save**, and the folder
  is opened again.
- **A run without a settings file**, but with a `.json` that holds magnification
  and stride under another name (for example `custom_config.json`), offers
  that file the same way, once per run folder in a session. Without it the run still
  opens, with magnification and stride from the window.

Only names can be added: a heatmap is still `<wsi>\heatmap\<wsi>\Anomaly.png` or
`<wsi>\heatmap\heatmap_0.png`, and a mapping CSV still needs **Imgs** and **distance**.

- **Slide list.** The `.txt` named like the folder it is in (`1a_1b_six_wsis\1a_1b_six_wsis.txt`).
  The box's second line names the list in use. Without a list named like its folder,
  a run's only `.txt` is used, with a note in amber. If that list names none of
  the run's WSIs (it was left from another run), the list that the run's
  settings file names (`test_wsi_list_txt`) is used instead, when it names
  them; the note says so. If the run's settings file has a name the viewer does
  not know yet, Run Folder Names opens so you can add it. A list holds one
  SVS/NDPI path per line; quotes, comments and relative paths are supported.
  On Windows, a list written on Linux also works: a path such as
  `/mnt/cl006/Kidney/slide.svs` is read from the drive mapped to the `cl006`
  network share (for example `Z:\Kidney\slide.svs`), or from the share itself
  (`\\server\cl006\Kidney\slide.svs`) when no drive is mapped to it. If the
  share cannot be reached, the collection says which share to map.
  Slides on **cl002** are read from **cl006**, where they are kept now: a path on
  cl002 (`/mnt/cl002/...`, `\\server\cl002\...` or a drive mapped to it) opens the
  same path on cl006. This applies to WSI lists and shared views.
- **Tissue masks.** Each WSI's mask is made from its heatmap (`Anomaly.png`, or
  `heatmap_0.png` in older runs): every
  pixel that is not black is tissue, including grey blur areas. Its size must match
  the WSI's 2.5x level, as any mask's must.
- **Mapping CSVs.** From `mapping`, one per WSI, named like it.
- **SSIM blur.** A deployment run can also hold `ssim_blur\<organ>\Blur_Mask\<wsi>.png`:
  the areas its SSIM check found blurred. Their patches are left out of the mapping
  CSV, so without this they would show as tissue without a heatmap. When the run has
  them, each slide's SSIM blur is drawn grey on the heatmap like the CSV's blur, and
  Results adds **Blur %**: the share of the tissue shown grey. Anomaly % and the
  score are as the run computed them, from the CSV's patches. A run with several
  organs under `ssim_blur` finds each WSI's mask in whichever organ has it. A run
  without an `ssim_blur` folder (such as a development run) shows no Blur %. A
  shared view keeps the SSIM blur: it is read again from the run when the view is
  opened, and if it can no longer be found the view opens without it and says so.
- **Settings.** Magnification, stride and, when `custom_th` is true, the thresholds
  come from the run's `config_knn*.json`; what it leaves out comes from its organ
  settings file, when it names its `organ` (see [Magnification and stride](#magnification-and-stride),
  [Thresholds from the run](#thresholds-from-the-run) and
  [Organ settings file](#organ-settings-file)).

The WSI name check reads a heatmap mask's name from its WSI folder, since every one
is named alike: `…\Heatmap_AiraDesk\<wsi>\heatmap\<wsi>\Anomaly.png` and
`…\AiraDesk_ann\<wsi>\heatmap\heatmap_0.png` belong to `<wsi>`. A message about names
that do not match shows that name in brackets.

A folder that is not a run (no slide list, or no `mapping` or heatmap folder beside
it) is not used: a notice and the box's second line, in amber, say what
is missing. Hover over the box for the full text and the paths. A run without a
settings file shows *No run settings file* in amber: its magnification and stride are
those set in the window, and no thresholds are filled in. The section never
changes size: **Clear Collection** is always there, greyed out until a run folder is
chosen. **Manual Inputs**, under Current Slide Inputs, still load a base
image, tissue mask and mapping CSV by hand.

Then click **Load Collection**. A loading card covers the box (within its size, so the
sidebar does not move) while the app reads
the slide list, the heatmaps and the mappings in order. Its text names the current
step. First the folders are listed: the bar stays at 0% while the card counts the
files found, except for a run's heatmaps, where it moves as each WSI's heatmap is
looked up (**N/M WSI folders checked**). Then the bar moves with the work done, and its percentage always
matches how far it is filled. When it finishes, a notice reports how many views
are ready. While it loads, the button reads **Cancel Loading**: it stops once the
files being read are done, and the collection, your selection and its mark stay as
they were. After a successful load the button reads **Reload Collection**.

**Clear Collection**, on its own row below (greyed out until a run folder is chosen),
forgets the run folder in this window (it asks first when a collection is loaded), and
a notice confirms it, also when the folder was only chosen and not loaded yet. Open
tabs keep their images.

Filename IDs pair the files: the WSI `slide.svs`, the heatmap folder `slide` and
`slide.csv` match. Multiple matches are reported as ambiguous, never selected
arbitrarily.

Search enables after the collection loads. The status reports how many
views are ready, for example **34/36 views ready to open**. **View Issues**
shows affected slides; ready slides remain usable. Reload Collection refreshes
only changed inputs, using cached indexes for the rest. It reads file names, sizes
and times and never opens WSIs or heatmaps while indexing. It checks for added,
removed and updated files and compares the WSI list's contents. If nothing has
changed, a short notice says so; otherwise the notice gives the number of views ready.
Setup is session-only.

### Changes and Reload Collection

Choosing a new run folder or slide list stages the change. Click **Reload
Collection** to apply it. The previous collection stays available during the
load and remains active if any input fails; the affected button shows an error.
After a successful load, the new collection becomes active:

- **Teal dot in the run folder box's top-right corner**: you chose this run folder (or another slide
  list), but it is not loaded yet. It is not a problem: click Load Collection (or
  Reload Collection) to use it. Search and the open views keep using the loaded
  collection. Hover over it to see the new run folder.
- **Amber circular arrow on Reload Collection**: a selected input changed, files
  were added, removed or updated on disk, this tab uses an older mask or mapping
  CSV, or the last reload failed. Hover over the button for the specific reason. The app
  checks loaded files when you switch back to it and every five minutes. Each
  view remembers its mask and CSV contents, so restoring a file to its original
  contents clears its reload mark.

Reload Collection updates the view of the tab where you click it: a changed
mask or mapping CSV is swapped in and the distance map rebuilt, keeping the
image and zoom (no WSI is read again). A new mask keeps the thresholds; a new
mapping CSV clears them, since its distances may be on another scale (raw
against normalized), and the fields' examples and the slider follow the new
distances. A slide opened from the collection starts with its run's thresholds when the run's
`config_knn*.json` gives them (see [Thresholds from the run](#thresholds-from-the-run)),
otherwise with empty thresholds (LT and UT).
Other tabs keep their views
unchanged, with the reload arrow, so you can compare the old and new results side by side;
click Reload Collection in such a tab to update it too. A slide that the reloaded
collection can no longer open (for example, its CSV is missing in the new mapping
folder) keeps its current files, and the notice says so.

When every tab is closed, the screen shows the same run folder box and buttons, with
**New WSI Tab** and **Open Saved View…**. The collection stays loaded, and the top
search still opens a slide in a new tab. Changed inputs and files on disk still
wait for **Reload Collection**, even when no tab is open.

### Search and opening

Use the top search or Ctrl+F. Clicking into the empty search lists every slide of
the collection; typing narrows the list to the matching ones, all of them, best
first. Six rows show at a time: scroll with the mouse wheel or the arrow keys to
see the rest. Opening a slide from the list leaves the search, so the keys go to
the image again. Matches show a pastel **PNG** or **WSI** badge
before mask and CSV availability. Loading both an image folder and a WSI TXT keeps
both indexed: 20 slides available in both forms give 40 selectable views. Each
representation uses the matching supplied mask and CSV. Loading a new source leaves
already loaded tabs unchanged. The source menu can stage removal of either
selection; Reload applies it without deleting files or closing tabs. PNG is the base-image
badge; other supported raster formats still work.
Choose by mouse or arrows/Enter; an unselected Enter opens only a unique match.
Missing or ambiguous inputs block only that slide. Search reads its memory index,
not the shared drive on every key. Long names are elided and shown fully on hover.

Selection uses a truly empty tab or creates a new Single tab. In a Compare tab whose
left side is still empty, the slide opens on the left side and the tab stays in
Compare. It reads the
supplied mask and source, validates the CSV, reconstructs and checks input
freshness before publishing. No mask is generated, guessed or resized.
Repeated selection focuses a matching source/mask/CSV view or pending request.
If a search load fails, the search field keeps your query so you can try again.
Cancelling the load or opening the slide successfully clears the query, except
when you have already typed a newer one, which stays. Retry keeps the original
input snapshot.
New search loads start with empty LT/UT; enter both to generate the heatmap.

## Supplied tissue masks

Every slide needs a tissue mask that you supply; the app never creates one.
You can open a WSI or base image on its own with Manual Inputs: it shows, and
you can zoom, pan and Fit it straight away. The heatmap needs its mask and CSV
as well. Views shared by older versions of the app may carry their own mask
in an assets folder beside the `.wsiview`; they still open after the mask's
pixels are checked, and a missing or changed mask asks you to **Locate…** it or
**Cancel**.

### WSI requirements

The WSI must report its objective magnification and contain a stored level near
the 2.5x analysis scale (within 1% in both dimensions and in the reported downsample).
Levels above 120 million pixels are rejected. A supplied mask must exactly match
that level's dimensions; masks are never resized or cropped to force a match.
Matching filenames and dimensions alone do not prove alignment, so use masks
made for the uncropped, unrotated slide.

The installer includes OpenSlide. From source, install requirements.txt. Large
analysis images and reconstruction arrays need memory beyond tile caches.

## Loading progress

Slide reading and mapping reconstruction show a centred card
over a softly faded workspace, with the current stage, elapsed time and a
percentage of completed steps. The bar glides to each new value, and the
percentage follows the bar. A single native image read cannot report progress
of its own, so the bar holds until it finishes. In Compare, a load into one side
covers only that side.

**Cancel Loading** on the card stops after the current operation; it cannot
interrupt a native read midway. A failed or cancelled load keeps any inputs that
were already there, and **Retry WSI Loading** in the sidebar repeats the same
request. Routine threshold updates refresh the heatmap without the card.

## Manual Inputs

Expand **Manual Inputs** under Current Slide Inputs in Single mode. Choose
**Load Base Image / WSI**, **Load Tissue Mask** and **Load Mapping CSV**. PNG,
JPEG, TIFF, SVS and NDPI sources are accepted; WSI geometry remains subject to the
requirements above. Mask and CSV filenames must identify the same slide.
The supplied mask is never resized. Inputs can be loaded in either order; the
image shows, and can be zoomed, as soon as it is loaded. All three are required
for the heatmap. When the status reads **3 of 3 inputs loaded**, click **Build
Heatmap** to build the distance map, then enter both thresholds (LT and UT) to
see the heatmap. Replacing a source with a new
slide clears incompatible old inputs. In Compare, the sidebar's duplicate manual
section is hidden: each empty pane has its own Manual Inputs and loaded panes
have replacement chips under the image name.

The analysis uses fixed values (see [Fixed values](#fixed-values)). A CSV alone
cannot establish its coordinate scale, and matching dimensions do not prove slide
identity: check the displayed filenames.

A mapping CSV needs **Imgs** and **distance**. Patch labels come from a **Labels**
column, or the **laplacian_label** column written by the rare-normal-suppression
pipeline (0 for a clean patch, 1 for a blurred one). Blurred patches are shown
grey and left out of **Anomaly %** and the score, whichever column marks them. A CSV
with neither (older runs: `Imgs, ood, distance`) loads with every patch clean: no
grey patches. Other columns, such as `ood` or `rare_normal_vote`, are ignored.

## Magnification and stride

A mapping CSV names its patches by grid position. Where they are drawn depends on the
magnification and stride of the mapping run, so each image has a **Magnification**
dropdown (5x, 10x, 20x, 40x) and a **Stride** field above its thresholds. In Compare
the right image always has its own, under **RIGHT** (in the second window in Dual),
starting with the left's values. Both are off until the image has a mapping CSV, as
the thresholds are until its distances.

- When a mapping CSV loads, both are read from the run's `config_knn.json`: beside the
  CSV, or beside the mapping folder. A run listing several magnifications uses the
  highest: `[20, 40]` is 40x and `[5, 10]` is 10x. The other magnifications are
  then greyed out and Stride is off, because the run used these values.
- A `config_knn.json` that does not list them but names its `organ` takes them from
  its [organ settings file](#organ-settings-file); the tooltip names that file.
- Without a `config_knn.json`, or when neither it nor an organ settings file gives
  them, a slide starts with the values last chosen in this window (40x and 112 to
  start with). A notice asks you to check them until you choose some.
- **A change applies to that image only.** Choosing another value for one side builds
  that side's heatmap again with the same thresholds; the other side and other tabs
  keep theirs. When both sides show the same WSI, the side you change gets its own
  copy, so the other side does not change. The value is also where slides opened later
  start. A shared view's saved values stay with that view until you change them there.
- If a heatmap cannot be built with the new values (for example, the CSV coordinates
  then exceed the image), that side goes back to its values from before and to the
  heatmap it had with them, without reading the CSV again; a notice says so.

If the heatmap fills only part of the tissue, or the app says that CSV coordinates
exceed the image, the magnification or stride does not match the mapping run.

## Thresholds from the run

When a mapping CSV's run has a `config_knn*.json` (beside the CSV or the mapping
folder) with `"custom_th": true`, its `th_lower` and `th_upper` are put in the Lower
and Upper Threshold fields:

- when a slide opens from the collection, on either side in Compare;
- when Reload Collection brings in a new mapping CSV;
- when a mapping CSV is loaded by hand, if both fields are empty.

Thresholds you typed are never replaced. When `custom_th` is false or missing, the
thresholds come from the run's [organ settings file](#organ-settings-file), if its
config names its `organ`. When `threshold_in_percentile` is true (those are
percentiles, not distances), or neither file gives usable thresholds, the fields stay
empty and a notice says the run's config gives no thresholds, together with the
magnification and stride when it gives none of those either.

## Organ settings file

Some runs keep magnification, stride and thresholds per organ in a separate file
(`organ_config_ivfpq.json`), and their `config_knn.json` only names the organ:

```json
"organ": "liver"
```

```json
{"liver": {"thresholds": [500, 650], "magnification": [20, 40], "stride": 112, ...},
 "kidney": {"thresholds": [530, 615], ...}}
```

- **Where it is looked for:** beside the run's `config_knn.json` and in its mapping
  folder, by name (`*_ivfpq*.json`, or a name added in
  [Run Folder Names](#run-folder-names)). A path written inside the config (such as
  `organ_config`) is never opened: copy the organ settings file into the run.
- **What is read:** only the run's organ's own `thresholds`, `magnification` (the
  highest) and `stride`, never keys inside it such as `rare_normal_suppression`.
- **The run's config comes first.** The organ settings file only gives what the
  config leaves out: the thresholds when `custom_th` is not true, magnification and
  stride when the config does not list them.
- **Never silent.** The magnification tooltip and the load log name the file and the
  organ (`organ_config_ivfpq.json (liver)`). When it cannot be used, the note says
  why: none found, no section for the organ, values that are not usable, or two such
  files that give different values (then neither is used).

The organ settings file holds the organ's current values: if it was changed after
the run, the new values are shown.

## Fixed values

These values are built into the app; there are no controls or settings file to
change them. Mapping CSVs must have been produced with the same values.

| Value | Used for | Value used |
|---|---|---|
| Patch size | Each CSV patch's size, in analysis pixels | 224 |
| Mask magnification | The magnification of the tissue mask and the base image shown | 2.5× |
| Anomaly cutoff | A patch counts towards **Anomaly %** above this normalized score | 0.25 |
| Threshold examples | The `e.g.` examples in the empty threshold fields, until a slide's distances are loaded | 500 and 580 |
| Overlay opacity | The opacity a new tab starts with | 60% |

Shared views and the exported settings CSV record each image's magnification and
stride, and the fixed values. A view saved with other fixed values is not opened, so
its results are never shown on another scale.

## WSI detail

The analysis image gives a fast overview. Zooming beyond its resolution
requests higher-resolution regions of the WSI in the background; the overview
stays visible while they load. Panning reuses cached regions and requests newly
visible ones without rebuilding the heatmap. Display scaling is included when
choosing a resolution level, and between stored levels the finer level is
reduced to about one pixel per screen pixel. Zoom is shown as magnification
(2.5x is the analysis image's own scale); 40x is about a typical scan's own detail.

Anomaly colours are a separate transparent layer above the WSI detail. They keep
the analysis resolution: zooming does not create finer anomaly predictions.
Reduce opacity or hide the overlay (the eye, or **H**) to inspect tissue clearly; opacity
100% covers masked tissue with opaque anomaly colours. Scores and patch counts do not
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
`e.g. 500` and `e.g. 580` as examples. Once a slide's distances are loaded, the
examples move inside its range when those values are outside it (for normalized
distances of about 1 to 2, something like `e.g. 1.24`). Until both are entered, a **No
Thresholds Entered** card over the slide explains the next step.

When you zoom in past Fit, the card fades out so the slide can be read, and a
short form of it (for example **⚠ No thresholds entered**) fades in at the right
end of that image's title row. Hover over it for the full sentence, or click it
to go to the Lower Threshold (the sidebar opens first if it is closed). Back at
Fit, the card fades in again. Clicking a place in the image does not change this;
only the zoom does. The same goes for the other cards over an image (**Invalid
Thresholds**, **Updating Heatmap** and, in Compare, **Inputs Missing**), and for
each side on its own in Compare and in the second window.

1. Type a value and press Enter. Enter moves to the other threshold while it is
   empty.
2. Once both are filled, Enter builds the heatmap and returns focus to the
   image. Leaving a field also commits its value.

Changing thresholds recolours the cached map without rerunning inference. Equal
thresholds give a binary cutoff.

Under the two threshold fields, one slider holds both thresholds: drag either
handle, or click the track to move the nearer handle there. The handles cannot
cross, so the thresholds stay valid. While you drag, the fields and the anomaly
percentage follow, and a quick, coarser heatmap follows the handle; the sharp
heatmap renders when you let go. The track spans zero to the largest distance in
the mapping CSV. A threshold typed above that maximum is not applied: the field
keeps its previous value (or takes the maximum when it was empty), and a short
popup says so.
The handles move in steps that suit the track: whole numbers for distances in the
hundreds, hundredths for normalized distances of about 1 to 2, and never finer
than 0.001 (the fields' precision).
The slider adjusts thresholds; it does not start them. Until both thresholds are
entered (and the upper is at least the lower), it is greyed out and does nothing.
Type exact values in the fields as before (Enter applies them); the slider always
shows the fields' values. In Compare each side has its
own slider, set from its own mapping CSV, and **Same Thresholds for Both** uses
the left one for both. If the two WSIs' usual distances do not overlap (for
example raw distances in the hundreds against normalized ones), a note under the
switch recommends separate thresholds.

**Overlay Opacity** is a percentage from 0% to 100%. Type a number (without the %)
and press Enter or leave the field; the % appears once it is applied. Or drag the
slider under it, or click anywhere on its track: the field and the slider always
show the same value. Opacity changes show at once, while you drag, because the
heatmap is drawn as a layer over the image: changing opacity never renders the
heatmap again. In Compare it applies to both images.

A mouse wheel over a slider moves it: 5% of opacity per notch, or about 1% of the
threshold track for the handle nearer the pointer. Scrolling with a touchpad over
a slider scrolls the sidebar instead, so passing over it never changes a value.

When a heatmap appears where none was shown (the first one after you enter the
thresholds, or the first after fixing invalid thresholds), the card over the
image says **Updating Heatmap** until the heatmap is ready; then the card fades
out while the heatmap fades in, at the same time, like a newly loaded slide.
Invalid thresholds work the other way round: the warning card and its shade fade
in while the heatmap fades out. Other threshold changes recolour the shown
heatmap with a brief cross-fade (about a tenth of a second) instead of a jump.

The **eye** at the right end of an image's title row shows or hides its heatmap
layer immediately, without another render; it is crossed out while hidden. **H**
does the same for the selected image. Threshold changes refresh the cached heatmap in the background,
even while the overlay is hidden; a newly requested heatmap must finish
rendering before it can be shown.

Controls are available only when they can be used:

| Control | Needs |
| --- | --- |
| Threshold fields | The distance map |
| The overlay eye, **Overlay Opacity** | A heatmap |
| **Build Heatmap** | All three inputs and, once the distance map is ready, both thresholds (hover over it to see what is missing) |
| Zoom buttons (2.5x to 40x), wheel zoom and click-to-zoom | An image shown on that side (a WSI or base image is enough; no mask, CSV or thresholds needed) |
| **Fit** (**F**) | An image shown on the selected side that is not already at Fit (with **Link Zoom and Pan**, either side). At Fit it is marked as the current zoom and cannot be clicked: **Already fitted (F)** |

Keyboard shortcuts follow the same rules.

**Save Visualization PNG…** (Ctrl+S) and **Export** (**This View…** Ctrl+E,
**All Tabs as CSV…**) can always be chosen. When one cannot be done yet, a short
popup at the bottom of the window says why for about two seconds (for example
"Load a WSI in this tab first.", "Enter the lower and upper thresholds." or "Wait
for the heatmap to finish updating, then save."), and nothing else opens.

## Titles

A row above each image holds an optional title (up to 100 characters). Each image
has its own: typing in one title changes nothing in the other side's title or in
other tabs. In Compare, and on the right image in the second window, each side keeps
its own title. A new tab starts without one; a duplicated tab keeps its titles.
Enter or Esc returns to the image and keeps
the title. The row has its own space, so it never covers the slide.

A title longer than its row scrolls sideways: with the pointer over it, use the
mouse wheel, Shift+wheel or a sideways touchpad swipe. A cut-off edge fades
softly, and hovering shows the whole title. Typing or pasting past 100
characters shows a short message, **Titles can be up to 100 characters**, and
the extra characters are not added. While you type in the title, a short card
form on its right steps aside.

The title names images in **Results**, tab tooltips, saved PNGs, the settings CSV
(`title`) and shared views. An imported view keeps its saved titles. Editing a title
does not mark the view modified.

## View and zoom

Use the arrow beside the sidebar, or **Ctrl+B**, to slide the sidebar closed or
open. Its controls keep their sizes and values. The slide gains the released
space: Fit follows the viewport, while manual zoom and the image centre are
preserved where the image bounds allow. Each tab keeps its own drawer state.

The **View** section holds **Compare (C)**, then, in Compare only, a card with
Compare's own options (**Link Zoom and Pan**, **Show Difference**),
then **Zoom**: the magnification shown (such as **12.4x**) and
one row of buttons, **Fit**, **2.5x**, **5x**, **10x**, **20x** and **40x**.

- Zoom is shown as microscope magnification. 2.5x is the analysis image's own
  scale (the scale of the tissue mask and heatmap); 40x is about the detail a
  typical scan holds. The readout follows the wheel, Fit and the buttons, and the
  button of the magnification shown is marked.
- New images open fitted to the workspace. Fit follows window and tab size
  changes until you zoom; **Fit** (or **F**) restores it, gliding back over a
  fraction of a second rather than jumping. Zooming or dragging during that glide
  stops it where it is. While the image is at Fit, **Fit** is marked and cannot be
  clicked.
- To zoom to a place, click it in the image, then click a magnification: the
  image glides there, with that place centred where the image bounds allow.
  Without a selected place, the current view centre is kept. Dragging to pan does
  not select a place, and Fit clears the selection.
- Fit is as far out as the view goes: the mouse wheel stops there, and a
  magnification below it (on a small image) shows the image fitted instead.
- The buttons never keep the keyboard focus, so the letter shortcuts work right
  after clicking one.

## Compare

Turn on **Compare (C)** at any time, even in a new tab. A loaded WSI moves to
the left.

### Fill an empty side

Each empty side shows a card, centred in its pane, with four parts. Opening or
closing Manual Inputs slides the card so it stays centred, and both sides line up:

- **Slide Collection**: type a WSI name or ID. Every match is listed with its CSV
  and mask status; up to seven rows show at once in a floating list that scrolls for the
  rest and does not move the controls below. A line under the field gives the
  number of matches. Arrow Down moves into the list and Enter confirms a selected
  or unique match. Escape closes the list, clears the query and leaves the field.
  Clicking in the field (or pressing Tab into it) with nothing typed lists every
  slide by name, as the main search does; a click elsewhere or Esc closes the list.
  Its title (*Slides of …*) is shortened in the middle when the run's name is long;
  hover over it for the whole name.
  The search is disabled, with an explanation, until the collection is set up.
  **Ctrl+F** always goes to the top search, not to this field.
- **Run Folder for This Side**: the same grey box as the sidebar's, to open this side
  from **another run**, for example to compare two runs of one WSI. Click it or drop
  a run folder on it; the window's slide collection is not changed. The run's slides
  are read, then:
  - when the other side shows a WSI, **that WSI opens from the run on this side**,
    with the run's own CSV, heatmap mask, magnification and stride, thresholds
    (`custom_th`) and SSIM blur; no second search. A WSI that is not in the run is
    named in a notice, and the side stays empty;
  - in either case the search above then lists **this run's** slides (its title reads
    *Slides of …*), to pick another.

  On a smaller screen (a laptop, or a small window) the card is more compact, with
  the box as one row, so it fits with Manual Inputs open; on a large screen it has
  more space.

  Thresholds come from that run's config or stay empty, never from the other side's
  run, whose distances can be on another scale. Slides opened from a side's run are
  not updated by Reload Collection. To change the run of a side that shows an image,
  clear the side (× next to its name) and choose again.
- **Opened Before**: each run opened for a side (a control run, say) is kept until the
  app closes, the last five, newest first, in every tab and window. This section,
  shown once there is one, lists them like Open Tabs: click **Use a Run Opened
  Before** and choose one, and it is used at once, without reading the folder again.
  Long names are shortened in the middle; hover over a shortened one for its full
  name. Closing a tab does not remove them; dropping a run folder again reads it
  afresh. The main collection is never listed, and choosing its folder in the box
  above opens nothing: a notice says to search its slides above, or to use **Use the
  Same WSI**.
- **Open Tabs**: the **Use Slide from Tab** dropdown lists loaded Single-mode tabs
  (**No Open Tabs Available** when there are none). Choosing one copies its
  inputs and committed thresholds without reading the WSI again. Compare tabs are
  not listed, and repeated names get a tab number.
  **Use the Same WSI as Left** (or **as Right**) appears here while the other
  side has a slide; see below.
- **Manual Inputs**: load a base image, tissue mask and mapping CSV for that side.

A collection slide loads into that side only, without opening a tab. The other side
keeps its inputs, thresholds, navigation and overlay setting, and the tab's
opacity is kept. Cancelling, a failure or an input-validation rejection leaves both
sides as they were; **Retry WSI Loading** keeps the same side and CSV. A copied
slide is independent: changing either tab does not change the other.

### Working with two sides

- **Same WSI.** **Use the Same WSI as Left** shows the left WSI on the right
  with empty thresholds, to compare it at other thresholds; zoom and pan are
  linked. A cleared left side offers **Use the Same WSI as Right**: the right
  keeps its thresholds and heatmap, and the left shows the same WSI with empty
  thresholds. Loading the left WSI's own three files on the right works the same
  way: both sides share one WSI and its distance map is not built twice. Loading
  another file on either side afterwards (such as another mapping CSV) changes only
  that side: the other keeps its files, heatmap and thresholds.
- **Files.** Each image shows one button under its name, in the style of **Menu** and
  **Help**, saying where its files come from: **Run** and the run's name, or **Files**
  and **Manual inputs** (a file chosen by hand) or **Saved view**. A side missing an
  input reads **Inputs missing** in amber. Hover over it for a short summary; the
  tab's **Copy File Paths** gives the full paths. Click it for its menu, as wide as the chip (click the chip
  again, press Esc or click elsewhere to close it):
  - **Choose Run Folder…**: the WSI shown takes its files from another run, for
    example to compare two runs of one WSI side by side. The image is kept (not read
    again); the run's mapping CSV, heatmap mask, magnification and stride, thresholds
    (`custom_th`) and SSIM blur are loaded for it. A side that shows the same WSI as
    the other gets its own copy, so the other side does not change. A WSI that the
    run does not hold is named in a notice, and the side stays as it was. For
    example: clear the left side, **Use the Same WSI as Right**, then **Choose Run
    Folder…** on the left chip: the same slide, from another run, beside the right.
    Under it, while the side shows another run's files, **Main Collection** names the
    window's collection to switch back to, and the runs **opened before** follow;
    each is one click, without reading it again. Choosing the run that side already
    uses opens nothing: a notice says so.
  - **Replace Base Image / WSI…**, **Replace Tissue Mask…**, **Replace Mapping
    CSV…**: change one file of that side by hand.
- **Clearing.** The × beside an image's chip clears that side so another WSI can
  be loaded there. The other side stays loaded, including when both sides show
  the same WSI.
- **Thresholds.** The sidebar holds both images' thresholds under **LEFT** and
  **RIGHT**, appearing only when the pane has an image. With both empty, the
  entire Heatmap section is hidden. Shared settings are labelled LEFT & RIGHT. For
  another WSI, **Same Thresholds for Both** judges both slides by the left
  thresholds. Each side is evaluated separately: a side with valid thresholds
  renders while the other still waits, and the Results message names the side
  that needs thresholds.
- **Selected side.** Click an image to select it. The zoom buttons and **H** then
  apply to that image. Each image's eye, in its title row, shows or hides that
  image's overlay whichever side is selected; each side keeps its own overlay
  visibility, which shared views, Duplicate Tab and saved PNGs keep. Opacity is
  shared.
- **Navigation.** **Link Zoom and Pan** turns on by itself once both sides show
  the same WSI, judged by its name, also when the sides use other inputs (for
  example the `mapping` CSV against a `mapping_1.7_1.8_blur_1.0` one). It can be
  switched off, and stays off until you switch it on again. If the two base images
  are saved at different sizes, linking matches the same part of the slide. For
  different WSIs or an empty side, it is off and disabled, including when opening a
  shared view. Click a place in either image before
  clicking a magnification; linked images glide there together, on the same
  place of the slide. **Fit** (**F**) fits the active image, or both when
  they are linked, and skips an empty side. The L / U shortcuts act on the
  selected image's thresholds, and Enter in a threshold field returns focus to
  its image.
- **Show Difference.** With the same WSI on both sides (for example two runs of
  it, or one run at two threshold settings), switch on **Show Difference** (in
  Compare's card) to draw on the right image where the two heatmaps agree, in place
  of its heatmap. The left image keeps its heatmap as the reference: a short notice
  says so (*Difference on the right image. The left image is the reference.*), and a
  grey line under the switch keeps saying it (**Reference: left image (heatmap)**).
  Nothing is subtracted: for each spot of tissue, each run answers on its own (with
  its own thresholds) whether the spot is anomalous. Each side is judged with its own thresholds,
  and tissue counts as anomalous where its score is above 0.25, the same cutoff as
  the anomaly percentage:
  - **orange** (**Both**): anomalous on both sides;
  - **blue** (**Only in reference**): only the left run marks it;
  - **green** (**Only in this image**): only the right run marks it;
  - clear: anomalous on neither side; grey: blurred on either side (not compared).

  Only tissue in both runs' masks is compared. While the switch is on, four slim
  buttons under it, **All**, **Both**, **Only in reference** and **Only in this
  image**, each show their colour and their share of that tissue. One of the two
  "only" shares is often 0: when one run marks everything the other does and more
  (always so for one run at two thresholds). Click one to draw only that part;
  grey blur stays shown. The chosen button is marked as a loaded input button is.
  Switching off goes back to All. In a Dual tab the map shows in the second window,
  which has the same card. These shares count heatmap
  pixels, not CSV patches, so they are not the gap between the two anomaly
  percentages. Dragging a threshold handle updates a quick version of the map, and
  zoom, pan, Link Zoom and Pan, opacity and the eye work as for a heatmap.
  The switch is disabled for different WSIs and turns off when the right side
  shows another WSI; with Compare off it keeps its setting. If the two runs' tissue
  masks differ in size, Results says the map cannot be shown. Saved and copied
  pictures still show the heatmaps.
- **Keeping work.** The right image keeps its WSI and thresholds when Compare is
  turned off and on. Each WSI builds its own distance map; the same WSI reuses
  one, and identical settings share one render.
- **Tab.** The tab shows a teal split-view icon before its name (two monitors
  while the right image is in the second-monitor window) and is named
  `left vs right` for two WSIs. A long name is shortened in the middle of each
  WSI name (for example `11a639ce…160216 vs 6e3c923e…143918`). Space is reserved
  for the copy and close buttons so hovering and switching tabs keep the title
  layout stable. The tooltip lists the full left and right names.

### Compare across two monitors

With two monitors set to **Extend these displays** in Windows (Win+P, then
**Extend**), a small **Dual** badge appears at the end of the **Compare** row. A tab
is one of three kinds, shown by the icon before its name:

- **Single-image tab** (no icon): one image; the Dual badge is unusable.
- **Compare tab** (two panels): Compare is on, both images side by side.
- **Dual tab** (two monitors): Dual is on as well; the left image stays in the main
  window and the right image (its header, title and view) is in a second window
  that fills the other monitor.

Click a Compare tab's badge to make it a Dual tab; the badge turns teal, and
clicking it again brings that right image back. Dual is per tab: other tabs keep
both images side by side until their own badge is clicked. The second window opens
the first time a tab turns Dual on, never by itself, and closes when the last Dual
tab turns it off. On a computer with one monitor, or with monitors set to mirror
each other, the badge is not shown (its room is kept, so the sidebar does not
move); it appears and disappears as monitors are connected, disconnected or
switched.

The second window is built like the main one, so both images get the same space:
the same header (with **Menu** and **Help**), the Dual tabs where the tab bar would
be (each the same as its main tab, but without the copy and close buttons; clicking
one, or Ctrl+Tab there, picks it in both windows, and they keep the main window's
order), and a sidebar in the main sidebar's order: Slide Collection; View (Compare,
Compare's card with Link Zoom and Pan and Show Difference, and Zoom with Fit and 2.5x to 40x); Heatmap (the right image's
thresholds, Same Thresholds for Both, Overlay Opacity and Build Heatmap); and
Results. Each window's controls act on its own image: in the second window, the
eye, Zoom, Fit, **Magnification**, **Stride**, **Overlay Opacity** and **Build
Heatmap** act on the right image, and each window's **Results** shows only its own
image, in the same form (what to do next, then the results table)
(Compare is shown there but turned off only in the main window), and in the main
window Overlay Opacity and Build Heatmap act on the left one. Each Build Heatmap is
available once its own image is ready, so entering the left thresholds does not
enable the right one. Each window's **Results** shows its own image only, as
without Compare. When the right image returns beside the left one, both share the
main window's opacity again.

It is still one comparison: linking, thresholds, Results, PNGs and shared views
work as before, and clicking either image selects it.

- Turning Compare off for a tab turns its Dual off (the badge is unusable until
  Compare is on again, and Dual stays off then until the badge is clicked).
  Closing a Dual tab removes it from the second window.
- Closing the second window, or disconnecting the second monitor (or setting it to
  mirror the first), turns Dual off for every tab: each right image comes back
  beside its left one. Click a badge to open the window again.
- The two windows minimize and come back together: minimizing either one minimizes
  the other, and restoring either one restores the other as it was (maximized again
  if it was maximized).
- While open, the second window follows the current tab: the right image of a Dual
  tab. For a tab without Dual it stays open: the last Dual tab's image fades under a
  card naming the kind of tab selected in the main window (**Compare Tab Selected**:
  click Dual; **Single-Image Tab Selected**: turn on Compare, then Dual), its
  sidebar controls fade to disabled, and that tab stays selected in its strip.
  Going back to a Dual tab fades everything back.
- A duplicated tab, a newly opened tab and an opened shared view start with Dual
  off.
- The two sidebars close and open together (the arrow beside either, or
  **Ctrl+B**), so both images keep the same space.

## Results

The **Results** panel shows a small table: the **Anomaly %**
(to two decimals, for example 33.41%), **Anomaly score** (to four decimals, for
example 0.0511) and **Non-overlapping patches**, the non-overlapping patch count.
The WSI name is not repeated there: the tab name shows it. In Compare the table
has a column per image, headed by its title or **Left** and **Right**.

- Each label-0 patch gets a normalized score: 0 at or below the lower threshold,
  1 at or above the upper one, and in proportion between them.
- The anomaly percentage counts label-0 patches whose score is above the fixed
  cutoff of 0.25. It is a patch count, not a pixel area.
- The anomaly score is the mean score of all label-0 patches, from 0 to 1.
- Both use the same patches and thresholds, so they match the analysis pipeline's
  `pct_OOD` and `score_OOD` for the same thresholds.
- Non-overlapping patches are distinct CSV coordinates on a fixed
  224-pixel-spaced subgrid (every second row and column, starting at `1_1`). See
  the [Developer Guide](DEVELOPER_GUIDE.md#results) for the exact rules.

## Save and export

**Menu ▾ → Save Visualization PNG…** (Ctrl+S) and **Copy View** (Ctrl+Shift+C) make
the picture at screen size: its longest side is at most 2,560 pixels (in Compare,
1,280 for each image), so it is quick to make, save and paste, and as sharp as it is
seen on screen. Copy View puts it on the clipboard instead of a file, ready to paste
into a document or a chat; both work from the second window too.
**Save Full-Resolution PNG…** (Ctrl+Shift+S) saves the same picture with every image
at its analysis resolution, for when the detail matters; it is larger and slower.

The picture shows what the tab shows, with the current overlay opacity: at Fit, the
whole slide; zoomed in,
the part of the slide in view, enlarged about as on screen (heatmap squares stay
sharp). A zoomed region has the whole slide's proportions: the part in view is
widened in its shorter direction, around the same centre, so a wide window still
gives a PNG shaped like the slide and nothing in view is left out. In Compare each image saves the part its own view shows, also with the right
image in its second-monitor window, and the two get the same height (each keeps
its own slide's shape), so neither has white space below it. To save the whole slide while zoomed in, press
**F** (Fit) first.

- A zoomed region has the same caption band as the whole slide; its suggested
  name ends in `_zoom`, for example `slide_LT500_UT580_zoom.png`.

- A white band above each image has two lines, so the PNG explains itself
  wherever it is opened. The first is the WSI name in bold; with a
  [title](#titles), the title comes first and the WSI name follows in grey.
  The second, as large as the first, gives the results at that image's
  thresholds: `Anomaly score 0.0511 · Anomaly 33.41% · LT 500 · UT 580` (grey
  labels, bold values). With the overlay hidden, only the name is shown. The
  file name does not change with a title. The caption's size follows the
  image's shorter side, so a wide slide gets the same heading size as a square
  one; on a very narrow image the second line is cut short with "…".
- The suggested name records the same, for example `slide_LT500_UT580.png`. A
  comparison places the left image beside the right one, each under its own
  caption, and names each WSI followed by its own thresholds:
  `slideA_LT500_UT580_vs_slideB_LT510_UT590.png`, or
  `slide_LT500_UT580_vs_LT510_UT590.png` for the same WSI on both sides. Equal
  thresholds are named once (`slideA_vs_slideB_LT500_UT580.png`), the same rule
  shared views use. A WSI named by a UUID and a number is shortened to the
  UUID's first block and the number (`201e0e6b-0f9d-…-f3d8c140137f_173109`
  becomes `201e0e6b_173109`); its full name stays in the caption.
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
  its image's `title` (empty without one), `blur_percent` (with a run's SSIM blur), and its results at those settings
  (`anomaly_percent`, `anomaly_score`, `nonoverlapping_patches`). Shared views
  record the same results.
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

**Masks.** A view refers to its mask file on the share like any other input.
Views shared by older versions may instead have a `<view>.wsiview.assets.<id>`
folder beside them holding the mask itself; keep that folder next to its
`.wsiview` when you copy or share it. On opening, the app checks each such
mask's dimensions and pixels; a missing or changed mask offers **Locate…** or
**Cancel**.

**Export.** Choose **Menu ▾ → Export → This View…** (Ctrl+E). The tab needs all its
inputs, a built distance map and valid thresholds (in Compare, on both sides);
typed values are applied first, and a short popup says what is still missing.

- The suggested name is `SlideName_LT500_UT580.wsiview`. Comparisons with different settings use
  `SlideA_LT500_UT580_vs_SlideB_LT510_UT590.wsiview`; equal settings are named
  once, and UUID names are shortened, as for PNGs. Owner and export time
  remain inside the file. The dialog opens in the folder of
  your last view, and an existing file is never replaced (`_1`, `_2`, … are added).
- Each file is recorded by its network share and its place inside it, so a
  colleague who maps the same share as another drive letter (`Z:` instead of `Y:`)
  still opens it. Files on your own disk are exported with a warning, because others
  cannot open them.

**Open.** Double-click a `.wsiview` file, choose **Menu ▾ → Open Saved View…**
(Ctrl+O), or drag it onto the window. A summary shows who created it and when,
who edited it since and what each edit changed, and each image's WSI, thresholds
and result; **Open** reuses the current tab if it has
no loaded inputs, otherwise it opens a new tab. Other tabs stay as they are. If
all tabs are closed, one tab is created. If the app is already open, a
double-clicked file opens there.

- The images load and the heatmaps are rebuilt from the shared files, with
  progress; the settings stay locked until the view is ready. Then the zoom and
  position are restored (Fit adapts to your window).
- If a file cannot be found, the summary lists it: connect the network drive and
  **Retry**, or **Locate…** the file yourself (it must have the same WSI name).
- If a file changed since the view was shared, or a rebuilt result differs from
  the shared one (for example `shared 33.41%, now 31.02%`), a message says so.
- The tab shows a teal arrow into a tray before its name. Its tooltip says which
  file it came from, who created it and when, and the latest edit. An **M** to the right of the name
  means **Modified**: settings or inputs differ from the imported or last exported
  view. Returning all settings to that state removes the M. Zoom and pan alone
  are browsing and do not mark it modified.
- **↺ Reset**, at the right of the **Heatmap** heading, appears only in a tab opened
  from a shared view. It is usable once something has changed and fades back to
  disabled when it is not. It returns the thresholds, opacity, overlay, Compare
  options, zoom and position to the shared view as it was opened (or as you last
  exported it), and the M goes away. Replacing an input makes the tab an ordinary
  one, so Reset no longer appears; open the shared view again to get its inputs back.
- Exporting **This View…** successfully removes the M and records your current
  name in a new copy. **Created by and edited by:** the person who first exported
  a view stays its creator. Exporting an opened view again keeps the creator and
  adds an edit with your name, the date and time, and what changed: thresholds,
  input files (with their folder when only the folder differs), opacity, overlay,
  Compare and its options. Zoom and position are not edits. Exporting without
  changes adds no edit. Views exported before 1.5.1 count their exporter as the
  creator, and older versions of the app still open views with this history. CSV and PNG exports do not clear it. Changes made while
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

The app tells you things in two ways:

- **Short messages** appear for a few seconds at the bottom of the window and
  close by themselves, for example "Tab duplicated", "WSI name copied" or what
  is still missing before Save or Export can run. Nothing needs to be clicked.
- **Dialogs** open for warnings and errors that need your attention: a heading,
  a short explanation of what to do next, and any file path or files to check.
  Close them with **OK** (or the choice offered) before you carry on.

Errors are described in plain words (a moved or deleted file, a file open in another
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
| H | Show / hide the selected image's overlay |
| C | Turn Compare on / off |
| F | Fit the image to the workspace |
| Mouse wheel | Zoom (with or without Ctrl) |
| Touchpad two-finger scroll / drag | Pan without changing zoom |
| Ctrl+touchpad scroll | Zoom |
| Shift+wheel or Shift+touchpad scroll | Pan horizontally |
| Ctrl+F | Search the slide collection |
| Ctrl+T / Ctrl+W | New / close tab |
| Ctrl+Tab / Ctrl+Shift+Tab | Next / previous tab (in the second window: next / previous Dual tab, picked in both windows) |
| Ctrl+S | Save the visualization as PNG |
| Ctrl+Shift+S | Save the visualization as PNG at full analysis resolution |
| Ctrl+Shift+C | Copy the view (the picture Save would write) to paste elsewhere |
| Ctrl+E | Export this view as a `.wsiview` file |
| Ctrl+O | Open a shared view |
| Ctrl+Shift+N | New window, with its own slide collection |
| Ctrl+B | Show / hide the sidebar |
| F1 | Open Keyboard Help |

Buttons do not keep a focus ring after a mouse click or after a popup or dialog
closes. Keyboard focus (Tab and Shift+Tab) stays visible.
