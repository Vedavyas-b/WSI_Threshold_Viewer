# Build and Release

[Overview](../README.md) · [User Guide](USER_GUIDE.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Testing](TESTING.md)

## Current supplied-mask release

Stable **1.4.1** is prepared on `main`, promoted from the accepted
`v1.4.1-rc.2` candidate on `release/1.4.1`. The user confirmed installed RC.2
functionality and visual checks. Automatic-mask development remains on `dev`.
Build the stable release from tag `v1.4.1` on Windows:

```cmd
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_installer.ps1
```

The stable installer is named
`WSI_Anomaly_Heatmap_Visualizer_Setup_1.4.1.exe`. The script checks dependency
imports, frozen modules, OpenSlide files, version metadata and artifact hashes,
then writes a unique report under `build`. Source selection is session-only;
final supplied masks are required for both PNG and WSI sources.

Local analysis PNG/TXT files are excluded by the explicit packaging inputs.
Installer AppId and user settings location remain unchanged. Install the stable
build, confirm About shows **1.4.1**, and perform final installation/upgrade smoke
checks. Stable installer build/verification is still pending; candidate acceptance
does not verify a newly built stable binary. Nothing is published by these scripts.

## Packaging model

Windows releases use two stages:

```text
main source
  → PyInstaller self-contained application folder
  → Inno Setup
  → one Windows setup EXE to distribute
```

The application folder holds the EXE and its supporting libraries, so it starts
without single-file extraction on every launch. Inno Setup packages the whole
folder into one installer; recipients need neither Python nor the source files.
Sharing only the inner EXE without its folder does not give a portable app.

The application icon combines H&E-stained tissue, a translucent anomaly heatmap
and a two-handle threshold slider. Keep both icon assets in sync:

- `assets/app_icon.png`: the application windows, About dialog and README.
- `assets/app_icon.ico`: the Windows EXE and setup icon; installed shortcuts and
  the uninstaller inherit the EXE icon. It contains 16, 24, 32, 48, 64, 128 and
  256 px frames for different Windows display sizes.

Icon changes take effect in the distributed application after rebuilding both
the application and installer. Include the updated assets in the `main` commit
used for the release build.

## Windows prerequisites

Install these once on the build computer:

