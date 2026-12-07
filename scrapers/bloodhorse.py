"""
scrapers/bloodhorse.py

Scrapes BloodHorse stakes calendar with interactive human verification:
1. Launches headed Chromium window.
2. Operator solves any Cloudflare/verification prompt.
3. Once table is present, extracts DOM, saves cookies, closes browser, and formats events.
"""

import os
import re
import time
from datetime import date, datetime
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import dateparser
from playwright.sync_api import sync_playwright

from schema import LivestreamEvent, normalize_location
from core.utils import setup_console_encoding

setup_console_encoding()

BASE_URL = "https://www.bloodhorse.com"
URL = f"{BASE_URL}/horse-racing/thoroughbred-racing/stakes-calendar"
SESSION_FILE = ".bh_session.json"

TRACK_DIRECTORY = {
    # --- Official North American Racetracks (USA & Canada) ---
    "AQUEDUCT RACETRACK": ("Ozone Park, NY", "USA"),
    "AQUEDUCT": ("Ozone Park, NY", "USA"),
    "AQU": ("Ozone Park, NY", "USA"),
    "BELMONT AT THE BIG A": ("Ozone Park, NY", "USA"),
    "BELMONT PARK": ("Elmont, NY", "USA"),
    "BELMONT": ("Elmont, NY", "USA"),
    "BEL": ("Elmont, NY", "USA"),
    "ARAPAHOE PARK": ("Aurora, CO", "USA"),
    "ARAPAHOE": ("Aurora, CO", "USA"),
    "ASSINIBOIA DOWNS": ("Winnipeg, MB", "Canada"),
    "ASSINIBOIA": ("Winnipeg, MB", "Canada"),
    "BELTERRA PARK GAMING & ENTERTAINMENT CENTER": ("Cincinnati, OH", "USA"),
    "BELTERRA PARK": ("Cincinnati, OH", "USA"),
    "BELTERRA": ("Cincinnati, OH", "USA"),
    "CANTERBURY PARK": ("Shakopee, MN", "USA"),
    "CANTERBURY": ("Shakopee, MN", "USA"),
    "CENTURY MILE RACETRACK AND CASINO": ("Edmonton, AB", "Canada"),
    "CENTURY MILE": ("Edmonton, AB", "Canada"),
    "CENTURY DOWNS RACETRACK AND CASINO": ("Rocky View County, AB", "Canada"),
    "CENTURY DOWNS": ("Rocky View County, AB", "Canada"),
    "CHURCHILL DOWNS": ("Louisville, KY", "USA"),
    "CHURCHILL": ("Louisville, KY", "USA"),
    "COLONIAL DOWNS": ("New Kent, VA", "USA"),
    "COLONIAL": ("New Kent, VA", "USA"),
    "DEL MAR": ("Del Mar, CA", "USA"),
    "DELAWARE PARK": ("Wilmington, DE", "USA"),
    "DELAWARE": ("Wilmington, DE", "USA"),
    "DELTA DOWNS RACETRACK": ("Vinton, LA", "USA"),
    "DELTA DOWNS": ("Vinton, LA", "USA"),
    "DELTA": ("Vinton, LA", "USA"),
    "ELLIS PARK": ("Henderson, KY", "USA"),
    "ELLIS": ("Henderson, KY", "USA"),
    "EMERALD DOWNS": ("Auburn, WA", "USA"),
    "EMERALD": ("Auburn, WA", "USA"),
    "EVANGELINE DOWNS": ("Opelousas, LA", "USA"),
    "EVANGELINE": ("Opelousas, LA", "USA"),
    "FAIR GROUNDS RACE COURSE & SLOTS": ("New Orleans, LA", "USA"),
    "FAIR GROUNDS": ("New Orleans, LA", "USA"),
    "FAIRGROUNDS": ("New Orleans, LA", "USA"),
    "FAIRMOUNT PARK": ("Collinsville, IL", "USA"),
    "FAIRMOUNT": ("Collinsville, IL", "USA"),
    "FINGER LAKES": ("Farmington, NY", "USA"),
    "FONNER PARK": ("Grand Island, NE", "USA"),
    "FONNER": ("Grand Island, NE", "USA"),
    "FORT ERIE": ("Fort Erie, ON", "Canada"),
    "GULFSTREAM PARK": ("Hallandale Beach, FL", "USA"),
    "GULFSTREAM": ("Hallandale Beach, FL", "USA"),
    "HOLLYWOOD CASINO AT CHARLES TOWN RACES": ("Charles Town, WV", "USA"),
    "CHARLES TOWN": ("Charles Town, WV", "USA"),
    "HOLLYWOOD GAMING AT MAHONING VALLEY RACE COURSE": ("Youngstown, OH", "USA"),
    "MAHONING VALLEY": ("Youngstown, OH", "USA"),
    "MAHONING": ("Youngstown, OH", "USA"),
    "HORSEMEN'S PARK": ("Omaha, NE", "USA"),
    "HORSEMENS PARK": ("Omaha, NE", "USA"),
    "HORSESHOE INDIANAPOLIS": ("Shelbyville, IN", "USA"),
    "INDIANA GRAND": ("Shelbyville, IN", "USA"),
    "KEENELAND": ("Lexington, KY", "USA"),
    "KENTUCKY DOWNS": ("Franklin, KY", "USA"),
    "LAUREL PARK": ("Laurel, MD", "USA"),
    "LAUREL": ("Laurel, MD", "USA"),
    "LONE STAR PARK": ("Grand Prairie, TX", "USA"),
    "LONE STAR": ("Grand Prairie, TX", "USA"),
    "LOS ALAMITOS RACE COURSE": ("Los Alamitos, CA", "USA"),
    "LOS ALAMITOS": ("Los Alamitos, CA", "USA"),
    "LRC": ("Los Alamitos, CA", "USA"),
    "LOUISIANA DOWNS": ("Bossier City, LA", "USA"),
    "MONMOUTH PARK": ("Oceanport, NJ", "USA"),
    "MONMOUTH": ("Oceanport, NJ", "USA"),
    "MOUNTAINEER CASINO RACETRACK & RESORT": ("New Cumberland, WV", "USA"),
    "MOUNTAINEER": ("New Cumberland, WV", "USA"),
    "OAKLAWN PARK": ("Hot Springs, AR", "USA"),
    "OAKLAWN": ("Hot Springs, AR", "USA"),
    "PARX RACING": ("Bensalem, PA", "USA"),
    "PARX": ("Bensalem, PA", "USA"),
    "PENN NATIONAL RACE COURSE": ("Grantville, PA", "USA"),
    "PENN NATIONAL": ("Grantville, PA", "USA"),
    "PIMLICO RACE COURSE": ("Baltimore, MD", "USA"),
    "PIMLICO": ("Baltimore, MD", "USA"),
    "PRAIRIE MEADOWS": ("Altoona, IA", "USA"),
    "PRESQUE ISLE DOWNS": ("Erie, PA", "USA"),
    "PRESQUE ISLE": ("Erie, PA", "USA"),
    "REMINGTON PARK": ("Oklahoma City, OK", "USA"),
    "REMINGTON": ("Oklahoma City, OK", "USA"),
    "SAM HOUSTON RACE PARK": ("Houston, TX", "USA"),
    "SAM HOUSTON": ("Houston, TX", "USA"),
    "SANTA ANITA PARK": ("Arcadia, CA", "USA"),
    "SANTA ANITA": ("Arcadia, CA", "USA"),
    "SARATOGA RACE COURSE": ("Saratoga Springs, NY", "USA"),
    "SARATOGA": ("Saratoga Springs, NY", "USA"),
    "SUNLAND PARK": ("Sunland Park, NM", "USA"),
    "SUNLAND": ("Sunland Park, NM", "USA"),
    "TAMPA BAY DOWNS": ("Tampa, FL", "USA"),
    "TAMPA BAY": ("Tampa, FL", "USA"),
    "THE DOWNS AT ALBUQUERQUE": ("Albuquerque, NM", "USA"),
    "ALBUQUERQUE": ("Albuquerque, NM", "USA"),
    "THISTLEDOWN": ("North Randall, OH", "USA"),
    "TURF PARADISE": ("Phoenix, AZ", "USA"),
    "TURFWAY PARK": ("Florence, KY", "USA"),
    "TURFWAY": ("Florence, KY", "USA"),
    "HAWTHORNE": ("Stickney, IL", "USA"),
    "WILL ROGERS DOWNS": ("Claremore, OK", "USA"),
    "WILL ROGERS": ("Claremore, OK", "USA"),
    "WOODBINE": ("Toronto, ON", "Canada"),
    "ZIA PARK": ("Hobbs, NM", "USA"),
    "ZIA": ("Hobbs, NM", "USA"),
    "GOLDEN GATE": ("Berkeley, CA", "USA"),
    # --- Major UK Racetracks ---
    "ASCOT": ("Ascot", "UK"),
    "NEWMARKET": ("Newmarket", "UK"),
    "YORK": ("York", "UK"),
    "CHELTENHAM": ("Cheltenham", "UK"),
    "AINTREE": ("Liverpool", "UK"),
    "EPSOM DOWNS": ("Epsom", "UK"),
    "EPSOM": ("Epsom", "UK"),
    "GOODWOOD": ("Chichester", "UK"),
    "DONCASTER": ("Doncaster", "UK"),
    "SANDOWN PARK": ("Esher", "UK"),
    "SANDOWN": ("Esher", "UK"),
    "NEWBURY": ("Newbury", "UK"),
    "CHESTER": ("Chester", "UK"),
    "HAYDOCK": ("Haydock", "UK"),
    "KEMPTON PARK": ("Sunbury-on-Thames", "UK"),
    "KEMPTON": ("Sunbury-on-Thames", "UK"),
    # --- Major Irish & European Racetracks ---
    "CURRAGH": ("Kildare", "Ireland"),
    "THE CURRAGH": ("Kildare", "Ireland"),
    "LEOPARDSTOWN": ("Dublin", "Ireland"),
    "LONGCHAMP": ("Paris", "France"),
    "PARISLONGCHAMP": ("Paris", "France"),
    "CHANTILLY": ("Chantilly", "France"),
    "DEAUVILLE": ("Deauville", "France"),
    "SAINT-CLOUD": ("Saint-Cloud", "France"),
    # --- Major Asian Racetracks ---
    "SEOUL": ("Seoul", "South Korea"),
    "BUSAN": ("Busan", "South Korea"),
    "JAPAN RACING ASSOCIATION": ("Tokyo", "Japan"),
    "JRA": ("Tokyo", "Japan"),
    "TOKYO": ("Tokyo", "Japan"),
    "KYOTO": ("Kyoto", "Japan"),
    "HANSHIN": ("Takarazuka", "Japan"),
    "NAKAYAMA": ("Funabashi", "Japan"),
    "SHA TIN": ("Sha Tin", "Hong Kong"),
    "HAPPY VALLEY": ("Happy Valley", "Hong Kong"),
}

