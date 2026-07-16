#!/usr/bin/env python3
"""
Imprint: Compute deterministic statistics from cached messages.

Reads cached messages (from extract_style.py) and computes measurable
communication statistics WITHOUT an LLM. The output feeds into analyze_style.py
so the LLM interprets evidence rather than inventing it from raw text.

Output: ~/.hermes/data/imprint/message_cache/computed_stats.json

Usage:
    python3 compute_stats.py [--cache-dir PATH]
"""

import json
import re
import argparse
from pathlib import Path
from collections import Counter
from datetime import datetime

HERMES_HOME = Path.home() / ".hermes"
CACHE_DIR = HERMES_HOME / "data" / "imprint" / "message_cache"

# Common profanity words (extensible)
PROFANITY_WORDS = {
    "shit", "fuck", "fucking", "fucked", "fuckin", "damn", "crap", "bullshit",
    "ass", "asshole", "bitch", "bastard", "piss", "dick", "wanker", "bollocks",
}

# Common filler words in spoken English
FILLER_WORDS = {
    "like", "you know", "basically", "i mean", "so", "right", "just",
    "you see", "sort of", "kind of", "actually", "literally",
}

# Formal words that indicate higher formality
FORMAL_INDICATORS = {
    "therefore", "however", "consequently", "furthermore", "moreover",
    "nevertheless", "accordingly", "thus", "hence", "indeed", "utilize",
    "commence", "ascertain", "additionally",
}

# Request/feedback patterns — require context, not just a word match
# Each pattern requires a phrase that indicates the user is talking ABOUT the agent's response,
# not just using the word in general conversation
CORRECTION_PATTERNS = re.compile(
    r"\b(no that'?s not|that'?s wrong|not what i asked|try again|redo this|"
    r"you'?re failing|stop doing|that didn'?t work|you missed|"
    r"don'?t do that|that'?s incorrect|fix this|restart that)\b",
    re.IGNORECASE,
)
SIMPLIFY_PATTERNS = re.compile(
    r"\b(too long|make it shorter|too much detail|simpler|just say|cut it down|"
    r"less detail|too verbose|brief version|tl;?dr|concise|"
    r"just give me the answer|stop explaining)\b",
    re.IGNORECASE,
)
DETAIL_PATTERNS = re.compile(
    r"\b(more detail|in depth|in-depth|go deeper|elaborate on|expand on|"
    r"explain more|more context|break it down further)\b",
    re.IGNORECASE,
)
POSITIVE_PATTERNS = re.compile(
    r"\b(love what you|perfect that'?s|great work|excellent|awesome job|"
    r"well done|spot on|nailed it|that'?s exactly what i wanted|"
    r"really good response|more like me|sounds like me)\b",
    re.IGNORECASE,
)
COMPLAINT_PATTERNS = re.compile(
    r"\b(useless response|waste of time|this is stupid|hate this response|"
    r"terrible response|awful output|completely broken|"
    r"this doesn'?t sound like me|too technical|too formal|"
    r"a lot of ai slop|too much ai slop)\b",
    re.IGNORECASE,
)


def tokenize(text: str) -> list[str]:
    """Simple word tokenization using regex."""
    return re.findall(r"\b[a-z']+\b", text.lower())


def split_sentences(text: str) -> list[str]:
    """Split text into sentences using regex."""
    # Split on . ! ? but keep the sentence content
    sentences = re.split(r"[.!?]+", text)
    return [s.strip() for s in sentences if s.strip()]


