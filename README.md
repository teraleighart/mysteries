# AI Receptionist — Window Installation Company

A missed-call AI receptionist for a residential window installation business.
When the owner misses a call (or routes after-hours calls here), the AI answers
professionally, qualifies the lead, and texts/emails the owner a summary.

---

## How It Works (Plain English)

1. A customer calls your Twilio phone number.
2. The AI answers, introduces itself as your company, and says it can collect
   information for a free estimate.
3. The AI asks the caller a series of friendly questions — name, phone, address,
   what kind of windows, how many, when they want the work done.
4. When it has enough information, it thanks the caller and hangs up.
5. Your phone gets a text message with the lead summary.
6. Your email gets a full report with every detail and the conversation transcript.
7. The lead is also saved to a local SQLite database for your records.

The caller never knows they're talking to AI unless they ask directly.

---

## Project Structure

```
ai-receptionist/
├── app.py                  ← Main web server (Flask)
├── config.yaml             ← Business settings (edit this)
├── config_loader.py        ← Reads config.yaml
├── database.py             ← SQLite: leads + call sessions
├── ai_conversation.py      ← OpenAI: manages conversation flow
├── lead_extractor.py       ← OpenAI: extracts data from Vapi transcripts
├── notifier.py             ← Sends SMS (Twilio) and email (SMTP)
├── urgency_detector.py     ← Flags emergencies from keyword list
├── requirements.txt        ← Python dependencies
├── .env.example            ← Environment variable template
├── .gitignore
├── scripts/
│   ├── view_leads.py       ← View leads from the command line
│   ├── test_notification.py← Test SMS/email without a real call
│   └── setup_vapi.py       ← (Optional) Set up Vapi assistant
└── tests/
    └── test_scenarios.md   ← Example call scripts for testing
```

---

## Accounts You Need

| Service       | What For                            | Cost (approx.)         |
|---------------|-------------------------------------|------------------------|
| **Twilio**    | Phone number, SMS, speech-to-text   | ~$1/mo number + usage  |
| **OpenAI**    | AI conversation + lead extraction   | ~$0.10–0.30 per call   |
| **Gmail**     | Email notifications (SMTP)          | Free                   |
| Vapi (opt.)   | Better AI voice quality             | ~$0.05/min             |

**Estimated cost for 50 calls/month:** $5–$15 total.

---

## Setup Instructions

### Step 1 — Install Python dependencies

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Step 2 — Configure your business

Edit `config.yaml` with your company name, phone, email, and service area.

```yaml
company:
  name: "Your Company Name Here"
  owner_name: "Your First Name"
  phone: "+15551234567"         # Your cell (receives text alerts)
  email: "you@youremail.com"
  service_area: "Metro Atlanta area"
```

### Step 3 — Set up environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in:
- `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` — from console.twilio.com
- `TWILIO_PHONE_NUMBER` — the Twilio number you purchase
- `OPENAI_API_KEY` — from platform.openai.com
- `SMTP_USER`, `SMTP_PASSWORD` — Gmail + App Password (see below)

#### Gmail App Password setup:
1. Go to myaccount.google.com → Security → 2-Step Verification (enable it)
2. Then: Security → App passwords → Create one called "AI Receptionist"
3. Copy the 16-character password into `SMTP_PASSWORD` in your `.env`

### Step 4 — Test notifications (before touching Twilio)

```bash
python scripts/test_notification.py
```

You should receive a test SMS and email within a few seconds.
If not, check your `.env` values and Gmail App Password.

```bash
python scripts/test_notification.py --urgent
```

This sends a test with the URGENT flag so you can verify the formatting.

### Step 5 — Run the server

```bash
python app.py
```

You should see:
```
Starting AI Receptionist for [Your Company] on port 5000
```

### Step 6 — Expose your server to the internet (for development)

Twilio needs to reach your server. Use ngrok for local development:

```bash
# Install ngrok from https://ngrok.com, then:
ngrok http 5000
```

Copy the HTTPS URL (e.g. `https://abc123.ngrok.io`) and add it to `.env`:
```
PUBLIC_BASE_URL=https://abc123.ngrok.io
```

### Step 7 — Configure Twilio

1. Log into console.twilio.com
2. Buy a phone number (or use an existing one)
3. Click the phone number → Configure
4. Under **Voice & Fax → A Call Comes In**:
   - Select **Webhook**
   - URL: `https://your-ngrok-url.ngrok.io/webhook/twilio/voice`
   - Method: `POST`
5. Under **Call Status Changes**:
   - URL: `https://your-ngrok-url.ngrok.io/webhook/twilio/status`
   - Method: `POST`
6. Save

### Step 8 — Make a test call

