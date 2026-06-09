"""
app.py
------
Main Flask application — the web server that Twilio and (optionally) Vapi
call whenever something happens on the phone line.

Two integration paths are supported:

  PATH A — Twilio TwiML (default, works out of the box)
  ───────────────────────────────────────────────────────
  Twilio calls /webhook/twilio/voice when a call comes in.
  Our server manages the conversation turn-by-turn, speaking with
  Amazon Polly TTS and listening with Twilio's speech recognition.
  OpenAI decides what to say next and extracts lead data.

  PATH B — Vapi (optional, better voice quality)
  ───────────────────────────────────────────────
  Vapi handles the AI voice conversation entirely.
  When the call ends, Vapi POSTs the transcript to /webhook/vapi.
  We extract lead data from the transcript with OpenAI and notify the owner.

Run locally:
    python app.py

Then expose with ngrok:
    ngrok http 5000
    → set TWILIO_VOICE_WEBHOOK to https://your-url.ngrok.io/webhook/twilio/voice
"""

import json
import logging
import os
import threading
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Gather, VoiceResponse

from ai_conversation import get_ai_response
from config_loader import load_config
from database import (
    create_session,
    get_all_leads,
    get_session,
    init_db,
    mark_notified,
    save_lead,
    update_session,
)
from lead_extractor import extract_from_transcript
from notifier import send_notifications
from urgency_detector import detect_urgency

# ── Bootstrap ─────────────────────────────────────────────────────────────────

load_dotenv()  # reads .env file if present

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
config = load_config()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _twiml_response(text: str, voice: str, gather_action: str | None = None) -> str:
    """Build a TwiML response that speaks `text` and optionally listens for speech."""
    resp = VoiceResponse()

    if gather_action:
        # Speak the text inside a <Gather> so Twilio listens immediately after
        gather = Gather(
            input="speech",
            action=gather_action,
            timeout=10,
            speechTimeout="auto",   # Twilio detects end of speech automatically
            language="en-US",
        )
        gather.say(text, voice=voice)
        resp.append(gather)
        # If the caller says nothing, loop back to the same action
        resp.redirect(gather_action + "&no_input=1")
    else:
        resp.say(text, voice=voice)

    return str(resp)


def _notify_async(lead: dict) -> None:
    """Fire-and-forget: send notifications in a background thread."""
    thread = threading.Thread(target=send_notifications, args=(lead, config), daemon=True)
    thread.start()


# ── Twilio voice webhooks ─────────────────────────────────────────────────────

@app.route("/webhook/twilio/voice", methods=["POST"])
def twilio_voice_incoming():
    """
    Twilio calls this URL the moment someone calls your Twilio number.
    We create a session for this call, then speak the greeting and start listening.
    """
    call_sid      = request.form.get("CallSid", "")
    caller_number = request.form.get("From", "unknown")

    logger.info("Incoming call  call_sid=%s  from=%s", call_sid, caller_number)

    create_session(call_sid, caller_number)

    voice    = config["ai"]["voice"]
    greeting = config["ai"]["greeting"].format(company_name=config["company"]["name"])

    gather_url = f"{request.host_url}webhook/twilio/gather?call_sid={call_sid}"
    twiml = _twiml_response(greeting, voice, gather_action=gather_url)
    return Response(twiml, mimetype="text/xml")


