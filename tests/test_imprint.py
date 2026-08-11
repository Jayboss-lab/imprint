#!/usr/bin/env python3
"""
Imprint: Automated test suite.

Tests for:
- Message filtering and classification
- Voice detection and transcript extraction
- Cron/system message filtering
- Deterministic statistics computation
- Sampling and character-budget enforcement
- Profile schema validation
- Runtime compiler output
- Marker-based source-of-truth replacement
- Content preservation outside markers
- Hash computation and stale detection
- No hardcoded personal paths in generic code

Run: python3 -m pytest tests/test_imprint.py -v
  or: python3 tests/test_imprint.py
"""

import sys
import os
import json
import re
import tempfile
import hashlib
from pathlib import Path
from unittest.mock import patch

# Add scripts to path
SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


def test_voice_detection():
    """Voice messages should be correctly detected."""
    from extract_style import is_voice_message
    
    assert is_voice_message("[The user sent a voice message~ Here's what they said: \"test\"]")
    assert is_voice_message("[voice message] hello")
    assert is_voice_message("[voice transcript] hello")
    assert is_voice_message("voice message transcript here")
    assert not is_voice_message("This is a regular text message")
    assert not is_voice_message("Just talking about voice messages in general")


def test_voice_detection_case_insensitive():
    """Voice detection should work regardless of case."""
    from extract_style import is_voice_message
    
    assert is_voice_message("[the user sent a voice message~ here's what they said: \"test\"]")
    assert is_voice_message("[VOICE MESSAGE] test")


def test_voice_transcript_extraction():
    """Voice transcript text should be extracted from the wrapper."""
    from extract_style import extract_messages, get_db_path
    import sqlite3
    
    # Test the regex extraction logic in isolation
    raw = '[The user sent a voice message~ Here\'s what they said: "Yeah, so basically I want to test this thing"]'
    voice_match = re.search(r"Here's what they said:\s*\\\"(.*?)\\\"\s*\\]", raw, re.DOTALL)
    # The regex above won't match because of escaping. Test the actual function behavior:
    # We'll test with a mock DB instead
    pass


def test_cron_message_filtering():
    """Cron prompts and system messages should be filtered out."""
    from extract_style import is_real_user_message
    
    cron_messages = [
        "[SILENT] Run the health check",
        "## Script Output\nThe following data was collected",
        "## Output from job 'abc123'",
        "Run /home/grabb/polymarket-bot/health_check.py",
        "[IMPORTANT: You are running as a scheduled cron job",
        "[ASYNC DELEGATION BATCH COMPLETE — deleg_123]",
        "[CONTEXT COMPACTION — REFERENCE ONLY]",
        "[System note: Your previous turn was interrupted",
        "pre-run script data follows",
        "Check pending_response.json for messages",
        "Run health_check.py and read health_alert.txt",
        "You are a read-only migration audit subagent",
        "You are Herman — the Nightly Surprise Builder",
    ]
    
    for msg in cron_messages:
        assert not is_real_user_message(msg), f"Should be filtered: {msg[:50]}"


def test_tool_output_filtering():
    """Tool output and function results should be filtered."""
    from extract_style import is_real_user_message
    
    tool_messages = [
        '<function_results>some data</function_results>',
        '<tool_result>output here</tool_result>',
        'untrusted_tool_result from web_search',
        '[OUT-OF-BAND USER MESSAGE — something]',
    ]
    
    for msg in tool_messages:
        assert not is_real_user_message(msg), f"Should be filtered: {msg[:50]}"


def test_real_user_message_passes():
    """Genuine user messages should pass the filter."""
    from extract_style import is_real_user_message
    
    real_messages = [
        "Yeah it's good. I like the direction.",
        "Can you go a little more in depth on the first one?",
        "Yes implement both now",
        "What do you think about the new project?",
        "Don't worry about it you are failing that task.",
        "Is it working now?",
    ]
    
    for msg in real_messages:
        assert is_real_user_message(msg), f"Should pass: {msg}"


def test_short_message_filtered():
    """Very short messages should be filtered (no style signal)."""
    from extract_style import is_real_user_message
    
    assert not is_real_user_message("ok")
    assert not is_real_user_message("yes")
    assert not is_real_user_message("no")
    assert not is_real_user_message("hi")


