"""
Configuration module for the Daily Donor Count Anomaly Reporter.
All settings are loaded from environment variables.
"""

import os
from dataclasses import dataclass


@dataclass
class Config:
    """Application configuration loaded from environment variables."""

    # Microsoft Graph API (Azure AD App Registration)
    azure_tenant_id: str = ""
    azure_client_id: str = ""
    azure_client_secret: str = ""

    # Email settings
    mailbox_user: str = ""  # The mailbox to read from (e.g., reports@company.com)
    email_subject_filter: str = "Donor"  # Subject line filter to find the report
    email_sender_filter: str = ""  # Optional: filter by sender address

    # Recipients (comma-separated email addresses)
    recipient_emails: str = ""

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

    # Report branding
    company_name: str = "Our Organization"
    report_name: str = "Daily Donor Count Report"
    full_report_url: str = ""  # Optional link to the full report online

    # --- Anomaly detection thresholds ---
    # A location is flagged as an OUTLIER if its most recent day deviates from its
    # own recent baseline (the mean of prior days) by more than these thresholds.
    # The AI uses BOTH a z-score test and a percentage-deviation test; a location is
    # flagged if EITHER is breached (and the absolute change is meaningful).
    outlier_z_threshold: float = 2.0       # standard deviations from the location's mean
    outlier_pct_threshold: float = 40.0    # percent deviation from the location's mean
    outlier_min_abs_change: int = 3        # ignore tiny absolute swings below this count
    flag_zero_locations: bool = True       # always flag locations reporting 0 donors

    # Stores entered only MONTHLY — a 0 on most days is legitimate for these, so they are
    # excluded from zero/outlier flagging entirely. Comma-separated, matched case-insensitively
    # as a substring (so "Home Pickups" also matches "Home Pickups ADC").
    monthly_entry_locations: str = "City Mission,Donation Station,Home Pickups"

    # Logging
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Config":
        """Load configuration from environment variables.

        Loads a local .env file if present (via python-dotenv) so that running
        `python main.py` locally picks up your values automatically. On hosted
        platforms like Render, real environment variables take precedence and a
        missing .env file is simply ignored.
        """
        try:
            from dotenv import load_dotenv

            # override=False → real environment variables win over .env entries
            load_dotenv(override=False)
        except ImportError:
            # python-dotenv not installed; rely on real environment variables only.
            pass

        return cls(
            azure_tenant_id=os.environ.get("AZURE_TENANT_ID", ""),
            azure_client_id=os.environ.get("AZURE_CLIENT_ID", ""),
            azure_client_secret=os.environ.get("AZURE_CLIENT_SECRET", ""),
            mailbox_user=os.environ.get("MAILBOX_USER", ""),
            email_subject_filter=os.environ.get("EMAIL_SUBJECT_FILTER", "Donor"),
            email_sender_filter=os.environ.get("EMAIL_SENDER_FILTER", ""),
            recipient_emails=os.environ.get("RECIPIENT_EMAILS", ""),
            openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
            openai_model=os.environ.get("OPENAI_MODEL", "gpt-4o"),
            company_name=os.environ.get("COMPANY_NAME", "Our Organization"),
            report_name=os.environ.get("REPORT_NAME", "Daily Donor Count Report"),
            full_report_url=os.environ.get("FULL_REPORT_URL", ""),
            outlier_z_threshold=float(os.environ.get("OUTLIER_Z_THRESHOLD", "2.0")),
            outlier_pct_threshold=float(os.environ.get("OUTLIER_PCT_THRESHOLD", "40.0")),
            outlier_min_abs_change=int(os.environ.get("OUTLIER_MIN_ABS_CHANGE", "3")),
            flag_zero_locations=os.environ.get("FLAG_ZERO_LOCATIONS", "true").lower()
            in ("1", "true", "yes"),
            monthly_entry_locations=os.environ.get(
                "MONTHLY_ENTRY_LOCATIONS", "City Mission,Donation Station,Home Pickups"
            ),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )

    def validate(self) -> list[str]:
        """Validate that all required config values are set. Returns list of errors."""
        errors = []
        required_fields = {
            "AZURE_TENANT_ID": self.azure_tenant_id,
            "AZURE_CLIENT_ID": self.azure_client_id,
            "AZURE_CLIENT_SECRET": self.azure_client_secret,
            "MAILBOX_USER": self.mailbox_user,
            "RECIPIENT_EMAILS": self.recipient_emails,
            "OPENAI_API_KEY": self.openai_api_key,
        }
        for name, value in required_fields.items():
            if not value:
                errors.append(f"Missing required environment variable: {name}")
        return errors

    @property
    def recipients_list(self) -> list[str]:
        """Parse comma-separated recipient emails into a list."""
        return [e.strip() for e in self.recipient_emails.split(",") if e.strip()]

    @property
    def monthly_entry_list(self) -> list[str]:
        """Parse comma-separated monthly-entry (excluded) location names into a list."""
        return [e.strip() for e in self.monthly_entry_locations.split(",") if e.strip()]
