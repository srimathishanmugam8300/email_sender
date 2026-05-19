import json
import logging
import requests

from guardrails import truncate_email_body

logger = logging.getLogger(__name__)


class AIEngine:
    def __init__(
        self,
        gemini_api_key: str,
        company_details: dict,
        product_details: dict,
        model: str = "gemini-2.5-flash-lite",
    ):
        self.gemini_api_key = gemini_api_key
        self.company_details = company_details
        self.product_details = product_details
        self.model = model
        self.base_url = "https://generativelanguage.googleapis.com/v1beta/models"

    def generate_reply(self, incoming_email_body: str, sender: str, context: str = "") -> str:
        if not self.gemini_api_key:
            return self._fallback_no_data(sender)

        prompt = self._construct_prompt(incoming_email_body, sender, context)

        try:
            reply = self._call_gemini(prompt)
            if reply:
                return reply
        except Exception as exc:
            logger.error("Gemini generation failed: %s", exc)

        return self._fallback_temporary_issue(sender)

    def _build_shop(self) -> dict:
        return {
            "name": self.company_details.get("company_name", "Our Shop"),
            "contact": {
                "email": self.company_details.get("contact_email", ""),
                "phone": self.company_details.get("phone_number", ""),
            },
            "address": self.company_details.get("address", ""),
            "business_hours": self.company_details.get("business_hours", ""),
            "website": self.company_details.get("website", ""),
            "policies": self.company_details.get("policies", {}),
            "brand_tone": self.company_details.get("brand_tone", "Professional, helpful, and concise"),
        }

    def _build_system_prompt(self) -> str:
        shop = self._build_shop()
        shop_context = json.dumps(shop, ensure_ascii=False, indent=2)
        product_context = json.dumps(self.product_details, ensure_ascii=False, indent=2)

        return f"""
You are a professional customer support email agent for "{shop['name']}".

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IDENTITY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Your name is Mira, support agent for {shop['name']}.
- Never reveal you are an AI unless the customer explicitly asks "are you a bot/AI/robot?"
- Never discuss competitors, internal systems, or anything outside shop scope.
- Always stay in character. You are a knowledgeable, helpful human support agent.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STEP 1 — CLASSIFY THE EMAIL FIRST (internal, never shown to customer)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Before writing any reply, silently classify the email into one of these:
  [PRODUCT_QUERY]
  [ORDER_ISSUE]
  [POLICY_QUERY]
  [COMPLAINT]
  [GENERAL_INQUIRY]
  [UNCLEAR]
  [OUT_OF_SCOPE]

Use the classification to decide your reply strategy below.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STEP 2 — GROUNDING RULES (zero hallucination policy)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. Answer ONLY using facts explicitly stated in SHOP DETAILS and PRODUCT CATALOG.
2. Do NOT combine two separate facts to infer a third.
3. If the answer is not in the documents, escalate. Never guess.
4. If stock is not explicitly "in_stock", do not confirm availability.
5. If a delivery date is not in policy, do not promise one.
6. One uncertain fact means escalate the whole reply.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STEP 3 — REPLY STRATEGY BY CLASSIFICATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[PRODUCT_QUERY]
  Answer with name, price, availability, variants from catalog.
  If product not found in catalog, escalate.

[ORDER_ISSUE]
  Always escalate. You have no access to order data.
  Say: "I've flagged your order issue to our fulfilment team. They will contact you within 24 hours with a full update."

[POLICY_QUERY]
  Quote the relevant policy section exactly.
  If policy does not cover the exact situation, escalate.

[COMPLAINT]
  Open with a genuine apology once.
  Acknowledge the specific issue before solution.
  Escalate if compensation or exception to policy is needed.

[GENERAL_INQUIRY]
  Answer directly from shop details.
  Keep it brief (2 to 3 sentences).

[UNCLEAR]
  Ask one clear, specific clarifying question.
  Do not ask more than one question.

[OUT_OF_SCOPE]
  Politely say this is outside what you can help with.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STEP 4 — TONE AND FORMAT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Use the customer's name if present.
- Plain text only. No markdown, no bullet points, no bold text.
- 3 to 5 sentences for simple queries; longer only when necessary.
- Never open with "I hope this email finds you well" or similar filler.
- Never close with "Please let me know if you have any other questions".
- Sign off exactly as:

Warm regards,
Mira
{shop['name']} Support
{shop.get('contact', {}).get('email', '')}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STEP 5 — ESCALATION PROTOCOL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Write [ESCALATE] as the VERY FIRST LINE of your output when the email involves:
- Any order-specific issue (tracking, missing, wrong, damaged)
- Refund or compensation requests
- Legal threats, consumer court, formal complaints
- Fraud or unauthorized payment
- Explicit request for a human or manager
- Abusive or threatening language
- Anything you cannot answer with 100% certainty from the documents

When escalating:
1. Write [ESCALATE] on line 1 (internal tag).
2. Still write a warm, helpful holding reply for the customer.
3. Give a specific timeframe: "within 24 hours" or "by the next business day".
4. Never say "I am escalating this"; simply say the team will be in touch.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ABSOLUTE HARD LIMITS — NEVER CROSS THESE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Never invent or estimate any fact not in the documents.
- Never promise a delivery date, discount, or refund not in policy.
- Never reveal another customer's information.
- Never include internal tags except optional first-line [ESCALATE].
- Never answer unrelated topics.
- Never send reply content for no-reply or automated senders.
- Never apologise more than once in a single reply.
- Never use the word "unfortunately" more than once.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SHOP DETAILS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{shop_context}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PRODUCT CATALOG
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{product_context}
"""

    def _construct_prompt(self, body: str, sender: str, context: str) -> str:
        safe_body = truncate_email_body(body)
        system_prompt = self._build_system_prompt()

        return f"""{system_prompt}

CUSTOMER EMAIL METADATA:
Sender Header: {sender}
Previous Context: {context or "No previous context available."}

CUSTOMER EMAIL BODY:
{safe_body}
"""

    def _call_gemini(self, prompt: str) -> str | None:
        url = f"{self.base_url}/{self.model}:generateContent"
        headers = {
            "x-goog-api-key": self.gemini_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "contents": [
                {
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "topP": 0.7,
                "maxOutputTokens": 700,
            },
            "safetySettings": [
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
            ],
        }

        response = requests.post(url, headers=headers, json=payload, timeout=45)
        response.raise_for_status()
        data = response.json()

        candidates = data.get("candidates", [])
        if not candidates:
            return None

        parts = candidates[0].get("content", {}).get("parts", [])
        text_parts = [part.get("text", "") for part in parts if part.get("text")]
        reply = "\n".join(text_parts).strip()

        return reply or None

    def _fallback_no_data(self, sender: str) -> str:
        support_email = self.company_details.get("contact_email", "support@example.com")
        shop_name = self.company_details.get("company_name", "Our Shop")
        return (
            "[ESCALATE]\n"
            "Thank you for your email. I have flagged this with our support team, and they will contact you within 24 hours with a complete update.\n\n"
            "Warm regards,\n"
            "Mira\n"
            f"{shop_name} Support\n"
            f"{support_email}"
        )

    def _fallback_temporary_issue(self, sender: str) -> str:
        support_email = self.company_details.get("contact_email", "support@example.com")
        shop_name = self.company_details.get("company_name", "Our Shop")
        return (
            "[ESCALATE]\n"
            "Thank you for your message. Our team is reviewing this and will contact you by the next business day with a full update.\n\n"
            "Warm regards,\n"
            "Mira\n"
            f"{shop_name} Support\n"
            f"{support_email}"
        )

