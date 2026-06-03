"""
HTML email template for the Daily Donor Count anomaly report.
Focused on two things leadership cares about each morning:
  1. Locations reporting ZERO donors
  2. Locations that are statistical OUTLIERS vs. their own recent history
Renders well in Outlook, Gmail, and on mobile. All CSS is inline.
"""

from datetime import datetime


STATUS_COLORS = {
    "green": {"bg": "#E8F5E9", "text": "#2E7D32", "dot": "🟢", "label": "All Clear"},
    "yellow": {"bg": "#FFF8E1", "text": "#F57F17", "dot": "🟡", "label": "Outliers Detected"},
    "red": {"bg": "#FFEBEE", "text": "#C62828", "dot": "🔴", "label": "Missing Entries Found"},
}


def render_email(summary: dict, report_name: str, company_name: str, full_report_url: str = "") -> str:
    """Render the structured anomaly summary dict into a polished HTML email."""
    today = datetime.now().strftime("%A, %B %d, %Y")
    report_date = summary.get("report_date", "")
    overall = summary.get("overall_status", "yellow")
    overall_style = STATUS_COLORS.get(overall, STATUS_COLORS["yellow"])

    totals = summary.get("totals", {}) or {}
    locations_analyzed = totals.get("locations_analyzed", "—")
    zero_count = totals.get("zero_count", 0)
    outlier_count = totals.get("outlier_count", 0)

    zero_html = _build_zero_table(summary.get("zero_locations", []))
    outlier_html = _build_outlier_table(summary.get("outliers", []))
    normal_html = _build_normal_section(summary.get("normal_locations", []))
    stats_html = _build_stat_cards(locations_analyzed, zero_count, outlier_count)

    report_button = ""
    if full_report_url:
        report_button = f"""
        <tr>
            <td style="padding:0 24px 24px 24px;text-align:center;">
                <a href="{full_report_url}"
                   style="display:inline-block;padding:12px 32px;background-color:#5E35B1;
                          color:#ffffff;text-decoration:none;border-radius:6px;
                          font-size:14px;font-weight:600;">
                    📊 View Full Donor Report
                </a>
            </td>
        </tr>
        """

    date_line = f"Report date: {report_date}" if report_date else f"Generated {today}"

    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{report_name} - Daily Check</title>
</head>
<body style="margin:0;padding:0;background-color:#F5F5F5;font-family:Segoe UI,Helvetica,Arial,sans-serif;">

<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
       style="background-color:#F5F5F5;padding:20px 0;">
    <tr>
        <td align="center">

