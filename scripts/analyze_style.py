#!/usr/bin/env python3
"""
Imprint: Analyze cached user messages and generate/update the style profile.

Reads cached messages from the extraction step, sends them to an LLM with a
structured analysis prompt, and writes the results to style_profile.yaml.

The analysis is done by the LLM (the agent running this script) — the script
formats the messages and outputs the analysis prompt, then the agent processes
it and writes the profile. This is because the agent has direct LLM access
through its normal conversation flow.

In standalone mode (if run outside an agent context), the script can use
the Hermes API to do the analysis.

Usage:
    python3 analyze_style.py [--max-messages N] [--output PATH]

Options:
    --max-messages N   Maximum messages to include in analysis (default: 1000)
    --output PATH      Output path for style profile (default: ~/.hermes/data/imprint/style_profile.yaml)
"""

import json
import os
import argparse
from pathlib import Path
from datetime import datetime

# Paths
HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
CACHE_DIR = DATA_DIR / "message_cache"
DEFAULT_OUTPUT = DATA_DIR / "style_profile.yaml"

# Template path
TEMPLATE_PATH = Path(__file__).parent.parent / "templates" / "style_profile_template.yaml"


def load_cached_messages() -> tuple[list, list]:
    """Load cached text and voice messages."""
    text_path = CACHE_DIR / "text_messages.json"
    voice_path = CACHE_DIR / "voice_messages.json"
    
    text_messages = []
    voice_messages = []
    
    if text_path.exists():
        with open(text_path) as f:
            text_messages = json.load(f)
    
    if voice_path.exists():
        with open(voice_path) as f:
            voice_messages = json.load(f)
    
    return text_messages, voice_messages


def load_existing_profile() -> dict | None:
    """Load existing style profile if it exists."""
    if DEFAULT_OUTPUT.exists():
        try:
            import yaml
            with open(DEFAULT_OUTPUT) as f:
                return yaml.safe_load(f)
        except ImportError:
            # No yaml module — return None, we'll write manually
            return None
    return None


def prepare_analysis_input(text_messages: list, voice_messages: list, max_messages: int, char_budget: int = 80000) -> str:
    """
    Format messages into a text block for LLM analysis.
    
    We include a diverse sample — not just the most recent, but spread across
    the full history to capture style evolution. Total output is capped by
    char_budget to keep the prompt within LLM context limits.
    """
    # Truncate individual messages to 500 chars each (style signal, not full content)
    MAX_MSG_CHARS = 500
    
    def truncate(content: str) -> str:
        if len(content) > MAX_MSG_CHARS:
            return content[:MAX_MSG_CHARS] + " [...]"
        return content
    
    # Sample text messages across full history
    if len(text_messages) > max_messages:
        step = len(text_messages) // max_messages
        sampled = []
        for i in range(0, len(text_messages), step):
            sampled.extend(text_messages[i:i+1])
            if len(sampled) >= max_messages:
                break
        recent = text_messages[-50:]
        sampled.extend(recent)
        seen_ids = set()
        deduped = []
        for msg in sampled:
            if msg["id"] not in seen_ids:
                seen_ids.add(msg["id"])
                deduped.append(msg)
        text_messages = deduped[:max_messages]
    
    # Sample voice messages (cap at 50)
    if len(voice_messages) > 50:
        step = len(voice_messages) // 50
        voice_messages = voice_messages[::step][:50]
    
    # Build output with character budget
    lines = []
    lines.append("=" * 60)
    lines.append("TEXT MESSAGES")
    lines.append("=" * 60)
    current_chars = sum(len(l) for l in lines)
    
    for msg in text_messages:
        entry = f"\n--- [{msg.get('date', 'unknown')[:10]}] ---\n{truncate(msg['content'])}"
        if current_chars + len(entry) > char_budget * 0.7:  # Save 30% for voice
            break
        lines.append(entry)
        current_chars += len(entry)
    
    if voice_messages:
        lines.append("\n" + "=" * 60)
        lines.append("VOICE MESSAGE TRANSCRIPTS")
        lines.append("=" * 60)
        current_chars = sum(len(l) for l in lines)
        
        for msg in voice_messages:
            entry = f"\n--- [{msg.get('date', 'unknown')[:10]}] ---\n{truncate(msg['content'])}"
            if current_chars + len(entry) > char_budget:
                break
            lines.append(entry)
            current_chars += len(entry)
    
    return "\n".join(lines)


