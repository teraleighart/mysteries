"""
generator.py — Onboarding form that lives on your server.

Business owners visit this page, fill in their info, and download a
ready-to-run ZIP. No GitHub, no config editing on their end.

Run:  python generator.py
Open: http://localhost:8000  (or your domain)
"""

import io
import json
import logging
import os
import zipfile
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, send_file

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")

app = Flask(__name__)
ROOT = Path(__file__).parent

# Optional: set FORM_ACCESS_CODE in .env to require a code before the form loads.
ACCESS_CODE = os.getenv("FORM_ACCESS_CODE", "")


@app.route("/", methods=["GET"])
def index():
    code = request.args.get("code", "")
    if ACCESS_CODE and code != ACCESS_CODE:
        return (
            "<html><body style='font-family:sans-serif;max-width:400px;margin:80px auto;text-align:center'>"
            "<h2>Enter your access code</h2>"
            "<form><input name='code' type='text' style='padding:8px;font-size:16px;width:200px'> "
            "<button style='padding:8px 16px;font-size:16px'>Go</button></form></body></html>",
            200,
        )
    return render_template("setup.html")


@app.route("/generate", methods=["POST"])
def generate():
    f = request.form

    # ── Build the .env content ────────────────────────────────────────────────
    company    = f.get("company_name", "").strip()
    owner_cell = f.get("owner_phone", "").strip()
    owner_email= f.get("owner_email", "").strip()
    area       = f.get("service_area", "").strip()
    twilio_sid = f.get("twilio_sid", "").strip()
    twilio_tok = f.get("twilio_token", "").strip()
    twilio_num = f.get("twilio_number", "").strip()
    openai_key = f.get("openai_key", "").strip()
    smtp_user  = f.get("smtp_user", "").strip()
    smtp_pass  = f.get("smtp_password", "").strip()
    ai_voice   = f.get("ai_voice", "Polly.Joanna").strip()

    env_lines = [
        f"COMPANY_NAME={company}",
        f"OWNER_PHONE={owner_cell}",
        f"OWNER_EMAIL={owner_email}",
        f"SERVICE_AREA={area}",
        "",
        f"TWILIO_ACCOUNT_SID={twilio_sid}",
        f"TWILIO_AUTH_TOKEN={twilio_tok}",
        f"TWILIO_PHONE_NUMBER={twilio_num}",
        "",
        f"OPENAI_API_KEY={openai_key}",
        f"AI_MODEL=gpt-4o-mini",
        "",
        f"SMTP_USER={smtp_user}",
        f"SMTP_PASSWORD={smtp_pass}",
        f"SMTP_HOST=smtp.gmail.com",
        f"SMTP_PORT=587",
        "",
        f"SEND_SMS={'true' if owner_cell else 'false'}",
        f"SEND_EMAIL={'true' if smtp_user else 'false'}",
        f"AI_VOICE={ai_voice}",
        f"PORT=5000",
    ]
    env_content = "\n".join(env_lines) + "\n"

    # ── Build knowledge_base.json ─────────────────────────────────────────────
    questions = f.getlist("q")
    answers   = f.getlist("a")
    kb = [
        {"q": q.strip(), "a": a.strip()}
        for q, a in zip(questions, answers)
        if q.strip() and a.strip()
    ]
    kb_content = json.dumps(kb, indent=2)

    # ── Build the ZIP in memory ───────────────────────────────────────────────
    buf = io.BytesIO()
    folder = company.replace(" ", "_").replace("/", "-") if company else "AI_Receptionist"

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # Core app
        zf.write(ROOT / "app.py",            f"{folder}/app.py")
        zf.write(ROOT / "requirements.txt",  f"{folder}/requirements.txt")

        # Pre-filled config
        zf.writestr(f"{folder}/.env",              env_content)
        zf.writestr(f"{folder}/knowledge_base.json", kb_content)

        # Launch scripts + readme
        zf.write(ROOT / "zip_extras/start.sh",    f"{folder}/start.sh")
        zf.write(ROOT / "zip_extras/start.bat",   f"{folder}/start.bat")

        # Customized README with their Twilio number filled in
        readme = (ROOT / "zip_extras/README.txt").read_text()
        readme = readme.replace("{{TWILIO_NUMBER}}", twilio_num or "your Twilio number")
        readme = readme.replace("{{COMPANY}}",       company or "your company")
        zf.writestr(f"{folder}/README.txt", readme)

    buf.seek(0)
    safe_name = folder + ".zip"
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=safe_name,
    )


if __name__ == "__main__":
    port = int(os.getenv("GENERATOR_PORT", 8000))
    logging.info("Generator form running on port %d", port)
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_ENV") == "development")
