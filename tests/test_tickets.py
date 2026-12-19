"""Unit and API integration tests for Phase 3 Smart Ticket Management."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.config import Settings
from backend.services import AppContainer, CustomerRegistry
from backend.ticket_store import InvalidTransitionError, TicketConflictError, TicketStore
from memory.hindsight_wrapper import LocalMemoryBackend
from memory.memory_service import MemoryService


def _make_client(tmp_path: Path) -> TestClient:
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
    return TestClient(app)


def test_ticket_store_seed_idempotent_and_transitions(tmp_path: Path) -> None:
    store = TicketStore(db_path=tmp_path / "t.db")
    priya_tickets = store.list_tickets(customer_id="priya_sharma")
    assert len(priya_tickets) == 6
    # Calling seed_if_empty again must be a no-op
    assert store.seed_if_empty() == 0

    created = store.create_ticket(
        customer_id="rohan_kapoor",
        subject="Stripe webhook 409 duplicate charges",
        description="Seeing duplicate charges on checkout retries.",
        integration="Stripe",
        error_code="STRIPE_WH_409",
        priority="high",
    )
    assert created.status == "open"
    assert created.version == 1
    assert created.sla_due_at is not None

    updated = store.update_ticket(
        ticket_id=created.ticket_id,
        updates={"status": "closed", "outcome": "worked", "assignee_id": "tier2-maya"},
        actor_id="agent-test",
        expected_version=1,
    )
    assert updated is not None
    assert updated.status == "closed"
    assert updated.resolved_at is not None
    assert updated.version == 2

    # Invalid transition: closed -> resolved
    try:
        store.update_ticket(ticket_id=created.ticket_id, updates={"status": "resolved"})
        raise AssertionError("Expected InvalidTransitionError")
    except InvalidTransitionError:
        pass

    # Optimistic locking conflict: stale expected_version
    try:
        store.update_ticket(
            ticket_id=created.ticket_id,
            updates={"priority": "critical"},
            expected_version=1,
        )
        raise AssertionError("Expected TicketConflictError")
    except TicketConflictError:
        pass

    events = store.list_events(created.ticket_id)
    assert len(events) == 2
    assert events[0].event_type == "created"


def test_tickets_api_crud_isolation_and_summarize(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Unauthenticated -> 401
        assert client.get("/api/tickets").status_code == 401
        assert client.post("/api/tickets", json={"subject": "Hi there", "description": "Need help"}).status_code == 401

        priya_sess = client.post("/api/sessions", json={"customer_id": "priya_sharma"}).json()["session_id"]
        arjun_sess = client.post("/api/sessions", json={"customer_id": "arjun_mehta"}).json()["session_id"]

        # List Priya's seeded tickets
        lst = client.get("/api/tickets", headers={"Authorization": f"Bearer {priya_sess}"})
        assert lst.status_code == 200
        assert len(lst.json()["tickets"]) == 6

        # Create ticket with AI heuristic classification
        create_res = client.post(
            "/api/tickets",
            headers={"Authorization": f"Bearer {priya_sess}"},
            json={
                "subject": "Xero sync failing again with XERO_AUTH_401",
                "description": "This is urgent and blocked before GST filing!!",
                "error_code": "XERO_AUTH_401",
            },
        )
        assert create_res.status_code == 201
        ticket = create_res.json()["ticket"]
        tid = ticket["ticket_id"]
        assert ticket["integration"] == "Xero"
        assert ticket["status"] == "open"
        assert ticket["priority"] in {"high", "critical"}

        # Cross-customer access -> 403
        assert client.get(f"/api/tickets/{tid}", headers={"Authorization": f"Bearer {arjun_sess}"}).status_code == 403
        assert (
            client.patch(
                f"/api/tickets/{tid}",
                headers={"Authorization": f"Bearer {arjun_sess}"},
                json={"status": "closed"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/tickets/{tid}/summarize",
                headers={"Authorization": f"Bearer {arjun_sess}"},
            ).status_code
            == 403
        )

        # Update status, priority, assignee, outcome
        patch_res = client.patch(
            f"/api/tickets/{tid}",
            headers={"Authorization": f"Bearer {priya_sess}"},
            json={
                "status": "resolved",
                "priority": "critical",
                "assignee_id": "tier2-maya",
                "outcome": "worked",
                "fix_attempted": "Re-authorize OAuth2 offline_access",
                "expected_version": ticket["version"],
            },
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()["ticket"]
        assert updated["status"] == "resolved"
        assert updated["assignee_id"] == "tier2-maya"
        assert updated["version"] == 2

        # Stale version -> 409 Conflict
        stale = client.patch(
            f"/api/tickets/{tid}",
            headers={"Authorization": f"Bearer {priya_sess}"},
            json={"priority": "low", "expected_version": 1},
        )
        assert stale.status_code == 409

        # Summarize -> 200 and persisted
        sum_res = client.post(
            f"/api/tickets/{tid}/summarize",
            headers={"Authorization": f"Bearer {priya_sess}"},
        )
        assert sum_res.status_code == 200
        assert sum_res.json()["ai_summary"]

        # Events audit log
        ev_res = client.get(
            f"/api/tickets/{tid}/events",
            headers={"Authorization": f"Bearer {priya_sess}"},
        )
        assert ev_res.status_code == 200
        assert len(ev_res.json()["events"]) >= 3

        # Search & filter
        filt = client.get(
            "/api/tickets",
            params={"status_filter": "resolved", "search": "offline_access"},
            headers={"Authorization": f"Bearer {priya_sess}"},
        )
        assert filt.status_code == 200
        assert any(t["ticket_id"] == tid for t in filt.json()["tickets"])

        # Unknown ticket -> 404
        assert (
            client.get(
                "/api/tickets/CL-DOESNOTEXIST",
                headers={"Authorization": f"Bearer {priya_sess}"},
            ).status_code
            == 404
        )
