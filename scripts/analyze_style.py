#!/usr/bin/env python3
"""
Imprint: Analyze messages and generate/update the v0.3 style profile.

Reads cached messages + computed statistics, generates an LLM analysis prompt
that asks the model to interpret the evidence (not invent it), and outputs
a v0.3 profile schema compatible with compile_runtime_profile.py.

The script generates the prompt file. The active agent processes it and writes
the profile. This is an agent-assisted step, not a fully automated one.

Usage:
    python3 analyze_style.py [--max-messages N] [--char-budget N] [--output PATH]
"""

import json
import os
import argparse
from pathlib import Path
from datetime import datetime

HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
CACHE_DIR = DATA_DIR / "message_cache"
DEFAULT_OUTPUT = DATA_DIR / "style_profile.yaml"


def load_cached_messages() -> tuple[list, list]:
    """Load cached text and voice messages."""
    text_messages = []
    voice_messages = []
    
    text_path = CACHE_DIR / "text_messages.json"
    voice_path = CACHE_DIR / "voice_messages.json"
    
    if text_path.exists():
        with open(text_path) as f:
            text_messages = json.load(f)
    
    if voice_path.exists():
        with open(voice_path) as f:
            voice_messages = json.load(f)
    
    return text_messages, voice_messages


def load_computed_stats() -> dict | None:
    """Load deterministic statistics from compute_stats.py."""
    stats_path = CACHE_DIR / "computed_stats.json"
    if stats_path.exists():
        with open(stats_path) as f:
            return json.load(f)
    return None


def load_existing_profile() -> dict | None:
    """Load existing style profile if it exists."""
    if DEFAULT_OUTPUT.exists():
        try:
            import yaml
            with open(DEFAULT_OUTPUT) as f:
                return yaml.safe_load(f)
        except ImportError:
            return None
    return None


def filter_natural_messages(messages: list) -> list:
    """Filter to only high-confidence natural messages for style analysis."""
    return [m for m in messages if m.get("message_type", "natural") == "natural" 
            and m.get("confidence", 0.5) >= 0.5]


def prepare_analysis_input(text_messages: list, voice_messages: list,
                           max_messages: int, char_budget: int = 80000) -> str:
    """Format messages into a text block for LLM analysis, capped by char_budget."""
    MAX_MSG_CHARS = 500
    
    def truncate(content: str) -> str:
        if len(content) > MAX_MSG_CHARS:
            return content[:MAX_MSG_CHARS] + " [...]"
        return content
    
    # Filter to natural messages only
    text_natural = filter_natural_messages(text_messages)
    voice_natural = filter_natural_messages(voice_messages)
    
    # Sample text messages across full history
    if len(text_natural) > max_messages:
        step = len(text_natural) // max_messages
        sampled = []
        for i in range(0, len(text_natural), step):
            sampled.extend(text_natural[i:i+1])
            if len(sampled) >= max_messages:
                break
        recent = text_natural[-50:]
        sampled.extend(recent)
        seen_ids = set()
        deduped = []
        for msg in sampled:
            if msg["id"] not in seen_ids:
                seen_ids.add(msg["id"])
                deduped.append(msg)
        text_natural = deduped[:max_messages]
    
    # Sample voice messages (cap at 50)
    if len(voice_natural) > 50:
        step = len(voice_natural) // 50
        voice_natural = voice_natural[::step][:50]
    
    # Build output with character budget
    lines = []
    lines.append("=" * 60)
    lines.append("TEXT MESSAGES (natural, high-confidence)")
    lines.append("=" * 60)
    current_chars = sum(len(l) for l in lines)
    
    for msg in text_natural:
        entry = f"\n--- [{msg.get('date', 'unknown')[:10]}] ---\n{truncate(msg['content'])}"
        if current_chars + len(entry) > char_budget * 0.7:
            break
        lines.append(entry)
        current_chars += len(entry)
    
    if voice_natural:
        lines.append("\n" + "=" * 60)
        lines.append("VOICE MESSAGE TRANSCRIPTS (natural)")
        lines.append("=" * 60)
        current_chars = sum(len(l) for l in lines)
        
        for msg in voice_natural:
            entry = f"\n--- [{msg.get('date', 'unknown')[:10]}] ---\n{truncate(msg['content'])}"
            if current_chars + len(entry) > char_budget:
                break
            lines.append(entry)
            current_chars += len(entry)
    
    return "\n".join(lines)


