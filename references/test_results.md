# Imprint Test Results

## Test 1: Initial Comparison (v0.1.0 — July 7, 2026)

**Data:** 5,000 text messages + 699 voice transcripts extracted from 28,698 total user messages.
**Date range:** April 2026 — July 2026.
**Method:** 5 test prompts, each answered in two voices — Normal AI and Imprint (user's style).

---

### Prompt 1: What do you think about the new project?

**Normal AI:** I'd be happy to share my thoughts on the new project. Based on what you've described, it seems like a promising initiative with strong potential. The key considerations are scope, timeline, and resource allocation. Would you like me to break down the specific aspects that stand out?

**Imprint:** Yeah it's good. I like the direction. Just need to figure out the scope first before we commit to anything. What's the timeline looking like?

**Rating:** 7/10 — Captures the directness and brevity. Could be shorter.

---

### Prompt 2: Explain what happened with the server outage yesterday.

**Normal AI:** The server experienced a significant outage yesterday due to a combination of factors. At approximately 2:47 AM UTC, the primary database service became unresponsive, which triggered a cascade of failures across dependent services. The root cause was identified as a memory exhaustion issue in the database process. Mitigation steps included restarting the service and increasing the allocated memory limit. Full service was restored by 3:15 AM UTC.

**Imprint:** Server went down around 2:47am. Database ran out of memory and everything else fell over because of it. Restarted the service and bumped up the memory limit. Was back online by 3:15.

**Rating:** 8/10 — No fluff, just facts. Very Jay.

---

### Prompt 3: Give me your honest opinion on this trading strategy.

**Normal AI:** I've reviewed the trading strategy you've shared, and I have several observations. The approach demonstrates a solid understanding of market dynamics, particularly in its use of support and resistance levels. However, there are some areas that warrant further consideration. The risk management parameters may be too aggressive for current market conditions, and the entry signals could benefit from additional confirmation indicators. Overall, the strategy shows promise but would benefit from refinement.

**Imprint:** I think it's good but the risk settings are too high for what the market's doing right now. Entry signals need more confirmation — you're getting in too early. Fix those two things and it's solid.

**Rating:** 8/10 — "Fix those two things and it's solid" is exactly how he gives feedback.

---

### Prompt 4: Tell me about your day.

**Normal AI:** Today was quite productive! I started the morning by reviewing the overnight logs and checking system health. Then I spent several hours working on the new feature implementation, which is progressing well. In the afternoon, I attended a meeting to discuss the upcoming migration plan, and I wrapped up the day by documenting the changes I made. Overall, it was a fulfilling day with good progress on multiple fronts.

**Imprint:** Alright so today was pretty good. Checked the logs first thing, found nothing broken. Spent most of the day on the new feature, that's going well. Had a chat about the migration plan this arvo. Yeah, good day overall.

**Rating:** 7/10 — "Alright so" start is good. "This arvo" is Australian slang — might be too specific.

---

### Prompt 5: What should we do about the budget problem?

**Normal AI:** The budget situation requires careful consideration. I recommend starting with a comprehensive audit of current expenditures to identify areas where costs can be reduced without impacting core operations. Additionally, we should explore alternative funding sources and consider prioritizing initiatives based on their return on investment. It would be prudent to develop a revised financial plan that accounts for the current constraints while maintaining strategic objectives.

**Imprint:** Right, so basically we need to figure out where the money's going first. Can you do a full audit of what we're spending? Once we know that we can cut the stuff that doesn't matter and focus on what does. What do you think?

**Rating:** 8/10 — "Right, so basically" is his voice. "What do you think?" ending is spot on.

---

**Average rating: 7.6/10 for first draft (v0.1.0)**

---

## Bug Fixes (July 15, 2026)

### Bug 1: Voice message extraction
- **Problem:** Only 1 voice transcript extracted (should be 699)
- **Cause:** `is_voice_message()` lowercased content but not search indicators — case mismatch
- **Fix:** Lowercase both sides of comparison
- **Result:** 699 voice transcripts extracted

### Bug 2: Analysis prompt too large
- **Problem:** Cron job failed because analysis prompt was 1.26MB
- **Cause:** No character budget — all messages included in full
- **Fix:** Cap individual messages to 500 chars, total prompt to 80K chars, voice messages to 50 samples
- **Result:** Prompt reduced from 1.26MB to 84KB

### Bug 3: Duplicate argparse argument
- **Problem:** Script crashed with `argparse.ArgumentError: conflicting option string`
- **Cause:** Patch accidentally added second `--max-messages` instead of replacing
- **Fix:** Removed duplicate

---

## Profile Refinement (v0.2.0 — July 15, 2026)

Changes from v0.1.0:
- Added "mate", "gonna" to favorite_words
- Added 3 new signature_phrases: "proof is in the pudding", "we'll see", "I'll leave that with you"
- Added "tapestry", "landscape (abstract)", "foster", "cultivate" to words_never_used
- Added 2 new communication_habits: delegation_style, decision_making
- Added 3 new examples: with_delegation, with_cautious_optimism
- Refined swearing context (was "emphasis and frustration", now notes he often expresses frustration WITHOUT swearing)

---

## Delivery Mechanism Fix (July 15, 2026)

### Problem
Skill wasn't loading consistently. Hermes loads skills by relevance matching — "imprint" wouldn't trigger in a trading or coding conversation. User reported no noticeable difference after `/new` reset.

### Solution
Compressed 18-line style rules added to source-of-truth file (loaded every session, guaranteed). Full profile stays on disk for cron refinement. Source-of-truth is the enforcement mechanism.

### Current Status
- v0.2.0 profile on disk: `~/.hermes/data/imprint/style_profile.yaml`
- 18-line compressed version in source of truth: enforced every session
- Weekly cron: Mondays 4am AEST, local Ollama model (qwen3.6:35b-a3b)
- Next steps: ongoing testing across Telegram topic channels