"""Tests for Groq JSON repair, fallback policies, frustration escalation, and agent loop."""

from __future__ import annotations

import asyncio
from pathlib import Path

from agent.classifier import heuristic_classify
from agent.llm import GroqLLMClient, repair_and_parse_json
from agent.policies import evaluate_policy
from agent.support_agent import SupportAgent
from backend.config import Settings
from memory.hindsight_wrapper import LocalMemoryBackend
from memory.memory_service import MemoryService
from memory.schemas import ChatTurn, CustomerProfile, ExtractedFact, MemoryContextBundle, MemoryItem


def test_json_repair_handles_think_blocks_fences_and_trailing_commas() -> None:
    messy = """<think>Analyzing customer message carefully...</think>
    ```json
    {
      "issue_category": "xero_oauth_sync",
      "frustration": 4,
    }
    ```"""
    parsed = repair_and_parse_json(messy)
    assert parsed["issue_category"] == "xero_oauth_sync"
    assert parsed["frustration"] == 4


def test_frustration_and_failed_fix_policy() -> None:
    classification = heuristic_classify(
        "This is the third time Xero sync failed with XERO_AUTH_401! Ridiculous, I am blocked!!"
    )
    assert classification.frustration >= 4
    assert classification.integration == "Xero"

    bundle = MemoryContextBundle(
        personal_memories=[
            MemoryItem(
                id="m1",
                text="2026-11-18 Xero sync XERO_AUTH_401; Clear browser cache failed.",
                metadata={"fix_attempted": "Clear browser cache", "outcome": "failed", "sentiment_score": "4"},
            ),
            MemoryItem(
                id="m2",
                text="2026-11-25 Xero sync XERO_AUTH_401; OAuth2 offline_access worked.",
                metadata={"fix_attempted": "OAuth2 offline_access", "outcome": "worked", "sentiment_score": "2"},
            ),
        ],
        failed_fixes=["Clear browser cache"],
        worked_fixes=["OAuth2 offline_access"],
        sentiment_history=[4, 4],
        recurrence_count=2,
    )
    decision = evaluate_policy(classification=classification, memory_bundle=bundle, memory_enabled=True)
    assert decision.should_escalate is True
    assert "Clear browser cache" in decision.avoid_fixes
    assert "OAuth2 offline_access" in decision.preferred_fixes
    assert any("DO NOT suggest" in d for d in decision.directives)
    assert any("ESCALATION POLICY TRIGGERED" in d for d in decision.directives)


def test_agent_offline_fallback_never_crashes_and_respects_memory(tmp_path: Path) -> None:
    svc = MemoryService(LocalMemoryBackend(tmp_path / "m.json"))
    llm = GroqLLMClient(Settings(groq_api_key="", hindsight_api_key=""))
    agent = SupportAgent(svc, llm)
    priya = CustomerProfile(
        customer_id="priya",
        name="Priya Sharma",
        company="FinEdge",
        email="priya@finedge.in",
        plan="Growth",
        integrations=["Xero"],
    )

    async def run() -> None:
        await svc.retain_interaction(
            customer=priya,
            customer_message="Xero failing",
            agent_reply="Try clearing cache",
            facts=ExtractedFact(
                issue="Xero sync XERO_AUTH_401",
                product_area="integrations",
                integration="Xero",
                fix_attempted="Clear browser cache",
                outcome="failed",
                sentiment_score=4,
            ),
        )
        await svc.retain_interaction(
            customer=priya,
            customer_message="OAuth2 worked",
            agent_reply="Great",
            facts=ExtractedFact(
                issue="Xero sync XERO_AUTH_401",
                product_area="integrations",
                integration="Xero",
                fix_attempted="Re-authorize OAuth2 offline_access token",
                outcome="worked",
                sentiment_score=2,
                resolved=True,
            ),
        )
        res = await agent.respond(
            customer=priya,
            message="Xero sync is throwing XERO_AUTH_401 again! This is urgent.",
            history=[ChatTurn(role="customer", content="Hi")],
            memory_enabled=True,
        )
        assert res.model_used == "rule-based-fallback"
        assert "Clear browser cache" in res.avoided_fixes
        assert "Re-authorize OAuth2 offline_access token" in res.reply
        await svc.close()

    asyncio.run(run())