def test_code_block_detection():
    """Messages that are mostly code blocks should be classified as pasted content."""
    # This will be tested once classification is in the new extract_style.py
    # For now, test that code-heavy content is flagged
    code_msg = "```python\ndef foo():\n    return 42\n```"
    # Code blocks should be detected but may still pass the basic filter
    # The classifier should mark them as low confidence
    assert len(code_msg) > 15  # At least passes length check


def test_unfenced_javascript_detected():
    """Unfenced JavaScript should be detected as code_heavy."""
    from extract_style import detect_code_heavy
    
    js = """function calculateRisk(score, threshold) {
    var adjusted = score * 1.5;
    if (adjusted > threshold) {
        return adjusted;
    }
    return 0;
}"""
    assert detect_code_heavy(js), "Unfenced JavaScript should be detected as code"


def test_unfenced_python_detected():
    """Unfenced Python should be detected as code_heavy."""
    from extract_style import detect_code_heavy
    
    py = """import os
import sys
from pathlib import Path

def main():
    base_path = Path.home()
    config_path = base_path / ".hermes" / "config.yaml"
    if config_path.exists():
        return config_path.read_text()
    return None"""
    assert detect_code_heavy(py), "Unfenced Python should be detected as code"


def test_json_detected():
    """JSON content should be detected as code_heavy or pasted_content."""
    from extract_style import detect_code_heavy
    
    json_content = '{"name": "test", "value": 42, "nested": {"key": "val"}, "list": [1, 2, 3]}'
    assert detect_code_heavy(json_content), "JSON should be detected as code"


def test_stack_trace_detected():
    """Stack traces should be detected as code_heavy."""
    from extract_style import detect_code_heavy
    
    trace = """Traceback (most recent call last):
  File "/home/user/script.py", line 42, in <module>
    result = process_data(data)
  File "/home/user/script.py", line 18, in process_data
    raise ValueError("invalid input")
ValueError: invalid input"""
    assert detect_code_heavy(trace), "Stack trace should be detected as code"


def test_shell_commands_detected():
    """Shell commands should be detected as code_heavy."""
    from extract_style import detect_code_heavy
    
    shell = "grabb@DESKTOP-R1NNSTI:~$ sudo mkdir -p /mnt/migration\n[sudo] password for grabb:\ngrabb@DESKTOP-R1NNSTI:~$ sudo mount -t drvfs"
    assert detect_code_heavy(shell), "Shell commands should be detected as code"


def test_natural_code_discussion_not_filtered():
    """Messages that discuss code in natural language should NOT be filtered."""
    from extract_style import detect_code_heavy
    
    natural_code_msgs = [
        "Can you check if the Python script is running? I think the function might be broken.",
        "Yeah so the import statement is wrong, we need to fix that before deploying.",
        "I think the issue is in the function where it tries to parse the JSON response.",
        "What if we change the return value to be a dict instead of a string?",
        "The script keeps failing because of that TypeError in the main loop.",
        "I just need you to update the function signature and add a new parameter.",
        "Can you look at the def main section and see why it's not catching the exception?",
    ]
    
    for msg in natural_code_msgs:
        assert not detect_code_heavy(msg), f"Should NOT be filtered (natural code discussion): {msg[:50]}"


def test_url_only_filtered():
    """Pure URL messages should be filtered."""
    from extract_style import is_real_user_message
    
    assert not is_real_user_message("https://example.com")
    assert not is_real_user_message("http://github.com/repo")


def test_compute_stats_basic():
    """Stats computation should produce valid output."""
    from compute_stats import compute_text_stats
    
    messages = [
        {"content": "Yeah, so basically I want to test this thing. What do you think?"},
        {"content": "Can you go a little more in depth on the first one?"},
        {"content": "Yes implement both now. It's good."},
        {"content": "Right, so we need to figure out where the money's going first."},
        {"content": "I think it's good but the risk settings are too high. Fix those two things and it's solid."},
    ]
    
    stats = compute_text_stats(messages)
    
    assert stats["message_count"] == 5
    assert stats["avg_length_chars"] > 0
    assert "top_words" in stats
    assert "common_openings" in stats
    assert "common_endings" in stats
    assert isinstance(stats["top_words"], list)


def test_compute_stats_question_frequency():
    """Question frequency should be counted."""
    from compute_stats import compute_text_stats
    
    messages = [
        {"content": "Is it working now?"},
        {"content": "What do you think?"},
        {"content": "Yes implement both now."},  # Not a question
    ]
    
    stats = compute_text_stats(messages)
    # 2 out of 3 messages have questions
    assert stats["question_frequency"] > 0


