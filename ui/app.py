"""
ui/app.py

Tkinter desktop interface for the Livestream Equestrian Event Scraper.
- Live stream output redirection with thread-safe Tkinter updates and console UTF-8 safety.
- Interactive week selector with ±26 week navigation and calendar window calculation.
- Live searchable Treeview results table.
- Multi-site toggle checkboxes with BloodHorse prioritized for upfront bot verification.
- Instant launcher buttons to open CSV, Word document, and results directory.
- Guaranteed window positioning, focus, and DPI rendering on Windows.
"""

from datetime import date, datetime, timedelta
import io
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Dict, List, Optional

from schema import CSV_COLUMNS, LivestreamEvent, get_week_window, sheet_tab_name
from core.browser import ensure_playwright_browsers
from core.pipeline import SCRAPER_ORDER, run_pipeline
from core.utils import enable_high_dpi_awareness, ensure_tcl_tk_environment, parse_date_string


class TextRedirector(io.StringIO):
    """Redirects stdout and stderr safely to both the Tkinter UI and underlying console."""
    def __init__(self, widget: tk.Text):
        super().__init__()
        self.widget = widget

    def write(self, str_val: str):
        # 1. Update Tkinter UI on the main thread (Tkinter handles full UTF-8 natively)
        try:
            self.widget.after(0, self._append_text, str_val)
        except Exception:
            pass

        # 2. Safely output to the underlying console if one exists
        try:
            if hasattr(sys, "__stdout__") and sys.__stdout__:
                sys.__stdout__.write(str_val)
                sys.__stdout__.flush()
        except UnicodeEncodeError:
            try:
                encoding = getattr(sys.__stdout__, "encoding", "utf-8") or "utf-8"
                safe_text = str_val.encode(encoding, errors="replace").decode(encoding)
                sys.__stdout__.write(safe_text)
                sys.__stdout__.flush()
            except Exception:
                pass
        except Exception:
            pass

    def _append_text(self, text: str):
        try:
            self.widget.insert("end", text)
            self.widget.see("end")
        except Exception:
            pass

    def flush(self):
        try:
            if hasattr(sys, "__stdout__") and sys.__stdout__:
                sys.__stdout__.flush()
        except Exception:
            pass


