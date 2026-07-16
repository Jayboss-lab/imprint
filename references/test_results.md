# Imprint: Test Results (v0.3)

## Automated Tests

**Test suite:** `tests/test_imprint.py`
**Tests:** 23
**Status:** All passing

Coverage:
- Voice detection (case insensitive, various formats)
- Cron/system message filtering
- Tool output filtering
- Real user message validation
- Short message filtering
- URL-only filtering
- Code block detection
- Deterministic statistics (basic, question frequency, profanity)
- Character budget enforcement and truncation
- Runtime marker replacement (insert, replace, preserve outside content)
- Hash computation
- Profile schema validation (v0.3 required sections)
- No hardcoded personal paths in generic code
- Blind test (minimum prompts, randomization, results computation)

## Blind A/B Testing

The v0.3 blind test framework (`scripts/blind_test.py`) replaces the v0.2 self-rating approach.

**Status:** Framework built, not yet run with v0.3 profile.

The old self-rating test (where the same model generated and scored responses) is deprecated and moved to `legacy/test_style_v0_2.py`.

## Integration Testing

End-to-end pipeline test against real Hermes session database:

| Stage | Status | Notes |
|-------|--------|-------|
| Extraction | Tested | Pulls from state.db, classifies messages |
| Statistics | Tested | Computes deterministic stats from cache |
| Analysis prompt | Tested | Generates prompt within char budget |
| Runtime compilation | Tested | Marker-based injection verified |
| Source-of-truth preservation | Tested | Content outside markers preserved |
| Hash tracking | Tested | Stale detection works |
| Status diagnostics | Tested | Reports all system state |

## Known Limitations

- Analysis step is agent-assisted (not fully automated)
- Extraction is not incremental (reprocesses all messages)
- Blind test has not been run with enough users for statistical significance
- Profile rollback is manual (no UI)