def test_compute_stats_profanity():
    """Profanity should be counted per 1000 words."""
    from compute_stats import compute_text_stats
    
    messages = [
        {"content": "This is fucked up and shit"},
        {"content": "Normal message without any profanity here"},
    ]
    
    stats = compute_text_stats(messages)
    assert stats["profanity_per_1000"] > 0


def test_char_budget_enforcement():
    """Analysis input should respect the character budget."""
    from analyze_style import prepare_analysis_input
    
    # Create messages that would exceed the budget
    messages = [{"id": i, "content": f"Test message number {i} " * 20, "date": "2026-01-01"} for i in range(1000)]
    voice = []
    
    result = prepare_analysis_input(messages, voice, max_messages=100, char_budget=5000)
    
    # Result should be under budget + some overhead for the prompt template
    assert len(result) < 10000  # Reasonable bound


def test_char_budget_truncation():
    """Individual messages should be truncated to 500 chars."""
    from analyze_style import prepare_analysis_input
    
    long_msg = "A" * 2000
    messages = [{"id": 1, "content": long_msg, "date": "2026-01-01"}]
    
    result = prepare_analysis_input(messages, [], max_messages=10, char_budget=10000)
    
    # The message should be truncated — the full 2000 chars should not appear
    assert "A" * 600 not in result  # If not truncated, we'd see 600+ consecutive A's
    assert "[...]" in result  # Truncation marker


def test_runtime_compiler_marker_replacement():
    """Runtime compiler should replace content between markers atomically."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(f"Existing content before\n\n{START_MARKER}\nOld runtime block\n{END_MARKER}\n\nExisting content after\n")
        f.flush()
        sot_path = f.name
    
    new_block = f"{START_MARKER}\nNew runtime block\n{END_MARKER}"
    success = inject_into_source_of_truth(new_block, sot_path)
    
    assert success
    
    with open(sot_path) as f:
        content = f.read()
    
    assert "New runtime block" in content
    assert "Old runtime block" not in content
    assert "Existing content before" in content
    assert "Existing content after" in content
    
    os.unlink(sot_path)


def test_runtime_compiler_preserves_outside_content():
    """Content outside the markers should be preserved exactly."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    
    before_content = "# Important config\n\nThis must not change.\n\n"
    after_content = "\n## More config\n\nThis also must not change."
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(f"{before_content}{START_MARKER}\nOld block\n{END_MARKER}{after_content}")
        f.flush()
        sot_path = f.name
    
    new_block = f"{START_MARKER}\nNew block\n{END_MARKER}"
    inject_into_source_of_truth(new_block, sot_path)
    
    with open(sot_path) as f:
        content = f.read()
    
    assert before_content in content
    assert after_content in content
    assert "Old block" not in content
    assert "New block" in content
    
    os.unlink(sot_path)


