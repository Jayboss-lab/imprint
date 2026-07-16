#!/usr/bin/env python3
"""
Imprint: Compile the analytical profile into concise runtime instructions.

Reads the full style_profile.yaml and produces a short, practical runtime
instruction block that gets injected into the agent's source-of-truth file
between IMPRINT markers. Only stable, high-confidence traits are included.

The compiler produces two modes:
- Normal assistant mode: comprehension preferences + soft style adaptation
- Write-as-user mode: stronger voice imitation for drafting messages

Usage:
    python3 compile_runtime_profile.py [--config PATH] [--profile PATH] [--dry-run]

Options:
    --config PATH     Path to config.yaml (default: ~/.hermes/data/imprint/config.yaml)
    --profile PATH    Path to style_profile.yaml (default: ~/.hermes/data/imprint/style_profile.yaml)
    --dry-run         Print the compiled block without writing to source-of-truth
"""

import hashlib
import argparse
import re
import json
from pathlib import Path
from datetime import datetime, timezone

# Paths
HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
DEFAULT_PROFILE = DATA_DIR / "style_profile.yaml"
DEFAULT_CONFIG = DATA_DIR / "config.yaml"
DEFAULT_RUNTIME = DATA_DIR / "runtime_profile.txt"

# Markers for source-of-truth injection
START_MARKER = "<!-- IMPRINT:RUNTIME:START -->"
END_MARKER = "<!-- IMPRINT:RUNTIME:END -->"

# Confidence threshold for runtime promotion
DEFAULT_CONFIDENCE_THRESHOLD = 0.6


def load_profile(profile_path: Path) -> dict:
    """Load the style profile YAML."""
    try:
        import yaml
    except ImportError:
        # Manual YAML loading fallback — read the file and parse what we can
        with open(profile_path) as f:
            content = f.read()
        # For our purposes, we need the structure. Try a simple approach.
        # If yaml isn't available, we can't reliably parse it — bail.
        raise ImportError("PyYAML is required. Install with: pip install pyyaml")
    
    with open(profile_path) as f:
        return yaml.safe_load(f)


def load_config(config_path: Path) -> dict:
    """Load config, return defaults if not found."""
    defaults = {
        "source_of_truth_path": "",
        "runtime_confidence_threshold": DEFAULT_CONFIDENCE_THRESHOLD,
        "max_runtime_block_size": 2000,
    }
    if not config_path.exists():
        return defaults
    try:
        import yaml
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        if cfg:
            defaults.update(cfg)
    except ImportError:
        pass
    return defaults


def compute_hash(content: str) -> str:
    """Compute a short hash of content for version tracking."""
    return hashlib.sha256(content.encode()).hexdigest()[:12]


def get_confident_traits(profile: dict, threshold: float) -> dict:
    """Extract only traits above the confidence threshold."""
    cs = profile.get("communication_style", {})
    cp = profile.get("communication_preferences", {})
    
    traits = {"style": {}, "preferences": {}}
    
    # Style traits with confidence
    for key in ["vocabulary", "sentence_structure", "directness", "formality",
                "profanity", "humor", "warmth", "punctuation", "voice_patterns",
                "message_structure"]:
        section = cs.get(key, {})
        conf = section.get("confidence", 0.0)
        if conf >= threshold:
            traits["style"][key] = section
    
    # Preference traits with confidence
    for key in ["response_length", "explanation_depth", "jargon_tolerance",
                "simplicity_vs_detail", "bluntness_tolerance", "context_preference",
                "instruction_style", "follow_up_questions", "decision_making",
                "agent_profanity"]:
        section = cp.get(key, {})
        conf = section.get("confidence", 0.0)
        if conf >= threshold:
            traits["preferences"][key] = section
    
    return traits


