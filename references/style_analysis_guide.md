# Imprint: Style Analysis Guide

This document describes the methodology for analyzing a user's communication
style from their messages and voice transcripts.

## What we're looking for

The goal is to capture the user's communication DNA — the patterns that make
their messages recognizably theirs. This is NOT about copying their exact words.
It's about understanding the STRUCTURE of how they communicate.

## Analysis dimensions

### 1. Vocabulary
- **Favorite words**: Words that appear unusually frequently compared to
  general English usage. Not common words like "the" or "and" — words that
  are specific to this person.
- **Signature phrases**: Multi-word expressions they use repeatedly. These
  are the person's verbal fingerprints.
- **Words never used**: This is critical. What words does this person
  actively avoid? Common AI words they'd never say? Formal words they
  consider stilted? This negative space defines their style as much as
  what they do say.
- **Descriptive style**: Do they use concrete, specific descriptions or
  abstract, general ones? Do they use analogies? Metaphors? Or just
  say what they mean directly?

### 2. Sentence structure
- **Average length**: Count words per sentence. Most people have a natural
  rhythm. Short = under 10 words. Medium = 10-20. Long = 20+.
- **Fragments**: Incomplete sentences. Many people use them for emphasis
  or speed. "Yeah. No. Not happening." is all fragments.
- **Run-ons**: Sentences that should be multiple sentences but are
  connected by commas or "and". Common in casual communication.
- **Questions**: Do they ask questions? Rhetorical questions? Direct
  questions? How often?

### 3. Swearing
- Be accurate, not prudish. If they swear, document it. This is one of
  the strongest style signals.
- **Frequency**: none / rare / moderate / high / very high
- **Common words**: The specific swear words they use. "Damn" and "fuck"
  signal very different registers.
- **Context**: Do they swear for emphasis? Frustration? Casually?
  When surprised? When angry?
- **Placement**: Beginning ("Fuck, that's bad"), middle ("that's fucking
  bad"), end ("that's bad, fuck"), or standalone ("Fuck.")

### 4. Tone
- **Default tone**: What's their resting emotional state in messages?
  Casual? Intense? Laid back? Serious?
- **Humor**: If they're funny, what kind? Dry, sarcastic, self-deprecating,
  absurdist, enthusiastic?
- **Formality**: How formal or informal are they? This is separate from
  swearing — someone can be informal without swearing.
- **Warmth**: How warm or cold are they? Do they express care openly or
  keep it business?

### 5. Voice patterns (from transcripts)
- Voice transcripts reveal how the person SPEAKS, which differs from how
  they write. Pay special attention to:
  - **Filler words**: "like", "you know", "I mean", "basically", "so"
  - **Sentence starts**: How they begin spoken thoughts vs written ones
  - **Rhythm**: Fast-paced and stream-of-consciousness? Measured and
    thoughtful? Rambling?
  - **Pauses**: Do they pause to think? Or think out loud?
  - **Length**: Voice messages tend to be longer and more conversational
    than text. How much longer?

### 6. Punctuation
- **Style**: Minimal (barely uses punctuation beyond periods), moderate
  (normal usage), or heavy (lots of commas, semicolons, dashes)
- **Exclamation marks**: Rare = serious person. Frequent = enthusiastic.
- **Ellipsis**: Do they use "..." for trailing thoughts or pauses?
- **Caps**: Do they use caps for EMPHASIS? How often?

### 7. Message structure
- **Starts**: Do they start with greetings? Jump right in? Start with
  "yeah" or "so" or "right"?
- **Ends**: How do they end? Abruptly? With a sign-off? Trailing off?
- **Transitions**: How do they move between topics? Explicit connectors
  ("anyway", "moving on") or just jump?
- **Length**: What's their typical message length? One-liners? Short
  paragraphs? Long essays? Does it vary a lot?

### 8. Communication habits
- **Directness**: Do they say what they mean or hint at it?
- **Detail level**: Do they give lots of context or just the essential?
- **Opinion giving**: Do they state opinions freely or hedge?
- **Question asking**: Do they ask lots of questions? What kind?

## Analysis methodology

1. **Read all messages** before starting analysis. Get a feel for the
   person's voice before trying to formalize it.

2. **Find patterns, not instances.** A single use of "basically" doesn't
   make it a favorite word. It needs to appear repeatedly across many
   messages.

3. **Negative space matters.** What they DON'T say is as important as
   what they do. If they never use "delve" or "certainly" or "moreover",
   that goes in words_never_used.

4. **Distinguish text from voice.** Voice transcripts will be longer,
   more conversational, have more filler words. Text messages will be
   more condensed, possibly different vocabulary. Note the differences.

5. **Use examples.** Every section of the profile should be grounded in
   actual messages. If you say they use fragments for emphasis, quote a
   real example.

6. **Be honest.** If the person doesn't have a strong humor style, say so.
   If they're very direct, say so. Don't soften the profile to be nice.

## Manual analysis technique (when the prompt is too large for one LLM call)

When the analysis prompt exceeds the model's context window, use this sampling approach:

1. Load the JSON cache files directly with Python:
   ```python
   import json
   with open(cache_dir / "text_messages.json") as f:
       text = json.load(f)
   with open(cache_dir / "voice_messages.json") as f:
       voice = json.load(f)
   ```

2. Sample across the full history — don't just take the most recent:
   ```python
   n = len(text)
   sample = text[:30] + text[n//2:n//2+30] + text[-30:]
   ```

3. Filter out cron job boilerplate (system messages stored as user role):
   ```python
   skip = ["[SILENT]", "## Script Output", "[ASYNC DELEGATION", 
           "[CONTEXT COMPACTION", "[System note:", "pending_response.json",
           "health_check.py", "pre-run script"]
   clean = [m for m in sample if not any(s in m["content"] for s in skip)]
   ```

4. Print the sample to stdout and analyze it in-context as the active agent.

5. Read the existing profile (if updating) before writing the new one.

6. Write the updated profile directly to `~/.hermes/data/imprint/style_profile.yaml`.

This approach was used for the v0.1.0 and v0.2.0 profile generations and produces better results than trying to process the full 1M+ char prompt file.

## Profile update strategy

When updating an existing profile:
- **Keep what's still accurate** — don't rewrite sections that are confirmed correct
- **Add new patterns** discovered in the new message batch
- **Update changed patterns** — if swearing frequency has shifted, update it
- **Enrich examples** — add new example messages that show the patterns
- **Bump the version** — increment the analysis_version field
- **Update the last_updated timestamp**