@app.route("/webhook/twilio/gather", methods=["POST"])
def twilio_voice_gather():
    """
    Called after every time the caller finishes speaking.
    We feed the speech to OpenAI, get the AI's next response, and speak it back.
    When the AI signals the conversation is complete we hang up and save the lead.
    """
    call_sid      = request.args.get("call_sid", request.form.get("CallSid", ""))
    caller_input  = request.form.get("SpeechResult", "").strip()
    caller_number = request.form.get("From", "unknown")
    no_input      = request.args.get("no_input", "0") == "1"

    logger.info("call_sid=%s  caller_said=%r", call_sid, caller_input)

    # ── Load or create session ────────────────────────────────────────────────
    session = get_session(call_sid)
    if not session:
        create_session(call_sid, caller_number)
        session = get_session(call_sid)

    messages       = json.loads(session["messages"])       if session["messages"]       else []
    collected_data = json.loads(session["collected_data"]) if session["collected_data"] else {}

    # ── Handle silence ────────────────────────────────────────────────────────
    if no_input or not caller_input:
        if len(messages) == 0:
            # First turn, no speech — prompt caller once more
            voice    = config["ai"]["voice"]
            greeting = config["ai"]["greeting"].format(company_name=config["company"]["name"])
            gather_url = f"{request.host_url}webhook/twilio/gather?call_sid={call_sid}"
            resp = VoiceResponse()
            gather = Gather(input="speech", action=gather_url, timeout=10, speechTimeout="auto")
            gather.say(f"I'm sorry, I didn't catch that. {greeting}", voice=voice)
            resp.append(gather)
            resp.say(
                "I'm having trouble hearing you. Please call back when you're ready. Goodbye!",
                voice=voice,
            )
            resp.hangup()
            return Response(str(resp), mimetype="text/xml")

        # Mid-conversation silence — ask them to repeat
        last_ai_msg = next(
            (m["content"] for m in reversed(messages) if m["role"] == "assistant"), ""
        )
        voice      = config["ai"]["voice"]
        gather_url = f"{request.host_url}webhook/twilio/gather?call_sid={call_sid}"
        repeat_text = f"I'm sorry, I didn't hear you. {last_ai_msg}"
        twiml = _twiml_response(repeat_text[:200], voice, gather_action=gather_url)
        return Response(twiml, mimetype="text/xml")

    # ── Check for urgency keywords ────────────────────────────────────────────
    urgency_info = detect_urgency(caller_input, config)
    if urgency_info["is_urgent"] and collected_data.get("urgency") != "URGENT":
        collected_data["urgency"]        = "URGENT"
        collected_data["urgency_reason"] = urgency_info["reason"]
        logger.info("Urgency flag set: %s", urgency_info["reason"])

    # ── Add caller's words to message history ─────────────────────────────────
    messages.append({"role": "user", "content": caller_input})

    # ── Ask OpenAI for the next response ──────────────────────────────────────
    ai_result      = get_ai_response(messages, collected_data, config)
    ai_text        = ai_result["response"]
    collected_data = ai_result["collected_data"]
    is_complete    = ai_result["is_complete"]

    messages.append({"role": "assistant", "content": ai_text})
    update_session(call_sid, messages, collected_data, is_complete)

    voice = config["ai"]["voice"]

    # ── End of conversation ───────────────────────────────────────────────────
    if is_complete:
        closing = config["ai"]["closing_message"].format(company_name=config["company"]["name"])

        # Build a brief human-readable summary from collected data
        summary_parts = []
        if collected_data.get("name"):       summary_parts.append(f"Caller: {collected_data['name']}")
        if collected_data.get("project_type"): summary_parts.append(f"Project: {collected_data['project_type']}")
        if collected_data.get("timeline"):   summary_parts.append(f"Timeline: {collected_data['timeline']}")
        call_summary = ". ".join(summary_parts) if summary_parts else "Information collected via AI receptionist."

        lead = {
            "call_sid":       call_sid,
            "caller_number":  caller_number,
            "call_summary":   call_summary,
            "transcript":     json.dumps(messages),
            **collected_data,
        }
        save_lead(lead)
        _notify_async(lead)

        resp = VoiceResponse()
        resp.say(ai_text,  voice=voice)
        resp.pause(length=1)
        resp.say(closing,  voice=voice)
        resp.hangup()
        return Response(str(resp), mimetype="text/xml")

    # ── Continue conversation ─────────────────────────────────────────────────
    gather_url = f"{request.host_url}webhook/twilio/gather?call_sid={call_sid}"
    twiml = _twiml_response(ai_text, voice, gather_action=gather_url)
    return Response(twiml, mimetype="text/xml")


@app.route("/webhook/twilio/status", methods=["POST"])
def twilio_call_status():
    """Twilio posts call status updates here (ringing, in-progress, completed, etc.)."""
    call_sid   = request.form.get("CallSid", "")
    call_status = request.form.get("CallStatus", "")
    logger.info("Call status  call_sid=%s  status=%s", call_sid, call_status)

    # If a call ended without completing the AI flow (caller hung up early),
    # we still try to save whatever was collected.
    if call_status == "completed":
        session = get_session(call_sid)
        if session and not session["is_complete"]:
            collected_data = json.loads(session["collected_data"] or "{}")
            messages       = json.loads(session["messages"]       or "[]")
            if collected_data.get("name") or collected_data.get("phone"):
                lead = {
                    "call_sid":      call_sid,
                    "caller_number": request.form.get("From", "unknown"),
                    "call_summary":  "Caller disconnected before completing intake.",
                    "transcript":    json.dumps(messages),
                    **collected_data,
                }
                save_lead(lead)
                _notify_async(lead)
                logger.info("Partial lead saved for call_sid=%s", call_sid)

    return "", 200


