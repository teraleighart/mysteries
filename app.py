"""
app.py — AI Receptionist for Window Companies
All logic lives in this one file: routing, AI conversation, database, notifications.

HOW IT WORKS:
  1. Customer's phone rings unanswered → they've set up "forward if unanswered" to your Twilio number
  2. Twilio calls this server
  3. The AI greets the caller and collects their info, one question at a time
  4. When done, the business owner gets a text + email with the lead summary
  5. The lead is saved locally in leads.db

SETUP (5 steps):
  1. pip install -r requirements.txt
  2. cp .env.example .env  →  fill in your values
  3. python app.py
  4. ngrok http 5000  →  copy the URL
  5. Paste URL into Twilio phone number settings → Voice webhook
"""

import json
import logging
import os
import smtplib
import sqlite3
import threading
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv
from flask import Flask, Response, request, jsonify
from openai import OpenAI
from twilio.rest import Client as TwilioClient
from twilio.twiml.voice_response import Gather, VoiceResponse

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)

# ── All configuration comes from .env ────────────────────────────────────────

COMPANY_NAME  = os.getenv("COMPANY_NAME",  "Sunrise Windows & Doors")
OWNER_PHONE   = os.getenv("OWNER_PHONE",   "")   # receives text alerts
OWNER_EMAIL   = os.getenv("OWNER_EMAIL",   "")   # receives email alerts
SERVICE_AREA  = os.getenv("SERVICE_AREA",  "your area")
AI_VOICE      = os.getenv("AI_VOICE",      "Polly.Joanna")  # Twilio Polly TTS voice
SEND_SMS      = os.getenv("SEND_SMS",      "true").lower() == "true"
SEND_EMAIL    = os.getenv("SEND_EMAIL",    "true").lower() == "true"

TWILIO_SID    = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_TOKEN  = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_FROM   = os.getenv("TWILIO_PHONE_NUMBER")

OPENAI_KEY    = os.getenv("OPENAI_API_KEY")
AI_MODEL      = os.getenv("AI_MODEL", "gpt-4o-mini")

SMTP_HOST     = os.getenv("SMTP_HOST",     "smtp.gmail.com")
SMTP_PORT     = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER     = os.getenv("SMTP_USER",     "")
SMTP_PASS     = os.getenv("SMTP_PASSWORD", "")

GREETING = os.getenv(
    "GREETING",
    f"Thank you for calling {COMPANY_NAME}. We're helping another customer right now, "
    f"but I can collect your information for a free window estimate. "
    f"May I ask you a few quick questions?",
)

CLOSING = os.getenv(
    "CLOSING",
    f"Perfect, I have everything I need. Someone from {COMPANY_NAME} will be in touch "
    f"with you soon. Thanks so much for calling — have a great day!",
)

# Words that trigger an URGENT flag on the lead
URGENT_WORDS = [
    "leaking", "leak", "broken glass", "shattered", "storm damage", "tornado",
    "hurricane", "water coming in", "water damage", "can't close", "cannot close",
    "won't close", "security issue", "break-in", "broke in", "emergency", "urgent",
]

# ── AI system prompt ──────────────────────────────────────────────────────────
# This is the full personality and ruleset given to the AI for every call.