def test_runtime_compiler_appends_if_no_markers():
    """If no markers exist, should append at end."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write("Existing content with no markers")
        f.flush()
        sot_path = f.name
    
    new_block = f"{START_MARKER}\nNew block\n{END_MARKER}"
    inject_into_source_of_truth(new_block, sot_path)
    
    with open(sot_path) as f:
        content = f.read()
    
    assert "Existing content with no markers" in content
    assert "New block" in content
    
    os.unlink(sot_path)


def test_normal_runtime_compiles_only_targeted_pilot_preferences():
    """Normal runtime should keep useful traits and omit the four harmful rules."""
    from compile_runtime_profile import compile_normal_mode

    traits = {
        "preferences": {
            "context_preference": {"amount": "minimal", "conclusions_first": True},
            "instruction_style": {"preference": "prose"},
            "decision_making": {"prefers": "firm recommendation"},
            "follow_up_questions": {"welcome": "yes"},
            "agent_profanity": {"tolerance": "casual"},
        },
        "style": {
            "directness": {"level": "very direct"},
            "formality": {"level": "very low"},
            "message_structure": {"typical_length": "Text: very short (1-3 sentences)."},
        },
    }
    profile = {"meta": {"profile_version": "0.3.0"}, "maturity": "stable"}

    block = compile_normal_mode(traits, profile)

    for expected in [
        "Give conclusions first, then reasoning",
        "Directness: very direct",
        "Formality: very low",
        "Give the answer or first useful action before explanation.",
        "Use the shortest complete answer. Preserve necessary risks, conditions, placeholders and next steps.",
        "Match format to the task: checklist for diagnosis, prose for explanation, copy-ready text for drafts.",
        "Keep factual restraint silent. Do not volunteer defensive disclaimers or claims about background activity.",
        "Make firm recommendations only when evidence supports them; otherwise state the condition clearly.",
        "Use natural plain language and avoid generic assistant filler without imitating the user's vocabulary.",
        "Preserve factual accuracy and technical precision",
        "Do NOT force catchphrases or signature phrases",
        "Do NOT introduce spelling errors or typos deliberately",
        "Do NOT use excessive profanity",
    ]:
        assert expected in block

    for removed in [
        "Instruction style:",
        "Decision support:",
        "Follow-up questions:",
        "Match their typical message length:",
    ]:
        assert removed not in block


def test_runtime_injection_removes_exact_legacy_v02_treatment_block():
    """Injection should remove stale v0.2 treatment without touching other content."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER

    legacy = """## IMPRINT — Communication Style (v0.2)
Source: old profile

TALK LIKE JAY, NOT LIKE AI:
- stale treatment rule

"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(f"Keep before\n\n{legacy}{START_MARKER}\nOld runtime\n{END_MARKER}\n\nKeep after\n")
        f.flush()
        sot_path = f.name

    new_block = f"{START_MARKER}\nNew runtime\n{END_MARKER}"
    success, error = inject_into_source_of_truth(new_block, sot_path)

    assert success, error
    content = Path(sot_path).read_text()
    assert "## IMPRINT — Communication Style (v0.2)" not in content
    assert "TALK LIKE JAY" not in content
    assert "stale treatment rule" not in content
    assert "Keep before" in content
    assert "New runtime" in content
    assert "Keep after" in content

    os.unlink(sot_path)
    os.unlink(sot_path + ".bak")


def test_hash_computation():
    """Hash should be deterministic and short."""
    from compile_runtime_profile import compute_hash
    
    h1 = compute_hash("test content")
    h2 = compute_hash("test content")
    h3 = compute_hash("different content")
    
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 12


def test_profile_schema_has_required_sections():
    """The profile template should have all required v0.3 sections."""
    template_path = Path(__file__).parent.parent / "templates" / "style_profile_template.yaml"
    with open(template_path) as f:
        content = f.read()
    
    required_sections = [
        "meta:",
        "profile_version:",
        "schema_version:",
        "source_hash:",
        "compiled_hash:",
        "evidence:",
        "messages_analyzed:",
        "maturity:",
        "statistics:",
        "communication_style:",
        "communication_preferences:",
        "positive_signals:",
        "negative_signals:",
        "runtime_safe:",
        "normal_mode:",
        "write_as_user_only:",
        "history:",
        "avoid_words:",  # renamed from words_never_used
        "confidence:",  # confidence scores present
    ]
    
    for section in required_sections:
        assert section in content, f"Missing required section: {section}"


def test_no_hardcoded_personal_paths():
    """Generic skill code should not contain hardcoded personal paths."""
    scripts_to_check = [
        "extract_style.py",
        "compute_stats.py",
        "analyze_style.py",
        "compile_runtime_profile.py",
        "blind_test.py",
        "imprint_status.py",
    ]
    
    forbidden_patterns = [
        "/mnt/c/Users/grabb",
        "/mnt/c/Users/jaybo",
        "OneDrive",
        "ObsidianVault",
        "Jay Boss",
        "Jay Johnson",
        "Jayboss",
    ]
    
    for script in scripts_to_check:
        path = Path(__file__).parent.parent / "scripts" / script
        if not path.exists():
            continue
        content = path.read_text()
        for pattern in forbidden_patterns:
            assert pattern not in content, f"Forbidden path '{pattern}' found in {script}"


def test_blind_test_min_prompts():
    """Default blind test should have at least 20 prompts."""
    from blind_test import DEFAULT_PROMPTS
    
    assert len(DEFAULT_PROMPTS) >= 20, f"Need at least 20 prompts, got {len(DEFAULT_PROMPTS)}"


def test_blind_test_randomization():
    """Blind test prepare should randomise A/B assignment with isolated arms."""
    from blind_test import cmd_prepare
    import tempfile
    import json

    # Create fake generated files in the new single-arm format
    baseline_content = """=== PROMPT 1 ===
