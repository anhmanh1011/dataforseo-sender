import os
import sys
import time
from datetime import datetime

from dotenv import load_dotenv

from dataforseo_client import configuration as dfs_config
from dataforseo_client import api_client as dfs_api_provider
from dataforseo_client.api.serp_api import SerpApi
from dataforseo_client.models.serp_google_organic_task_post_request_info import (
    SerpGoogleOrganicTaskPostRequestInfo,
)
from dataforseo_client.rest import ApiException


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


def classify_error(status_code: int) -> tuple[str, int]:
    if status_code == 20000:
        return ("ok", 0)
    if status_code in STOP_CODES:
        return ("stop", 0)
    if status_code in RETRY_CODES:
        return ("retry", RETRY_CODES[status_code])
    return ("stop", 0)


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
