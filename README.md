# Livestream Equestrian Event Scraper

An automated Windows desktop app that collects upcoming horse-sport livestream events for a Monday–Sunday week from six websites (**BloodHorse**, **US Polo**, **ClipMyHorse.TV**, **ProRodeo**, **Pololine**, and **Horse & Country**) and turns them into two ready-to-use files:

1. A **CSV spreadsheet** (`.csv`) ready to upload to Google Sheets or open in Excel.
2. A **formatted Microsoft Word document** (`.docx`) with clickable channel links matching the **Horse World Now (HWN)** publishing layout.

---

## Which Guide Should I Follow?

- **I just want to run the app on my Windows computer (no coding!):** Go to [Part 1: Download & Run the Ready-Made App](#part-1-download--run-the-ready-made-app-no-coding-required).
- **I want to build my own `.exe` or shareable `.zip` distribution from the code:** Go to [Part 2: How to Download the Code & Build a Distribution](#part-2-how-to-download-the-code--build-a-distribution).
- **I am a developer / want command-line options or technical details:** See [Part 3: Running from Python & Command Line](#part-3-running-from-python--command-line) and [Part 4: Technical Reference](#part-4-technical-reference).

---

## Part 1: Download & Run the Ready-Made App (No Coding Required)

If you have never used GitHub before, don't worry—you **do not** need to touch any code, install Python, or use a terminal to run this program.

### Step 1: Download from GitHub Releases
1. Look on the **right-hand side** of this GitHub page for a section called **Releases** (under the **About** box).
2. Click the latest release (for example, `v1.0.0`).
3. Scroll down to **Assets** and download one of these two options:
   - **`livestream_scraper_portable.zip` (Recommended — ~740 MB):** Complete offline-ready package. It already includes the built-in Chromium web browser, launches in under 1 second, and needs zero extra setup.
   - **`livestream_scraper.exe` (Smaller download — ~63 MB):** A single-file program. The first time you run a scrape, it will automatically download the Chromium browser in the background (requires internet).

### Step 2: Unzip (if you downloaded `livestream_scraper_portable.zip`)
1. Open your **Downloads** folder.
2. **Right-click** `livestream_scraper_portable.zip` and choose **Extract All...**
3. Pick where you want to keep the folder (for example, your Desktop or Documents) and click **Extract**.
   > **Important:** Always extract the `.zip` first! Do **not** try to double-click the `.exe` from inside the un-extracted ZIP preview window.

### Step 3: Launch the App
1. Open the extracted folder and double-click **`livestream_scraper.exe`**.
2. **If Windows shows a blue "Windows protected your PC" popup:**
   - Because this is a private, custom-built app without a paid Microsoft publisher certificate, Windows Defender SmartScreen may ask before running it the first time.
   - Click **More info**, then click **Run anyway**.

### Step 4: How to Use the App
1. **Pick a Week:** Use the dropdown menu or click **`◀ Prev Week`**, **`Current Week`**, or **`Next Week ▶`** to choose the Monday–Sunday week you want.
2. **Choose Channels:** Leave all six boxes checked, or uncheck any websites you want to skip.
3. **Click Run:**
   - **BloodHorse runs first:** A browser window will pop up so you can pass any human-verification / "Are you a robot?" check if BloodHorse asks for one. Once the BloodHorse calendar finishes loading, that browser closes on its own and the remaining five websites run automatically in the background.
4. **Open Your Results:**
   - When finished, use the buttons in the app to open the generated **CSV**, **Word Document (`.docx`)**, or **Results Folder** directly.
   - Files are saved inside a `results\Week of M-DD-YY\` folder next to the app.

---

## Part 2: How to Download the Code & Build a Distribution

Follow this section if you want to create your own standalone `.exe` or `livestream_scraper_portable.zip` from the source code (for example, after someone updates a scraper).

### What "Building a Distribution" Means
Normally, Python programs only run on computers that have Python and all helper libraries installed. **Building a distribution** bundles Python, all libraries, and the program code into a normal Windows `.exe` file (and optionally a `.zip` folder with the Chromium browser included) so anyone on Windows 10 or 11 can double-click and run it—even if they have never heard of Python.

---

### Step 1: Download This Project from GitHub
If you are new to GitHub, you do **not** need to install Git.

**Option A — Download ZIP (Easiest, no Git needed):**
1. Scroll to the top of this GitHub page.
2. Click the green **`<> Code`** button.
3. Click **Download ZIP**.
4. Go to your **Downloads** folder, **right-click** the `.zip` file, and click **Extract All...** to unzip it into a normal folder (for example, `Documents\streamHorseScraper`).

**Option B — Clone with Git (If you already use Git):**
```powershell
git clone https://github.com/suhebhumair/streamHorseScraper.git
cd streamHorseScraper
```

---

### Step 2: Install Python (One-Time Setup)
1. Go to [python.org/downloads](https://www.python.org/downloads/) and download **Python for Windows** (Python 3.11 or newer recommended).
2. Run the installer.
3. **CRITICAL:** On the very first screen of the installer, check the box at the bottom that says:
   > ☑️ **Add python.exe to PATH**
4. Click **Install Now** and finish the setup.

---

### Step 3: Open a Terminal in the Project Folder
1. Open the extracted project folder in Windows File Explorer (the folder containing `main.py`, `build_exe.bat`, and `package_portable.bat`).
2. **Right-click** on empty white space inside the folder and click **Open in Terminal** (Windows 11),
   *or* click the folder address bar at the top, type `cmd`, and press **Enter**.

---

### Step 4: Install the Required Libraries (One-Time Setup)
Copy and paste these commands one line at a time into the terminal window and press **Enter** after each:

1. Create a self-contained Python environment folder (`venv`) inside the project:
   ```cmd
   python -m venv venv
   ```
2. Turn on ("activate") that environment:
   ```cmd
   venv\Scripts\activate
   ```
   *(You should now see `(venv)` at the beginning of the line in your terminal.)*
3. Install all Python packages listed in `requirements.txt` (including `PyInstaller`, which builds `.exe` files):
   ```cmd
   pip install -r requirements.txt
   ```
4. Download Playwright's Chromium browser (needed both to run scrapers and to bundle the browser into the portable ZIP):
   ```cmd
   python -m playwright install chromium
   ```

---

### Step 5: Build the `.exe` or Portable `.zip` Distribution

Make sure `(venv)` is still active in your terminal (if you closed the window, open the terminal in the project folder again and run `venv\Scripts\activate`).

#### Choice A: Build the Full Offline Portable Package (Recommended)
This builds the app **and** bundles the Chromium browser + a `README.txt` + a ready-to-share `.zip` file.

- **From Command Prompt / Terminal (or by double-clicking):**
  Run `package_portable.bat` (or double-click `package_portable.bat` in File Explorer if Python & packages are installed globally):
  ```cmd
  package_portable.bat
  ```
- **Or from PowerShell:**
  ```powershell
  .\package_portable.ps1
  ```

When it finishes (usually 2–5 minutes), look inside the new **`dist\`** folder:
- `dist\livestream_scraper_portable\` — Ready-to-run folder (contains `livestream_scraper.exe`, `browsers\`, `_internal\`, and `README.txt`).
- `dist\livestream_scraper_portable.zip` — The single compressed file you can email, put on Google Drive, upload to GitHub Releases, or copy to a USB drive for any Windows 10/11 user.

#### Choice B: Build Only the `.exe` Files (Without Packaging Chromium)
If you only want the compiled executables without copying the large Chromium browser folder:

- **Command Prompt:**
  ```cmd
  build_exe.bat
  ```
- **PowerShell:**
  ```powershell
  .\build_exe.ps1
  ```

This creates two builds inside **`dist\`**:
1. `dist\livestream_scraper.exe` — Single-file executable (smaller to share, takes a few seconds to unpack on startup, downloads Chromium on first run if missing).
2. `dist\livestream_scraper_app\livestream_scraper.exe` — Instant-launch folder (<1s startup, downloads Chromium on first run if missing).

---

## Part 3: Running from Python & Command Line

If you set up Python in [Part 2](#part-2-how-to-download-the-code--build-a-distribution), you can also run the app directly without building an `.exe`.

### 1. Launch the Desktop App (GUI)
```cmd
venv\Scripts\activate
python main.py
```

### 2. Run in Command-Line Mode (No Window)
```cmd
# Scrape the Monday-Sunday week containing August 31, 2026 across all 6 sites
python main.py --cli --date 2026-08-31

# Scrape only specific sites (faster for testing)
python main.py --cli --date 2026-08-31 --sites uspolo,bloodhorse,prorodeo
```
*(You can also run the compiled executable in CLI mode: `.\dist\livestream_scraper.exe --cli --date 2026-08-31`)*

Supported date formats: `YYYY-MM-DD`, `M/D/YY`, `M/D/YYYY`, `M-D-YY`, `M-D-YYYY`.

### 3. Run a Single Website Scraper by Itself
```cmd
python -m scrapers.bloodhorse
python -m scrapers.uspolo
python -m scrapers.clipmyhorse
python -m scrapers.prorodeo
python -m scrapers.pololine
python -m scrapers.horseandcountry
```

### 4. Check Environment Diagnostics
If something isn't starting on a machine, run the built-in diagnostic check:
```cmd
python main.py --check-environment
```
*(Or with the built executable: `.\dist\livestream_scraper.exe --check-environment`)*

---

## Troubleshooting

| Problem | How to Fix It |
| :--- | :--- |
| **`'python' is not recognized`** when building | Uninstall/re-run the Python installer and make sure you check **"Add python.exe to PATH"** on the first screen, then restart your terminal. |
| **PowerShell says "running scripts is disabled on this system"** | Use the `.bat` files instead (`build_exe.bat` or `package_portable.bat`), or run `powershell -ExecutionPolicy Bypass -File package_portable.ps1`. |
| **Windows Defender SmartScreen blocks `livestream_scraper.exe`** | Click **More info** → **Run anyway**. This happens on unsigned executables built with PyInstaller. |
| **Single-file `.exe` takes a few seconds to open** | The single-file `livestream_scraper.exe` unpacks itself into a temp folder every time it opens. Use the `livestream_scraper_portable` folder instead for instant (<1s) startup. |
| **Offline computer says browser is missing** | Make sure you extracted the **entire** `livestream_scraper_portable.zip` so the `browsers\` folder sits right next to `livestream_scraper.exe`. |
| **Excel or Word already has the output file open** | The app automatically detects locked files and saves a numbered copy like `Week_of_9-21-26 (1).csv` instead of crashing. Close Excel/Word if you want to overwrite the main file. |
| **A site returns 0 events** | The app alerts you in both the log and a popup so you can double-check that website manually (for example, if BloodHorse's verification window was closed early). |

---

## Part 4: Technical Reference

### Project Structure
```text
streamHorseScraper/
├── main.py                     # Entry point (launches GUI by default, or CLI with --cli)
├── schema.py                   # Data model, location normalization, venue registry & CSV schema
├── docx_formatter.py           # Word (.docx) formatting, OpenXML hyperlinks & safe file saving
│
├── core/                       # Core orchestration & runtime helpers
│   ├── browser.py              # Playwright browser discovery & automatic Chromium downloader
│   ├── pipeline.py             # Sequential scraping, deduplication & chronological sorting
│   └── utils.py                # Windows UTF-8 console fix, DPI scaling, Tcl/Tk & date parsing
│
├── ui/                         # Tkinter desktop graphical interface
│   └── app.py                  # Window layout, week picker, channel toggles, live log & table
│
├── scrapers/                   # Individual website scrapers
│   ├── bloodhorse.py           # Racing: Headed verification + 250+ racetrack-to-city directory
│   ├── clipmyhorse.py          # English/All: Daily navigation + event-page date verification
│   ├── horseandcountry.py      # English: Filter API + Playwright Alpine.js carousel fallback
│   ├── pololine.py             # Polo: The Events Calendar month endpoints + schema lookup
│   ├── prorodeo.py             # Western: Vue DOM hydration, rodeo filter & province parser
│   └── uspolo.py               # Polo: HTML card parser with UTC offset protection
│
├── samples/                    # Reference Word styling template & sample CSVs
├── build_exe.bat / .ps1        # One-click scripts to compile .exe distributions
├── package_portable.bat / .ps1 # One-click scripts to build the offline portable folder & ZIP
├── livestream_scraper.spec     # PyInstaller build configuration
├── requirements.txt            # Python dependencies
└── .gitignore                  # Keeps build/, dist/, results/, and browser caches out of Git
```
*(Note: `build/`, `dist/`, and `results/` are generated locally when you build or run the scraper and are intentionally excluded from Git source control.)*

### Output Schemas

#### CSV Columns (`schema.py`)
| Column | Description | Example |
| :--- | :--- | :--- |
| **EVENT NAME** | Normalized uppercase title with SEO prefixes removed | `EAST COAST OPEN` |
| **DATES** | Full month-name date range | `August 30 - September 13` |
| **CITY & STATE** | Cleaned city and 2-letter US state / Canadian province | `Greenwich, CT` |
| **COUNTRY** | Standardized country name (`USA`, `Canada`, `UK`, etc.) | `USA` |
| **DISCIPLINE** | `Racing`, `English`, `Western`, or `Polo` | `Polo` |
| **EVENT DETAILS** | Direct link to the event or livestream page | `https://www.uspolo.org/tournaments` |

#### Word Document Layout (`docx_formatter.py`)
Matches `samples/HWN LIVESTREAMS.docx` with 1.0-inch margins, bold `LIVESTREAMS` header, `10pt` before / `5pt` after paragraph spacing, and clickable blue (`#0000ff`) underlined OpenXML hyperlinks:
```text
EVENT NAME | 📍 City, State, Country | 📅 Dates | 🎥 Channel Hyperlink
```

### Key Normalization & Scraping Rules
- **Location Normalization (`schema.py`):** Fixes known upstream spelling variations (`Upper Malboro` → `Upper Marlboro`), resolves bare equestrian venue names (`Kentucky Horse Park` → `Lexington, KY`, `WEC Ocala` → `WEC Ocala, FL`), converts full US state names to 2-letter abbreviations, maps Canadian provinces (`AB`, `BC`, `ON`, `QC`, etc.) to `Canada`, and fixes inverted country-as-city entries.
- **BloodHorse:** Runs first in a visible browser window so any bot/Cloudflare check can be completed upfront. Maps 250+ racetracks to `(City, State, Country)`.
- **US Polo:** Reads local `span.tzdt` / `.uspa-calendar-date` elements to prevent UTC +1 day date shifts and deduplicates on `(name, location, start_date)`.
- **ClipMyHorse.TV:** Queries daily timeframes, dismisses overlays, verifies multi-day spans on event pages, strips marketing prefixes, and translates international country names (`Deutschland` → `Germany`, `España` → `Spain`).
- **ProRodeo:** Uses Playwright for Vue.js DOM hydration and filters out non-monitored events (Bull Riding, Breakaway, Xtreme Bulls, Iron Cowboy).
- **Pololine:** Parses Tribe Events month endpoints (`/events/month/YYYY-MM/`) and JSON-LD schema metadata.
- **Horse & Country:** Queries the Filter API with Playwright Alpine.js carousel fallback.
