#!/usr/bin/env python3
"""
Imprint: Status and diagnostics.

Reports on the current state of the Imprint system — whether it's enabled,
whether a profile exists, maturity level, message counts, last run times,
and whether the compiled runtime matches the current profile.

Usage:
    python3 imprint_status.py [--config PATH] [--profile PATH]

Also implements:
    python3 imprint_status.py explain   — which preferences are active
    python3 imprint_status.py refresh    — trigger extraction + analysis
"""

import json
import hashlib
import argparse
from pathlib import Path
from datetime import datetime

HERMES_HOME = Path.home() / ".hermes"
DATA_DIR = HERMES_HOME / "data" / "imprint"
CACHE_DIR = DATA_DIR / "message_cache"
PROFILE_PATH = DATA_DIR / "style_profile.yaml"
RUNTIME_PATH = DATA_DIR / "runtime_profile.txt"
CONFIG_PATH = DATA_DIR / "config.yaml"


def load_json(path: Path) -> dict | None:
    """Load a JSON file (for cache/stats files)."""
    if not path.exists():
        return None
    with open(path) as f:
        return json.load(f)


def load_yaml_config(path: Path) -> dict | None:
    """Load a YAML config file. Returns None if missing or no yaml module."""
    if not path.exists():
        return None
    try:
        import yaml
        with open(path) as f:
            return yaml.safe_load(f) or {}
    except ImportError:
        # Fallback: parse simple key: value pairs
        result = {}
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                key, val = line.split(":", 1)
                val = val.strip().strip('"').strip("'")
                if val.lower() in ("true", "false"):
                    result[key.strip()] = val.lower() == "true"
                elif val.replace(".", "").replace("-", "").isdigit():
                    result[key.strip()] = float(val) if "." in val else int(val)
                else:
                    result[key.strip()] = val
        return result if result else None


def load_profile() -> dict | None:
    if not PROFILE_PATH.exists():
        return None
    try:
        import yaml
        with open(PROFILE_PATH) as f:
            return yaml.safe_load(f)
    except ImportError:
        return {"raw": PROFILE_PATH.read_text()}


def compute_hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()[:12]


def report_status():
    """Full status report."""
    print("IMPRINT STATUS")
    print("=" * 50)
    
    # Profile existence
    profile = load_profile()
    if profile:
        print(f"Profile exists: YES")
        meta = profile.get("meta", {}) if isinstance(profile, dict) else {}
        ev = profile.get("evidence", {}) if isinstance(profile, dict) else {}
        
        print(f"  Version: {meta.get('profile_version', '?')}")
        print(f"  Schema: {meta.get('schema_version', '?')}")
        print(f"  Maturity: {profile.get('maturity', 'unknown') if isinstance(profile, dict) else '?'}")
        print(f"  Created: {meta.get('created', '?')}")
        print(f"  Last updated: {meta.get('last_updated', '?')}")
        print(f"  Last compiled: {meta.get('last_compiled', 'never')}")
        
        # Evidence
        print(f"\nEvidence:")
        print(f"  Messages analyzed: {ev.get('messages_analyzed', 0):,}")
        print(f"  Text messages: {ev.get('text_messages', 0):,}")
        print(f"  Voice transcripts: {ev.get('voice_transcripts', 0):,}")
        print(f"  Sessions covered: {ev.get('sessions_covered', 0)}")
        dr = ev.get("date_range", {})
        print(f"  Date range: {dr.get('start', '?')} to {dr.get('end', '?')}")
        print(f"  Last extraction: {ev.get('last_extraction', 'never')}")
        
        # Hash comparison
        source_hash = meta.get("source_hash", "")
        compiled_hash = meta.get("compiled_hash", "")
        print(f"\nHashes:")
        print(f"  Source hash: {source_hash or 'none'}")
        print(f"  Compiled hash: {compiled_hash or 'none'}")
        
        # Runtime check
        if RUNTIME_PATH.exists():
            runtime_content = RUNTIME_PATH.read_text()
            runtime_hash = compute_hash(runtime_content)
            print(f"  Runtime file hash: {runtime_hash}")
            if compiled_hash and runtime_hash != compiled_hash:
                print(f"  ⚠ Runtime is STALE — does not match compiled hash")
            else:
                print(f"  ✓ Runtime matches compiled hash")
        else:
            print(f"  ⚠ No compiled runtime file found")
    else:
        print("Profile exists: NO")
        print("  Run extract_style.py + compute_stats.py + analyze_style.py to create one")
    
    # Config
    config = load_yaml_config(CONFIG_PATH)
    print(f"\nConfig:")
    if config:
        sot = config.get("source_of_truth_path", "")
        print(f"  Source of truth: {sot or '(not set)'}")
        print(f"  Confidence threshold: {config.get('runtime_confidence_threshold', 0.6)}")
    else:
        print(f"  No config file found (using defaults)")
    
    # Stats from extraction
    ext_stats = load_json(CACHE_DIR / "extraction_stats.json")
    if ext_stats:
        print(f"\nLast extraction:")
        print(f"  Total scanned: {ext_stats.get('total_scanned', 0):,}")
        print(f"  Text extracted: {ext_stats.get('text_count', 0):,}")
        print(f"  Voice extracted: {ext_stats.get('voice_count', 0):,}")
        print(f"  Skipped: {ext_stats.get('skipped', 0):,}")
        print(f"  Extracted at: {ext_stats.get('extracted_at', '?')}")
    
    # Stats from computation
    comp_stats = load_json(CACHE_DIR / "computed_stats.json")
    if comp_stats:
        print(f"\nComputed statistics:")
        ts = comp_stats.get("text_stats", {})
        vs = comp_stats.get("voice_stats", {})
        print(f"  Text avg length: {ts.get('avg_length_chars', 0)} chars")
        print(f"  Voice avg length: {vs.get('avg_length_chars', 0)} chars")
        pref = comp_stats.get("preference_signals", {})
        print(f"  Corrections: {pref.get('corrections', 0)}")
        print(f"  Complaints: {pref.get('complaints', 0)}")
        print(f"  Simplify requests: {pref.get('simplify_requests', 0)}")
        print(f"  Positive feedback: {pref.get('positive_feedback', 0)}")
    
    # Errors
    print(f"\nErrors:")
    errors = []
    if not profile:
        errors.append("No profile exists")
    if profile and isinstance(profile, dict) and profile.get("maturity") == "observing":
        errors.append("Profile is in observing stage — not enough data for runtime")
    if not RUNTIME_PATH.exists():
        errors.append("No compiled runtime — run compile_runtime_profile.py")
    config = load_yaml_config(CONFIG_PATH) or {}
    if not config.get("source_of_truth_path"):
        errors.append("No source_of_truth_path in config — runtime injection disabled")
    
    if errors:
        for e in errors:
            print(f"  ⚠ {e}")
    else:
        print(f"  None")


