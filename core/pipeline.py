"""
core/pipeline.py

Scraper orchestration and aggregation pipeline.
- Coordinates sequential execution across the six equestrian calendars.
- Ensures BloodHorse runs first upfront for human challenge verification.
- Deduplicates and chronologically orders all scraped events.
- Writes standardized CSV and styled Word (.docx) documents.
"""

from dataclasses import dataclass
from datetime import date
import os
from typing import Callable, List, Optional, Sequence, Tuple

from schema import LivestreamEvent, get_week_window, sheet_tab_name
from docx_formatter import save_pipeline_results

# Individual site scraper implementations
from scrapers.bloodhorse import scrape_bloodhorse
from scrapers.clipmyhorse import scrape_clipmyhorse
from scrapers.horseandcountry import scrape_horseandcountry
from scrapers.pololine import scrape_pololine
from scrapers.prorodeo import scrape_prorodeo
from scrapers.uspolo import scrape_uspolo


# Strict execution ordering: BloodHorse runs first for upfront bot challenge solving
SCRAPER_ORDER = [
    ("bloodhorse", "BloodHorse (Racing)", scrape_bloodhorse),
    ("uspolo", "US Polo (Polo)", scrape_uspolo),
    ("clipmyhorse", "ClipMyHorse (English/All)", scrape_clipmyhorse),
    ("prorodeo", "ProRodeo (Western)", scrape_prorodeo),
    ("pololine", "Pololine (Polo)", scrape_pololine),
    ("horseandcountry", "Horse & Country (English)", scrape_horseandcountry),
]


@dataclass
class PipelineResult:
    events: List[LivestreamEvent]
    csv_path: str
    docx_path: str
    week_folder: str
    zero_event_sites: List[str]
    warning_msg: Optional[str]
    window_start: date
    window_end: date
    tab_name: str


def run_pipeline(
    anchor: date,
    enabled_site_keys: Optional[Sequence[str]] = None,
    status_callback: Optional[Callable[[str], None]] = None,
    events_batch_callback: Optional[Callable[[List[LivestreamEvent]], None]] = None,
) -> PipelineResult:
    """
    Executes the equestrian scraping pipeline for the Monday-Sunday week anchored at anchor.
    - If enabled_site_keys is None or contains 'all', all six channels are scraped.
    - Status messages and partial event batches are reported via callbacks if provided.
    - Returns a PipelineResult object containing file paths and summary metadata.
    """
    window_start, window_end = get_week_window(anchor)
    tab_name = sheet_tab_name(window_start)

    if enabled_site_keys is None or "all" in enabled_site_keys:
        active_keys = {key for key, _, _ in SCRAPER_ORDER}
    else:
        active_keys = {k.strip().lower() for k in enabled_site_keys}

    print("=" * 65)
    print("[*] LIVESTREAM MASTER PIPELINE")
    print(f"[*] Target Range: {window_start} -> {window_end} ({tab_name})")
    print("=" * 65)

    if status_callback:
        status_callback(f"Scraping for {tab_name}...")

    all_events: List[LivestreamEvent] = []
    zero_event_sites: List[str] = []

    for key, label, scraper_func in SCRAPER_ORDER:
        if key not in active_keys:
            continue

        print(f"\n[*] Starting [{label}]...")
        if key == "bloodhorse":
            print("[!] BloodHorse browser window launching. Complete verification if prompted.")

        if status_callback:
            status_callback(f"Scraping {label}...")

        try:
            events = scraper_func(window_start, window_end)
            count = len(events)
            print(f"    [✔] [{label}] Extracted {count} events.")
            if count == 0:
                zero_event_sites.append(label)

            all_events.extend(events)

            if events and events_batch_callback:
                events_batch_callback(list(events))

        except Exception as e:
            print(f"    [X] [{label}] Encountered error: {e}")
            zero_event_sites.append(label)

    # Deduplicate on (event_name, start_date, end_date, source_site)
    deduped_events: List[LivestreamEvent] = []
    seen_event_keys = set()
    for ev in all_events:
        dedupe_key = (ev.event_name.upper(), ev.start_date, ev.end_date, ev.source_site)
        if dedupe_key in seen_event_keys:
            continue
        seen_event_keys.add(dedupe_key)
        deduped_events.append(ev)

    all_events = deduped_events

    # Sort chronologically by start date, end date, and event name
    all_events.sort(key=lambda ev: (ev.start_date, ev.end_date, ev.event_name.upper()))

    # Write standardized CSV and DOCX outputs
    saved_csv, saved_docx, week_folder, warn_msg = save_pipeline_results(all_events, anchor)

    return PipelineResult(
        events=all_events,
        csv_path=os.path.abspath(saved_csv),
        docx_path=os.path.abspath(saved_docx),
        week_folder=os.path.abspath(week_folder),
        zero_event_sites=zero_event_sites,
        warning_msg=warn_msg,
        window_start=window_start,
        window_end=window_end,
        tab_name=tab_name,
    )
