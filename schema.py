"""
schema.py
Standardized data schema, date helpers, and CSV serialization.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Tuple

CSV_COLUMNS = [
    "EVENT NAME",
    "DATES",
    "CITY & STATE",
    "COUNTRY",
    "DISCIPLINE",
    "EVENT DETAILS",
]

CANADIAN_PROVINCES = (
    "AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT",
    "ALBERTA", "BRITISH COLUMBIA", "ONTARIO", "QUEBEC", "CALGARY"
)

US_STATES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA",
    "COLORADO": "CO", "CONNECTICUT": "CT", "DELAWARE": "DE", "FLORIDA": "FL", "GEORGIA": "GA",
    "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA",
    "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
    "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS",
    "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV", "NEW HAMPSHIRE": "NH",
    "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY", "NORTH CAROLINA": "NC",
    "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR", "PENNSYLVANIA": "PA",
    "RHODE ISLAND": "RI", "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD", "TENNESSEE": "TN",
    "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA", "WASHINGTON": "WA",
    "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
}

# Mapping for prominent equestrian venues that appear bare as city strings
KNOWN_VENUES: Dict[str, Tuple[str, str]] = {
    # Prominent US & Canadian Venues
    "KENTUCKY HORSE PARK": ("Lexington, KY", "USA"),
    "WEC OCALA": ("WEC Ocala, FL", "USA"),
    "WORLD EQUESTRIAN CENTER - OCALA": ("WEC Ocala, FL", "USA"),
    "WORLD EQUESTRIAN CENTER OCALA": ("WEC Ocala, FL", "USA"),
    "STABLE VIEW": ("Stable View, Aiken, South Carolina", "USA"),
    "ALBUQUERQUE": ("Albuquerque, NM", "USA"),
    "UPPER MALBORO, MD": ("Upper Marlboro, MD", "USA"),
    "UPPER MALBORO": ("Upper Marlboro, MD", "USA"),
    "CAPITAL CHALLENGE": ("Upper Marlboro, MD", "USA"),
    # UK Racecourses & Facilities
    "ASCOT": ("Ascot", "UK"),
    "NEWMARKET": ("Newmarket", "UK"),
    "YORK": ("York", "UK"),
    "CHELTENHAM": ("Cheltenham", "UK"),
    "AINTREE": ("Liverpool", "UK"),
    "EPSOM": ("Epsom", "UK"),
    "EPSOM DOWNS": ("Epsom", "UK"),
    "GOODWOOD": ("Chichester", "UK"),
    "DONCASTER": ("Doncaster", "UK"),
    "SANDOWN": ("Esher", "UK"),
    "SANDOWN PARK": ("Esher", "UK"),
    "NEWBURY": ("Newbury", "UK"),
    "CHESTER": ("Chester", "UK"),
    "HAYDOCK": ("Haydock", "UK"),
    "KEMPTON": ("Sunbury-on-Thames", "UK"),
    "KEMPTON PARK": ("Sunbury-on-Thames", "UK"),
    "BLENHEIM PALACE": ("Blenheim, Oxfordshire", "UK"),
    "ADDINGTON EQUESTRIAN": ("Addington Equestrian, Buckinghamshire", "UK"),
    "ARENA UK": ("Arena UK", "UK"),
    # Ireland & Europe
    "CURRAGH": ("Kildare", "Ireland"),
    "THE CURRAGH": ("Kildare", "Ireland"),
    "LEOPARDSTOWN": ("Dublin", "Ireland"),
    "LONGCHAMP": ("Paris", "France"),
    "PARISLONGCHAMP": ("Paris", "France"),
    "POLO CLUB DE CHANTILLY": ("Chantilly", "France"),
    "CHANTILLY": ("Chantilly", "France"),
    "ST.TROPEZ-GASSIN": ("St. Tropez-Gassin", "France"),
    "PFERDEZENTRUM STADL-PAURA": ("Stadl-Paura", "Austria"),
    "ORNAGO - SCUDERIE DELLA MALASPINA": ("Ornago", "Italy"),
    # South America
    "ROSARIO": ("Rosario", "Argentina"),
    "LA ESCONDIDA": ("Rosario", "Argentina"),
    "SAN ISIDRO": ("San Isidro", "Argentina"),
    "BUENOS AIRES": ("Buenos Aires", "Argentina"),
    # Other International
    "ROYAL PAHANG": ("Pahang", "Malaysia"),
    "QSEC": ("Caboolture, QLD", "Australia"),
    "QSEC, QLD": ("Caboolture, QLD", "Australia"),
}


def normalize_location(city_state: str, country: str, event_name: str = "") -> Tuple[str, str]:
    """Standardizes location strings to match human quality-controlled CSV reference."""
    loc = (city_state or "").strip()
    c = (country or "").strip()

    # 1. Correct known typos: "Upper Malboro" -> "Upper Marlboro"
    loc = re.sub(r"\bUpper\s+Malboro\b", "Upper Marlboro", loc, flags=re.IGNORECASE)

    loc_upper = loc.upper()

    # 2. Check exact venue lookup
    if loc_upper in KNOWN_VENUES:
        mapped_loc, mapped_c = KNOWN_VENUES[loc_upper]
        return mapped_loc, mapped_c or c

    # 3. Handle Country-as-City inversion (e.g. City='Argentina', Country='Germany')
    if loc_upper in ("ARGENTINA", "ARGENTINE"):
        c = "Argentina"
        if "ROSARIO" in event_name.upper() or "ESCONDIDA" in event_name.upper():
            loc = "Rosario"
        else:
            loc = "Buenos Aires"
        return loc, c

    if ("ROSARIO" in event_name.upper() or "ESCONDIDA" in event_name.upper()) and c in ("Germany", "USA", ""):
        return "Rosario", "Argentina"

    # 4. Clean parenthetical redundant venue/area: "Williamsburg, MI (Traverse City)" -> "Williamsburg, MI"
    paren_match = re.match(r"^([A-Za-z\s\.\,]+,\s*[A-Z]{2})\s*\([^\)]+\)$", loc)
    if paren_match:
        loc = paren_match.group(1).strip()

    # 5. Convert full US state names to 2-letter codes: "Unionville, Pennsylvania" -> "Unionville, PA"
    for full_state, abbrev in US_STATES.items():
        pattern = rf",\s*{full_state}\b"
        if re.search(pattern, loc, flags=re.IGNORECASE):
            loc = re.sub(pattern, f", {abbrev}", loc, flags=re.IGNORECASE)
            c = "USA"
            break

    return loc, c


def get_week_window(anchor: date):
    monday = anchor - timedelta(days=anchor.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def sheet_tab_name(window_start: date) -> str:
    return f"Week of {window_start.month}/{window_start.day:02d}/{str(window_start.year)[2:]}"


@dataclass
class LivestreamEvent:
    event_name: str
    start_date: date
    end_date: date
    city_state: str
    country: str
    discipline: str
    event_details: str
    source_site: str

    def __post_init__(self):
        self.event_name = self.event_name.strip().upper()
        self.city_state, self.country = normalize_location(self.city_state, self.country, self.event_name)

    def format_dates(self) -> str:
        """Formats dates with full month names matching reference standard."""
        if self.start_date == self.end_date:
            return f"{self.start_date.strftime('%B')} {self.start_date.day}"
        if self.start_date.month == self.end_date.month:
            return f"{self.start_date.strftime('%B')} {self.start_date.day} - {self.end_date.day}"
        return f"{self.start_date.strftime('%B')} {self.start_date.day} - {self.end_date.strftime('%B')} {self.end_date.day}"

    def intersects(self, window_start: date, window_end: date) -> bool:
        return (self.start_date <= window_end) and (self.end_date >= window_start)

    def to_csv_row(self) -> Dict[str, str]:
        return {
            "EVENT NAME": self.event_name.strip().upper(),
            "DATES": self.format_dates(),
            "CITY & STATE": self.city_state.strip(),
            "COUNTRY": self.country.strip(),
            "DISCIPLINE": self.discipline.strip(),
            "EVENT DETAILS": self.event_details.strip(),
        }