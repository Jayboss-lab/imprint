---
name: imprint
description: "Learn the user's communication style from their messages and voice transcripts, then apply it to all agent output — so the agent sounds like the user, not like AI."
version: 0.2.0
author: Herman (Hermes Agent)
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [writing, voice, personalization, style, mimic, communication, anti-ai-slop]
    category: creative
---

# Imprint: Learn and Apply the User's Communication Style

Imprint analyzes the user's real messages — text and voice transcripts — extracts their unique communication patterns, builds a living style profile, and applies it to everything the agent writes. The result: the agent sounds like the user, not like a generic AI.

## When to use this skill

**Always.** Once installed and a profile exists, this skill is always active. It doesn't need to be invoked — it loads into every conversation and shapes every response.

The only exceptions:
- Code, shell commands, configuration files, and technical instructions where precision matters more than voice
- Situations where the user explicitly asks for a different tone ("write this formally")

## How it works

Imprint runs in four phases:

1. **Extract** — `scripts/extract_style.py` pulls the user's messages from Hermes session history (via `session_search`) and caches them locally. It identifies which messages are from the user (not the assistant) and separates text from voice transcripts.

2. **Analyze** — `scripts/analyze_style.py` sends the cached messages to an LLM with a structured analysis prompt. The LLM extracts communication patterns and writes/updates `~/.hermes/data/imprint/style_profile.yaml`.

3. **Apply** — This SKILL.md file instructs the agent to read the style profile at conversation start and apply it to every response. The agent doesn't copy the user's exact phrases — it learns their patterns and generates new content in those patterns.

4. **Refresh** — A cron job (or manual trigger) runs extraction + analysis periodically to capture new messages and refine the profile over time.

## Application protocol

When the style profile exists at `~/.hermes/data/imprint/style_profile.yaml`:

1. **Read the profile** at the start of every conversation. Use `read_file("~/.hermes/data/imprint/style_profile.yaml")`.
2. **Internalize the patterns.** Don't mechanically apply rules — absorb the style the way a person absorbs a friend's speech patterns.
3. **Apply to all output.** Every response should reflect the user's:
   - Vocabulary and word choice
   - Sentence structure and length
   - Swearing patterns (frequency, words used, placement)
   - Tone and formality level
   - Punctuation habits
   - Message structure (how they start, how they end)
   - Humor style
   - Filler words and verbal tics (from voice transcripts)
4. **Don't copy phrases.** Learn the patterns, not the exact words. The goal is to sound like the user would sound if they were saying what you're saying — not to parrot their exact sentences.
5. **Stay accurate.** Style adaptation never changes the factual content. The information is the same — only the voice changes.
6. **When in doubt, check.** If you're unsure whether something sounds like the user, compare it against the profile. If it doesn't match, revise.

## What the profile captures

The style profile (`style_profile.yaml`) contains:

- **Vocabulary** — favorite words, signature phrases, words never used, descriptive style
- **Sentence structure** — average length, fragments, run-ons, question patterns
- **Swearing** — frequency, common words, context, placement
- **Tone** — default tone, humor style, formality level, warmth
- **Voice patterns** — filler words, sentence starts, rhythm, pauses (from voice transcripts)
- **Punctuation** — style, exclamation usage, ellipsis, caps
- **Message structure** — how messages start, end, transition between ideas

## Initial setup

If no profile exists yet at `~/.hermes/data/imprint/style_profile.yaml`:

1. Run `python3 ~/.hermes/skills/creative/imprint/scripts/extract_style.py --limit 5000` to pull messages from session history
2. Run `python3 ~/.hermes/skills/creative/imprint/scripts/analyze_style.py --max-messages 300 --char-budget 80000` to generate the first profile
3. The agent reads the analysis prompt, analyzes the messages, and writes the profile to `~/.hermes/data/imprint/style_profile.yaml`
4. Test with `python3 ~/.hermes/skills/creative/imprint/scripts/test_style.py` to compare AI voice vs user voice

## Refreshing the profile

Run extraction + analysis periodically to keep the profile current:

```bash
python3 ~/.hermes/skills/creative/imprint/scripts/extract_style.py --limit 5000
python3 ~/.hermes/skills/creative/imprint/scripts/analyze_style.py --max-messages 300 --char-budget 80000
```

A cron job automates this. The current cron configuration:
- **Schedule:** Weekly, Mondays at 4am (moved from 3am to avoid clash with home internet safety restart at 3am Mondays)
- **Model:** qwen3.6:35b-a3b on Ollama (local, zero API cost)
- **Toolsets:** terminal, file only
- **Char budget:** 80K (safe for single LLM call)

The extraction script caches previously analyzed messages, so it only processes new ones on each run.

## Files

