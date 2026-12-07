"""
scrapers/horseandcountry.py

Scrapes horseandcountry.tv/en-us/liveevents using Playwright with Alpine.js DOM selectors.
- Clicks target month cards (e.g. data-value="2026-08" and data-value="2026-09") in the carousel.
- Extracts event name, discipline, dates, and direct links directly from rendered Alpine cards.
- Leaves city_state and country blank ("") for manual operator lookup.
"""

import re
from datetime import date, datetime
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import dateparser
from playwright.sync_api import sync_playwright

from schema import LivestreamEvent, normalize_location, normalize_discipline
from core.utils import setup_console_encoding

setup_console_encoding()

BASE_URL = "https://horseandcountry.tv"
URL = f"{BASE_URL}/en-us/liveevents"

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

COUNTRY_LIST = [
    ("UK", "UK"), ("UNITED KINGDOM", "UK"), ("GREAT BRITAIN", "UK"),
    ("CANADA", "Canada"), ("FRANCE", "France"), ("GERMANY", "Germany"),
    ("USA", "USA"), ("UNITED STATES", "USA"), ("SPAIN", "Spain"),
    ("ITALY", "Italy"), ("NETHERLANDS", "Netherlands"), ("AUSTRIA", "Austria"),
    ("SWITZERLAND", "Switzerland"), ("BELGIUM", "Belgium"), ("IRELAND", "Ireland"),
    ("AUSTRALIA", "Australia"), ("NEW ZEALAND", "New Zealand"), ("MALAYSIA", "Malaysia")
]

AUSTRALIAN_STATES = {
    "WESTERN AUSTRALIA": "Western Australia",
    "NEW SOUTH WALES": "New South Wales",
    "VICTORIA": "Victoria",
    "QUEENSLAND": "Queensland",
    "SOUTH AUSTRALIA": "South Australia",
    "TASMANIA": "Tasmania",
    "NORTHERN TERRITORY": "Northern Territory",
    "AUSTRALIAN CAPITAL TERRITORY": "Australian Capital Territory",
}

KNOWN_HC_VENUES = {
    "THUNDERBIRD": ("Langley, BC", "Canada", "English"),
    "BLENHEIM": ("Blenheim, Oxfordshire", "UK", "English"),
    "ADDINGTON": ("Addington Equestrian, Buckinghamshire", "UK", "English"),
    "STABLE VIEW": ("Stable View, Aiken, South Carolina", "USA", "English"),
    "OKTOBERFEST HORSE TRIALS": ("Stable View, Aiken, South Carolina", "USA", "English"),
    "ARENA UK": ("Arena UK", "UK", "English"),
    "BSPS": ("Arena UK", "UK", "English"),
    "CHANTILLY": ("Chantilly", "France", "Polo"),
    "POLO FRENCH OPEN": ("Chantilly", "France", "Polo"),
    "YALAMBI": ("Yalambi, Western Australia", "Australia", "English"),
}


