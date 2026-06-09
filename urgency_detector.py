"""
urgency_detector.py
-------------------
Scans caller speech for words/phrases that indicate an emergency.
If found, the lead is flagged URGENT so the owner knows to call back immediately.
"""


def detect_urgency(text: str, config: dict) -> dict:
    """
    Return a dict:
      { "is_urgent": bool, "reason": str | None }

    Checks the caller's words against the urgent_keywords list in config.yaml.
    Case-insensitive, whole-word or substring match.
    """
    if not text:
        return {"is_urgent": False, "reason": None}

    keywords: list[str] = config.get("escalation", {}).get("urgent_keywords", [])
    text_lower = text.lower()

    for kw in keywords:
        if kw.lower() in text_lower:
            return {"is_urgent": True, "reason": kw}

    return {"is_urgent": False, "reason": None}
