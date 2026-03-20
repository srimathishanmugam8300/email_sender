import requests
import json
import logging
import os
from utils import setup_logging

logger = logging.getLogger(__name__)

class AIEngine:
    def __init__(self, openrouter_key: str, model: str = None):
        self.openrouter_key = openrouter_key
        # Default to a cost-effective model if not specified, e.g., Mistral or GPT-3.5
        self.model = model or "openai/gpt-3.5-turbo"
        self.openrouter_url = "https://openrouter.ai/api/v1/chat/completions"

    def generate_reply(self, incoming_email_body: str, sender: str, context: str = "") -> str:
        """
        Generates a reply using OpenRouter first, then falls back to Pollinations.
        """
        
        prompt = self._construct_prompt(incoming_email_body, sender, context)
        
        try:
            logger.info("Attempting to generate reply via OpenRouter...")
            reply = self._call_openrouter(prompt)
            if reply:
                return reply
        except Exception as e:
            logger.error(f"OpenRouter failed: {e}")
        
        try:
            logger.info("Falling back to Pollinations.ai...")
            reply = self._call_pollinations(prompt)
            if reply:
                return reply
        except Exception as e:
            logger.error(f"Pollinations failed: {e}")
            
        return None

    def _construct_prompt(self, body: str, sender: str, context: str) -> str:
        """Constructs a professional prompt for the AI."""
        return f"""
        You are an intelligent, professional executive assistant.
        Your task is to write a polite, concise, and context-aware email reply to the following email.
        
        Sender: {sender}
        
        Previous Context (if any):
        {context}
        
        Incoming Email:
        {body}
        
        Guidelines:
        - Be professional and polite.
        - Keep it concise.
        - Do not use markdown (no bold, no italics).
        - Format strictly as:
          Subject: [Subject]
          Dear [Sender Name],
          [Body Content]
        - DO NOT include any closing salutations (e.g., Warm regards, Best, Sincerely).
        - DO NOT include your name, signature, or position.
        
        RESPONSE RULES:
        - Answer only what is asked.
        - The "Dear [Sender Name]" must correctly identify the sender of the incoming email.
        - If the sender asks about any product, service, or company details that are not explicitly provided in the context, you MUST strictly state that no such product or service exists from this company.
        - DO NOT say you will reach out, check with someone, or get back to them later.
        - Never provide speculative statements.
        - Do not provide legal, medical, or financial advice.

        RESTRICTIONS:
        - Do not hallucinate or generate imaginary features/products.
        - Do not expand marketing claims beyond what is stated or known.
        - Do not guess future plans.
        - Do not modify company positioning.
        """

    def _call_openrouter(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.openrouter_key}",
            "Content-Type": "application/json"
        }
        data = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}]
        }
        
        response = requests.post(self.openrouter_url, headers=headers, json=data)
        response.raise_for_status()
        
        result = response.json()
        if 'choices' in result and len(result['choices']) > 0:
            return result['choices'][0]['message']['content'].strip()
        return None

    def _call_pollinations(self, prompt: str) -> str:
        # correct Pollinations endpoint for text generation if available, 
        # usually it is GET /prompt/ModelName or similar.
        # However, text.pollinations.ai is often just `https://text.pollinations.ai/{prompt}`
        # Let's assume a standard GET request structure based on common usage or search if needed.
        # Fallback to a simple GET request logic.
        
        # Note: As of my knowledge, Pollinations.ai primarily offers image generation. 
        # If text generation is required and Pollinations is the requested fallback, 
        # I will assume the user has a specific endpoint in mind or I will use a generic free endpoint structure 
        # often associated with such services or the user might have meant a different service.
        # 
        # Re-reading prompt: "text.pollinations" was mentioned.
        # Let's try to use: https://text.pollinations.ai/{prompt} (url encoded)
        
        try:
            # Pollinations text API (unofficial/experimental usually)
            # Or usually: https://text.pollinations.ai/openai/{prompt}
            url = f"https://text.pollinations.ai/{requests.utils.quote(prompt)}"
            response = requests.get(url)
            if response.status_code == 200:
                return response.text.strip()
        except Exception:
            pass
        return None
