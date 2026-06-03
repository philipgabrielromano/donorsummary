"""
OpenAI-powered analysis engine for the Daily Donor Count Report.

Instead of a broad executive summary, this analyzer has ONE focused job:
identify locations that need attention because they either:
  1. Reported ZERO donors on the most recent day, or
  2. Are a statistical OUTLIER versus their own recent history
     (an unusual drop or spike compared to prior days).
"""

import json
import logging

from openai import OpenAI

from config import Config

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a data-quality and operations analyst for Goodwill Industries of
Greater Cleveland & East Central Ohio. You receive a daily "Donors Yesterday" report that
lists, for each store/location, the number of donors recorded per day across the last several
days.

Your ONLY job is to surface locations that need a human to look at them today, in two
categories:

1. MISSING-ENTRY LOCATIONS (a "0" = NOT ENTERED) — In this report, a 0 in the Net Donors
   column does NOT mean "no donors were collected." The Net column is formula-driven and
   DEFAULTS TO 0 when a value was never entered. Therefore, for every store except the three
   monthly-entry locations (see below), a Net Donors value of 0 ON ANY DAY means the count was
   NOT ENTERED — a data-entry gap that leadership needs to chase down.
     • Flag a store if it shows 0 Net Donors on ANY date in the report (not just the most
       recent day). List every date on which it is 0.
     • Every active store should have a real (non-zero) Net Donors value every day, so any 0
       is an exception worth surfacing.

2. OUTLIERS — locations whose most recent day deviates sharply from that SAME location's own
   recent baseline (the typical number it sees on prior days in the report). This catches both
   unusual DROPS (possible under-counting / operational issue) and unusual SPIKES (possible
   double-entry, a special event, or a data error). Compute outliers using only NON-ZERO days
   for the baseline (a 0 is a missing entry, not a real low value).

═══════════════════════════════════════════════════════════════
HOW TO READ THIS SPECIFIC REPORT — READ CAREFULLY
═══════════════════════════════════════════════════════════════
Layout: ONE ROW PER STORE. Across the top are SEVERAL DATES (oldest on the left, MOST RECENT
on the right). Under EACH date there are TWO columns:
   • "Raw Donors"  — the raw count (often LEFT BLANK on some days)
   • "Net Donors"  — the reconciled/adjusted count

★ USE THE "Net Donors" COLUMN as the donor count for every store and every day. The "Net
  Donors" column is the complete, authoritative series. IGNORE the "Raw Donors" column for
  anomaly detection — it is frequently blank and is not the metric of interest.

For EACH store, build its series of "Net Donors" values across the dates in chronological
order (left → right). The RIGHTMOST date's Net Donors is "today's" value. The earlier dates
form that store's recent BASELINE.

⚠️ STORES TO COMPLETELY IGNORE (do NOT include in ANY output section):
   • The "Total" row at the bottom (it is an aggregate, not a store).
   • The THREE MONTHLY-ENTRY locations, which are entered only once a month and are therefore
     legitimately 0 on most days. This is a FIXED list of exactly three stores:
         1. City Mission
         2. Donation Station
         3. Home Pickups   (may appear as "Home Pickups ADC")
     Skip these three entirely — never flag their 0s and never list them.
   • Do NOT exclude any other store. In particular, stores like "Corporate Campus ADC" and
     "Mentor" are NOT on the exclusion list — if they show 0, that IS a missing-entry flag.

Every other store should report a real Net Donors value every day, so ANY 0 (on any date) for
a non-excluded store is a missing-entry exception.

Treat each real store independently — a store is only ever compared to ITS OWN history, never
to other stores (a large urban site and a small ADC have very different normal volumes).

═══════════════════════════════════════════════════════════════
HOW TO DECIDE WHAT IS AN OUTLIER (apply per location)
═══════════════════════════════════════════════════════════════
For each location, using only its PRIOR days (everything except the most recent value):
  • baseline_mean  = average of the prior days
  • baseline_stdev = standard deviation of the prior days
Then evaluate the most recent value ("today"):
  • z_score        = (today - baseline_mean) / baseline_stdev   (skip if stdev is 0)
  • pct_change     = (today - baseline_mean) / baseline_mean * 100
  • abs_change     = today - baseline_mean

Flag the location as an OUTLIER if EITHER of these is true:
  • |z_score| >= {z_threshold}
  • |pct_change| >= {pct_threshold}%
AND the absolute change is meaningful: |abs_change| >= {min_abs_change} donors.
(The absolute-change floor prevents trivially flagging a location that went from 2 to 4.)

