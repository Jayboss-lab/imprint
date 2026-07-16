#!/usr/bin/env python3
"""
Imprint: Blind A/B testing workflow.

Generates pairs of responses (baseline AI and Imprint-adapted) for a set of
varied prompts, randomises their order, and presents them to the user for
blind comparison. Results are stored by profile version.

This replaces the self-rating approach — the generating model never scores
its own work. The user is the judge.

Usage:
    python3 blind_test.py [--prompts PATH] [--profile PATH] [--output DIR]

Options:
    --prompts PATH    Custom prompts file (JSON list of strings, min 20)
    --profile PATH    Path to style_profile.yaml
    --output DIR      Output directory (default: ~/.hermes/data/imprint/blind_tests/)
"""

import json
import random
import argparse
import hashlib
from pathlib import Path
from datetime import datetime

HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
DEFAULT_PROFILE = DATA_DIR / "style_profile.yaml"
DEFAULT_OUTPUT = DATA_DIR / "blind_tests"
DEFAULT_RUNTIME = DATA_DIR / "runtime_profile.txt"

# Minimum 20 varied prompts covering different communication contexts
DEFAULT_PROMPTS = [
    # Technical explanations
    "Explain how the PolyBot order execution works.",
    "What does the Kelly criterion do and should we use it?",
    "Explain what happened with the server outage yesterday.",
    "How does the Hermes skill system decide which skill to load?",
    "What's the difference between fine-tuning and prompt engineering?",
    # Troubleshooting
    "The bot isn't placing trades. What should I check?",
    "API rate limits keep hitting us. What are our options?",
    "The migration backup failed halfway. How do we recover?",
    # Opinions and recommendations
    "Give me your honest opinion on this trading strategy.",
    "What do you think about the new project?",
    "Should we use Ollama or stick with cloud models for this task?",
    "Is it worth setting up a separate profile for research tasks?",
    # Decision support
    "What should we do about the budget problem?",
    "Which approach should we take for the Polymarket API integration?",
    "Should we pause the bot or let it keep running through the weekend?",
    # Casual conversation
    "Tell me about your day.",
    "What's been working well this week?",
    "Anything we should be concerned about?",
    # Writing tasks
    "Draft a short message to the team about the migration timeline.",
    "Write a brief summary of our current system status for the daily note.",
    "Help me write a response to this email about the job opportunity.",
    "Draft a Discord announcement about the new skill we just built.",
]


def load_profile(profile_path: Path) -> dict | None:
    """Load the style profile."""
    if not profile_path.exists():
        print(f"Profile not found: {profile_path}")
        return None
    try:
        import yaml
        with open(profile_path) as f:
            return yaml.safe_load(f)
    except ImportError:
        with open(profile_path) as f:
            return {"raw": f.read()}


def load_runtime_block() -> str:
    """Load the compiled runtime block for the Imprint response."""
    if DEFAULT_RUNTIME.exists():
        with open(DEFAULT_RUNTIME) as f:
            return f.read()
    return ""


def generate_test_prompt(prompts: list, profile: dict, runtime_block: str) -> str:
    """
    Build the prompt for the agent to generate the blind test pairs.
    
    The agent generates BOTH responses in a single pass, but the script
    randomises which is A and which is B before presenting to the user.
    """
    
    prompts_text = "\n".join(
        f"{i+1}. {p}" for i, p in enumerate(prompts)
    )
    
    return f"""IMPRINT BLIND A/B TEST
====================

You need to generate responses for {len(prompts)} prompts. For EACH prompt,
write TWO responses:

- RESPONSE 1 (BASELINE): Write this in standard AI assistant voice, the way
  you'd normally respond without any style adaptation. Clear, helpful,
  slightly formal.

- RESPONSE 2 (IMPRINT): Write this applying the Imprint runtime instructions
  below. Adapt your communication to match the user's preferences and style.
  Do NOT force catchphrases, introduce typos, or use excessive profanity.
  Adapt tone, length, format, and directness, not vocabulary mimicry.

IMPRINT RUNTIME INSTRUCTIONS:
{runtime_block}

PROMPTS:
{prompts_text}

For each prompt, output in this exact format:

=== PROMPT N ===
<prompt text>
--- RESPONSE 1 (BASELINE) ---
<your baseline response>
--- RESPONSE 2 (IMPRINT) ---
<your imprint response>
=== END ===

Generate all {len(prompts)} pairs now."""