<table role="presentation" width="640" cellspacing="0" cellpadding="0" border="0"
       style="background-color:#FFFFFF;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.08);
              max-width:640px;width:100%;">

    <!-- Header -->
    <tr>
        <td style="background:linear-gradient(135deg,#5E35B1,#7E57C2);padding:24px;
                   border-radius:8px 8px 0 0;">
            <h1 style="margin:0;color:#FFFFFF;font-size:20px;font-weight:600;">
                🫶 {report_name}
            </h1>
            <p style="margin:4px 0 0 0;color:#D1C4E9;font-size:13px;">
                Daily Donor-Entry Check &bull; {date_line}
            </p>
        </td>
    </tr>

    <!-- Overall Status Banner -->
    <tr>
        <td style="padding:20px 24px 8px 24px;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                   style="background-color:{overall_style['bg']};border-radius:8px;
                          border-left:4px solid {overall_style['text']};">
                <tr>
                    <td style="padding:16px 20px;">
                        <span style="font-size:22px;vertical-align:middle;">{overall_style['dot']}</span>
                        <span style="font-size:16px;font-weight:700;color:{overall_style['text']};
                                     vertical-align:middle;margin-left:8px;">
                            {overall_style['label']}
                        </span>
                        <p style="margin:8px 0 0 0;font-size:14px;color:#333333;line-height:1.5;">
                            {summary.get('overall_status_reason', '')}
                        </p>
                    </td>
                </tr>
            </table>
        </td>
    </tr>

    <!-- Stat cards -->
    <tr>
        <td style="padding:8px 24px 4px 24px;">
            {stats_html}
        </td>
    </tr>

    <!-- Executive Summary -->
    <tr>
        <td style="padding:8px 24px 20px 24px;">
            <h2 style="margin:0 0 8px 0;font-size:15px;color:#5E35B1;font-weight:600;">
                Summary
            </h2>
            <p style="margin:0;font-size:14px;color:#333333;line-height:1.6;">
                {summary.get('executive_summary', '')}
            </p>
        </td>
    </tr>

    <!-- Zero Locations -->
    <tr>
        <td style="padding:0 24px 20px 24px;">
            <h2 style="margin:0 0 4px 0;font-size:16px;color:#C62828;font-weight:600;">
                🔴 Missing Entries (Net Donors = 0)
            </h2>
            <p style="margin:0 0 10px 0;font-size:11px;color:#999;">
                A 0 in Net Donors means the count was not entered — these days need to be chased down and recorded.
                (Monthly-entry sites: City Mission, Donation Station, Home Pickups are excluded.)
            </p>
            {zero_html}
        </td>
    </tr>

    <!-- Outliers -->
    <tr>
        <td style="padding:0 24px 20px 24px;">
            <h2 style="margin:0 0 4px 0;font-size:16px;color:#F57F17;font-weight:600;">
                🟡 Outliers vs. Recent History
            </h2>
            <p style="margin:0 0 10px 0;font-size:11px;color:#999;">
                Each location is compared only to its own prior days. ⬇ unusual drop &nbsp; ⬆ unusual spike.
            </p>
            {outlier_html}
        </td>
    </tr>

    <!-- Normal locations -->
    {normal_html}

    <!-- View Full Report Button -->
    {report_button}

    <!-- Footer -->
    <tr>
        <td style="padding:16px 24px;background-color:#FAFAFA;border-radius:0 0 8px 8px;
                   border-top:1px solid #EEEEEE;">
            <p style="margin:0;font-size:11px;color:#999999;text-align:center;line-height:1.5;">
                Auto-generated from the {report_name} by the {company_name} AI Monitoring System.<br>
                Flags: any location at 0 donors, or a daily count that deviates sharply from that
                location's own recent average.<br>
                Generated {today}.
            </p>
        </td>
    </tr>

</table>
        </td>
    </tr>
</table>