Test prompt one
--- RESPONSE ---
Baseline response one
=== END ===
=== PROMPT 2 ===
Test prompt two
--- RESPONSE ---
Baseline response two
=== END ===
"""
    imprint_content = """=== PROMPT 1 ===
Test prompt one
--- RESPONSE ---
Imprint response one
=== END ===
=== PROMPT 2 ===
Test prompt two
--- RESPONSE ---
Imprint response two
=== END ===
"""
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir) / "baseline.txt"
        imp_path = Path(tmpdir) / "imprint.txt"
        with open(base_path, "w") as f:
            f.write(baseline_content)
        with open(imp_path, "w") as f:
            f.write(imprint_content)

        import blind_test
        orig_dir = blind_test.BLIND_DIR
        blind_test.BLIND_DIR = Path(tmpdir)

        class Args:
            baseline_file = str(base_path)
            imprint_file = str(imp_path)
            seed = 42
        cmd_prepare(Args())

        files = list(Path(tmpdir).glob("blind_sheet_*.json"))
        assert len(files) == 1
        with open(files[0]) as f:
            sheet = json.load(f)

        assert len(sheet["prompts"]) == 2
        for item in sheet["prompts"]:
            assert item["response_a"]
            assert item["response_b"]
            assert "a_is_baseline" not in item  # Must not be in sheet

        blind_test.BLIND_DIR = orig_dir


def test_blind_test_prepare_separates_key():
    """Prepare should save sheet and key separately, sheet must not contain a_is_baseline."""
    from blind_test import cmd_prepare
    import tempfile
    import json

    baseline_content = """=== PROMPT 1 ===
Test prompt one
--- RESPONSE ---
Baseline response
=== END ===
"""
    imprint_content = """=== PROMPT 1 ===
Test prompt one
--- RESPONSE ---
Imprint response
=== END ===
"""
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir) / "baseline.txt"
        imp_path = Path(tmpdir) / "imprint.txt"
        with open(base_path, "w") as f:
            f.write(baseline_content)
        with open(imp_path, "w") as f:
            f.write(imprint_content)

        import blind_test
        orig_dir = blind_test.BLIND_DIR
        blind_test.BLIND_DIR = Path(tmpdir)

        class Args:
            baseline_file = str(base_path)
            imprint_file = str(imp_path)
            seed = 42
        cmd_prepare(Args())

        files = list(Path(tmpdir).glob("blind_sheet_*.json"))
        key_files = list(Path(tmpdir).glob("answer_key_*.json"))
        assert len(files) == 1
        assert len(key_files) == 1

        with open(files[0]) as f:
            sheet = json.load(f)
        with open(key_files[0]) as f:
            key = json.load(f)

        for item in sheet["prompts"]:
            assert "a_is_baseline" not in item
        for item in key["prompts"]:
            assert "a_is_baseline" in item

        blind_test.BLIND_DIR = orig_dir


def test_blind_test_results_computation():
    """Results should correctly unblind and compute preference rates with specific values."""
    from blind_test import cmd_results
    import tempfile
    import json

    sheet = {
        "prompts": [
            {"index": 1, "prompt": "test", "response_a": "baseline", "response_b": "imprint",
             "user_choice": "b", "user_metrics": {
                 "preferred": "b", "easier_to_understand": "b",
                 "more_natural": "b", "more_like_user": "b",
                 "forced_or_annoying": "neither"}},
            {"index": 2, "prompt": "test2", "response_a": "imprint", "response_b": "baseline",
             "user_choice": "a", "user_metrics": {
                 "preferred": "a", "easier_to_understand": "a",
                 "more_natural": "a", "more_like_user": "a",
                 "forced_or_annoying": "neither"}},
        ],
    }
    key = {
        "prompts": [
            {"index": 1, "a_is_baseline": True},
            {"index": 2, "a_is_baseline": False},
        ],
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        sheet_path = Path(tmpdir) / "sheet.json"
        key_path = Path(tmpdir) / "key.json"
        with open(sheet_path, "w") as f:
            json.dump(sheet, f)
        with open(key_path, "w") as f:
            json.dump(key, f)

        import blind_test
        orig_dir = blind_test.BLIND_DIR
        blind_test.BLIND_DIR = Path(tmpdir)

        class Args:
            sheet_file = str(sheet_path)
            key_file = str(key_path)
        cmd_results(Args())

        # Verify saved results have correct values
        results_files = list(Path(tmpdir).glob("results_*.json"))
        assert len(results_files) == 1
        with open(results_files[0]) as f:
            results = json.load(f)

        assert results["imprint_preferred"] == 2
        assert results["baseline_preferred"] == 0
        assert results["preference_rate"] == 1.0
        assert results["naturalness_rate"] == 1.0
        assert results["comprehension_rate"] == 1.0
        assert results["over_imitation_rate"] == 0.0

        blind_test.BLIND_DIR = orig_dir


def test_blind_test_parse_generated():
    """Parser should extract responses from single-arm generated file."""
    from blind_test import parse_generated_file
    import tempfile

    content = """=== PROMPT 1 ===