UK_TRACK_KEYWORDS = {
    "ASCOT", "NEWMARKET", "YORK", "CHELTENHAM", "AINTREE", "EPSOM",
    "GOODWOOD", "DONCASTER", "SANDOWN", "NEWBURY", "CHESTER", "HAYDOCK", "KEMPTON"
}


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _resolve_track_and_country(track_title: str, track_href: str) -> Tuple[str, str]:
    t_upper = track_title.upper()
    city_state = ""
    country = "USA"

    for key, (cs, ctry) in TRACK_DIRECTORY.items():
        if key == t_upper or key in t_upper:
            city_state, country = cs, ctry
            break

    if not city_state:
        # Check if title itself contains a UK track name
        if any(uk_k in t_upper for uk_k in UK_TRACK_KEYWORDS):
            country = "UK"
            city_state = track_title
        else:
            href_match = re.search(r"/by-trackid/([a-z]{3})/", track_href.lower())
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

            city_state = track_title or "USA"

    return normalize_location(city_state, country)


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


def parse_bloodhorse_html(html_content: str, window_start: date, window_end: date) -> List[LivestreamEvent]:
    """Parses captured BloodHorse stakes calendar HTML into LivestreamEvent items within the target window."""
    events: List[LivestreamEvent] = []
    seen: Set[Tuple[str, date]] = set()

    if not html_content:
        return events

    soup = BeautifulSoup(html_content, "html.parser")
    rows = soup.select("table.stakes-table tr") or soup.select("table tr")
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

        # Row date fallback (e.g. <td>Sep 5</td>); inherit year from subheader to handle Dec->Jan rollovers
        event_date: Optional[date] = current_subhead_date
        year_hint = current_subhead_date.year if current_subhead_date else window_start.year
        tds = row.select("td")
        if len(tds) >= 3:
            cell_date_text = _clean_text(tds[2].get_text())
            cell_d = _parse_bh_date(cell_date_text, year_hint)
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


