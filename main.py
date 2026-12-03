"""
Daily Donor Count Anomaly Reporter — Main Entry Point

Orchestrates the complete pipeline:
1. Fetch the latest Daily Donor Count report email from Microsoft 365
2. Download and parse the PDF attachment
3. Use AI to flag zero-donor locations and statistical outliers
4. Send a polished HTML email to the recipient list
"""

# First, before requests and the OpenAI client are imported below. Does nothing
# unless OTEL_EXPORTER_OTLP_ENDPOINT is set (see tracing.py).
import tracing

tracing.setup_tracing()

import logging
import sys

from config import Config
from graph_client import GraphClient
from pdf_extractor import extract_pdf_content
from summarizer import generate_summary
from email_template import render_email, build_email_subject


def setup_logging(level: str) -> None:
    """Configure structured logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )


def main() -> None:
    """Run the complete donor-count anomaly pipeline."""
    config = Config.from_env()
    setup_logging(config.log_level)
    logger = logging.getLogger("main")

    logger.info("=" * 60)
    logger.info("🫶 Daily Donor Count Anomaly Reporter — Starting")
    logger.info("=" * 60)

    errors = config.validate()
    if errors:
        for error in errors:
            logger.error(error)
        logger.error("❌ Configuration invalid. Please set all required environment variables.")
        sys.exit(1)

    logger.info(f"Report: {config.report_name}")
    logger.info(f"Mailbox: {config.mailbox_user}")
    logger.info(f"Recipients: {', '.join(config.recipients_list)}")
    logger.info(f"AI Model: {config.openai_model}")
    logger.info(
        f"Thresholds: z>={config.outlier_z_threshold}, "
        f"pct>={config.outlier_pct_threshold}%, min_abs={config.outlier_min_abs_change}"
    )

    # Step 1: Find the latest donor report email
    logger.info("")
    logger.info("📧 STEP 1: Finding latest donor count report email...")
    graph = GraphClient(config)

    email_msg = graph.find_latest_report_email()
    if not email_msg:
        logger.error("❌ No donor count report email found. Exiting.")
        sys.exit(1)

    if not email_msg.get("hasAttachments"):
        logger.error("❌ Email found but has no attachments. Exiting.")
        sys.exit(1)

    # Step 2: Download the PDF attachment
    logger.info("")
    logger.info("📥 STEP 2: Downloading PDF attachment...")
    pdf_path = graph.download_pdf_attachment(email_msg["id"])
    if not pdf_path:
        logger.error("❌ Could not download PDF attachment. Exiting.")
        sys.exit(1)

    # Step 3: Extract content from PDF
    logger.info("")
    logger.info("📄 STEP 3: Extracting donor counts from PDF...")
    try:
        report_content = extract_pdf_content(pdf_path)
    except Exception as e:
        logger.error(f"❌ Failed to extract PDF content: {e}")
        sys.exit(1)

    if not report_content.strip():
        logger.error("❌ No content extracted from PDF. The file may be image-based.")
        sys.exit(1)

    logger.info(f"✅ Extracted {len(report_content):,} characters from PDF")

    # Step 4: Run anomaly analysis
    logger.info("")
    logger.info("🤖 STEP 4: Detecting zero-donor locations and outliers via OpenAI...")
    try:
        summary = generate_summary(report_content, config)
    except Exception as e:
        logger.error(f"❌ Failed to generate analysis: {e}")
        sys.exit(1)

    overall_status = summary.get("overall_status", "yellow")
    totals = summary.get("totals", {})
    logger.info(
        f"✅ Analysis: {totals.get('zero_count', 0)} zero(s), "
        f"{totals.get('outlier_count', 0)} outlier(s), status: {overall_status}"
    )

    # Step 5: Render HTML email
    logger.info("")
    logger.info("✉️  STEP 5: Rendering HTML email...")
    html_body = render_email(
        summary=summary,
        report_name=config.report_name,
        company_name=config.company_name,
        full_report_url=config.full_report_url,
    )
    email_subject = build_email_subject(config.report_name, overall_status)
    logger.info(f"✅ Email rendered ({len(html_body):,} chars)")
    logger.info(f"   Subject: {email_subject}")

    # Step 6: Send email
    logger.info("")
    logger.info("📤 STEP 6: Sending email to recipients...")
    try:
        graph.send_html_email(
            subject=email_subject,
            html_body=html_body,
            recipients=config.recipients_list,
        )
    except Exception as e:
        logger.error(f"❌ Failed to send email: {e}")
        sys.exit(1)

    # Cleanup temp file
    try:
        pdf_path.unlink()
        pdf_path.parent.rmdir()
    except OSError:
        pass

    logger.info("")
    logger.info("=" * 60)
    logger.info("✅ SUCCESS — Daily donor check sent!")
    logger.info(f"   Recipients: {', '.join(config.recipients_list)}")
    logger.info("=" * 60)


if __name__ == "__main__":
    tracing.run_job(main)
