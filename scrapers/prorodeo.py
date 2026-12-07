"""
scrapers/prorodeo.py

Scrapes prorodeo.com/schedule using Playwright to handle Vue.js rendering.
- Robust 'Load More' loop with auto-scrolling to capture the full season.
- Filters out Bull Riding, Breakaway, Xtreme Bulls, and Iron Cowboy events.
- Strict token regex matching for Canadian provinces vs USA states.
- Deduplicates on (name, start_date) and uses stable canonical landing URL.
"""

import re
from datetime import date, datetime
from typing import List, Optional, Set, Tuple
import dateparser
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from schema import LivestreamEvent
from core.utils import setup_console_encoding

setup_console_encoding()

BASE_URL = "https://prorodeo.com"
CANONICAL_URL = f"{BASE_URL}/schedule"
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

RODEO_EXCLUDE = (
    "BULL RIDING",
    "BREAKAWAY",
    "XTREME BULLS",
    "X BULLS",
    "BULLS",
    "IRON COWBOY",
)

CA_PROV_PATTERN = r"\b(AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT|ALBERTA|BRITISH COLUMBIA|ONTARIO|QUEBEC|CALGARY)\b"


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _clean_location(loc_str: str) -> str:
    cleaned = re.sub(r"\s+", " ", loc_str or "").strip(" ,")
    cleaned = re.sub(r"\s*,\s*", ", ", cleaned)
    cleaned = re.sub(r",\s*([A-Z]{2})\s*,\s*\1", r", \1", cleaned)
    return cleaned or "USA"