def report_explain():
    """Explain which preferences are currently active."""
    print("IMPRINT — ACTIVE PREFERENCES")
    print("=" * 50)
    
    profile = load_profile()
    if not profile or not isinstance(profile, dict):
        print("No profile found. Nothing to explain.")
        return
    
    config = load_yaml_config(CONFIG_PATH) or {}
    threshold = config.get("runtime_confidence_threshold", 0.6)
    
    cp = profile.get("communication_preferences", {})
    cs = profile.get("communication_style", {})
    
    print(f"Confidence threshold: {threshold}")
    print(f"Profile maturity: {profile.get('maturity', 'unknown')}")
    print()
    
    print("Active preferences (above threshold):")
    for key, val in cp.items():
        if isinstance(val, dict):
            conf = val.get("confidence", 0.0)
            status = "✓ ACTIVE" if conf >= threshold else "✗ below threshold"
            summary = val.get("preferred", val.get("level", val.get("preference", "?")))
            print(f"  {key}: {summary} (confidence: {conf:.2f}) {status}")
    
    print()
    print("Active style traits (above threshold):")
    for key, val in cs.items():
        if isinstance(val, dict):
            conf = val.get("confidence", 0.0)
            status = "✓ ACTIVE" if conf >= threshold else "✗ below threshold"
            summary = val.get("level", val.get("style", val.get("frequency", "?")))
            print(f"  {key}: {summary} (confidence: {conf:.2f}) {status}")


def trigger_refresh():
    """Print the commands to run a full refresh."""
    print("IMPRINT — REFRESH")
    print("=" * 50)
    print("Run these commands in order:")
    print()
    print("1. python3 ~/.hermes/skills/creative/imprint/scripts/extract_style.py --limit 5000")
    print("2. python3 ~/.hermes/skills/creative/imprint/scripts/compute_stats.py")
    print("3. python3 ~/.hermes/skills/creative/imprint/scripts/analyze_style.py --max-messages 300 --char-budget 80000")
    print("4. (Agent reads the prompt and writes updated profile)")
    print("5. python3 ~/.hermes/skills/creative/imprint/scripts/compile_runtime_profile.py")
    print()
    print("Or set up a cron job to automate this weekly.")


def main():
    parser = argparse.ArgumentParser(description="Imprint status and diagnostics")
    parser.add_argument("command", nargs="?", default="status",
                        choices=["status", "explain", "refresh"],
                        help="What to report (default: status)")
    args = parser.parse_args()
    
    if args.command == "status":
        report_status()
    elif args.command == "explain":
        report_explain()
    elif args.command == "refresh":
        trigger_refresh()


if __name__ == "__main__":
    main()