def compute_text_stats(messages: list[dict]) -> dict:
    """Compute statistics for text messages."""
    if not messages:
        return {"message_count": 0}
    
    contents = [m["content"] for m in messages]
    all_text = " ".join(contents)
    
    # Length stats
    msg_lengths = [len(c) for c in contents]
    msg_lengths_sorted = sorted(msg_lengths)
    median_idx = len(msg_lengths_sorted) // 2
    
    # Word counts
    word_counts = [len(tokenize(c)) for c in contents]
    
    # Sentence analysis
    all_sentences = []
    for c in contents:
        all_sentences.extend(split_sentences(c))
    sentence_lengths = [len(tokenize(s)) for s in all_sentences if tokenize(s)]
    
    # Question frequency
    questions = sum(1 for c in contents if "?" in c)
    question_freq = (questions / len(contents) * 100) if contents else 0
    
    # Word frequencies
    all_words = tokenize(all_text)
    word_freq = Counter(all_words)
    
    # Bigrams
    bigrams = Counter()
    for words in [tokenize(c) for c in contents]:
        for i in range(len(words) - 1):
            bigrams[(words[i], words[i+1])] += 1
    
    # Trigrams
    trigrams = Counter()
    for words in [tokenize(c) for c in contents]:
        for i in range(len(words) - 2):
            trigrams[(words[i], words[i+1], words[i+2])] += 1
    
    # Openings and endings (first/last 3 words)
    openings = Counter()
    endings = Counter()
    for c in contents:
        words = tokenize(c)
        if len(words) >= 3:
            openings[" ".join(words[:3])] += 1
            endings[" ".join(words[-3:])] += 1
        elif len(words) > 0:
            openings[" ".join(words)] += 1
            endings[" ".join(words)] += 1
    
    # Profanity
    profanity_count = sum(1 for w in all_words if w in PROFANITY_WORDS)
    total_words = len(all_words)
    profanity_per_1000 = (profanity_count / total_words * 1000) if total_words > 0 else 0
    
    profanity_words = [w for w in all_words if w in PROFANITY_WORDS]
    profanity_freq = Counter(profanity_words)
    
    # Punctuation rates
    exclamation_count = sum(c.count("!") for c in contents)
    exclamation_rate = (exclamation_count / len(contents) * 100) if contents else 0
    
    ellipsis_count = sum(c.count("...") for c in contents)
    ellipsis_rate = (ellipsis_count / len(contents) * 100) if contents else 0
    
    dash_count = sum(c.count("—") + c.count("--") for c in contents)
    dash_rate = (dash_count / len(contents) * 100) if contents else 0
    
    # Capitalization (messages with all-caps words of 3+ chars)
    caps_msgs = sum(
        1 for c in contents
        if re.search(r"\b[A-Z]{3,}\b", c) and not c.isupper()
    )
    caps_rate = (caps_msgs / len(contents) * 100) if contents else 0
    
    # Formal word usage
    formal_count = sum(1 for w in all_words if w in FORMAL_INDICATORS)
    formal_rate = (formal_count / total_words * 1000) if total_words > 0 else 0
    
    return {
        "message_count": len(contents),
        "avg_length_chars": round(sum(msg_lengths) / len(msg_lengths)) if msg_lengths else 0,
        "median_length_chars": msg_lengths_sorted[median_idx] if msg_lengths_sorted else 0,
        "avg_words": round(sum(word_counts) / len(word_counts)) if word_counts else 0,
        "avg_sentence_length": round(sum(sentence_lengths) / len(sentence_lengths), 1) if sentence_lengths else 0,
        "sentence_length_distribution": _sentence_dist(sentence_lengths),
        "question_frequency": round(question_freq, 1),
        "profanity_per_1000": round(profanity_per_1000, 2),
        "profanity_words": dict(profanity_freq.most_common(10)),
        "exclamation_rate": round(exclamation_rate, 1),
        "ellipsis_rate": round(ellipsis_rate, 1),
        "dash_rate": round(dash_rate, 1),
        "caps_rate": round(caps_rate, 1),
        "formal_word_rate": round(formal_rate, 2),
        "top_words": [w for w, _ in word_freq.most_common(20) if len(w) > 2],
        "top_bigrams": [" ".join(bg) for bg, _ in bigrams.most_common(10)],
        "top_trigrams": [" ".join(tg) for tg, _ in trigrams.most_common(10)],
        "common_openings": [o for o, _ in openings.most_common(10)],
        "common_endings": [e for e, _ in endings.most_common(10)],
    }