def build_analysis_prompt(analysis_input: str, computed_stats: dict | None,
                          existing_profile: dict | None,
                          char_budget: int = 80000) -> str:
    """Build the v0.3 LLM analysis prompt, enforcing total budget."""
    
    # Budget allocation:
    # - Fixed instructions: ~2000 chars
    # - Statistics: ~5000 chars (compact if needed)
    # - Existing profile: ~3000 chars (compact if needed)
    # - Message samples: remaining budget
    FIXED_INSTRUCTIONS = 2000
    STATS_BUDGET = min(8000, char_budget * 0.1)
    PROFILE_BUDGET = min(4000, char_budget * 0.05)
    SAMPLES_BUDGET = char_budget - FIXED_INSTRUCTIONS - STATS_BUDGET - PROFILE_BUDGET
    
    # Compact statistics if needed
    stats_section = ""
    if computed_stats:
        stats_json = json.dumps(computed_stats, indent=2)
        if len(stats_json) > STATS_BUDGET:
            # Compact: keep only key metrics
            ts = computed_stats.get("text_stats", {})
            vs = computed_stats.get("voice_stats", {})
            ps = computed_stats.get("preference_signals", {})
            compact = {
                "text": {
                    "count": ts.get("message_count", 0),
                    "avg_chars": ts.get("avg_length_chars", 0),
                    "avg_sentence_len": ts.get("avg_sentence_length", 0),
                    "question_freq": ts.get("question_frequency", 0),
                    "profanity_per_1k": ts.get("profanity_per_1000", 0),
                    "top_words": ts.get("top_words", [])[:10],
                    "openings": ts.get("common_openings", [])[:5],
                    "endings": ts.get("common_endings", [])[:5],
                },
                "voice": {
                    "count": vs.get("message_count", 0),
                    "avg_chars": vs.get("avg_length_chars", 0),
                    "fillers": vs.get("filler_word_frequency", {}),
                },
                "signals": {k: v for k, v in ps.items() if k != "details"},
            }
            stats_json = json.dumps(compact, indent=2)
        stats_section = f"\nDETERMINISTIC STATISTICS (computed by code, not by you):\n{stats_json}\n"
    
    # Compact existing profile if needed
    profile_context = ""
    if existing_profile:
        if isinstance(existing_profile, dict):
            profile_json = json.dumps(existing_profile, indent=2)
            if len(profile_json) > PROFILE_BUDGET:
                # Compact: keep only meta, maturity, and confidence scores
                compact = {
                    "version": existing_profile.get("meta", {}).get("profile_version", "?"),
                    "maturity": existing_profile.get("maturity", "?"),
                    "style_confidence": {k: v.get("confidence", 0) for k, v in existing_profile.get("communication_style", {}).items() if isinstance(v, dict)},
                    "pref_confidence": {k: v.get("confidence", 0) for k, v in existing_profile.get("communication_preferences", {}).items() if isinstance(v, dict)},
                }
                profile_json = json.dumps(compact, indent=2)
            profile_context = f"\nEXISTING PROFILE (update, don't rewrite):\n{profile_json}\n"
    
    # Truncate samples to fit remaining budget
    if len(analysis_input) > SAMPLES_BUDGET:
        analysis_input = analysis_input[:int(SAMPLES_BUDGET)] + "\n[... truncated to fit budget ...]"
    
    prompt = f"""{profile_context}{stats_section}
You are a communication style analyst. Below are real messages from a person,
plus deterministic statistics computed from their full message history.

Analyze their communication and generate a YAML profile using the v0.3 schema.
The profile has TWO main sections that must be kept separate:

A. COMMUNICATION STYLE — how the user communicates (their natural patterns):
   vocabulary, sentence structure, directness, formality, profanity, humor,
   warmth, punctuation, voice patterns, message structure

B. COMMUNICATION PREFERENCES — how the user prefers information communicated TO them:
   preferred response length, explanation depth, jargon tolerance, simplicity vs detail,
   bluntness tolerance, context preference, instruction style, follow-up questions,
   decision-making style, agent profanity tolerance

For EVERY trait, assign a confidence score (0.0-1.0) based on how much evidence supports it.
Only assign confidence >= 0.6 if the pattern appears across multiple sessions and messages.
Low-confidence traits (below 0.6) should be noted but NOT promoted to runtime.

Set profile maturity:
- "observing" if < 100 messages
- "early" if 100-499 messages
- "developing" if 500-1999 messages
- "stable" if 2000+ messages

MESSAGES:
{analysis_input}

Generate the profile in YAML format with these top-level sections:
- meta (profile_version: "0.3.0", schema_version: "0.3.0", timestamps, hashes)
- evidence (messages_analyzed, text/voice counts, sessions, date range)
- maturity
- statistics (reference the computed stats)
- communication_style (with confidence per trait)
- communication_preferences (with confidence per trait)
- positive_signals (examples of responses the user liked)
- negative_signals (examples of responses the user corrected/rejected)
- runtime_safe (which traits are safe for normal mode vs write-as-user mode)
- examples (typical messages)
- history (version tracking)

Use "avoid_words" instead of "words_never_used" — a limited sample cannot prove
a word is never used, only that it's unlikely.

Output ONLY the YAML. No commentary."""
    
    return prompt


