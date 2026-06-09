"""
notifier.py
-----------
Sends the owner an SMS and/or email after each call.

The notification contains all the lead information in a clear,
scannable format so the owner can call back quickly.

Channels:
  - SMS via Twilio (fast, visible on phone)
  - Email via SMTP (full detail + transcript)
"""

import os
import json
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

from twilio.rest import Client as TwilioClient

logger = logging.getLogger(__name__)


# ── Public entry point ────────────────────────────────────────────────────────

def send_notifications(lead: dict, config: dict) -> None:
    """
    Send SMS and/or email to the business owner based on config settings.
    Errors are logged but never raised — a notification failure should not
    crash the app or leave the caller stuck.
    """
    notifications = config.get("notifications", {})

    if notifications.get("send_sms", True):
        _send_sms(lead, config)

    if notifications.get("send_email", True):
        _send_email(lead, config)


# ── SMS via Twilio ────────────────────────────────────────────────────────────

def _send_sms(lead: dict, config: dict) -> None:
    try:
        account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        auth_token  = os.getenv("TWILIO_AUTH_TOKEN")
        from_number = os.getenv("TWILIO_PHONE_NUMBER")
        to_number   = config["company"]["phone"]

        if not all([account_sid, auth_token, from_number, to_number]):
            logger.warning("SMS skipped: Twilio credentials or owner phone not configured.")
            return

        urgency_tag = "🚨 URGENT" if lead.get("urgency") == "URGENT" else "NEW LEAD"
        body = _sms_body(lead, config, urgency_tag)

        client = TwilioClient(account_sid, auth_token)
        msg = client.messages.create(body=body, from_=from_number, to=to_number)
        logger.info("SMS sent to owner: %s (sid=%s)", to_number, msg.sid)

    except Exception as exc:
        logger.error("SMS send failed: %s", exc)


def _sms_body(lead: dict, config: dict, tag: str) -> str:
    lines = [
        f"{tag} — {config['company']['name']}",
        f"Name: {lead.get('name') or '—'}",
        f"Phone: {lead.get('phone') or lead.get('caller_number') or '—'}",
        f"Area: {lead.get('address') or '—'}",
        f"Project: {lead.get('project_type') or '—'}",
        f"Windows: {lead.get('window_count') or '—'}",
        f"Timeline: {lead.get('timeline') or '—'}",
        f"Call back: {lead.get('callback_time') or 'anytime'}",
    ]
    if lead.get("urgency") == "URGENT":
        lines.append(f"⚠️  Urgency reason: {lead.get('urgency_reason', 'see notes')}")
    return "\n".join(lines)


# ── Email via SMTP ────────────────────────────────────────────────────────────

