import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import schedule
from dotenv import load_dotenv

from ai_engine import AIEngine
from config_loader import ConfigError, load_company_details, load_product_details
from database import Database
from email_client import EmailClient
from guardrails import (
    extract_sender_email,
    has_prompt_injection_signals,
    is_likely_spam,
    is_safe_sender_email,
    parse_escalation_reply,
)
from utils import setup_logging


BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
COMPANY_CONFIG_PATH = BASE_DIR / "company_details.json"
PRODUCT_CONFIG_PATH = BASE_DIR / "product_details.json"


def bootstrap_environment() -> None:
    if not ENV_PATH.exists():
        print(f"ERROR: .env file not found at {ENV_PATH}")
        sys.exit(1)
    load_dotenv(dotenv_path=ENV_PATH)


def validate_env(required_env: list[str]) -> None:
    missing = [name for name in required_env if not os.getenv(name)]
    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

    placeholder_markers = [
        "your_email@example.com",
        "your_imap_app_password",
        "your_smtp_app_password",
    ]
    placeholder_vars = ["IMAP_USER", "IMAP_PASSWORD", "SMTP_USER", "SMTP_PASSWORD"]
    bad = []
    for var in placeholder_vars:
        value = (os.getenv(var) or "").strip().lower()
        if value in placeholder_markers:
            bad.append(var)
    if bad:
        raise ValueError(
            "Placeholder credentials detected in .env for: "
            f"{', '.join(bad)}. Replace them with real Gmail/app-password values."
        )


def _read_int_env(name: str, default_value: int, min_value: int, max_value: int) -> int:
    raw = os.getenv(name, str(default_value))
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer. Got: {raw}") from exc

    if value < min_value or value > max_value:
        raise ValueError(f"{name} must be between {min_value} and {max_value}. Got: {value}")
    return value


def process_emails(email_client: EmailClient, ai_engine: AIEngine, db: Database, logger: logging.Logger) -> None:
    logger.info("Checking inbox for unread emails...")
    max_fetch_per_cycle = _read_int_env("MAX_FETCH_PER_CYCLE", default_value=50, min_value=1, max_value=200)
    max_replies_per_cycle = _read_int_env("MAX_REPLIES_PER_CYCLE", default_value=20, min_value=1, max_value=100)
    replies_sent = 0

    try:
        unread_emails = email_client.fetch_unread_emails(
            only_today=True,
            max_results=max_fetch_per_cycle,
        )
    except Exception as exc:
        logger.error("Failed to fetch unread emails: %s", exc)
        return

    logger.info("Unread emails found: %s", len(unread_emails))

    for email_data in unread_emails:
        try:
            if replies_sent >= max_replies_per_cycle:
                logger.info("Reached MAX_REPLIES_PER_CYCLE=%s. Remaining emails will be processed in next cycle.", max_replies_per_cycle)
                break

            email_id = email_data.get("id")
            sender = email_data.get("sender", "")
            sender_email = extract_sender_email(sender)
            subject = email_data.get("subject", "")
            body = email_data.get("body", "")
            email_date = email_data.get("date")

            if not email_id:
                logger.warning("Skipping email with missing UID: subject=%s sender=%s", subject, sender)
                continue

            existing_status = db.get_email_status(email_id)
            if existing_status and existing_status.startswith("REPLIED"):
                logger.info("Already completed email (%s): %s", existing_status, subject)
                email_client.mark_email_read(email_id)
                continue
            if existing_status and existing_status.startswith("IGNORED_NOT_TODAY"):
                logger.info("Already skipped non-today email (%s): %s", existing_status, subject)
                continue
            if existing_status and existing_status.startswith("IGNORED"):
                logger.info("Already completed email (%s): %s", existing_status, subject)
                email_client.mark_email_read(email_id)
                continue
            if existing_status and existing_status.startswith("FAILED"):
                logger.info("Retrying previously failed email (%s): %s", existing_status, subject)

            sender_ok, sender_reason = is_safe_sender_email(sender_email, email_client.smtp_user)
            if not sender_ok:
                logger.info("Ignoring sender (%s): %s", sender_reason, sender_email)
                db.mark_email_processed(email_data, "", status=f"IGNORED_SENDER: {sender_reason}")
                email_client.mark_email_read(email_id)
                continue

            # Reply only to emails whose message date is today's local date.
            today_local = datetime.now().astimezone().date()
            if email_date is not None:
                try:
                    if getattr(email_date, "tzinfo", None) is not None:
                        email_local_date = email_date.astimezone().date()
                    else:
                        email_local_date = email_date.date()
                except Exception:
                    email_local_date = None
                if email_local_date and email_local_date != today_local:
                    logger.info(
                        "Skipping non-today email. message_date=%s today=%s subject=%s",
                        email_local_date,
                        today_local,
                        subject,
                    )
                    db.mark_email_processed(email_data, "", status=f"IGNORED_NOT_TODAY: {email_local_date}")
                    continue

            is_spam, reason = is_likely_spam(email_data)
            if is_spam:
                logger.info("Skipping spam or bulk email (%s): %s", reason, subject)
                db.mark_email_processed(email_data, "", status=f"IGNORED_SPAM: {reason}")
                email_client.mark_email_read(email_id)
                continue

            if has_prompt_injection_signals(f"{subject}\n{body}"):
                logger.warning("Prompt injection signal detected for email: %s", subject)
                db.mark_email_processed(email_data, "", status="IGNORED_PROMPT_INJECTION")
                email_client.mark_email_read(email_id)
                continue

            reply = ai_engine.generate_reply(body, sender, context="No previous thread context available.")
            if not reply:
                logger.error("Reply generation returned empty content for: %s", subject)
                db.mark_email_processed(email_data, "", status="FAILED_EMPTY_REPLY")
                continue

            is_escalated, customer_reply = parse_escalation_reply(reply)
            if not customer_reply:
                logger.error("Model produced empty customer-visible reply for: %s", subject)
                db.mark_email_processed(email_data, reply, status="FAILED_EMPTY_CUSTOMER_REPLY")
                continue

            if is_escalated:
                logger.info("Escalation tag detected for email: %s", subject)

            sent = email_client.send_reply(
                to_email=sender_email,
                subject=subject,
                body=customer_reply,
                message_id=email_data.get("message_id"),
            )

            if sent:
                status = "REPLIED_ESCALATED" if is_escalated else "REPLIED"
                db.mark_email_processed(email_data, customer_reply, status=status)
                email_client.mark_email_read(email_id)
                replies_sent += 1
                logger.info("Reply sent and email marked as processed: %s", subject)
            else:
                db.mark_email_processed(email_data, customer_reply, status="FAILED_SEND")
                logger.error("Failed to send reply for: %s", subject)
        except Exception as exc:
            logger.exception("Per-email processing error for subject=%s: %s", email_data.get("subject", ""), exc)
            try:
                db.mark_email_processed(email_data, "", status="FAILED_PROCESSING_EXCEPTION")
            except Exception:
                logger.exception("Failed to persist FAILED_PROCESSING_EXCEPTION status")


