# Keep branch switching in a parsed PowerShell script, not in a BAT whose
# contents might change during checkout. Run the actual main build in a child
# process so its exit-on-error cannot skip restoring the original branch.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$exitCode = 1
$restoreBranch = $null
$root = Split-Path -Parent $PSScriptRoot

try {
    if ($env:OS -ne 'Windows_NT') { throw 'Run this installer build on Windows.' }
    if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) {
        throw 'Git for Windows is required. Install it and reopen the terminal.'
    }

    $branch = & git.exe -C $root rev-parse --abbrev-ref HEAD
    if ($LASTEXITCODE -ne 0) {
        throw "Could not identify the current Git branch. If Git reported 'dubious ownership' for this network folder, run once: git config --global --add safe.directory '$($root -replace '\\','/')'"
    }
    $branch = $branch.Trim()
    if ($branch -eq 'HEAD') {
        throw 'Switch to a branch before building. A detached checkout has no branch to return to; nothing was changed.'
    }
    # Check before switching anything: uncommitted, staged or new (not ignored)
    # files stop the build. Ignored files such as tests/ and build/ do not.
    $changes = & git.exe -C $root status --porcelain --untracked-files=normal
    if ($LASTEXITCODE -ne 0) { throw 'Could not check the working tree.' }
    if ($changes) {
        throw 'Commit your intended changes before building. Uncommitted or untracked files were found; no branch was switched.'
    }

    if ($branch -ne 'main') {
        $restoreBranch = $branch
        Write-Host "Switching from $branch to main for the release build..."
        & git.exe -C $root switch main
        if ($LASTEXITCODE -ne 0) { throw 'Could not switch to main. The installer was not built.' }
    }

    $buildScript = Join-Path $root 'packaging\build_installer.ps1'
    if (-not (Test-Path -LiteralPath $buildScript -PathType Leaf)) {
        throw 'The installer build script is missing on main. Merge the approved build changes into main first.'
    }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $buildScript
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) { Write-Host 'The main installer build failed; restoring the original branch.' -ForegroundColor Red }
}
catch {
    Write-Host "Build could not complete: $($_.Exception.Message)" -ForegroundColor Red
    $exitCode = 1
}
finally {
    if ($restoreBranch) {
        try {
            # Never stash, discard or carry new source edits across branches.
            $changes = & git.exe -C $root status --porcelain --untracked-files=normal
            if ($LASTEXITCODE -ne 0) { throw "Could not check the working tree before returning to $restoreBranch." }
            if ($changes) { throw "New uncommitted changes appeared during the build. Resolve them before returning to $restoreBranch." }
            & git.exe -C $root switch $restoreBranch
            if ($LASTEXITCODE -ne 0) { throw "Git could not switch back to $restoreBranch." }
            Write-Host "Returned to $restoreBranch."
        }
        catch {
            Write-Host "Branch restoration failed: $($_.Exception.Message)" -ForegroundColor Red
            Write-Host "Check git status, then return manually with: git switch $restoreBranch"
            $exitCode = 1
        }
    }
}

exit $exitCode
