# -*- mode: python ; coding: utf-8 -*-

"""
livestream_scraper.spec

PyInstaller specification for compiling the Livestream Equestrian Event Scraper
into a standalone, zero-Python Windows executable.

Bundles:
- Python runtime & standard libraries
- Core modules, UI, schema, and all scrapers
- Visual C++ Runtime DLLs (msvcp140.dll, vcruntime140.dll)
- Playwright Node.js driver (node.exe and package/cli.js)
- python-docx schemas and XML templates
- requests & certifi CA bundles (for SSL verification without system Python)
- dateparser language translation tables and regex databases
- BeautifulSoup and SoupSieve parsers
"""

import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None

datas = []
binaries = []
hiddenimports = [
    "schema",
    "docx_formatter",
    "core",
    "core.browser",
    "core.pipeline",
    "core.utils",
    "ui",
    "ui.app",
    "scrapers",
    "scrapers.bloodhorse",
    "scrapers.clipmyhorse",
    "scrapers.horseandcountry",
    "scrapers.pololine",
    "scrapers.prorodeo",
    "scrapers.uspolo",
    "tkinter",
    "tkinter.ttk",
    "tkinter.messagebox",
    "tkinter.filedialog",
]

# Explicitly bundle Microsoft Visual C++ runtime DLLs so fresh machines without VC++ redistributable work
if sys.platform == "win32":
    system32 = os.path.expandvars(r"%WINDIR%\System32")
    for dll in ["msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"]:
        cand = os.path.join(system32, dll)
        if os.path.isfile(cand):
            binaries.append((cand, "."))

# Automatically collect all submodules for project packages
hiddenimports += collect_submodules("scrapers")
hiddenimports += collect_submodules("core")
hiddenimports += collect_submodules("ui")

# Collect resources, binaries, and hidden imports for heavy libraries
packages_to_collect = [
    "playwright",
    "dateparser",
    "bs4",
    "requests",
    "soupsieve",
    "urllib3",
    "docx",
    "certifi",
    "charset_normalizer",
]

for pkg in packages_to_collect:
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception as e:
        print(f"Warning: collect_all({pkg}) failed: {e}")

# Explicitly ensure the playwright driver is packaged
try:
    import playwright
    driver_dir = os.path.join(os.path.dirname(playwright.__file__), "driver")
    if os.path.isdir(driver_dir):
        datas.append((driver_dir, "playwright/driver"))
except Exception as e:
    print(f"Warning: could not locate playwright driver directory: {e}")

a = Analysis(
    ["main.py"],
    pathex=[os.path.abspath(".")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 1. Standalone Single-File Executable (upx=False for fast decompression & zero AV false positives)
exe_onefile = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="livestream_scraper",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# 2. Standalone Directory Distribution (instant launch, zero temp extraction overhead)
exe_onedir = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="livestream_scraper",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe_onedir,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="livestream_scraper_app",
)
