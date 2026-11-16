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

# Slide library, WSI viewing and automatic masks need these in the bundle.
# Stop before packaging an installer whose WSI features would fail.
& $python -c "import openslide, openslide_bin, scipy.ndimage, skimage.morphology; print('OpenSlide', openslide.__library_version__)"
if ($LASTEXITCODE -ne 0) {
    throw "The build environment is missing the WSI or mask dependencies. Run: $python -m pip install -r requirements.txt"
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

# Installers go to the shared tools folder, one subfolder per tool.
$toolsFolder = 'Y:\users\Vedavyas\__AiraTox_Tools'
if (-not (Test-Path -LiteralPath $toolsFolder -PathType Container)) {
    throw "The installer folder $toolsFolder is not reachable. Check that drive Y: is connected."
}
$output = Join-Path $toolsFolder 'WSI_Threshold_Viewer'
New-Item -ItemType Directory -Force -Path $output | Out-Null

& $compiler "/O$output" $installerScript

if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed with exit code $LASTEXITCODE."
}

$installer = Join-Path $output "WSI_Anomaly_Heatmap_Visualizer_Setup_$appVersion.exe"
if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
    throw 'The setup EXE was not produced.'
}
Write-Host "Build completed: $installer"
