"""
core/utils.py

General utility functions:
- Console stream encoding configuration for Windows cp1252 / UTF-8 compatibility.
- Windows High-DPI scaling configuration for crisp UI rendering.
- Bundled Tcl/Tk environment verification for standalone frozen execution.
- Robust date parsing with multi-format fallback.
"""

from datetime import date, datetime
import os
import sys
from typing import Optional


def setup_console_encoding():
    """
    Ensures standard output and error streams handle UTF-8 cleanly on Windows,
    preventing charmap / cp1252 UnicodeEncodeError crashes when printing symbols
    like checkmarks, emojis, or dashes.
    """
    if sys.platform == "win32":
        try:
            if sys.stdout and hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            if sys.stderr and hasattr(sys.stderr, "reconfigure"):
                sys.stderr.reconfigure(encoding="utf-8", errors="replace")
            if hasattr(sys, "__stdout__") and sys.__stdout__ and hasattr(sys.__stdout__, "reconfigure"):
                sys.__stdout__.reconfigure(encoding="utf-8", errors="replace")
            if hasattr(sys, "__stderr__") and sys.__stderr__ and hasattr(sys.__stderr__, "reconfigure"):
                sys.__stderr__.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def enable_high_dpi_awareness():
    """
    Configures Windows process-level DPI awareness so Tkinter windows render
    crisply on modern 1080p, 1440p, and 4K displays with 125%-200% scaling.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            # Shcore.SetProcessDpiAwareness(2) -> Per-monitor v2 / (1) -> System DPI
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def ensure_tcl_tk_environment():
    """
    When frozen via PyInstaller, ensures TCL_LIBRARY and TK_LIBRARY point
    to the bundled _tcl_data and _tk_data directories so Tkinter always starts,
    even if the host computer has broken or outdated system TCL environment variables.
    """
    if getattr(sys, "frozen", False):
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        tcl_dir = os.path.join(base_dir, "_tcl_data")
        tk_dir = os.path.join(base_dir, "_tk_data")
        if os.path.isdir(tcl_dir):
            os.environ["TCL_LIBRARY"] = tcl_dir
        if os.path.isdir(tk_dir):
            os.environ["TK_LIBRARY"] = tk_dir


def parse_date_string(date_str: str) -> Optional[date]:
    """
    Parses a user-supplied date string into a datetime.date object.
    Supports standard ISO, US numeric formats, and natural language strings via dateparser.
    """
    clean_str = (date_str or "").strip()
    if not clean_str:
        return None

    # Common explicit formats
    for fmt in (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%m-%d-%Y",
        "%m-%d-%y",
        "%Y/%m/%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
    ):
        try:
            return datetime.strptime(clean_str, fmt).date()
        except ValueError:
            continue

    # Fallback to dateparser for natural language strings
    try:
        import dateparser
        parsed = dateparser.parse(clean_str)
        if parsed:
            return parsed.date()
    except Exception:
        pass

    return None
