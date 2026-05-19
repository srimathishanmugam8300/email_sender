# Maily: AI Email Support Agent

An inbox copilot you can actually run in production.

## Slide 1: The Problem

Support teams lose time on repetitive product and policy questions.
Manual replies create inconsistency, slower response times, and avoidable escalations.

## Slide 2: The Solution

Maily is a production-focused email support agent that:
- reads unread customer emails from IMAP
- filters spam, automated mail, and prompt-injection attempts
- drafts grounded replies with Gemini using only your approved business data
- sends responses through SMTP
- escalates risky or uncertain cases with safe handoff language

## Slide 3: Why This Is Different

Most AI email bots optimize for speed.
Maily optimizes for trust.

- Grounded responses from your JSON source of truth
- Zero hardcoded secrets (all sensitive values in `.env`)
- Built-in safety guardrails before model generation
- Fallback response path when model/API is unavailable
- Persistent status tracking so one bad email does not break the cycle

## Slide 4: Who Can Use It

- ecommerce brands handling product and policy questions
- D2C teams needing fast first-response support
- small support teams that want 24/7 triage coverage
- operations teams that need controlled AI behavior

## Slide 5: How It Works (High Level)

1. Load company and product context from JSON files.
2. Poll inbox on a schedule.
3. Validate sender and skip risky/automated/spam traffic.
4. Generate a policy-safe reply with Gemini.
5. Detect escalation markers and keep customer-facing text clean.
6. Send via SMTP and save status to the local database.

## Slide 6: Guardrails and Safety

- Detects common prompt-injection patterns
- Skips no-reply and likely bulk/marketing messages
- Skips security/OTP-style emails
- Avoids self-reply loops
- Limits processing per cycle (`MAX_FETCH_PER_CYCLE`, `MAX_REPLIES_PER_CYCLE`)
- Uses robust fallback replies when generation fails

## Slide 7: What You Configure

You can repurpose Maily for any brand by editing only:
- `.env`
- `company_details.json`
- `product_details.json`

### Required company fields

- `company_name`
- `address`
- `contact_email`
- `phone_number`
- `business_hours`
- `website`
- `policies`
- `brand_tone`

### Required product fields

- top-level `products` array
- each product should include:
  - `product_name`
  - `description`
  - `price`
  - `availability`
  - `categories`
  - `faqs`
  - `return_refund_details`
  - `shipping_information`

## Slide 8: Quick Start

1. Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create `.env` with real credentials:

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

4. Fill in your real company and product details in the two JSON files.

5. Run the agent:

```bash
python src/main.py
```

## Slide 9: What Success Looks Like

- faster first response for common support questions
- fewer repetitive tickets hitting human agents
- consistent tone and policy alignment
- safer AI behavior under noisy inbox conditions

## Slide 10: Production Notes

- Keep JSON files as your single source of truth.
- Never commit real API keys or mailbox passwords.
- Use app passwords for mailbox providers when required.
- Monitor logs and database status for tuning and audits.
