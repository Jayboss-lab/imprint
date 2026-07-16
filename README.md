# Imprint

An early-stage, measurable prototype of a communication skill for Hermes Agent that learns how a user writes and speaks, then adapts agent responses to match their natural communication style and preferences.

**Status:** Early prototype. Under active development and testing. Not production-ready.

## What Imprint Does

Imprint observes how a user communicates through their text messages and voice transcripts, extracts stable patterns over time, and gradually adjusts the agent's responses so they feel naturally suited to that specific user.

The system separates two concepts:

- **Communication style** — how the user communicates (vocabulary, sentence structure, directness, formality, profanity, humor, punctuation, spoken rhythm)
- **Communication preferences** — how the user prefers information communicated back to them (response length, explanation depth, jargon tolerance, bluntness tolerance, instruction format, decision-making style)

The runtime goal is not to impersonate the user. It is to communicate with the user in the way they naturally understand, enjoy, and respond to. A separate "write as user" mode supports stronger voice imitation for drafting messages, emails, and posts.

## Pipeline

```
extract_style.py     →  Pull messages from Hermes session DB, classify each message
                          (natural, command, pasted_content, correction, complaint, etc.)
                          with a confidence score. Cache locally.
                          
compute_stats.py     →  Compute deterministic statistics from cached messages:
                          word frequency, sentence length distribution, profanity rate,
                          question frequency, punctuation rates, filler words,
                          preference signals (corrections, simplify requests, etc.)
                          No LLM involved — pure code.

analyze_style.py     →  Generate an LLM analysis prompt that includes the computed
                          statistics and a sample of natural messages. The active
                          agent processes this prompt and writes the v0.3 profile YAML.
                          [AGENT-ASSISTED STEP — not fully automated]

compile_runtime_profile.py  →  Turn the full analytical profile into a short runtime
                                instruction block. Only stable, high-confidence traits
                                are included. Atomically inject into the source-of-truth
                                file between IMPRINT markers. Two modes: normal assistant
                                and write-as-user.

blind_test.py        →  Generate 22+ varied prompt pairs (baseline vs Imprint-adapted),
                          randomise A/B order, present to user for blind evaluation.
                          The generating model never scores its own work.
                          [AGENT-ASSISTED STEP for generation, USER judges results]

imprint_status.py    →  Report current system state: profile version, maturity,
                          message counts, hash comparison, stale detection.
```

### Automated vs Agent-Assisted Steps

| Step | Automated? | How |
|------|-----------|-----|
| Message extraction | ✅ Automated | `extract_style.py` runs standalone |
| Message classification | ✅ Automated | Classification logic in extractor |
| Deterministic statistics | ✅ Automated | `compute_stats.py` runs standalone |
| Style analysis | ⚠ Agent-assisted | Script generates prompt, agent processes it |
| Runtime compilation | ✅ Automated | `compile_runtime_profile.py` runs standalone |
| Source-of-truth injection | ✅ Automated | Marker-based atomic replacement |
| Blind test generation | ⚠ Agent-assisted | Script creates framework, agent generates responses |
| Blind test evaluation | 👤 User | User judges, script computes results |
| Status diagnostics | ✅ Automated | `imprint_status.py` runs standalone |

## Profile Maturity

Profiles progress through stages based on evidence volume:

| Stage | Min Messages | Min Sessions | Behaviour |
|-------|--------------|-------------|-----------|
| observing | 0 | 0 | Collecting data, no runtime changes |
| early | 100 | 5 | Soft adaptation begins |
| developing | 500 | 20 | More traits promoted to runtime |
| stable | 2000 | 50 | Full runtime adaptation |

Low-confidence traits (below 0.6) are never promoted to runtime behaviour.

## Installation

1. Copy the `imprint/` directory to `~/.hermes/skills/creative/imprint/`
2. Create `~/.hermes/data/imprint/config.yaml` from `templates/config_template.yaml`
3. Set `source_of_truth_path` in your local config to your agent's source-of-truth file
4. Run the pipeline:
   ```bash
   python3 scripts/extract_style.py --limit 5000
   python3 scripts/compute_stats.py
   python3 scripts/analyze_style.py --max-messages 300 --char-budget 80000
   # Agent processes the prompt and writes style_profile.yaml
   python3 scripts/compile_runtime_profile.py
   ```

## Configuration

Copy `templates/config_template.yaml` to `~/.hermes/data/imprint/config.yaml`:

```yaml
# Path to your agent's source-of-truth file
source_of_truth_path: ""

# Confidence threshold for promoting traits to runtime
runtime_confidence_threshold: 0.6

# Maturity thresholds
maturity:
  observing: {min_messages: 0, min_sessions: 0}
  early: {min_messages: 100, min_sessions: 5}
  developing: {min_messages: 500, min_sessions: 20}
  stable: {min_messages: 2000, min_sessions: 50}
```

Do not commit your local config — it contains personal paths.

## Privacy

- Personal data lives in `~/.hermes/data/imprint/` (never committed)
- The skill directory contains only generic code and templates
- The example profile in `examples/` uses synthetic data
- Config template has an empty `source_of_truth_path`
- No personal paths are hardcoded in any script

## Testing

```bash
python3 tests/test_imprint.py
```

Tests cover: message filtering, voice detection, cron/system message filtering,
deterministic statistics, character budget enforcement, profile schema validation,
runtime compiler marker replacement, content preservation outside markers,
hash computation, no hardcoded personal paths, blind test randomization and results.

## Known Limitations

- **Not incremental:** Extraction reprocesses all messages each run (no incremental mode yet)
- **Agent-assisted analysis:** The LLM analysis step requires the active agent to process a generated prompt — it is not a standalone API call
- **No proven effectiveness:** Blind testing infrastructure exists but has not yet been run with enough users to claim results
- **Single user:** Designed for one user per Hermes instance
- **No rollback UI:** Profile history is tracked but rollback is manual
- **Voice transcription quality:** Depends on Hermes' built-in voice transcription quality

## License

MIT