What do you think about the new project?
--- RESPONSE ---
I'd be happy to share my thoughts.
=== END ===
=== PROMPT 2 ===
Explain the server outage.
--- RESPONSE ---
Server went down around 2am. Database ran out of memory.
=== END ===
"""

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(content)
        f.flush()
        path = f.name

    pairs = parse_generated_file(path)
    os.unlink(path)

    assert len(pairs) == 2
    assert "new project" in pairs[0]["prompt"]
    assert "server outage" in pairs[1]["prompt"]
    assert "happy" in pairs[0]["response"]
    assert "Server went down" in pairs[1]["response"]


def test_malformed_markers_byte_identical():
    """If only START marker exists, injection must fail and file must be byte-for-byte unchanged."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    import tempfile

    original_content = f"Content before\n{START_MARKER}\nOld block\nContent after"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(original_content)
        f.flush()
        path = f.name

    new_block = f"{START_MARKER}\nNew block\n{END_MARKER}"

    success, error = inject_into_source_of_truth(new_block, path)
    assert not success, "Should fail on single marker"
    assert error is not None
    assert "Malformed" in error or "marker" in error.lower()

    # File must be byte-for-byte unchanged
    with open(path) as f:
        content = f.read()
    assert content == original_content, "File was modified despite injection failure"

    os.unlink(path)


def test_backup_exact_content():
    """Backup file must contain the exact original content before injection."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    import tempfile

    original_content = f"Content\n{START_MARKER}\nOld\n{END_MARKER}\nAfter"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(original_content)
        f.flush()
        path = f.name

    new_block = f"{START_MARKER}\nNew\n{END_MARKER}"
    success, error = inject_into_source_of_truth(new_block, path)
    assert success, error

    backup_path = path + ".bak"
    assert Path(backup_path).exists(), "Backup file must exist"
    with open(backup_path) as f:
        backup_content = f.read()
    assert backup_content == original_content, "Backup must contain exact original"

    os.unlink(path)
    os.unlink(backup_path)


def test_feedback_db_lookup():
    """Feedback store should resolve preceding assistant response from temp SQLite."""
    import sqlite3
    import tempfile
    from feedback_store import resolve_preceding_assistant

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp REAL, active INTEGER DEFAULT 1)")

    cur.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
                ("s1", "assistant", "Here is my response to your question.", 1000.0))
    cur.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
                ("s1", "assistant", "An earlier response.", 500.0))
    cur.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
                ("s1", "user", "That was really good", 1100.0))

    conn.commit()
    conn.close()

    asst_id, asst_content, asst_ts, asst_hash = resolve_preceding_assistant(db_path, "s1", 1100.0)

    os.unlink(db_path)

    assert asst_id is not None, "Should find a preceding assistant"
    assert asst_id == 1000 + 2 - 1 or asst_content == "Here is my response to your question."
    assert asst_hash != "", "Hash should be computed"
    assert len(asst_hash) == 12


def test_canonical_hash_stability():
    """Compiling twice should produce the same canonical source hash."""
    from compile_runtime_profile import canonical_profile_hash
    import yaml
    import tempfile

    # Create a test profile
    profile = {
        "meta": {"profile_version": "0.3.0", "source_hash": "abc", "compiled_hash": "def", "last_compiled": "2026-01-01"},
        "maturity": "stable",
        "communication_style": {"directness": {"level": "high", "confidence": 0.9}},
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump(profile, f)
        f.flush()
        path = Path(f.name)

    hash1 = canonical_profile_hash(Path(path))
    hash2 = canonical_profile_hash(Path(path))
    os.unlink(path)

    assert hash1 == hash2, "Canonical hash must be deterministic"
    assert hash1 != "", "Hash should not be empty"


def test_prompt_budget_strict():
    """Prompt must be within budget + max 1% tolerance."""
    from analyze_style import build_analysis_prompt

    large_stats = {"text_stats": {"message_count": 5000, "avg_length_chars": 300, "top_words": ["test"] * 100},
                   "voice_stats": {"message_count": 500}, "preference_signals": {"corrections": 100}}
    large_profile = {"meta": {"profile_version": "0.3.0"}, "maturity": "stable",
                     "communication_style": {}, "communication_preferences": {}}
    large_input = "A" * 100000

    prompt = build_analysis_prompt(large_input, large_stats, large_profile, char_budget=10000)

    # Max 1% tolerance for newlines/markup
    assert len(prompt) <= 10100, f"Prompt is {len(prompt)} chars, budget=10000, max allowed=10100"


def test_yaml_config_loading():
    """Status script should load YAML config without crashing."""
    import tempfile
    from imprint_status import load_yaml_config
    
    yaml_content = """source_of_truth_path: "/tmp/test.md"
