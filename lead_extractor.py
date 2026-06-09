"""
lead_extractor.py
-----------------
Used by the Vapi webhook path (optional enhanced voice).

When Vapi finishes a call it sends us a full transcript. This module
asks OpenAI to pull the structured lead fields out of that free-text
transcript so we end up with the same clean data we would have collected
through the Twilio turn-by-turn approach.
"""

import os
import json
import logging
from openai import OpenAI

logger = logging.getLogger(__name__)

_EXTRACTION_PROMPT = """You are a data extraction assistant. \
Read this call transcript from a window installation company's AI receptionist \
and extract every piece of lead information that was collected.

Return ONLY valid JSON with these fields (use null for anything not mentioned):
{{
  "name":          null,
  "phone":         null,
  "address":       null,
  "project_type":  null,
  "window_count":  null,
  "timeline":      null,
  "callback_time": null,
  "email":         null,
  "notes":         null,
  "urgency":       "normal",
  "call_summary":  "One to two sentence summary of the call"
}}

Set urgency to "URGENT" if the transcript mentions leaking, broken glass, storm damage, \
security issues, or any emergency situation.

TRANSCRIPT:
{transcript}
"""


def extract_from_transcript(transcript: str, messages: list, config: dict) -> dict:
    """
    Use OpenAI to pull structured lead data from a Vapi call transcript.
    Falls back to empty fields if extraction fails.
    """
    model = config.get("ai", {}).get("model", "gpt-4o-mini")

    try:
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": _EXTRACTION_PROMPT.format(transcript=transcript or "No transcript available"),
                }
            ],
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=400,
        )
        return json.loads(completion.choices[0].message.content)

    except Exception as exc:
        logger.error("Transcript extraction error: %s", exc)
        return {
            "name": None, "phone": None, "address": None,
            "project_type": None, "window_count": None,
            "timeline": None, "callback_time": None,
            "email": None, "notes": None,
            "urgency": "normal",
            "call_summary": "Extraction failed — see raw transcript.",
        }
