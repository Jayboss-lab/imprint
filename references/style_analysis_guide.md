# Imprint: Style Analysis Guide (v0.3)

## What we're looking for

The goal is to capture the user's communication DNA — patterns that make their messages recognizably theirs. This is NOT about copying exact words. It's about understanding the STRUCTURE of how they communicate.

## v0.3 Analysis Approach

The v0.3 pipeline does NOT rely on an LLM reading raw text and guessing. It uses:

1. **Deterministic statistics** (from compute_stats.py) — word frequency, sentence length, profanity rate, punctuation rates, question frequency, filler words, preference signals
2. **Classified message samples** — only "natural" messages with high confidence are included
3. **LLM interpretation** — the model interprets the statistics and samples, it doesn't invent the profile from scratch

## Two Separate Concepts

### Communication Style (how the user communicates)
- Vocabulary, phrases, sentence structure
- Directness, formality, profanity patterns
- Humor, warmth, punctuation habits
- Voice-specific patterns (filler words, rhythm)

### Communication Preferences (how to communicate TO the user)
- Preferred response length and explanation depth
- Jargon tolerance
- Simplicity vs detail preference
- Bluntness tolerance
- Context preference (conclusions first?)
- Instruction style (step-by-step vs prose)
- Decision-making style (options vs recommendation)
- Agent profanity tolerance

## Confidence Scoring

Every trait gets a confidence score (0.0-1.0):
- **0.0-0.3:** Weak evidence, single observation, not promoted to runtime
- **0.3-0.6:** Some evidence but inconsistent, noted but not promoted
- **0.6-0.8:** Solid evidence across multiple sessions, promoted to runtime
- **0.8-1.0:** Strong, consistent evidence, definitely promoted

## Maturity Levels

Profiles mature as evidence accumulates:
- **observing** (0+ messages): No runtime changes, just collecting
- **early** (100+): Soft adaptation begins
- **developing** (500+): More traits promoted
- **stable** (2000+): Full runtime adaptation

## Rules for LLM Analysis

1. **Interpret the statistics, don't contradict them.** If profanity_per_1000 is 0.5, the frequency is "rare", not "high".
2. **Use "avoid_words" not "words_never_used".** A limited sample cannot prove a word is never used.
3. **Assign confidence based on evidence volume.** A pattern seen once is 0.2. A pattern seen across 20 sessions is 0.85.
4. **Separate style from preferences.** How they talk is different from how they want to be talked to.
5. **Don't amplify.** Converge toward the user, don't exaggerate them more each week.
6. **Note positive and negative signals.** What responses did they like? What did they correct?