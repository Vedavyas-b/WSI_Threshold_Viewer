# Build and Release

[Overview](../README.md) · [User Guide](USER_GUIDE.md) · [Developer Guide](DEVELOPER_GUIDE.md) · [Testing](TESTING.md)

## Current supplied-mask release candidate

The candidate is prepared on `release/1.4.1`, version `1.4.1-rc.1`. Build this
branch directly; **build_windows.bat switches to main and would build the older
release**. From the project folder on Windows, use:

```cmd
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_installer.ps1
```

Use the clean tracked source of the candidate tag. The explicitly listed spec
inputs exclude local analysis PNG/TXT files. The script checks dependencies and
versions before PyInstaller and Inno Setup. Existing installer AppId and user
settings location remain unchanged. The RC uses the normal install location;
check About after installation to confirm the version.

Source tests and dependency preflight have passed. Actual installer build,
installed-app startup, native WSI reading and cancellation/retry remain candidate
acceptance checks. Do not promote the candidate to final/main until they pass.
No installer has been built by the Linux agent.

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

1. Implement and verify changes on dev.
2. Merge dev into main (`git merge --no-ff dev`).
3. On main, set the stable version in all three files above and commit it as
   `release: version X.Y.Z`. Development-only features switch off by themselves
   once the version has no `-dev`.
4. Create the annotated tag on that commit:
   `git tag -a vX.Y.Z -m "WSI Anomaly Heatmap Visualizer X.Y.Z"`.
5. Build the installer and complete the
   [Windows checks](TESTING.md#windows-installation-and-upgrade).
6. Merge main back into dev and advance dev to the next development version
   (for example `1.2.1-dev.1`).
7. Push the branches and tags, then publish a GitHub Release for the tag with
   the setup EXE, its SHA-256 checksum and release notes.

For example, after releasing 1.2.0:

```powershell
git push origin main dev
git push origin v1.2.0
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
