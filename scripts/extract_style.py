#!/usr/bin/env python3
"""
Imprint: Extract user messages from Hermes session history.

Pulls all user-role messages from the Hermes state.db, filters to real user messages
(not tool results, not system messages), separates text from voice transcripts,
and caches them for the analysis script.

Usage:
    python3 extract_style.py [--limit N] [--profile NAME]

Options:
    --limit N     Maximum messages to extract (default: 5000)
    --profile     Hermes profile to extract from (default: current profile)
"""

import sqlite3
import json
import os
import argparse
from pathlib import Path
from datetime import datetime

# Paths
HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
CACHE_DIR = DATA_DIR / "message_cache"

# Message filters — patterns that indicate the content is NOT from the user
SKIP_PATTERNS = [
    # Tool results / system messages
    "[OUT-OF-BAND USER MESSAGE",
    "<function_results>",
    "<tool_result",
    "untrusted_tool_result",
    # Session metadata
    "[Session started:",
    "[CONVERSATION",
    "[CONTEXT",
]

# Voice message indicators (how Hermes marks transcribed voice messages)
VOICE_INDICATORS = [
    "[voice message]",
    "[voice transcript]",
    "voice message transcript",
    "[The user sent a voice message",
]

# Minimum message length to be meaningful (short acks don't tell us much about style)
MIN_MEANINGFUL_LENGTH = 15

# Maximum messages to process in one run
DEFAULT_LIMIT = 5000


def get_db_path(profile: str = None) -> Path:
    """Get the state.db path for the given profile, or the default."""
    if profile and profile != "default":
        p = HERMES_HOME / "profiles" / profile / "state.db"
        if p.exists():
            return p
    default_db = HERMES_HOME / "state.db"
    if default_db.exists():
        return default_db
    raise FileNotFoundError(f"No state.db found in {HERMES_HOME}")


def is_real_user_message(content: str) -> bool:
    """Check if a message is genuinely from the user (not a tool result, system msg, etc.)."""
    if not content or len(content.strip()) == 0:
        return False
    
    # Skip tool results and system messages
    for pattern in SKIP_PATTERNS:
        if pattern in content:
            return False
    
    # Skip pure URL messages (no style signal)
    stripped = content.strip()
    if stripped.startswith("http") and len(stripped) < 200:
        return False
    
    # Skip very short messages that are just acks
    if len(stripped) < MIN_MEANINGFUL_LENGTH:
        return False
    
    return True


def is_voice_message(content: str) -> bool:
    """Check if a message appears to be a voice transcript."""
    lower = content.lower()
    for indicator in VOICE_INDICATORS:
        if indicator.lower() in lower:
            return True
    return False


def extract_messages(db_path: Path, limit: int = DEFAULT_LIMIT) -> dict:
    """
    Extract user messages from the session database.
    
    Returns:
        {
            "text_messages": [list of text messages],
            "voice_messages": [list of voice transcripts],
            "stats": {extraction statistics}
        }
    """
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    
    # Get all user messages with content, ordered by time
    cur.execute("""
        SELECT id, session_id, content, timestamp 
        FROM messages 
        WHERE role = 'user' 
        AND content IS NOT NULL 
        AND content != ''
        AND active = 1
        ORDER BY timestamp ASC
    """)
    
    all_rows = cur.fetchall()
    conn.close()
    
    text_messages = []
    voice_messages = []
    skipped = 0
    
    import re

    for row in all_rows:
        msg_id, session_id, content, timestamp = row
        
        if not is_real_user_message(content):
            skipped += 1
            continue
        
        raw = content.strip()
        
        # Check for voice messages BEFORE cleaning — the wrapper itself is the indicator.
        # PITFALL: The regex cleaning step below strips [bracketed] prefixes, which also
        # strips the voice message wrapper "[The user sent a voice message~ ...]".
        # Voice detection MUST happen before cleaning, and the transcript text must be
        # extracted from within the wrapper separately.
        is_voice = is_voice_message(raw)
        
        if is_voice:
            # Extract the transcript text from within the voice message wrapper.
            # Format: [The user sent a voice message~ Here's what they said: "..."  ]
            voice_match = re.search(r"Here's what they said:\s*\"(.*?)\"\s*\]", raw, re.DOTALL)
            if voice_match:
                cleaned = voice_match.group(1).strip()
            else:
                # Fallback: strip the wrapper prefix and trailing bracket
                cleaned = re.sub(r'^\[The user sent a voice message~\s*', '', raw)
                cleaned = re.sub(r'\s*\]$', '', cleaned)
                cleaned = cleaned.strip()
        else:
            # Regular text message — clean sender prefixes like [Jay Boss]
            cleaned = raw
            cleaned = re.sub(r'^\[.+?\]\s*', '', cleaned)
            cleaned = re.sub(r'\s*\[.+?\]$', '', cleaned)
            cleaned = cleaned.strip()
        
        if len(cleaned) < MIN_MEANINGFUL_LENGTH:
            skipped += 1
            continue
        
        msg_data = {
            "id": msg_id,
            "session_id": session_id,
            "content": cleaned,
            "timestamp": timestamp,
            "date": datetime.fromtimestamp(timestamp).isoformat() if timestamp else None,
        }
        
        if is_voice:
            voice_messages.append(msg_data)
        else:
            text_messages.append(msg_data)
    
    # Apply limit (prefer most recent)
    if len(text_messages) > limit:
        text_messages = text_messages[-limit:]
    
    return {
        "text_messages": text_messages,
        "voice_messages": voice_messages,
        "stats": {
            "total_scanned": len(all_rows),
            "text_count": len(text_messages),
            "voice_count": len(voice_messages),
            "skipped": skipped,
            "limit_applied": limit,
            "extracted_at": datetime.now().isoformat(),
            "db_path": str(db_path),
        }
    }


def save_cache(data: dict, cache_dir: Path = CACHE_DIR):
    """Save extracted messages to the cache directory."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    
    # Save text messages
    with open(cache_dir / "text_messages.json", "w") as f:
        json.dump(data["text_messages"], f, indent=2, ensure_ascii=False)
    
    # Save voice messages
    with open(cache_dir / "voice_messages.json", "w") as f:
        json.dump(data["voice_messages"], f, indent=2, ensure_ascii=False)
    
    # Save stats
    with open(cache_dir / "extraction_stats.json", "w") as f:
        json.dump(data["stats"], f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description="Extract user messages for Imprint style analysis")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"Max messages to extract (default: {DEFAULT_LIMIT})")
    parser.add_argument("--profile", type=str, default=None, help="Hermes profile to extract from")
    args = parser.parse_args()
    
    db_path = get_db_path(args.profile)
    print(f"Extracting from: {db_path}")
    
    data = extract_messages(db_path, limit=args.limit)
    
    save_cache(data)
    
    stats = data["stats"]
    print(f"\nExtraction complete:")
    print(f"  Total scanned: {stats['total_scanned']:,}")
    print(f"  Text messages: {stats['text_count']:,}")
    print(f"  Voice transcripts: {stats['voice_count']:,}")
    print(f"  Skipped (non-user/short): {stats['skipped']:,}")
    print(f"\nCached to: {CACHE_DIR}")


if __name__ == "__main__":
    main()