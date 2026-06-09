#!/usr/bin/env python3
"""
view_leads.py
-------------
Command-line tool to view leads stored in the SQLite database.

Usage:
    python scripts/view_leads.py           # Show last 20 leads
    python scripts/view_leads.py --all     # Show all leads
    python scripts/view_leads.py --id 5    # Show full detail for lead #5
"""

import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_all_leads, init_db, _connect


def show_list(limit: int) -> None:
    init_db()
    leads = get_all_leads(limit=limit)
    if not leads:
        print("No leads yet.")
        return

    print(f"\n{'#':<4} {'Date':<20} {'Name':<18} {'Phone':<16} {'Area':<18} {'Project':<22} {'Urgency'}")
    print("─" * 110)
    for lead in leads:
        urgency = lead.get("urgency", "normal").upper()
        marker  = "🚨 " if urgency == "URGENT" else "   "
        print(
            f"{lead['id']:<4} "
            f"{str(lead.get('created_at',''))[:19]:<20} "
            f"{str(lead.get('name') or '—')[:17]:<18} "
            f"{str(lead.get('phone') or lead.get('caller_number') or '—')[:15]:<16} "
            f"{str(lead.get('address') or '—')[:17]:<18} "
            f"{str(lead.get('project_type') or '—')[:21]:<22} "
            f"{marker}{urgency}"
        )
    print(f"\n{len(leads)} lead(s) shown.\n")


def show_detail(lead_id: int) -> None:
    init_db()
    conn = _connect()
    row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    conn.close()
    if row is None:
        print(f"Lead #{lead_id} not found.")
        return

    lead = dict(row)
    print(f"\n{'═'*60}")
    print(f"  LEAD #{lead_id}")
    print(f"{'═'*60}")

    fields = [
        ("Date", "created_at"),
        ("Name", "name"),
        ("Phone", "phone"),
        ("Caller Number", "caller_number"),
        ("Address/Area", "address"),
        ("Project Type", "project_type"),
        ("# of Windows", "window_count"),
        ("Timeline", "timeline"),
        ("Best Callback", "callback_time"),
        ("Email", "email"),
        ("Urgency", "urgency"),
        ("Urgency Reason", "urgency_reason"),
        ("Notes", "notes"),
        ("Call Summary", "call_summary"),
    ]
    for label, key in fields:
        val = lead.get(key) or "—"
        print(f"  {label:<18} {val}")

    # Pretty-print transcript
    raw = lead.get("transcript", "")
    if raw:
        print(f"\n{'─'*60}")
        print("  TRANSCRIPT")
        print(f"{'─'*60}")
        try:
            messages = json.loads(raw)
            for m in messages:
                role  = m.get("role", "?").upper()
                color = "\033[36m" if role == "USER" else "\033[33m"
                reset = "\033[0m"
                print(f"  {color}{role:<12}{reset} {m.get('content','')}")
        except Exception:
            print(raw)

    print(f"{'═'*60}\n")


def main():
    parser = argparse.ArgumentParser(description="View window company leads")
    parser.add_argument("--all", action="store_true", help="Show all leads (no limit)")
    parser.add_argument("--id",  type=int,            help="Show full detail for a lead ID")
    args = parser.parse_args()

    if args.id:
        show_detail(args.id)
    else:
        show_list(limit=9999 if args.all else 20)


if __name__ == "__main__":
    main()