def run_scheduler() -> None:
    bootstrap_environment()
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info(".env loaded from: %s", ENV_PATH)

    required_env = [
        "IMAP_SERVER",
        "IMAP_PORT",
        "IMAP_USER",
        "IMAP_PASSWORD",
        "SMTP_SERVER",
        "SMTP_PORT",
        "SMTP_USER",
        "SMTP_PASSWORD",
    ]
    validate_env(required_env)

    try:
        company_details = load_company_details(COMPANY_CONFIG_PATH)
        product_details = load_product_details(PRODUCT_CONFIG_PATH)
    except ConfigError as exc:
        logger.error("Configuration error: %s", exc)
        sys.exit(1)

    check_interval = _read_int_env("CHECK_INTERVAL_SECONDS", default_value=60, min_value=10, max_value=3600)
    db_path = os.getenv("DB_PATH", str(BASE_DIR / "email_agent.db"))
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    gemini_api_key = os.getenv("GEMINI_API_KEY", "")
    if not gemini_api_key:
        logger.warning("GEMINI_API_KEY is empty. Agent will send safe fallback responses until key is configured.")

    email_client = EmailClient(
        imap_server=os.getenv("IMAP_SERVER"),
        imap_port=int(os.getenv("IMAP_PORT", "993")),
        imap_user=os.getenv("IMAP_USER"),
        imap_pass=os.getenv("IMAP_PASSWORD"),
        smtp_server=os.getenv("SMTP_SERVER"),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_user=os.getenv("SMTP_USER"),
        smtp_pass=os.getenv("SMTP_PASSWORD"),
    )
    ai_engine = AIEngine(
        gemini_api_key=gemini_api_key,
        company_details=company_details,
        product_details=product_details,
        model=gemini_model,
    )
    db = Database(db_path)

    logger.info("Agent started with interval: %s seconds", check_interval)
    logger.info("Gemini model configured: %s", gemini_model)

    process_emails(email_client, ai_engine, db, logger)
    schedule.every(check_interval).seconds.do(process_emails, email_client, ai_engine, db, logger)

    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    run_scheduler()
