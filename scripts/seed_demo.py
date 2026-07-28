"""One-command demo seed for an e-commerce support tenant.

Signs up a demo tenant, uploads a small e-commerce knowledge base, then runs
one confident question (answered) and one off-topic question (escalated) so you
can see both paths without writing any curl. Prints the tenant's bearer token
for further manual calls.

    python scripts/seed_demo.py --base-url http://localhost:8000
"""
from __future__ import annotations

import argparse
import json
import urllib.request

KB = [
    ("Shipping",
     "Shipping policy: standard shipping takes 3 to 5 business days and is free "
     "over 50 euros. Express shipping arrives the next business day for 9.99 euros. "
     "We ship across the EU."),
    ("Returns",
     "Return policy: items can be returned within 30 days of delivery for a full "
     "refund. Sale items are final and cannot be returned. Refunds are issued to "
     "the original payment method within 14 days."),
    ("Warranty",
     "Warranty: all electronics carry a 2-year EU warranty covering manufacturing "
     "defects. To open a warranty claim you need your order number and a photo of "
     "the defect."),
]


def _post(base_url: str, path: str, payload: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode()
    req = urllib.request.Request(base_url + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - local demo target
        return json.loads(resp.read())


def main(base_url: str) -> None:
    tenant = _post(base_url, "/tenants/signup",
                   {"name": "Demo E-Commerce", "escalation_threshold": 0.3})
    token = tenant["access_token"]
    print(f"tenant_id: {tenant['tenant_id']}")
    print(f"token:     {token}\n")

    for title, content in KB:
        out = _post(base_url, "/documents", {"title": title, "content": content}, token=token)
        print(f"ingested '{title}' -> {out['chunk_count']} chunk(s)")

    print("\n--- confident question (expect: answer) ---")
    print(json.dumps(_post(base_url, "/chat",
          {"message": "How many days do I have to return an item for a refund?",
           "end_user_ref": "demo-customer"}, token=token), indent=2))

    print("\n--- off-topic question (expect: escalate) ---")
    print(json.dumps(_post(base_url, "/chat",
          {"message": "Do you sell live tropical fish and what do they eat?",
           "end_user_ref": "demo-customer"}, token=token), indent=2))

    print("\n--- usage dashboard ---")
    print(json.dumps(_get(base_url, "/usage", token), indent=2))


def _get(base_url: str, path: str, token: str) -> dict:
    req = urllib.request.Request(base_url + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - local demo target
        return json.loads(resp.read())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    main(parser.parse_args().base_url)
