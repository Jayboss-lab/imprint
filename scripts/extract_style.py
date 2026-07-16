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
import re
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

# Cron/system message patterns — these are stored under user role but not from the user
SYSTEM_PATTERNS = [
    "[SILENT]",
    "## Script Output",
    "## Output from job",
    "Run /home/",
    "[IMPORTANT: You are running as a scheduled cron job",
    "[ASYNC DELEGATION BATCH COMPLETE",
    "[CONTEXT COMPACTION",
    "[System note:",
    "pre-run script",
    "pending_response.json",
    "health_check.py",
    "health_alert.txt",
    "You are a read-only",
    "You are Herman",
    "You are the Nightly Surprise Builder",
    "You are the Pain Point Scanner",
    "You are running as a scheduled cron job",
    "## Output from job",
    "Nightly Surprise Builder",
    "DELIVERY: Your final response",
]

# Agent command patterns
COMMAND_PATTERNS = [
    "load brain",
    "/new",
    "/imprint",
    "begin next session",
]

# Pasted content indicators
PASTED_PATTERNS = [
    "```",  # Code blocks
    "{\"",  # JSON
    "model:\n  default:",
    "[boot]",
    "systemd=true",
]

# Programming keywords that signal code content
PROGRAMMING_KEYWORDS = {
    "def ", "import ", "from ", "class ", "return ", "if __name__",
    "function ", "var ", "let ", "const ", "console.log", "console.error",
    "print(", "sys.exit", "os.path", "self.", "public ", "private ",
    "null", "undefined", "void ", "async ", "await ", "lambda ",
    "try:", "except:", "finally:", "raise ", "throw ", "catch ",
    "#include", "#define", "struct ", "typedef ",
    "git clone", "git push", "git commit", "npm install", "pip install",
    "sudo apt", "docker run", "docker build", "kubectl",
    "chmod +x", "mkdir -p", "systemctl ",
}

# Symbols that indicate code rather than natural language
CODE_SYMBOLS = set("{}[]();<>=")

# Stack trace indicators
STACK_TRACE_PATTERNS = [
    "Traceback (most recent call last)",
    "at java.lang",
    "at com.",
    "at org.",
    "at sun.",
    "Exception in thread",
    "Caused by:",
    "  File \"",
    "    line ",
    "Error: ",
    "error:",
    "SyntaxError:",
    "TypeError:",
    "ValueError:",
    "AttributeError:",
    "ImportError:",
    "ModuleNotFoundError:",
]

# Shell command indicators
SHELL_PATTERNS = [
    "grabb@", "jaybo@", "root@",  # Shell prompts
    "PS C:\\",
    "sudo ",
    "chmod ",
    "chown ",
    "wget ",
    "curl -",
    "apt list",
    "dpkg ",
    "systemctl ",
    "/usr/bin/",
    "/usr/local/",
    "export ",
    "echo $",
    "grep -",
    "find . -",
    "tar -",
    "nohup ",
]

# Common English words for ratio calculation
COMMON_ENGLISH_WORDS = frozenset(
    "the and for that this with not you are was but have they from "
    "which one would all will there can their what about if your "
    "yeah ok so just right now think good basically look thing stuff "
    "mate gonna yes no can what do don is it was get got going "
    "like know mean want need see say tell ask did does been being"
    .split()
)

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
    
    # Skip cron/system messages stored under user role
    for pattern in SYSTEM_PATTERNS:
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


def detect_code_heavy(content: str) -> bool:
    """
    Detect whether content is code-heavy pasted content that should not
    be treated as natural user language.

    Uses multiple signals:
    - Programming keyword density
    - Code symbol ratio (braces, parens, semicolons, indentation)
    - Stack trace patterns
    - Shell command patterns
    - JSON-like structure
    - Import/function declarations
    - Identifier density vs natural language

    Does NOT filter messages that merely discuss code in natural language.
    Only flags messages that are predominantly code rather than prose.
    """
    lower = content.lower()
    total_len = len(content)
    if total_len < 50:
        return False  # Too short to be code-heavy pasted content

    # Quick checks: explicit patterns
    for pattern in STACK_TRACE_PATTERNS:
        if pattern in content or pattern.lower() in lower:
            return True

    for pattern in SHELL_PATTERNS:
        if pattern in content or pattern.lower() in lower:
            # Only flag if the message is mostly shell commands, not just mentioning one
            if total_len < 500:
                return True

    # Code fence check (triple backtick)
    if content.count("```") >= 2:
        return True

    # Count programming keywords
    kw_count = sum(1 for kw in PROGRAMMING_KEYWORDS if kw in content or kw.lower() in lower)

    # Count code symbols
    symbol_count = sum(1 for c in content if c in CODE_SYMBOLS)
    symbol_ratio = symbol_count / total_len

    # Tokenize words and check English ratio
    words = re.findall(r"\b[a-z']+\b", lower)
    total_words = len(words)
    if total_words == 0:
        return symbol_ratio > 0.05  # All symbols, no words

    english_word_count = sum(1 for w in words if w in COMMON_ENGLISH_WORDS)
    english_ratio = english_word_count / total_words

    # Check for semicolons at end of lines (code pattern)
    semicolon_lines = sum(1 for line in content.split("\n") if line.rstrip().endswith(";"))
    total_lines = content.count("\n") + 1
    semicolon_ratio = semicolon_lines / total_lines if total_lines > 0 else 0

    # Check for indentation patterns (4+ spaces or tabs at start of lines)
    indented_lines = sum(1 for line in content.split("\n") if line.startswith(("    ", "\t")))
    indent_ratio = indented_lines / total_lines if total_lines > 0 else 0

    # JSON-like: starts with { or [ and has key-value pairs
    stripped = content.strip()
    if (stripped.startswith("{") or stripped.startswith("[")) and ": " in content:
        if symbol_ratio > 0.03:
            return True

    # Decision logic:
    # 1. High programming keyword count (5+) + low English ratio → code
    if kw_count >= 5 and english_ratio < 0.3:
        return True

    # 2. Very high symbol ratio (>8%) + low English ratio → code
    if symbol_ratio > 0.08 and english_ratio < 0.25:
        return True

    # 3. Many semicolon-terminated lines + indentation → code
    if semicolon_ratio > 0.3 and indent_ratio > 0.2:
        return True

    # 4. High identifier density (camelCase or snake_case words that aren't English)
    # Count words that look like identifiers (mixed case or contain underscores, not common English)
    identifier_words = sum(
        1 for w in words
        if len(w) > 3 and w not in COMMON_ENGLISH_WORDS
        and (re.match(r"^[a-z]+[A-Z]", w) or "_" in w or w.islower() and len(w) > 8)
    )
    identifier_ratio = identifier_words / total_words
    if identifier_ratio > 0.5 and english_ratio < 0.2:
        return True

    # 5. Long content (>1000 chars) with high symbol ratio and low English ratio
    if total_len > 1000 and symbol_ratio > 0.04 and english_ratio < 0.2:
        return True

    # 6. import/from/def/function at start of multiple lines
    code_line_starts = sum(
        1 for line in content.split("\n")
        if any(line.strip().startswith(kw) for kw in ["import ", "from ", "def ", "class ", "function ", "const ", "var ", "let ", "public ", "private ", "if ", "for ", "while ", "try:", "except:"])
    )
    if code_line_starts >= 3:
        return True

    return False


