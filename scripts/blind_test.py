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


def compute_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]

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
    """Generate TWO separate model-generation prompts for isolated arms."""
    prompts = DEFAULT_PROMPTS
    if args.prompts:
        with open(args.prompts) as f:
            prompts = json.load(f)
    if len(prompts) < 20:
        print(f"Warning: {len(prompts)} prompts. Minimum 20 recommended.")

    runtime_block = load_runtime_block()
    prompts_text = "\n".join(f"{i+1}. {p}" for i, p in enumerate(prompts))

    from datetime import datetime, timezone
    import hashlib
    ts = datetime.now(timezone.utc).isoformat()
    rt_hash = compute_hash(runtime_block) if runtime_block else ""
    profile_version = ""
    try:
        import yaml
        profile_path = Path.home() / ".hermes" / "data" / "imprint" / "style_profile.yaml"
        if profile_path.exists():
            with open(profile_path) as f:
                pd = yaml.safe_load(f) or {}
            profile_version = pd.get("meta", {}).get("profile_version", "")
    except Exception:
        pass

    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # BASELINE arm — no Imprint runtime, fresh context
    baseline_prompt = f"""You are an AI assistant. Respond to the following {len(prompts)} prompts naturally and helpfully.

PROMPTS:
{prompts_text}

For each prompt, output in this exact format:

=== PROMPT N ===
<prompt text>
--- RESPONSE ---
<your response>
=== END ===

Generate all {len(prompts)} responses now."""

    baseline_meta = {"arm": "baseline", "timestamp": ts, "runtime_hash": "", "profile_version": "", "prompts": len(prompts)}

    # IMPRINT arm — Imprint runtime loaded, fresh context
    imprint_prompt = f"""You are an AI assistant. You have been given communication style instructions below. Follow them naturally — adapt tone, length, directness. Do NOT force catchphrases or introduce typos.

IMPRINT RUNTIME INSTRUCTIONS:
{runtime_block}

PROMPTS:
{prompts_text}

For each prompt, output in this exact format:

=== PROMPT N ===
<prompt text>
--- RESPONSE ---
<your response>
=== END ===

Generate all {len(prompts)} responses now."""

    imprint_meta = {"arm": "imprint", "timestamp": ts, "runtime_hash": rt_hash, "profile_version": profile_version, "prompts": len(prompts)}

    base_path = BLIND_DIR / f"generate_baseline_{run_ts}.txt"
    imprint_path = BLIND_DIR / f"generate_imprint_{run_ts}.txt"
    base_meta_path = BLIND_DIR / f"generate_baseline_{run_ts}_meta.json"
    imprint_meta_path = BLIND_DIR / f"generate_imprint_{run_ts}_meta.json"

    with open(base_path, "w") as f:
        f.write(baseline_prompt)
    with open(imprint_path, "w") as f:
        f.write(imprint_prompt)
    with open(base_meta_path, "w") as f:
        json.dump(baseline_meta, f, indent=2)
    with open(imprint_meta_path, "w") as f:
        json.dump(imprint_meta, f, indent=2)

    print(f"Baseline generation prompt: {base_path}")
    print(f"Imprint generation prompt: {imprint_path}")
    print(f"Prompts: {len(prompts)} in each arm (isolated)")
    print(f"\nNext: process BOTH prompts with the agent independently, then run 'prepare' with both output files.")


def parse_generated_file(filepath: str) -> list[dict]:
    """Parse a generated response file into structured data (single-arm format)."""
    with open(filepath) as f:
        content = f.read()
    
    pairs = []
    blocks = content.split("=== PROMPT ")
    
    for block in blocks[1:]:
        if "=== END ===" not in block:
            continue
        lines = block.split("\n", 1)
        if not lines:
            continue
        rest = lines[1] if len(lines) > 1 else ""
        rest = rest.replace("=== END ===", "").strip()
        
        parts = rest.split("--- RESPONSE ---")
        if len(parts) < 2:
            # Try old format with (BASELINE)/(IMPRINT) labels
            parts2 = rest.split("--- RESPONSE 1 (BASELINE) ---")
            if len(parts2) >= 2:
                prompt_text = parts2[0].strip()
                remaining = parts2[1]
                parts3 = remaining.split("--- RESPONSE 2 (IMPRINT) ---")
                if len(parts3) >= 2:
                    pairs.append({"prompt": prompt_text, "baseline": parts3[0].strip(), "imprint": parts3[1].strip()})
                continue
            continue
        prompt_text = parts[0].strip()
        response = parts[1].strip()
        pairs.append({"prompt": prompt_text, "response": response})
    
    return pairs