- The project virtual environment `.venv` (see the
  [Developer Guide](DEVELOPER_GUIDE.md#source-preview)) with PyInstaller.
- Git for Windows, available through `git --version`.
- Inno Setup 6, including `ISCC.exe`.
- Access to drive `Y:`, where installers are written.

Build on Windows. Linux source checks do not compile or validate the installer.

## Build

Double-click **build_windows.bat**, or run from the project root:

```powershell
.\packaging\build_installer.ps1
```

**build_windows.bat** builds from `main` whichever branch you are on:

1. It checks for uncommitted, staged or new files and stops without changing
   anything if it finds any. Gitignored files such as `tests/` and `build/` do
   not count.
2. From any other branch it switches to `main`, builds, and returns to the branch
   you started on. On `main` it builds directly. A detached checkout is refused.
3. If Git reports "dubious ownership" for the network folder, the message shows
   the one-time `git config --global --add safe.directory` command to run.

[build_installer.ps1](../packaging/build_installer.ps1) refuses a development
version (containing `-dev`) and an application version that differs from the
installer version.

| Output | Location |
| --- | --- |
| Distributable installer | `Y:\users\Vedavyas\__AiraTox_Tools\WSI_Threshold_Viewer\WSI_Anomaly_Heatmap_Visualizer_Setup_<version>.exe` |
| PyInstaller staging files | `build\` in the project folder (gitignored) |
| Default installed application | `%LOCALAPPDATA%\Programs\WSI_Anomaly_Heatmap_Visualizer` |

## Version and identity

The version appears in these files:

| File | Value |
| --- | --- |
| [app.py](../app.py) | `APP_VERSION`, shown in About and in the log header |
| [version_info.txt](../packaging/version_info.txt) | Windows EXE details (`FileVersion`, `ProductVersion` and the numeric `filevers` / `prodvers`) |
| [WSI_Anomaly_Heatmap_Visualizer.iss](../packaging/WSI_Anomaly_Heatmap_Visualizer.iss) | `AppVersion` and `AppNumericVersion`, set at each release |

Stable versions are numeric. Dev uses a `-dev.N` suffix that counts updates
toward the next release (`1.2.0-dev.1`, `1.2.0-dev.2`, …, then `1.2.0` on main).
Dev updates are tagged `v1.2.0-dev.N`, releases `v1.2.0`. Stable releases use
Semantic Versioning:

| Change | Example |
| --- | --- |
| Fixes or small refinements | `1.2.0` → `1.2.1` |
| Backward-compatible new functionality | `1.2.0` → `1.3.0` |
| Major or incompatible change | `1.x.x` → `2.0.0` |

Include version changes in the feature/fix/build commit itself, then annotate
that commit directly. Do not create a separate version-only chore commit.
Documentation-only changes normally need no version bump. Release candidates use
`X.Y.Z-rc.N`; the app, Inno AppVersion and EXE string versions must agree, while
numeric Windows fields use `X.Y.Z.0`. Final stable versions are synchronized only
after candidate acceptance. Push, merge and publication require authorization.

Publisher is **Vedavyas**. Keep the permanent installer AppId unchanged:

```text
{76BCF13A-8971-4D94-919E-2E2633E26C59}
```

It identifies upgrades to the existing application. The publisher text does not
digitally sign the installer; no signing certificate is configured.

## Release workflow

For the supplied-mask **1.4.1** release:

1. Commit tested changes on `release/1.4.1` and tag the synchronized candidate
   version. Build the candidate directly with `packaging/build_installer.ps1`.
2. Verify the new build report and install that candidate on Windows. Confirm
   both PNG and WSI choices, supplied masks, Compare, cancellation/Retry,
   imports/exports and file associations in the installed application.
3. After explicit approval, merge `release/1.4.1` into `main`, resolving any
   overlap while retaining the supplied-mask workflow. Do not merge `dev` into
   this release: automatic-mask work remains separate.
4. Set the stable version `1.4.1` in app.py, the Inno script and EXE version
   metadata as part of the release promotion commit. Annotate that exact commit
   with `v1.4.1` and build the final installer from it.
5. Verify final installer artifacts and repeat installation/upgrade smoke checks.
   The candidate EXE is not the final stable installer.
6. Push/publish only when explicitly authorized. Publish the stable setup EXE,
   its SHA-256 checksum and release notes. Keep released tags fixed.
7. Backport generally useful fixes to `dev` selectively. Do not automatically
   merge the supplied-mask release workflow back into the automatic-mask branch.

For future releases, choose the intended integration branch explicitly rather
than applying a blanket dev-to-main or main-to-dev merge.

For example, after stable 1.4.1 acceptance and authorization:

```powershell
git push origin main
git push origin v1.4.1
```

Pushes and publication are done by the repository owner. The build scripts do
not create tags or upload files. Keep published tags fixed; later changes belong
to a new version. Generated builds are excluded from Git; installers are
published as release assets.

## Installation and upgrades

Setup installs per user without administrator rights, creates a Start menu
shortcut, offers a desktop shortcut, registers the app in Windows Settings with
an uninstaller, and offers to launch the app when it finishes. It also registers
`.wsiview` shared views for the current user, with the app's icon, so a
double-click opens them in the app. The package targets x64-compatible Windows.

For an update, run the newer setup; uninstalling first is not needed. Close the
app first, or let setup close it. Uninstalling removes the program files,
shortcuts and the `.wsiview` registration, not your images, CSVs, saved PNGs,
shared views, the log folder or the saved name.

## Build files

- [build_windows.bat](../build_windows.bat): double-clickable entry point.
- [build_from_main.ps1](../packaging/build_from_main.ps1): checks the working tree, switches to main and back.
- [build_installer.ps1](../packaging/build_installer.ps1): version checks, PyInstaller and Inno Setup.
- [WSI_Anomaly_Heatmap_Visualizer.spec](../packaging/WSI_Anomaly_Heatmap_Visualizer.spec): the application folder and EXE details.
- [WSI_Anomaly_Heatmap_Visualizer.iss](../packaging/WSI_Anomaly_Heatmap_Visualizer.iss): installer identity, paths, shortcuts and the `.wsiview` file type.
- [version_info.txt](../packaging/version_info.txt): Windows version details for the EXE.


## Candidate artifact verification

The direct build script checks Inno Setup, output-folder access and PyInstaller
before the long build. After PyInstaller it verifies the bundle's required
collection/supplied-mask modules, rejects generation modules, checks native
OpenSlide DLLs and packaged licence files, and compares the EXE string version
with the candidate app version. A failing bundle stops before Inno compilation.
After setup compilation, it verifies the installer name/header and writes a
unique checksum report to `build/verification_<version>_<id>.json`. The console
prints its path. Reports never overwrite existing files.

These are file/manifest/resource checks, not proof that the program executes
correctly. After installation, check About, raster loading, WSI detail, Compare,
duplicate tabs, PNG/CSV/shared-view export and double-click association. Test
Cancel Loading during a real load and then Retry, including a Compare pane:
the current operation may finish first, no partial slide should be published,
other panes must remain intact, and the app should remain usable/closable.
Finally test uninstall/reinstall without losing user preferences. The candidate
uses the normal app installation identity/location, so it replaces that installed
copy; keep the previous installer available if you need to return to it. Do not
delete any source slides, masks or mappings during acceptance.

Record the artifact report and manual outcomes before approving final main/tag
promotion. A final stable installer requires synchronized stable version fields
and its own build; the RC installer is not renamed into a stable installer.
