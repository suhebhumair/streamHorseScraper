"""
main.py

Livestream Master Scraper - GUI & CLI Orchestrator.
- Launches an interactive desktop UI by default (or runs headless via --cli).
- Executes BloodHorse first so manual bot verification happens upfront.
- Sequentially processes US Polo, ClipMyHorse, ProRodeo, Pololine, and Horse & Country.
- Formats dates as full month names and aggregates output into a standardized CSV.
- Thread-safe and Windows cp1252/Unicode safe.
"""

import argparse
import codecs
import csv
from datetime import date, datetime, timedelta
import io
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from schema import CSV_COLUMNS, get_week_window, sheet_tab_name
from scrapers.bloodhorse import scrape_bloodhorse
from scrapers.clipmyhorse import scrape_clipmyhorse
from scrapers.horseandcountry import scrape_horseandcountry
from scrapers.pololine import scrape_pololine
from scrapers.prorodeo import scrape_prorodeo
from scrapers.uspolo import scrape_uspolo

# Force UTF-8 encoding across all standard console streams on Windows
if sys.platform == "win32":
    try:
        if sys.stdout:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if sys.stderr:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys, "__stdout__") and sys.__stdout__:
            sys.__stdout__.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys, "__stderr__") and sys.__stderr__:
            sys.__stderr__.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SCRAPER_ORDER = [
    ("bloodhorse", "BloodHorse (Racing)", scrape_bloodhorse),
    ("uspolo", "US Polo (Polo)", scrape_uspolo),
    ("clipmyhorse", "ClipMyHorse (English/All)", scrape_clipmyhorse),
    ("prorodeo", "ProRodeo (Western)", scrape_prorodeo),
    ("pololine", "Pololine (Polo)", scrape_pololine),
    ("horseandcountry", "Horse & Country (English)", scrape_horseandcountry),
]


class TextRedirector(io.StringIO):
    """Redirects stdout / print() safely to both the Tkinter UI and console."""
    def __init__(self, widget):
        super().__init__()
        self.widget = widget

    def write(self, str_val):
        # 1. Update Tkinter UI on the main thread (Tkinter handles full UTF-8 natively)
        try:
            self.widget.after(0, self._append_text, str_val)
        except Exception:
            pass

        # 2. Safely output to the underlying console without charmap/cp1252 crashes
        try:
            sys.__stdout__.write(str_val)
            sys.__stdout__.flush()
        except UnicodeEncodeError:
            encoding = sys.__stdout__.encoding or "utf-8"
            safe_text = str_val.encode(encoding, errors="replace").decode(encoding)
            sys.__stdout__.write(safe_text)
            sys.__stdout__.flush()
        except Exception:
            pass

    def _append_text(self, text):
        try:
            self.widget.insert("end", text)
            self.widget.see("end")
        except Exception:
            pass

    def flush(self):
        try:
            sys.__stdout__.flush()
        except Exception:
            pass


class ScraperApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Equestrian Livestream Master Scraper")
        self.geometry("1100x780")
        self.minsize(900, 620)

        # Default anchor date to Monday of the current week
        today = date.today()
        default_mon = today - timedelta(days=today.weekday())
        self.date_var = tk.StringVar(value=default_mon.strftime("%Y-%m-%d"))

        self.site_vars = {}
        for key, label, _ in SCRAPER_ORDER:
            self.site_vars[key] = tk.BooleanVar(value=True)

        self.last_csv_path = None
        self._build_ui()

        # Redirect standard output to UI text box
        sys.stdout = TextRedirector(self.log_text)

    def _build_ui(self):
        # 1. Config Header
        control_frame = ttk.LabelFrame(self, text=" Configuration & Schedule Window ", padding=12)
        control_frame.pack(fill="x", padx=14, pady=8)

        # Date Row
        date_box = ttk.Frame(control_frame)
        date_box.pack(fill="x", pady=4)
        ttk.Label(date_box, text="Anchor Date (YYYY-MM-DD):", font=("Segoe UI", 9, "bold")).pack(side="left", padx=5)
        ttk.Entry(date_box, textvariable=self.date_var, width=15).pack(side="left", padx=5)
        ttk.Button(date_box, text="Current Week", command=self._set_current_week).pack(side="left", padx=5)

        # Site Checkboxes
        sites_box = ttk.Frame(control_frame)
        sites_box.pack(fill="x", pady=6)
        ttk.Label(sites_box, text="Channels (BloodHorse executes first for verification):", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=5, pady=2)

        cb_grid = ttk.Frame(sites_box)
        cb_grid.pack(fill="x", padx=5)
        for i, (key, label, _) in enumerate(SCRAPER_ORDER):
            col = i % 3
            row = i // 3
            cb = ttk.Checkbutton(cb_grid, text=label, variable=self.site_vars[key])
            cb.grid(row=row, column=col, sticky="w", padx=10, pady=3)

        # Action Buttons
        btn_box = ttk.Frame(control_frame)
        btn_box.pack(fill="x", pady=8)
        self.run_btn = ttk.Button(btn_box, text="▶ Start Scraping Pipeline", command=self._start_pipeline)
        self.run_btn.pack(side="left", padx=5)

        self.open_btn = ttk.Button(btn_box, text="📁 Open Generated CSV", command=self._open_csv, state="disabled")
        self.open_btn.pack(side="left", padx=5)

        # 2. Main Notebook (Terminal + Treeview)
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=14, pady=6)

        # Tab 1: Terminal Log
        log_frame = ttk.Frame(notebook)
        notebook.add(log_frame, text=" Live Terminal Output ")

        self.log_text = tk.Text(log_frame, wrap="word", bg="#1E1E1E", fg="#D4D4D4", insertbackground="white", font=("Consolas", 10))
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        log_scroll.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=log_scroll.set)

        # Tab 2: Results Table Preview
        table_frame = ttk.Frame(notebook)
        notebook.add(table_frame, text=" Scraped Events Preview ")

        self.tree = ttk.Treeview(table_frame, columns=CSV_COLUMNS, show="headings", selectmode="browse")
        for col in CSV_COLUMNS:
            self.tree.heading(col, text=col)
            width = 240 if "NAME" in col or "DETAILS" in col else 125
            self.tree.column(col, width=width, anchor="w")

        tree_y = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        tree_x = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=tree_y.set, xscrollcommand=tree_x.set)

        tree_y.pack(side="right", fill="y")
        tree_x.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)

        # Status Bar
        self.status_var = tk.StringVar(value="Ready.")
        status_bar = ttk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w", padding=4)
        status_bar.pack(side="bottom", fill="x")

    def _set_current_week(self):
        today = date.today()
        mon = today - timedelta(days=today.weekday())
        self.date_var.set(mon.strftime("%Y-%m-%d"))

    def _start_pipeline(self):
        date_str = self.date_var.get().strip()
        try:
            anchor = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            messagebox.showerror("Invalid Date", "Please enter a date in YYYY-MM-DD format.")
            return

        self.run_btn.config(state="disabled")
        self.open_btn.config(state="disabled")
        self.log_text.delete("1.0", "end")
        for row in self.tree.get_children():
            self.tree.delete(row)

        threading.Thread(target=self._worker_pipeline, args=(anchor,), daemon=True).start()

    def _worker_pipeline(self, anchor: date):
        window_start, window_end = get_week_window(anchor)
        tab_name = sheet_tab_name(window_start)
        csv_file = f"{tab_name.replace(' ', '_').replace('/', '-')}.csv"

        print("=" * 65)
        print("[*] LIVESTREAM MASTER PIPELINE")
        print(f"[*] Target Range: {window_start} -> {window_end} ({tab_name})")
        print("=" * 65)
        self.status_var.set(f"Scraping for {tab_name}...")

        all_events = []

        # Scrape strictly in order: BloodHorse runs first
        for key, label, scraper_func in SCRAPER_ORDER:
            if not self.site_vars[key].get():
                continue

            print(f"\n[*] Starting [{label}]...")
            if key == "bloodhorse":
                print("[!] BloodHorse browser window launching. Complete verification if prompted.")

            try:
                events = scraper_func(window_start, window_end)
                print(f"    [✔] [{label}] Extracted {len(events)} events.")
                all_events.extend(events)
            except Exception as e:
                print(f"    [X] [{label}] Encountered error: {e}")

        # Deduplicate and sort chronologically
        deduped_events = []
        seen_event_keys = set()
        for ev in all_events:
            dedupe_key = (ev.event_name.upper(), ev.start_date, ev.end_date, ev.source_site)
            if dedupe_key in seen_event_keys:
                continue
            seen_event_keys.add(dedupe_key)
            deduped_events.append(ev)
        all_events = deduped_events

        all_events.sort(key=lambda ev: (ev.start_date, ev.end_date, ev.event_name.upper()))

        # Write to master CSV with standard minimal quoting matching actual sheet reference
        with open(csv_file, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, quoting=csv.QUOTE_MINIMAL)
            writer.writeheader()
            for ev in all_events:
                writer.writerow(ev.to_csv_row())

        self.last_csv_path = os.path.abspath(csv_file)

        # Update Treeview & status on the main UI thread
        def _populate():
            for ev in all_events:
                row = ev.to_csv_row()
                self.tree.insert("", "end", values=[row[col] for col in CSV_COLUMNS])

            self.run_btn.config(state="normal")
            self.open_btn.config(state="normal")
            self.status_var.set(f"Complete: {len(all_events)} events written to {csv_file}")
            print("\n" + "=" * 65)
            print(f"[✔] Pipeline Finished! {len(all_events)} events saved -> '{csv_file}'")
            print("=" * 65)

        self.after(0, _populate)

    def _open_csv(self):
        if self.last_csv_path and os.path.exists(self.last_csv_path):
            if sys.platform == "win32":
                os.startfile(self.last_csv_path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.last_csv_path])
            else:
                subprocess.Popen(["xdg-open", self.last_csv_path])