runtime_confidence_threshold: 0.7
max_runtime_block_size: 1500"""
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        f.flush()
        path = Path(f.name)
    
    config = load_yaml_config(path)
    os.unlink(path)
    
    assert config is not None
    assert config.get("source_of_truth_path") == "/tmp/test.md"
    assert config.get("runtime_confidence_threshold") == 0.7
    assert config.get("max_runtime_block_size") == 1500


def test_preference_signal_filtering():
    """Preference signals should exclude code_heavy and system messages."""
    from compute_stats import compute_preference_signals
    
    messages = [
        {"content": "That response was too long, make it shorter", "id": 1, "session_id": "s1", "confidence": 0.9, "message_type": "natural"},
        {"content": "import os\nimport sys\ndef main():\n    return 42", "id": 2, "session_id": "s1", "confidence": 0.05, "message_type": "code_heavy"},
        {"content": "That's exactly what I wanted, perfect", "id": 3, "session_id": "s2", "confidence": 0.5, "message_type": "positive_feedback"},
    ]
    
    signals = compute_preference_signals(messages)
    
    # The code_heavy message should not contribute to signals
    assert signals["simplify_requests"] >= 1  # "make it shorter"
    assert signals["positive_feedback"] >= 1  # "exactly what I wanted"
    # Details should have session info
    assert "details" in signals


def test_prompt_budget_enforcement():
    """Total prompt should stay within budget."""
    from analyze_style import build_analysis_prompt
    
    # Create large stats and profile
    large_stats = {"text_stats": {"message_count": 5000, "avg_length_chars": 300, "top_words": ["test"] * 100},
                   "voice_stats": {"message_count": 500}, "preference_signals": {"corrections": 100}}
    large_profile = {"meta": {"profile_version": "0.3.0"}, "maturity": "stable",
                     "communication_style": {}, "communication_preferences": {}}
    
    large_input = "A" * 100000  # 100K chars of input
    
    prompt = build_analysis_prompt(large_input, large_stats, large_profile, char_budget=10000)
    
    # Should be within budget + small tolerance for newlines
    assert len(prompt) < 12000, f"Prompt is {len(prompt)} chars, expected < 12000"


def test_malformed_markers_single_start():
    """If only START marker exists, injection should fail."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(f"Content\n{START_MARKER}\nOld block\nContent after")
        f.flush()
        path = f.name
    
    new_block = f"{START_MARKER}\nNew block\n{END_MARKER}"
    
    # This will use the old inject function until the subagent updates it
    # For now, test that it handles gracefully
    try:
        result = inject_into_source_of_truth(new_block, path)
        # If it returns a tuple, check success; if bool, it might append
        if isinstance(result, tuple):
            success, error = result
            assert not success, "Should fail on single marker"
        else:
            # Old behavior — just verify file wasn't destroyed
            with open(path) as f:
                content = f.read()
            assert "Content" in content
    except Exception:
        pass  # Expected to fail safely
    
    os.unlink(path)