def scrape_bloodhorse(window_start: date, window_end: date) -> List[LivestreamEvent]:
    html_content = ""

    with sync_playwright() as p:
        # 1. Launch in HEADED mode so you can solve any verification
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
        )

        context_kwargs = {"viewport": {"width": 1440, "height": 900}}
        if os.path.exists(SESSION_FILE):
            context_kwargs["storage_state"] = SESSION_FILE

        try:
            context = browser.new_context(**context_kwargs)
        except Exception:
            context_kwargs.pop("storage_state", None)
            context = browser.new_context(**context_kwargs)

        page = context.new_page()

        print(f"[BloodHorse] Opening browser to {URL} ...")
        print("[!] Complete the verification in the popup window if prompted.")

        try:
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)

            # 2. Poll up to 2 minutes so Incapsula redirects/reloads don't abort wait_for_selector
            deadline = time.monotonic() + 120.0
            found = False
            while time.monotonic() < deadline:
                if page.is_closed():
                    break
                try:
                    if page.locator("table.stakes-table td.race-name, table td.race-name").count() > 0:
                        found = True
                        break
                except Exception:
                    # Navigation / execution context reset during verification redirect; keep polling
                    pass
                try:
                    page.wait_for_timeout(500)
                except Exception:
                    time.sleep(0.5)

            if found:
                print("[✔] Table detected! Saving session and capturing HTML...")
                page.wait_for_timeout(1500)
                context.storage_state(path=SESSION_FILE)
            else:
                print("[!] Timed out waiting for stakes table.")

            if not page.is_closed():
                html_content = page.content()
        except Exception as e:
            print(f"[!] Error during BloodHorse browser capture: {e}")
            try:
                if not page.is_closed():
                    html_content = page.content()
            except Exception:
                pass
        finally:
            browser.close()

    return parse_bloodhorse_html(html_content, window_start, window_end)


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