# ── Vapi webhook (optional enhanced voice path) ───────────────────────────────

@app.route("/webhook/vapi", methods=["POST"])
def vapi_webhook():
    """
    Vapi POSTs events here as the call progresses.

    We handle two event types:
      - end-of-call-report: full transcript after the call ends → extract lead, notify owner
      - tool-calls: Vapi calls our 'save_lead' tool mid-call → save immediately
    """
    data       = request.get_json(force=True, silent=True) or {}
    message    = data.get("message", {})
    event_type = message.get("type", "")

    logger.info("Vapi event: %s", event_type)

    if event_type == "end-of-call-report":
        transcript    = message.get("transcript", "")
        summary       = message.get("summary", "")
        msg_list      = message.get("messages", [])
        caller_number = message.get("customer", {}).get("number", "unknown")
        call_id       = message.get("call", {}).get("id", "vapi-" + datetime.utcnow().isoformat())

        lead_data = extract_from_transcript(transcript, msg_list, config)
        lead_data.update({
            "call_sid":      call_id,
            "caller_number": caller_number,
            "transcript":    transcript,
            "call_summary":  summary or lead_data.get("call_summary"),
        })

        urgency_info = detect_urgency(transcript, config)
        if urgency_info["is_urgent"]:
            lead_data["urgency"]        = "URGENT"
            lead_data["urgency_reason"] = urgency_info["reason"]

        save_lead(lead_data)
        _notify_async(lead_data)
        return jsonify({"status": "ok"}), 200

    if event_type == "tool-calls":
        # Vapi called our 'save_lead' function tool mid-conversation
        results = []
        for tc in message.get("toolCallList", []):
            fn_name = tc.get("function", {}).get("name", "")
            if fn_name == "save_lead":
                try:
                    args = json.loads(tc.get("function", {}).get("arguments", "{}"))
                except json.JSONDecodeError:
                    args = {}

                args["call_sid"]      = message.get("call", {}).get("id", "")
                args["caller_number"] = message.get("customer", {}).get("number", "unknown")
                save_lead(args)
                _notify_async(args)

                results.append({
                    "toolCallId": tc["id"],
                    "result": (
                        "Lead saved. Please thank the caller warmly and end the call."
                    ),
                })

        return jsonify({"results": results}), 200

    return "", 200


# ── Simple read-only dashboard ────────────────────────────────────────────────

@app.route("/leads", methods=["GET"])
def view_leads():
    """
    Very basic HTML page listing recent leads — for quick review without a database tool.
    In production you would protect this with authentication.
    WARNING: This endpoint has no authentication. Only expose on a private network.
    """
    leads = get_all_leads(limit=50)

    rows = ""
    for lead in leads:
        urgency_style = "color:red;font-weight:bold" if lead.get("urgency") == "URGENT" else ""
        rows += (
            f"<tr>"
            f"<td>{lead.get('created_at','')}</td>"
            f"<td>{lead.get('name','—')}</td>"
            f"<td>{lead.get('phone') or lead.get('caller_number','—')}</td>"
            f"<td>{lead.get('address','—')}</td>"
            f"<td>{lead.get('project_type','—')}</td>"
            f"<td>{lead.get('timeline','—')}</td>"
            f"<td style='{urgency_style}'>{lead.get('urgency','normal').upper()}</td>"
            f"</tr>"
        )

    html = f"""<!DOCTYPE html>
<html>
<head><title>Leads — {config['company']['name']}</title>
<style>
  body{{font-family:Arial,sans-serif;padding:20px;max-width:1100px;margin:auto}}
  table{{border-collapse:collapse;width:100%}}
  th,td{{border:1px solid #ccc;padding:8px 12px;text-align:left;font-size:13px}}
  th{{background:#2980b9;color:#fff}}
  tr:nth-child(even){{background:#f4f4f4}}
</style>
</head>
<body>
<h2>{config['company']['name']} — Recent Leads ({len(leads)})</h2>
<table>
<tr><th>Date/Time</th><th>Name</th><th>Phone</th><th>Area</th>
    <th>Project</th><th>Timeline</th><th>Urgency</th></tr>
{rows}
</table>
</body></html>"""
    return html


@app.route("/health", methods=["GET"])
def health():
    """Simple liveness check."""
    return jsonify({"status": "ok", "company": config["company"]["name"]})


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    port = int(os.getenv("PORT", 5000))
    logger.info("Starting AI Receptionist for %s on port %d", config["company"]["name"], port)
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_ENV") == "development")
