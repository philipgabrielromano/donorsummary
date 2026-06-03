# 🫶 Daily Donor Count Anomaly Reporter

Automatically reviews your **daily donor-count report** (the number of donors entered per
location each day) and emails leadership a short, scannable briefing that flags exactly two
things:

1. **🔴 Missing entries** — any store showing **0** in Net Donors on **any day** in the report.
   A 0 means the count was never entered (the Net formula defaults to 0), so it's a data-entry
   gap to chase down. The three monthly-entry sites are excluded.
2. **🟡 Outliers** — any location whose most recent day deviates sharply from **its own**
   recent daily history (an unusual drop or spike).

It's a repurposed version of a Power BI summarizer pipeline, re-pointed at a simpler
report and rebuilt around anomaly detection instead of a broad executive summary.

### Tuned for the Goodwill "Donors Yesterday" report

The analyzer is matched to the actual report layout:

- **One row per store**, with several **dates** across the top (oldest left → most recent right).
- Under **each date** there are two columns: **Raw Donors** and **Net Donors**.
- The app uses the **Net Donors** column (the complete, authoritative series) and **ignores
  Raw Donors** (frequently blank).
- The bottom **Total** row is ignored.
- **A `0` in Net Donors means the count was NOT ENTERED**, not that the store collected
  nothing — the Net column is formula-driven and defaults to 0 when no value is entered.
  So **any 0 on any day** (not just yesterday) is flagged as a **missing entry** to chase down.
- **Only three stores are excluded**, because they're entered **monthly** (so a 0 on most days
  is legitimate): **City Mission, Donation Station, Home Pickups**. Every other store should
  have a real value every day, so its 0s are flagged. This list is configurable via
  `MONTHLY_ENTRY_LOCATIONS`.

## Architecture

```
┌──────────────────┐     ┌────────────────────┐     ┌──────────────────┐
│  Microsoft 365   │     │   Python App        │     │   OpenAI         │
│  Outlook Inbox   │────▶│   (Render Cron)     │────▶│   Anomaly        │
│                  │     │                     │     │   Detection      │
│  Donor Count     │     │  1. Fetch email     │     │                  │
│  PDF Attachment  │     │  2. Extract PDF     │     │  Structured JSON │
└──────────────────┘     │  3. Detect anomalies│     │  zeros+outliers  │
                         │  4. Render HTML     │     └──────────────────┘
                         │  5. Send email      │
                         └─────────┬──────────┘
                                   ▼
                         ┌──────────────────┐
                         │  Ops / Managers   │
                         │  🔴 Zeros         │
                         │  🟡 Outliers      │
                         └──────────────────┘
```

## How anomaly detection works

Every location is compared **only to its own recent history** (never to other locations —
a large urban site and a small rural site have very different "normal" volumes).

For each location, using its prior days in the report:

- `baseline_mean`  = average donors on prior days
- `baseline_stdev` = standard deviation of prior days
- `z_score`        = `(today − mean) / stdev`
- `pct_change`     = `(today − mean) / mean × 100`

A location is flagged as an **outlier** when **either**:

- `|z_score| ≥ OUTLIER_Z_THRESHOLD` (default **2.0**), **or**
- `|pct_change| ≥ OUTLIER_PCT_THRESHOLD%` (default **40%**)

…**and** the absolute change is at least `OUTLIER_MIN_ABS_CHANGE` donors (default **3**), so
trivial swings (e.g. 2 → 4) are ignored.

Any location at **0** today is always listed under **zero locations** (not double-reported
as an outlier). All thresholds are configurable via environment variables.

## Features

- 🔍 **Smart email detection** — finds the latest donor report by subject/sender filter
- 📄 **Layout-aware parsing** — handles both "one row per location, one column per day" and
  "one row per (location, day)" layouts
- 🤖 **Per-location baselines** — flags zeros, drops, and spikes against each site's own norm
- 🎨 **Clean HTML email** — Outlook/Gmail/mobile-friendly, all CSS inline
- ⚙️ **Tunable thresholds** — z-score, percent, and minimum-change floors
- ⏰ **Scheduled execution** — runs automatically on Render's free-tier cron

## Project structure

```
donor-report/
├── main.py              # Entry point — orchestrates the pipeline
├── config.py            # Env-var config + anomaly thresholds
├── graph_client.py      # Microsoft Graph API (email read/send) — unchanged
├── pdf_extractor.py     # PDF table & text extraction — unchanged
├── summarizer.py        # ★ AI anomaly detection (zeros + outliers)
├── email_template.py    # ★ HTML email (zeros, outliers, normal)
├── requirements.txt     # Python dependencies
├── render.yaml          # Render cron job config
├── .env.example         # Environment variable template
└── README.md            # This file
```

`★` = the two files that carry the report-specific logic. `graph_client.py` and
`pdf_extractor.py` are reused as-is from the original app.

## Environment variables

