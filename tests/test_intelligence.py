"""Unit and API integration tests for Phase 4 Advanced AI Intelligence."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from agent.intelligence import build_recommendations
from backend.api import create_app
from backend.config import GLOBAL_SOLUTIONS_BANK_ID, Settings
from backend.services import AppContainer, CustomerRegistry
from backend.ticket_store import TicketStore
from memory.hindsight_wrapper import LocalMemoryBackend
from memory.memory_service import MemoryService
from memory.schemas import SimilarItem


def _make_client(tmp_path: Path) -> tuple[TestClient, MemoryService]:
    svc = MemoryService(LocalMemoryBackend(tmp_path / "mem.json"))
    store = TicketStore(db_path=tmp_path / "tickets.db")
    settings = Settings(hindsight_api_key="", groq_api_key="", tickets_db_path=str(tmp_path / "tickets.db"))
    container = AppContainer(
        settings=settings,
        memory_service=svc,
        registry=CustomerRegistry(),
        ticket_store=store,
    )
    app = create_app(container=container)
    return TestClient(app), svc


def test_build_recommendations_distinguishes_proven_avoid_and_unknown() -> None:
    items = [
        SimilarItem(id="T1", source="ticket", title="Xero 401", fix_attempted="OAuth2 offline_access", outcome="worked", score=0.9),
        SimilarItem(id="T2", source="ticket", title="Xero 401", fix_attempted="OAuth2 offline_access", outcome="worked", score=0.8),
        SimilarItem(id="T3", source="ticket", title="Xero 401", fix_attempted="Clear browser cache", outcome="failed", score=0.7),
        SimilarItem(id="T4", source="personal_memory", title="Xero 401", fix_attempted="Check firewall", outcome="unknown", score=0.5),
    ]
    recs = build_recommendations(items)
    by_fix = {r.fix: r for r in recs}
    assert by_fix["OAuth2 offline_access"].status == "proven"
    assert by_fix["OAuth2 offline_access"].confidence == "high"
    assert by_fix["Clear browser cache"].status == "avoid"
    # Unknown must NOT be classified as proven or avoid
    assert by_fix["Check firewall"].status == "unverified"


def test_intelligence_endpoints_isolation_and_outcome_learning(tmp_path: Path) -> None:
    client, svc = _make_client(tmp_path)
    with client:
        # Unauthenticated -> 401
        assert client.get("/api/intelligence/root-causes").status_code == 401
        assert client.get("/api/tickets/CL-4012/similar").status_code == 401
        assert client.get("/api/tickets/CL-4012/escalation-risk").status_code == 401
        assert client.post("/api/tickets/CL-4012/copilot").status_code == 401

        priya_sess = client.post("/api/sessions", json={"customer_id": "priya_sharma"}).json()["session_id"]
        arjun_sess = client.post("/api/sessions", json={"customer_id": "arjun_mehta"}).json()["session_id"]

        # Create a ticket on Priya
        created = client.post(
            "/api/tickets",
            headers={"Authorization": f"Bearer {priya_sess}"},
            json={
                "subject": "Xero sync failing with XERO_AUTH_401",
                "description": "Blocked before GST filing! Repeated failure!!",
                "error_code": "XERO_AUTH_401",
                "priority": "critical",
            },
        )
        assert created.status_code == 201
        tid = created.json()["ticket"]["ticket_id"]

        # Cross-customer access -> 403
        assert client.get(f"/api/tickets/{tid}/similar", headers={"Authorization": f"Bearer {arjun_sess}"}).status_code == 403
        assert client.get(f"/api/tickets/{tid}/escalation-risk", headers={"Authorization": f"Bearer {arjun_sess}"}).status_code == 403
        assert client.post(f"/api/tickets/{tid}/copilot", headers={"Authorization": f"Bearer {arjun_sess}"}).status_code == 403

        # Similar items
        sim = client.get(f"/api/tickets/{tid}/similar", headers={"Authorization": f"Bearer {priya_sess}"})
        assert sim.status_code == 200
        assert len(sim.json()["similar_items"]) >= 1

        # Escalation risk (high/critical due to recurring Xero + critical priority)
        risk = client.get(f"/api/tickets/{tid}/escalation-risk", headers={"Authorization": f"Bearer {priya_sess}"})
        assert risk.status_code == 200
        assert risk.json()["risk_score"] >= 50
        assert risk.json()["risk_level"] in {"high", "critical"}
        assert isinstance(risk.json()["actual_escalated"], bool)

        # Copilot brief (advisory_only=True)
        cop = client.post(f"/api/tickets/{tid}/copilot", headers={"Authorization": f"Bearer {priya_sess}"})
        assert cop.status_code == 200
        assert cop.json()["advisory_only"] is True
        assert cop.json()["draft_reply"]

        # Root cause hypotheses
        rca = client.get("/api/intelligence/root-causes", headers={"Authorization": f"Bearer {priya_sess}"})
        assert rca.status_code == 200
        clusters = rca.json()["root_causes"]
        assert len(clusters) >= 1
        assert all(c["status"] == "hypothesis" for c in clusters)

        # Outcome-based learning hook: first PATCH syncs, duplicate PATCH does NOT re-sync
        p1 = client.patch(
            f"/api/tickets/{tid}",
            headers={"Authorization": f"Bearer {priya_sess}"},
            json={
                "status": "resolved",
                "outcome": "worked",
                "fix_attempted": "Re-authorize OAuth2 offline_access",
            },
        )
        assert p1.status_code == 200
        assert p1.json()["learning_synced"] is True

        p2 = client.patch(
            f"/api/tickets/{tid}",
            headers={"Authorization": f"Bearer {priya_sess}"},
            json={"assignee_id": "tier2-maya"},
        )
        assert p2.status_code == 200
        assert p2.json()["learning_synced"] is False

        # Ensure global bank received anonymized fix without Priya's name
        import asyncio

        global_items = asyncio.run(svc.backend.list_memories(GLOBAL_SOLUTIONS_BANK_ID))
        assert len(global_items) >= 1
        assert all("Priya" not in g.text for g in global_items)
