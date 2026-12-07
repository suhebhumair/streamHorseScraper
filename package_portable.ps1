# package_portable.ps1
# Creates a 100% self-contained, offline-ready portable distribution folder and .zip
# Target machines require ZERO Python installation and ZERO internet downloads.

Write-Host "===================================================================" -ForegroundColor Cyan
Write-Host "  Packaging Offline Portable Livestream Scraper" -ForegroundColor Cyan
Write-Host "===================================================================" -ForegroundColor Cyan

# 1. Build executables if needed
if (-not (Test-Path "dist\livestream_scraper_app\livestream_scraper.exe")) {
    Write-Host "[*] Compiling distributions..." -ForegroundColor Yellow
    python -m PyInstaller --clean livestream_scraper.spec
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[X] Compilation failed." -ForegroundColor Red
        exit 1
    }
}

$portableDir = "dist\livestream_scraper_portable"
if (Test-Path $portableDir) {
    Remove-Item -Recurse -Force $portableDir
}

# 2. Copy the instant-launch directory build (zero extraction delay)
Write-Host "[*] Setting up application files..." -ForegroundColor Cyan
Copy-Item "dist\livestream_scraper_app" -Destination $portableDir -Recurse -Force

# Also copy the standalone single-file executable for user convenience
if (Test-Path "dist\livestream_scraper.exe") {
    Copy-Item "dist\livestream_scraper.exe" -Destination "$portableDir\livestream_scraper_single_file.exe" -Force
}

# 3. Locate and bundle Playwright Chromium
Write-Host "[*] Bundling Chromium browser..." -ForegroundColor Cyan
$sourceBrowsers = "$env:LOCALAPPDATA\ms-playwright"

if (-not (Test-Path $sourceBrowsers)) {
    Write-Host "[*] Installing Chromium locally to capture files..." -ForegroundColor Yellow
    python -m playwright install chromium
}

$destBrowsers = "$portableDir\browsers"
New-Item -ItemType Directory -Path $destBrowsers -Force | Out-Null

if (Test-Path $sourceBrowsers) {
    $chromiumDirs = Get-ChildItem -Path $sourceBrowsers -Directory | Where-Object { $_.Name -like "chromium-*" -or $_.Name -like "chromium_headless_shell-*" }
    foreach ($dir in $chromiumDirs) {
        Write-Host "    Bundling $($dir.Name)..." -ForegroundColor Gray
        Copy-Item -Path $dir.FullName -Destination "$destBrowsers\$($dir.Name)" -Recurse -Force
    }
}

# 4. Create README in portable folder
$readmeContent = @"
Equestrian Livestream Master Scraper - Portable Edition
======================================================
This portable folder is 100% self-contained and pre-configured.

Requirements:
- Windows 10 or Windows 11 (64-bit)
- Python is NOT required.
- Visual C++ Redistributables are bundled.
- Chromium browser is pre-bundled in the 'browsers' folder.
- Internet access is only needed to load live event calendars.

How to Run:
1. Double-click 'livestream_scraper.exe' to launch the Desktop GUI immediately.
2. Or run CLI commands from Command Prompt or PowerShell in this folder:
     .\livestream_scraper.exe --cli --date 2026-10-12

Results:
Scraped CSVs and formatted Word documents are saved into:
  results\Week of M-DD-YY\
"@

Set-Content -Path "$portableDir\README.txt" -Value $readmeContent -Encoding utf8

# 5. Create ZIP Archive
$zipPath = "dist\livestream_scraper_portable.zip"
if (Test-Path $zipPath) {
    Remove-Item -Force $zipPath
}

Write-Host "[*] Compressing to $zipPath..." -ForegroundColor Cyan
Compress-Archive -Path "$portableDir\*" -DestinationPath $zipPath -Force

Write-Host ""
Write-Host "===================================================================" -ForegroundColor Green
Write-Host "  [SUCCESS] Portable package created at:" -ForegroundColor Green
Write-Host "  Folder: $portableDir" -ForegroundColor Green
Write-Host "  Zip:    $zipPath" -ForegroundColor Green
Write-Host "===================================================================" -ForegroundColor Green