def main():
    parser = argparse.ArgumentParser(description="Analyze messages and generate v0.3 style profile")
    parser.add_argument("--max-messages", type=int, default=300, help="Max messages to include")
    parser.add_argument("--char-budget", type=int, default=80000, help="Max chars for analysis input")
    parser.add_argument("--output", type=str, default=str(DEFAULT_OUTPUT), help="Output path")
    args = parser.parse_args()
    
    text_messages, voice_messages = load_cached_messages()
    
    if not text_messages and not voice_messages:
        print("No cached messages found. Run extract_style.py first.")
        return
    
    # Filter to natural messages for counting
    text_natural = filter_natural_messages(text_messages)
    voice_natural = filter_natural_messages(voice_messages)
    
    print(f"Loaded {len(text_messages):,} text ({len(text_natural):,} natural) + "
          f"{len(voice_messages):,} voice ({len(voice_natural):,} natural)")
    
    # Load computed stats
    stats = load_computed_stats()
    if stats:
        print("Computed statistics found — will include in analysis")
    else:
        print("Warning: No computed stats. Run compute_stats.py first for best results.")
    
    # Load existing profile
    existing = load_existing_profile()
    if existing:
        print("Existing profile found — will update")
    
    # Prepare analysis input
    analysis_input = prepare_analysis_input(text_messages, voice_messages,
                                             args.max_messages, args.char_budget)
    
    # Build prompt with total budget enforcement
    prompt = build_analysis_prompt(analysis_input, stats, existing, args.char_budget)
    
    # Save prompt
    prompt_path = CACHE_DIR / "analysis_prompt.txt"
    with open(prompt_path, "w") as f:
        f.write(prompt)
    
    print(f"\nAnalysis prompt saved to: {prompt_path}")
    print(f"Prompt length: {len(prompt):,} characters")
    print(f"\nThis is an AGENT-ASSISTED step:")
    print(f"1. The agent reads {prompt_path}")
    print(f"2. The agent processes it and writes the profile to {args.output}")
    print(f"3. Then run compile_runtime_profile.py to generate runtime instructions")
    
    # Stats summary
    if text_natural:
        sample = text_natural[:100]
        avg_len = sum(len(m["content"]) for m in sample) / max(len(sample), 1)
        print(f"\nNatural message stats:")
        print(f"  Text: {len(text_natural):,} messages")
        print(f"  Voice: {len(voice_natural):,} transcripts")
        if text_natural:
            print(f"  Date range: {text_natural[0].get('date', '?')} to {text_natural[-1].get('date', '?')}")


if __name__ == "__main__":
    main()