def classify_message(content: str, is_voice: bool) -> tuple[str, float]:
    """
    Classify a message and return (message_type, confidence).

    message_type options:
    - natural: genuine user communication
    - command: agent commands like "Load brain"
    - pasted_content: code blocks, JSON, configs
    - code_heavy: unfenced code, stack traces, shell output
    - correction: user correcting the agent
    - complaint: user expressing dissatisfaction
    - positive_feedback: user expressing satisfaction
    - request_simplify: user asking to simplify/shorten
    - request_detail: user asking for more detail
    - system_generated: cron/system messages that slipped through
    - boilerplate: repeated near-duplicate content
    """
    lower = content.lower().strip()

    # Check for agent commands
    for cmd in COMMAND_PATTERNS:
        if lower.startswith(cmd) and len(content) < 50:
            return "command", 0.1

    # Check for pasted content (explicit patterns like code fences, JSON)
    for pattern in PASTED_PATTERNS:
        if pattern in content:
            return "pasted_content", 0.1

    # Check for code-heavy content (unfenced code, stack traces, shell output)
    if detect_code_heavy(content):
        return "code_heavy", 0.05

    # Check for correction patterns
    if re.search(r"\b(no|don't|stop|wrong|not that|actually no|that's not)\b", lower):
        if len(content) < 100:
            return "correction", 0.7

    # Check for complaint
    if re.search(r"\b(useless|waste|stupid|hate|terrible|awful|failing|annoying|frustrating|pointless)\b", lower):
        return "complaint", 0.5

    # Check for simplify requests
    if re.search(r"\b(simpler|shorter|too long|brief|concise|just say|cut it down|less detail|too much)\b", lower):
        return "request_simplify", 0.6

    # Check for detail requests
    if re.search(r"\b(more detail|in depth|in-depth|deeper|elaborate|expand|explain more|go deeper|more context)\b", lower):
        return "request_detail", 0.6

    # Check for positive feedback
    if re.search(r"\b(love|perfect|great job|nice|excellent|awesome|well done|spot on|nailed it)\b", lower):
        if len(content) < 80:
            return "positive_feedback", 0.5

    # Check for system messages that slipped through
    for pattern in SYSTEM_PATTERNS:
        if pattern in content:
            return "system_generated", 0.0

    # If it's very long (>2000 chars), likely pasted content
    if len(content) > 2000:
        return "pasted_content", 0.2

    # If it's very short and all caps (emotional outburst)
    if len(content) < 30 and content.isupper() and not is_voice:
        return "boilerplate", 0.1

    # Default: natural user message
    confidence = 0.9
    if is_voice:
        confidence = 0.95

    return "natural", confidence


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
            # Regular text message — clean sender prefixes like [sender name]
            cleaned = raw
            cleaned = re.sub(r'^\[.+?\]\s*', '', cleaned)
            cleaned = re.sub(r'\s*\[.+?\]$', '', cleaned)
            cleaned = cleaned.strip()
        
        if len(cleaned) < MIN_MEANINGFUL_LENGTH:
            skipped += 1
            continue
        
        # Classify the message
        msg_type, confidence = classify_message(cleaned, is_voice)
        
        msg_data = {
            "id": msg_id,
            "session_id": session_id,
            "content": cleaned,
            "timestamp": timestamp,
            "date": datetime.fromtimestamp(timestamp).isoformat() if timestamp else None,
            "source": "voice" if is_voice else "text",
            "message_type": msg_type,
            "confidence": confidence,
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