def create_blind_sheet(responses: list, prompts: list, profile_version: str) -> dict:
    """
    Take the generated responses, randomise which is A and which is B,
    and create a blind evaluation sheet for the user.
    """
    random.seed(42)  # Reproducible shuffling within a run
    
    sheet = {
        "profile_version": profile_version,
        "timestamp": datetime.now().isoformat(),
        "prompts": [],
    }
    
    for i, prompt in enumerate(prompts):
        r1 = responses[i]["baseline"]
        r2 = responses[i]["imprint"]
        
        # Randomise order
        if random.random() < 0.5:
            a, b = r1, r2
            a_is_baseline = True
        else:
            a, b = r2, r1
            a_is_baseline = False
        
        sheet["prompts"].append({
            "prompt": prompt,
            "response_a": a,
            "response_b": b,
            "a_is_baseline": a_is_baseline,  # Hidden from user, stored for analysis
            "user_choice": None,              # A, B, or "no_preference"
            "user_metrics": {                 # Filled in by user
                "preferred": None,             # A or B
                "easier_to_understand": None,
                "more_natural": None,
                "more_like_user": None,
                "forced_or_annoying": None,    # A, B, both, or neither
            },
        })
    
    return sheet


def format_blind_sheet_for_user(sheet: dict) -> str:
    """Format the blind sheet for presentation to the user."""
    lines = []
    lines.append("IMPRINT BLIND A/B TEST")
    lines.append("=" * 60)
    lines.append(f"Profile version: {sheet['profile_version']}")
    lines.append(f"Timestamp: {sheet['timestamp']}")
    lines.append(f"Prompts: {len(sheet['prompts'])}")
    lines.append("")
    lines.append("For each prompt, read both responses and answer:")
    lines.append("- Which do you prefer? (A / B / no preference)")
    lines.append("- Which is easier to understand? (A / B)")
    lines.append("- Which feels more natural? (A / B)")
    lines.append("- Which feels more like how you'd say it? (A / B)")
    lines.append("- Is either forced, exaggerated, or annoying? (A / B / both / neither)")
    lines.append("")
    
    for i, item in enumerate(sheet["prompts"], 1):
        lines.append("=" * 60)
        lines.append(f"PROMPT {i}: {item['prompt']}")
        lines.append("=" * 60)
        lines.append("")
        lines.append("--- RESPONSE A ---")
        lines.append(item["response_a"])
        lines.append("")
        lines.append("--- RESPONSE B ---")
        lines.append(item["response_b"])
        lines.append("")
        lines.append("Your answers: preferred=_, understand=_, natural=_, like_me=_, annoying=_")
        lines.append("")
    
    return "\n".join(lines)


