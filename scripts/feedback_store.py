#!/usr/bin/env python3
"""
Imprint: Response-linked feedback store.

Records user feedback events (positive/negative) linked to the preceding
assistant response. Supports both manual commands and automatic detection.

Events are stored as JSONL at ~/.hermes/data/imprint/feedback/events.jsonl

Usage:
    from feedback_store import record_feedback, load_events, find_by_session
    # Or via CLI:
    python3 feedback_store.py positive "naturalness and directness"
    python3 feedback_store.py negative "too long"
"""

import json
import hashlib
import argparse
import re
from pathlib import Path
from datetime import datetime, timezone

HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
FEEDBACK_DIR = DATA_DIR / "feedback"
EVENTS_PATH = FEEDBACK_DIR / "events.jsonl"

# Automatic feedback detection patterns (high confidence only)
AUTO_POSITIVE_PATTERNS = re.compile(
    r"\b(that response was really good|that was really good|"
    r"that'?s more like me|sounds like me|"
    r"that'?s exactly what i wanted|perfect response|"
    r"great response|love this response)\b",
    re.IGNORECASE,
)
AUTO_NEGATIVE_PATTERNS = re.compile(
    r"\b(that was too technical|that was too long|that was too formal|"
    r"that doesn'?t sound like me|too much ai slop|"
    r"that response was too|stop explaining so much|"
    r"that'?s not how i talk|that'?s not my style)\b",
    re.IGNORECASE,
)

# Confidence threshold for automatic detection
AUTO_DETECTION_THRESHOLD = 0.7


def record_feedback(
    feedback_type: str,
    session_id: str = "",
    user_message_id: int = 0,
    assistant_response_id: int = 0,
    assistant_response_text: str = "",
    reason: str = "",
    profile_version: str = "",
    runtime_hash: str = "",
) -> dict:
    """
    Record a feedback event to the JSONL store.
    Returns the event dict.
    """
    FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    
    event = {
        "event_id": hashlib.sha256(
            f"{session_id}:{user_message_id}:{datetime.now(timezone.utc).isoformat()}".encode()
        ).hexdigest()[:16],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "user_message_id": user_message_id,
        "assistant_response_id": assistant_response_id,
        "assistant_response_hash": compute_hash(assistant_response_text) if assistant_response_text else "",
        "feedback_type": feedback_type,
        "reason": reason,
        "profile_version": profile_version,
        "runtime_hash": runtime_hash,
    }
    
    with open(EVENTS_PATH, "a") as f:
        f.write(json.dumps(event) + "\n")
    
    return event


