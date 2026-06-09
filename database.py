"""
database.py
-----------
SQLite database operations for leads and active call sessions.

Two tables:
  - leads: permanent record of every completed call / collected lead
  - call_sessions: temporary conversation state for calls in progress
    (Twilio calls our server once per caller turn; we need to remember
     the conversation between those separate HTTP requests.)
"""

import sqlite3
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

DB_PATH = "leads.db"


# ── Schema ───────────────────────────────────────────────────────────────────

def init_db() -> None:
    """Create tables if they don't exist yet. Safe to call on every startup."""
    conn = _connect()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            call_sid        TEXT UNIQUE,
            caller_number   TEXT,
            name            TEXT,
            phone           TEXT,
            address         TEXT,
            project_type    TEXT,
            window_count    TEXT,
            timeline        TEXT,
            callback_time   TEXT,
            email           TEXT,
            urgency         TEXT DEFAULT 'normal',
            urgency_reason  TEXT,
            notes           TEXT,
            call_summary    TEXT,
            transcript      TEXT,
            notified        INTEGER DEFAULT 0,
            created_at      TEXT DEFAULT (datetime('now','localtime'))
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS call_sessions (
            call_sid        TEXT PRIMARY KEY,
            caller_number   TEXT,
            messages        TEXT,           -- JSON array of {role, content}
            collected_data  TEXT,           -- JSON object of gathered fields
            is_complete     INTEGER DEFAULT 0,
            created_at      TEXT DEFAULT (datetime('now','localtime')),
            updated_at      TEXT DEFAULT (datetime('now','localtime'))
        )
    """)

    conn.commit()
    conn.close()
    logger.info("Database initialised at %s", DB_PATH)


# ── Session helpers (used during active calls) ────────────────────────────────

def create_session(call_sid: str, caller_number: str) -> None:
    conn = _connect()
    conn.execute(
        "INSERT OR IGNORE INTO call_sessions (call_sid, caller_number, messages, collected_data) "
        "VALUES (?, ?, ?, ?)",
        (call_sid, caller_number, json.dumps([]), json.dumps({})),
    )
    conn.commit()
    conn.close()


def get_session(call_sid: str) -> dict | None:
    conn = _connect()
    row = conn.execute(
        "SELECT * FROM call_sessions WHERE call_sid = ?", (call_sid,)
    ).fetchone()
    conn.close()
    if row is None:
        return None
    return dict(row)


def update_session(call_sid: str, messages: list, collected_data: dict, is_complete: bool) -> None:
    conn = _connect()
    conn.execute(
        """UPDATE call_sessions
           SET messages = ?, collected_data = ?, is_complete = ?, updated_at = datetime('now','localtime')
           WHERE call_sid = ?""",
        (json.dumps(messages), json.dumps(collected_data), int(is_complete), call_sid),
    )
    conn.commit()
    conn.close()


# ── Lead helpers (permanent record after call ends) ───────────────────────────

def save_lead(data: dict) -> int:
    """
    Insert or update a lead record. Returns the row id.
    `data` is a flat dict whose keys match the leads table columns.
    """
    conn = _connect()
    cur = conn.cursor()

    cur.execute(
        """INSERT INTO leads
               (call_sid, caller_number, name, phone, address, project_type,
                window_count, timeline, callback_time, email, urgency,
                urgency_reason, notes, call_summary, transcript)
           VALUES
               (:call_sid, :caller_number, :name, :phone, :address, :project_type,
                :window_count, :timeline, :callback_time, :email, :urgency,
                :urgency_reason, :notes, :call_summary, :transcript)
           ON CONFLICT(call_sid) DO UPDATE SET
               name           = excluded.name,
               phone          = excluded.phone,
               address        = excluded.address,
               project_type   = excluded.project_type,
               window_count   = excluded.window_count,
               timeline       = excluded.timeline,
               callback_time  = excluded.callback_time,
               email          = excluded.email,
               urgency        = excluded.urgency,
               urgency_reason = excluded.urgency_reason,
               notes          = excluded.notes,
               call_summary   = excluded.call_summary,
               transcript     = excluded.transcript
        """,
        {
            "call_sid":       data.get("call_sid", ""),
            "caller_number":  data.get("caller_number", ""),
            "name":           data.get("name"),
            "phone":          data.get("phone"),
            "address":        data.get("address"),
            "project_type":   data.get("project_type"),
            "window_count":   data.get("window_count"),
            "timeline":       data.get("timeline"),
            "callback_time":  data.get("callback_time"),
            "email":          data.get("email"),
            "urgency":        data.get("urgency", "normal"),
            "urgency_reason": data.get("urgency_reason"),
            "notes":          data.get("notes"),
            "call_summary":   data.get("call_summary"),
            "transcript":     data.get("transcript"),
        },
    )
    lead_id = cur.lastrowid
    conn.commit()
    conn.close()
    logger.info("Lead saved (id=%s, call_sid=%s)", lead_id, data.get("call_sid"))
    return lead_id


def mark_notified(call_sid: str) -> None:
    conn = _connect()
    conn.execute("UPDATE leads SET notified = 1 WHERE call_sid = ?", (call_sid,))
    conn.commit()
    conn.close()


def get_all_leads(limit: int = 100) -> list[dict]:
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM leads ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Internal ─────────────────────────────────────────────────────────────────

def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # lets us access columns by name
    return conn