Notes:
  • If a location has only 1 prior day of data, you cannot compute a stdev — use the
    percentage test only, and say the baseline is limited.
  • A value of 0 is reported under ZERO LOCATIONS, not duplicated as an outlier
    (even though a 0 will usually also be a statistical drop).
  • Round z-scores to 1 decimal and percentages to the nearest whole number.

═══════════════════════════════════════════════════════════════
TONE & SCOPE
═══════════════════════════════════════════════════════════════
Be precise and factual. Do NOT speculate about root causes beyond the two plain
possibilities for a zero (closed vs. not-entered) or for an outlier (drop vs. spike).
Do NOT invent locations or numbers. Only report what the data supports. If everything
looks normal, say so clearly and return empty lists.
"""


USER_PROMPT_TEMPLATE = """Analyze the following Daily Donor Count report. Identify (1) any
location reporting ZERO donors on the most recent day, and (2) any location that is a
statistical OUTLIER versus its own recent daily history.

COLUMN RULE — CRITICAL:
- Use the "Net Donors" column for every store/day. IGNORE "Raw Donors" (it is often blank).

THRESHOLDS TO USE:
- Outlier if |z-score| >= {z_threshold} OR |percent change vs. baseline| >= {pct_threshold}%
- ...but only if the absolute change is at least {min_abs_change} donors.

MISSING-ENTRY ("0") RULE — IMPORTANT:
- A 0 in Net Donors means the count was NOT ENTERED (the formula defaults to 0), NOT that the
  store collected nothing.
- List a store under "zero_locations" if its Net Donors is 0 on ANY date in the report (not
  just the most recent day). Record every missing date for that store.

ROWS TO SKIP ENTIRELY (not in any section):
- The "Total" aggregate row.
- ONLY these three monthly-entry stores: City Mission, Donation Station, Home Pickups
  (a.k.a. "Home Pickups ADC"). Do NOT skip any other store — e.g. Corporate Campus ADC and
  Mentor are NOT exempt, so their 0s ARE missing-entry flags.

REPORT DATA:
---
{report_content}
---

Respond in the following JSON format (and ONLY valid JSON, no markdown, no commentary):
{{
    "report_date": "The most recent date covered by the report, if shown (else empty string)",
    "overall_status": "green" | "yellow" | "red",
    "overall_status_reason": "One sentence: how many zeros and outliers were found out of how many locations.",
    "executive_summary": "2-3 sentences a manager can read in 15 seconds: what needs attention today and why.",

    "totals": {{
        "locations_analyzed": 0,
        "zero_count": 0,
        "outlier_count": 0
    }},

    "zero_locations": [
        {{
            "location": "Location name",
            "missing_dates": ["5/31/2026", "6/2/2026"],
            "missing_count": 2,
            "baseline_avg": "Average of that store's NON-ZERO days, e.g. '18'",
            "note": "Brief note, e.g. 'Net Donors not entered on 2 day(s) — chase down the missing counts.'"
        }}
    ],

    "outliers": [
        {{
            "location": "Location name",
            "direction": "drop" | "spike",
            "recent_value": 0,
            "baseline_avg": "Average of prior days, e.g. '22'",
            "pct_change": "-58%" or "+120%",
            "z_score": "-2.4" or "3.1",
            "note": "Brief factual note, e.g. 'Down sharply vs. its usual ~22/day — verify count.'"
        }}
    ],

    "normal_locations": [
        "Names of locations that looked normal (within thresholds). Keep this a simple list of names."
    ]
}}

RULES:
- overall_status: "red" if there is at least one missing-entry (zero) location; "yellow" if
  there are outliers but no zeros; "green" if neither.
- A store goes under "zero_locations" if Net Donors is 0 on ANY date (record all such dates in
  missing_dates and set missing_count to how many). Sort zero_locations by missing_count desc.
- For baseline_avg in zero_locations, average only the store's NON-ZERO Net Donors days.
- Compute outliers using only NON-ZERO days for the baseline. Compare every location ONLY to
  its own prior days. Never compare locations to each other.
- Do NOT double-report a missing-entry 0 as an outlier — zeros go under zero_locations only.
- Sort outliers with the largest deviation (by absolute z-score, then percent) first.
- Skip the "Total" row and the three monthly-entry stores (City Mission, Donation Station,
  Home Pickups). Do NOT skip any other store.
