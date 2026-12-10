<#
.SYNOPSIS
    Builds SonarUpdater.exe (windowed tray app) with PyInstaller.

.DESCRIPTION
    Run from the project root:  .\build.ps1
    Output: dist\SonarUpdater.exe

    The exe is self-contained. On first run it creates
    %APPDATA%\SonarUpdater\game_profiles.json from the bundled default;
    edit that file (tray menu -> Open config). Logs go next to it.
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "Installing / verifying PyInstaller..." -ForegroundColor Cyan
pip install "pyinstaller==6.22.3" -q

Write-Host "`nBuilding SonarUpdater.exe..." -ForegroundColor Cyan
pyinstaller `
    --onefile `
    --clean `
    --noconfirm `
    --noconsole `
    --name SonarUpdater `
    --icon "assets\icon.ico" `
    --add-data "game_profiles.json;." `
    --hidden-import "pystray._win32" `
    --collect-submodules "steelseries_sonar_py" `
    main.py

Write-Host "`nBuild complete:" -ForegroundColor Green
Get-ChildItem dist\SonarUpdater.exe | Format-Table Name, @{Label="Size (KB)"; Expression={[math]::Round($_.Length / 1KB)}}, LastWriteTime
Write-Host "Run dist\SonarUpdater.exe, then right-click the tray icon -> 'Start with Windows'."