def build_analysis_prompt(analysis_input: str, existing_profile: dict | None) -> str:
    """Build the full LLM analysis prompt."""
    
    profile_context = ""
    if existing_profile:
        profile_context = f"""
You are UPDATING an existing style profile. Here is the current profile:
{json.dumps(existing_profile, indent=2)}

Refine and update it based on the new messages below. Keep what's still accurate,
update what's changed, and add new patterns you discover. The profile should get
richer and more precise over time.
"""
    
    prompt = f"""{profile_context}
You are a communication style analyst. Below are real messages from a person.
Analyze their communication style and generate a YAML style profile.

The messages include both text messages and voice message transcripts.
Voice transcripts capture how this person SPEAKS (more conversational, longer,
with filler words). Text messages capture how they WRITE (more condensed,
possibly different vocabulary).

Here are the messages:

{analysis_input}

Based on these messages, generate a style profile in YAML format with these sections:

vocabulary:
  favorite_words: [list of 10-20 words they use frequently]
  signature_phrases: [phrases or expressions they use repeatedly, 3-10 items]
  words_never_used: [words that are common in AI/formal writing but this person NEVER uses — at least 10]
  descriptive_style: [one sentence describing how they describe things]

sentence_structure:
  average_length: [short/medium/long — with word count estimate]
  fragments: [do they use sentence fragments? how often? for what purpose?]
  run_ons: [do they use run-on sentences? how?]
  questions: [do they ask questions? rhetorical? direct? how often?]

swearing:
  frequency: [none/rare/moderate/high/very high]
  common: [list of swear words they actually use]
  context: [when and why they swear — emphasis, frustration, casual, etc.]
  placement: [where in sentences — beginning, middle, end, standalone]

tone:
  default: [their default emotional tone — casual, serious, energetic, laid-back, etc.]
  humor: [their humor style — dry, sarcastic, self-deprecating, enthusiastic, none]
  formality: [their formality level — very low/low/medium/high/very high]
  warmth: [their warmth level — cold/neutral/warm/very warm]

voice_patterns:
  filler_words: [filler words from voice transcripts — like, you know, basically, etc.]
  sentence_starts: [common ways they start sentences/thoughts]
  rhythm: [their speech rhythm — fast-paced, measured, stream-of-consciousness, etc.]
  pauses: [how they handle pauses — brief, long, thinking out loud]
  length: [voice message length compared to text — longer, shorter, similar]

punctuation:
  style: [minimal/moderate/heavy]
  exclamation: [rare/occasional/frequent]
  ellipsis: [do they use ... ? how?]
  caps: [do they use caps for emphasis? how often?]

message_structure:
  starts: [how they typically start messages]
  ends: [how they typically end messages — sign-offs, abrupt, trailing off]
  transitions: [how they move between ideas/topics]
  length: [typical message length — one-liners, short, medium, long, varies]

communication_habits:
  directness: [how direct are they? very direct/beats around bush/somewhere in between]
  detail_level: [do they give lots of detail or keep it brief?]
  opinion_giving: [do they state opinions freely? hedge? ask before opining?]
  question_asking: [do they ask lots of questions? rhetorical or genuine?]

Be SPECIFIC. Use actual examples from their messages to justify your analysis.
If they never swear, say frequency: none. If they use lots of "yeah" and "basically",
list those. The profile should be so detailed that someone could read it and
accurately impersonate this person in writing.

Output ONLY the YAML, no other commentary. Start with the YAML and end with it.
"""
    return prompt


def write_profile_yaml(profile_data: str, output_path: Path):
    """Write the profile YAML, creating directories if needed."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        f.write(profile_data)
    print(f"Profile written to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Analyze messages and generate Imprint style profile")
    parser.add_argument("--max-messages", type=int, default=300, help="Max messages to include in analysis")
    parser.add_argument("--char-budget", type=int, default=80000, help="Max characters for analysis input")
    parser.add_argument("--output", type=str, default=str(DEFAULT_OUTPUT), help="Output path for profile")
    args = parser.parse_args()
    
    text_messages, voice_messages = load_cached_messages()
    
    if not text_messages and not voice_messages:
        print("No cached messages found. Run extract_style.py first.")
        return
    
    print(f"Loaded {len(text_messages):,} text messages and {len(voice_messages):,} voice transcripts")
    
    # Load existing profile if present
    existing_profile = load_existing_profile()
    if existing_profile:
        print("Existing profile found — will update")
    
    # Prepare analysis input
    analysis_input = prepare_analysis_input(text_messages, voice_messages, args.max_messages, args.char_budget)
    
    # Build the analysis prompt
    prompt = build_analysis_prompt(analysis_input, existing_profile)
    
    # Save the prompt for the agent to process
    prompt_path = CACHE_DIR / "analysis_prompt.txt"
    with open(prompt_path, "w") as f:
        f.write(prompt)
    
    print(f"\nAnalysis prompt saved to: {prompt_path}")
    print(f"Prompt length: {len(prompt):,} characters")
    print(f"\nThe agent should now process this prompt and write the profile to: {args.output}")
    print(f"\nTo run analysis, the agent reads {prompt_path} and writes the result to {args.output}")
    
    # Also print a summary of message stats
    total_content = " ".join(m["content"] for m in text_messages[:100])
    avg_len = len(total_content) / max(len(text_messages[:100]), 1)
    print(f"\nMessage stats:")
    print(f"  Average message length (first 100): {avg_len:.0f} chars")
    print(f"  Date range: {text_messages[0].get('date', '?')} to {text_messages[-1].get('date', '?')}")


if __name__ == "__main__":
    main()