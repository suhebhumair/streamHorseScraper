"""
core package

Core modules for environment bootstrap, browser driver management,
and scraping pipeline orchestration.
"""

from core.browser import configure_playwright_environment, ensure_playwright_browsers, is_chromium_installed
from core.utils import parse_date_string, setup_console_encoding


def __getattr__(name: str):
    if name in ("PipelineResult", "SCRAPER_ORDER", "run_pipeline"):
        import core.pipeline as _pipeline
        return getattr(_pipeline, name)
    raise AttributeError(f"module 'core' has no attribute '{name}'")

__all__ = [
    "configure_playwright_environment",
    "ensure_playwright_browsers",
    "is_chromium_installed",
    "PipelineResult",
    "SCRAPER_ORDER",
    "run_pipeline",
    "parse_date_string",
    "setup_console_encoding",
]
