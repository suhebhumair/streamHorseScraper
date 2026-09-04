# Livestream Equestrian Event Scraper

An automated scraper and aggregation suite that monitors six equestrian livestreaming calendars (BloodHorse, US Polo, ClipMyHorse.TV, ProRodeo, Pololine, and Horse & Country) for a Monday–Sunday week. It deduplicates, normalizes, and compiles all events into a single CSV formatted for the LIVESTREAMS Google Sheet:

    EVENT NAME | DATES | CITY & STATE | COUNTRY | DISCIPLINE | EVENT DETAILS

---

## Setup

    python -m venv venv
    # Windows:
    venv\Scripts\activate
    # macOS/Linux:
    source venv/bin/activate

    pip install requests beautifulsoup4 playwright dateparser
    playwright install chromium

---

## Running the Pipeline

### 1. Interactive Desktop GUI (Default)
Launch the GUI directly:

    python main.py

- BloodHorse Runs First: Launches a browser window upfront so you can complete any verification/Cloudflare challenge immediately. Once the table loads, the browser closes and saves session state.
- Automated Sequential Scraping: Automatically runs through US Polo, ClipMyHorse, ProRodeo, Pololine, and Horse & Country.
- Live Inspection: Displays a live terminal log and a searchable preview table.
- Direct Open: Click 'Open Generated CSV' to launch the finalized output file directly in your default spreadsheet viewer.

---

### 2. Terminal CLI Mode
To run in terminal mode without opening the graphical interface:

    # Full week containing Aug 31, 2026, across all six sites
    python main.py --cli --date 2026-08-31

    # Run only select sites (useful for debugging)
    python main.py --cli --date 2026-08-31 --sites uspolo,bloodhorse,prorodeo

    # Custom output filename
    python main.py --cli --date 2026-08-31 --out events.csv

The output file defaults to Week_of_8-31-26.csv (matching the Google Sheet tab name convention).

---

### 3. Running Individual Scrapers
Each scraper can be tested standalone from the root directory:

    python -m scrapers.bloodhorse
    python -m scrapers.uspolo
    python -m scrapers.clipmyhorse
    python -m scrapers.prorodeo
    python -m scrapers.pololine
    python -m scrapers.horseandcountry

---

## Project Structure

livestream_scraper/
├── main.py                     # Desktop GUI orchestrator & CLI runner
├── schema.py                   # LivestreamEvent model, date range formatting, & CSV schema
├── scrapers/
│   ├── bloodhorse.py           # Racing: headed challenge solver + track-to-city lookup
│   ├── uspolo.py               # Polo: direct HTML card parser with UTC offset protection
│   ├── clipmyhorse.py          # English/All: day-query navigation + per-event date verification
│   ├── prorodeo.py             # Western: Vue DOM loader; excludes Bull Riding/Breakaway/Iron Cowboy
│   ├── pololine.py             # Polo: Tribe Events WordPress month calendar parser
│   └── horseandcountry.py      # English: Alpine.js live event carousel scraper
└── README.txt                  # Project documentation

---

## Key Site Details & Handling Rules

- BloodHorse: Uses Playwright in headed mode to pass automated bot checks upfront, then resolves racetrack titles (e.g., Saratoga, Del Mar, Woodbine, Haydock, Seoul) to standardized (City, State, Country) tuples.
- US Polo: Parses local HTML spans (span.tzdt and <p class="uspa-calendar-date">) to prevent UTC +1 day rollover errors. Deduplicates on (name, location, start_date) so same-name tournaments at different clubs are preserved. Uses the canonical landing URL https://www.uspolo.org/tournaments.
- ClipMyHorse.TV: Uses direct date URL parameters (timeframe=daily) and removes injected Survicate modal overlays. Inspects individual detail pages to verify actual start/end dates and strip SEO prefixes (Live Stream - ...).
- ProRodeo: Automatically clicks Load More to fetch full schedules. Excludes Bull Riding, Breakaway, Xtreme Bulls, and Iron Cowboy events. Normalizes location whitespace and maps Canadian provinces (AB, BC, etc.) to Canada. Uses https://www.prorodeo.com/schedule as the stable landing link.
- Pololine: Parses The Events Calendar (Tribe Events) month endpoints (/events/month/YYYY-MM/) and extracts individual match links with discipline set to Polo.
- Horse & Country: Navigates the Alpine.js carousel via data-value="YYYY-MM" cards and extracts scheduled events, disciplines, and dates.