def compute_hash(text: str) -> str:
    """Short hash of text for linking."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def load_events() -> list[dict]:
    """Load all feedback events from the JSONL store."""
    if not EVENTS_PATH.exists():
        return []
    events = []
    with open(EVENTS_PATH) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return events


def find_by_session(session_id: str) -> list[dict]:
    """Find all feedback events for a given session."""
    return [e for e in load_events() if e.get("session_id") == session_id]


def detect_auto_feedback(message_content: str) -> tuple[str | None, str, float]:
    """
    Detect automatic feedback from a user message.
    Returns (feedback_type, reason, confidence) or (None, "", 0.0).
    """
    if AUTO_POSITIVE_PATTERNS.search(message_content):
        return "positive", "naturalness/directness similarity", 0.8
    if AUTO_NEGATIVE_PATTERNS.search(message_content):
        # Determine specific reason from the matched phrase
        lower = message_content.lower()
        if "too long" in lower:
            return "negative", "response too long", 0.8
        if "too technical" in lower:
            return "negative", "too technical", 0.8
        if "too formal" in lower:
            return "negative", "too formal", 0.8
        if "doesn't sound like me" in lower or "not my style" in lower:
            return "negative", "doesn't match user style", 0.8
        if "ai slop" in lower:
            return "negative", "AI-sounding language", 0.8
        return "negative", "general negative feedback", 0.7
    
    return None, "", 0.0


def resolve_preceding_assistant(db_path: str, session_id: str, user_timestamp: float) -> tuple[int | None, str | None, float | None, str]:
    """
    Find the immediately preceding assistant response in the same session.
    Returns (assistant_id, content, timestamp, hash) or (None, None, None, "").
    """
    import sqlite3
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, content, timestamp FROM messages "
        "WHERE session_id=? AND role='assistant' AND timestamp < ? AND active=1 "
        "ORDER BY timestamp DESC LIMIT 1",
        (session_id, user_timestamp)
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return None, None, None, ""
    asst_id, content, ts = row
    return asst_id, content, ts, compute_hash(content)


def resolve_and_record(db_path: str, user_message_id: int, feedback_type: str, reason: str = "") -> dict | None:
    """
    Look up user message in DB, find preceding assistant response, record feedback.
    Returns the event dict, or None if duplicate or not found.
    """
    import sqlite3
    
    # Check for duplicate
    events = load_events()
    for e in events:
        if e.get("user_message_id") == user_message_id:
            return None  # Already recorded
    
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT session_id, timestamp FROM messages WHERE id=?", (user_message_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    session_id, user_ts = row
    
    asst_id, asst_content, asst_ts, asst_hash = resolve_preceding_assistant(db_path, session_id, user_ts)
    
    return record_feedback(
        feedback_type=feedback_type,
        session_id=session_id,
        user_message_id=user_message_id,
        assistant_response_id=asst_id or 0,
        assistant_response_text=asst_content or "",
        reason=reason,
        profile_version=_get_profile_version(),
        runtime_hash=_get_runtime_hash(),
    )


def detect_and_record(db_path: str, content: str, session_id: str, user_message_id: int) -> dict | None:
    """
    Detect feedback from message content AND record it if confidence >= threshold.
    Returns the event dict, or None if no clear feedback detected or duplicate.
    """
    fb_type, reason, confidence = detect_auto_feedback(content)
    if not fb_type or confidence < AUTO_DETECTION_THRESHOLD:
        return None
    return resolve_and_record(db_path, user_message_id, fb_type, reason)


def _get_profile_version() -> str:
    """Get current profile version from the local profile."""
    try:
        import yaml
        profile_path = Path.home() / ".hermes" / "data" / "imprint" / "style_profile.yaml"
        if profile_path.exists():
            with open(profile_path) as f:
                data = yaml.safe_load(f) or {}
            return data.get("meta", {}).get("profile_version", "")
    except Exception:
        pass
    return ""


def _get_runtime_hash() -> str:
    """Get current runtime hash from the runtime file."""
    runtime_path = Path.home() / ".hermes" / "data" / "imprint" / "runtime_profile.txt"
    if runtime_path.exists():
        return compute_hash(runtime_path.read_text())
    return ""


def parse_command(cmd: str) -> tuple[str, str]:
    """
    Parse an /imprint command.
    Returns (feedback_type, reason).
    """
    parts = cmd.strip().split(None, 2)  # Split into max 3 parts
    if len(parts) < 2:
        return "", ""
    
    feedback_type = parts[1].lower()
    reason = parts[2] if len(parts) > 2 else ""
    
    if feedback_type not in ("positive", "negative"):
        return "", ""
    
    return feedback_type, reason


def main():
    parser = argparse.ArgumentParser(description="Imprint feedback store")
    parser.add_argument("command", choices=["positive", "negative", "list", "detect"])
    parser.add_argument("reason", nargs="?", default="")
    parser.add_argument("--session", type=str, default="")
    parser.add_argument("--user-msg-id", type=int, default=0)
    parser.add_argument("--assistant-msg-id", type=int, default=0)
    parser.add_argument("--message", type=str, default="", help="Message content for auto-detection")
    args = parser.parse_args()
    
    if args.command in ("positive", "negative"):
        event = record_feedback(
            feedback_type=args.command,
            session_id=args.session,
            user_message_id=args.user_msg_id,
            assistant_response_id=args.assistant_msg_id,
            reason=args.reason,
        )
        print(f"Recorded {args.command} feedback: {event['event_id']}")
    
    elif args.command == "list":
        events = load_events()
        print(f"Total events: {len(events)}")
        for e in events:
            print(f"  {e['timestamp']} {e['feedback_type']} - {e.get('reason', '')}")
    
    elif args.command == "detect":
        if not args.message:
            print("Provide --message for detection")
            return
        fb_type, reason, confidence = detect_auto_feedback(args.message)
        if fb_type and confidence >= AUTO_DETECTION_THRESHOLD:
            print(f"Detected: {fb_type} (confidence: {confidence}) - {reason}")
        else:
            print("No clear feedback detected")


if __name__ == "__main__":
    main()