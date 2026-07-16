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

import sys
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


def report_status() -> int:
    """
    Full status report with INDEPENDENT hash verification.
    Returns 0 if all integrity checks pass, 1 if any fail.
    """
    import re as _re
    import sys
    from compile_runtime_profile import canonical_profile_hash, START_MARKER, END_MARKER

    print("IMPRINT STATUS")
    print("=" * 50)

    errors = []
    warnings = []

    profile = load_profile()
    if not profile or not isinstance(profile, dict):
        print("Profile exists: NO")
        return 1

    meta = profile.get("meta", {})
    ev = profile.get("evidence", {})
    print(f"Profile exists: YES")
    print(f"  Version: {meta.get('profile_version', '?')}")
    print(f"  Maturity: {profile.get('maturity', '?')}")
    print(f"  Last compiled: {meta.get('last_compiled', 'never')}")
    print(f"\nEvidence:")
    print(f"  Messages: {ev.get('messages_analyzed', 0):,}")
    print(f"  Text: {ev.get('text_messages', 0):,}  Voice: {ev.get('voice_transcripts', 0):,}")
    dr = ev.get("date_range", {})
    print(f"  Date range: {dr.get('start', '?')} to {dr.get('end', '?')}")

    # === INDEPENDENT HASH VERIFICATION ===
    print(f"\n{'=' * 50}")
    print("HASH VERIFICATION (independently computed)")
    print("=" * 50)

    # 1. Recorded source hash
    recorded_source = meta.get("source_hash", "")
    print(f"1. Recorded source hash:    {recorded_source or '(missing)'}")
    if not recorded_source:
        errors.append("No source_hash in profile metadata")

    # 2. Current canonical hash (recomputed now)
    current_canonical = canonical_profile_hash(PROFILE_PATH) if PROFILE_PATH.exists() else ""
    print(f"2. Current canonical hash:  {current_canonical or '(cannot compute)'}")

    # 3. Profile changed?
    if recorded_source and current_canonical:
        if recorded_source == current_canonical:
            print(f"   ✓ Profile unchanged since compilation")
        else:
            print(f"   ⚠ Profile CHANGED since compilation")
            warnings.append("Profile changed since last compilation")

    # 4. Recorded runtime hash
    recorded_runtime = meta.get("compiled_hash", "")
    print(f"3. Recorded runtime hash:   {recorded_runtime or '(missing)'}")
    if not recorded_runtime:
        errors.append("No compiled_hash in profile metadata")

    # 5. Actual runtime file hash
    actual_runtime = ""
    if RUNTIME_PATH.exists():
        actual_runtime = compute_hash(RUNTIME_PATH.read_text())
        print(f"4. Actual runtime file hash: {actual_runtime}")
    else:
        print(f"4. Actual runtime file hash: (file missing)")
        errors.append("Runtime file not found")

    # 6. Runtime file changed?
    if recorded_runtime and actual_runtime:
        if recorded_runtime == actual_runtime:
            print(f"   ✓ Runtime file matches recorded hash")
        else:
            print(f"   ⚠ Runtime file DIFFERS from recorded hash")
            errors.append("Runtime file altered since compilation")

    # 7. Injected block hash
    config = load_yaml_config(CONFIG_PATH) or {}
    sot_path = config.get("source_of_truth_path", "")
    injected_hash = ""
    if sot_path:
        sot = Path(sot_path)
        if sot.exists():
            sot_content = sot.read_text()
            sc = sot_content.count(START_MARKER)
            ec = sot_content.count(END_MARKER)
            if sc == 0 and ec == 0:
                print(f"5. Injected block hash: (no markers)")
                errors.append("No IMPRINT markers in source-of-truth")
            elif sc != ec:
                print(f"5. Injected block hash: (malformed: {sc} START, {ec} END)")
                errors.append(f"Malformed markers: {sc} START, {ec} END")
            elif sc > 1:
                print(f"5. Injected block hash: (duplicated markers)")
                errors.append("Duplicated markers in source-of-truth")
            else:
                match = _re.search(
                    _re.escape(START_MARKER) + r".*?" + _re.escape(END_MARKER),
                    sot_content, _re.DOTALL
                )
                if match:
                    injected_hash = compute_hash(match.group())
                    print(f"5. Injected block hash:    {injected_hash}")
                    if actual_runtime:
                        if injected_hash == actual_runtime:
                            print(f"   ✓ Injected block matches runtime file")
                        else:
                            print(f"   ⚠ Injected block DIFFERS from runtime file")
                            errors.append("Injected block differs from runtime file")
                else:
                    errors.append("Could not extract injected block")
        else:
            print(f"5. Injected block hash: (SOT file missing)")
            errors.append("Source-of-truth file not found")
    else:
        print(f"5. Injected block hash: (no SOT path configured)")
        warnings.append("No source_of_truth_path in config")

    # Summary
    print(f"\n{'=' * 50}")
    print("INTEGRITY SUMMARY")
    print("=" * 50)
    if not errors and not warnings:
        print("✓ All integrity checks pass")
    else:
        for e in errors:
            print(f"✗ ERROR: {e}")
        for w in warnings:
            print(f"⚠ WARNING: {w}")
        if errors:
            print(f"\nExit code: 1 (integrity checks failed)")

    # Config + stats
    print(f"\nConfig: {sot_path or '(no SOT)'}")
    ext_stats = load_json(CACHE_DIR / "extraction_stats.json")
    if ext_stats:
        print(f"Last extraction: {ext_stats.get('extracted_at', '?')}  Scanned: {ext_stats.get('total_scanned', 0):,}")
    comp_stats = load_json(CACHE_DIR / "computed_stats.json")
    if comp_stats:
        pref = comp_stats.get("preference_signals", {})
        print(f"Stats: corrections={pref.get('corrections', 0)} complaints={pref.get('complaints', 0)} simplify={pref.get('simplify_requests', 0)} positive={pref.get('positive_feedback', 0)}")

    return 1 if errors else 0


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
        sys.exit(report_status())
    elif args.command == "explain":
        report_explain()
    elif args.command == "refresh":
        trigger_refresh()


if __name__ == "__main__":
    main()