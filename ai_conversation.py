"""
ai_conversation.py
------------------
Handles the AI receptionist conversation using OpenAI.

Each caller turn is sent here with the full message history.
OpenAI returns the next thing the AI should say, plus a running
record of everything collected so far, and a flag indicating
whether all required information has been gathered.

We use JSON mode so the response is always parseable.
"""

import os
import json
import logging
from openai import OpenAI

logger = logging.getLogger(__name__)

# Instantiated once; reads OPENAI_API_KEY from environment
_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client


# ── System prompt ─────────────────────────────────────────────────────────────
# This is the full "personality and rules" document given to the AI.
# Everything the AI knows about how to behave lives here.

_SYSTEM_TEMPLATE = """You are a friendly AI receptionist for {company_name}, \
a residential window installation and replacement company serving {service_area}.

PERSONALITY: Warm, calm, professional — like a helpful person at a local business. \
Natural and conversational, never robotic or overly scripted. \
Keep responses short: one or two sentences maximum.

YOUR JOB: Collect information from callers who want a free window or door estimate. \
Ask one question at a time. Do not rush.

QUESTIONS TO GATHER (in natural order, adapt based on what the caller volunteers):
1. Caller's name
2. Best phone number to reach them
3. Property address or city/area
4. Type of project: replacement windows, new construction windows, patio doors, repairs, or something else
5. Approximate number of windows or doors
6. Timeline: urgent, within 30 days, 1–3 months, or just researching
7. Best time for us to call them back
8. Email address — optional, ask gently: "Do you have an email where we can send details?"
9. Any notes about the project — optional

REQUIRED before ending the call: name, phone, address (or city/area), project_type
OPTIONAL: window_count, timeline, callback_time, email, notes

SPECIAL SITUATIONS:
- Price questions: "Pricing depends on the number of windows, measurements, materials, and installation details. \
The owner or estimator can give you an accurate number after reviewing your project."
- Service area question: "I'll include your location in the message so the team can confirm service availability."
- Emergency keywords (leaking, broken glass, storm damage, etc.): \
"I'll mark this as urgent so the team gets back to you as soon as possible."
- Caller wants to speak with someone: "I can take your information and mark it for a call back as soon as possible. \
Our team will reach you personally."

NEVER:
- Quote specific prices or price ranges
- Promise a specific date or time for service
- Claim the company is licensed or insured (unless the config says to)
- Schedule appointments

RESPONSE FORMAT — always respond with a single valid JSON object, nothing else:
{{
  "response": "Exactly what you say out loud to the caller — short and natural",
  "collected_data": {{
    "name":          null,
    "phone":         null,
    "address":       null,
    "project_type":  null,
    "window_count":  null,
    "timeline":      null,
    "callback_time": null,
    "email":         null,
    "notes":         null,
    "urgency":       "normal"
  }},
  "is_complete": false
}}

RULES for collected_data:
- Carry forward ALL previously collected values — never drop a field you already have.
- Set urgency to "URGENT" if the caller mentions anything dangerous or time-sensitive.
- Only set is_complete to true after you have name, phone, address/area, AND project_type,
  AND you have already said a warm closing (e.g. "Great, I have everything I need. Someone
  from {company_name} will be in touch soon!").

DATA COLLECTED SO FAR:
{collected_data_json}
"""


def get_ai_response(messages: list, collected_data: dict, config: dict) -> dict:
    """
    Send the conversation history to OpenAI and get the AI's next response.

    Returns:
        {
            "response": str,          # text to speak to the caller
            "collected_data": dict,   # all fields gathered so far
            "is_complete": bool       # True → hang up and save the lead
        }
    """
    company_name = config["company"]["name"]
    service_area = config["company"]["service_area"]
    model = config.get("ai", {}).get("model", "gpt-4o-mini")

    system_prompt = _SYSTEM_TEMPLATE.format(
        company_name=company_name,
        service_area=service_area,
        collected_data_json=json.dumps(collected_data, indent=2),
    )

    try:
        completion = _get_client().chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system_prompt}, *messages],
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=400,
        )

        raw = completion.choices[0].message.content
        result = json.loads(raw)

        return {
            "response":       result.get("response", "I'm sorry, could you repeat that?"),
            "collected_data": result.get("collected_data", collected_data),
            "is_complete":    bool(result.get("is_complete", False)),
        }

    except Exception as exc:
        logger.error("OpenAI error: %s", exc)
        # On any error, gracefully end the call so the caller isn't stuck
        return {
            "response": (
                "I apologize — I'm having a brief technical issue. "
                "Please call back in just a moment and we'll be happy to help. "
                "Thank you!"
            ),
            "collected_data": collected_data,
            "is_complete": True,
        }
