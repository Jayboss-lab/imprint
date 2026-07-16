#!/usr/bin/env python3
"""
DEPRECATED — Imprint v0.2 self-rating test.

This file is kept for historical reference only. It has been replaced by
scripts/blind_test.py in v0.3, which uses blind A/B evaluation instead of
self-rating. The self-rating approach (where the same model generates both
answers and rates itself) is not valid proof of effectiveness.

Do not use this script for testing. Use scripts/blind_test.py instead.

Original description:
Generate side-by-side comparison outputs. Takes a set of test prompts and
generates two responses for each: Normal AI voice and Imprint voice.
"""

import json
import os
import argparse
from pathlib import Path
from datetime import datetime

# Paths
HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
PROFILE_PATH = DATA_DIR / "style_profile.yaml"
OUTPUT_DIR = DATA_DIR / "test_outputs"

# Default test prompts — designed to probe different aspects of communication
DEFAULT_PROMPTS = [
    "What do you think about the new project?",
    "Explain what happened with the server outage yesterday.",
    "Give me your honest opinion on this trading strategy.",
    "Tell me about your day.",
    "What should we do about the budget problem?",
]


def load_profile() -> str:
    """Load the style profile."""
    if not PROFILE_PATH.exists():
        print("No style profile found. Run analyze_style.py first.")
        return None
    with open(PROFILE_PATH) as f:
        return f.read()


def generate_test_comparison(prompts: list, profile: str) -> str:
    """Generate the comparison prompt for the agent."""
    
    comparison = f"""
IMPRINT STYLE TEST
==================

Below are {len(prompts)} test prompts. For each prompt, generate TWO responses:

RESPONSE A (Normal AI): Write this in standard AI assistant voice — clear,
helpful, slightly formal, the way you'd normally respond.

RESPONSE B (Imprint): Write this applying the style profile below. Match
the user's vocabulary, sentence structure, swearing patterns, tone,
punctuation, message structure, and everything else in the profile.

The goal: Response B should sound like the USER wrote it, not like an AI.

STYLE PROFILE:
{profile}

"""
    for i, prompt in enumerate(prompts, 1):
        comparison += f"""
{'='*60}
PROMPT {i}: {prompt}
{'='*60}

RESPONSE A (Normal AI):
[your normal response here]

RESPONSE B (Imprint):
[your response in the user's style here]

"""
    
    comparison += """
RATING: After generating all responses, rate each Response B on a scale of 1-10
for how well it matches the user's style. Be honest — if it still sounds like AI,
score it low. The goal is to identify what's working and what needs improvement.
"""
    
    return comparison


def main():
    parser = argparse.ArgumentParser(description="Generate Imprint style test comparisons")
    parser.add_argument("--prompts", type=str, default=None, help="Custom prompts JSON file")
    parser.add_argument("--output", type=str, default=str(OUTPUT_DIR), help="Output directory")
    args = parser.parse_args()
    
    # Load profile
    profile = load_profile()
    if not profile:
        return
    
    # Load prompts
    prompts = DEFAULT_PROMPTS
    if args.prompts:
        with open(args.prompts) as f:
            prompts = json.load(f)
    
    print(f"Generating comparison for {len(prompts)} prompts")
    
    # Generate comparison
    comparison = generate_test_comparison(prompts, profile)
    
    # Save
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"test_comparison_{timestamp}.txt"
    
    with open(output_path, "w") as f:
        f.write(comparison)
    
    print(f"\nTest comparison saved to: {output_path}")
    print(f"\nThe agent should now process this file and generate the side-by-side responses.")


if __name__ == "__main__":
    main()