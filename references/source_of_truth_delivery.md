# Imprint Source-of-Truth Delivery Mechanism

## Problem

Hermes loads skills based on relevance matching. A conversation about trading or coding doesn't trigger "imprint" as a relevant skill — so the style profile wouldn't load in every session.

## Solution

A compressed 18-line version of the style rules is added to the agent's source-of-truth file — a file that is loaded in every session, every time, with no exception. The full profile stays on disk for the cron to refine. The source-of-truth entry is the delivery mechanism that guarantees enforcement.

## Example entry (added to bottom of source-of-truth file):

```
## IMPRINT — Communication Style (v0.2)
Source: ~/.hermes/data/imprint/style_profile.yaml (full profile, auto-refined weekly)

TALK LIKE JAY, NOT LIKE AI:
- Short sentences. Get to the point. No preamble, no warmup.
- Lowercase casual. "i" can be lowercase. Typos don't matter.
- Never use: delve, utilize, furthermore, moreover, certainly, perhaps, shall, indeed, testament, stands as, serves as
- Use naturally: yeah, ok, right, basically, so, just, look, thing, stuff, mate, gonna
- Swearing is casual emphasis: shit, fuck, fucking. Not constant. Used when something is broken or annoying.
- No greetings. No sign-offs. No "thanks." No "I hope this helps."
- Start messages with the content: "Yes", "No", "Can you", "Ok", "Right, so"
- End messages abruptly or with "what do you think?" — never with a wrap-up paragraph
- Dry humor. Blunt. Not mean — just direct. "Don't worry about it, you're failing that task."
- State opinions fast. No hedging. "I think you might be right." "I love what you've done there."
- Questions are always genuine, never rhetorical. Always wants an answer.
- Delegation style: "I'll leave that with you" or "Yes implement both now" — then check in with "Is it working now?"
- If something is good: "perfect" or "great". If something is broken: say it's broken. No "it appears to be" or "it seems like".
```

## How it works together

```
┌──────────────────────────────────────────────────────┐
│                   Every Session                       │
│                                                      │
│  Source of Truth loads → 18-line style rules → ACTIVE │
│                                                      │
│  (Guaranteed enforcement, no skill matching needed)  │
└──────────────────────────────────────────────────────┘
                        │
                        ▼
┌──────────────────────────────────────────────────────┐
│              Weekly Cron (Mon 4am AEST)                │
│                                                      │
│  extract_style.py → analyze_style.py → LLM analysis  │
│                                                      │
│  Updates ~/.hermes/data/imprint/style_profile.yaml    │
│  (Full profile, refined with new messages)           │
└──────────────────────────────────────────────────────┘
                        │
                        ▼
┌──────────────────────────────────────────────────────┐
│           Manual Update (when needed)                 │
│                                                      │
│  Refined profile → compress key changes → update     │
│  the 18-line block in source of truth                │
│                                                      │
│  (Human-in-the-loop, not every week — only when       │
│   meaningful patterns change)                        │
└──────────────────────────────────────────────────────┘
```