def _sentence_dist(lengths: list[int]) -> list[int]:
    """Create a histogram of sentence lengths."""
    buckets = [0] * 6  # 1-5, 6-10, 11-15, 16-20, 21-30, 31+
    for l in lengths:
        if l <= 5: buckets[0] += 1
        elif l <= 10: buckets[1] += 1
        elif l <= 15: buckets[2] += 1
        elif l <= 20: buckets[3] += 1
        elif l <= 30: buckets[4] += 1
        else: buckets[5] += 1
    return buckets


def compute_voice_stats(messages: list[dict]) -> dict:
    """Compute statistics for voice transcripts, including filler words."""
    stats = compute_text_stats(messages)
    
    if not messages:
        return stats
    
    all_text = " ".join(m["content"] for m in messages)
    all_words = tokenize(all_text)
    total_words = len(all_words)
    
    # Filler word frequency
    filler_freq = {}
    for filler in FILLER_WORDS:
        count = all_text.lower().count(filler)
        if count > 0:
            filler_freq[filler] = round(count / total_words * 1000, 2) if total_words > 0 else 0
    
    stats["filler_word_frequency"] = filler_freq
    return stats


def compute_preference_signals(messages: list[dict]) -> dict:
    """
    Count preference signals from eligible messages.
    Stores detailed evidence: message IDs, session IDs, excerpts, confidence.
    """
    signals = {
        "corrections": {"count": 0, "message_ids": [], "sessions": set(), "excerpts": [], "confidence": 0.0},
        "complaints": {"count": 0, "message_ids": [], "sessions": set(), "excerpts": [], "confidence": 0.0},
        "simplify_requests": {"count": 0, "message_ids": [], "sessions": set(), "excerpts": [], "confidence": 0.0},
        "detail_requests": {"count": 0, "message_ids": [], "sessions": set(), "excerpts": [], "confidence": 0.0},
        "positive_feedback": {"count": 0, "message_ids": [], "sessions": set(), "excerpts": [], "confidence": 0.0},
    }
    
    pattern_map = [
        ("corrections", CORRECTION_PATTERNS),
        ("complaints", COMPLAINT_PATTERNS),
        ("simplify_requests", SIMPLIFY_PATTERNS),
        ("detail_requests", DETAIL_PATTERNS),
        ("positive_feedback", POSITIVE_PATTERNS),
    ]
    
    for m in messages:
        content = m["content"]
        msg_id = m.get("id", 0)
        session_id = m.get("session_id", "")
        msg_confidence = m.get("confidence", 0.5)
        
        for signal_name, pattern in pattern_map:
            if pattern.search(content):
                sig = signals[signal_name]
                sig["count"] += 1
                sig["message_ids"].append(msg_id)
                sig["sessions"].add(session_id)
                sig["excerpts"].append(content[:100])
                # Confidence: higher if message is natural and appears across sessions
                sig["confidence"] = min(1.0, msg_confidence * 0.7 + 0.3)
    
    # Convert session sets to sorted lists and compute aggregate confidence
    for sig in signals.values():
        sig["sessions"] = sorted(list(sig["sessions"]))
        sig["session_count"] = len(sig["sessions"])
        # Lower confidence if all signals from one session
        if sig["count"] > 0 and sig["session_count"] == 1:
            sig["confidence"] *= 0.6
    
    # Also return a flat summary for backward compat
    summary = {name: sig["count"] for name, sig in signals.items()}
    summary["details"] = {name: {k: v for k, v in sig.items() if k != "sessions"} for name, sig in signals.items()}
    
    return summary


def compute_comparison(text_stats: dict, voice_stats: dict) -> dict:
    """Compute text vs voice differences."""
    text_avg = text_stats.get("avg_length_chars", 0)
    voice_avg = voice_stats.get("avg_length_chars", 0)
    
    return {
        "text_vs_voice_length_ratio": round(voice_avg / text_avg, 2) if text_avg > 0 else 0,
        "formality_proxy_diff": round(
            text_stats.get("formal_word_rate", 0) - voice_stats.get("formal_word_rate", 0), 2
        ),
        "filler_rate_diff": 0,  # Computed if both have filler data
    }


def get_sessions_covered(messages: list[dict]) -> int:
    """Count distinct sessions in messages."""
    return len(set(m.get("session_id", "") for m in messages if m.get("session_id")))


