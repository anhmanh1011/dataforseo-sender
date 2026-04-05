import os
import tempfile
import pytest


def test_load_state_empty_file():
    """load_state returns empty set when file doesn't exist."""
    from main import load_state
    result = load_state("nonexistent_file_12345.txt")
    assert result == set()


def test_load_state_parses_domains():
    """load_state extracts domain column into a set."""
    from main import load_state
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("example.com|task-id-1|2026-04-01 09:00:00\n")
        f.write("test.co.uk|task-id-2|2026-04-01 09:00:01\n")
        f.name_copy = f.name
    try:
        result = load_state(f.name_copy)
        assert result == {"example.com", "test.co.uk"}
    finally:
        os.unlink(f.name_copy)


def test_load_state_skips_blank_lines():
    """load_state ignores empty/whitespace lines."""
    from main import load_state
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("example.com|task-id-1|2026-04-01 09:00:00\n")
        f.write("\n")
        f.write("  \n")
        f.write("test.co.uk|task-id-2|2026-04-01 09:00:01\n")
        f.name_copy = f.name
    try:
        result = load_state(f.name_copy)
        assert result == {"example.com", "test.co.uk"}
    finally:
        os.unlink(f.name_copy)


def test_save_batch_state_appends():
    """save_batch_state appends lines to file without overwriting."""
    from main import save_batch_state
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("existing.com|old-id|2026-04-01 09:00:00\n")
        f.name_copy = f.name
    try:
        entries = [
            ("new1.com", "task-id-new1"),
            ("new2.com", "task-id-new2"),
        ]
        save_batch_state(f.name_copy, entries)
        with open(f.name_copy) as fread:
            lines = fread.readlines()
        assert len(lines) == 3
        assert lines[0].startswith("existing.com|")
        assert lines[1].startswith("new1.com|task-id-new1|")
        assert lines[2].startswith("new2.com|task-id-new2|")
    finally:
        os.unlink(f.name_copy)


def test_load_input_parses_correctly():
    """load_input returns list of (domain, company_name) tuples."""
    from main import load_input
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("example.com|Example Corp\n")
        f.write("test.co.uk|Test Ltd\n")
        f.name_copy = f.name
    try:
        result = load_input(f.name_copy)
        assert result == [("example.com", "Example Corp"), ("test.co.uk", "Test Ltd")]
    finally:
        os.unlink(f.name_copy)


def test_load_input_skips_blank_lines():
    """load_input ignores empty lines."""
    from main import load_input
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("example.com|Example Corp\n")
        f.write("\n")
        f.write("test.co.uk|Test Ltd\n")
        f.name_copy = f.name
    try:
        result = load_input(f.name_copy)
        assert len(result) == 2
    finally:
        os.unlink(f.name_copy)


def test_load_input_strips_whitespace():
    """load_input strips leading/trailing whitespace from fields."""
    from main import load_input
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write("  example.com | Example Corp  \n")
        f.name_copy = f.name
    try:
        result = load_input(f.name_copy)
        assert result == [("example.com", "Example Corp")]
    finally:
        os.unlink(f.name_copy)


def test_filter_pending_dedup():
    """filter_pending removes domains already in state."""
    from main import filter_pending
    all_items = [
        ("a.com", "Company A"),
        ("b.com", "Company B"),
        ("c.com", "Company C"),
    ]
    state = {"a.com", "c.com"}
    result = filter_pending(all_items, state)
    assert result == [("b.com", "Company B")]


def test_filter_pending_empty_state():
    """filter_pending returns all items when state is empty."""
    from main import filter_pending
    all_items = [("a.com", "A"), ("b.com", "B")]
    result = filter_pending(all_items, set())
    assert result == all_items


def test_build_keyword():
    """build_keyword formats the LinkedIn search query."""
    from main import build_keyword
    result = build_keyword("Hiscock Gallery")
    assert result == '"linkedin.com/in/" "Hiscock Gallery"'


def test_classify_error_stop_codes():
    """STOP codes return 'stop'."""
    from main import classify_error, STOP_CODES
    for code in STOP_CODES:
        action, _ = classify_error(code)
        assert action == "stop", f"Expected 'stop' for code {code}"


def test_classify_error_retry_codes():
    """RETRY codes return 'retry' with correct wait time."""
    from main import classify_error, RETRY_CODES
    for code, expected_wait in RETRY_CODES.items():
        action, wait = classify_error(code)
        assert action == "retry", f"Expected 'retry' for code {code}"
        assert wait == expected_wait, f"Expected wait {expected_wait}s for code {code}"


def test_classify_error_success():
    """Success code 20000 returns 'ok'."""
    from main import classify_error
    action, _ = classify_error(20000)
    assert action == "ok"


def test_classify_error_unknown():
    """Unknown codes return 'stop' (safe default)."""
    from main import classify_error
    action, _ = classify_error(99999)
    assert action == "stop"
