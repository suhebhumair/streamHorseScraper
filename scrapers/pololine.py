"""
scrapers/pololine.py

Scrapes pololine.tv month calendar views (The Events Calendar / Tribe Events plugin).
- Queries month routes: /events/month/YYYY-MM/
- Extracts day cell timestamps directly from <div id="tribe-events-calendar-day-YYYY-MM-DD">
- Resolves clean titles and direct event permalinks.
- Sets discipline="Polo" and leaves city_state/country blank ("") for manual lookup.
"""

import re
from datetime import date, datetime
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
import dateparser

from schema import LivestreamEvent, normalize_location
from core.utils import setup_console_encoding

setup_console_encoding()

BASE_URL = "https://www.pololine.tv"
EVENTS_BASE_URL = f"{BASE_URL}/events/month"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

KNOWN_POLO_VENUES = {
    "OPEN DE FRANCE": ("Chantilly", "France"),
    "CHANTILLY": ("Chantilly", "France"),
    "ROYAL PAHANG": ("Pahang", "Malaysia"),
    "PAHANG": ("Pahang", "Malaysia"),
    "SOTOGRANDE": ("Sotogrande", "Spain"),
    "QUEEN'S CUP": ("Windsor", "UK"),
    "QUEENS CUP": ("Windsor", "UK"),
    "GOLD CUP": ("Midhurst", "UK"),
    "COWDRAY": ("Midhurst", "UK"),
    "CARTIER": ("Windsor", "UK"),
    "PALERMO": ("Buenos Aires", "Argentina"),
    "HURLINGHAM": ("Buenos Aires", "Argentina"),
    "TORTUGAS": ("Buenos Aires", "Argentina"),
    "ABIERTO ARGENTINO": ("Buenos Aires", "Argentina"),
    "WELLINGTON": ("Wellington, FL", "USA"),
    "US OPEN POLO": ("Wellington, FL", "USA"),
}


def _resolve_pololine_location(name: str, event_url: str, session: requests.Session) -> Tuple[str, str]:
    """Resolves City and Country from tournament names or detail page metadata."""
    text_to_check = f"{name} {event_url}".upper()
    for key, (city, country) in KNOWN_POLO_VENUES.items():
        if key in text_to_check:
            return normalize_location(city, country)

    try:
        if event_url and event_url.startswith("http"):
            res = session.get(event_url, headers=HEADERS, timeout=5)
            if res.status_code == 200:
                soup = BeautifulSoup(res.text, "html.parser")
                import json
                for script in soup.find_all("script", type="application/ld+json"):
                    try:
                        data = json.loads(script.string or "{}")
                        items = data if isinstance(data, list) else [data]
                        for item in items:
                            loc_data = item.get("location", {})
                            if isinstance(loc_data, dict):
                                addr = loc_data.get("address", {})
                                if isinstance(addr, dict):
                                    city = addr.get("addressRegion") or addr.get("addressLocality") or ""
                                    country = addr.get("addressCountry") or ""
                                    if city or country:
                                        return normalize_location(city, country)
                    except Exception:
                        pass
    except Exception:
        pass

    return "", ""


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _parse_cell_date(day_cell: BeautifulSoup, fallback_year: int) -> Optional[date]:
    """Extracts date from container id or datetime attribute."""
    # Try container ID: tribe-events-calendar-day-2026-08-31
    cell_id = day_cell.get("id", "")
    id_match = re.search(r"tribe-events-calendar-day-(\d{4}-\d{2}-\d{2})", cell_id)
    if id_match:
        try:
            return datetime.strptime(id_match.group(1), "%Y-%m-%d").date()
        except ValueError:
            pass

    # Try <time datetime="YYYY-MM-DD">
    time_tag = day_cell.select_one("time.tribe-events-calendar-month__day-date-daynum, time[datetime]")
    if time_tag and time_tag.get("datetime"):
        dt_val = time_tag["datetime"].strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", dt_val):
            try:
                return datetime.strptime(dt_val, "%Y-%m-%d").date()
            except ValueError:
                pass

    return None


def scrape_pololine(window_start: date, window_end: date) -> List[LivestreamEvent]:
    events: List[LivestreamEvent] = []
    seen: Set[Tuple[str, date]] = set()

    months_to_fetch = {
        f"{window_start.year}-{window_start.month:02d}",
        f"{window_end.year}-{window_end.month:02d}",
    }

    session = requests.Session()

    for yyyy_mm in sorted(months_to_fetch):
        url = f"{EVENTS_BASE_URL}/{yyyy_mm}/"
        print(f"[Pololine] Fetching {url} ...")

        try:
            res = session.get(url, headers=HEADERS, timeout=20)
            res.raise_for_status()
            soup = BeautifulSoup(res.text, "html.parser")

            # Tribe Events month cells
            day_cells = soup.select(".tribe-events-calendar-month__day-cell, div[id*='tribe-events-calendar-day-']")
            print(f"[Pololine] Scanning {len(day_cells)} day cells in month {yyyy_mm}...")

            for cell in day_cells:
                cell_date = _parse_cell_date(cell, window_start.year)
                if not cell_date:
                    continue

                if not (window_start <= cell_date <= window_end):
                    continue

                articles = cell.select("article.tribe-events-calendar-month__calendar-event, article")
                for art in articles:
                    title_elem = art.select_one(
                        "h3.tribe-events-calendar-month__calendar-event-title a, a.tribe-events-calendar-month__calendar-event-title-link, a[rel='bookmark']"
                    )
                    if not title_elem:
                        continue

                    name = _clean_text(title_elem.get_text())
                    if not name or len(name) < 3:
                        continue

                    href = title_elem.get("href", "")
                    event_url = urljoin(BASE_URL, href) if href else url

                    dedupe_key = (name.upper(), cell_date)
                    if dedupe_key in seen:
                        continue
                    seen.add(dedupe_key)

                    city_state, country = _resolve_pololine_location(name, event_url, session)

                    ev = LivestreamEvent(
                        event_name=name,
                        start_date=cell_date,
                        end_date=cell_date,
                        city_state=city_state,
                        country=country,
                        discipline="Polo",
                        event_details=event_url,
                        source_site="Pololine",
                    )
                    events.append(ev)
                    print(f"  [+] [Pololine] {ev.event_name} | {ev.format_dates()} ({city_state}, {country})")

        except Exception as e:
            print(f"[Pololine] Error querying month {yyyy_mm}: {e}")

    return events


if __name__ == "__main__":
    import csv
    from schema import CSV_COLUMNS

    test_mon = date(2026, 8, 31)
    test_sun = date(2026, 9, 6)

    print(f"=== Standalone Pololine Test ({test_mon} -> {test_sun}) ===")
    results = scrape_pololine(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_pololine.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[✔] Results written to {test_csv}")