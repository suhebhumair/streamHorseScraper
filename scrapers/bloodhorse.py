"""
scrapers/bloodhorse.py

Scrapes BloodHorse stakes calendar with interactive human verification:
1. Launches headed Chromium window.
2. Operator solves any Cloudflare/verification prompt.
3. Once table is present, extracts DOM, saves cookies, closes browser, and formats events.
"""

import os
import re
from datetime import date, datetime
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import dateparser
from playwright.sync_api import sync_playwright

from schema import LivestreamEvent

BASE_URL = "https://www.bloodhorse.com"
URL = f"{BASE_URL}/horse-racing/thoroughbred-racing/stakes-calendar"
SESSION_FILE = ".bh_session.json"

TRACK_DIRECTORY = {
    "SARATOGA": ("Saratoga Springs, NY", "USA"),
    "DEL MAR": ("Del Mar, CA", "USA"),
    "KENTUCKY DOWNS": ("Franklin, KY", "USA"),
    "COLONIAL DOWNS": ("New Kent, VA", "USA"),
    "CANTERBURY PARK": ("Shakopee, MN", "USA"),
    "CANTERBURY": ("Shakopee, MN", "USA"),
    "MONMOUTH PARK": ("Oceanport, NJ", "USA"),
    "MONMOUTH": ("Oceanport, NJ", "USA"),
    "GULFSTREAM PARK": ("Hallandale Beach, FL", "USA"),
    "GULFSTREAM": ("Hallandale Beach, FL", "USA"),
    "EMERALD DOWNS": ("Auburn, WA", "USA"),
    "EMERALD": ("Auburn, WA", "USA"),
    "THISTLEDOWN": ("North Randall, OH", "USA"),
    "EVANGELINE DOWNS": ("Opelousas, LA", "USA"),
    "EVANGELINE": ("Opelousas, LA", "USA"),
    "WOODBINE": ("Toronto, ON", "Canada"),
    "HAYDOCK": ("Haydock", "UK"),
    "KEMPTON PARK": ("Sunbury-on-Thames", "UK"),
    "KEMPTON": ("Sunbury-on-Thames", "UK"),
    "SEOUL": ("Seoul", "South Korea"),
    "JAPAN RACING ASSOCIATION": ("Tokyo", "Japan"),
    "JRA": ("Tokyo", "Japan"),
    "TOKYO": ("Tokyo", "Japan"),
    "CHURCHILL DOWNS": ("Louisville, KY", "USA"),
    "CHURCHILL": ("Louisville, KY", "USA"),
    "BELMONT PARK": ("Elmont, NY", "USA"),
    "BELMONT": ("Elmont, NY", "USA"),
    "BEL": ("Elmont, NY", "USA"),
    "SANTA ANITA": ("Arcadia, CA", "USA"),
    "KEENELAND": ("Lexington, KY", "USA"),
    "AQUEDUCT": ("Ozone Park, NY", "USA"),
    "AQU": ("Ozone Park, NY", "USA"),
    "PIMLICO": ("Baltimore, MD", "USA"),
    "LAUREL PARK": ("Laurel, MD", "USA"),
    "OAKLAWN": ("Hot Springs, AR", "USA"),
    "LOS ALAMITOS": ("Los Alamitos, CA", "USA"),
    "LRC": ("Los Alamitos, CA", "USA"),
    "GOLDEN GATE": ("Berkeley, CA", "USA"),
    "PARX RACING": ("Bensalem, PA", "USA"),
    "PARX": ("Bensalem, PA", "USA"),
    "PENN NATIONAL": ("Grantville, PA", "USA"),
    "TAMPA BAY": ("Tampa, FL", "USA"),
    "TURFWAY PARK": ("Florence, KY", "USA"),
    "HAWTHORNE": ("Stickney, IL", "USA"),
    "LONE STAR PARK": ("Grand Prairie, TX", "USA"),
    "SAM HOUSTON": ("Houston, TX", "USA"),
    "REMINGTON PARK": ("Oklahoma City, OK", "USA"),
    "SUNLAND PARK": ("Sunland Park, NM", "USA"),
    "CHARLES TOWN": ("Charles Town, WV", "USA"),
    "MOUNTAINEER": ("New Cumberland, WV", "USA"),
    "DELTA DOWNS": ("Vinton, LA", "USA"),
    "LOUISIANA DOWNS": ("Bossier City, LA", "USA"),
    "INDIANA GRAND": ("Shelbyville, IN", "USA"),
    "HORSESHOE INDIANAPOLIS": ("Shelbyville, IN", "USA"),
    "PRESQUE ISLE DOWNS": ("Erie, PA", "USA"),
    "FINGER LAKES": ("Farmington, NY", "USA"),
    "PRAIRIE MEADOWS": ("Altoona, IA", "USA"),
    "BELTERRA PARK": ("Cincinnati, OH", "USA"),
    "MAHONING VALLEY": ("Youngstown, OH", "USA"),
    "ELLIS PARK": ("Henderson, KY", "USA"),
}


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _resolve_track_and_country(track_title: str, track_href: str) -> Tuple[str, str]:
    t_upper = track_title.upper()
    for key, (city_state, country) in TRACK_DIRECTORY.items():
        if key == t_upper or key in t_upper:
            return city_state, country

    href_match = re.search(r"/by-trackid/([a-z]{3})/", track_href.lower())
    country = "USA"
    if href_match:
        c_code = href_match.group(1)
        if c_code == "can":
            country = "Canada"
        elif c_code in ("gbr", "uk"):
            country = "UK"
        elif c_code == "jpn":
            country = "Japan"
        elif c_code == "kor":
            country = "South Korea"

    return track_title or "USA", country


