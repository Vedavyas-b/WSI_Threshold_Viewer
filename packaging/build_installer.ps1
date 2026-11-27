$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$spec = Join-Path $PSScriptRoot 'WSI_Anomaly_Heatmap_Visualizer.spec'
$installerScript = Join-Path $PSScriptRoot 'WSI_Anomaly_Heatmap_Visualizer.iss'
$workPath = Join-Path $projectRoot 'build\pyinstaller'
$distPath = Join-Path $projectRoot 'build\dist'

$appSource = Get-Content -LiteralPath (Join-Path $projectRoot 'app.py') -Raw
$installerSource = Get-Content -LiteralPath $installerScript -Raw
$appVersionMatch = [regex]::Match($appSource, "APP_VERSION\s*=\s*'([^']+)'")
$installerVersionMatch = [regex]::Match($installerSource, '#define AppVersion "([^"]+)"')

if (-not $appVersionMatch.Success -or -not $installerVersionMatch.Success) {
    throw 'Could not read the application and installer versions.'
}

$appVersion = $appVersionMatch.Groups[1].Value
$installerVersion = $installerVersionMatch.Groups[1].Value
if ($appVersion.Contains('-dev')) {
    throw "Refusing to package development version $appVersion. Build installers from stable main or a release tag."
}
if ($appVersion -ne $installerVersion) {
    throw "Application version $appVersion does not match installer version $installerVersion."
}

if (-not (Test-Path -LiteralPath $python)) {
    throw "Project Python environment not found: $python"
}

# Check compiler/output prerequisites before the lengthy PyInstaller stage.
$compilerCandidates = @(
    (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
    (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe')
)
$compiler = $compilerCandidates |
    Where-Object { $_ -and (Test-Path -LiteralPath $_) } |
    Select-Object -First 1

if (-not $compiler) {
    throw 'Inno Setup 6 was not found. Install it, then run this script again.'
}

# Installers go to the shared tools folder, one subfolder per tool. It is the nearest
# __AiraTox_Tools above the project on the same share (beside it, or beside a folder
# that holds it), so it is found from the project's own location, whichever drive
# letter that share is mapped to.
$toolsFolder = $null
$above = Split-Path -Parent $projectRoot
while ($above) {
    $candidate = Join-Path $above '__AiraTox_Tools'
    if (Test-Path -LiteralPath $candidate -PathType Container) {
        $toolsFolder = $candidate
        break
    }
    $above = Split-Path -Parent $above
}
if (-not $toolsFolder) {
    throw "No __AiraTox_Tools folder was found above $projectRoot. Check that the project's network drive is connected."
}
$output = Join-Path $toolsFolder 'WSI_Threshold_Viewer'
& $python -c "import PyInstaller; print('PyInstaller', PyInstaller.__version__)"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller is missing. Install it into $python before building." }

# Check release imports and WSI native DLLs without opening slides or writing data.
& $python -B (Join-Path $PSScriptRoot 'check_release_dependencies.py')
if ($LASTEXITCODE -ne 0) {
    throw "The release dependency check failed. Run: $python -m pip install -r requirements.txt"
}

& $python -m PyInstaller `
    --noconfirm `
    --clean `
    --workpath $workPath `
    --distpath $distPath `
    $spec

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

# Verify the actual frozen module manifest and native files before making setup.
$bundle = Join-Path $distPath 'WSI_Anomaly_Heatmap_Visualizer'
$bundleExe = Join-Path $bundle 'WSI_Anomaly_Heatmap_Visualizer.exe'
$toc = Join-Path $workPath 'WSI_Anomaly_Heatmap_Visualizer\PYZ-00.toc'
$verifier = Join-Path $PSScriptRoot 'verify_release_artifacts.py'
& $python -B $verifier --bundle $bundle --pyz-toc $toc --version $appVersion
if ($LASTEXITCODE -ne 0) { throw 'Frozen bundle verification failed; installer was not compiled.' }
$exeVersion = (Get-Item -LiteralPath $bundleExe).VersionInfo
if ($exeVersion.FileVersion -ne $appVersion -or $exeVersion.ProductVersion -ne $appVersion) {
    throw "Frozen EXE version does not match $appVersion. Check packaging/version_info.txt."
}

New-Item -ItemType Directory -Force -Path $output | Out-Null

& $compiler "/O$output" $installerScript

if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed with exit code $LASTEXITCODE."
}

$installer = Join-Path $output "WSI_Anomaly_Heatmap_Visualizer_Setup_$appVersion.exe"
if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
    throw 'The setup EXE was not produced.'
}
# A unique local report ties checksums to this exact build. It does not claim
# that installation, native slide reads or cancellation have been tested.
$reportName = 'verification_' + $appVersion + '_' + [guid]::NewGuid().ToString('N') + '.json'
$report = Join-Path (Join-Path $projectRoot 'build') $reportName
& $python -B $verifier --bundle $bundle --pyz-toc $toc --version $appVersion --installer $installer --report $report
if ($LASTEXITCODE -ne 0) { throw 'Installer artifact verification failed.' }
Write-Host "Build completed: $installer"
Write-Host "Verification report: $report"
