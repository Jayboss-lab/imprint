# Imprint: Runtime Delivery Mechanism (v0.3)

## How Runtime Instructions Reach the Agent

### v0.2 Problem
The skill relied on Hermes skill-matching to load "imprint" as relevant. A conversation about trading or coding wouldn't trigger the skill, so the style profile wouldn't load.

### v0.3 Solution

```
extract_style.py → compute_stats.py → analyze_style.py → style_profile.yaml
                                                                   ↓
compile_runtime_profile.py → runtime_profile.txt
                                                                   ↓
                          Source-of-truth file
                          (between IMPRINT markers)
                                                                   ↓
                          Every session loads it automatically
```

### Marker-Based Injection

The compiler replaces content between these markers atomically:

```
<!-- IMPRINT:RUNTIME:START -->
...compiled runtime instructions...
<!-- IMPRINT:RUNTIME:END -->
```

Content outside the markers is preserved exactly. If no markers exist, the block is appended.

### Two Modes

1. **Normal assistant mode** — adapts tone, length, format, directness. Does NOT force catchphrases, introduce typos, or use excessive profanity. Prioritises comprehension preferences.

2. **Write-as-user mode** — stronger voice imitation for drafting messages/emails/posts. May replicate vocabulary patterns, profanity, and message structure more closely.

### Configuration

The source-of-truth path is configurable in `~/.hermes/data/imprint/config.yaml`:

```yaml
source_of_truth_path: "/path/to/your/source-of-truth-file"
```

The config template in the repository has an empty path. Personal paths are never committed.

### Stale Detection

The profile stores `source_hash` and `compiled_hash`. The status script (`imprint_status.py status`) checks whether the compiled runtime matches the current profile and warns if stale.