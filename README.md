# East/West Godavari Tender Watcher

Checks the AP e-Procurement tender portal every 5 minutes and emails you new
tenders matching East Godavari / West Godavari / Konaseema / Eluru, with
village-mandal, tender ID, notice number, work name, and cost — runs free,
forever, in the cloud (GitHub Actions), so your laptop can stay off.

## ⚠️ Before you start

- The site's `robots.txt` disallows automated access. This project is meant
  for **personal, low-frequency monitoring only** — don't increase the
  polling frequency below 5 minutes, and understand you're doing this at
  your own judgment regarding the site's terms of use.
- The scraper's row-parsing (`fetch_tender_rows()` in `scraper.py`) has
  **placeholder selectors** — it will not correctly pull real data until you
  fill those in. See "Finding your selectors" below. This is a one-time,
  ~15 minute task.

## One-time setup

### 1. Create free accounts / a repo
1. Create a free GitHub account if you don't have one: https://github.com
2. Create a new **public** repository (public = unlimited free Actions
   minutes; private repos only get 2,000 free minutes/month, which a 5-min
   cron job will exceed).
3. Upload all the files from this folder to that repo (drag-and-drop on
   GitHub's web UI works fine, or use `git push` if you're comfortable with
   git).

### 2. Set up a Gmail "app password" (free, takes 2 minutes)
Regular Gmail passwords don't work for sending automated email. You need an
**App Password**:
1. Go to https://myaccount.google.com/security
2. Turn on 2-Step Verification if it isn't on already.
3. Search for "App passwords" in the search bar at the top of that page.
4. Create one (name it e.g. "tender-bot"), copy the 16-character password.

### 3. Add your secrets to GitHub
In your new repo: **Settings → Secrets and variables → Actions → New
repository secret**. Add three secrets:

| Name | Value |
|---|---|
| `EMAIL_FROM` | srisanthsrisanthdesigns2326@gmail.com |
| `EMAIL_APP_PASSWORD` | tvyp xjgz khsj lhgn |
| `EMAIL_TO` | satishsimhadri78@gmail.com |

### 4. Finding your selectors (the important part)

The scraper needs to know exactly where on the page the tender table and its
columns live. To find this out:

1. Open https://tender.apeprocurement.gov.in/TenderDetailsHome.html in
   Chrome.
2. Do whatever clicks/searches are needed to show a results table (e.g.
   select "All Departments", hit search).
3. Right-click a table row → **Inspect**.
4. In the dev tools panel, note:
   - The table's `id` or `class` (e.g. `<table id="tblTenders">`)
   - Whether rows are `<tr>` inside a `<tbody>`
   - Which column (1st, 2nd, 3rd...) holds: department, tender ID, notice
     number, work name, location/district, and cost.
5. Open `scraper.py` and replace the `TODO` lines in `fetch_tender_rows()`
   with what you found — mainly:
   ```python
   row_elements = page.query_selector_all("table tr")   # <- update this
   ```
   and the field-mapping block just below it (which `cell_texts[i]` goes
   with which field).
6. If the page requires clicking a dropdown/search button first, add those
   Playwright commands where marked in the `TODO` above `if DEBUG_MODE:`.

**Tip:** run it locally first in debug mode to see the raw HTML without
guessing:
```bash
pip install -r requirements.txt
playwright install chromium
DEBUG_MODE=true python scraper.py
```
This saves `debug_screenshot.png` and `debug_page.html` in your folder so you
can check you're looking at the right elements before relying on GitHub
Actions to run it unattended.

### 5. Turn it on
Once selectors are filled in and pushed to GitHub, the workflow in
`.github/workflows/check-tenders.yml` runs automatically every 5 minutes —
no laptop, no server, nothing to keep on. You can also trigger it manually
any time from your repo's **Actions** tab → "Check Godavari Tenders" → "Run
workflow".

## Adjusting the district match list

Edit `DISTRICT_KEYWORDS` near the top of `scraper.py`. AP districts were
reorganized in 2022 (East Godavari → East Godavari + Konaseema; West
Godavari → West Godavari + Eluru), so all four are included by default. Add
specific mandal names too if you want narrower matching, e.g. `"RAJANAGARAM"`.

## How duplicates are avoided

Every tender ID that's been emailed once gets saved to
`state/seen_tenders.json`, which the workflow commits back to the repo after
each run — so restarts/new days won't re-send the same tender.
