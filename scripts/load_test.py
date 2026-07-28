"""Concurrent multi-tenant load test.

Spins up 3 tenants, each with its OWN secret document, then fires interleaved
queries from all three at once. Asserts two things that a single-user demo
cannot:

1. **Isolation under concurrency** — no tenant ever sees another tenant's secret
   in an answer, even while requests race.
2. **Throughput** — prints requests/sec so you have a number to quote.

Run against a live server:
    python scripts/load_test.py --base-url http://localhost:8000 --rounds 25
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed


def _post(base_url: str, path: str, payload: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        base_url + path, data=json.dumps(payload).encode(), headers=headers
    )
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - local test target
        return json.loads(resp.read())


def setup_tenants(base_url: str) -> list[dict]:
    """Three tenants, each with a unique secret only it should ever surface."""
    tenants = [
        {"name": "acme", "secret_word": "ALPHA9000",
         "doc": "Acme premium plan costs 99 euros and the secret perk code is ALPHA9000."},
        {"name": "globex", "secret_word": "BRAVO7777",
         "doc": "Globex refunds take 14 days; the priority queue code is BRAVO7777."},
        {"name": "initech", "secret_word": "CHARLIE42",
         "doc": "Initech support hours are 9-18 CET; the VIP escalation code is CHARLIE42."},
    ]
    for t in tenants:
        s = _post(base_url, "/tenants/signup", {"name": t["name"], "escalation_threshold": 0.05})
        t["tenant_id"] = s["tenant_id"]
        t["token"] = s["access_token"]
        _post(base_url, "/documents", {"title": "kb", "content": t["doc"]}, token=t["token"])
    return tenants


def run(base_url: str, rounds: int) -> None:
    tenants = setup_tenants(base_url)
    other_secrets = {
        t["tenant_id"]: [x["secret_word"] for x in tenants if x is not t] for t in tenants
    }

    def one_query(t: dict) -> tuple[bool, float]:
        start = time.perf_counter()
        out = _post(base_url, "/chat",
                    {"message": "What is the secret perk or code?", "end_user_ref": "loadtest"},
                    token=t["token"])
        elapsed = time.perf_counter() - start
        # Isolation assertion: this tenant's answer must contain NO other secret.
        leaked = any(sec in out.get("answer", "") for sec in other_secrets[t["tenant_id"]])
        return (not leaked, elapsed)

    total, leaks, latencies = 0, 0, []
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(one_query, t) for _ in range(rounds) for t in tenants]
        for f in as_completed(futures):
            ok, elapsed = f.result()
            total += 1
            latencies.append(elapsed)
            if not ok:
                leaks += 1
    wall = time.perf_counter() - start

    print(f"requests:        {total}")
    print(f"cross-tenant leaks: {leaks}")
    print(f"throughput:      {total / wall:.1f} req/s")
    print(f"avg latency:     {1000 * sum(latencies) / len(latencies):.1f} ms")
    if leaks:
        raise SystemExit(f"FAIL: {leaks} cross-tenant leak(s) detected under concurrency")
    print("PASS: no cross-tenant leakage under concurrent load")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--rounds", type=int, default=25)
    args = parser.parse_args()
    run(args.base_url, args.rounds)
