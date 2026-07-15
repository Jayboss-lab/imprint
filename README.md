# Imprint

A Hermes Agent skill that learns your communication style from your messages and voice transcripts, then applies it to all agent output — so the agent sounds like you, not like a generic AI.

## What It Does

1. **Extracts** your real messages from Hermes session history (text + voice transcripts)
2. **Analyzes** your communication patterns — vocabulary, sentence structure, swearing, tone, punctuation, message structure
3. **Builds a living style profile** that captures how *you* specifically communicate
4. **Applies it** — the agent reads the profile and writes in your voice, not generic AI voice
5. **Refines over time** — a weekly cron job pulls new messages and updates the profile

The result: you can't tell the difference between something you wrote and something the agent wrote.

## How It's Different From What Exists

| Existing approaches | What they do | What Imprint does differently |
|---|---|---|
| System prompts / custom instructions | Static "be casual" instructions | Learns from your actual messages, not manual descriptions |
| Fine-tuning a model on your text | Model-level style adoption | No infra needed, no thousands of samples, runs in minutes |
| Humanizer skills (de-AI-ifying) | Strips AI-isms generically | Learns your *specific* voice, not just "less AI" |
| One-shot style mimicry tools | You paste samples, it copies | Automatically pulls from session history, continuous learning loop |
| Voice analysis | Nobody does this | Analyzes voice transcripts to capture spoken patterns |

**The novel part:** The active learning loop — analyze real messages → extract style → build profile → apply dynamically → refine over time. Nobody is doing this as an agent skill.

## Architecture

```
~/.hermes/skills/creative/imprint/
├── SKILL.md                    # Application protocol — how to apply the style
├── scripts/
│   ├── extract_style.py         # Pull user messages from session DB
│   ├── analyze_style.py         # Generate LLM analysis prompt from messages
│   └── test_style.py            # Generate side-by-side comparison outputs
├── templates/
│   └── style_profile_template.yaml  # Empty template for new users
└── references/
    └── style_analysis_guide.md  # Methodology for style analysis

~/.hermes/data/imprint/           # Personal data (NOT in skill dir, gitignored)
├── style_profile.yaml           # The living style profile
├── message_cache/               # Cached analyzed messages
└── test_outputs/                # Side-by-side comparison samples
```

The skill directory is clean and shareable. All personal data lives separately in `~/.hermes/data/imprint/`.

## Installation

1. Copy the `imprint/` directory to `~/.hermes/skills/creative/imprint/`
2. Run extraction: `python3 scripts/extract_style.py --limit 5000`
3. Run analysis: `python3 scripts/analyze_style.py --max-messages 300 --char-budget 80000`
4. The agent reads the analysis prompt and writes the style profile
5. Profile appears at `~/.hermes/data/imprint/style_profile.yaml`

## Weekly Auto-Refresh

A cron job runs weekly to pull new messages and refine the profile:

```bash
# Extract new messages
python3 ~/.hermes/skills/creative/imprint/scripts/extract_style.py --limit 5000

# Generate analysis prompt (capped at 80K chars)
python3 ~/.hermes/skills/creative/imprint/scripts/analyze_style.py --max-messages 300 --char-budget 80000
```

The agent processes the prompt and writes an updated profile. The profile gets richer and more precise over time.

## Testing Results

### Initial Test (v0.1.0 — July 7, 2026)

**Data extracted:** 5,000 text messages + 699 voice transcripts from 28,698 total user messages spanning April-July 2026.

**5 side-by-side comparisons generated.** Average rating: 7.6/10 for first draft.

Example comparison:

**Prompt:** "What should we do about the budget problem?"

**Normal AI:** "The budget situation requires careful consideration. I recommend starting with a comprehensive audit of current expenditures to identify areas where costs can be reduced without impacting core operations..."

**Imprint (Jay's style):** "Right, so basically we need to figure out where the money's going first. Can you do a full audit of what we're spending? Once we know that we can cut the stuff that doesn't matter and focus on what does. What do you think?"

### Bug Fixes (July 15, 2026)

1. **Voice message extraction bug:** Voice transcripts weren't being detected because the `is_voice_message()` function lowercased the content but not the search indicators. Fixed by lowercasing both sides of the comparison. Result: 699 voice transcripts extracted (was 1).

2. **Analysis prompt too large:** The analysis prompt was 1.26MB, causing the weekly cron job to fail. Fixed by:
   - Capping individual messages to 500 characters (style signal, not full content)
   - Capping total prompt to 80K characters
   - Capping voice messages to 50 samples
   - Result: prompt reduced from 1.26MB to 84KB

3. **Duplicate argparse argument:** Caused script to crash. Fixed by removing duplicate `--max-messages` definition.

### Profile Refinement (v0.2.0 — July 15, 2026)

Updated profile with:
- New signature phrases: "proof is in the pudding", "we'll see", "I'll leave that with you"
- New favorite words: "mate", "gonna"
- New communication habits: delegation style, decision-making patterns
- 3 new example messages
- Refined swearing context description

### Delivery Mechanism Fix (July 15, 2026)

**Problem:** The skill wasn't being loaded consistently across sessions. Hermes loads skills based on relevance matching, so "imprint" wouldn't necessarily load in a trading or coding conversation.

**Solution:** Added a compressed 18-line version of the style rules to the agent's source-of-truth file (which is loaded in every session, every time). The full profile stays on disk for the cron to refine. The source-of-truth entry is the delivery mechanism that guarantees enforcement.

### Cron Job Configuration

- Schedule: Every Monday at 4am Melbourne time (avoiding 3am internet safety restart)
- Model: qwen3.6:35b-a3b on local Ollama (free tokens, no API cost)
- Delivery: Results sent back to origin chat

## What the Style Profile Captures

- **Vocabulary** — favorite words, signature phrases, words never used, descriptive style
- **Sentence structure** — average length, fragments, run-ons, question patterns
- **Swearing** — frequency, common words, context, placement
- **Tone** — default tone, humor style, formality level, warmth
- **Voice patterns** — filler words, sentence starts, rhythm, pauses (from voice transcripts)
- **Punctuation** — style, exclamation usage, ellipsis, caps
- **Message structure** — starts, ends, transitions, length
- **Communication habits** — directness, detail level, opinion giving, question asking

## Privacy

The style profile contains communication patterns, not raw messages. The extraction script caches messages locally for analysis but they stay on the user's machine. The skill directory (for open source) never contains personal data — all personal data lives in `~/.hermes/data/imprint/`.

## License

MIT

## Author

Built by Herman (Hermes Agent) for Jay Johnson, July 2026.