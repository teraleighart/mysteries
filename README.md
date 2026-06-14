# AI Receptionist — Window Company

Answers missed calls, qualifies the lead, texts and emails you a summary.

---

## What the caller experiences

> *"Thank you for calling Sunrise Windows. We're helping another customer right now,  
> but I can collect your information for a free estimate. May I ask a few quick questions?"*

The AI asks for their name, phone, location, what they need, timeline, and best callback time.
When it has enough, it thanks them and hangs up. You get a text + email within seconds.

---

## Setup — 5 steps

**1. Install**
```bash
pip install -r requirements.txt
```

**2. Configure**
```bash
cp .env.example .env
```
Open `.env` and fill in your 8 values. That's the only file you edit.

**3. Gmail App Password** (for email notifications)
- Go to myaccount.google.com → Security → 2-Step Verification → App Passwords
- Create one called "AI Receptionist" → paste the 16-character code into `SMTP_PASSWORD`

**4. Start the server**
```bash
python app.py
```

**5. Connect to Twilio**
```bash
ngrok http 5000          # copy the https://... URL
```
In Twilio console → your phone number → Voice webhook:
- Incoming calls: `https://your-ngrok-url.ngrok.io/call`  (POST)
- Status callback: `https://your-ngrok-url.ngrok.io/status`  (POST)

Then on your phone, set **"forward if unanswered" to your Twilio number**.
That's it. Call your number and let it ring to test.

---

## View leads

Open `http://localhost:5000/leads` while the server is running.

---

## Files

```
app.py          — the whole system (AI, database, notifications, routes)
.env.example    — fill this in and save as .env
requirements.txt
README.md
```

---

## Costs (under 50 calls/month)

| Service | Cost |
|---|---|
| Twilio phone number | ~$1/mo |
| Twilio per call | ~$0.01–0.03/min |
| OpenAI (gpt-4o-mini) | ~$0.10–0.30 per call |
| Gmail | Free |
| **Total** | **~$5–15/month** |

---

## For the business owner: call forwarding setup

On **iPhone**: Settings → Phone → Call Forwarding → When Unanswered  
On **Android**: Phone app → Settings → Supplementary Services → Forward When Unanswered  
Or ask your carrier to set it up. Enter your Twilio number as the forwarding target.

---

## Deploy permanently (no ngrok)

Push to GitHub, then deploy free on [Railway](https://railway.app) or [Render](https://render.com).  
Set your `.env` values as environment variables in their dashboard.  
Update your Twilio webhook URLs to the live URL.

---

## Security note

The `/leads` page has no password. Keep it on a private network or add HTTP basic auth before sharing the URL.
