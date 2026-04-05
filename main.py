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
