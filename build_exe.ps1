# build_exe.ps1
# Compiles both the standalone single-file executable and the instant-launch directory distribution

Write-Host "===================================================================" -ForegroundColor Cyan
Write-Host "  Building Standalone Windows Distributions for Livestream Scraper" -ForegroundColor Cyan
Write-Host "===================================================================" -ForegroundColor Cyan

python -m PyInstaller --clean livestream_scraper.spec

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "===================================================================" -ForegroundColor Green
    Write-Host "  [SUCCESS] Builds generated successfully:" -ForegroundColor Green
    Write-Host "  1. Standalone Single Executable:" -ForegroundColor Green
    Write-Host "     dist\livestream_scraper.exe" -ForegroundColor White
    Write-Host "  2. Instant-Launch Directory Distribution:" -ForegroundColor Green
    Write-Host "     dist\livestream_scraper_app\livestream_scraper.exe" -ForegroundColor White
    Write-Host "===================================================================" -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "  [ERROR] Build failed with exit code $LASTEXITCODE." -ForegroundColor Red
    exit $LASTEXITCODE
}
