import imaplib
import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

IMAP_SERVER = os.getenv("IMAP_SERVER", "imap.gmail.com")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
EMAIL = os.getenv("IMAP_USER")
PASSWORD = os.getenv("IMAP_PASSWORD")

if not EMAIL or not PASSWORD:
    raise SystemExit("IMAP_USER or IMAP_PASSWORD missing in .env")

try:
    mail = imaplib.IMAP4_SSL(IMAP_SERVER, IMAP_PORT)
    mail.login(EMAIL, PASSWORD)
    print("IMAP connection successful")
    mail.logout()
except Exception as exc:
    print(f"IMAP failed: {exc}")