Call your Twilio number. The AI should answer within 2–3 seconds.
Follow one of the test scripts in `tests/test_scenarios.md`.

After the call ends, check:
- Your phone for the SMS
- Your email for the full summary
- The leads page: http://localhost:5000/leads

---

## Viewing Your Leads

**Web dashboard (while server is running):**
```
http://localhost:5000/leads
```

**Command line:**
```bash
python scripts/view_leads.py           # Last 20 leads
python scripts/view_leads.py --all     # All leads
python scripts/view_leads.py --id 5   # Full detail for lead #5
```

---

## Optional: Vapi Integration (Better Voice)

Vapi provides more natural AI voices than Twilio's Polly TTS. It's optional.

```bash
# Add to .env:
VAPI_API_KEY=your_vapi_key
PUBLIC_BASE_URL=https://your-server-url.com

# Run setup script:
python scripts/setup_vapi.py
```

This creates a Vapi assistant configured with your company info and script.
Copy the printed `VAPI_ASSISTANT_ID` into your `.env`, then assign the
assistant to your phone number in the Vapi dashboard.

With Vapi, calls go:
`Twilio/Phone → Vapi (handles conversation) → your server (receives transcript at call end)`

---

## Deploying to Production

For a permanent public URL (no ngrok), deploy to:

- **Railway** (railway.app) — easiest, ~$5/mo
- **Render** (render.com) — free tier available
- **Fly.io** — free tier available
- **DigitalOcean App Platform** — ~$5/mo

Steps:
1. Push this repo to GitHub
2. Connect your hosting provider to the repo
3. Set all environment variables in the hosting dashboard
4. Update Twilio webhook URLs to your production URL
5. Update `PUBLIC_BASE_URL` in your environment

---

## Sample Owner Notification

**SMS:**
```
NEW LEAD — Sunrise Windows & Doors
Name: Sarah Mitchell
Phone: (555) 867-5309
Area: Marietta, GA — 42 Oakview Drive
Project: Replacement windows
Windows: 14
Timeline: Within 30 days
Call back: Afternoons after 2pm
```

**Email subject:** `New Window Lead: Sarah Mitchell | Sunrise Windows & Doors`

The email includes:
- All lead fields in a clean table
- The AI's call summary (1–2 sentences)
- The full conversation transcript
- The caller's caller-ID number

---

## Security & Privacy Notes

1. **No authentication on `/leads`** — This page shows all leads. Before going
   public, add a password or restrict to your IP address.

2. **Caller data is stored locally** — `leads.db` contains names, phone numbers,
   and addresses. Treat it like any customer list.

3. **Keep `.env` private** — It contains API keys and your email password.
   Never commit it to git (it's in `.gitignore`).

4. **Twilio signature validation** — For production, enable Twilio request
   signature validation to prevent fake webhook requests. See Twilio docs.

5. **GDPR/CCPA** — If you operate in a regulated state, callers should be
   informed they're being recorded/transcribed. Consult your local rules.
   You can add a disclosure to the greeting in `config.yaml`.

---

## Turning This Into a Template for Other Businesses

To re-use this for a different local business type:

1. **Edit `config.yaml`** — company name, contact info, service area
2. **Edit the AI prompt in `ai_conversation.py`** — change the questions to match
   the new business (plumber, roofer, HVAC, etc.)
3. **Edit `urgency_detector.py` keywords** — change emergency triggers
4. **Update the lead fields in `database.py`** — add/remove columns to match
   what the new business needs to capture
5. **Update the notification templates in `notifier.py`** — match the new fields

The infrastructure (Flask, Twilio, OpenAI, SQLite, SMTP) stays exactly the same.

---

## What Still Needs to Be Connected Manually

| Task | How |
|------|-----|
| Buy a Twilio number | console.twilio.com → Phone Numbers |
| Configure Twilio webhooks | Point to your server URL (see Step 7) |
| Create Gmail App Password | myaccount.google.com → Security |
| Set up OpenAI billing | platform.openai.com → Billing |
| Deploy to production server | Railway, Render, or Fly.io |
| Forward your business calls after hours | Set up on your cell carrier or PBX |

---

## Troubleshooting

**AI doesn't answer:** Check that your server is running and ngrok is connected.
Check the Twilio console for error logs on the call.

**No SMS/email:** Run `python scripts/test_notification.py` to test independently.
Check `.env` values. Make sure Gmail App Password is correct (not your login password).

**AI repeats itself or gets stuck:** This is usually a speech recognition timeout.
Try calling from a quieter location. You can increase the `timeout` and `speechTimeout`
values in `app.py`.

**OpenAI errors:** Check your API key and that your OpenAI account has credits.

**Calls not saving:** Check `leads.db` exists (it's created on first run).
Run `python scripts/view_leads.py` to see what's there.