class ScraperApp(tk.Tk):
    """Main graphical desktop application window."""

    def __init__(self):
        # Ensure high DPI awareness and bundled Tcl/Tk data before window creation
        enable_high_dpi_awareness()
        ensure_tcl_tk_environment()

        super().__init__()

        self.title("Equestrian Livestream Master Scraper")

        # Center the application window on screen
        w, h = 1100, 780
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(900, 620)

        # Default anchor date to Monday of current week
        today = date.today()
        default_mon = today - timedelta(days=today.weekday())
        self.date_var = tk.StringVar(value=default_mon.strftime("%Y-%m-%d"))
        self.selected_week_label_var = tk.StringVar()
        self.window_info_var = tk.StringVar()
        self.week_options_map: Dict[str, date] = {}
        self.week_labels: List[str] = []
        self._updating_date = False

        self.site_vars: Dict[str, tk.BooleanVar] = {}
        for key, _, _ in SCRAPER_ORDER:
            self.site_vars[key] = tk.BooleanVar(value=True)

        self.last_csv_path: Optional[str] = None
        self.last_docx_path: Optional[str] = None
        self.last_folder_path: Optional[str] = None

        self._build_ui()

        # Initialize week selector options and sync to current week
        self._populate_week_options()
        self._sync_to_date(default_mon)

        # Synchronize manual date entry changes with the week selector
        self.date_var.trace_add("write", self._on_date_entry_change)

        # Redirect standard output and error to UI text box
        redirector = TextRedirector(self.log_text)
        sys.stdout = redirector
        sys.stderr = redirector

        # Ensure window is drawn, elevated, and focused in foreground
        self.update_idletasks()
        self.deiconify()
        self.lift()
        try:
            self.attributes("-topmost", True)
            self.after_idle(self.attributes, "-topmost", False)
        except Exception:
            pass
        self.focus_force()

    def _build_ui(self):
        # 1. Configuration Section
        control_frame = ttk.LabelFrame(self, text=" Configuration & Schedule Window ", padding=12)
        control_frame.pack(fill="x", padx=14, pady=8)

        # Week Selector Frame
        week_frame = ttk.LabelFrame(control_frame, text=" Week Selector & Target Range ", padding=8)
        week_frame.pack(fill="x", pady=4)

        # Row 1: Dropdown + Quick Navigation Buttons
        row_week = ttk.Frame(week_frame)
        row_week.pack(fill="x", pady=2)

        ttk.Label(row_week, text="Select Week:", font=("Segoe UI", 9, "bold")).pack(side="left", padx=5)

        self.week_combobox = ttk.Combobox(
            row_week,
            textvariable=self.selected_week_label_var,
            state="readonly",
            width=48,
            font=("Segoe UI", 9),
        )
        self.week_combobox.pack(side="left", padx=5)
        self.week_combobox.bind("<<ComboboxSelected>>", self._on_week_combo_select)

        ttk.Button(row_week, text="◀ Prev Week", command=self._prev_week, width=12).pack(side="left", padx=3)
        ttk.Button(row_week, text="Current Week", command=self._set_current_week, width=12).pack(side="left", padx=3)
        ttk.Button(row_week, text="Next Week ▶", command=self._next_week, width=12).pack(side="left", padx=3)

        # Row 2: Manual Anchor Date Entry & Live Window Feedback
        row_detail = ttk.Frame(week_frame)
        row_detail.pack(fill="x", pady=4)

        ttk.Label(row_detail, text="Anchor Date (YYYY-MM-DD):", font=("Segoe UI", 8)).pack(side="left", padx=5)
        self.date_entry = ttk.Entry(row_detail, textvariable=self.date_var, width=14, font=("Segoe UI", 9))
        self.date_entry.pack(side="left", padx=5)

        self.info_label = ttk.Label(
            row_detail,
            textvariable=self.window_info_var,
            font=("Segoe UI", 9, "bold"),
            foreground="#1B5E20",
        )
        self.info_label.pack(side="left", padx=10)

        # Channels Section
        sites_box = ttk.Frame(control_frame)
        sites_box.pack(fill="x", pady=6)
        ttk.Label(
            sites_box,
            text="Channels (BloodHorse executes first for verification):",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=5, pady=2)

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

        self.open_btn = ttk.Button(btn_box, text="📁 Open CSV", command=self._open_csv, state="disabled")
        self.open_btn.pack(side="left", padx=5)

        self.open_docx_btn = ttk.Button(btn_box, text="📄 Open Word Doc", command=self._open_docx, state="disabled")
        self.open_docx_btn.pack(side="left", padx=5)

        self.open_folder_btn = ttk.Button(btn_box, text="📂 Open Results Folder", command=self._open_folder, state="disabled")
        self.open_folder_btn.pack(side="left", padx=5)

        # 2. Main Notebook (Terminal Log + Results Preview)
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=14, pady=6)

        # Tab 1: Terminal Log
        log_frame = ttk.Frame(notebook)
        notebook.add(log_frame, text=" Live Terminal Output ")

        self.log_text = tk.Text(
            log_frame,
            wrap="word",
            bg="#1E1E1E",
            fg="#D4D4D4",
            insertbackground="white",
            font=("Consolas", 10),
        )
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

    def _append_to_tree(self, events: List[LivestreamEvent]):
        """Appends newly scraped events in real time to the Treeview."""
        for ev in events:
            row = ev.to_csv_row()
            self.tree.insert("", "end", values=[row[col] for col in CSV_COLUMNS])
        children = self.tree.get_children()
        if children:
            self.tree.see(children[-1])

    def _populate_week_options(self):
        """Populates the week combobox with past and upcoming weeks centered on today."""
        today = date.today()
        curr_mon, _ = get_week_window(today)

        self.week_options_map = {}
        self.week_labels = []

        # 26 weeks in past through 26 weeks in future
        for offset in range(-26, 27):
            mon = curr_mon + timedelta(weeks=offset)
            sun = mon + timedelta(days=6)
            tab = sheet_tab_name(mon)
            lbl = f"{tab}  ({mon.strftime('%b %d')} – {sun.strftime('%b %d, %Y')})"
            if mon == curr_mon:
                lbl += "  ★ [Current Week]"
            self.week_options_map[lbl] = mon
            self.week_labels.append(lbl)

        self.week_combobox["values"] = self.week_labels

    def _sync_to_date(self, target_date: date):
        """Synchronizes date_var, combobox, and window_info_var to the given date's week."""
        mon, sun = get_week_window(target_date)
        mon_str = mon.strftime("%Y-%m-%d")

        self._updating_date = True
        try:
            self.date_var.set(mon_str)

            matching_lbl = None
            for lbl, d in self.week_options_map.items():
                if d == mon:
                    matching_lbl = lbl
                    break

            if not matching_lbl:
                tab = sheet_tab_name(mon)
                matching_lbl = f"{tab}  ({mon.strftime('%b %d')} – {sun.strftime('%b %d, %Y')})"
                self.week_options_map[matching_lbl] = mon
                self.week_labels.append(matching_lbl)
                self.week_combobox["values"] = self.week_labels

            self.week_combobox.set(matching_lbl)

            tab_name = sheet_tab_name(mon)
            folder_name = tab_name.replace("/", "-")
            self.window_info_var.set(
                f"📅 Target Window: {mon.strftime('%b %d, %Y')} – {sun.strftime('%b %d, %Y')}  |  📂 Folder: results/{folder_name}"
            )
        finally:
            self._updating_date = False

    def _on_week_combo_select(self, event=None):
        selected = self.week_combobox.get()
        if selected in self.week_options_map:
            self._sync_to_date(self.week_options_map[selected])

    def _prev_week(self):
        curr = parse_date_string(self.date_var.get()) or date.today()
        self._sync_to_date(curr - timedelta(weeks=1))

    def _next_week(self):
        curr = parse_date_string(self.date_var.get()) or date.today()
        self._sync_to_date(curr + timedelta(weeks=1))

    def _set_current_week(self):
        self._sync_to_date(date.today())

    def _on_date_entry_change(self, *args):
        if getattr(self, "_updating_date", False):
            return
        parsed_d = parse_date_string(self.date_var.get())
        if parsed_d:
            self._sync_to_date(parsed_d)

    def _start_pipeline(self):
        date_str = self.date_var.get().strip()
        anchor = parse_date_string(date_str)

        if not anchor:
            messagebox.showerror(
                "Invalid Date",
                "Please select a week from the dropdown or enter a valid date (e.g. 2026-10-19 or 10/19/26)."
            )
            return

        self._sync_to_date(anchor)
        self.run_btn.config(state="disabled")
        self.open_btn.config(state="disabled")
        self.open_docx_btn.config(state="disabled")
        self.open_folder_btn.config(state="disabled")
        self.log_text.delete("1.0", "end")
        for row in self.tree.get_children():
            self.tree.delete(row)

        threading.Thread(target=self._worker_pipeline, args=(anchor,), daemon=True).start()

    def _worker_pipeline(self, anchor: date):
        # Ensure Playwright browser is installed and ready
        if not ensure_playwright_browsers(status_callback=self.status_var.set):
            error_msg = (
                "Could not initialize or download the Playwright Chromium browser.\n\n"
                "• If this computer is offline, please use the Portable Edition with the pre-bundled 'browsers' folder.\n"
                "• If this computer is online, please check internet connectivity, firewall, or proxy settings and try again."
            )
            print(f"[X] {error_msg}")
            self.status_var.set("Error: Browser initialization failed.")
            self.after(0, lambda: messagebox.showerror("Browser Setup Error", error_msg))
            self.after(0, lambda: self.run_btn.config(state="normal"))
            return

        enabled_sites = [key for key, var in self.site_vars.items() if var.get()]

        try:
            result = run_pipeline(
                anchor=anchor,
                enabled_site_keys=enabled_sites,
                status_callback=self.status_var.set,
                events_batch_callback=lambda evs: self.after(0, lambda: self._append_to_tree(evs)),
            )

            self.last_csv_path = result.csv_path
            self.last_docx_path = result.docx_path
            self.last_folder_path = result.week_folder

            def _finalize():
                # Refresh Treeview with cleanly deduplicated and sorted events
                for row in self.tree.get_children():
                    self.tree.delete(row)
                for ev in result.events:
                    row = ev.to_csv_row()
                    self.tree.insert("", "end", values=[row[col] for col in CSV_COLUMNS])

                self.run_btn.config(state="normal")
                self.open_btn.config(state="normal")
                self.open_docx_btn.config(state="normal")
                self.open_folder_btn.config(state="normal")

                folder_base = os.path.basename(result.week_folder)
                if result.zero_event_sites:
                    self.status_var.set(
                        f"Complete: {len(result.events)} events written to {folder_base} "
                        f"(⚠️ {len(result.zero_event_sites)} source(s) had 0 events - please check)"
                    )
                else:
                    self.status_var.set(f"Complete: {len(result.events)} events written to {folder_base}")

                print("\n" + "=" * 65)
                if result.warning_msg:
                    print(f"[!] {result.warning_msg}")

                print(f"[✔] Pipeline Finished! {len(result.events)} events saved to '{result.week_folder}'.")
                print(f"    - CSV:      '{result.csv_path}'")
                print(f"    - Word Doc: '{result.docx_path}'")
                print("=" * 65)

                if result.zero_event_sites:
                    print("\n" + "!" * 65)
                    print("[!] WARNING: The following site(s) scraped 0 events:")
                    for s in result.zero_event_sites:
                        print(f"    - {s}")
                    print("    Please double-check these sites to verify no events were missed.")
                    print("!" * 65)

                    zero_list_str = "\n".join(f"  • {s}" for s in result.zero_event_sites)
                    popup_msg = (
                        f"The following source(s) scraped 0 events:\n\n"
                        f"{zero_list_str}\n\n"
                        f"Please double-check these sites to verify if events were scheduled."
                    )
                    if result.warning_msg:
                        popup_msg += f"\n\n{result.warning_msg}"
                    try:
                        messagebox.showwarning("Double-Check Sites (0 Events)", popup_msg)
                    except Exception:
                        pass
                elif result.warning_msg:
                    try:
                        messagebox.showwarning("File In Use", result.warning_msg)
                    except Exception:
                        pass

            self.after(0, _finalize)

        except Exception as e:
            print(f"\n[X] Pipeline finalization error: {e}")

            def _handle_error():
                self.run_btn.config(state="normal")
                if self.last_csv_path and os.path.exists(self.last_csv_path):
                    self.open_btn.config(state="normal")
                if self.last_docx_path and os.path.exists(self.last_docx_path):
                    self.open_docx_btn.config(state="normal")
                if self.last_folder_path and os.path.exists(self.last_folder_path):
                    self.open_folder_btn.config(state="normal")
                self.status_var.set(f"Error during finalization: {e}")

            self.after(0, _handle_error)

    def _open_csv(self):
        self._open_target(self.last_csv_path)

    def _open_docx(self):
        self._open_target(self.last_docx_path)

    def _open_folder(self):
        self._open_target(self.last_folder_path)

    def _open_target(self, target_path: Optional[str]):
        if target_path and os.path.exists(target_path):
            if sys.platform == "win32":
                os.startfile(target_path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", target_path])
            else:
                subprocess.Popen(["xdg-open", target_path])
