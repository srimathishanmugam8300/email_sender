# Production Email Support Agent (Gemini + Verified JSON Data)

This agent checks unread emails, filters spam/risky content, generates safe support replies with Gemini, and sends responses through SMTP.

It is reusable for any company by changing only:
- `.env`
- `company_details.json`
- `product_details.json`

## Core guarantees

- Replies are generated using only verified config data from JSON files.
- If information is missing, the agent states:  
  `This information is not available in our current support records.`
- API keys are loaded securely from `.env` (not hardcoded).
- Spam and suspicious prompt-injection emails are filtered.
- Production-safe fallback messages are used on generation failures.

## Setup

1. Create and activate virtual environment:
```bash
python -m venv venv
venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Fill `.env` with real values:
```ini
IMAP_SERVER=imap.gmail.com
IMAP_PORT=993
IMAP_USER=your_email@example.com
IMAP_PASSWORD=your_imap_app_password

SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@example.com
SMTP_PASSWORD=your_smtp_app_password

GEMINI_API_KEY=your_real_gemini_key
GEMINI_MODEL=gemini-2.5-flash-lite
CHECK_INTERVAL_SECONDS=60
MAX_FETCH_PER_CYCLE=50
MAX_REPLIES_PER_CYCLE=20
DB_PATH=email_agent.db
```

4. Replace sample values in:
- `company_details.json`
- `product_details.json`

5. Run:
```bash
python src/main.py
```

## JSON requirements

`company_details.json` must include:
- `company_name`
- `address`
- `contact_email`
- `phone_number`
- `business_hours`
- `website`
- `policies`
- `brand_tone`

`product_details.json` must include:
- top-level `products` array
- each product must include:
  - `product_name`
  - `description`
  - `price`
  - `availability`
  - `categories`
  - `faqs`
  - `return_refund_details`
  - `shipping_information`

## Production notes

- Keep JSON files as the single source of truth.
- Never put real API keys in git.
- Use app passwords for IMAP/SMTP providers where required.
- The agent ignores no-reply/automated and security-auth emails.
- Prompt-injection style instructions are filtered before reply generation.
- Reply processing is isolated per email so one bad message does not crash the whole cycle.