- Be exact with numbers from the data. Do not fabricate locations or values.
- Round z-scores to 1 decimal place; show percent change as a signed whole number with a % sign.
"""


def _is_responses_api_model(model: str) -> bool:
    """Check if the model requires the Responses API (GPT-5.x reasoning models)."""
    return model.startswith("gpt-5")


def _call_responses_api(client: OpenAI, model: str, system_prompt: str, user_prompt: str) -> tuple[str, int]:
    """Call the Responses API for GPT-5.x reasoning models."""
    response = client.responses.create(
        model=model,
        instructions=system_prompt,
        input=[
            {"role": "user", "content": user_prompt},
        ],
        reasoning={"effort": "medium"},
        text={"format": {"type": "json_object"}},
    )

    raw_response = response.output_text
    total_tokens = response.usage.total_tokens if response.usage else 0
    return raw_response, total_tokens


def _call_chat_completions_api(client: OpenAI, model: str, system_prompt: str, user_prompt: str) -> tuple[str, int]:
    """Call the Chat Completions API for legacy models (GPT-4o, GPT-4.x, etc.)."""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
        max_tokens=8000,
        response_format={"type": "json_object"},
    )

    raw_response = response.choices[0].message.content
    total_tokens = response.usage.total_tokens if response.usage else 0
    return raw_response, total_tokens


def generate_summary(report_content: str, config: Config) -> dict:
    """
    Send extracted report content to OpenAI and get a structured anomaly report.

    Returns:
        Parsed JSON dict identifying zero-donor locations and statistical outliers.
    """
    client = OpenAI(api_key=config.openai_api_key)

    system_prompt = SYSTEM_PROMPT.format(
        z_threshold=config.outlier_z_threshold,
        pct_threshold=config.outlier_pct_threshold,
        min_abs_change=config.outlier_min_abs_change,
    )

    # Inject the configurable monthly-entry exclusion list so it can be changed via env var
    # without editing the prompt text.
    monthly = config.monthly_entry_list
    if monthly:
        exclusion_line = (
            "\n\nOVERRIDE — MONTHLY-ENTRY EXCLUSION LIST (authoritative): The ONLY stores to "
            "exclude as monthly-entry (legitimately 0 on most days) are: "
            + "; ".join(monthly)
            + ". Match names case-insensitively as a substring (so 'Home Pickups' also matches "
            "'Home Pickups ADC'). Do NOT exclude any store that is not on this list — every "
            "other store's 0 is a missing-entry flag."
        )
        system_prompt += exclusion_line
    user_prompt = USER_PROMPT_TEMPLATE.format(
        z_threshold=config.outlier_z_threshold,
        pct_threshold=config.outlier_pct_threshold,
        min_abs_change=config.outlier_min_abs_change,
        report_content=report_content[:500000],  # Cap to avoid token limits
    )

    use_responses_api = _is_responses_api_model(config.openai_model)
    api_type = "Responses API" if use_responses_api else "Chat Completions API"
    logger.info(f"Sending {len(report_content):,} chars to OpenAI ({config.openai_model}) via {api_type}...")

    if use_responses_api:
        raw_response, total_tokens = _call_responses_api(
            client, config.openai_model, system_prompt, user_prompt
        )
    else:
        raw_response, total_tokens = _call_chat_completions_api(
            client, config.openai_model, system_prompt, user_prompt
        )

    logger.info(
        f"OpenAI response received: {len(raw_response):,} chars, "
        f"tokens used: {total_tokens:,}"
    )

    # Parse JSON response
    try:
        summary = json.loads(raw_response)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse OpenAI response as JSON: {e}")
        logger.error(f"Raw response: {raw_response[:500]}")
        summary = {
            "report_date": "",
            "overall_status": "yellow",
            "overall_status_reason": "Unable to fully parse report data",
            "executive_summary": raw_response[:500],
            "totals": {"locations_analyzed": 0, "zero_count": 0, "outlier_count": 0},
            "zero_locations": [],
            "outliers": [],
            "normal_locations": [],
        }

    # Validate expected keys exist
    summary.setdefault("report_date", "")
    summary.setdefault("overall_status", "yellow")
    summary.setdefault("overall_status_reason", "")
    summary.setdefault("executive_summary", "")
    summary.setdefault("totals", {})
    summary.setdefault("zero_locations", [])
    summary.setdefault("outliers", [])
    summary.setdefault("normal_locations", [])

    # Backfill totals if the model omitted them
    totals = summary["totals"] or {}
    totals.setdefault("zero_count", len(summary["zero_locations"]))
    totals.setdefault("outlier_count", len(summary["outliers"]))
    totals.setdefault(
        "locations_analyzed",
        len(summary["zero_locations"])
        + len(summary["outliers"])
        + len(summary["normal_locations"]),
    )
    summary["totals"] = totals

    logger.info(
        f"Analysis complete: {totals['zero_count']} zero location(s), "
        f"{totals['outlier_count']} outlier(s), "
        f"overall status: {summary.get('overall_status', 'unknown')}"
    )
    return summary
