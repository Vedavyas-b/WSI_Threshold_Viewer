# Getting Started

[Overview](../README.md) · [User Guide](USER_GUIDE.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Build and Release](BUILD_AND_RELEASE.md) · [Testing](TESTING.md)

Use this guide to open your first slide, create a heatmap, understand the results,
and save your work. After that, learn how to compare slides and use two monitors.

**First visit:** follow [Prepare your files](#1-prepare-your-files) through
[Save and reopen your work](#6-save-and-reopen-your-work), in order.

**Returning user:** jump to [manual loading](#7-load-files-manually),
[Compare](#8-compare-slides-or-thresholds), [Dual monitors](#9-use-two-monitors),
[tabs and shortcuts](#10-tabs-and-keyboard-shortcuts), or
[troubleshooting](#11-if-something-does-not-work).
The [User Guide](USER_GUIDE.md) explains the full behavior of each feature.

Screenshots use **synthetic demonstration images**, named **DEMO_A** and
**DEMO_B**. The shapes are not microscope tissue, and the scores are invented
for learning the controls. Orange numbers identify the controls described below
an image. Click any screenshot to see it at full size.

## What you will make

The app combines a slide image, a tissue mask, and model-produced distances into
a heatmap. Blue indicates lower scores, yellow intermediate scores, and red
higher scores at your chosen thresholds. Changing the thresholds changes the
colouring and the reported results.

<p align="center"><a href="images/getting-started/10_heatmap.png"><img src="images/getting-started/10_heatmap.png" alt="Completed demonstration heatmap in the application" width="960"></a></p>

The app visualizes existing model output; opening an image alone does not produce
model predictions. You need the matching mask and mapping CSV too.

## 1. Prepare your files

For each slide, obtain these three matching files from your analysis workflow:

| File              | What it provides                                    | Example           |
| ----------------- | --------------------------------------------------- | ----------------- |
| Base image or WSI | The image to inspect                                | `DEMO_A.png`      |
| Tissue mask       | White pixels mark tissue; black pixels are excluded | `DEMO_A_mask.png` |
| Mapping CSV       | A model distance for each tissue patch              | `DEMO_A.csv`      |

A **WSI** is a whole-slide microscope scan, such as `.svs` or `.ndpi`. A **base
image** is a smaller raster image at the analysis scale, such as PNG. A **patch**
is a small square of the slide analyzed by the model.

The files must belong to the same slide. The base image and mask must have matching
dimensions; the mask must contain only black and white pixels. The mapping must
use the app's fixed analysis settings: patch size **224**, stride **112**,
analysis magnification **40×**, and mask magnification **2.5×**.
See [Fixed values](USER_GUIDE.md#fixed-values).

The screenshots use two demonstration slides arranged like this:

```text
Synthetic_Demo/slides/
├── images/     DEMO_A.png       DEMO_B.png
├── masks/      DEMO_A_mask.png  DEMO_B_mask.png
└── mapping/    DEMO_A.csv       DEMO_B.csv
```

Use your own matching files for your actual work. The example thresholds in this
guide are for the demonstration data, not defaults for other slides or models.

## 2. Install and open the app

1. Run `WSI_Anomaly_Heatmap_Visualizer_Setup_<version>.exe` and follow the installer.
2. Open **WSI Anomaly Heatmap Visualizer** from Windows Search or its shortcut.

The installer includes the required dependencies.

<p align="center"><a href="images/getting-started/01_start.png"><img src="images/getting-started/01_start.png" alt="Initial empty workspace and slide collection controls" width="960"></a></p>

1. **New WSI Tab** creates another workspace. Each tab holds one slide, or two in Compare.
2. **Slide Collection** is where you tell the app to find images, masks, and CSVs.

**What you should see:** an empty **New WSI** tab, a large image area, and a
sidebar on the right. Search becomes available after you set up the collection.

## 3. Set up a searchable collection

A collection lets you find slides by name instead of choosing three files every
time. Its folders are shared by the tabs in this window. Set it up when you open
a new session. If you only want to load one set of files, use
[Manual Inputs](#7-load-files-manually).

### Choose the images

Click **Select Slide Sources → PNG / Base Images Folder**, then select the
`images` folder from the example above.

<p align="center"><a href="images/getting-started/02_sources.png"><img src="images/getting-started/02_sources.png" alt="Slide source menu opened below its button" width="480"></a></p>

1. **Select Slide Sources** opens these choices.

For original WSIs, select **WSI Path List (.txt)** instead, or in addition to an
image folder. That text file contains one `.svs` or `.ndpi` path per line.

### Choose the masks and mappings

1. Click **Select Mask Folder** and select `masks`.
2. Click **Select Mapping Folder** and select `mapping`.
3. Click **Load Collection**. A loading card appears over the three selection
   buttons and names the input currently being read. Wait for it to finish.
4. Read the status beneath the buttons and the brief completion notice.

<p align="center"><a href="images/getting-started/05_collection_ready.png"><img src="images/getting-started/05_collection_ready.png" alt="A complete collection with both demonstration views ready" width="480"></a></p>

1. **Select Mapping Folder** supplies the model-output CSVs.
2. **Collection status** tells you how many views are ready.

**What you should see:** both demonstration views are ready to open, and the
search field at the top is enabled. If **View Issues** appears, inspect the
missing or ambiguous matches before opening the affected slide.

After changing folders in an already configured collection, click **Reload
Collection** to apply the changes. The existing collection remains available
while only the changed inputs are indexed. If loading fails, it remains active;
hover over the marked input for the error. Details:
[Open a slide from the collection](USER_GUIDE.md#open-a-slide-from-the-collection).

## 4. Find and open a slide

Click the search field at the top, or press **Ctrl+F**. Type `DEMO` and select
**DEMO_A** from the suggestions.

<p align="center"><a href="images/getting-started/06_search.png"><img src="images/getting-started/06_search.png" alt="Search field with matching demonstration slides" width="640"></a></p>

1. **Search** accepts all or part of the slide name.

The app loads the image and mask and reconstructs the **distance map** from the
CSV. Wait for loading to finish.

<p align="center"><a href="images/getting-started/07_loaded.png"><img src="images/getting-started/07_loaded.png" alt="Loaded DEMO_A awaiting its first threshold values" width="960"></a></p>

**What you should see:** the tab is named **DEMO_A**, and a **No Thresholds
Entered** notice explains what to do next. This is an expected step, not a failed
load. You do not need to click Build Heatmap after a successful collection load.

## 5. Create and inspect the heatmap

### Enter the thresholds

In the **Heatmap** section, enter **500** in **Lower Threshold** and **580** in
**Upper Threshold**, pressing **Enter** after each value.

<p align="center"><a href="images/getting-started/08_empty_thresholds.png"><img src="images/getting-started/08_empty_thresholds.png" alt="Lower and upper threshold fields before values are entered" width="480"></a></p>

1. **Lower Threshold (LT):** the lower end of the score-to-colour range.
2. **Upper Threshold (UT):** the upper end. UT must be at least LT.

Below LT, scores are at the low end of the heatmap. Above UT, they are at the high
end. Scores between the thresholds form a gradient. When the thresholds are
equal, the scoring becomes a single cutoff.

**What you should see:** the notice disappears, the heatmap appears, and the
Results panel shows values. The grey placeholder examples are not entered values;
you must enter and commit both thresholds.

<p align="center"><a href="images/getting-started/09_thresholds.png"><img src="images/getting-started/09_thresholds.png" alt="Entered thresholds and their two-handle range slider" width="480"></a></p>

1. **Threshold slider:** move either handle to adjust its threshold. The heatmap
   and results follow the change.

### Read the results

Scroll down to **Results** below the heatmap controls.

<p align="center"><a href="images/getting-started/11_results.png"><img src="images/getting-started/11_results.png" alt="Results for the demonstration heatmap" width="480"></a></p>

1. **Results** update with the threshold settings.

| Result                  | How to read it                                                                     |
| ----------------------- | ---------------------------------------------------------------------------------- |
| Anomaly %               | The percentage of counted tissue patches classified as anomalous at these settings |
| Anomaly score           | The average anomaly score, from 0 to 1                                             |
| Non-overlapping patches | The count of non-overlapping patches used in the analysis                          |

For calculation details, see [Results](USER_GUIDE.md#results).

### Inspect the image

| Action                       | How                                            |
| ---------------------------- | ---------------------------------------------- |
| Zoom in or out               | Mouse wheel, or enter a percentage in **Zoom** |
| Move around                  | Drag the image to pan                          |
| Show the whole slide         | **Fit**, or **F** with the image focused       |
| Show or hide heatmap colours | **Show Overlay**, or **H**                     |
| Change overlay strength      | **Overlay Opacity**, initially 60%             |
| Give the image more room     | Close the sidebar with its arrow or **Ctrl+B** |

You can zoom and pan as soon as the image shows, even before the mask, the CSV
or the thresholds are in. A card over the image, such as **No Thresholds
Entered**, fades out while you are zoomed in and shows in short at the right of
the title row instead; press **Fit (F)** to see it in full again. Zoom percentage refers to
the base image's pixel scale, not microscope magnification. Opacity changes how
strongly the colours cover the image; it does not change the anomaly results.

<details>
<summary>See opacity, the base image, zoom, and the hidden sidebar</summary>

<p align="center"><a href="images/getting-started/12_opacity.png"><img src="images/getting-started/12_opacity.png" alt="Overlay opacity field and slider" width="480"></a></p>

1. **Overlay Opacity** controls the strength of the overlay.

<p align="center"><a href="images/getting-started/13_overlay_off.png"><img src="images/getting-started/13_overlay_off.png" alt="The synthetic base image with overlay hidden" width="960"></a></p>

With **Show Overlay** off, inspect the original image. Toggle it on again to
restore the heatmap.

<p align="center"><a href="images/getting-started/14_zoom.png"><img src="images/getting-started/14_zoom.png" alt="A zoomed region of the demonstration slide" width="960"></a></p>

Use **Fit** to return from this enlarged view to the whole slide.

<p align="center"><a href="images/getting-started/15_sidebar_hidden.png"><img src="images/getting-started/15_sidebar_hidden.png" alt="The heatmap with the sidebar hidden" width="960"></a></p>

The sidebar arrow or **Ctrl+B** restores the controls.

</details>

Details: [Thresholds and the heatmap](USER_GUIDE.md#thresholds-and-the-heatmap)
and [View and zoom](USER_GUIDE.md#view-and-zoom).

## 6. Save and reopen your work

Choose the output according to what you need:

| I want to…                           | Command                                    | Output                                               |
| ------------------------------------ | ------------------------------------------ | ---------------------------------------------------- |
| Put the current image in a report    | **Menu → Save Visualization PNG** (Ctrl+S) | A PNG with slide name, thresholds, and results       |
| Reopen or share the interactive view | **Menu → Export → This View** (Ctrl+E)     | A `.wsiview` file referring to the original inputs   |
| Compare results in a spreadsheet     | **Menu → Export → All Tabs as CSV**        | A table of the tabs' slides, thresholds, and results |

<p align="center"><a href="images/getting-started/16_save_menu.png"><img src="images/getting-started/16_save_menu.png" alt="The main menu and Save Visualization PNG command" width="640"></a></p>

For a picture, choose **Save Visualization PNG**, then a destination and filename.
The saved picture follows the view: zoom in before saving if you want that region.

<p align="center"><a href="images/getting-started/18_export_menu.png"><img src="images/getting-started/18_export_menu.png" alt="Menu with Export submenu showing This View and All Tabs as CSV" width="760"></a></p>

For a reopenable view, choose **This View**. On your first export, the app asks
for your name so it can record who created the view or results.

**A shared view needs its original files.** Saving a `.wsiview` does not bundle
the base image, supplied mask, and mapping CSV. A colleague must have access to
those files, usually on a shared drive. A PNG is a picture, not an editable view.

To reopen, use **Menu → Open Saved View** (**Ctrl+O**), select the `.wsiview`,
review the summary, and choose **Open**.

<p align="center"><a href="images/getting-started/19_reopened.png"><img src="images/getting-started/19_reopened.png" alt="A saved demonstration view reopened in a tab" width="960"></a></p>

**What you should see:** the saved slide and threshold settings return in an
imported-view tab. If a file cannot be found, connect the relevant drive or use
**Locate** to select the matching file.

<details>
<summary>Restore an imported view after trying other settings</summary>

<p align="center"><a href="images/getting-started/20_reset.png"><img src="images/getting-started/20_reset.png" alt="Reset control after editing an imported view" width="480"></a></p>

1. **Reset** restores the view settings as they were when you opened the file.

Export again if you want to keep your edits. Reset is available for imported
views; it is not a general undo button for every tab.

</details>

You have now completed a first session. The remaining sections cover alternative
loading methods and reference tasks.

Details: [Save and export](USER_GUIDE.md#save-and-export) and
[Share a view](USER_GUIDE.md#share-a-view).

## 7. Load files manually

Use this route when you have a single set of matching files and do not want to
configure a collection. Open a new tab, then expand **Current Slide Inputs →
Manual Inputs** in the sidebar.

<p align="center"><a href="images/getting-started/21_manual_inputs.png"><img src="images/getting-started/21_manual_inputs.png" alt="Expanded Manual Inputs with three file-loading buttons" width="480"></a></p>

1. **Load Base Image / WSI:** choose `DEMO_A.png`.
2. **Load Tissue Mask:** choose `DEMO_A_mask.png`.
3. **Load Mapping CSV:** choose `DEMO_A.csv`.

Use the corresponding matching files for your own slide. Wait for each image to
load. The input buttons show when a file is loaded; hover to inspect its path.

<p align="center"><a href="images/getting-started/22_manual_ready.png"><img src="images/getting-started/22_manual_ready.png" alt="Manual Inputs after all matching files are loaded" width="480"></a></p>

Click **Build Heatmap**, then enter both thresholds. For the demo, use **500** and
**580**. Continue with [inspecting the heatmap](#5-create-and-inspect-the-heatmap).

**What you should see:** the same heatmap and results as the collection workflow.
Manual loading requires the explicit build step.

## 8. Compare slides or thresholds

### Compare the same slide at different thresholds

Open a slide and create its heatmap first. Turn on **Compare (C)** in the sidebar.

<p align="center"><a href="images/getting-started/25_compare_start.png"><img src="images/getting-started/25_compare_start.png" alt="Compare enabled with a loaded left slide and an empty right side" width="960"></a></p>

The left slide stays open. The right side offers several ways to choose a slide:
search the collection, select an open slide, use the same WSI as the left side,
or expand Manual Inputs.

<p align="center"><a href="images/getting-started/26_compare_choices.png"><img src="images/getting-started/26_compare_choices.png" alt="Right-side slide selection choices" width="580"></a></p>

Choose **Use the Same WSI as Left**. Keep the left demonstration thresholds at
**500 / 580** and enter **560 / 640** for the right side. Leave **Same Thresholds
for Both** off when comparing settings.

<p align="center"><a href="images/getting-started/27_compare_same.png"><img src="images/getting-started/27_compare_same.png" alt="The same demonstration slide with different thresholds on the two sides" width="960"></a></p>

**What you should see:** the same image with different heatmaps. **Link Zoom and
Pan** keeps both sides on the same region; it is available when both sides show
the same WSI.

### Compare different slides

Choose a different slide for the right side, such as **DEMO_B**, and enter its
thresholds. If a slide is already on the right, clear that side first to return
to its slide picker.

<p align="center"><a href="images/getting-started/29_compare_other.png"><img src="images/getting-started/29_compare_other.png" alt="DEMO_A and DEMO_B shown side by side" width="960"></a></p>

Different slides have independent navigation. Enable **Same Thresholds for Both**
only when you want both sides to use the left values and their distance scales
are comparable. Each side still has its own results.

Details: [Compare](USER_GUIDE.md#compare).

## 9. Use two monitors

Set Windows to **Extend these displays** (**Win+P → Extend**). In a Compare tab,
click **Dual** to move the right slide to the second monitor.

These screenshots show the actual app windows using a simulated second display;
the capture script places both windows on one desktop.

<p align="center"><a href="images/getting-started/31_dual_main.png"><img src="images/getting-started/31_dual_main.png" alt="Main Dual window showing the left slide" width="960"></a></p>

**Main window:** keeps the left slide. The tab has a two-monitor icon and Dual is on.

<p align="center"><a href="images/getting-started/32_dual_second.png"><img src="images/getting-started/32_dual_second.png" alt="Companion Dual window showing the right slide and its controls" width="960"></a></p>

**Second window:** shows the right slide, with its own controls and opacity.
Click Dual again to bring it back beside the left slide.

Dual is per tab. You can keep single-image, Compare, and Dual tabs in one window.
Selecting a Dual tab in either window selects it in both.

<details>
<summary>See multiple Dual tabs and what happens when you select a different kind of tab</summary>

<p align="center"><a href="images/getting-started/33_dual_tabs.png"><img src="images/getting-started/33_dual_tabs.png" alt="Two Dual tabs in the companion window" width="960"></a></p>

The second window lists the Dual tabs in the same order as the main window.

<p align="center"><a href="images/getting-started/34_dual_compare_inactive.png"><img src="images/getting-started/34_dual_compare_inactive.png" alt="Companion window when a non-Dual Compare tab is selected" width="960"></a></p>

For a non-Dual Compare tab, the second window fades its previous view and asks
you to enable Dual in the main window.

<p align="center"><a href="images/getting-started/35_dual_single_inactive.png"><img src="images/getting-started/35_dual_single_inactive.png" alt="Companion window when a single-image tab is selected" width="960"></a></p>

For a single-image tab, turn on Compare and then Dual, or return to a Dual tab.
The faded view does not mean that its slide has been lost.

</details>

Closing the second window returns the right slides to their Compare tabs.
Details: [Compare across two monitors](USER_GUIDE.md#compare-across-two-monitors).

## 10. Tabs and keyboard shortcuts

Right-click a tab to copy its WSI name or input file paths, duplicate it, or close
it. **Duplicate Tab** makes an independent copy for trying other settings.

<p align="center"><a href="images/getting-started/36_tab_menu.png"><img src="images/getting-started/36_tab_menu.png" alt="Tab context menu with copy, duplicate, and close actions" width="480"></a></p>

Use **Menu → New Window** for a separate window with its own slide collection.
Closing every tab leaves the window open with options to start a new tab or open
a saved view.

| Shortcut        | Action                 |
| --------------- | ---------------------- |
| Ctrl+T / Ctrl+W | New tab / close tab    |
| Ctrl+Tab        | Next tab               |
| Ctrl+Shift+N    | New window             |
| Ctrl+F          | Search the collection  |
| H               | Show or hide overlay   |
| C               | Toggle Compare         |
| F               | Fit the slide          |
| Ctrl+B          | Show or hide sidebar   |
| Ctrl+S          | Save visualization PNG |
| Ctrl+E          | Export this view       |
| Ctrl+O          | Open saved view        |
| F1              | Keyboard Help          |

Click the image before using the letter shortcuts so you are not typing in a
field. For the built-in reference, open **Help → Keyboard Help**. **Help → About**
shows the version and an **Open Log Folder** action.

Details: [Tabs](USER_GUIDE.md#tabs) and
[Keyboard and mouse](USER_GUIDE.md#keyboard-and-mouse).

## 11. If something does not work

| What you see                                 | What to check or do                                                                  |
| -------------------------------------------- | ------------------------------------------------------------------------------------ |
| Search is disabled                           | Select slide sources, a mask folder, and a mapping folder; click Load Collection      |
| A slide appears under View Issues            | Check for missing files or multiple matches; inspect View Issues for the slide name  |
| Folder contents changed but search looks old | Click Reload Collection                                                              |
| No Thresholds Entered                        | Enter and commit both LT and UT; placeholders are not values                         |
| Files loaded manually, but no heatmap        | Load all three matching files, click Build Heatmap, and enter both thresholds        |
| Invalid threshold order                      | Make UT at least LT                                                                  |
| A typed threshold changes back               | It exceeded the slide maximum; read the correction message and use an in-range value |
| Zoom does nothing                            | Load an image on that side first; any shown image can be zoomed                      |
| Link Zoom and Pan is unavailable             | Both sides must show the same WSI                                                    |
| Dual is missing                              | Use two monitors in Windows Extend mode, rather than mirrored displays               |
| A saved view cannot find files               | Connect the drive, then Retry; or Locate the matching input files                    |
| A second window is faded                     | Select a Dual tab, or enable Compare and Dual for the selected tab                   |

<details>
<summary>See an out-of-range threshold correction</summary>

<p align="center"><a href="images/getting-started/40_threshold_correction.png"><img src="images/getting-started/40_threshold_correction.png" alt="A message after entering a threshold above the slide maximum" width="960"></a></p>

The previous valid threshold is kept. This screenshot deliberately enters
`9999` for the demo, whose scores are much smaller.

</details>

<details>
<summary>See a missing-mask collection issue</summary>

<p align="center"><a href="images/getting-started/41_collection_issue.png"><img src="images/getting-started/41_collection_issue.png" alt="Incomplete collection with View Issues available" width="480"></a></p>

1. **View Issues** explains which slide inputs are missing or ambiguous.

<p align="center"><a href="images/getting-started/42_issue_details.png"><img src="images/getting-started/42_issue_details.png" alt="Issue details identifying the missing demonstration tissue mask" width="760"></a></p>

This separate example intentionally omits the mask. Add the matching mask and
click **Reload Collection**. The complete demo collection is unchanged.

</details>

For other failures, open **Help → About → Open Log Folder** and inspect the app
log. See [Messages](USER_GUIDE.md#messages) and [Log file](USER_GUIDE.md#log-file).

For more detail on any feature, see the [User Guide](USER_GUIDE.md).
