import logging
import os
import sys
from datetime import datetime

from dotenv import load_dotenv

from dataforseo_client import configuration as dfs_config
from dataforseo_client import api_client as dfs_api_provider
from dataforseo_client.api.serp_api import SerpApi
from dataforseo_client.models.serp_google_organic_task_post_request_info import (
    SerpGoogleOrganicTaskPostRequestInfo,
)
from dataforseo_client.rest import ApiException

# Patch: library's to_dict() sends None fields which the API rejects.
_original_to_dict = SerpGoogleOrganicTaskPostRequestInfo.to_dict

def _to_dict_exclude_none(self):
    return {k: v for k, v in _original_to_dict(self).items() if v is not None}

SerpGoogleOrganicTaskPostRequestInfo.to_dict = _to_dict_exclude_none


BATCH_SIZE = 100

STOP_CODES = {40100, 40104, 40200, 40203, 40204, 40205, 40206, 40207, 40210}

log = logging.getLogger("dataforseo-sender")


def setup_logging():
    log.setLevel(logging.DEBUG)
    # Console: INFO level
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(console)
    # File: DEBUG level with full detail
    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_handler = logging.FileHandler(f"dataforseo_{now}.log", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    )
    log.addHandler(file_handler)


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
    return ("stop", 0)


def send_batch(
    serp_api: SerpApi,
    batch: list[tuple[str, str]],
    state_path: str,
    state_set: set[str],
    postback_url: str | None = None,
) -> tuple[int, int]:
    """Send a batch of tasks. Returns (sent_ok, failed_count)."""
    task_kwargs = {}
    if postback_url:
        task_kwargs["postback_url"] = postback_url
        task_kwargs["postback_data"] = "regular"

    tasks = [
        SerpGoogleOrganicTaskPostRequestInfo(
            keyword=build_keyword(company_name),
            tag=domain,
            language_code="en",
            location_code=2840,
            **task_kwargs,
        )
        for domain, company_name in batch
    ]

    try:
        response = serp_api.google_organic_task_post(tasks)
    except ApiException as e:
        log.error("API exception: status=%s reason=%s body=%s", e.status, e.reason, e.body)
        raise SystemExit(f"API error HTTP {e.status}: {e.reason}")
    except Exception as e:
        log.error("Network error: %s", e)
        raise SystemExit(f"Network error: {e}")

    log.debug(
        "Response: status_code=%s status_message=%s tasks_count=%s tasks_error=%s",
        response.status_code, response.status_message,
        response.tasks_count, response.tasks_error,
    )

    action, _ = classify_error(response.status_code)
    if action == "stop":
        log.error(
            "STOP response: %s - %s", response.status_code, response.status_message
        )
        raise SystemExit(
            f"Fatal API error {response.status_code}: {response.status_message}"
        )

    sent_ok = 0
    failed = 0
    entries_to_save = []

    for i, task in enumerate(response.tasks):
        domain = batch[i][0]
        log.debug(
            "Task [%s]: status_code=%s status_message=%s id=%s",
            domain, task.status_code, task.status_message, task.id,
        )
        if task.status_code == 20100:
            entries_to_save.append((domain, task.id))
            state_set.add(domain)
            sent_ok += 1
        else:
            log.warning(
                "Task FAILED [%s]: %s - %s", domain, task.status_code, task.status_message
            )
            failed += 1
            if task.status_code in STOP_CODES:
                if entries_to_save:
                    save_batch_state(state_path, entries_to_save)
                log.error(
                    "STOP at task level: %s - %s", task.status_code, task.status_message
                )
                raise SystemExit(
                    f"Fatal task error {task.status_code}: {task.status_message}"
                )

    if entries_to_save:
        save_batch_state(state_path, entries_to_save)

    return (sent_ok, failed)


def main():
    load_dotenv()
    setup_logging()

    username = os.environ.get("DATAFORSEO_USERNAME")
    password = os.environ.get("DATAFORSEO_PASSWORD")
    base_url = os.environ.get("DATAFORSEO_BASE_URL", "https://sandbox.dataforseo.com")
    postback_url = os.environ.get("POSTBACK_URL")

    if not username or not password:
        log.error("DATAFORSEO_USERNAME and DATAFORSEO_PASSWORD must be set in .env")
        sys.exit(1)

    is_sandbox = "sandbox" in base_url
    if is_sandbox:
        state_path = "state_sandbox.txt"
        log.info("=== SANDBOX MODE ===")
    else:
        state_path = "state_export.txt"
        log.info("=== PRODUCTION MODE (real money!) ===")
    input_path = "input.txt"

    log.info("Loading state from %s...", state_path)
    state = load_state(state_path)
    log.info("  %d domains already processed.", len(state))

    log.info("Loading input from %s...", input_path)
    all_items = load_input(input_path)
    log.info("  %d domains total.", len(all_items))

    pending = filter_pending(all_items, state)
    skipped = len(all_items) - len(pending)
    log.info("  %d new to process, %d skipped (already sent).", len(pending), skipped)

    if not pending:
        log.info("Nothing to do. All domains already processed.")
        return

    max_batches = int(os.environ.get("MAX_BATCHES", "0")) or None
    batches = [
        pending[i : i + BATCH_SIZE] for i in range(0, len(pending), BATCH_SIZE)
    ]
    if max_batches:
        batches = batches[:max_batches]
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
            log.info("Batch %d/%d (%d tasks)...", i, total_batches, len(batch))
            try:
                sent, failed = send_batch(serp_api, batch, state_path, state, postback_url)
                total_sent += sent
                total_failed += failed
                log.info("  Batch %d/%d: sent %d, failed %d", i, total_batches, sent, failed)
            except SystemExit as e:
                log.error("STOPPED: %s", e)
                total_remaining = sum(len(b) for b in batches[i:])
                log.info(
                    "Summary: Total: %d | Skipped (dedup): %d | "
                    "Sent: %d | Failed: %d | Remaining: %d",
                    len(all_items), skipped, total_sent, total_failed, total_remaining,
                )
                sys.exit(1)

    log.info(
        "Summary: Total: %d | Skipped (dedup): %d | "
        "Sent: %d | Failed: %d | Remaining: 0",
        len(all_items), skipped, total_sent, total_failed,
    )


if __name__ == "__main__":
    main()