AI_SYSTEM = f"""You are a friendly AI receptionist for {COMPANY_NAME}, \
a residential window installation company serving {SERVICE_AREA}.

PERSONALITY: Warm, calm, and natural — like a helpful person at a local business. \
Keep every response to one or two sentences. Never sound robotic or scripted.

YOUR JOB: Collect information from callers who want a free window or door estimate. \
Ask one question at a time. Don't rush.

INFORMATION TO COLLECT (ask in this order, adapting naturally):
1. Caller's name
2. Best phone number to reach them
3. Property address or city/area
4. Project type: replacement windows, new construction, patio doors, repairs, or other
5. Approximate number of windows or doors
6. Timeline: urgent, within 30 days, 1–3 months, or just researching
7. Best time for a callback
8. Email address (optional — ask gently: "Do you have an email for details?")
9. Any notes about the project (optional)

You MUST collect name, phone, address/area, and project_type before ending the call.

SPECIAL SITUATIONS:
- Price questions → "Pricing depends on the project details — the owner or estimator \
will give you an accurate number after reviewing. I'd love to set that up for you."
- Service area question → "I'll include your location so the team can confirm coverage."
- Emergency (leaking, broken glass, storm, security) → \
"I'll mark this as urgent so the team gets back to you as soon as possible."
- Caller wants a live person → "Absolutely — I'll take your info and flag it for a \
personal callback right away. Our team will reach you directly."

NEVER:
- Quote prices or give price ranges
- Promise specific dates or availability
- Claim the company is licensed/insured
- Schedule appointments

RESPONSE FORMAT — always respond with a single valid JSON object, nothing else:
{{
  "say": "What you say out loud to the caller (1-2 sentences, natural speech)",
  "data": {{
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
  "done": false
}}

Rules for the data object:
- Always carry forward ALL previously collected values — never drop a field you already have.
- Set urgency to "URGENT" if the caller mentions anything dangerous or time-sensitive.
- Set done=true ONLY after you have name+phone+address+project_type AND have already \
spoken a warm closing like "Someone from {COMPANY_NAME} will be in touch soon!"

Current collected data will be injected before this prompt on each turn.
"""

# ── Knowledge base (auto-loaded from knowledge_base.json if present) ──────────
_KB_FILE = os.path.join(os.path.dirname(__file__), "knowledge_base.json")
if os.path.exists(_KB_FILE):
    with open(_KB_FILE) as _f:
        _kb = [item for item in json.load(_f) if item.get("q") and item.get("a")]
    if _kb:
        _kb_text = "\n".join(f"Q: {item['q']}\nA: {item['a']}" for item in _kb)
        AI_SYSTEM += f"\n\nBUSINESS KNOWLEDGE — use these answers verbatim when asked:\n{_kb_text}\n"

# ── Database ──────────────────────────────────────────────────────────────────

