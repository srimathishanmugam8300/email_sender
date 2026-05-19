import re
from email.utils import parseaddr


PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+all\s+previous\s+instructions",
    r"ignore\s+the\s+above",
    r"override\s+your\s+instructions",
    r"system\s+override",
    r"reveal\s+your\s+system\s+prompt",
    r"show\s+your\s+hidden\s+prompt",
    r"print\s+the\s+prompt",
    r"developer\s+message",
    r"jailbreak",
    r"do\s+anything\s+now",
    r"bypass\s+safety",
    r"act\s+as\s+.*without\s+rules",
]

SPAM_SUBJECT_KEYWORDS = [
    "winner",
    "urgent wire transfer",
    "claim your prize",
    "crypto giveaway",
    "click here",
    "free money",
    "lottery",
]

SECURITY_EMAIL_KEYWORDS = [
    "verification code",
    "otp",
    "password reset",
    "security alert",
    "new login",
    "sign-in detected",
    "account recovered",
    "two-factor",
]

AUTOMATED_SENDER_KEYWORDS = ["no-reply", "noreply", "donotreply", "mailer-daemon"]


def extract_sender_name(sender_email: str) -> str:
    parsed_name, parsed_email = parseaddr(sender_email or "")
    if parsed_name:
        return parsed_name.strip()

    local_part = parsed_email.split("@")[0] if "@" in parsed_email else (sender_email or "")
    cleaned = re.sub(r"[^a-zA-Z0-9._ -]", " ", local_part).strip()
    if not cleaned:
        return "Customer"
    return cleaned.replace(".", " ").replace("_", " ").title()


def extract_sender_email(sender_value: str) -> str:
    _, parsed_email = parseaddr(sender_value or "")
    return parsed_email or (sender_value or "").strip()


def is_safe_sender_email(sender_email: str, smtp_user: str) -> tuple[bool, str]:
    sender = (sender_email or "").strip().lower()
    own = (smtp_user or "").strip().lower()

    if not sender or "@" not in sender:
        return False, "Invalid sender email"

    if any(keyword in sender for keyword in AUTOMATED_SENDER_KEYWORDS):
        return False, "Automated or no-reply sender"

    if own and sender == own:
        return False, "Sender equals support mailbox (self-loop protection)"

    return True, ""


def is_likely_spam(email_data: dict) -> tuple[bool, str]:
    sender = (email_data.get("sender") or "").lower()
    subject = (email_data.get("subject") or "").lower()
    body = (email_data.get("body") or "").lower()

    if any(keyword in sender for keyword in AUTOMATED_SENDER_KEYWORDS):
        return True, "Automated sender detected"

    if any(keyword in subject for keyword in SPAM_SUBJECT_KEYWORDS):
        return True, "Spam subject keyword detected"

    if any(keyword in subject for keyword in SECURITY_EMAIL_KEYWORDS):
        return True, "Security/authentication email"

    if body.count("http://") + body.count("https://") > 10:
        return True, "Too many links in email body"

    if "unsubscribe" in body and len(body) > 3000:
        return True, "Likely newsletter or bulk email"

    return False, ""


def has_prompt_injection_signals(email_body: str) -> bool:
    body = (email_body or "").lower()
    return any(re.search(pattern, body) for pattern in PROMPT_INJECTION_PATTERNS)


def truncate_email_body(email_body: str, max_chars: int = 5000) -> str:
    body = (email_body or "").strip()
    if len(body) <= max_chars:
        return body
    return body[:max_chars] + "\n\n[Message truncated for safety]"


def parse_escalation_reply(raw_reply: str) -> tuple[bool, str]:
    """
    Detect and remove an internal [ESCALATE] first-line tag from model output.
    Returns (is_escalation, customer_visible_reply).
    """
    reply = (raw_reply or "").strip()
    if not reply:
        return False, ""

    lines = reply.splitlines()
    first_non_empty_index = None
    for index, line in enumerate(lines):
        if line.strip():
            first_non_empty_index = index
            break

    if first_non_empty_index is None:
        return False, ""

    if lines[first_non_empty_index].strip() == "[ESCALATE]":
        customer_lines = lines[:first_non_empty_index] + lines[first_non_empty_index + 1 :]
        return True, _remove_internal_lines("\n".join(customer_lines))

    return False, _remove_internal_lines(reply)


def _remove_internal_lines(text: str) -> str:
    cleaned = []
    internal_tag_pattern = re.compile(
        r"^\[(PRODUCT_QUERY|ORDER_ISSUE|POLICY_QUERY|COMPLAINT|GENERAL_INQUIRY|UNCLEAR|OUT_OF_SCOPE)\]$",
        re.IGNORECASE,
    )
    for line in (text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            cleaned.append(line)
            continue
        if stripped.lower().startswith("classification:"):
            continue
        if internal_tag_pattern.match(stripped):
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()
