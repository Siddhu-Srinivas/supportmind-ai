"""Smoke test verifying Hindsight Python client (hindsight-client 1.3.2) API.

Tests create_bank, retain, recall, and reflect against Hindsight Cloud
when HINDSIGHT_API_KEY is configured, or runs an offline contract check
with --offline so CI/sandbox environments can verify client wiring.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from dotenv import load_dotenv
from hindsight_client import Hindsight


def run_live_smoke_test(base_url: str, api_key: str) -> None:
    """Retain one memory, recall it, and reflect on the test bank."""
    bank_id = "supportmind-smoke-test"
    print(f"[smoke] Connecting to Hindsight at {base_url} ...")
    with Hindsight(base_url=base_url, api_key=api_key, timeout=20.0) as client:
        profile = client.create_bank(
            bank_id=bank_id,
            name="SupportMind Smoke Test Bank",
            reflect_mission="Synthesize customer support context and preferences.",
        )
        print(f"[smoke] Bank ready: {profile.bank_id}")

        retain_res = client.retain(
            bank_id=bank_id,
            content=(
                "Customer Priya Sharma at FinEdge Logistics reported CloudLedger "
                "Xero invoice sync failing with error XERO_AUTH_401 on 2026-12-03. "
                "Clearing browser cache did not fix it; re-authorizing OAuth2 token succeeded."
            ),
            context="support_ticket",
            metadata={"customer_id": "cust_priya", "issue": "xero_sync"},
            tags=["smoke-test", "xero"],
        )
        print(f"[smoke] Retain success={retain_res.success}, items_count={retain_res.items_count}")

        recall_res = client.recall(
            bank_id=bank_id,
            query="Why did Priya's Xero invoice sync fail and what fixed it?",
            budget="mid",
        )
        print(f"[smoke] Recall returned {len(recall_res.results)} memories:")
        for item in recall_res.results:
            score = item.scores.final if item.scores else None
            print(f"  - [{item.type}] (score={score}) {item.text}")

        reflect_res = client.reflect(
            bank_id=bank_id,
            query="What integration does Priya use and which fix should we avoid repeating?",
            budget="low",
        )
        print(f"[smoke] Reflect output:\n{reflect_res.text}")


def run_offline_contract_check() -> None:
    """Verify hindsight_client signatures and instantiation without network access."""
    client = Hindsight(base_url="https://api.hindsight.vectorize.io", api_key="dry-run-key")
    for method in ("create_bank", "acreate_bank", "retain", "aretain", "recall", "arecall", "reflect", "areflect", "list_memories", "alist_memories"):
        assert hasattr(client, method), f"Missing expected method: {method}"
    print("[smoke] Offline contract check passed: all Hindsight methods verified on hindsight-client.")
    asyncio.run(client.aclose())


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Hindsight Python client smoke test")
    parser.add_argument("--offline", action="store_true", help="Verify client contract without network calls")
    args = parser.parse_args()

    if args.offline:
        run_offline_contract_check()
        return 0

    api_key = os.getenv("HINDSIGHT_API_KEY", "").strip()
    base_url = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io").strip()
    if not api_key or api_key == "your_hindsight_api_key_here":
        print(
            "[smoke] HINDSIGHT_API_KEY not set in .env. "
            "Running offline contract check instead (pass real keys in .env for live cloud test).",
            file=sys.stderr,
        )
        run_offline_contract_check()
        return 0

    run_live_smoke_test(base_url=base_url, api_key=api_key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
