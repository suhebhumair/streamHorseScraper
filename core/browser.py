"""
core/browser.py

Playwright runtime configuration and browser lifecycle management.
Ensures headless and headed browser automation works seamlessly in both:
1. Standard Python environments.
2. Standalone compiled executables (without requiring Python on the target machine).
3. Portable zero-install folders containing a local 'browsers' directory.
"""

import os
import subprocess
import sys
from typing import Callable, Optional


def configure_playwright_environment() -> None:
    """
    Configures Playwright paths for frozen, portable, and standard execution.
    Prioritizes a local 'browsers' directory adjacent to the executable,
    in the working directory, or inside sys._MEIPASS for completely offline
    execution, and defaults to %LOCALAPPDATA%\\ms-playwright when running
    on standard Windows installations.
    """
    candidates = []

    # 1. Candidate paths based on executable location
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "browsers"))
        if hasattr(sys, "_MEIPASS"):
            candidates.append(os.path.join(sys._MEIPASS, "browsers"))
    else:
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidates.append(os.path.join(repo_root, "browsers"))

    # 2. Candidate path in current working directory
    candidates.append(os.path.join(os.getcwd(), "browsers"))

    for candidate in candidates:
        if os.path.isdir(candidate):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.abspath(candidate)
            return

    # 3. Default to standard %LOCALAPPDATA%\ms-playwright if not already configured
    if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
        if sys.platform == "win32":
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.expandvars(r"%LOCALAPPDATA%\ms-playwright")


def is_chromium_installed() -> bool:
    """
    Checks if a functional Chromium browser binary exists inside PLAYWRIGHT_BROWSERS_PATH.
    Inspects for chrome.exe or chrome-headless-shell.exe.
    """
    browsers_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if not browsers_path or not os.path.isdir(browsers_path):
        return False

    try:
        for entry in os.listdir(browsers_path):
            if entry.startswith("chromium-") or entry.startswith("chromium_headless_shell-"):
                for sub in ["chrome-win64", "chrome-win", "chrome-headless-shell-win64"]:
                    cand = os.path.join(browsers_path, entry, sub, "chrome.exe")
                    if os.path.isfile(cand):
                        return True
                    shell_cand = os.path.join(browsers_path, entry, sub, "chrome-headless-shell.exe")
                    if os.path.isfile(shell_cand):
                        return True
    except Exception:
        pass

    return False


def ensure_playwright_browsers(status_callback: Optional[Callable[[str], None]] = None) -> bool:
    """
    Verifies that Playwright's Chromium browser is installed and ready.
    If missing (such as on a fresh machine without Python or Playwright installed),
    automatically invokes the bundled Playwright driver to download Chromium.
    Returns True if Chromium is available, False otherwise.
    """
    configure_playwright_environment()

    if is_chromium_installed():
        return True

    msg = "[!] Playwright Chromium browser not detected. Automatically installing Chromium..."
    print(msg)
    if status_callback:
        status_callback("Downloading Chromium browser (one-time setup)...")

    try:
        from playwright._impl._driver import compute_driver_executable
        node_exe, cli_js = compute_driver_executable()

        if not os.path.isfile(node_exe):
            print(f"[X] Playwright Node executable not found at: {node_exe}")
            return False

        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        proc = subprocess.Popen(
            [node_exe, cli_js, "install", "chromium"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )

        if proc.stdout:
            for line in proc.stdout:
                clean_line = line.strip()
                if clean_line:
                    print(f"    {clean_line}")
                    if status_callback and "downloading" in clean_line.lower():
                        status_callback(f"Downloading browser: {clean_line}")

        proc.wait()

        if proc.returncode == 0:
            print("[✔] Chromium browser installed successfully!")
            return True
        else:
            print(f"[X] Chromium installation returned exit code {proc.returncode}")
            print("    If this machine is offline, please use the portable edition with the pre-bundled 'browsers' folder.")
            return False
    except Exception as e:
        print(f"[X] Failed to install Chromium browser: {e}")
        print("    If this machine is offline, please use the portable edition with the pre-bundled 'browsers' folder.")
        return False
