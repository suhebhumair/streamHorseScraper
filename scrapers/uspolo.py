"""
scrapers/uspolo.py

Scrapes uspolo.org/tournaments for US Polo tournaments.
- Fixes UTC date overflow by parsing human-readable date strings directly from HTML cards.
- Fixes deduplication bug by using (name, location, start_date).
- Identifies Canadian events (e.g. Millarville, AB) while defaulting to USA.
- Uses canonical landing URL: https://www.uspolo.org/tournaments
"""

import re
from datetime import date, datetime
from typing import List, Optional, Set, Tuple
import requests
from bs4 import BeautifulSoup

from schema import CANADIAN_PROVINCES, LivestreamEvent, normalize_location
from core.utils import setup_console_encoding

setup_console_encoding()

BASE_URL = "https://www.uspolo.org"
TOURNAMENTS_URL = f"{BASE_URL}/tournaments"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _parse_location(card: BeautifulSoup) -> Tuple[str, str]:
    """
    Extracts 'City, ST' and Country from:
    <p>
        <a href="...">Club Name</a> | Watermill, NY <br>
    </p>
    """
    title_elem = card.select_one("h3.uspa-calendar-listing-name")
    if not title_elem:
        return "USA", "USA"

    loc_p = title_elem.find_next_sibling("p")
    if not loc_p:
        return "USA", "USA"

    raw_text = loc_p.get_text(separator=" ", strip=True)
    city_state = "USA"

    if "|" in raw_text:
        cleaned = raw_text.split("Goal level")[0].split("On-Demand")[0].strip()
        parts = [p.strip() for p in cleaned.split("|") if p.strip()]
        if parts:
            city_state = parts[-1]
            city_state = " ".join(city_state.split()) or "USA"

    # Strict state/province token match:
    CA_PROV_PATTERN = r"\b(AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT|ALBERTA|BRITISH COLUMBIA|ONTARIO|QUEBEC|CALGARY)\b"
    country = "Canada" if re.search(CA_PROV_PATTERN, city_state.upper()) else "USA"

    return normalize_location(city_state, country)


def _parse_single_date(text: str, fallback_year: int) -> Optional[date]:
    """Helper to parse varied date string formats (e.g. 'Saturday, July 11, 2026', 'August 31')."""
    cleaned = text.strip(", ")
    if not re.search(r"\b\d{4}\b", cleaned):
        cleaned = f"{cleaned}, {fallback_year}"

    for fmt in (
        "%A, %B %d, %Y",
        "%A, %B %d %Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y"
    ):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def _parse_dates(card: BeautifulSoup, year_hint: int) -> Tuple[Optional[date], Optional[date]]:
    """
    Extracts local tournament start and end dates from rendered text inside spans.
    Using the visible text avoids UTC +1 day rollover issues.
    """
    # 1. Check for visible date text in span elements
    tz_spans = card.select("p.uspa-calendar-date span.tzdt")
    if tz_spans:
        span_texts = [_clean_text(s.get_text()) for s in tz_spans if _clean_text(s.get_text())]
        if len(span_texts) >= 2:
            s_date = _parse_single_date(span_texts[0], year_hint)
            e_date = _parse_single_date(span_texts[1], year_hint)
            if s_date and e_date:
                return s_date, e_date
        elif len(span_texts) == 1:
            d = _parse_single_date(span_texts[0], year_hint)
            if d:
                return d, d

    # 2. Fallback: Parse the full container string
    date_container = card.select_one("p.uspa-calendar-date")
    if not date_container:
        return None, None

    raw_text = _clean_text(date_container.get_text())
    parts = re.split(r"\s*-\s*|\s+to\s+", raw_text)
    parts = [_clean_text(p) for p in parts if _clean_text(p)]

    if len(parts) >= 2:
        start = _parse_single_date(parts[0], year_hint)
        end = _parse_single_date(parts[1], year_hint)
        if start and end:
            if end < start:
                end = end.replace(year=end.year + 1)
            return start, end
    elif len(parts) == 1:
        d = _parse_single_date(parts[0], year_hint)
        if d:
            return d, d

    return None, None


def scrape_uspolo(window_start: date, window_end: date) -> List[LivestreamEvent]:
    events: List[LivestreamEvent] = []
    seen_records: Set[Tuple[str, str, date]] = set()

    months_to_query = {
        (window_start.month, window_start.year),
        (window_end.month, window_end.year)
    }

    session = requests.Session()

    for mo, yr in sorted(months_to_query):
        url = f"{TOURNAMENTS_URL}?mo={mo}&yr={yr}"
        try:
            res = session.get(url, headers=HEADERS, timeout=15)
            res.raise_for_status()
            soup = BeautifulSoup(res.text, "html.parser")

            cards = soup.select(".tournament-list .calendar-event")
            for card in cards:
                title_elem = card.select_one("h3.uspa-calendar-listing-name")
                if not title_elem:
                    continue

                name = _clean_text(title_elem.get_text())
                start_d, end_d = _parse_dates(card, window_start.year)
                if not start_d or not end_d:
                    continue

                city_state, country = _parse_location(card)

                record_key = (name.upper(), city_state.upper(), start_d)
                if record_key in seen_records:
                    continue

                ev = LivestreamEvent(
                    event_name=name,
                    start_date=start_d,
                    end_date=end_d,
                    city_state=city_state,
                    country=country,
                    discipline="Polo",
                    event_details=TOURNAMENTS_URL,
                    source_site="US Polo",
                )

                if ev.intersects(window_start, window_end):
                    seen_records.add(record_key)
                    events.append(ev)
                    print(f"  [+] [US Polo] {ev.event_name} | {ev.format_dates()} ({city_state}, {country})")

        except Exception as e:
            print(f"[US Polo] Error fetching {mo}/{yr}: {e}")

    return events


if __name__ == "__main__":
    import csv
    from schema import CSV_COLUMNS

    test_mon = date(2026, 8, 31)
    test_sun = date(2026, 9, 6)

    print(f"=== Standalone US Polo Test ({test_mon} -> {test_sun}) ===")
    results = scrape_uspolo(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_uspolo.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[✔] Results written to {test_csv}")