def _send_email(lead: dict, config: dict) -> None:
    try:
        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER")
        smtp_pass = os.getenv("SMTP_PASSWORD")
        from_addr = os.getenv("EMAIL_FROM", smtp_user)
        to_addr   = config["company"]["email"]

        if not all([smtp_user, smtp_pass, to_addr]):
            logger.warning("Email skipped: SMTP credentials or owner email not configured.")
            return

        urgency_label = "🚨 URGENT — " if lead.get("urgency") == "URGENT" else ""
        caller_name   = lead.get("name") or "Unknown Caller"
        subject = f"{urgency_label}New Window Lead: {caller_name} | {config['company']['name']}"

        html_body = _email_html(lead, config)
        text_body = _email_text(lead, config)

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = from_addr
        msg["To"]      = to_addr
        msg.attach(MIMEText(text_body, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(from_addr, to_addr, msg.as_string())

        logger.info("Email sent to owner: %s", to_addr)

    except Exception as exc:
        logger.error("Email send failed: %s", exc)


def _email_text(lead: dict, config: dict) -> str:
    """Plain-text version of the lead notification email."""
    urgency = lead.get("urgency", "normal").upper()
    timestamp = datetime.now().strftime("%Y-%m-%d %I:%M %p")

    # Build the transcript section
    raw_transcript = lead.get("transcript", "")
    if raw_transcript:
        try:
            messages = json.loads(raw_transcript)
            transcript_lines = [f"{m['role'].upper()}: {m['content']}" for m in messages]
            transcript_text = "\n".join(transcript_lines)
        except Exception:
            transcript_text = raw_transcript
    else:
        transcript_text = "No transcript available."

    return f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEW WINDOW LEAD
{config['company']['name']}
Received: {timestamp}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Name:             {lead.get('name') or '—'}
Phone:            {lead.get('phone') or lead.get('caller_number') or '—'}
Address/Area:     {lead.get('address') or '—'}
Project Type:     {lead.get('project_type') or '—'}
# of Windows:     {lead.get('window_count') or '—'}
Timeline:         {lead.get('timeline') or '—'}
Best Callback:    {lead.get('callback_time') or 'Anytime'}
Email:            {lead.get('email') or '—'}
Urgency:          {urgency}
Notes:            {lead.get('notes') or '—'}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CALL SUMMARY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{lead.get('call_summary') or 'No summary available.'}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TRANSCRIPT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{transcript_text}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Caller's number on file: {lead.get('caller_number') or '—'}
Call ID: {lead.get('call_sid') or '—'}
"""


def _email_html(lead: dict, config: dict) -> str:
    """HTML version of the lead notification email — easier to scan on mobile."""
    urgency = lead.get("urgency", "normal").upper()
    is_urgent = urgency == "URGENT"
    urgency_color = "#c0392b" if is_urgent else "#27ae60"
    timestamp = datetime.now().strftime("%Y-%m-%d %I:%M %p")

    raw_transcript = lead.get("transcript", "")
    if raw_transcript:
        try:
            messages = json.loads(raw_transcript)
            transcript_rows = "".join(
                f"<tr style='background:{'#f8f8f8' if m['role']=='user' else '#fff'}'>"
                f"<td style='padding:6px 10px;font-weight:bold;text-transform:uppercase;"
                f"color:{'#555' if m['role']=='user' else '#2c3e50'};width:80px'>{m['role']}</td>"
                f"<td style='padding:6px 10px'>{m['content']}</td></tr>"
                for m in messages
            )
            transcript_html = f"<table style='width:100%;border-collapse:collapse;font-size:13px'>{transcript_rows}</table>"
        except Exception:
            transcript_html = f"<pre>{raw_transcript}</pre>"
    else:
        transcript_html = "<p>No transcript available.</p>"

    def row(label, value):
        return (
            f"<tr><td style='padding:8px 12px;font-weight:bold;color:#555;"
            f"white-space:nowrap;width:160px'>{label}</td>"
            f"<td style='padding:8px 12px'>{value or '—'}</td></tr>"
        )

    return f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;max-width:620px;margin:0 auto;padding:20px;color:#333">
  <div style="background:{'#c0392b' if is_urgent else '#2980b9'};color:#fff;padding:16px 20px;border-radius:6px 6px 0 0">
    <h2 style="margin:0">{'🚨 URGENT — ' if is_urgent else ''}New Window Lead</h2>
    <p style="margin:4px 0 0;opacity:.85">{config['company']['name']} &bull; {timestamp}</p>
  </div>

  <table style="width:100%;border-collapse:collapse;border:1px solid #ddd;border-top:0">
    {row('Name', lead.get('name'))}
    {row('Phone', lead.get('phone') or lead.get('caller_number'))}
    {row('Address / Area', lead.get('address'))}
    {row('Project Type', lead.get('project_type'))}
    {row('# of Windows', lead.get('window_count'))}
    {row('Timeline', lead.get('timeline'))}
    {row('Best Callback', lead.get('callback_time') or 'Anytime')}
    {row('Email', lead.get('email'))}
    {row('Urgency', f"<span style='color:{urgency_color};font-weight:bold'>{urgency}</span>")}
    {row('Notes', lead.get('notes'))}
  </table>

  {'<div style="background:#fdecea;border:1px solid #e74c3c;border-radius:4px;padding:12px;margin-top:12px">'
   f'<strong style="color:#c0392b">⚠️ Urgency reason:</strong> {lead.get("urgency_reason","")}</div>'
   if is_urgent else ''}

  <h3 style="margin-top:24px">Call Summary</h3>
  <p style="background:#f4f4f4;padding:12px;border-radius:4px">
    {lead.get('call_summary') or 'No summary available.'}
  </p>

  <h3>Transcript</h3>
  {transcript_html}

  <p style="margin-top:24px;font-size:12px;color:#999">
    Caller ID: {lead.get('caller_number') or '—'} &bull;
    Call SID: {lead.get('call_sid') or '—'}
  </p>
</body>
</html>
"""