def _parse_rodeo_dates(raw_text: str, default_year: int) -> Tuple[Optional[date], Optional[date]]:
    clean = _clean_text(raw_text)
    if not clean:
        return None, None

    # Pattern A: Full range "Month Day1 - Month Day2" (e.g. "Oct 2 - Oct 4" or "Sep 29 - Oct 2")
    m_full = re.search(r"^([A-Za-z]+)\s+(\d{1,2})\s*[-–]\s*([A-Za-z]+)\s+(\d{1,2})(?:,?\s*(\d{4}))?$", clean, re.IGNORECASE)
    if m_full:
        m1, d1, m2, d2, yr = m_full.groups()
        y1 = int(yr) if yr else default_year
        y2 = y1 + 1 if (not yr and m1.upper().startswith("DEC") and m2.upper().startswith("JAN")) else y1
        try:
            s_date = datetime.strptime(f"{m1[:3].title()} {d1} {y1}", "%b %d %Y").date()
            e_date = datetime.strptime(f"{m2[:3].title()} {d2} {y2}", "%b %d %Y").date()
            return s_date, e_date
        except Exception:
            pass

    # Pattern B: Short range "Month Day1 - Day2" (e.g. "Oct 2 - 4" or "Sep 29 - 30")
    m_short = re.search(r"^([A-Za-z]+)\s+(\d{1,2})\s*[-–]\s*(\d{1,2})(?:,?\s*(\d{4}))?$", clean, re.IGNORECASE)
    if m_short:
        m1, d1, d2, yr = m_short.groups()
        y = int(yr) if yr else default_year
        try:
            s_date = datetime.strptime(f"{m1[:3].title()} {d1} {y}", "%b %d %Y").date()
            e_date = datetime.strptime(f"{m1[:3].title()} {d2} {y}", "%b %d %Y").date()
            return s_date, e_date
        except Exception:
            pass

    # Pattern C: Single date "Month Day" (e.g. "Sep 29")
    m_single = re.search(r"^([A-Za-z]+)\s+(\d{1,2})(?:,?\s*(\d{4}))?$", clean, re.IGNORECASE)
    if m_single:
        m1, d1, yr = m_single.groups()
        y = int(yr) if yr else default_year
        try:
            d = datetime.strptime(f"{m1[:3].title()} {d1} {y}", "%b %d %Y").date()
            return d, d
        except Exception:
            pass

    # Pattern D: Explicit dates with separate years (e.g. "May 28, 2027 - May 30, 2027")
    m_explicit = re.search(r"^([A-Za-z]+)\s+(\d{1,2}),?\s*(\d{4})\s*[-–]\s*([A-Za-z]+)\s+(\d{1,2}),?\s*(\d{4})$", clean, re.IGNORECASE)
    if m_explicit:
        m1, d1, y1, m2, d2, y2 = m_explicit.groups()
        try:
            s_date = datetime.strptime(f"{m1[:3].title()} {d1} {y1}", "%b %d %Y").date()
            e_date = datetime.strptime(f"{m2[:3].title()} {d2} {y2}", "%b %d %Y").date()
            return s_date, e_date
        except Exception:
            pass

    parts = re.split(r"\s*[-–]\s*|\s+to\s+", clean)
    try:
        if len(parts) >= 2:
            d1 = dateparser.parse(parts[0], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
            # If parts[1] is just a day number like "4"
            if re.match(r"^\d{1,2}$", parts[1].strip()) and d1:
                e_date = d1.date().replace(day=int(parts[1].strip()))
                return d1.date(), e_date
            d2 = dateparser.parse(parts[1], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
            if d1 and d2:
                return d1.date(), d2.date()
        elif len(parts) == 1:
            d = dateparser.parse(parts[0], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
            if d:
                return d.date(), d.date()
    except Exception:
        pass

    return None, None


def scrape_prorodeo(window_start: date, window_end: date) -> List[LivestreamEvent]:
    events: List[LivestreamEvent] = []
    seen_records: Set[Tuple[str, date]] = set()

    # Target specific week using ProRodeo's native URL date filtering parameters
    target_url = f"{CANONICAL_URL}?start={window_start.isoformat()}&end={window_end.isoformat()}"
    html_content = ""

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ]
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=REQUEST_HEADERS["User-Agent"]
        )
        page = context.new_page()

        print(f"[ProRodeo] Loading {target_url} ...")
        page.goto(target_url, wait_until="domcontentloaded", timeout=45000)

        # Wait for Vue client-side hydration to render upcoming/filtered cards
        try:
            page.wait_for_selector(".sa-common-chip-progress:has-text('Upcoming')", timeout=10000)
        except Exception:
            try:
                page.wait_for_selector(".sa-rodeos-list-item", timeout=10000)
            except Exception:
                pass
        page.wait_for_timeout(1000)

        html_content = page.content()
        browser.close()

    soup = BeautifulSoup(html_content, "html.parser")
    cards = soup.select(".sa-rodeos-list-item")
    print(f"[ProRodeo] Found {len(cards)} raw cards in DOM. Applying filters...")

    for card in cards:
        title_tag = card.select_one("a.text-link span.type-paragraph") or card.select_one("a.text-link")
        if not title_tag:
            continue
        name = _clean_text(title_tag.get_text())

        if any(kw in name.upper() for kw in RODEO_EXCLUDE):
            continue

        # Extract year from event profile link if present (e.g. /schedule/2026/... or /result/2026/...)
        link_tag = card.select_one("a.text-link")
        href = link_tag.get("href", "") if link_tag else ""
        year_match = re.search(r"/(?:schedule|result)/(\d{4})/", href)
        default_year = int(year_match.group(1)) if year_match else window_start.year

        date_tag = card.select_one(".sa-rodeos-list-item__content span.secondary--text")
        if not date_tag:
            continue
        raw_date = _clean_text(date_tag.get_text())

        start_d, end_d = _parse_rodeo_dates(raw_date, default_year)
        if not start_d or not end_d:
            continue

        loc_tag = card.select_one(".sa-rodeos-list-item__content span.text-no-wrap")
        loc = _clean_location(loc_tag.get_text()) if loc_tag else "USA"
        country = "Canada" if re.search(CA_PROV_PATTERN, loc.upper()) else "USA"

        record_key = (name.upper().strip(), start_d)
        if record_key in seen_records:
            continue

        ev = LivestreamEvent(
            event_name=name,
            start_date=start_d,
            end_date=end_d,
            city_state=loc,
            country=country,
            discipline="Western",
            event_details=CANONICAL_URL,
            source_site="ProRodeo",
        )

        if ev.intersects(window_start, window_end):
            seen_records.add(record_key)
            events.append(ev)
            print(f"  [+] [ProRodeo] {ev.event_name} | {ev.format_dates()} ({loc}, {country})")

    return events


if __name__ == "__main__":
    import csv
    from schema import CSV_COLUMNS

    test_mon = date(2026, 9, 28)
    test_sun = date(2026, 10, 4)

    print(f"=== Standalone ProRodeo Test ({test_mon} -> {test_sun}) ===")
    results = scrape_prorodeo(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_prorodeo.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[OK] Results written to {test_csv}")