def parse_hc_event_metadata(raw_title: str, default_disc: str = "English") -> Tuple[str, str, str, str]:
    """Extracts clean title, city/state, country, and discipline from card titles."""
    title = raw_title.strip()
    city_state = ""
    country = ""
    discipline = normalize_discipline(default_disc or "English")

    # 1. Check for Racing format: Racing from <City>[, <Country>]
    racing_match = re.match(r"^Racing from\s+([^,]+)(?:,\s*([^,]+))?", title, flags=re.IGNORECASE)
    if racing_match:
        city = racing_match.group(1).strip()
        c_raw = (racing_match.group(2) or "").strip()
        discipline = "Racing"
        city_state = city
        if c_raw:
            for c_name, c_std in COUNTRY_LIST:
                if c_raw.upper() == c_name:
                    country = c_std
                    break
            if not country:
                country = c_raw
        elif city.upper() in ("COLOGNE", "DORTMUND", "BERLIN", "MUNICH", "BADEN-BADEN"):
            country = "Germany"
        return title, city_state, country, discipline

    # 2. Check known venues in title
    title_u = title.upper()
    for v_key, (v_city, v_country, v_disc) in KNOWN_HC_VENUES.items():
        if v_key in title_u:
            if not city_state:
                city_state = v_city
            if not country:
                country = v_country
            if v_disc:
                discipline = normalize_discipline(v_disc)

    # 3. Strip trailing location parts from title if present
    # e.g. "Thunderbird Show Park 2026 Harvest Celebration, British Columbia, Canada, Thunderbird Arena"
    # or "Yalambi Spring Jumping Classic 2026, Yalambi, Western Australia"
    # or "British Dressage Quest National Championships 2026, Arena UK"
    parts = [p.strip() for p in title.split(",") if p.strip()]
    if len(parts) > 1:
        country_found = None
        state_found = None
        for part in parts[1:]:
            p_u = part.upper()
            if p_u in AUSTRALIAN_STATES:
                country_found = "Australia"
                state_found = AUSTRALIAN_STATES[p_u]
                break
            for c_name, c_std in COUNTRY_LIST:
                if p_u == c_name or p_u.endswith(f" {c_name}"):
                    country_found = c_std
                    break
            if country_found:
                break

        if country_found:
            country = country or country_found
            title = parts[0]
            if not city_state:
                if state_found:
                    loc_parts = [p for p in parts[1:] if p.upper() not in [c[0] for c in COUNTRY_LIST]]
                    city_state = ", ".join(loc_parts) if loc_parts else state_found
                else:
                    loc_parts = [p for p in parts[1:] if p.upper() not in [c[0] for c in COUNTRY_LIST]]
                    if loc_parts:
                        city_state = ", ".join(loc_parts)
        else:
            # Check if trailing part matches a known venue (e.g. "Arena UK")
            last_part_u = parts[-1].upper()
            for v_key, (v_city, v_country, v_disc) in KNOWN_HC_VENUES.items():
                if v_key == last_part_u or v_key in last_part_u:
                    title = parts[0]
                    if not city_state:
                        city_state = v_city
                    if not country:
                        country = v_country
                    if v_disc:
                        discipline = normalize_discipline(v_disc)
                    break

    return title, city_state, country, discipline


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _parse_hc_dates(raw_text: str, default_year: int) -> Tuple[Optional[date], Optional[date]]:
    clean = _clean_text(raw_text)
    if not clean:
        return None, None

    # Handle multiple hyphens or empty template tokens: "21 Oct 2026 - - 25 Oct 2026"
    parts = [p.strip() for p in re.split(r"\s*[-–]+\s*", clean) if p.strip()]
    if len(parts) >= 2:
        d1 = dateparser.parse(parts[0], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
        d2 = dateparser.parse(parts[1], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
        if d1 and d2:
            return d1.date(), d2.date()
        elif d1:
            return d1.date(), d1.date()
    elif len(parts) == 1:
        d = dateparser.parse(parts[0], settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
        if d:
            return d.date(), d.date()

    d = dateparser.parse(clean, settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
    if d:
        return d.date(), d.date()

    return None, None


def scrape_horseandcountry(window_start: date, window_end: date) -> List[LivestreamEvent]:
    events: List[LivestreamEvent] = []
    seen_urls: Set[str] = set()

    months_to_fetch = {
        f"{window_start.year}-{window_start.month:02d}",
        f"{window_end.year}-{window_end.month:02d}",
    }

    # Method 1: Direct JSON API endpoint (instant, structured, avoids DOM hydration & cookie blockers)
    try:
        import json
        import urllib.request

        print(f"[Horse&Country] Fetching events from live events API ...")
        for yyyy_mm in sorted(months_to_fetch):
            api_url = f"{BASE_URL}/en-us/liveevents/filter?search=&disciplines=&countries=&associations=&month={yyyy_mm}&viewevent=liveevent"
            req = urllib.request.Request(api_url, headers=REQUEST_HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    raw_events = data.get("events", [])
                    for item in raw_events:
                        name = _clean_text(item.get("name", ""))
                        if not name or len(name) < 3:
                            continue

                        event_url = item.get("link", "").strip() or URL
                        if event_url in seen_urls:
                            continue

                        raw_disc = normalize_discipline(_clean_text(item.get("disciplines", "") or "English"))

                        s_str = item.get("start_date", "").strip()
                        e_str = item.get("end_date", "").strip() or s_str

                        d1 = dateparser.parse(s_str, settings={"RELATIVE_BASE": datetime(window_start.year, 1, 1)})
                        d2 = dateparser.parse(e_str, settings={"RELATIVE_BASE": datetime(window_start.year, 1, 1)})
                        if not d1 or not d2:
                            continue

                        start_d = d1.date()
                        end_d = d2.date()

                        if (start_d <= window_end) and (end_d >= window_start):
                            seen_urls.add(event_url)
                            clean_name, city_state, country, disc = parse_hc_event_metadata(name, raw_disc)
                            city_state, country = normalize_location(city_state, country)

                            ev = LivestreamEvent(
                                event_name=clean_name,
                                start_date=start_d,
                                end_date=end_d,
                                city_state=city_state,
                                country=country,
                                discipline=disc,
                                event_details=event_url,
                                source_site="Horse & Country",
                            )
                            events.append(ev)
                            print(f"  [+] [Horse&Country] {ev.event_name} | {ev.format_dates()} ({city_state}, {country}) [{disc}]")

        return events

    except Exception as api_err:
        print(f"[Horse&Country] API query error ({api_err}); falling back to browser automation...")

    # Method 2: Fallback to Playwright browser automation
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-dev-shm-usage"]
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=REQUEST_HEADERS["User-Agent"]
        )
        page = context.new_page()

        print(f"[Horse&Country] Loading {URL} via browser...")
        try:
            page.goto(URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3000)

            # Dismiss Cookiebot/OneTrust if present
            for btn in ("button:has-text('Accept')", "button:has-text('Allow All')", "#onetrust-accept-btn-handler", "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll"):
                if page.locator(btn).count() > 0 and page.locator(btn).first.is_visible():
                    try:
                        page.locator(btn).first.click(timeout=2000)
                        page.wait_for_timeout(500)
                        break
                    except Exception:
                        pass

            for yyyy_mm in sorted(months_to_fetch):
                print(f"[Horse&Country] Selecting month: {yyyy_mm} ...")
                # Look for the month card in the carousel
                month_selector = f"div[data-value='{yyyy_mm}']"
                month_btn = page.locator(month_selector).first

                if month_btn.count() > 0:
                    try:
                        month_btn.scroll_into_view_if_needed(timeout=2000)
                        month_btn.click(force=True)
                        page.wait_for_timeout(2000)
                    except Exception:
                        pass

                # Parse the rendered DOM cards, decomposing template tags first
                soup = BeautifulSoup(page.content(), "html.parser")
                for t in soup.find_all("template"):
                    t.decompose()

                cards = soup.select("div.p-4.text-white, div.text-white, div[class*='text-white']")

                for card in cards:
                    title_elem = card.select_one("a h3[x-text='event.name'], h3, a[href*='/live/'] h3")
                    if not title_elem:
                        continue

                    name = _clean_text(title_elem.get_text())
                    if not name or len(name) < 3:
                        continue

                    # Direct link
                    link_elem = card.select_one("a[href]")
                    href = link_elem.get("href", "") if link_elem else ""
                    event_url = urljoin(BASE_URL, href) if href else URL

                    if event_url in seen_urls:
                        continue

                    # Discipline
                    disc_elem = card.select_one("p[x-text='event.disciplines'], p.text-base")
                    discipline = normalize_discipline(_clean_text(disc_elem.get_text()) if disc_elem else "English")

                    # Dates
                    date_p = card.select_one("p.text-xs, p[class*='text-xs']")
                    raw_date = _clean_text(date_p.get_text()) if date_p else ""
                    start_d, end_d = _parse_hc_dates(raw_date, window_start.year)
                    if not start_d or not end_d:
                        continue

                    # Overlap check: [start_d, end_d] intersects [window_start, window_end]
                    if (start_d <= window_end) and (end_d >= window_start):
                        seen_urls.add(event_url)
                        clean_name, city_state, country, disc = parse_hc_event_metadata(name, discipline)
                        city_state, country = normalize_location(city_state, country)

                        ev = LivestreamEvent(
                            event_name=clean_name,
                            start_date=start_d,
                            end_date=end_d,
                            city_state=city_state,
                            country=country,
                            discipline=disc,
                            event_details=event_url,
                            source_site="Horse & Country",
                        )
                        events.append(ev)
                        print(f"  [+] [Horse&Country] {ev.event_name} | {ev.format_dates()} ({city_state}, {country}) [{disc}]")

        except Exception as e:
            print(f"[Horse&Country] Error scraping live events: {e}")
        finally:
            browser.close()

    return events


if __name__ == "__main__":
    import csv
    from schema import CSV_COLUMNS

    test_mon = date(2026, 8, 31)
    test_sun = date(2026, 9, 6)

    print(f"=== Standalone Horse & Country Test ({test_mon} -> {test_sun}) ===")
    results = scrape_horseandcountry(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_horseandcountry.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[✔] Results written to {test_csv}")