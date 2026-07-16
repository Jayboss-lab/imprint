---
name: imprint
description: "Learn the user's communication style and preferences from messages and voice transcripts, then adapt agent responses to match. Early prototype."
version: 0.3.0
author: Herman (Hermes Agent)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [writing, voice, personalization, style, communication, anti-ai-slop]
    category: creative
---

# Imprint: Learn and Adapt to User Communication (v0.3)

**Status:** Early prototype. Under active testing.

Imprint observes how a user communicates through text messages and voice transcripts, extracts stable patterns, and gradually adapts agent responses to match their style and preferences. The goal is not to impersonate the user but to communicate in the way they naturally understand and prefer.

## When to use this skill

**Always, once installed and a profile exists.** The compiled runtime block is injected into the source-of-truth file and loads every session. No skill matching required.

Exceptions:
- Code, shell commands, config files where precision matters more than voice
- When the user explicitly requests a different tone

## v0.3 Pipeline

### 1. Extraction (`extract_style.py`)
Pulls user messages from the Hermes session database. Classifies each message:
- `natural` — genuine user communication (high confidence)
- `command` — agent commands like "Load brain" (low confidence)
- `pasted_content` — code blocks, JSON, configs (low confidence)
- `correction` — user correcting the agent
- `complaint` — user expressing dissatisfaction
- `positive_feedback` — user expressing satisfaction
- `request_simplify` — user asking to simplify
- `request_detail` — user asking for more detail
- `system_generated` — cron/system messages (filtered out)

Filters out: cron prompts, tool output, system messages, pasted content, very short acks.

### 2. Statistics (`compute_stats.py`)
Deterministic measurements computed by code, not LLM:
- Word/phrase frequency, sentence length distribution, question frequency
- Profanity per 1000 words, punctuation rates, capitalization
- Filler word frequency in voice transcripts
- Preference signals: corrections, complaints, simplify/detail requests, positive feedback
- Text vs voice comparison

### 3. Analysis (`analyze_style.py`)
Generates an LLM prompt that includes computed statistics + natural message samples. The active agent processes this prompt and writes the v0.3 profile. **This is an agent-assisted step.**

The profile separates:
- **Communication style** — how the user communicates
- **Communication preferences** — how they prefer information communicated to them

Every trait has a confidence score (0.0-1.0). Only traits >= 0.6 are promoted to runtime.

### 4. Compilation (`compile_runtime_profile.py`)
Turns the full profile into a short runtime instruction block. Only stable, high-confidence traits included. Two modes:
- **Normal assistant mode** — adapts tone, length, format, directness. No forced catchphrases, no deliberate typos, no excessive profanity.
- **Write-as-user mode** — stronger voice imitation for drafting messages/emails/posts.

Atomically replaces content between `<!-- IMPRINT:RUNTIME:START -->` and `<!-- IMPRINT:RUNTIME:END -->` markers in the configured source-of-truth file. Content outside markers is preserved.

### 5. Runtime Loading
The runtime block in the source-of-truth file loads every session. No skill matching required. The agent reads the compiled preferences and adapts accordingly.

### 6. Status Diagnostics (`imprint_status.py`)
```bash
python3 scripts/imprint_status.py status    # Full status report
python3 scripts/imprint_status.py explain   # Which preferences are active and why
python3 scripts/imprint_status.py refresh   # Print refresh commands
```

Reports: profile version, maturity, message counts, last extraction/analysis/compilation, hash comparison, stale detection, source-of-truth path.

### 7. Blind Evaluation (`blind_test.py`)
Replaces the old self-rating test. 22+ varied prompts covering technical explanations, troubleshooting, opinions, recommendations, casual conversation, decision support, and writing tasks.

- Generates baseline and Imprint-adapted responses for each prompt
- Randomises A/B order
- User judges: preference, comprehension, naturalness, over-imitation
- The generating model never scores its own work

**Primary metric:** blind preference rate for Imprint responses over baseline.
**Secondary metrics:** comprehension rate, naturalness rate, over-imitation rate.

### 8. Refresh and Rollback

**Refresh:** Run the pipeline in order (extract → stats → analyze → compile). A cron job can automate extraction + stats + prompt generation. The agent processes the prompt and compiles.

**Rollback:** Profile history is tracked in the `history` section of the profile with version, timestamp, changes, and hash. To rollback, restore a previous profile version and recompile. Rollback is manual — no UI yet.

## Profile Maturity

| Stage | Messages | Sessions | Behaviour |
|-------|----------|----------|-----------|
| observing | 0+ | 0+ | No runtime changes |
| early | 100+ | 5+ | Soft adaptation |
| developing | 500+ | 20+ | More traits promoted |
| stable | 2000+ | 50+ | Full adaptation |

## Files

| File | Purpose |
|------|---------|
| `scripts/extract_style.py` | Extract + classify messages from session DB |
| `scripts/compute_stats.py` | Deterministic statistics (no LLM) |
| `scripts/analyze_style.py` | Generate LLM analysis prompt (agent-assisted) |
| `scripts/compile_runtime_profile.py` | Compile profile to runtime instructions |
| `scripts/blind_test.py` | Blind A/B evaluation framework |
| `scripts/imprint_status.py` | Status and diagnostics |
| `templates/style_profile_template.yaml` | v0.3 profile schema template |
| `templates/config_template.yaml` | Configuration template |
| `tests/test_imprint.py` | Automated test suite (23 tests) |

## Privacy

- Personal data in `~/.hermes/data/imprint/` (never committed)
- Skill directory contains only generic code
- Example profile uses synthetic data
- No personal paths in generic code
- Config template has empty `source_of_truth_path`