"""Tests for Hindsight memory round-trip, persistence across reloads, and fix-effectiveness."""

from __future__ import annotations

import asyncio
from pathlib import Path

from memory.hindsight_wrapper import LocalMemoryBackend
from memory.memory_service import MemoryService
from memory.schemas import CustomerProfile, ExtractedFact


def test_retain_recall_roundtrip_and_persistence(tmp_path: Path) -> None:
    store_file = tmp_path / "memory.json"
    customer = CustomerProfile(
        customer_id="priya_test",
        name="Priya Sharma",
        company="FinEdge Logistics",
        email="priya@finedge.in",
        plan="Growth",
        integrations=["Xero"],
    )

    async def write_phase() -> None:
        svc = MemoryService(LocalMemoryBackend(store_file))
        await svc.retain_interaction(
            customer=customer,
            customer_message="Xero sync failing with XERO_AUTH_401",
            agent_reply="Re-authorize OAuth2 offline_access token.",
            facts=ExtractedFact(
                issue="Xero sync failing with XERO_AUTH_401",
                product_area="integrations",
                integration="Xero",
                error_codes=["XERO_AUTH_401"],
                fix_attempted="Clear browser cache",
                outcome="failed",
                sentiment_score=4,
                customer_preferences=["prefers concise steps"],
                resolved=False,
            ),
            timestamp="2026-12-03T10:00:00Z",
        )
        await svc.retain_interaction(
            customer=customer,
            customer_message="Re-authorizing OAuth2 offline_access fixed it!",
            agent_reply="Noted that OAuth2 offline_access worked.",
            facts=ExtractedFact(
                issue="Xero sync XERO_AUTH_401",
                product_area="integrations",
                integration="Xero",
                error_codes=["XERO_AUTH_401"],
                fix_attempted="Re-authorize OAuth2 offline_access token",
                outcome="worked",
                sentiment_score=2,
                resolved=True,
            ),
            timestamp="2026-12-04T10:00:00Z",
        )
        await svc.close()

    asyncio.run(write_phase())

    # Simulate server restart by creating a brand new MemoryService pointing at the same store
    async def read_phase() -> None:
        svc2 = MemoryService(LocalMemoryBackend(store_file))
        bundle = await svc2.recall_context("priya_test", "Xero sync XERO_AUTH_401")
        assert len(bundle.personal_memories) >= 2
        assert "Clear browser cache" in bundle.failed_fixes
        assert "Re-authorize OAuth2 offline_access token" in bundle.worked_fixes
        assert bundle.reflection_summary is not None
        timeline = await svc2.get_sentiment_timeline("priya_test")
        assert [p.score for p in timeline] == [4, 2]
        stats = await svc2.get_fix_effectiveness("priya_test")
        assert any(s.fix_name == "Re-authorize OAuth2 offline_access token" and s.success_rate == 1.0 for s in stats)
        await svc2.close()

    asyncio.run(read_phase())