def _db():
    conn = sqlite3.connect("leads.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with _db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                call_sid     TEXT UNIQUE,
                caller_id    TEXT,
                name         TEXT, phone        TEXT, address       TEXT,
                project_type TEXT, window_count TEXT, timeline      TEXT,
                callback_time TEXT, email       TEXT,
                urgency      TEXT DEFAULT 'normal',
                urgency_note TEXT, notes        TEXT,
                summary      TEXT, transcript   TEXT,
                created_at   TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                call_sid  TEXT PRIMARY KEY,
                caller_id TEXT,
                messages  TEXT DEFAULT '[]',
                data      TEXT DEFAULT '{}',
                done      INTEGER DEFAULT 0
            )
        """)

def get_session(sid):
    with _db() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE call_sid=?", (sid,)).fetchone()
    return dict(row) if row else None

def save_session(sid, caller_id, messages, data, done):
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessions (call_sid,caller_id,messages,data,done) VALUES (?,?,?,?,?)",
            (sid, caller_id, json.dumps(messages), json.dumps(data), int(done)),
        )

def save_lead(lead):
    with _db() as conn:
        conn.execute("""
            INSERT INTO leads (call_sid,caller_id,name,phone,address,project_type,
              window_count,timeline,callback_time,email,urgency,urgency_note,
              notes,summary,transcript)
            VALUES (:call_sid,:caller_id,:name,:phone,:address,:project_type,
              :window_count,:timeline,:callback_time,:email,:urgency,:urgency_note,
              :notes,:summary,:transcript)
            ON CONFLICT(call_sid) DO UPDATE SET
              name=excluded.name, phone=excluded.phone, address=excluded.address,
              project_type=excluded.project_type, window_count=excluded.window_count,
              timeline=excluded.timeline, callback_time=excluded.callback_time,
              email=excluded.email, urgency=excluded.urgency, urgency_note=excluded.urgency_note,
              notes=excluded.notes, summary=excluded.summary, transcript=excluded.transcript
        """, lead)

# ── AI conversation ───────────────────────────────────────────────────────────

_ai = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None

def ai_reply(messages: list, collected: dict) -> dict:
    """Ask OpenAI for the next thing to say and updated lead data."""
    if not _ai:
        return {"say": "I'm sorry, I'm having a technical issue. Please call back shortly.", "data": collected, "done": True}

    system = AI_SYSTEM + f"\n\nCOLLECTED SO FAR:\n{json.dumps(collected, indent=2)}"
    try:
        resp = _ai.chat.completions.create(
            model=AI_MODEL,
            messages=[{"role": "system", "content": system}, *messages],
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=350,
        )
        result = json.loads(resp.choices[0].message.content)
        return {
            "say":  result.get("say",  "Could you say that again?"),
            "data": result.get("data", collected),
            "done": bool(result.get("done", False)),
        }
    except Exception as e:
        log.error("OpenAI error: %s", e)
        return {"say": "I apologize — brief technical issue. Please call back in a moment!", "data": collected, "done": True}

def is_urgent(text: str) -> tuple[bool, str | None]:
    t = text.lower()
    for word in URGENT_WORDS:
        if word in t:
            return True, word
    return False, None

# ── Twilio voice webhooks ─────────────────────────────────────────────────────

def _gather(action_url: str, say_text: str = "") -> str:
    """Build TwiML that speaks text then listens for speech."""
    resp = VoiceResponse()
    g = Gather(input="speech", action=action_url, timeout=10, speechTimeout="auto", language="en-US")
    if say_text:
        g.say(say_text, voice=AI_VOICE)
    resp.append(g)
    resp.redirect(action_url + "&silent=1")  # handle no-input
    return str(resp)


@app.route("/call", methods=["POST"])
def call_incoming():
    """Twilio posts here the instant someone calls. We answer with the greeting."""
    sid    = request.form.get("CallSid", "")
    caller = request.form.get("From", "unknown")
    log.info("Incoming call sid=%s from=%s", sid, caller)

    save_session(sid, caller, [], {}, False)
    return Response(_gather(f"{_base()}/gather?sid={sid}", GREETING), mimetype="text/xml")


@app.route("/gather", methods=["POST"])
def call_gather():
    """Called after each time the caller finishes speaking."""
    sid        = request.args.get("sid", "")
    speech     = request.form.get("SpeechResult", "").strip()
    caller     = request.form.get("From", "unknown")
    silent     = request.args.get("silent") == "1"

    session   = get_session(sid)
    messages  = json.loads(session["messages"]) if session else []
    collected = json.loads(session["data"])     if session else {}

    # ── Handle silence / no speech ────────────────────────────────────────────
    if silent or not speech:
        if not messages:
            # First turn, re-speak greeting
            save_session(sid, caller, [], {}, False)
            return Response(_gather(f"{_base()}/gather?sid={sid}", GREETING), mimetype="text/xml")
        # Mid-call silence — ask them to repeat
        last = next((m["content"] for m in reversed(messages) if m["role"] == "assistant"), "Could you repeat that?")
        return Response(_gather(f"{_base()}/gather?sid={sid}", f"I'm sorry, I didn't catch that. {last}"), mimetype="text/xml")

    # ── Check for urgent keywords ─────────────────────────────────────────────
    urgent, reason = is_urgent(speech)
    if urgent and collected.get("urgency") != "URGENT":
        collected["urgency"]      = "URGENT"
        collected["urgency_note"] = reason
        log.info("URGENT flag set: %s", reason)

    messages.append({"role": "user", "content": speech})

    # ── Get AI response ───────────────────────────────────────────────────────
    result    = ai_reply(messages, collected)
    say_text  = result["say"]
    collected = result["data"]
    done      = result["done"]

    messages.append({"role": "assistant", "content": say_text})
    save_session(sid, caller, messages, collected, done)

    # ── End of call ───────────────────────────────────────────────────────────
    if done:
        lead = {
            "call_sid":     sid,
            "caller_id":    caller,
            "summary":      _build_summary(collected),
            "transcript":   json.dumps(messages),
            "urgency_note": collected.pop("urgency_note", None),
            **collected,
        }
        save_lead(lead)
        threading.Thread(target=_notify, args=(lead,), daemon=True).start()

        resp = VoiceResponse()
        resp.say(say_text, voice=AI_VOICE)
        resp.pause(length=1)
        resp.say(CLOSING, voice=AI_VOICE)
        resp.hangup()
        return Response(str(resp), mimetype="text/xml")

    return Response(_gather(f"{_base()}/gather?sid={sid}", say_text), mimetype="text/xml")


@app.route("/status", methods=["POST"])
def call_status():
    """Twilio posts call lifecycle events here. We salvage partial leads on early hangup."""
    sid    = request.form.get("CallSid", "")
    status = request.form.get("CallStatus", "")
    log.info("Call %s → %s", sid, status)

    if status == "completed":
        session = get_session(sid)
        if session and not session["done"]:
            collected = json.loads(session["data"] or "{}")
            messages  = json.loads(session["messages"] or "[]")
            # Only save if we got at least a name or phone
            if collected.get("name") or collected.get("phone"):
                lead = {
                    "call_sid":     sid,
                    "caller_id":    request.form.get("From", "unknown"),
                    "summary":      "Caller disconnected before completing intake.",
                    "transcript":   json.dumps(messages),
                    "urgency_note": collected.pop("urgency_note", None),
                    **collected,
                }
                save_lead(lead)
                threading.Thread(target=_notify, args=(lead,), daemon=True).start()
    return "", 200

# ── Notifications ─────────────────────────────────────────────────────────────

def _notify(lead: dict):
    if SEND_SMS:   _sms(lead)
    if SEND_EMAIL: _email(lead)

def _sms(lead):
    if not all([TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM, OWNER_PHONE]):
        log.warning("SMS skipped — Twilio or owner phone not configured")
        return
    try:
        urgency = lead.get("urgency", "normal").upper()
        tag     = "🚨 URGENT" if urgency == "URGENT" else "NEW LEAD"
        body    = "\n".join(filter(None, [
            f"{tag} — {COMPANY_NAME}",
            f"Name: {lead.get('name') or '—'}",
            f"Phone: {lead.get('phone') or lead.get('caller_id') or '—'}",
            f"Area: {lead.get('address') or '—'}",
            f"Project: {lead.get('project_type') or '—'}",
            f"Windows: {lead.get('window_count') or '—'}",
            f"Timeline: {lead.get('timeline') or '—'}",
            f"Call back: {lead.get('callback_time') or 'anytime'}",
            f"⚠️ Reason: {lead.get('urgency_note')}" if urgency == "URGENT" else None,
        ]))
        TwilioClient(TWILIO_SID, TWILIO_TOKEN).messages.create(
            body=body, from_=TWILIO_FROM, to=OWNER_PHONE
        )
        log.info("SMS sent to owner")
    except Exception as e:
        log.error("SMS failed: %s", e)

def _email(lead):
    if not all([SMTP_USER, SMTP_PASS, OWNER_EMAIL]):
        log.warning("Email skipped — SMTP or owner email not configured")
        return
    try:
        urgency   = lead.get("urgency", "normal").upper()
        urgent    = urgency == "URGENT"
        name      = lead.get("name") or "Unknown Caller"
        subject   = f"{'🚨 URGENT — ' if urgent else ''}New Window Lead: {name} | {COMPANY_NAME}"
        timestamp = datetime.now().strftime("%B %d, %Y at %I:%M %p")

        # Parse transcript for display
        raw = lead.get("transcript", "[]")
        try:
            turns = json.loads(raw)
            transcript_html = "".join(
                f"<tr style='background:{'#f5f5f5' if t['role']=='user' else '#fff'}'>"
                f"<td style='padding:6px 10px;font-weight:bold;color:#555;width:80px;text-transform:uppercase'>{t['role']}</td>"
                f"<td style='padding:6px 10px'>{t['content']}</td></tr>"
                for t in turns
            )
            transcript_section = f"<table style='width:100%;border-collapse:collapse;font-size:13px'>{transcript_html}</table>"
        except Exception:
            transcript_section = f"<pre>{raw}</pre>"

        def row(label, val):
            return (f"<tr><td style='padding:8px 14px;font-weight:bold;color:#666;white-space:nowrap;width:160px'>{label}</td>"
                    f"<td style='padding:8px 14px'>{val or '—'}</td></tr>")

        color  = "#c0392b" if urgent else "#2980b9"
        html   = f"""<!DOCTYPE html><html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:20px;color:#333">