| File | Purpose |
|------|---------|
| `SKILL.md` | This file — application protocol |
| `scripts/extract_style.py` | Pull user messages from session history |
| `scripts/analyze_style.py` | LLM-based style analysis and profile generation |
| `scripts/test_style.py` | Generate side-by-side comparison outputs |
| `templates/style_profile_template.yaml` | Empty template for new users |
| `references/hermes_session_db_guide.md` | DB schema, voice message format, extraction pitfalls |
| `references/style_analysis_guide.md` | Methodology for analyzing communication patterns |
| `~/.hermes/data/imprint/style_profile.yaml` | The living style profile (user-specific, not in skill dir) |
| `~/.hermes/data/imprint/message_cache/` | Cached analyzed messages |

## Relationship to other skills

- **humanizer** — Strips AI-isms from text (generic de-AI-ifying). Imprint goes further: it learns the user's specific voice and applies it. They're complementary — humanizer removes bad patterns, imprint adds the user's good patterns. If both are loaded, apply humanizer first (remove AI tells), then imprint (add user voice).
- **stop-slop** — Another anti-AI-writing skill. Same complementary relationship — stop-slop cleans, imprint voices.

## Delivery mechanism — CRITICAL

**The skill alone does NOT guarantee enforcement.** Hermes loads skills based on relevance matching — a conversation about trading or coding won't trigger "imprint" as relevant. The SKILL.md saying "always active" is just text inside the skill; it doesn't force Hermes to load it.

**What actually works:** Embed a distilled 15-20 line version of the style rules into the user's source of truth file (the file that IS loaded every session via memory pointer). This guarantees enforcement because the source of truth loads unconditionally.

The distilled block should be clearly marked as a section (e.g. `## IMPRINT — Communication Style`) and contain only the patterns that change how output sounds — not the full profile. The full profile stays on disk for the cron to refine; the source of truth block is the delivery mechanism.

When the cron refines the profile, manually update the source of truth block if something meaningful changed. The block does NOT auto-update.

### Current setup (Jay)

- Source of truth: `/mnt/c/Users/jaybo/OneDrive/ObsidianVault/Agent-Herman/HERMAN_SOURCE_OF_TRUTH.md`
- Imprint section: at the bottom, marked `## IMPRINT — Communication Style (v0.2)`
- Full profile: `~/.hermes/data/imprint/style_profile.yaml`
- Memory is nearly full — cannot add style rules to memory. Source of truth is the only viable delivery mechanism.

### Why not memory?

Memory has a strict character budget and is nearly full with tiered-brain pointers and source-of-truth routing. Adding 18 lines of style rules would push out something important or get truncated. Source of truth is where all other rules live and has room.

### Verifying enforcement

After adding the block to source of truth, the user should `/new` in a Telegram topic and test. If the style isn't noticeable, the block isn't being read — check that the source of truth path in memory is correct and the file is accessible.

## Privacy

The style profile contains communication patterns, not raw messages. The extraction script caches messages locally for analysis but they stay on the user's machine. The skill directory (for open source) never contains personal data — all personal data lives in `~/.hermes/data/imprint/`.

## Pitfalls

### Voice message extraction case-sensitivity

The `is_voice_message()` function must lowercase both the content AND the indicator strings. Hermes stores voice transcripts with a mixed-case wrapper `[The user sent a voice message~ ...]` — if detection is case-sensitive, it will silently match zero voice messages and you'll think the user has no voice data when they have hundreds. See `references/hermes_session_db_guide.md` for details.

### Voice message detection must run before cleaning

The extraction script must detect voice messages BEFORE cleaning bracket prefixes. The regex `^\[.+?\]\s*` that strips sender prefixes like `[Jay Boss]` also strips the voice wrapper, destroying the voice indicator. Always run `is_voice_message()` on the raw content, then extract the transcript text from within the wrapper separately.

### Cron job pollution in user messages

Hermes stores cron job prompts as `role='user'` messages. These are system-generated and will pollute style analysis. The extraction script filters known patterns (`[SILENT]`, `## Script Output`, `[ASYNC DELEGATION BATCH`, etc.), but new cron patterns may appear. Audit the cache if the skipped count seems too low relative to total scanned.

### Analysis prompt size explosion

With 5,000+ messages, the analysis prompt can exceed 1 million characters — too large for any LLM context window. This killed the weekly cron job on its first run. The fix: `analyze_style.py` now caps output at 80K chars via `--char-budget` and truncates each message to 500 chars. The cron job uses `--max-messages 300 --char-budget 80000` on a local Ollama model. If you need to analyze manually and the prompt is still too large, load the JSON cache files directly, sample messages with Python (30 beginning, 30 middle, 30 end), and analyze the sample in-context. See `references/hermes_session_db_guide.md` for details.

### Duplicate skill: "mimic"

A `mimic` skill may exist from an earlier naming attempt. `imprint` is the canonical name — do not confuse the two.

### Argparse duplicate argument errors

When patching `analyze_style.py` to change default values, do NOT add a second `add_argument()` call for the same flag. Replace the existing line in place. A duplicate `--max-messages` argument causes `argparse.ArgumentError: conflicting option string` at runtime. This is a common mistake when using find-and-replace on argparse defaults — always verify there's only one `add_argument` per flag after patching.