def _parse_bh_date(raw_text: str, default_year: int) -> Optional[date]:
    clean = _clean_text(raw_text)
    if not clean:
        return None

    for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(clean, fmt).date()
        except ValueError:
            continue

    clean_with_year = f"{clean}, {default_year}"
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(clean_with_year, fmt).date()
        except ValueError:
            continue

    d = dateparser.parse(clean, settings={"RELATIVE_BASE": datetime(default_year, 1, 1)})
    return d.date() if d else None


def scrape_bloodhorse(window_start: date, window_end: date) -> List[LivestreamEvent]:
    events: List[LivestreamEvent] = []
    seen: Set[Tuple[str, date]] = set()

    html_content = ""

    with sync_playwright() as p:
        # 1. Launch in HEADED mode so you can solve any verification
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
        )

        context_kwargs = {
            "viewport": {"width": 1440, "height": 900},
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }
        if os.path.exists(SESSION_FILE):
            context_kwargs["storage_state"] = SESSION_FILE

        context = browser.new_context(**context_kwargs)
        page = context.new_page()

        print(f"[BloodHorse] Opening browser to {URL} ...")
        print("[!] Complete the verification in the popup window if prompted.")

        page.goto(URL, wait_until="domcontentloaded", timeout=60000)

        # 2. Wait up to 2 minutes for you to complete the challenge and the table to render
        try:
            page.wait_for_selector("table tr", timeout=120000)
            print("[✔] Table detected! Saving session and capturing HTML...")
            page.wait_for_timeout(2000)
            context.storage_state(path=SESSION_FILE)
            html_content = page.content()
        except Exception as e:
            print(f"[!] Timed out waiting for table: {e}")
            html_content = page.content()
        finally:
            browser.close()

    if not html_content:
        return events

    # 3. Parse table rows from the captured HTML
    soup = BeautifulSoup(html_content, "html.parser")
    rows = soup.select("table tbody tr, table tr")
    print(f"[BloodHorse] Scanned {len(rows)} table rows in DOM.")

    current_subhead_date: Optional[date] = None

    for row in rows:
        # Date subheader (<tr class="table-subhead"><th ...>September 4, 2026</th></tr>)
        th_elem = row.select_one("th")
        if th_elem:
            raw_th = _clean_text(th_elem.get_text())
            parsed_d = _parse_bh_date(raw_th, window_start.year)
            if parsed_d:
                current_subhead_date = parsed_d
            continue

        # Race title
        race_td = row.select_one("td.race-name")
        if not race_td:
            continue
        name = _clean_text(race_td.get_text())
        if not name:
            continue

        # Track
        track_a = row.select_one("a[href*='/racetracks/by-trackid/']")
        track_title = track_a.get("title", "") if track_a else ""
        track_href = track_a.get("href", "") if track_a else ""
        if not track_title and track_a:
            track_title = _clean_text(track_a.get_text())

        city_state, country = _resolve_track_and_country(track_title, track_href)

        # Row date fallback (e.g. <td>Sep 5</td>)
        event_date: Optional[date] = current_subhead_date
        tds = row.select("td")
        if len(tds) >= 3:
            cell_date_text = _clean_text(tds[2].get_text())
            cell_d = _parse_bh_date(cell_date_text, window_start.year)
            if cell_d:
                event_date = cell_d

        if not event_date:
            continue

        # Filter strictly for target week
        if window_start <= event_date <= window_end:
            dedupe_key = (name.upper(), event_date)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            race_link = race_td.select_one("a[href]")
            event_url = URL
            if race_link and race_link.get("href"):
                href = race_link["href"]
                event_url = urljoin(BASE_URL, href) if href.startswith("/") else href

            ev = LivestreamEvent(
                event_name=name,
                start_date=event_date,
                end_date=event_date,
                city_state=city_state,
                country=country,
                discipline="Racing",
                event_details=event_url,
                source_site="BloodHorse",
            )
            events.append(ev)
            print(f"  [+] [BloodHorse] {ev.event_name} | {ev.format_dates()} ({city_state}, {country})")

    return events


if __name__ == "__main__":
    import csv
    from schema import CSV_COLUMNS

    test_mon = date(2026, 8, 31)
    test_sun = date(2026, 9, 6)

    print(f"=== Standalone BloodHorse Test ({test_mon} -> {test_sun}) ===")
    results = scrape_bloodhorse(test_mon, test_sun)
    print(f"\nCaptured {len(results)} events.")

    test_csv = "test_bloodhorse.csv"
    with open(test_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for ev in results:
            writer.writerow(ev.to_csv_row())

    print(f"[✔] Results written to {test_csv}")