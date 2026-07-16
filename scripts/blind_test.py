#!/usr/bin/env python3
"""
Imprint: Blind A/B testing CLI.

Full end-to-end workflow:
  generate  — create the model-generation prompt
  prepare   — parse generated pairs, randomise A/B, save answer key separately
  record    — accept or interactively collect user ratings
  results   — combine answer key with ratings, compute metrics

Usage:
    python3 blind_test.py generate [--prompts PATH]
    python3 blind_test.py prepare <generated_file> [--seed N]
    python3 blind_test.py record <sheet_file>
    python3 blind_test.py results <sheet_file> <key_file>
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
DEFAULT_RUNTIME = DATA_DIR / "runtime_profile.txt"
BLIND_DIR = DATA_DIR / "blind_tests"

DEFAULT_PROMPTS = [
    "Explain how the PolyBot order execution works.",
    "What does the Kelly criterion do and should we use it?",
    "Explain what happened with the server outage yesterday.",
    "How does the Hermes skill system decide which skill to load?",
    "What's the difference between fine-tuning and prompt engineering?",
    "The bot isn't placing trades. What should I check?",
    "API rate limits keep hitting us. What are our options?",
    "The migration backup failed halfway. How do we recover?",
    "Give me your honest opinion on this trading strategy.",
    "What do you think about the new project?",
    "Should we use Ollama or stick with cloud models for this task?",
    "Is it worth setting up a separate profile for research tasks?",
    "What should we do about the budget problem?",
    "Which approach should we take for the Polymarket API integration?",
    "Should we pause the bot or let it keep running through the weekend?",
    "Tell me about your day.",
    "What's been working well this week?",
    "Anything we should be concerned about?",
    "Draft a short message to the team about the migration timeline.",
    "Write a brief summary of our current system status for the daily note.",
    "Help me write a response to this email about the job opportunity.",
    "Draft a Discord announcement about the new skill we just built.",
]


def load_runtime_block() -> str:
    if DEFAULT_RUNTIME.exists():
        with open(DEFAULT_RUNTIME) as f:
            return f.read()
    return ""


def cmd_generate(args):
    """Generate the model-generation prompt."""
    prompts = DEFAULT_PROMPTS
    if args.prompts:
        with open(args.prompts) as f:
            prompts = json.load(f)
    if len(prompts) < 20:
        print(f"Warning: {len(prompts)} prompts. Minimum 20 recommended.")
    
    runtime_block = load_runtime_block()
    prompts_text = "\n".join(f"{i+1}. {p}" for i, p in enumerate(prompts))
    
    prompt = f"""IMPRINT BLIND A/B TEST
====================

Generate responses for {len(prompts)} prompts. For EACH prompt, write TWO responses:

- RESPONSE 1 (BASELINE): Standard AI assistant voice. Clear, helpful, slightly formal.
- RESPONSE 2 (IMPRINT): Apply the Imprint runtime instructions below. Adapt tone,
  length, format, directness. Do NOT force catchphrases, introduce typos, or use
  excessive profanity. Adapt, don't mimic vocabulary.

IMPRINT RUNTIME INSTRUCTIONS:
{runtime_block}

PROMPTS:
{prompts_text}

For each prompt, output in this exact format:

=== PROMPT N ===
<prompt text>
--- RESPONSE 1 (BASELINE) ---
<baseline response>
--- RESPONSE 2 (IMPRINT) ---
<imprint response>
=== END ===

