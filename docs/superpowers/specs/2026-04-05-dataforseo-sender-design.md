# DataForSEO Sender — Design Spec

## Purpose

Python CLI tool that reads company domains from `input.txt`, sends batch SERP queries to DataForSEO to find LinkedIn profiles, and tracks sent tasks in `state_export.txt` to prevent duplicate (costly) submissions.

## Input/Output

### Input: `input.txt`
```
domain|company_name
hiscockgallery.co.uk|Hiscock Gallery
peopleprofiling.co.uk|People Profiling
```

### Query sent to DataForSEO
```
"linkedin.com/in/" "{company_name}"
```
Only `keyword` field is sent — no `location_name` or `language_code`.

### State: `state_export.txt`
```
domain|task_id|timestamp
hiscockgallery.co.uk|04010556-9950-0066-0000-9144725c050a|2026-04-01 09:56:52
```
- Append-only file
- Used for deduplication: if domain exists here, skip it
- Written immediately after each successful batch — never deferred

## Architecture

Single file `main.py` using the official `dataforseo-client` library.

### Project Structure
```
dataforseo-sender/
├── .env                 # credentials (gitignored)
├── .env.example         # template
├── input.txt            # domain|company_name
├── state_export.txt     # domain|task_id|timestamp (auto-generated)
├── main.py              # all logic
└── requirements.txt     # dataforseo-client, python-dotenv
```

### Configuration
- `.env` file with `python-dotenv`:
  - `DATAFORSEO_USERNAME` — API login
  - `DATAFORSEO_PASSWORD` — API password
  - `DATAFORSEO_BASE_URL` — `https://sandbox.dataforseo.com/v3` (sandbox) or `https://api.dataforseo.com/v3` (production)
- Hardcoded constants:
  - `BATCH_SIZE = 100` (DataForSEO max per request)
  - `MAX_RETRIES = 3`

## Core Flow

1. Load `.env` → credentials + base_url
2. Load `state_export.txt` → `Set[domain]` for O(1) dedup lookup
3. Load `input.txt` → `List[(domain, company_name)]`
4. Filter: `pending = input - state`
5. Chunk `pending` into batches of 100
6. For each batch:
   - Build `SerpTaskRequestInfo` per task (keyword only)
   - Send via `SerpApi.google_organic_task_post()`
   - Handle response (see Error Handling below)
   - For each task with `status_code == 20100`: append `domain|task_id|timestamp` to `state_export.txt`
   - Flush file immediately — before processing next batch
   - Log batch progress
7. Print summary

## Error Handling

### Response-level errors — STOP immediately (no point continuing):

| Code | Message |
|------|---------|
| 40100 | Not authorized |
| 40104 | Account not verified |
| 40200 | Payment Required |
| 40203 | Cost limit exceeded |
| 40204 | Access denied (subscription) |
| 40205 | Duplicate task limit/hour exceeded |
| 40206 | Duplicate task limit/day exceeded |
| 40207 | IP not whitelisted |
| 40210 | Insufficient Funds |

### Response-level errors — PAUSE + RETRY (max 3 attempts):

| Code | Message | Wait |
|------|---------|------|
| 40202 | Rate limit exceeded | 60s |
| 40209 | Too many simultaneous queries | 5s |
| 50000 | Internal Error | 5s |
| 50301 | 3rd party unavailable | 5s |
| 50303 | Update in progress | 60s |

### Task-level handling (per task within successful batch):

| Code | Action |
|------|--------|
| 20100 | Task Created → write to state |
| Any other | Log warning, do NOT write to state → auto-retry on next run |

### Network/exception errors:
- Catch exceptions from the API client
- Retry up to MAX_RETRIES with 5s delay
- If exhausted → STOP, log remaining count

## Safety Guarantees

1. **No duplicate sends**: domain checked against `state_export.txt` Set before sending
2. **Immediate state persistence**: `state_export.txt` flushed after every successful batch, before next batch
3. **Crash recovery**: re-run picks up where it left off — only unsent domains are pending
4. **Accounting invariant**: `total_input = skipped_dedup + sent_ok + failed + remaining`
5. **Stop on money errors**: any funds/auth/limit error halts immediately

## Logging (verbose per batch)

```
Loading state... 5000 domains already processed.
Loading input... 6000 domains total, 1000 new to process.
Batch 1/10: sent 100, failed 0
Batch 2/10: sent 100, failed 0
Batch 3/10: API error 40210 - Insufficient Funds. Stopping.
Summary: Total: 6000 | Skipped (dedup): 5000 | Sent: 200 | Failed: 0 | Remaining: 800
```

## Switching to Production

Change one line in `.env`:
```
DATAFORSEO_BASE_URL=https://api.dataforseo.com/v3
```