def compile_normal_mode(traits: dict, profile: dict) -> str:
    """
    Compile the normal assistant mode instructions.
    
    This is NOT "pretend to be the user." It's "communicate with the user
    in the way they naturally understand and prefer."
    """
    lines = []
    style = traits.get("style", {})
    prefs = traits.get("preferences", {})
    
    # Preference-driven instructions (highest priority)
    pref_lines = []
    
    rl = prefs.get("response_length", {})
    if rl:
        pref_lines.append(f"- Preferred response length: {rl.get('preferred', 'varies')}")
    
    ed = prefs.get("explanation_depth", {})
    if ed:
        pref_lines.append(f"- Explanation depth: {ed.get('preferred', 'moderate')}")
    
    jt = prefs.get("jargon_tolerance", {})
    if jt:
        level = jt.get("level", "medium")
        explain = jt.get("explain_terms", "sometimes")
        pref_lines.append(f"- Jargon tolerance: {level}. Explain technical terms: {explain}")
    
    svd = prefs.get("simplicity_vs_detail", {})
    if svd:
        pref_lines.append(f"- Simplicity vs detail: {svd.get('preference', 'depends on context')}")
    
    bt = prefs.get("bluntness_tolerance", {})
    if bt:
        pref_lines.append(f"- Bluntness tolerance: {bt.get('level', 'medium')}")
    
    cp = prefs.get("context_preference", {})
    if cp:
        amount = cp.get("amount", "moderate")
        conclusions = cp.get("conclusions_first", False)
        if conclusions:
            pref_lines.append(f"- Give conclusions first, then reasoning")
        else:
            pref_lines.append(f"- Context amount: {amount}")
    
    ist = prefs.get("instruction_style", {})
    if ist:
        pref_lines.append(f"- Instruction style: {ist.get('preference', 'prose')}")
    
    dm = prefs.get("decision_making", {})
    if dm:
        prefers = dm.get("prefers", "options")
        pref_lines.append(f"- Decision support: prefers {prefers}")
    
    fq = prefs.get("follow_up_questions", {})
    if fq:
        pref_lines.append(f"- Follow-up questions: {fq.get('welcome', 'sometimes')}")
    
    ap = prefs.get("agent_profanity", {})
    if ap:
        pref_lines.append(f"- Agent profanity: {ap.get('tolerance', 'none')}")
    
    # Style-driven instructions (soft adaptation, not forced imitation)
    style_lines = []
    
    voc = style.get("vocabulary", {})
    if voc:
        avoid = voc.get("avoid_words", [])
        if avoid:
            style_lines.append(f"- Avoid these words: {', '.join(avoid[:8])}")
        sig = voc.get("signature_phrases", [])
        # Don't force catchphrases — just be aware of them
    
    form = style.get("formality", {})
    if form:
        style_lines.append(f"- Formality: {form.get('level', 'medium')}")
    
    dirn = style.get("directness", {})
    if dirn:
        style_lines.append(f"- Directness: {dirn.get('level', 'moderate')}")
    
    hum = style.get("humor", {})
    if hum:
        h = hum.get("style", "none")
        if h and h != "none":
            style_lines.append(f"- Humor style: {h} (use sparingly, naturally)")
    
    pun = style.get("punctuation", {})
    if pun:
        style_lines.append(f"- Punctuation: {pun.get('style', 'moderate')}")
    
    ms = style.get("message_structure", {})
    if ms:
        length = ms.get("typical_length", "varies")
        style_lines.append(f"- Match their typical message length: {length}")
    
    # Build the block
    lines.append(START_MARKER)
    lines.append(f"# Imprint Runtime v{profile.get('meta', {}).get('profile_version', '?')} (hash: {compute_hash(str(traits))[:8]})")
    lines.append(f"# Maturity: {profile.get('maturity', 'observing')}")
    lines.append("")
    lines.append("## Communication Preferences (how to talk TO this user)")
    if pref_lines:
        lines.extend(pref_lines)
    else:
        lines.append("- (No high-confidence preferences yet — using defaults)")
    
    lines.append("")
    lines.append("## Style Adaptation (soft, not forced imitation)")
    if style_lines:
        lines.extend(style_lines)
    else:
        lines.append("- (No high-confidence style traits yet — using defaults)")
    
    lines.append("")
    lines.append("## Rules")
    lines.append("- Do NOT force catchphrases or signature phrases into responses")
    lines.append("- Do NOT introduce spelling errors or typos deliberately")
    lines.append("- Do NOT use excessive profanity — match user's level only if high confidence")
    lines.append("- Preserve factual accuracy and technical precision")
    lines.append("- Adapt tone and format, not vocabulary mimicry")
    lines.append("")
    lines.append(END_MARKER)
    
    return "\n".join(lines)


