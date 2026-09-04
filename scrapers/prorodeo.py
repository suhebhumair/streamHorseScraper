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

    short_range_match = re.search(r"([A-Za-z]+)\s+(\d{1,2})\s*[-–]\s*(\d{1,2})", clean)
    if short_range_match and " - " not in clean.split(short_range_match.group(1))[-1]:
        month, d1, d2 = short_range_match.groups()
        try:
            start_d = datetime.strptime(f"{month} {d1} {default_year}", "%b %d %Y").date()
            end_d = datetime.strptime(f"{month} {d2} {default_year}", "%b %d %Y").date()
            return start_d, end_d
        except Exception:
            pass

    parts = re.split(r"\s*[-–]\s*|\s+to\s+", clean)
    try:
        if len(parts) >= 2:
            d1 = dateparser.parse(parts[0], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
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

        print(f"[ProRodeo] Loading {CANONICAL_URL} ...")
        page.goto(CANONICAL_URL, wait_until="domcontentloaded", timeout=45000)

        # Wait for the initial schedule cards to load
        try:
            page.wait_for_selector(".sa-rodeos-list-item", timeout=15000)
        except Exception:
            pass

        # Iteratively scroll and click 'Load More' until all items load
        for _ in range(15):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(400)

            load_more = page.locator("button:has-text('Load More'), .v-btn:has-text('Load More')")
            if load_more.count() > 0 and load_more.first.is_visible():
                try:
                    load_more.first.click(force=True, timeout=1500)
                    page.wait_for_timeout(800)
                except Exception:
                    break
            else:
                break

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

        date_tag = card.select_one(".sa-rodeos-list-item__content span.secondary--text")
        if not date_tag:
            continue
        raw_date = _clean_text(date_tag.get_text())

        start_d, end_d = _parse_rodeo_dates(raw_date, window_start.year)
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

    test_mon = date(2026, 8, 31)
    test_sun = date(2026, 9, 6)

    print(f"=== Standalone ProRodeo Test ({test_mon} -> {test_sun}) ===")
    results = scrape_prorodeo(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_prorodeo.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[✔] Results written to {test_csv}")