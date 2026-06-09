#!/usr/bin/env python3
"""
setup_vapi.py
-------------
OPTIONAL: Automatically creates/updates the Vapi AI assistant
with the correct system prompt, voice, and tool definitions.

Only needed if you want to use Vapi for higher-quality voice
instead of the default Twilio TTS + OpenAI approach.

Requirements:
  - VAPI_API_KEY in .env
  - PUBLIC_BASE_URL in .env (your public server URL)

Usage:
    python scripts/setup_vapi.py
    python scripts/setup_vapi.py --update ASSISTANT_ID
"""

import argparse
import json
import os
import sys
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from config_loader import load_config


VAPI_API_BASE = "https://api.vapi.ai"


def build_assistant_payload(config: dict, webhook_url: str) -> dict:
    company_name = config["company"]["name"]
    service_area = config["company"]["service_area"]

    system_prompt = f"""You are a friendly AI receptionist for {company_name}, \
a residential window installation and replacement company serving {service_area}.

PERSONALITY: Warm, calm, professional. Like a helpful person at a local business.
Natural and conversational. Keep responses short — one or two sentences.

YOUR JOB: Collect information from callers for a free window estimate.
Ask one question at a time.

QUESTIONS (in natural order):
1. Caller's name
2. Best phone number
3. Property address or city/area
4. Project type: replacement windows, new construction, patio doors, repairs, or other
5. Approximate number of windows/doors
6. Timeline: urgent, within 30 days, 1–3 months, or just researching
7. Best callback time
8. Email (optional)
9. Project notes (optional)

SPECIAL CASES:
- Price questions: "Pricing depends on the project details. The owner will give you an accurate number after reviewing."
- Area questions: "I'll include that location so the team can confirm service availability."
- Emergency (leaking, broken glass, storm damage): "I'll mark this as urgent."
- Wants live person: "I'll mark it for immediate callback. Our team will reach you personally."

NEVER quote prices, promise dates, or schedule appointments.

When you have collected name, phone, area, and project type — call the save_lead tool.
"""

    return {
        "name": f"{company_name} AI Receptionist",
        "model": {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "systemPrompt": system_prompt,
            "temperature": 0.7,
        },
        "voice": {
            "provider": "openai",
            "voiceId": "alloy",   # Options: alloy, echo, fable, onyx, nova, shimmer
        },
        "firstMessage": config["ai"]["greeting"].format(company_name=company_name),
        "serverUrl": f"{webhook_url}/webhook/vapi",
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "save_lead",
                    "description": (
                        "Save the collected lead information and end the call. "
                        "Call this when you have at minimum: name, phone, address, project_type."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "name":          {"type": "string",  "description": "Caller's full name"},
                            "phone":         {"type": "string",  "description": "Best callback phone number"},
                            "address":       {"type": "string",  "description": "Property address or city/area"},
                            "project_type":  {"type": "string",  "description": "Type of window/door project"},
                            "window_count":  {"type": "string",  "description": "Approx number of windows"},
                            "timeline":      {"type": "string",  "description": "When they want the work done"},
                            "callback_time": {"type": "string",  "description": "Best time to call them back"},
                            "email":         {"type": "string",  "description": "Email address (optional)"},
                            "notes":         {"type": "string",  "description": "Any additional project notes"},
                            "urgency":       {"type": "string",  "description": "'normal' or 'URGENT'"},
                        },
                        "required": ["name", "phone", "address", "project_type"],
                    },
                },
            }
        ],
        "endCallPhrases": ["goodbye", "bye", "thank you goodbye", "have a great day"],
        "backgroundDenoisingEnabled": True,
    }


def create_assistant(config: dict, webhook_url: str, api_key: str) -> str:
    payload = build_assistant_payload(config, webhook_url)
    resp    = requests.post(
        f"{VAPI_API_BASE}/assistant",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["id"]


def update_assistant(assistant_id: str, config: dict, webhook_url: str, api_key: str) -> None:
    payload = build_assistant_payload(config, webhook_url)
    resp    = requests.patch(
        f"{VAPI_API_BASE}/assistant/{assistant_id}",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()


def main():
    parser = argparse.ArgumentParser(description="Create or update Vapi assistant")
    parser.add_argument("--update", metavar="ASSISTANT_ID", help="Update existing assistant")
    args = parser.parse_args()

    api_key     = os.getenv("VAPI_API_KEY")
    webhook_url = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")

    if not api_key:
        print("ERROR: VAPI_API_KEY not set in .env")
        sys.exit(1)
    if not webhook_url:
        print("ERROR: PUBLIC_BASE_URL not set in .env (e.g. https://abc.ngrok.io)")
        sys.exit(1)

    config = load_config()

    if args.update:
        print(f"Updating Vapi assistant {args.update}...")
        update_assistant(args.update, config, webhook_url, api_key)
        print(f"Updated. Assistant ID: {args.update}")
        print(f"Webhook URL: {webhook_url}/webhook/vapi")
    else:
        print("Creating new Vapi assistant...")
        assistant_id = create_assistant(config, webhook_url, api_key)
        print(f"\nSuccess!")
        print(f"  Assistant ID: {assistant_id}")
        print(f"  Webhook URL:  {webhook_url}/webhook/vapi")
        print(f"\nAdd this to your .env:")
        print(f"  VAPI_ASSISTANT_ID={assistant_id}")
        print(f"\nThen in the Vapi dashboard, assign this assistant to your phone number.")


if __name__ == "__main__":
    main()
