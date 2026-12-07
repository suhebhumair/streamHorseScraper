@echo off
echo ===================================================================
echo  Building Standalone Windows Executable for Livestream Scraper
echo ===================================================================
python -m PyInstaller --clean livestream_scraper.spec
if %ERRORLEVEL% EQU 0 (
    echo.
    echo ===================================================================
    echo  [SUCCESS] Executable built at: dist\livestream_scraper.exe
    echo ===================================================================
) else (
    echo.
    echo [ERROR] Build failed. Please inspect the output above.
)
pause