</body>
</html>
"""
    return html


def _build_stat_cards(analyzed, zeros, outliers) -> str:
    """Three small summary cards: locations checked, zeros, outliers."""
    def card(value, label, color):
        return f"""
        <td width="33%" style="padding:6px;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
                   style="background-color:#FAFAFA;border:1px solid #EEE;border-radius:8px;">
                <tr><td style="padding:12px;text-align:center;">
                    <div style="font-size:24px;font-weight:700;color:{color};">{value}</div>
                    <div style="font-size:11px;color:#777;text-transform:uppercase;letter-spacing:0.5px;">{label}</div>
                </td></tr>
            </table>
        </td>
        """
    return f"""
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
        <tr>
            {card(analyzed, "Locations Checked", "#5E35B1")}
            {card(zeros, "Missing Entries", "#C62828")}
            {card(outliers, "Outliers", "#F57F17")}
        </tr>
    </table>
    """


def _build_zero_table(items: list[dict]) -> str:
    """Build the missing-entry (zero) locations table.

    A 0 in Net Donors means the count was never entered, so this table lists every store
    with one or more missing days and exactly which dates are missing.
    """
    if not items:
        return ('<p style="font-size:13px;color:#2E7D32;background:#E8F5E9;padding:10px 14px;'
                'border-radius:6px;margin:0;">✓ No missing entries — every active store has a '
                'Net Donors value on every day.</p>')

    rows = ""
    for i, item in enumerate(items):
        bg = "#FFFFFF" if i % 2 == 0 else "#FFF5F5"
        missing_dates = item.get("missing_dates", []) or []
        missing_count = item.get("missing_count", len(missing_dates))
        dates_str = ", ".join(str(d) for d in missing_dates) if missing_dates else "—"
        rows += f"""
        <tr style="background-color:{bg};">
            <td style="padding:9px 10px;font-size:13px;color:#333;border-bottom:1px solid #F0DADA;
                       font-weight:600;vertical-align:top;">{item.get('location', '')}</td>
            <td style="padding:9px 10px;font-size:13px;color:#C62828;border-bottom:1px solid #F0DADA;
                       text-align:center;font-weight:700;vertical-align:top;">{missing_count}</td>
            <td style="padding:9px 10px;font-size:12px;color:#C62828;border-bottom:1px solid #F0DADA;
                       vertical-align:top;font-weight:600;">{dates_str}</td>
            <td style="padding:9px 10px;font-size:12px;color:#555;border-bottom:1px solid #F0DADA;
                       vertical-align:top;">{item.get('note', '')}</td>
        </tr>
        """
    return f"""
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
           style="border:1px solid #F0DADA;border-radius:6px;border-collapse:separate;overflow:hidden;">
        <tr style="background-color:#C62828;">
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:left;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Location</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:center;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;"># Missing</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:left;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Missing Date(s)</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:left;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Note</th>
        </tr>
        {rows}
    </table>
    """


def _build_outlier_table(items: list[dict]) -> str:
    """Build the outliers table."""
    if not items:
        return ('<p style="font-size:13px;color:#2E7D32;background:#E8F5E9;padding:10px 14px;'
                'border-radius:6px;margin:0;">✓ No locations were statistical outliers.</p>')

    rows = ""
    for i, item in enumerate(items):
        bg = "#FFFFFF" if i % 2 == 0 else "#FFFCF5"
        direction = (item.get("direction") or "").lower()
        if direction == "spike":
            arrow, dcolor = "⬆", "#1565C0"
        else:
            arrow, dcolor = "⬇", "#C62828"

        pct = item.get("pct_change", "")
        z = item.get("z_score", "")
        rows += f"""
        <tr style="background-color:{bg};">
            <td style="padding:9px 10px;font-size:13px;color:#333;border-bottom:1px solid #F0E8DA;
                       font-weight:600;">
                <span style="color:{dcolor};font-weight:700;">{arrow}</span> {item.get('location', '')}
            </td>
            <td style="padding:9px 10px;font-size:13px;color:#333;border-bottom:1px solid #F0E8DA;
                       text-align:center;font-weight:700;">{item.get('recent_value', '—')}</td>
            <td style="padding:9px 10px;font-size:13px;color:#666;border-bottom:1px solid #F0E8DA;
                       text-align:center;">{item.get('baseline_avg', '—')}</td>
            <td style="padding:9px 10px;font-size:13px;color:{dcolor};border-bottom:1px solid #F0E8DA;
                       text-align:center;font-weight:600;">{pct}</td>
            <td style="padding:9px 10px;font-size:12px;color:#888;border-bottom:1px solid #F0E8DA;
                       text-align:center;">{z}</td>
        </tr>
        """
    return f"""
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
           style="border:1px solid #F0E8DA;border-radius:6px;border-collapse:separate;overflow:hidden;">
        <tr style="background-color:#F57F17;">
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:left;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Location</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:center;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Today</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:center;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Avg</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:center;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">Δ%</th>
            <th style="padding:8px 10px;font-size:11px;color:#FFF;text-align:center;font-weight:600;
                       text-transform:uppercase;letter-spacing:0.3px;">z</th>
        </tr>
        {rows}
    </table>
    """


def _build_normal_section(items: list[str]) -> str:
    """Collapsed-style list of locations that looked normal."""
    if not items:
        return ""
    chips = "".join(
        f'<span style="display:inline-block;background:#EDE7F6;color:#5E35B1;'
        f'font-size:11px;padding:3px 9px;border-radius:10px;margin:2px;">{name}</span>'
        for name in items
    )
    return f"""
    <tr>
        <td style="padding:0 24px 20px 24px;">
            <h2 style="margin:0 0 8px 0;font-size:14px;color:#777;font-weight:600;">
                ✓ Normal ({len(items)} locations)
            </h2>
            <div style="line-height:1.9;">{chips}</div>
        </td>
    </tr>
    """


def build_email_subject(report_name: str, overall_status: str) -> str:
    """Build the email subject line with status indicator."""
    style = STATUS_COLORS.get(overall_status, STATUS_COLORS["yellow"])
    today = datetime.now().strftime("%m/%d/%Y")
    return f"{style['dot']} {report_name} — Daily Check {today}"
