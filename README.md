<p align="center">
  <img src="assets/app_icon.png" width="96" alt="H&amp;E tissue with an anomaly heatmap and a two-handle threshold slider">
</p>

<h1 align="center">WSI Anomaly Heatmap Visualizer</h1>

<p align="center">Explore anomaly heatmaps of whole-slide images, tune their thresholds and compare slides side by side.</p>
<p align="center"><strong>Windows desktop</strong> · Python · PySide6 · NumPy · OpenCV</p>

WSI Anomaly Heatmap Visualizer rebuilds a slide's anomaly heatmap from its base
image, tissue mask and mapping CSV, and recolours it live as you adjust the
thresholds. Installed users do not need Python or source code.

## What you can do

| Feature | Purpose |
| --- | --- |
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
3. For the source WSI workflow, select a WSI path-list TXT and mapping folder,
   then search for a slide. Alternatively, expand Manual Inputs to load a base
   image, tissue mask and matching mapping CSV.
4. Enter the lower and upper thresholds, then save the PNG or export the settings
   you need.

See the [User Guide](docs/USER_GUIDE.md) for loading, thresholds, Compare,
saving, the log file and keyboard shortcuts.

## Run from source

After the one-time [preview setup](docs/DEVELOPER_GUIDE.md#source-preview),
double-click **Start_Viewer.bat** in the project folder on Windows.

The optional direct-WSI preview needs
`.venv\Scripts\python.exe -m pip install -r requirements-wsi.txt` as well.
It accepts SVS/NDPI and a matching CSV; masks are generated automatically when
no explicit mask is supplied. Install `requirements-masks.txt` for generation.
Sharp detail viewing adds
background detail tiles beneath a separate anomaly overlay as you zoom.
Generated-mask views export their exact masks in a companion assets folder;
share it together with the `.wsiview`. PNG exports retain analysis resolution.
See the input requirements in the [User Guide](docs/USER_GUIDE.md).

The same launcher works on both branches: dev enables preview tools, main uses
stable behavior. To produce an installer, follow the
[Build and Release Guide](docs/BUILD_AND_RELEASE.md).

## Documentation

| Guide | What it covers |
| --- | --- |
| [User Guide](docs/USER_GUIDE.md) | Tabs, inputs, thresholds, zoom, Compare, results, saving, sharing views, messages, log file and shortcuts |
| [Developer Guide](docs/DEVELOPER_GUIDE.md) | Setup, preview behavior, architecture, the view file format, calculations and logging |
| [Build and Release](docs/BUILD_AND_RELEASE.md) | Windows packaging, versions, Git tags, installation and upgrades |
| [Testing and Validation](docs/TESTING.md) | Automated tests, review checks, installer checks and known limits |

## Development

Experiment on **dev**, merge approved changes into **main**, and build stable
installers from main. The application and installer share one version.
Generated builds are excluded from Git; installers are published as release
assets.

Input images and CSVs are only read. Saved PNGs and settings CSVs are written to
the locations you choose, and the log stays in your user profile.

The source preview also supports a session-only **Slide Library**: select a TXT
of WSI paths and a mapping CSV folder in the right sidebar, then search by slide
name with **Ctrl+F**. Missing CSV coverage is shown before opening. Selecting a
valid slide loads WSI/mask/CSV into an empty or new tab; library choices clear
when the app closes.