| Variable | Required | Description | Default |
|----------|----------|-------------|---------|
| `AZURE_TENANT_ID` | ✅ | Azure AD tenant ID | — |
| `AZURE_CLIENT_ID` | ✅ | App registration client ID | — |
| `AZURE_CLIENT_SECRET` | ✅ | App client secret value | — |
| `MAILBOX_USER` | ✅ | Mailbox that receives the report | — |
| `EMAIL_SUBJECT_FILTER` | ❌ | Subject line filter | `Donor` |
| `EMAIL_SENDER_FILTER` | ❌ | Sender email filter | (blank) |
| `RECIPIENT_EMAILS` | ✅ | Comma-separated recipients | — |
| `OPENAI_API_KEY` | ✅ | OpenAI API key | — |
| `OPENAI_MODEL` | ❌ | Model to use | `gpt-4o` |
| `COMPANY_NAME` | ❌ | Your organization name | `Our Organization` |
| `REPORT_NAME` | ❌ | Report display name | `Daily Donor Count Report` |
| `FULL_REPORT_URL` | ❌ | Optional link button in the email | (blank) |
| `OUTLIER_Z_THRESHOLD` | ❌ | Std-devs from a location's mean | `2.0` |
| `OUTLIER_PCT_THRESHOLD` | ❌ | Percent deviation from the mean | `40` |
| `OUTLIER_MIN_ABS_CHANGE` | ❌ | Ignore swings below this count | `3` |
| `FLAG_ZERO_LOCATIONS` | ❌ | Always flag 0-donor locations | `true` |
| `MONTHLY_ENTRY_LOCATIONS` | ❌ | Comma-separated stores to exclude (monthly entry) | `City Mission,Donation Station,Home Pickups` |
| `LOG_LEVEL` | ❌ | Logging verbosity | `INFO` |

## Quick start

```bash
git clone <your-repo-url>
cd donor-report
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit with your values
python main.py
```

The app **automatically loads your `.env` file** at startup (via `python-dotenv`), so a local
`python main.py` picks up your values with no extra steps. On hosted platforms (e.g. Render),
real environment variables take precedence and the `.env` file is simply ignored if absent.

### Required Microsoft / Azure variables

These four must be set for the app to read and send mail via Microsoft Graph:

| Variable | What it is |
|----------|------------|
| `AZURE_TENANT_ID` | Directory (tenant) ID from your Entra ID app registration |
| `AZURE_CLIENT_ID` | Application (client) ID of the app registration |
| `AZURE_CLIENT_SECRET` | A client secret **value** (not the secret ID) |
| `MAILBOX_USER` | The mailbox to read the report from / send as (e.g. `reports@yourorg.com`) |

### Test individual components

```python
# Test PDF extraction
from pdf_extractor import extract_pdf_content
from pathlib import Path
print(extract_pdf_content(Path("sample_donor_report.pdf"))[:1000])

# Test anomaly detection (needs OPENAI_API_KEY)
from summarizer import generate_summary
from config import Config
summary = generate_summary(
    extract_pdf_content(Path("sample_donor_report.pdf")),
    Config.from_env(),
)
print(summary["zero_locations"], summary["outliers"])

# Test email rendering (no API key needed)
from email_template import render_email
Path("preview.html").write_text(
    render_email(summary, "Daily Donor Count Report", "Your Org")
)
```

## Azure AD setup

This app uses **application permissions** (no user login) to read and send mail.

1. Register an app at **portal.azure.com → Microsoft Entra ID → App registrations**.
2. Copy the **Application (client) ID** → `AZURE_CLIENT_ID`, and **Directory (tenant) ID** → `AZURE_TENANT_ID`.
3. **Certificates & secrets → New client secret** → copy the value → `AZURE_CLIENT_SECRET`.
4. **API permissions → Microsoft Graph → Application permissions** → add `Mail.Read` and
   `Mail.Send`, then **Grant admin consent**.
5. (Optional) Restrict the app to specific mailboxes with an Application Access Policy.

## Deploy to Render

1. Push this repo to GitHub.
2. Render Dashboard → **New → Blueprint** → connect the repo (auto-detects `render.yaml`).
3. Fill in the environment variables (those marked `sync: false` will prompt you).
4. Adjust the cron `schedule` in `render.yaml` to run shortly after the report email arrives.
   Default is `00 12 * * *` (8:00 AM EST daily).

## Status logic

| Condition | Overall status |
|-----------|----------------|
| At least one missing entry (a 0 in Net Donors) | 🔴 Red |
| Outliers but no missing entries | 🟡 Yellow |
| Neither | 🟢 Green |

## Troubleshooting

- **"No report email found"** — check `EMAIL_SUBJECT_FILTER` matches the real subject and
  the app has `Mail.Read` with admin consent.
- **No anomalies ever flagged** — your report may only contain a single day (no baseline to
  compare against). Outlier detection needs at least one prior day per location; zeros are
  still flagged regardless.
- **Too many / too few outliers** — tune `OUTLIER_Z_THRESHOLD`, `OUTLIER_PCT_THRESHOLD`, and
  `OUTLIER_MIN_ABS_CHANGE`.
- **Image-based PDF** — pdfplumber can't read scanned images; the source report should be a
  text/table PDF.

## License

MIT — use freely for your organization.
