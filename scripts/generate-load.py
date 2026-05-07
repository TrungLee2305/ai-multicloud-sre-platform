"""Generate synthetic load for testing observability and AI agents."""

from __future__ import annotations

import argparse
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests


def make_request(url: str, endpoint: str, add_error: bool = False) -> dict:
    target = f"{url}{endpoint}"
    headers = {"X-Load-Test": "true"}
    try:
        if add_error:
            resp = requests.get(f"{url}/nonexistent-{random.randint(0,99)}", headers=headers, timeout=5)
        else:
            resp = requests.get(target, headers=headers, timeout=5)
        return {"status": resp.status_code, "latency": resp.elapsed.total_seconds()}
    except requests.exceptions.RequestException as e:
        return {"status": 0, "error": str(e)}


def run_load(
    base_url: str,
    rps: int = 10,
    duration_seconds: int = 60,
    error_rate: float = 0.02,
    endpoints: list[str] | None = None,
):
    endpoints = endpoints or ["/health", "/api/v1/items", "/api/v1/orders"]
    interval = 1.0 / rps
    end_time = time.time() + duration_seconds

    total = 0
    errors = 0

    print(f"Load test: {rps} RPS for {duration_seconds}s → {base_url}")
    print(f"Error injection: {error_rate*100:.1f}%")

    with ThreadPoolExecutor(max_workers=min(rps * 2, 50)) as pool:
        futures = []
        while time.time() < end_time:
            endpoint = random.choice(endpoints)
            add_error = random.random() < error_rate
            futures.append(pool.submit(make_request, base_url, endpoint, add_error))
            total += 1
            time.sleep(interval)

        for f in as_completed(futures):
            result = f.result()
            if result.get("status", 0) >= 500 or result.get("status", 0) == 0:
                errors += 1

    print(f"\nDone. {total} requests, {errors} errors ({errors/total*100:.1f}%)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True, help="Base URL e.g. http://api-service.staging")
    parser.add_argument("--rps", type=int, default=10)
    parser.add_argument("--duration", type=int, default=60, help="Seconds")
    parser.add_argument("--error-rate", type=float, default=0.02)
    args = parser.parse_args()

    run_load(args.url, args.rps, args.duration, args.error_rate)