def compute_results(sheet: dict) -> dict:
    """
    Compute test results from a completed sheet.
    Unblinds the responses and measures preference rates.
    """
    total = len(sheet["prompts"])
    if total == 0:
        return {}
    
    results = {
        "total_prompts": total,
        "imprint_preferred": 0,
        "baseline_preferred": 0,
        "no_preference": 0,
        "imprint_easier": 0,
        "imprint_natural": 0,
        "imprint_like_user": 0,
        "forced_annoying": {"imprint": 0, "baseline": 0, "both": 0, "neither": 0},
        "preference_rate": 0.0,
        "naturalness_rate": 0.0,
        "comprehension_rate": 0.0,
        "over_imitation_rate": 0.0,
    }
    
    for item in sheet["prompts"]:
        metrics = item.get("user_metrics", {})
        choice = metrics.get("preferred", "").lower()
        a_baseline = item.get("a_is_baseline", True)
        
        # Map A/B choice to imprint/baseline
        if choice == "a":
            if a_baseline:
                results["baseline_preferred"] += 1
            else:
                results["imprint_preferred"] += 1
        elif choice == "b":
            if a_baseline:
                results["imprint_preferred"] += 1
            else:
                results["baseline_preferred"] += 1
        elif "no" in choice or "neither" in choice:
            results["no_preference"] += 1
        
        # Naturalness
        nat = metrics.get("more_natural", "").lower()
        if nat == "a" and not a_baseline:
            results["imprint_natural"] += 1
        elif nat == "b" and a_baseline:
            results["imprint_natural"] += 1
        
        # Comprehension
        comp = metrics.get("easier_to_understand", "").lower()
        if comp == "a" and not a_baseline:
            results["imprint_easier"] += 1
        elif comp == "b" and a_baseline:
            results["imprint_easier"] += 1
        
        # Like user
        like = metrics.get("more_like_user", "").lower()
        if like == "a" and not a_baseline:
            results["imprint_like_user"] += 1
        elif like == "b" and a_baseline:
            results["imprint_like_user"] += 1
        
        # Forced/annoying
        annoying = metrics.get("forced_or_annoying", "").lower()
        if "both" in annoying:
            results["forced_annoying"]["both"] += 1
        elif "neither" in annoying:
            results["forced_annoying"]["neither"] += 1
        elif annoying == "a":
            if a_baseline:
                results["forced_annoying"]["baseline"] += 1
            else:
                results["forced_annoying"]["imprint"] += 1
        elif annoying == "b":
            if a_baseline:
                results["forced_annoying"]["imprint"] += 1
            else:
                results["forced_annoying"]["baseline"] += 1
    
    # Calculate rates
    rated = results["imprint_preferred"] + results["baseline_preferred"]
    if rated > 0:
        results["preference_rate"] = results["imprint_preferred"] / rated
    
    rated_nat = results["imprint_natural"] + (total - results["imprint_natural"] - results["no_preference"])
    if rated_nat > 0:
        results["naturalness_rate"] = results["imprint_natural"] / total
    
    results["comprehension_rate"] = results["imprint_easier"] / total
    results["over_imitation_rate"] = results["forced_annoying"]["imprint"] / total
    
    return results


def main():
    parser = argparse.ArgumentParser(description="Imprint blind A/B testing")
    parser.add_argument("--prompts", type=str, default=None, help="Custom prompts JSON (min 20)")
    parser.add_argument("--profile", type=str, default=str(DEFAULT_PROFILE), help="Path to style profile")
    parser.add_argument("--output", type=str, default=str(DEFAULT_OUTPUT), help="Output directory")
    args = parser.parse_args()
    
    profile_path = Path(args.profile)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Load prompts
    prompts = DEFAULT_PROMPTS
    if args.prompts:
        with open(args.prompts) as f:
            prompts = json.load(f)
    
    if len(prompts) < 20:
        print(f"Warning: {len(prompts)} prompts provided. Minimum 20 recommended for valid results.")
    
    # Load profile
    profile = load_profile(profile_path)
    if not profile:
        return
    
    profile_version = profile.get("meta", {}).get("profile_version", "unknown") if isinstance(profile, dict) else "unknown"
    
    # Load runtime block
    runtime_block = load_runtime_block()
    if not runtime_block:
        print("Warning: No compiled runtime block found. Run compile_runtime_profile.py first.")
    
    # Generate the test prompt for the agent
    test_prompt = generate_test_prompt(prompts, profile, runtime_block)
    
    # Save the generation prompt
    gen_path = output_dir / f"generate_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(gen_path, "w") as f:
        f.write(test_prompt)
    
    print(f"Blind test generation prompt saved to: {gen_path}")
    print(f"Prompts: {len(prompts)}")
    print(f"Profile version: {profile_version}")
    print()
    print("NEXT STEPS:")
    print("1. The agent processes the generation prompt and produces response pairs")
    print("2. The script randomises A/B assignment (script does this, not the model)")
    print("3. Present the blind sheet to the user")
    print("4. User rates each pair")
    print("5. Script computes results: preference rate, naturalness, comprehension, over-imitation")
    print()
    print("The generating model NEVER scores its own work. The user is the judge.")
    
    # Save a placeholder sheet template
    sheet_path = output_dir / f"blind_sheet_template.json"
    template_sheet = {
        "profile_version": profile_version,
        "timestamp": datetime.now().isoformat(),
        "prompts": [{"prompt": p, "response_a": "", "response_b": "", "a_is_baseline": None,
                      "user_choice": None, "user_metrics": {}} for p in prompts],
    }
    with open(sheet_path, "w") as f:
        json.dump(template_sheet, f, indent=2)
    
    print(f"\nBlank sheet template: {sheet_path}")
    print("Fill in responses, randomise A/B, then present to user.")


if __name__ == "__main__":
    main()