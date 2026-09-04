"""
schema.py
Standardized data schema, date helpers, and CSV serialization.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict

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
            "EVENT NAME": self.event_name.strip(),
            "DATES": self.format_dates(),
            "CITY & STATE": self.city_state.strip(),
            "COUNTRY": self.country.strip(),
            "DISCIPLINE": self.discipline.strip(),
            "EVENT DETAILS": self.event_details.strip(),
        }