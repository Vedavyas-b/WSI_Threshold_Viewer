$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$spec = Join-Path $PSScriptRoot 'WSI_Anomaly_Heatmap_Visualizer.spec'
$installerScript = Join-Path $PSScriptRoot 'WSI_Anomaly_Heatmap_Visualizer.iss'
$workPath = Join-Path $projectRoot 'build\pyinstaller'
$distPath = Join-Path $projectRoot 'build\dist'

if (-not (Test-Path -LiteralPath $python)) {
    throw "Project Python environment not found: $python"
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

& $compiler $installerScript

if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed with exit code $LASTEXITCODE."
}

Write-Host 'Installer created in the Release directory.'
