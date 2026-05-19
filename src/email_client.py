import smtplib
import logging
from datetime import date
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid

from imap_tools import MailBox, AND

logger = logging.getLogger(__name__)


class EmailClient:

    def __init__(
        self,
        imap_server,
        imap_port,
        imap_user,
        imap_pass,
        smtp_server,
        smtp_port,
        smtp_user,
        smtp_pass,
    ):

        # IMAP CONFIG
        self.imap_server = imap_server
        self.imap_port = int(imap_port)
        self.imap_user = imap_user
        self.imap_pass = imap_pass

        # SMTP CONFIG
        self.smtp_server = smtp_server
        self.smtp_port = int(smtp_port)
        self.smtp_user = smtp_user
        self.smtp_pass = smtp_pass

    def _safe_close_logout(self, mailbox):
        if not mailbox:
            return

        try:
            # Some IMAP servers behave better when selected mailbox is closed first.
            mailbox.client.close()
        except Exception:
            pass

        try:
            mailbox.logout()
        except Exception:
            pass

    def _normalize_header_value(self, value):
        if isinstance(value, (list, tuple)):
            return str(value[0]) if value else ""
        return str(value or "")

    def _clean_header_value(self, value: str, max_len: int = 250) -> str:
        text = str(value or "")
        # Prevent header-injection via CR/LF characters.
        text = text.replace("\r", " ").replace("\n", " ").strip()
        return text[:max_len]


    # ==========================
    # FETCH UNREAD EMAILS
    # ==========================
    def fetch_unread_emails(self, mark_seen=False, only_today=False, max_results=100):

        logger.info("Connecting to Gmail IMAP...")

        emails = []
        mailbox = None
        max_results = max(1, int(max_results or 100))

        try:

            mailbox = MailBox(
                host=self.imap_server,
                port=self.imap_port,
                timeout=30
            )
            mailbox.login(
                username=self.imap_user,
                password=self.imap_pass,
                initial_folder="INBOX"
            )

            logger.info("IMAP connection successful")

            criteria = AND(seen=False, date_gte=date.today()) if only_today else AND(seen=False)
            messages = mailbox.fetch(
                criteria=criteria,
                mark_seen=mark_seen,
                reverse=True,
                limit=max_results,
                bulk=25,
            )

            for msg in messages:
                if len(emails) >= max_results:
                    break
                try:
                    subject_text = str(msg.subject or "")
                    # Keep logs concise on large inboxes.
                    if len(emails) < 5 or (len(emails) + 1) % 25 == 0:
                        logger.info("New email detected: %s", subject_text)

                    email_data = {
                        "id": str(msg.uid or ""),
                        "sender": str(msg.from_ or ""),
                        "subject": subject_text,
                        "body": str(msg.text or msg.html or ""),
                        "date": msg.date,
                        "message_id": self._normalize_header_value(msg.headers.get("Message-ID")),
                        "references": self._normalize_header_value(msg.headers.get("References")),
                    }

                    emails.append(email_data)
                except Exception as item_error:
                    logger.warning(f"Skipping one malformed message during fetch: {item_error}")
                    continue

        except Exception as e:

            logger.error(f"IMAP fetch failed: {e}")
        finally:
            self._safe_close_logout(mailbox)

        logger.info("Total unread emails fetched (capped): %s", len(emails))

        return emails


    # ==========================
    # MARK EMAIL AS READ
    # ==========================
    def mark_email_read(self, email_id):

        logger.info(f"Marking email as read: {email_id}")
        mailbox = None

        try:

            mailbox = MailBox(
                host=self.imap_server,
                port=self.imap_port,
                timeout=30
            )
            mailbox.login(
                username=self.imap_user,
                password=self.imap_pass,
                initial_folder="INBOX"
            )

            mailbox.flag(email_id, "\\Seen", True)

            logger.info("Email marked as read")

        except Exception as e:

            logger.error(f"Failed to mark email as read: {e}")
        finally:
            self._safe_close_logout(mailbox)


    # ==========================
    # SEND REPLY EMAIL
    # ==========================
    def send_reply(self, to_email, subject, body, message_id=None):

        logger.info(f"Preparing reply to: {to_email}")

        try:
            to_email = self._clean_header_value(to_email, max_len=320)
            subject = self._clean_header_value(subject, max_len=250)
            body = str(body or "")[:12000]
            message_id = self._clean_header_value(message_id, max_len=320) if message_id else None

            if not to_email or "@" not in to_email:
                logger.error("SMTP send blocked: invalid recipient address")
                return False

            msg = MIMEText(body, "plain", "utf-8")

            if not subject.lower().startswith("re:"):
                msg["Subject"] = f"Re: {subject}"
            else:
                msg["Subject"] = subject

            msg["From"] = self.smtp_user

            msg["To"] = to_email

            msg["Date"] = formatdate(localtime=True)

            msg["Message-ID"] = make_msgid()

            if message_id:
                msg["In-Reply-To"] = message_id
                msg["References"] = message_id


            logger.info("Connecting to SMTP server...")

            with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=30) as server:

                server.ehlo()

                server.starttls()

                server.ehlo()

                server.login(self.smtp_user, self.smtp_pass)

                server.sendmail(
                    self.smtp_user,
                    to_email,
                    msg.as_string()
                )

                logger.info("Reply sent successfully")

                return True


        except Exception as e:

            logger.error(f"SMTP send failed: {e}")

            return False
