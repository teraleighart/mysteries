#!/usr/bin/env python3
"""
test_notification.py
--------------------
Send a fake lead notification to the owner to verify that
SMS and email are working BEFORE hooking up the phone system.

Usage:
    python scripts/test_notification.py
    python scripts/test_notification.py --urgent
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from config_loader import load_config
from notifier import send_notifications

SAMPLE_LEAD = {
    "call_sid":       "test-call-001",
    "caller_number":  "+15559876543",
    "name":           "Jennifer Calloway",
    "phone":          "(555) 987-6543",
    "address":        "Roswell, GA 30075",
    "project_type":   "Replacement windows",
    "window_count":   "9 windows",
    "timeline":       "Within 30 days",
    "callback_time":  "Weekday mornings",
    "email":          "jcalloway@example.com",
    "urgency":        "normal",
    "urgency_reason": None,
    "notes":          "2-story colonial, all double-hung. Interested in energy-efficient glass.",
    "call_summary":   (
        "Jennifer is looking to replace all 9 windows in her Roswell home. "
        "She wants energy-efficient glass and would like a quote within the next few weeks."
    ),
    "transcript":     '[{"role":"user","content":"Hi, I need new windows"},{"role":"assistant","content":"Sure! Could I start with your name?"},{"role":"user","content":"Jennifer Calloway"},{"role":"assistant","content":"Great, Jennifer! What\'s the best number to reach you?"}]',
}

SAMPLE_URGENT_LEAD = {
    **SAMPLE_LEAD,
    "call_sid":       "test-call-urgent-001",
    "name":           "Marcus Truelove",
    "phone":          "(555) 222-3344",
    "address":        "Alpharetta, GA",
    "project_type":   "Emergency repair",
    "window_count":   "1 window",
    "timeline":       "TODAY — urgent",
    "urgency":        "URGENT",
    "urgency_reason": "broken glass",
    "notes":          "Storm broke a front window last night. Needs emergency board-up or repair ASAP.",
    "call_summary":   (
        "Marcus has a broken front window from storm damage. It happened overnight "
        "and needs to be addressed today for security reasons."
    ),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--urgent", action="store_true", help="Send test with URGENT flag")
    args = parser.parse_args()

    config = load_config()
    lead   = SAMPLE_URGENT_LEAD if args.urgent else SAMPLE_LEAD
    label  = "URGENT" if args.urgent else "normal"

    print(f"\nSending test {label} lead notification...")
    print(f"  → SMS to:   {config['company']['phone']}")
    print(f"  → Email to: {config['company']['email']}")
    print()

    send_notifications(lead, config)
    print("Done. Check your phone and email.\n")


if __name__ == "__main__":
    main()
