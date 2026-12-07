"""
scrapers/clipmyhorse.py

Scrapes clipmyhorse.tv/en_US/events for the target Monday-Sunday week.
- Interacts with styled-component 'Show More' buttons (span.Button--text).
- Loops through all available pages/expansions for each day in the target range.
- Verifies exact start/end dates with safe fallback to prevent dropped events.
"""

import json
import re
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from schema import LivestreamEvent, normalize_discipline, normalize_location
from core.utils import setup_console_encoding

setup_console_encoding()

BASE_URL = "https://www.clipmyhorse.tv"
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

COUNTRY_MAP = {
    "United States": "USA",
    "United Kingdom": "UK",
    "Deutschland": "Germany",
    "The Netherlands": "Netherlands",
    "España": "Spain",
    "France": "France",
    "België": "Belgium",
    "Schweiz": "Switzerland",
    "Österreich": "Austria",
    "Polska": "Poland",
    "Sverige": "Sweden",
    "Denmark": "Denmark",
    "Hungary": "Hungary",
    "Italy": "Italy",
    "Czechia": "Czechia",
    "Slovenia": "Slovenia",
    "Portugal": "Portugal",
    "Finland": "Finland",
    "Argentina": "Argentina",
    "India": "India",
    "Malaysia": "Malaysia",
    "South Africa": "South Africa",
    "Norway": "Norway",
    "Greece": "Greece",
}


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _clean_title(raw_title: str) -> str:
    t = re.sub(r"^Live Stream\s*[-–]\s*", "", raw_title, flags=re.IGNORECASE)
    t = re.sub(r"\s*[-–]\s*\d{4}\s*\|\s*Videos.*$", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*\|\s*ClipMyHorse.*$", "", t, flags=re.IGNORECASE)
    # Strip location prefixes such as "Williamsburg, MI (Traverse City) - "
    t = re.sub(r"^[A-Za-z\s\.\,\(\)\-\'\"]+,\s*[A-Z]{2}(?:\s*\([^\)]+\))?\s*[-–]\s*", "", t)
    return _clean_text(t)


def parse_location(raw_loc: str, event_title: str = "") -> Tuple[str, str]:
    if not raw_loc:
        return normalize_location("USA", "USA", event_title)
    if " · " in raw_loc:
        parts = raw_loc.split(" · ")
        city_part = parts[-1].strip()
        country_part = parts[0].strip()
    elif " - " in raw_loc:
        parts = raw_loc.split(" - ")
        city_part = parts[-1].strip()
        country_part = parts[0].strip()
    else:
        country_part, city_part = "USA", raw_loc.strip()

    country = COUNTRY_MAP.get(country_part, country_part)

    # If city_part is itself a country name (e.g. "Argentina" listed instead of a city)
    if city_part.title() in COUNTRY_MAP or city_part.upper() in ("ARGENTINA", "GERMANY", "FRANCE", "SPAIN"):
        country = COUNTRY_MAP.get(city_part.title(), city_part.title())
        city_part = ""

    # Contextual city recovery from event title (e.g. Rosario)
    if not city_part and ("ROSARIO" in event_title.upper() or "ESCONDIDA" in event_title.upper()):
        city_part = "Rosario"
        country = "Argentina"

    return normalize_location(city_part or "USA", country, event_title)


def determine_discipline(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ("renntag", "galopp", "racing", "trot", "grosse woche")):
        return "Racing"
    if any(k in t for k in ("reining", "western", "rodeo")):
        return "Western"
    if "polo" in t:
        return "Polo"
    if "dressage" in t:
        return "English"
    return "English"


def fetch_verified_dates(url: str, session: requests.Session) -> Tuple[Optional[date], Optional[date], str]:
    start_d: Optional[date] = None
    end_d: Optional[date] = None
    detail_loc = ""

    try:
        res = session.get(url, headers=REQUEST_HEADERS, timeout=8)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")

            loc_elem = soup.select_one(".date-location-bc--location span, .date-location-bc--location")
            if loc_elem:
                detail_loc = _clean_text(loc_elem.get_text())

            date_container = soup.select_one("p.date-location-bc--date")
            if date_container:
                spans = date_container.select("span.local-date-time")
                if len(spans) >= 2:
                    s_str = spans[0].get("title", "").split("T")[0]
                    e_str = spans[1].get("title", "").split("T")[0]
                    if s_str and e_str:
                        start_d = datetime.strptime(s_str, "%Y-%m-%d").date()
                        end_d = datetime.strptime(e_str, "%Y-%m-%d").date()
                elif len(spans) == 1:
                    s_str = spans[0].get("title", "").split("T")[0]
                    if s_str:
                        start_d = datetime.strptime(s_str, "%Y-%m-%d").date()
                        end_d = start_d

            if not start_d:
                for script in soup.find_all("script", type="application/ld+json"):
                    try:
                        payload = json.loads(script.string or "{}")
                        if isinstance(payload, dict) and "startDate" in payload:
                            s_str = payload.get("startDate", "").split("T")[0]
                            e_str = payload.get("endDate", "").split("T")[0]
                            if s_str:
                                start_d = datetime.strptime(s_str, "%Y-%m-%d").date()
                                end_d = datetime.strptime(e_str, "%Y-%m-%d").date() if e_str else start_d
                                break
                    except Exception:
                        continue
    except Exception:
        pass

    return start_d, end_d, detail_loc


def scrape_clipmyhorse(window_start: date, window_end: date) -> List[LivestreamEvent]:
    events: List[LivestreamEvent] = []
    card_metadata: Dict[str, Dict] = {}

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

        curr_day = window_start
        while curr_day <= window_end:
            day_str = curr_day.strftime("%Y-%m-%d")
            day_url = f"{BASE_URL}/en_US/events?start_date={day_str}&timeframe=daily"
            print(f"[ClipMyHorse] Loading day {day_str} ...")

            try:
                page.goto(day_url, wait_until="domcontentloaded", timeout=30000)

                try:
                    page.wait_for_selector("a[href*='/events/']", timeout=12000)
                except Exception:
                    pass

                # Clean popups
                page.evaluate("""
                    () => {
                        const badSelectors = ['#survicate-box', '.sv__overlay', '[class*="survicate"]', '#CybotCookiebotDialog'];
                        badSelectors.forEach(sel => {
                            document.querySelectorAll(sel).forEach(el => el.remove());
                        });
                    }
                """)

                # Click styled "Show More" buttons until none remain
                for _ in range(8):
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(300)

                    clicked = page.evaluate("""
                        () => {
                            const btns = Array.from(document.querySelectorAll("button"));
                            for (const btn of btns) {
                                if (btn.innerText && btn.innerText.toLowerCase().includes("show more") && btn.offsetParent !== null) {
                                    btn.click();
                                    return true;
                                }
                            }
                            return false;
                        }
                    """)

                    if clicked:
                        page.wait_for_timeout(800)
                    else:
                        break

                soup = BeautifulSoup(page.content(), "html.parser")
                grid_cards = soup.select("a[href*='/events/']")

                for card in grid_cards:
                    href = card.get("href", "")
                    if not re.search(r"/events/\d+/[^/]+", href):
                        continue

                    full_url = urljoin(BASE_URL, href)
                    title_elem = card.select_one("h3, [class*='Title'], [class*='title']")
                    loc_elem = card.select_one("[class*='Detail-sc'], [class*='location'], [class*='subline']")

                    card_title = _clean_text(title_elem.get_text()) if title_elem else ""
                    card_loc = _clean_text(loc_elem.get_text()) if loc_elem else ""

                    if card_title:
                        if full_url not in card_metadata:
                            card_metadata[full_url] = {
                                "title": card_title,
                                "loc": card_loc,
                                "seen_days": [curr_day],
                            }
                        else:
                            card_metadata[full_url]["seen_days"].append(curr_day)

            except Exception as e:
                print(f"[ClipMyHorse] [!] Warning on day {day_str}: {e}")

            curr_day += timedelta(days=1)

        browser.close()

    print(f"[ClipMyHorse] Found {len(card_metadata)} candidate events. Verifying dates...")

    session = requests.Session()
    total = len(card_metadata)
    seen_events: Set[Tuple[str, date, date]] = set()

    for idx, (event_url, data) in enumerate(sorted(card_metadata.items()), 1):
        c_title = data["title"]
        c_loc = data["loc"]
        seen_days = sorted(data["seen_days"])

        start_d, end_d, detail_loc = fetch_verified_dates(event_url, session)

        if not start_d:
            start_d = seen_days[0]
            end_d = seen_days[-1]
        elif not end_d:
            end_d = start_d

        if (end_d - start_d).days > 21:
            continue

        if (start_d <= window_end) and (end_d >= window_start):
            title = _clean_title(c_title) or "Equestrian Event"
            
            # Deduplicate multiple event IDs representing the exact same event
            dedupe_key = (title.upper(), start_d, end_d)
            if dedupe_key in seen_events:
                continue
            seen_events.add(dedupe_key)

            loc_str = detail_loc or c_loc
            city_state, country = parse_location(loc_str, title)

            ev = LivestreamEvent(
                event_name=title,
                start_date=start_d,
                end_date=end_d,
                city_state=city_state,
                country=country,
                discipline=determine_discipline(title),
                event_details=event_url,
                source_site="ClipMyHorse",
            )
            events.append(ev)
            print(f"  [{idx:02d}/{total}] [+] {ev.event_name} | {ev.format_dates()} ({city_state}, {country})")

    return events


if __name__ == "__main__":
    import csv
    from schema import CSV_COLUMNS

    test_mon = date(2026, 8, 31)
    test_sun = date(2026, 9, 6)

    print(f"=== Standalone ClipMyHorse Test ({test_mon} -> {test_sun}) ===")
    results = scrape_clipmyhorse(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_clipmyhorse.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[✔] Results written to {test_csv}")