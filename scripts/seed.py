"""Seed all CloudLedger customers and historical tickets into Hindsight memory banks."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import DATA_DIR, configure_logging  # noqa: E402
from memory.memory_service import MemoryService  # noqa: E402
from memory.schemas import CustomerProfile, ExtractedFact, TicketRecord  # noqa: E402


async def seed_all() -> dict[str, int]:
    """Load data/seed.json and retain every customer's history into isolated Hindsight banks."""
    configure_logging("INFO")
    seed_path = DATA_DIR / "seed.json"
    if not seed_path.exists():
        raise FileNotFoundError(f"Missing {seed_path}. Run scripts/generate_seed.py first.")

    payload = json.loads(seed_path.read_text(encoding="utf-8"))
    memory = MemoryService()
    await memory.ensure_global_bank()

    customers_seeded = 0
    memories_retained = 0
    global_retained = 0

    try:
        for entry in payload.get("customers", []):
            customer = CustomerProfile.model_validate(entry["profile"])
            tickets = [TicketRecord.model_validate(t) for t in entry.get("tickets", [])]
            await memory.ensure_customer_bank(customer)
            customers_seeded += 1

            if customer.is_new or not tickets:
                print(f"[seed] {customer.customer_id}: brand-new customer (empty bank)")
                continue

            for t in tickets:
                facts = ExtractedFact(
                    issue=t.issue,
                    product_area=t.product_area,
                    integration=t.integration,
                    error_codes=[t.error_code] if t.error_code else [],
                    fix_attempted=t.fix_attempted,
                    outcome=t.outcome,
                    sentiment_score=t.sentiment_score,
                    customer_preferences=t.preferences_noted,
                    promises_made=t.promises_made,
                    resolved=(t.outcome == "worked"),
                )
                retained = await memory.retain_interaction(
                    customer=customer,
                    customer_message=t.customer_message,
                    agent_reply=t.agent_reply,
                    facts=facts,
                    timestamp=t.timestamp,
                )
                memories_retained += len(retained)
                if t.outcome == "worked" and t.fix_attempted:
                    global_retained += 1

            await memory.refresh_reflection(customer.customer_id)
            print(
                f"[seed] {customer.customer_id}: retained {len(tickets)} tickets "
                f"(backend={memory.backend_mode})"
            )
    finally:
        await memory.close()

    return {
        "customers_seeded": customers_seeded,
        "memories_retained": memories_retained,
        "global_retained": global_retained,
    }


def main() -> int:
    stats = asyncio.run(seed_all())
    print(f"[seed] Complete: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
