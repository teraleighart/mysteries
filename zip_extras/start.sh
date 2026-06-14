#!/bin/bash
# ============================================================
#  AI Receptionist — Start Script (Mac / Linux)
#  Double-click this or run:  bash start.sh
# ============================================================

set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo ""
echo "====================================="
echo "   AI Receptionist — Starting Up"
echo "====================================="
echo ""

# ── Check Python 3 ────────────────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
  echo "ERROR: Python 3 is not installed."
  echo ""
  echo "Download it from:  https://python.org/downloads"
  echo ""
  read -p "Press Enter to exit..."
  exit 1
fi

PYTHON=$(command -v python3)

# ── First-time setup: create virtual environment ──────────────────────────────
if [ ! -d ".venv" ]; then
  echo "First-time setup — installing packages (about 60 seconds)..."
  echo ""
  "$PYTHON" -m venv .venv
  source .venv/bin/activate
  pip install --quiet --upgrade pip
  pip install --quiet -r requirements.txt
  echo ""
  echo "✓ All packages installed."
else
  source .venv/bin/activate
fi

# ── Start the receptionist ────────────────────────────────────────────────────
echo ""
echo "✓ Receptionist is starting..."
echo ""
echo "─────────────────────────────────────────────"
echo " NEXT: Open a new Terminal window and run:"
echo ""
echo "   ssh -R 80:localhost:5000 nokey@localhost.run"
echo ""
echo " Copy the https://... URL it gives you."
echo " Paste it into Twilio → your phone number → Voice webhook:"
echo "   Incoming calls:    https://YOUR-URL/call   (POST)"
echo "   Status callback:   https://YOUR-URL/status (POST)"
echo "─────────────────────────────────────────────"
echo ""
echo " View your leads:  http://localhost:5000/leads"
echo " Press Ctrl+C to stop."
echo "─────────────────────────────────────────────"
echo ""

python3 app.py
