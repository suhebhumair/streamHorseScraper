"""
docx_formatter.py

Automates formatting scraped equestrian livestream data into the "Horse World Now" Word (.docx) standard:
LIVESTREAMS
NAME OF EVENT | 📍 City, State, Country | 📅 Dates | 🎥 Channel Hyperlink

Handles proper OpenXML hyperlinks, location deduplication, channel identification,
and collision/lock-safe saving into week-specific folders under results/.
"""

import csv
import os
import re
from datetime import date
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import quote, urlsplit, urlunsplit

import docx
from docx.shared import Inches, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE

from schema import CSV_COLUMNS, LivestreamEvent, get_week_window, sheet_tab_name


def safe_url(url: str) -> str:
    """Encodes special characters and spaces in URLs to ensure valid OpenXML relationships."""
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        path = quote(parts.path)
        return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))
    except Exception:
        return url


def add_hyperlink(paragraph, url: str, text: str, color: str = "0000ff", underline: bool = True):
    """
    Appends a clickable, styled external hyperlink to a python-docx paragraph.
    Uses 0000ff blue and single underline to match HWN LIVESTREAMS.docx standard.
    """
    clean_url = safe_url(url)
    if not clean_url:
        paragraph.add_run(text)
        return

    part = paragraph.part
    r_id = part.relate_to(clean_url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")

    if color:
        c = OxmlElement("w:color")
        c.set(qn("w:val"), color)
        rPr.append(c)

    if underline:
        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        rPr.append(u)

    new_run.append(rPr)
    new_run.text = text
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def get_channel_label(url: str, source_site: str = "") -> str:
    """
    Maps destination URL and source site to one of the six standard platform labels:
    US Polo, ProRodeo, ClipMyHorse, Horse & Country, BloodHorse, or PoloLine.
    """
    u = (url or "").lower()
    s = (source_site or "").lower()

    if "uspolo" in u or "us polo" in s or "uspa" in u:
        return "US Polo"
    if "prorodeo" in u or "pro rodeo" in s or "prorodeo" in s:
        return "ProRodeo"
    if "clipmyhorse" in u or "clipmyhorse" in s:
        return "ClipMyHorse"
    if "horseandcountry" in u or "horse & country" in s or "h&c" in s:
        return "Horse & Country"
    if "bloodhorse" in u or "bloodhorse" in s:
        return "BloodHorse"
    if "pololine" in u or "pololine" in s:
        return "PoloLine"

    return source_site or "Event Details"


def format_location(city_state: str, country: str) -> str:
    """
    Formats 'City, State, Country' string cleanly.
    Avoids duplicating country if city_state already ends with ', Country' or equals country.
    """
    cs = (city_state or "").strip().rstrip(",")
    c = (country or "").strip()
    if cs and c:
        if cs.upper() == c.upper() or cs.upper().endswith(f", {c.upper()}"):
            return cs
        return f"{cs}, {c}"
    return cs or c or ""


def export_events_to_docx(
    events: Union[List[LivestreamEvent], List[Dict[str, str]]],
    output_docx_path: str,
    title: str = "LIVESTREAMS",
) -> Tuple[str, Optional[str]]:
    """
    Generates a Word (.docx) document matching HWN LIVESTREAMS.docx EXACTLY:
    - 1-inch margins
    - LIVESTREAMS<tab> bold title
    - 10pt space before, 5pt space after per event
    - EVENT NAME | 📍 City, State, Country | 📅 Dates | 🎥 [Hyperlink]
    - Hyperlinks in #0000ff blue with single underline

    Handles PermissionError fallback if the document is currently open in Word.
    Returns (actual_saved_path, warning_message_if_any).
    """
    doc = docx.Document()

    # 1.0 inch page margins matching HWN LIVESTREAMS standard
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    # Header title: LIVESTREAMS<tab>
    title_p = doc.add_paragraph()
    r0 = title_p.add_run(title)
    r0.bold = True
    title_p.add_run("\t")

    # Event paragraphs
    for ev in events:
        if isinstance(ev, LivestreamEvent):
            name = ev.event_name.strip()
            loc = format_location(ev.city_state, ev.country)
            dates = ev.format_dates()
            url = ev.event_details.strip()
            source = ev.source_site
        else:
            name = (ev.get("EVENT NAME") or "").strip()
            loc = format_location(ev.get("CITY & STATE", ""), ev.get("COUNTRY", ""))
            dates = (ev.get("DATES") or "").strip()
            url = (ev.get("EVENT DETAILS") or "").strip()
            source = ev.get("SOURCE SITE", "")

        chan = get_channel_label(url, source)
        loc_part = f"📍 {loc}" if loc else "📍"

        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(5)

        # Paragraph-level character properties matching HWN LIVESTREAMS.docx
        pPr = p._p.get_or_add_pPr()
        pPr_rPr = OxmlElement("w:rPr")
        c = OxmlElement("w:color")
        c.set(qn("w:val"), "0000ff")
        pPr_rPr.append(c)
        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        pPr_rPr.append(u)
        pPr.append(pPr_rPr)

        prefix = f"{name} | {loc_part} | 📅 {dates} | 🎥 "
        p.add_run(prefix)

        add_hyperlink(p, url, chan, color="0000ff", underline=True)

    # Safe save with collision / permission handling
    try:
        doc.save(output_docx_path)
        return output_docx_path, None
    except PermissionError:
        base, ext = os.path.splitext(output_docx_path)
        counter = 1
        while True:
            candidate = f"{base} ({counter}){ext}"
            try:
                doc.save(candidate)
                warn_msg = (
                    f"Warning: '{os.path.basename(output_docx_path)}' is currently open in Microsoft Word and is locked.\n"
                    f"Saved formatted Word document to '{os.path.basename(candidate)}' instead."
                )
                return candidate, warn_msg
            except PermissionError:
                counter += 1


def export_csv_to_docx(csv_path: str, output_docx_path: Optional[str] = None) -> Tuple[str, Optional[str]]:
    """Converts an existing CSV file into a formatted Word (.docx) document."""
    if not output_docx_path:
        base, _ = os.path.splitext(csv_path)
        output_docx_path = f"{base}.docx"

    with open(csv_path, mode="r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    return export_events_to_docx(rows, output_docx_path)


def save_pipeline_results(
    events: List[LivestreamEvent],
    anchor: date,
    base_results_dir: str = "results",
) -> Tuple[str, str, str, Optional[str]]:
    """
    Saves scraped events into the organized results folder hierarchy:
    results/
      Week of M-DD-YY/
        Week_of_M-DD-YY.csv
        Week_of_M-DD-YY.docx

    Returns (actual_csv_path, actual_docx_path, week_folder_path, warning_message_if_any).
    """
    window_start, _ = get_week_window(anchor)
    tab_name = sheet_tab_name(window_start)  # e.g. "Week of 9/21/26"

    # Week folder: "Week of 9-21-26"
    folder_name = tab_name.replace("/", "-")
    target_dir = os.path.join(base_results_dir, folder_name)
    os.makedirs(target_dir, exist_ok=True)

    # Base file name: "Week_of_9-21-26"
    base_name = tab_name.replace(" ", "_").replace("/", "-")
    base_csv = os.path.join(target_dir, f"{base_name}.csv")
    base_docx = os.path.join(target_dir, f"{base_name}.docx")

    # 1. Save CSV
    saved_csv = base_csv
    csv_warn = None
    try:
        with open(base_csv, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, quoting=csv.QUOTE_MINIMAL)
            writer.writeheader()
            for ev in events:
                writer.writerow(ev.to_csv_row())
    except PermissionError:
        counter = 1
        while True:
            candidate = os.path.join(target_dir, f"{base_name} ({counter}).csv")
            try:
                with open(candidate, mode="w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, quoting=csv.QUOTE_MINIMAL)
                    writer.writeheader()
                    for ev in events:
                        writer.writerow(ev.to_csv_row())
                saved_csv = candidate
                csv_warn = (
                    f"Warning: '{os.path.basename(base_csv)}' is open in Excel and locked.\n"
                    f"Saved CSV to '{os.path.basename(candidate)}' instead."
                )
                break
            except PermissionError:
                counter += 1

    # 2. Save DOCX
    saved_docx, docx_warn = export_events_to_docx(events, base_docx)

    combined_warn = None
    if csv_warn and docx_warn:
        combined_warn = f"{csv_warn}\n{docx_warn}"
    elif csv_warn:
        combined_warn = csv_warn
    elif docx_warn:
        combined_warn = docx_warn

    return saved_csv, saved_docx, target_dir, combined_warn
