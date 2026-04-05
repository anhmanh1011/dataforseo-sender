# DataForSEO Sender Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Python CLI tool that batch-sends SERP queries to DataForSEO sandbox, tracks state to prevent duplicate sends, and handles errors with money-safety as the top priority.

**Architecture:** Single `main.py` file using `dataforseo-client` library. State tracked in append-only `state_export.txt`. Dedup via in-memory Set loaded at startup. Batches of 100, immediate flush after each.

**Tech Stack:** Python 3.10+, `dataforseo-client`, `python-dotenv`, `pytest`

---

## File Map

| File | Responsibility |
|------|---------------|
| `requirements.txt` | Dependencies |
| `.env.example` | Credential template |
| `.gitignore` | Ignore `.env`, `__pycache__`, `state_export.txt` |
| `main.py` | All logic: load state, load input, dedup, batch send, error handling, logging |
| `test_main.py` | Tests for safety-critical functions: dedup, state I/O, error classification |
| `input.txt` | User-provided input (not created by us) |

---

### Task 1: Project Scaffolding

**Files:**
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `.gitignore`

- [ ] **Step 1: Create `requirements.txt`**

```
dataforseo-client
python-dotenv
pytest
```

- [ ] **Step 2: Create `.env.example`**

```
DATAFORSEO_USERNAME=your_login_email
DATAFORSEO_PASSWORD=your_api_password
DATAFORSEO_BASE_URL=https://sandbox.dataforseo.com
```

Note: The `dataforseo-client` library accepts host without `/v3` — it appends API paths automatically.

- [ ] **Step 3: Create `.gitignore`**

```
.env
__pycache__/
*.pyc
state_export.txt
```

- [ ] **Step 4: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: All packages install successfully.

- [ ] **Step 5: Commit**

```bash
git add requirements.txt .env.example .gitignore
git commit -m "chore: project scaffolding with dependencies"
```

---

### Task 2: State Management — Tests First

**Files:**
- Create: `test_main.py`

- [ ] **Step 1: Write failing tests for `load_state` and `save_batch_state`**

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest test_main.py -v`
Expected: All 4 tests FAIL with `ImportError` (main.py doesn't exist yet).

- [ ] **Step 3: Commit failing tests**

```bash
git add test_main.py
git commit -m "test: add failing tests for state management"
```

---

### Task 3: State Management — Implementation

**Files:**
- Create: `main.py`

- [ ] **Step 1: Implement `load_state` and `save_batch_state`**

```python
import os
from datetime import datetime


BATCH_SIZE = 100
MAX_RETRIES = 3

STOP_CODES = {40100, 40104, 40200, 40203, 40204, 40205, 40206, 40207, 40210}
RETRY_CODES = {
    40202: 60,
    40209: 5,
    50000: 5,
    50301: 5,
    50303: 60,
}