def cmd_prepare(args):
    """Parse two isolated generated files, validate, randomise A/B, save sheet and key separately."""
    # Parse both files
    baseline_pairs = parse_generated_file(args.baseline_file)
    imprint_pairs = parse_generated_file(args.imprint_file)

    if not baseline_pairs:
        print("Error: No valid responses found in baseline file.")
        return
    if not imprint_pairs:
        print("Error: No valid responses found in imprint file.")
        return

    # VALIDATION: check baseline doesn't contain Imprint markers
    with open(args.baseline_file) as f:
        base_content = f.read()
    if "IMPRINT" in base_content or "IMPRINT:RUNTIME" in base_content:
        print("Error: Baseline file contains IMPRINT markers — contamination detected.")
        return

    # VALIDATION: prompt counts must match
    if len(baseline_pairs) != len(imprint_pairs):
        print(f"Error: Prompt count mismatch — baseline has {len(baseline_pairs)}, imprint has {len(imprint_pairs)}.")
        return

    # VALIDATION: each prompt must have a response
    for i, p in enumerate(baseline_pairs):
        if not p.get("response"):
            print(f"Error: Baseline prompt {i+1} has no response.")
            return
    for i, p in enumerate(imprint_pairs):
        if not p.get("response"):
            print(f"Error: Imprint prompt {i+1} has no response.")
            return

    # VALIDATION: duplicate responses
    base_responses = [p["response"] for p in baseline_pairs]
    if len(set(base_responses)) != len(base_responses):
        print("Error: Duplicate responses detected in baseline file.")
        return
    imp_responses = [p["response"] for p in imprint_pairs]
    if len(set(imp_responses)) != len(imp_responses):
        print("Error: Duplicate responses detected in imprint file.")
        return

    # PROMPT TEXTS must match
    for i in range(len(baseline_pairs)):
        if baseline_pairs[i]["prompt"] != imprint_pairs[i]["prompt"]:
            print(f"Error: Prompt {i+1} text mismatch between arms.")
            return

    # Load metadata
    base_meta_path = Path(args.baseline_file).with_suffix("").as_posix() + "_meta.json"
    imp_meta_path = Path(args.imprint_file).with_suffix("").as_posix() + "_meta.json"
    base_meta = {}
    imp_meta = {}
    try:
        with open(base_meta_path) as f:
            base_meta = json.load(f)
    except FileNotFoundError:
        pass
    try:
        with open(imp_meta_path) as f:
            imp_meta = json.load(f)
    except FileNotFoundError:
        pass

    # Randomise A/B
    if args.seed is not None:
        random.seed(args.seed)

    sheet = {"timestamp": datetime.now().isoformat(), "prompts": []}
    key = {"timestamp": datetime.now().isoformat(), "prompts": []}

    for i in range(len(baseline_pairs)):
        baseline_resp = baseline_pairs[i]["response"]
        imprint_resp = imprint_pairs[i]["response"]
        prompt_text = baseline_pairs[i]["prompt"]

        if random.random() < 0.5:
            a, b = baseline_resp, imprint_resp
            a_is_baseline = True
        else:
            a, b = imprint_resp, baseline_resp
            a_is_baseline = False

        sheet["prompts"].append({
            "index": i + 1,
            "prompt": prompt_text,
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

    print(f"Validated {len(baseline_pairs)} isolated prompt pairs.")
    print(f"User sheet (no answer key): {sheet_path}")
    print(f"Answer key (private): {key_path}")
    if base_meta or imp_meta:
        print(f"Baseline metadata: {base_meta}")
        print(f"Imprint metadata: {imp_meta}")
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
    
    prep = sub.add_parser("prepare", help="Parse two generated files, validate, randomise, save sheet+key")
    prep.add_argument("baseline_file", type=str, help="Generated baseline responses file")
    prep.add_argument("imprint_file", type=str, help="Generated imprint responses file")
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