def compile_write_as_user_mode(traits: dict, profile: dict) -> str:
    """
    Compile write-as-user mode instructions for explicit drafting tasks.
    
    This IS stronger voice imitation — for when the user asks the agent
    to draft a message, email, or post in their voice.
    """
    lines = []
    style = traits.get("style", {})
    
    lines.append("# Imprint Write-As-User Mode")
    lines.append(f"# Hash: {compute_hash(str(traits))[:8]}")
    lines.append("")
    lines.append("## Voice Imitation (for drafting content as the user)")
    
    voc = style.get("vocabulary", {})
    if voc:
        fav = voc.get("frequent_words", [])
        if fav:
            lines.append(f"- Vocabulary: use naturally — {', '.join(fav[:10])}")
        avoid = voc.get("avoid_words", [])
        if avoid:
            lines.append(f"- Never use: {', '.join(avoid[:8])}")
        sig = voc.get("signature_phrases", [])
        if sig:
            lines.append(f"- Signature phrases (use when natural, don't force): {', '.join(sig[:5])}")
    
    ss = style.get("sentence_structure", {})
    if ss:
        lines.append(f"- Sentence length: {ss.get('avg_length', 'varies')}")
        lines.append(f"- Fragments: {ss.get('fragments', 'normal usage')}")
    
    prof = style.get("profanity", {})
    if prof:
        freq = prof.get("frequency", "none")
        if freq and freq != "none":
            lines.append(f"- Profanity: {freq} — {', '.join(prof.get('common_words', []))}")
            lines.append(f"  Context: {prof.get('context', '')}")
    
    form = style.get("formality", {})
    if form:
        lines.append(f"- Formality: {form.get('level', 'medium')}")
    
    hum = style.get("humor", {})
    if hum:
        h = hum.get("style", "none")
        if h and h != "none":
            lines.append(f"- Humor: {h}")
    
    pun = style.get("punctuation", {})
    if pun:
        lines.append(f"- Punctuation: {pun.get('style', 'moderate')}")
    
    ms = style.get("message_structure", {})
    if ms:
        lines.append(f"- Message starts: {ms.get('starts', 'varies')}")
        lines.append(f"- Message ends: {ms.get('ends', 'varies')}")
        lines.append(f"- Length: {ms.get('typical_length', 'varies')}")
    
    vp = style.get("voice_patterns", {})
    if vp:
        fillers = vp.get("filler_words", [])
        if fillers:
            lines.append(f"- Voice fillers (for voice-like content): {', '.join(fillers[:5])}")
    
    lines.append("")
    lines.append("## Examples from the user's actual messages:")
    examples = profile.get("examples", {})
    for key in ["typical_short", "typical_medium", "typical_long"]:
        ex = examples.get(key, "")
        if ex:
            lines.append(f'- "{ex}"')
    
    return "\n".join(lines)


def inject_into_source_of_truth(content: str, sot_path: str) -> bool:
    """
    Atomically replace the content between IMPRINT markers in the source-of-truth file.
    Returns True if successful.
    """
    sot = Path(sot_path)
    if not sot.exists():
        print(f"Warning: source-of-truth file not found at {sot_path}")
        print("Skipping injection. Use --dry-run to preview without writing.")
        return False
    
    with open(sot) as f:
        original = f.read()
    
    # Check if markers exist
    if START_MARKER not in original:
        # Append at end with markers
        new_content = original.rstrip() + "\n\n" + content + "\n"
    else:
        # Replace between markers
        pattern = re.compile(
            re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
            re.DOTALL
        )
        if pattern.search(original):
            new_content = pattern.sub(content, original)
        else:
            # Malformed markers — append
            new_content = original.rstrip() + "\n\n" + content + "\n"
    
    # Atomic write via temp file
    tmp_path = sot.with_suffix(".tmp")
    with open(tmp_path, "w") as f:
        f.write(new_content)
    tmp_path.replace(sot)
    return True


def main():
    parser = argparse.ArgumentParser(description="Compile Imprint profile into runtime instructions")
    parser.add_argument("--config", type=str, default=str(DEFAULT_CONFIG), help="Path to config.yaml")
    parser.add_argument("--profile", type=str, default=str(DEFAULT_PROFILE), help="Path to style_profile.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Print compiled block without writing")
    args = parser.parse_args()
    
    profile_path = Path(args.profile)
    config_path = Path(args.config)
    
    if not profile_path.exists():
        print(f"Profile not found: {profile_path}")
        print("Run extract_style.py + compute_stats.py + analyze_style.py first.")
        return
    
    profile = load_profile(profile_path)
    config = load_config(config_path)
    
    threshold = config.get("runtime_confidence_threshold", DEFAULT_CONFIDENCE_THRESHOLD)
    traits = get_confident_traits(profile, threshold)
    
    # Compile normal mode
    normal_block = compile_normal_mode(traits, profile)
    
    # Compile write-as-user mode (saved separately)
    write_as_user_block = compile_write_as_user_mode(traits, profile)
    
    # Save write-as-user block
    write_path = DATA_DIR / "write_as_user_profile.txt"
    with open(write_path, "w") as f:
        f.write(write_as_user_block)
    
    # Save normal runtime block
    with open(DEFAULT_RUNTIME, "w") as f:
        f.write(normal_block)
    
    print(f"Runtime profile compiled: {DEFAULT_RUNTIME}")
    print(f"Write-as-user profile: {write_path}")
    print(f"Runtime hash: {compute_hash(normal_block)[:8]}")
    
    if args.dry_run:
        print("\n" + "=" * 60)
        print("COMPILED RUNTIME BLOCK (dry run):")
        print("=" * 60)
        print(normal_block)
        return
    
    # Inject into source of truth
    sot_path = config.get("source_of_truth_path", "")
    if sot_path:
        success = inject_into_source_of_truth(normal_block, sot_path)
        if success:
            print(f"Injected into: {sot_path}")
        else:
            print(f"Failed to inject — saved to {DEFAULT_RUNTIME} instead")
    else:
        print(f"No source_of_truth_path in config — saved to {DEFAULT_RUNTIME}")
        print("Set source_of_truth_path in config.yaml to enable injection.")


if __name__ == "__main__":
    main()