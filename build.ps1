<#
.SYNOPSIS
    Builds SonarUpdater executables with PyInstaller.

.DESCRIPTION
    Run from the project root:  .\build.ps1

    Output in dist\:
      SonarUpdater.exe         – double-click tray/background mode (no console window)
      SonarUpdaterConsole.exe  – console mode for debugging / one-time run

    Both exes expect game_profiles.json and .env to sit in the same folder as
    the executable (copied automatically by this script).
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# ---------------------------------------------------------------------------
# 1. Ensure PyInstaller is available
# ---------------------------------------------------------------------------
Write-Host "Installing / verifying PyInstaller..." -ForegroundColor Cyan
pip install pyinstaller -q

# ---------------------------------------------------------------------------
# 2. Build SonarUpdater.exe  (tray icon, no console window)
#    stdout is None when built with --noconsole, so USE_TRAY activates automatically.
# ---------------------------------------------------------------------------
Write-Host "`nBuilding SonarUpdater.exe (tray / background)..." -ForegroundColor Cyan
pyinstaller `
    --onefile `
    --clean `
    --noconfirm `
    --noconsole `
    --name SonarUpdater `
    --hidden-import "pystray._win32" `
    --collect-submodules "steelseries_sonar_py" `
    main.py

# ---------------------------------------------------------------------------
# 3. Build SonarUpdaterConsole.exe  (console window, one-time / debug run)
# ---------------------------------------------------------------------------
Write-Host "`nBuilding SonarUpdaterConsole.exe (console)..." -ForegroundColor Cyan
pyinstaller `
    --onefile `
    --clean `
    --noconfirm `
    --console `
    --name SonarUpdaterConsole `
    --hidden-import "pystray._win32" `
    --collect-submodules "steelseries_sonar_py" `
    main.py

# ---------------------------------------------------------------------------
# 4. Copy runtime config files next to the executables
#    (These must NOT be bundled inside the exe – users need to edit them.)
# ---------------------------------------------------------------------------
Write-Host "`nCopying runtime config files to dist\..." -ForegroundColor Cyan

Copy-Item "game_profiles.json" "dist\" -Force
Write-Host "  Copied game_profiles.json"

if (Test-Path ".env") {
    Copy-Item ".env" "dist\" -Force
    Write-Host "  Copied .env  (keep this file private – do not commit it)" -ForegroundColor Yellow
} else {
    Write-Host "  Warning: .env not found in project root." -ForegroundColor Yellow
    Write-Host "  Copy your .env file to dist\ before running the executables." -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 5. Summary
# ---------------------------------------------------------------------------
Write-Host "`nBuild complete. Files in dist\:" -ForegroundColor Green
Get-ChildItem dist\ | Where-Object { -not $_.PSIsContainer } |
    Format-Table Name, @{Label="Size (KB)"; Expression={[math]::Round($_.Length / 1KB)}}, LastWriteTime

Write-Host ""
Write-Host "Usage:"
Write-Host "  dist\SonarUpdater.exe        – double-click to run as tray icon (silent)"
Write-Host "  dist\SonarUpdaterConsole.exe – run from a terminal for console output"
Write-Host "  dist\SonarUpdaterConsole.exe --tray  – console exe in tray mode"
