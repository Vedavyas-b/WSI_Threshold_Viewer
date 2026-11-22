<p align="center">
  <img src="assets/app_icon.png" width="96" alt="H&amp;E tissue with an anomaly heatmap and a two-handle threshold slider">
</p>

<h1 align="center">WSI Anomaly Heatmap Visualizer</h1>

<p align="center">Explore anomaly heatmaps of whole-slide images, tune their thresholds and compare slides side by side.</p>
<p align="center"><strong>Windows desktop</strong> · Python · PySide6 · NumPy · OpenCV</p>

WSI Anomaly Heatmap Visualizer rebuilds a slide's anomaly heatmap from its
mapping CSV over the slide and its tissue mask, and recolours it live as you
adjust the thresholds. Search a base-image folder or WSI path list with matching
supplied masks and CSVs, or load individual inputs manually. Every slide uses
the tissue mask you supply. Installed users do not need Python or source code.

## What you can do

| Feature | Purpose |
| --- | --- |
| **Slide Collection** | Search a base-image folder or SVS/NDPI path list with supplied-mask and mapping folders. |
| **Heatmap** | Build the distance map once, then set the lower and upper thresholds and overlay opacity and see the result at once. |
| **Compare** | View two WSIs, or one WSI at two settings, side by side with linked zoom and pan. |
| **Results** | Read the anomaly percentage and the non-overlapping patch count for each image. |
| **Save and export** | Save captioned PNGs and export the settings and results of every heatmap as a CSV. |
| **Share a view** | Save a tab as a `.wsiview` file; a colleague double-clicks it to open the same view, whatever their drive letter. |

Work in several tabs at once, zoom to any place, and use keyboard shortcuts for
the thresholds, overlay and opacity. Loading, building and rendering run in the
background; slide preparation shows progress on the workspace.

## Get started

1. Install the Windows setup EXE shared with you, or a published installer from
   [GitHub Releases](https://github.com/Vedavyas-b/WSI_Threshold_Viewer/releases).
2. Open **WSI Anomaly Heatmap Visualizer** from Windows Search or its shortcut.
3. In **Slide Collection**, select a base-image folder or WSI TXT, a mask folder
   and a mapping folder, then search with **Ctrl+F**. Alternatively,
   expand **Manual Inputs** to load a base image, tissue mask and matching
   mapping CSV.
4. Enter the lower and upper thresholds, then save the PNG or export the settings
   you need.

See the [User Guide](docs/USER_GUIDE.md) for loading, thresholds, Compare,
saving, the log file and keyboard shortcuts.

## Run from source

After the one-time [preview setup](docs/DEVELOPER_GUIDE.md#source-preview),
double-click **Start_Viewer.bat** in the project folder on Windows.

`requirements.txt` includes OpenSlide for SVS/NDPI viewing. Zooming in loads
sharp WSI detail beneath a separate anomaly overlay. Views shared by older
versions with a mask assets folder still open; keep that folder beside its
`.wsiview`. PNG exports keep the analysis resolution. See
the input requirements in the [User Guide](docs/USER_GUIDE.md).

The launcher enables source preview tools (including Refresh Preview) on release
branches too, using a separate window from the installed application. The version
label remains the declared candidate version until the next version bump. To produce an installer, follow the
[Build and Release Guide](docs/BUILD_AND_RELEASE.md).

## Documentation

| Guide | What it covers |
| --- | --- |
| [Getting Started](docs/GETTING_STARTED.md) | A step-by-step first session with screenshots: install, set up a collection, open a slide, thresholds, Compare, two monitors, saving and sharing |
| [User Guide](docs/USER_GUIDE.md) | Tabs, slide collections, supplied masks, inputs, thresholds, zoom, Compare, results, saving, sharing views, messages, log file and shortcuts |
| [Developer Guide](docs/DEVELOPER_GUIDE.md) | Setup, preview behavior, architecture, the view file format, calculations and logging |
| [Build and Release](docs/BUILD_AND_RELEASE.md) | Windows packaging, versions, Git tags, installation and upgrades |
| [Testing and Validation](docs/TESTING.md) | Automated tests, review checks, installer checks and known limits |

## Development

Experiment on **dev**, merge approved changes into **main**, and build stable
installers from main. The application and installer share one version.
Generated builds are excluded from Git; installers are published as release
assets.

Input slides, images and CSVs are only read. Saved PNGs, settings CSVs, views
and their mask assets are written to the locations you choose, and the log stays
in your user profile.