def load_state(state_path: str) -> set[str]:
    if not os.path.exists(state_path):
        return set()
    domains = set()
    with open(state_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("|")
            if parts:
                domains.add(parts[0])
    return domains


def save_batch_state(state_path: str, entries: list[tuple[str, str]]) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(state_path, "a", encoding="utf-8") as f:
        for domain, task_id in entries:
            f.write(f"{domain}|{task_id}|{now}\n")
        f.flush()
        os.fsync(f.fileno())
```

Note: `os.fsync()` ensures data is flushed to disk — critical for crash safety.

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest test_main.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: implement state load/save with fsync flush"
```

---

### Task 4: Input Loading & Dedup — Tests First

**Files:**
- Modify: `test_main.py`

- [ ] **Step 1: Add failing tests for `load_input` and dedup filtering**

Append to `test_main.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify new tests fail**

Run: `pytest test_main.py -v`
Expected: New tests FAIL with `ImportError` for `load_input`, `filter_pending`, `build_keyword`. Previous 4 tests still PASS.

- [ ] **Step 3: Commit failing tests**

```bash
git add test_main.py
git commit -m "test: add failing tests for input loading and dedup"
```

---

### Task 5: Input Loading & Dedup — Implementation

**Files:**
- Modify: `main.py`

- [ ] **Step 1: Add `load_input`, `filter_pending`, `build_keyword` to `main.py`**

Add after `save_batch_state`:

```python
def load_input(input_path: str) -> list[tuple[str, str]]:
    items = []
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("|", 1)
            if len(parts) == 2:
                domain = parts[0].strip()
                company = parts[1].strip()
                items.append((domain, company))
    return items


def filter_pending(
    all_items: list[tuple[str, str]], state: set[str]
) -> list[tuple[str, str]]:
    return [(d, c) for d, c in all_items if d not in state]


def build_keyword(company_name: str) -> str:
    return f'"linkedin.com/in/" "{company_name}"'
```

- [ ] **Step 2: Run tests to verify all pass**

Run: `pytest test_main.py -v`
Expected: All 10 tests PASS.

- [ ] **Step 3: Commit**

```bash
git add main.py test_main.py
git commit -m "feat: implement input loading, dedup filtering, keyword builder"
```

---

### Task 6: Error Classification — Tests First

**Files:**
- Modify: `test_main.py`

- [ ] **Step 1: Add failing tests for `classify_error`**

Append to `test_main.py`:

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `pytest test_main.py::test_classify_error_stop_codes -v`
Expected: FAIL with `ImportError` for `classify_error`.

- [ ] **Step 3: Commit failing tests**

```bash
git add test_main.py
git commit -m "test: add failing tests for error classification"
```

---

### Task 7: Error Classification — Implementation

**Files:**
- Modify: `main.py`

- [ ] **Step 1: Add `classify_error` to `main.py`**

Add after `build_keyword`:

```python
def classify_error(status_code: int) -> tuple[str, int]:
    if status_code == 20000:
        return ("ok", 0)
    if status_code in STOP_CODES:
        return ("stop", 0)
    if status_code in RETRY_CODES:
        return ("retry", RETRY_CODES[status_code])
    return ("stop", 0)
```

- [ ] **Step 2: Run tests to verify all pass**

Run: `pytest test_main.py -v`
Expected: All 14 tests PASS.

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: implement error classification for DataForSEO status codes"
```

---

### Task 8: Batch Sending with Retry Logic

**Files:**
- Modify: `main.py`

- [ ] **Step 1: Add imports and `send_batch` function**

Add at the top of `main.py` with existing imports:

```python
import sys
import time

from dotenv import load_dotenv

from dataforseo_client import configuration as dfs_config
from dataforseo_client import api_client as dfs_api_provider
from dataforseo_client.api.serp_api import SerpApi
from dataforseo_client.models.serp_google_organic_task_post_request_info import (
    SerpGoogleOrganicTaskPostRequestInfo,
)
from dataforseo_client.rest import ApiException
```

Add after `classify_error`:

```python
def send_batch(
    serp_api: SerpApi,
    batch: list[tuple[str, str]],
    state_path: str,
    state_set: set[str],
) -> tuple[int, int]:
    """Send a batch of tasks. Returns (sent_ok, failed_count)."""
    tasks = [
        SerpGoogleOrganicTaskPostRequestInfo(
            keyword=build_keyword(company_name),
            tag=domain,
        )
        for domain, company_name in batch
    ]

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = serp_api.google_organic_task_post(tasks)
        except ApiException as e:
            print(f"  API exception (attempt {attempt}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES:
                time.sleep(5)
                continue
            return (0, len(batch))
        except Exception as e:
            print(f"  Network error (attempt {attempt}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES:
                time.sleep(5)
                continue
            return (0, len(batch))

        action, wait = classify_error(response.status_code)

        if action == "stop":
            print(
                f"  STOP: {response.status_code} - {response.status_message}"
            )
            raise SystemExit(
                f"Fatal API error {response.status_code}: {response.status_message}"
            )

        if action == "retry":
            print(
                f"  Retryable error {response.status_code} "
                f"(attempt {attempt}/{MAX_RETRIES}), waiting {wait}s..."
            )
            if attempt < MAX_RETRIES:
                time.sleep(wait)
                continue
            return (0, len(batch))

        break

    sent_ok = 0
    failed = 0
    entries_to_save = []

    for i, task in enumerate(response.tasks):
        domain = batch[i][0]
        if task.status_code == 20100:
            entries_to_save.append((domain, task.id))
            state_set.add(domain)
            sent_ok += 1
        else:
            print(
                f"  Task failed for {domain}: "
                f"{task.status_code} - {task.status_message}"
            )
            failed += 1

    if entries_to_save:
        save_batch_state(state_path, entries_to_save)

    return (sent_ok, failed)
```

Key design decisions:
- `tag=domain` is passed to each task so DataForSEO echoes it back — extra safety for matching
- `state_set` is updated in-memory AND on disk in the same call
- `SystemExit` raised on STOP errors — halts the entire program immediately
- `entries_to_save` collected first, then written in one `save_batch_state` call (single file open/flush)

- [ ] **Step 2: Verify syntax is correct**

Run: `python -c "import main"`
Expected: No syntax errors (may warn about missing .env, that's fine).

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: implement batch sending with retry and immediate state flush"
```

---

### Task 9: Main Entry Point

**Files:**
- Modify: `main.py`

- [ ] **Step 1: Add `main()` function and entry point**

Add at the bottom of `main.py`:

```python
def main():
    load_dotenv()

    username = os.environ.get("DATAFORSEO_USERNAME")
    password = os.environ.get("DATAFORSEO_PASSWORD")
    base_url = os.environ.get("DATAFORSEO_BASE_URL", "https://sandbox.dataforseo.com")

    if not username or not password:
        print("Error: DATAFORSEO_USERNAME and DATAFORSEO_PASSWORD must be set in .env")
        sys.exit(1)

    state_path = "state_export.txt"
    input_path = "input.txt"

    print(f"Loading state from {state_path}...")
    state = load_state(state_path)
    print(f"  {len(state)} domains already processed.")

    print(f"Loading input from {input_path}...")
    all_items = load_input(input_path)
    print(f"  {len(all_items)} domains total.")

    pending = filter_pending(all_items, state)
    skipped = len(all_items) - len(pending)
    print(f"  {len(pending)} new to process, {skipped} skipped (already sent).")

    if not pending:
        print("Nothing to do. All domains already processed.")
        return

    batches = [
        pending[i : i + BATCH_SIZE] for i in range(0, len(pending), BATCH_SIZE)
    ]
    total_batches = len(batches)

    configuration = dfs_config.Configuration(
        username=username,
        password=password,
        host=base_url,
    )

    total_sent = 0
    total_failed = 0

    with dfs_api_provider.ApiClient(configuration) as api_client:
        serp_api = SerpApi(api_client)

        for i, batch in enumerate(batches, 1):
            print(f"Batch {i}/{total_batches} ({len(batch)} tasks)...")
            try:
                sent, failed = send_batch(serp_api, batch, state_path, state)
                total_sent += sent
                total_failed += failed
                print(f"  Batch {i}/{total_batches}: sent {sent}, failed {failed}")
            except SystemExit as e:
                print(f"\n{e}")
                total_remaining = sum(len(b) for b in batches[i:])
                print(
                    f"\nSummary: Total: {len(all_items)} | "
                    f"Skipped (dedup): {skipped} | "
                    f"Sent: {total_sent} | "
                    f"Failed: {total_failed} | "
                    f"Remaining: {total_remaining}"
                )
                sys.exit(1)

    print(
        f"\nSummary: Total: {len(all_items)} | "
        f"Skipped (dedup): {skipped} | "
        f"Sent: {total_sent} | "
        f"Failed: {total_failed} | "
        f"Remaining: 0"
    )


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify the script loads without errors**

Run: `python -c "from main import main; print('OK')"`
Expected: Prints `OK` (requires .env to not be present to actually run main()).

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: add main entry point with batch loop and summary logging"
```

---

### Task 10: Sandbox Integration Test

**Files:**
- Create: `.env` (from `.env.example`, with real sandbox credentials)
- Create: `input.txt` (small test file)

- [ ] **Step 1: Create `.env` with sandbox credentials**

Copy `.env.example` to `.env` and fill in real DataForSEO sandbox credentials:

```
DATAFORSEO_USERNAME=your_real_email
DATAFORSEO_PASSWORD=your_real_password
DATAFORSEO_BASE_URL=https://sandbox.dataforseo.com
```

- [ ] **Step 2: Create a small `input.txt` for testing**

```
hiscockgallery.co.uk|Hiscock Gallery
peopleprofiling.co.uk|People Profiling
brandcrafters.org|Brand Crafters
```

- [ ] **Step 3: Run the tool**

Run: `python main.py`

Expected output (approximately):
```
Loading state from state_export.txt...
  0 domains already processed.
Loading input from input.txt...
  3 domains total.
  3 new to process, 0 skipped (already sent).
Batch 1/1 (3 tasks)...
  Batch 1/1: sent 3, failed 0

Summary: Total: 3 | Skipped (dedup): 0 | Sent: 3 | Failed: 0 | Remaining: 0
```

- [ ] **Step 4: Verify `state_export.txt` was created**

Run: `cat state_export.txt`
Expected: 3 lines in format `domain|task_id|timestamp`.

- [ ] **Step 5: Run again to verify dedup works**

Run: `python main.py`

Expected output:
```
Loading state from state_export.txt...
  3 domains already processed.
Loading input from input.txt...
  3 domains total.
  0 new to process, 3 skipped (already sent).
Nothing to do. All domains already processed.
```

No new API calls made. No money spent.

- [ ] **Step 6: Run all tests one final time**

Run: `pytest test_main.py -v`
Expected: All 14 tests PASS.

- [ ] **Step 7: Commit**

```bash
git add main.py test_main.py
git commit -m "test: verify sandbox integration and dedup safety"
```
