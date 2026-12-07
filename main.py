"""
main.py

Livestream Equestrian Scraper - GUI & CLI Entry Point.
- Launches an interactive desktop UI by default (or runs headless via --cli).
- Executes BloodHorse first upfront so manual bot verification happens immediately.
- Sequentially processes US Polo, ClipMyHorse, ProRodeo, Pololine, and Horse & Country.
- Deduplicates and compiles all events into a standardized CSV and formatted Word doc (.docx).
- Thread-safe and Windows cp1252/Unicode safe.
"""

import argparse
import os
import sys
import traceback
from typing import Optional

from core.browser import configure_playwright_environment, ensure_playwright_browsers, is_chromium_installed
from core.pipeline import SCRAPER_ORDER, run_pipeline
from core.utils import (
    enable_high_dpi_awareness,
    ensure_tcl_tk_environment,
    parse_date_string,
    setup_console_encoding,
)

# Initialize console encoding, DPI awareness, and bundled Tcl/Tk paths immediately
setup_console_encoding()
enable_high_dpi_awareness()
ensure_tcl_tk_environment()
configure_playwright_environment()


def check_environment():
    """Prints diagnostic information about the runtime and bundled dependencies."""
    print("=" * 65)
    print("  Livestream Scraper - Environment Diagnostics")
    print("=" * 65)
    print(f"Platform:              {sys.platform}")
    print(f"Python Version:        {sys.version}")
    print(f"Executable:            {sys.executable}")
    print(f"Is Frozen:             {getattr(sys, 'frozen', False)}")
    print(f"MEIPASS Base:          {getattr(sys, '_MEIPASS', 'N/A')}")
    print(f"Working Directory:     {os.getcwd()}")
    print(f"PLAYWRIGHT_BROWSERS:   {os.environ.get('PLAYWRIGHT_BROWSERS_PATH', 'Not Set')}")
    print(f"Chromium Installed:    {is_chromium_installed()}")

    try:
        from playwright._impl._driver import compute_driver_executable
        node_exe, cli_js = compute_driver_executable()
        print(f"Node Executable:       {node_exe} (Exists: {os.path.isfile(node_exe)})")
        print(f"CLI JS Script:         {cli_js} (Exists: {os.path.isfile(cli_js)})")
    except Exception as e:
        print(f"Driver Resolution:     Failed: {e}")

    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        print("Tkinter Display:       SUCCESS (Window initialized)")
    except Exception as e:
        print(f"Tkinter Display:       FAILED: {e}")

    print("=" * 65)


def run_cli_mode(anchor_date_str: str, custom_sites: str = "all") -> int:
    """
    Executes the pipeline in terminal CLI mode without initializing Tkinter.
    Returns 0 on success, non-zero on failure.
    """
    anchor = parse_date_string(anchor_date_str)
    if not anchor:
        print(f"[X] Invalid date format: '{anchor_date_str}'. Please use YYYY-MM-DD or M/D/YY.")
        return 1

    # Ensure Playwright browser is installed and ready
    if not ensure_playwright_browsers():
        print("[X] Could not initialize Playwright browsers. Aborting pipeline.")
        return 1

    selected_keys = (
        [s.strip().lower() for s in custom_sites.split(",")]
        if custom_sites != "all"
        else [k for k, _, _ in SCRAPER_ORDER]
    )

    result = run_pipeline(anchor=anchor, enabled_site_keys=selected_keys)

    print("\n" + "=" * 65)
    if result.warning_msg:
        print(f"[!] {result.warning_msg}")
    print(f"[✔] Generated in '{result.week_folder}':")
    print(f"    - CSV:      '{result.csv_path}' ({len(result.events)} events)")
    print(f"    - Word Doc: '{result.docx_path}'")
    print("=" * 65)

    if result.zero_event_sites:
        print("\n" + "!" * 65)
        print("[!] WARNING: The following site(s) scraped 0 events:")
        for s in result.zero_event_sites:
            print(f"    - {s}")
        print("    Please double-check these sites to verify no events were missed.")
        print("!" * 65)

    return 0


def main():
    """Application CLI and GUI dispatcher."""
    parser = argparse.ArgumentParser(
        description="Equestrian Livestream Master Scraper - Automated aggregation across 6 livestream calendars."
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in terminal CLI mode without opening the graphical interface.",
    )
    parser.add_argument(
        "--date",
        default="2026-08-31",
        help="Anchor date (YYYY-MM-DD or M/D/YY) identifying the Monday-Sunday week to scrape.",
    )
    parser.add_argument(
        "--sites",
        default="all",
        help="Comma-separated sites (e.g. 'uspolo,bloodhorse') or 'all'.",
    )
    parser.add_argument(
        "--check-environment",
        action="store_true",
        help="Print diagnostic information about the runtime and bundled dependencies.",
    )
    args = parser.parse_args()

    if args.check_environment:
        check_environment()
        return

    if args.cli:
        sys.exit(run_cli_mode(args.date, args.sites))
    else:
        # Launch Desktop Graphical Interface
        print("[*] Initializing Equestrian Livestream Master Scraper Desktop UI...")
        from ui.app import ScraperApp

        app = ScraperApp()
        app.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as fatal_err:
        err_msg = traceback.format_exc()
        # Log to crash_log.txt next to executable or working directory
        try:
            exe_dir = (
                os.path.dirname(sys.executable)
                if getattr(sys, "frozen", False)
                else os.path.dirname(os.path.abspath(__file__))
            )
            crash_file = os.path.join(exe_dir, "crash_log.txt")
            with open(crash_file, "w", encoding="utf-8") as f:
                f.write(err_msg)
        except Exception:
            pass

        # Display native Windows error popup so operator sees the error
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"A fatal startup error occurred:\n\n{fatal_err}\n\nA detailed log has been saved to crash_log.txt.",
                    "Livestream Scraper - Error",
                    0x10,  # MB_ICONERROR
                )
            except Exception:
                pass
        sys.exit(1)