Generate all {len(prompts)} pairs now."""
    
    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = BLIND_DIR / f"generate_{ts}.txt"
    with open(path, "w") as f:
        f.write(prompt)
    print(f"Generation prompt saved to: {path}")
    print(f"Prompts: {len(prompts)}")
    print(f"\nNext: process this with the agent, then run 'prepare' on the output.")


def parse_generated_file(filepath: str) -> list[dict]:
    """Parse a generated response-pair file into structured data."""
    with open(filepath) as f:
        content = f.read()
    
    pairs = []
    # Split on === PROMPT N === markers
    blocks = content.split("=== PROMPT ")
    
    for block in blocks[1:]:  # Skip preamble
        if "=== END ===" not in block:
            continue
        
        # Extract prompt number and text
        lines = block.split("\n", 1)
        if not lines:
            continue
        num_text = lines[0].strip()
        rest = lines[1] if len(lines) > 1 else ""
        
        # Remove the === END ===
        rest = rest.replace("=== END ===", "").strip()
        
        # Split on response markers
        parts = rest.split("--- RESPONSE 1 (BASELINE) ---")
        if len(parts) < 2:
            continue
        prompt_text = parts[0].strip()
        remaining = parts[1]
        
        parts2 = remaining.split("--- RESPONSE 2 (IMPRINT) ---")
        if len(parts2) < 2:
            continue
        baseline = parts2[0].strip()
        imprint = parts2[1].strip()
        
        pairs.append({
            "prompt": prompt_text,
            "baseline": baseline,
            "imprint": imprint,
        })
    
    return pairs


def cmd_prepare(args):
    """Parse generated file, randomise A/B, save sheet and key separately."""
    pairs = parse_generated_file(args.generated_file)
    if not pairs:
        print("Error: No valid response pairs found in file.")
        return
    
    # Validate all prompts have both responses
    for i, p in enumerate(pairs):
        if not p["baseline"] or not p["imprint"]:
            print(f"Error: Prompt {i+1} missing baseline or imprint response.")
            return
    
    # Randomise A/B
    if args.seed is not None:
        random.seed(args.seed)
    
    sheet = {"timestamp": datetime.now().isoformat(), "prompts": []}
    key = {"timestamp": datetime.now().isoformat(), "prompts": []}
    
    for i, pair in enumerate(pairs):
        if random.random() < 0.5:
            a, b = pair["baseline"], pair["imprint"]
            a_is_baseline = True
        else:
            a, b = pair["imprint"], pair["baseline"]
            a_is_baseline = False
        
        sheet["prompts"].append({
            "index": i + 1,
            "prompt": pair["prompt"],
            "response_a": a,
            "response_b": b,
            "user_choice": None,
            "user_metrics": {},
        })
        key["prompts"].append({
            "index": i + 1,
            "a_is_baseline": a_is_baseline,
        })
    
    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    sheet_path = BLIND_DIR / f"blind_sheet_{ts}.json"
    key_path = BLIND_DIR / f"answer_key_{ts}.json"
    
    with open(sheet_path, "w") as f:
        json.dump(sheet, f, indent=2)
    with open(key_path, "w") as f:
        json.dump(key, f, indent=2)
    
    print(f"Prepared {len(pairs)} prompt pairs.")
    print(f"User sheet (no answer key): {sheet_path}")
    print(f"Answer key (private): {key_path}")
    print(f"\nGive the user sheet to Jay. Never show the answer key.")
    print(f"After Jay rates, run 'results' with both files.")


def cmd_record(args):
    """Accept or interactively collect user ratings."""
    with open(args.sheet_file) as f:
        sheet = json.load(f)
    
    print(f"Recording ratings for {len(sheet['prompts'])} prompts.\n")
    
    for item in sheet["prompts"]:
        idx = item["index"]
        print(f"\n{'='*60}")
        print(f"PROMPT {idx}: {item['prompt']}")
        print(f"{'='*60}")
        print(f"\n--- RESPONSE A ---\n{item['response_a'][:500]}")
        print(f"\n--- RESPONSE B ---\n{item['response_b'][:500]}")
        print(f"\nRate (or 's' to skip, 'q' to quit):")
        
        try:
            preferred = input("Preferred (A/B/none): ").strip().lower()
            if preferred == 'q':
                break
            if preferred == 's':
                continue
            understand = input("Easier to understand (A/B): ").strip().lower()
            natural = input("More natural (A/B): ").strip().lower()
            like_user = input("More like you (A/B): ").strip().lower()
            annoying = input("Forced/annoying (A/B/both/neither): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            break
        
        item["user_choice"] = preferred
        item["user_metrics"] = {
            "preferred": preferred,
            "easier_to_understand": understand,
            "more_natural": natural,
            "more_like_user": like_user,
            "forced_or_annoying": annoying,
        }
    
    with open(args.sheet_file, "w") as f:
        json.dump(sheet, f, indent=2)
    print(f"\nRatings saved to: {args.sheet_file}")


def cmd_results(args):
    """Combine answer key with completed ratings and compute metrics."""
    with open(args.sheet_file) as f:
        sheet = json.load(f)
    with open(args.key_file) as f:
        key = json.load(f)
    
    if len(sheet["prompts"]) != len(key["prompts"]):
        print("Error: Sheet and key have different prompt counts.")
        return
    
    total = len(sheet["prompts"])
    incomplete = 0
    results = {
        "total_prompts": total,
        "completed": 0,
        "imprint_preferred": 0,
        "baseline_preferred": 0,
        "no_preference": 0,
        "imprint_easier": 0,
        "imprint_natural": 0,
        "imprint_like_user": 0,
        "forced_annoying": {"imprint": 0, "baseline": 0, "both": 0, "neither": 0},
    }
    
    for sheet_item, key_item in zip(sheet["prompts"], key["prompts"]):
        metrics = sheet_item.get("user_metrics", {})
        choice = metrics.get("preferred", "").lower()
        a_baseline = key_item.get("a_is_baseline", True)
        
        if not choice:
            incomplete += 1
            continue
        results["completed"] += 1
        
        # Map A/B to imprint/baseline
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
        elif "no" in choice:
            results["no_preference"] += 1
        
        # Naturalness
        nat = metrics.get("more_natural", "").lower()
        if (nat == "a" and not a_baseline) or (nat == "b" and a_baseline):
            results["imprint_natural"] += 1
        
        # Comprehension
        comp = metrics.get("easier_to_understand", "").lower()
        if (comp == "a" and not a_baseline) or (comp == "b" and a_baseline):
            results["imprint_easier"] += 1
        
        # Like user
        like = metrics.get("more_like_user", "").lower()
        if (like == "a" and not a_baseline) or (like == "b" and a_baseline):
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
    completed = results["completed"]
    rated = results["imprint_preferred"] + results["baseline_preferred"]
    results["preference_rate"] = round(results["imprint_preferred"] / rated, 2) if rated > 0 else 0
    results["naturalness_rate"] = round(results["imprint_natural"] / completed, 2) if completed > 0 else 0
    results["comprehension_rate"] = round(results["imprint_easier"] / completed, 2) if completed > 0 else 0
    results["over_imitation_rate"] = round(results["forced_annoying"]["imprint"] / completed, 2) if completed > 0 else 0
    
    print(f"\nBLIND TEST RESULTS")
    print(f"{'='*50}")
    print(f"Total prompts: {total}")
    print(f"Completed: {completed}")
    print(f"Incomplete: {incomplete}")
    print(f"\nImprint preferred: {results['imprint_preferred']}")
    print(f"Baseline preferred: {results['baseline_preferred']}")
    print(f"No preference: {results['no_preference']}")
    print(f"\nPreference rate: {results['preference_rate']:.1%}")
    print(f"Naturalness rate: {results['naturalness_rate']:.1%}")
    print(f"Comprehension rate: {results['comprehension_rate']:.1%}")
    print(f"Over-imitation rate: {results['over_imitation_rate']:.1%}")
    print(f"\nForced/annoying: imprint={results['forced_annoying']['imprint']}, "
          f"baseline={results['forced_annoying']['baseline']}, "
          f"both={results['forced_annoying']['both']}, "
          f"neither={results['forced_annoying']['neither']}")
    
    if incomplete > 0:
        print(f"\n⚠ {incomplete} prompts not rated. Results may not be representative.")
    
    # Save results
    results_path = BLIND_DIR / f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(results_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to: {results_path}")


def main():
    parser = argparse.ArgumentParser(description="Imprint blind A/B testing CLI")
    sub = parser.add_subparsers(dest="command")
    
    gen = sub.add_parser("generate", help="Create the model-generation prompt")
    gen.add_argument("--prompts", type=str, default=None)
    
    prep = sub.add_parser("prepare", help="Parse generated pairs, randomise, save sheet+key")
    prep.add_argument("generated_file", type=str)
    prep.add_argument("--seed", type=int, default=None, help="Optional seed for reproducibility (tests only)")
    
    rec = sub.add_parser("record", help="Accept user ratings")
    rec.add_argument("sheet_file", type=str)
    
    res = sub.add_parser("results", help="Compute metrics from completed sheet + answer key")
    res.add_argument("sheet_file", type=str)
    res.add_argument("key_file", type=str)
    
    args = parser.parse_args()
    
    if args.command == "generate":
        cmd_generate(args)
    elif args.command == "prepare":
        cmd_prepare(args)
    elif args.command == "record":
        cmd_record(args)
    elif args.command == "results":
        cmd_results(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()