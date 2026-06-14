AI Receptionist — Quick Start Guide
=====================================
Company: {{COMPANY}}
AI phone number: {{TWILIO_NUMBER}}


WHAT THIS DOES
--------------
When you don't answer your phone, calls forward to {{TWILIO_NUMBER}}.
The AI answers, collects the caller's info, and sends you a text + email
with a complete lead summary — usually within seconds of the call ending.


STEP 1 — RUN THE APP
---------------------
Mac or Linux:
  Open Terminal, go to this folder, and run:
    bash start.sh

Windows:
  Double-click start.bat

  → First time takes about 60 seconds to install packages.
  → After that, it starts in a few seconds.

  If Python isn't installed: download from https://python.org/downloads
  (Check "Add Python to PATH" during install.)


STEP 2 — GET A PUBLIC WEB ADDRESS
-----------------------------------
The app needs a public URL so Twilio can reach it.
This uses SSH (already on your Mac or Windows 10+ computer — nothing to download).

Open a NEW terminal/command prompt window and run:

  Mac/Linux:  ssh -R 80:localhost:5000 nokey@localhost.run
  Windows:    ssh -R 80:localhost:5000 nokey@localhost.run

It will display a line like:
  xxxxxxxx.localhost.run tunneled with tls termination, https://xxxxxxxx.localhost.run

Copy the https://... URL.


STEP 3 — TELL TWILIO TO USE IT
--------------------------------
1. Go to https://console.twilio.com
2. Click "Phone Numbers" → "Active numbers" → click {{TWILIO_NUMBER}}
3. Under "Voice & Fax" → "A Call Comes In":
   - Method: HTTP POST
   - URL: https://YOUR-URL-FROM-STEP-2/call

4. Under "Call Status Changes":
   - URL: https://YOUR-URL-FROM-STEP-2/status
   - Method: HTTP POST

5. Click Save.


STEP 4 — SET UP CALL FORWARDING
---------------------------------
Tell your phone to forward unanswered calls to {{TWILIO_NUMBER}}.

iPhone:
  Settings → Phone → Call Forwarding → When Unanswered

Android (most):
  Phone app → ⋮ menu → Settings → Supplementary Services →
  Forward when Unanswered

Or call your cell carrier and ask them to set it up for you.
It usually takes 2 minutes.


EVERY TIME AFTER THE FIRST
----------------------------
1. Run start.sh (or start.bat)
2. In a separate window: ssh -R 80:localhost:5000 nokey@localhost.run
3. If Twilio shows a different URL than before, update it (Step 3 again).

  TIP: For a permanent URL that never changes, sign up for ngrok at
  ngrok.com ($10/month). Then your Twilio webhook only needs to be set once.


VIEW YOUR LEADS
----------------
While the app is running, open a browser and go to:
  http://localhost:5000/leads


TROUBLESHOOTING
----------------
"Permission denied" on start.sh:
  Run: chmod +x start.sh  then try again.

Caller hears nothing / call drops:
  Make sure the app is running AND the SSH tunnel is active.

Didn't receive text/email:
  Check that OWNER_PHONE and OWNER_EMAIL are filled in the .env file.
  For Gmail, make sure you used an App Password (not your regular password).

The .env file (all your settings) is in the same folder as start.sh.
You can open it with any text editor to make changes.