def run_cli_mode(anchor_date_str: str, custom_sites: str = "all"):
    """Terminal-only execution mode."""
    anchor = datetime.strptime(anchor_date_str, "%Y-%m-%d").date()
    window_start, window_end = get_week_window(anchor)
    tab_name = sheet_tab_name(window_start)
    csv_file = f"{tab_name.replace(' ', '_').replace('/', '-')}.csv"

    print("=" * 65)
    print("[*] LIVESTREAM MASTER PIPELINE (CLI MODE)")
    print(f"[*] Target Range: {window_start} -> {window_end} ({tab_name})")
    print("=" * 65)

    all_events = []
    selected_keys = (
        [s.strip().lower() for s in custom_sites.split(",")]
        if custom_sites != "all"
        else [k for k, _, _ in SCRAPER_ORDER]
    )

    for key, label, scraper_func in SCRAPER_ORDER:
        if key not in selected_keys:
            continue

        print(f"\n[*] Executing [{label}]...")
        try:
            results = scraper_func(window_start, window_end)
            print(f"    [✔] [{label}] Extracted {len(results)} events.")
            all_events.extend(results)
        except Exception as e:
            print(f"    [X] [{label}] Error: {e}")

    # Deduplicate and sort chronologically
    deduped_events = []
    seen_event_keys = set()
    for ev in all_events:
        dedupe_key = (ev.event_name.upper(), ev.start_date, ev.end_date, ev.source_site)
        if dedupe_key in seen_event_keys:
            continue
        seen_event_keys.add(dedupe_key)
        deduped_events.append(ev)
    all_events = deduped_events

    all_events.sort(key=lambda ev: (ev.start_date, ev.end_date, ev.event_name.upper()))

    with open(csv_file, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        for ev in all_events:
            writer.writerow(ev.to_csv_row())

    print("\n" + "=" * 65)
    print(f"[✔] Generated: '{csv_file}' ({len(all_events)} events)")
    print("=" * 65)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-site livestream scraper.")
    parser.add_argument("--cli", action="store_true", help="Run in terminal CLI mode without GUI.")
    parser.add_argument("--date", default="2026-08-31", help="Anchor date (YYYY-MM-DD)")
    parser.add_argument("--sites", default="all", help="Comma-separated sites or 'all'")
    args = parser.parse_args()

    if args.cli:
        run_cli_mode(args.date, args.sites)
    else:
        app = ScraperApp()
        app.mainloop()