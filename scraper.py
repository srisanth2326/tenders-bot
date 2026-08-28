"""
AP e-Procurement Tender Watcher
--------------------------------
Checks https://tender.apeprocurement.gov.in for new tenders in East/West
Godavari (and their post-2022 successor districts) and emails you the new
ones: department, village/mandal, tender ID, notice number, work name, and
cost.

HOW THIS WORKS
1. Opens the tender search page in a real (headless) browser (Playwright),
   because the site is a dynamic ASP.NET app that plain requests can't read.
2. Extracts every visible tender row.
3. Filters rows whose district/mandal/location text matches your keyword list.
4. Compares against state/seen_tenders.json (tenders already alerted on).
5. Emails only the NEW matches, then updates + saves the seen list.

BEFORE THIS WILL WORK YOU MUST FILL IN THE "TODO" SECTIONS BELOW.
Run once with DEBUG_MODE=True locally to see the raw page structure and
figure out the right selectors (see README.md "Finding your selectors").
"""

import os
import re
import json
import smtplib
from email.mime.text import MIMEText
from pathlib import Path
from datetime import datetime

from playwright.sync_api import sync_playwright

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

TENDER_URL = "https://tender.apeprocurement.gov.in/"

# Keywords to match against each row's location/department/work-name text.
# AP districts were split in 2022 — East Godavari -> East Godavari + Konaseema,
# West Godavari -> West Godavari + Eluru. Keep all four so nothing is missed,
# and add specific mandal names here too if you want tighter matching.
DISTRICT_KEYWORDS = [
    "EAST GODAVARI",
    "WEST GODAVARI",
    "KONASEEMA",
    "ELURU",
]

STATE_FILE = Path(__file__).parent / "state" / "seen_tenders.json"

DEBUG_MODE = os.environ.get("DEBUG_MODE", "false").lower() == "true"

# Email (Gmail) settings — values come from environment variables / GitHub secrets
EMAIL_FROM = os.environ.get("EMAIL_FROM")
EMAIL_APP_PASSWORD = os.environ.get("EMAIL_APP_PASSWORD")
EMAIL_TO = os.environ.get("EMAIL_TO")


# ---------------------------------------------------------------------------
# STEP 1: SCRAPE
# ---------------------------------------------------------------------------

def fetch_tender_rows():
    """
    Returns a list of dicts, one per tender row found on the page, e.g.:
        {
            "department": "...",
            "tender_id": "...",
            "notice_number": "...",
            "work_name": "...",
            "location": "...",   # village/mandal/district text, whatever the site shows
            "cost": "...",
        }

    TODO: Everything in this function needs real selectors from the live site.
    Open the tender search page in Chrome, right-click a results table row ->
    Inspect, and read off the actual tag/class/id names to replace the
    placeholders marked TODO below.
    """
    rows = []

    import requests
    try:
        resp = requests.get(TENDER_URL, timeout=15)
        print("Status code:", resp.status_code)
        print("First 500 chars of response:", resp.text[:500])
    except Exception as e:
        print("requests.get failed:", e)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not DEBUG_MODE)
        import urllib.request
        print("Runner IP:", urllib.request.urlopen("https://api.ipify.org").read().decode())
        
        page = browser.new_page()
        try:
            page.goto(TENDER_URL, wait_until="domcontentloaded", timeout=90000)
        except Exception as e:
            page.screenshot(path="failure_screenshot.png")
            raise e

        # Navigate from home page to avoid ASP.NET session security error
        try:
            # Dismiss the \"Amaravathi\" splash screen if it appears
            page.click(".sp-close-btn", timeout=5000)
            page.wait_for_timeout(2000)
        except Exception:
            pass

        try:
            # Click \"More...\" under Current Tenders to open the full list
            page.click("a:has-text(\"More...\")", timeout=5000)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(3000)
        except Exception as e:
            print(f"Error navigating to tender list: {e}")
        if DEBUG_MODE:
            page.screenshot(path="debug_screenshot.png", full_page=True)
            with open("debug_page.html", "w", encoding="utf-8") as f:
                f.write(page.content())
            print("Saved debug_screenshot.png and debug_page.html — "
                  "inspect these to find the real selectors, then fill in "
                  "the TODOs in fetch_tender_rows().")

        # Use the specific dataTable selector for the results grid
        row_elements = page.query_selector_all("table.dataTable tbody tr")

        for row in row_elements:
            cells = row.query_selector_all("td")
            if not cells:
                continue
            cell_texts = [c.inner_text().strip() for c in cells]

            # Mapped to the real column order:
            # 0: Department Name, 1: Tender ID, 2: Tender Notice Number, 
            # 3: Tender Category, 4: Name of Work (contains location), 
            # 5: Estimated Contract Value, 6: Start Date, 7: Closing Date
            if len(cell_texts) < 6:
                continue

            rows.append({
                "department": cell_texts[0],
                "tender_id": cell_texts[1],
                "notice_number": cell_texts[2],
                "work_name": cell_texts[4],
                "location": cell_texts[4], # Location is embedded in work_name usually
                "cost": cell_texts[5],
            })

        browser.close()

    return rows


# ---------------------------------------------------------------------------
# STEP 2: FILTER
# ---------------------------------------------------------------------------

def matches_district(row):
    haystack = " ".join([
        row.get("location", ""),
        row.get("work_name", ""),
        row.get("department", ""),
    ]).upper()
    return any(keyword in haystack for keyword in DISTRICT_KEYWORDS)


# ---------------------------------------------------------------------------
# STEP 3: STATE (avoid re-alerting on the same tender)
# ---------------------------------------------------------------------------

def load_seen():
    if STATE_FILE.exists():
        return set(json.loads(STATE_FILE.read_text()))
    return set()


def save_seen(seen_ids):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(sorted(seen_ids), indent=2))


# ---------------------------------------------------------------------------
# STEP 4: EMAIL
# ---------------------------------------------------------------------------

def send_email(new_rows):
    if not (EMAIL_FROM and EMAIL_APP_PASSWORD and EMAIL_TO):
        print("Email env vars not set — skipping send. Rows found:")
        for r in new_rows:
            print(r)
        return

    lines = []
    for r in new_rows:
        lines.append(
            f"Department: {r['department']}\n"
            f"Location: {r['location']}\n"
            f"Tender ID: {r['tender_id']}\n"
            f"Notice No: {r['notice_number']}\n"
            f"Work: {r['work_name']}\n"
            f"Cost: {r['cost']}\n"
            f"{'-'*40}"
        )
    body = "\n".join(lines)

    msg = MIMEText(body)
    msg["Subject"] = f"[Tender Alert] {len(new_rows)} new East/West Godavari tender(s)"
    msg["From"] = EMAIL_FROM
    msg["To"] = EMAIL_TO

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(EMAIL_FROM, EMAIL_APP_PASSWORD)
        server.sendmail(EMAIL_FROM, [EMAIL_TO], msg.as_string())

    print(f"Emailed {len(new_rows)} new tender(s) at {datetime.now().isoformat()}")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    all_rows = fetch_tender_rows()
    matching_rows = [r for r in all_rows if matches_district(r)]

    seen = load_seen()
    new_rows = [r for r in matching_rows if r["tender_id"] not in seen]

    if new_rows:
        send_email(new_rows)
        seen.update(r["tender_id"] for r in new_rows)
        save_seen(seen)
    else:
        print(f"No new matching tenders at {datetime.now().isoformat()}")


if __name__ == "__main__":
    main()