def get_date_range(messages: list[dict]) -> dict:
    """Get earliest and latest message dates."""
    dates = [m.get("date", "") for m in messages if m.get("date")]
    if not dates:
        return {"start": "", "end": ""}
    return {"start": min(dates), "end": max(dates)}


def main():
    parser = argparse.ArgumentParser(description="Compute deterministic statistics from cached messages")
    parser.add_argument("--cache-dir", type=str, default=str(CACHE_DIR), help="Cache directory")
    args = parser.parse_args()
    
    cache = Path(args.cache_dir)
    
    # Load messages
    text_messages = []
    voice_messages = []
    
    text_path = cache / "text_messages.json"
    voice_path = cache / "voice_messages.json"
    
    if text_path.exists():
        with open(text_path) as f:
            text_messages = json.load(f)
    
    if voice_path.exists():
        with open(voice_path) as f:
            voice_messages = json.load(f)
    
    if not text_messages and not voice_messages:
        print("No cached messages found. Run extract_style.py first.")
        return
    
    print(f"Computing statistics from {len(text_messages):,} text + {len(voice_messages):,} voice messages")
    
    # Filter to natural messages only (exclude code_heavy, pasted_content, system, etc.)
    natural_text = [m for m in text_messages if m.get("message_type", "natural") == "natural"
                    and m.get("confidence", 0.5) >= 0.5]
    natural_voice = [m for m in voice_messages if m.get("message_type", "natural") == "natural"
                     and m.get("confidence", 0.5) >= 0.5]
    
    excluded_text = len(text_messages) - len(natural_text)
    excluded_voice = len(voice_messages) - len(natural_voice)
    if excluded_text or excluded_voice:
        print(f"  Filtered out {excluded_text} text + {excluded_voice} voice non-natural messages")
    print(f"  Computing from {len(natural_text):,} natural text + {len(natural_voice):,} natural voice")
    
    # Compute stats from natural messages only
    text_stats = compute_text_stats(natural_text)
    voice_stats = compute_voice_stats(natural_voice)
    comparison = compute_comparison(text_stats, voice_stats)
    
    # Preference signals (from appropriate human-authored messages only)
    # Include natural, correction, complaint, request_simplify, request_detail, positive_feedback
    # Exclude code_heavy, pasted_content, system_generated, command, boilerplate
    SIGNAL_TYPES = {"natural", "correction", "complaint", "request_simplify", "request_detail", "positive_feedback"}
    signal_eligible = [m for m in text_messages + voice_messages
                       if m.get("message_type", "natural") in SIGNAL_TYPES
                       and m.get("confidence", 0.5) >= 0.3]
    pref_signals = compute_preference_signals(signal_eligible)
    
    all_messages = text_messages + voice_messages
    
    # Meta
    all_for_meta = all_messages
    date_range = get_date_range(all_for_meta)
    sessions = get_sessions_covered(all_for_meta)
    
    result = {
        "text_stats": text_stats,
        "voice_stats": voice_stats,
        "comparison": comparison,
        "preference_signals": pref_signals,
        "meta": {
            "total_messages": len(all_messages),
            "text_count": len(text_messages),
            "voice_count": len(voice_messages),
            "sessions_covered": sessions,
            "date_range": date_range,
            "computed_at": datetime.now().isoformat(),
        },
    }
    
    output_path = cache / "computed_stats.json"
    with open(output_path, "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    print(f"\nStatistics written to: {output_path}")
    print(f"\nSummary:")
    print(f"  Text: {text_stats['message_count']} msgs, avg {text_stats['avg_length_chars']} chars")
    print(f"  Voice: {voice_stats['message_count']} msgs, avg {voice_stats['avg_length_chars']} chars")
    print(f"  Question freq: {text_stats['question_frequency']}%")
    print(f"  Profanity per 1K: {text_stats['profanity_per_1000']}")
    print(f"  Corrections: {pref_signals['corrections']}")
    print(f"  Simplify requests: {pref_signals['simplify_requests']}")
    print(f"  Positive feedback: {pref_signals['positive_feedback']}")


if __name__ == "__main__":
    main()