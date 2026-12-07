@echo off
echo ===================================================================
echo  Packaging Portable Distribution for Livestream Scraper
echo ===================================================================
powershell -ExecutionPolicy Bypass -File package_portable.ps1
pause