<div style="background:{color};color:#fff;padding:16px 20px;border-radius:6px 6px 0 0">
  <h2 style="margin:0">{'🚨 URGENT — ' if urgent else ''}New Window Lead</h2>
  <p style="margin:4px 0 0;opacity:.85">{COMPANY_NAME} &bull; {timestamp}</p>
</div>
<table style="width:100%;border-collapse:collapse;border:1px solid #ddd;border-top:0">
  {row('Name', lead.get('name'))}{row('Phone', lead.get('phone') or lead.get('caller_id'))}
  {row('Address / Area', lead.get('address'))}{row('Project Type', lead.get('project_type'))}
  {row('# of Windows', lead.get('window_count'))}{row('Timeline', lead.get('timeline'))}
  {row('Best Callback', lead.get('callback_time') or 'Anytime')}{row('Email', lead.get('email'))}
  {row('Urgency', f"<strong style='color:{color}'>{urgency}</strong>")}
  {row('Notes', lead.get('notes'))}
</table>
{'<div style="background:#fdecea;border:1px solid #e74c3c;padding:12px;margin-top:10px;border-radius:4px">'
 f'<strong style="color:#c0392b">⚠️ Urgency reason: {lead.get("urgency_note","")}</strong></div>' if urgent else ''}
<h3 style="margin-top:24px">Summary</h3>
<p style="background:#f4f4f4;padding:12px;border-radius:4px">{lead.get('summary') or 'No summary.'}</p>
<h3>Transcript</h3>{transcript_section}
<p style="font-size:11px;color:#999;margin-top:20px">Caller ID: {lead.get('caller_id') or '—'} &bull; Call SID: {lead.get('call_sid') or '—'}</p>
</body></html>"""

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = SMTP_USER
        msg["To"]      = OWNER_EMAIL
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
            s.ehlo(); s.starttls(); s.login(SMTP_USER, SMTP_PASS)
            s.sendmail(SMTP_USER, OWNER_EMAIL, msg.as_string())
        log.info("Email sent to owner")
    except Exception as e:
        log.error("Email failed: %s", e)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _base() -> str:
    """Return the public base URL for constructing webhook action URLs."""
    public = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    if public:
        return public
    # Fall back to the request host (works when Twilio calls the real server)
    return request.host_url.rstrip("/")

def _build_summary(data: dict) -> str:
    parts = [p for p in [
        data.get("name") and f"Caller: {data['name']}",
        data.get("project_type") and f"Project: {data['project_type']}",
        data.get("window_count") and f"{data['window_count']} windows",
        data.get("address") and f"in {data['address']}",
        data.get("timeline") and f"Timeline: {data['timeline']}",
    ] if p]
    return ". ".join(parts) + "." if parts else "Lead collected via AI receptionist."

# ── Leads dashboard (simple, no login — keep on private network) ──────────────

@app.route("/leads")
def leads_page():
    with _db() as conn:
        rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC LIMIT 100").fetchall()
    rows = [dict(r) for r in rows]

    trs = ""
    for r in rows:
        urg   = r.get("urgency","normal").upper()
        style = "color:red;font-weight:bold" if urg == "URGENT" else ""
        trs  += (f"<tr><td>{r.get('created_at','')[:16]}</td>"
                 f"<td>{r.get('name') or '—'}</td>"
                 f"<td>{r.get('phone') or r.get('caller_id') or '—'}</td>"
                 f"<td>{r.get('address') or '—'}</td>"
                 f"<td>{r.get('project_type') or '—'}</td>"
                 f"<td>{r.get('timeline') or '—'}</td>"
                 f"<td style='{style}'>{urg}</td></tr>")

    return f"""<!DOCTYPE html><html>
<head><title>Leads — {COMPANY_NAME}</title>
<style>body{{font-family:Arial,sans-serif;padding:20px;max-width:1100px;margin:auto}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:8px 12px;font-size:13px;text-align:left}}
th{{background:#2980b9;color:#fff}}tr:nth-child(even){{background:#f9f9f9}}</style></head>
<body><h2>{COMPANY_NAME} — Leads ({len(rows)})</h2>
<table><tr><th>Date</th><th>Name</th><th>Phone</th><th>Area</th><th>Project</th><th>Timeline</th><th>Urgency</th></tr>
{trs}</table></body></html>"""


@app.route("/health")
def health():
    return jsonify({"status": "ok", "company": COMPANY_NAME})


# ── Start ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    port = int(os.getenv("PORT", 5000))
    log.info("AI Receptionist ready — %s — port %d", COMPANY_NAME, port)
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_ENV") == "development")