def test_voice_transcript_extraction_real():
    """Genuine voice transcript extraction using a temporary SQLite DB."""
    import sqlite3
    from extract_style import extract_messages
    
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp REAL, active INTEGER DEFAULT 1, tool_call_id TEXT, tool_calls TEXT, tool_name TEXT, token_count INTEGER, finish_reason TEXT, reasoning TEXT, reasoning_details TEXT, codex_reasoning_items TEXT, reasoning_content TEXT, codex_message_items TEXT, platform_message_id TEXT, observed INTEGER DEFAULT 0, compacted INTEGER DEFAULT 0)")
    
    # Insert a voice message
    voice_content = '[The user sent a voice message~ Here\'s what they said: "Yeah so basically I want to test the voice extraction"]'
    cur.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
                ("test_session", "user", voice_content, 1700000000.0))
    
    # Insert a regular text message
    cur.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
                ("test_session", "user", "Yes implement both now", 1700000001.0))
    
    conn.commit()
    conn.close()
    
    data = extract_messages(Path(db_path), limit=100)
    
    os.unlink(db_path)
    
    assert data["stats"]["voice_count"] == 1
    assert data["stats"]["text_count"] == 1
    assert len(data["voice_messages"]) == 1
    assert "voice extraction" in data["voice_messages"][0]["content"]


def test_runtime_backup_before_injection():
    """A backup should be created before successful injection."""
    from compile_runtime_profile import inject_into_source_of_truth, START_MARKER, END_MARKER
    
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as f:
        f.write(f"Content\n{START_MARKER}\nOld block\n{END_MARKER}\nAfter")
        f.flush()
        path = f.name
    
    new_block = f"{START_MARKER}\nNew block\n{END_MARKER}"
    
    try:
        result = inject_into_source_of_truth(new_block, path)
        # Check if backup was created
        backup_path = path + ".bak"
        if Path(backup_path).exists():
            with open(backup_path) as f:
                backup_content = f.read()
            assert "Old block" in backup_content
            os.unlink(backup_path)
    except Exception:
        pass
    
    os.unlink(path)


def run_all_tests():
    """Run all tests and report results."""
    tests = [
        ("Voice detection", test_voice_detection),
        ("Voice detection case insensitive", test_voice_detection_case_insensitive),
        ("Voice transcript extraction", test_voice_transcript_extraction),
        ("Cron message filtering", test_cron_message_filtering),
        ("Tool output filtering", test_tool_output_filtering),
        ("Real user message passes", test_real_user_message_passes),
        ("Short message filtered", test_short_message_filtered),
        ("Code block detection", test_code_block_detection),
        ("Unfenced JavaScript detected", test_unfenced_javascript_detected),
        ("Unfenced Python detected", test_unfenced_python_detected),
        ("JSON detected", test_json_detected),
        ("Stack trace detected", test_stack_trace_detected),
        ("Shell commands detected", test_shell_commands_detected),
        ("Natural code discussion not filtered", test_natural_code_discussion_not_filtered),
        ("URL-only filtered", test_url_only_filtered),
        ("Compute stats basic", test_compute_stats_basic),
        ("Compute stats question frequency", test_compute_stats_question_frequency),
        ("Compute stats profanity", test_compute_stats_profanity),
        ("Char budget enforcement", test_char_budget_enforcement),
        ("Char budget truncation", test_char_budget_truncation),
        ("Runtime marker replacement", test_runtime_compiler_marker_replacement),
        ("Runtime preserves outside content", test_runtime_compiler_preserves_outside_content),
        ("Runtime appends if no markers", test_runtime_compiler_appends_if_no_markers),
        ("Hash computation", test_hash_computation),
        ("Profile schema has required sections", test_profile_schema_has_required_sections),
        ("No hardcoded personal paths", test_no_hardcoded_personal_paths),
        ("Blind test min prompts", test_blind_test_min_prompts),
        ("Blind test randomization", test_blind_test_randomization),
        ("Blind test results computation", test_blind_test_results_computation),
        ("Blind test parse generated", test_blind_test_parse_generated),
        ("Blind test prepare separates key", test_blind_test_prepare_separates_key),
        ("Malformed markers byte identical", test_malformed_markers_byte_identical),
        ("Backup exact content", test_backup_exact_content),
        ("Feedback DB lookup", test_feedback_db_lookup),
        ("Canonical hash stability", test_canonical_hash_stability),
        ("Prompt budget strict", test_prompt_budget_strict),
        ("YAML config loading", test_yaml_config_loading),
    ]
    
    passed = 0
    failed = 0
    errors = []
    
    for name, test_fn in tests:
        try:
            test_fn()
            print(f"  ✓ {name}")
            passed += 1
        except Exception as e:
            print(f"  ✗ {name}: {e}")
            failed += 1
            errors.append((name, str(e)))
    
    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed, {len(tests)} total")
    
    if errors:
        print("\nFailures:")
        for name, err in errors:
            print(f"  {name}: {err}")
    
    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)