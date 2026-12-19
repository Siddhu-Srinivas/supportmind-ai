"""End-to-end FastAPI API integration tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.config import Settings
from backend.services import AppContainer, CustomerRegistry
from memory.hindsight_wrapper import LocalMemoryBackend
from memory.memory_service import MemoryService


def _make_client(tmp_path: Path) -> TestClient:
    svc = MemoryService(LocalMemoryBackend(tmp_path / "api_mem.json"))
    settings = Settings(hindsight_api_key="", groq_api_key="")
    container = AppContainer(
        settings=settings,
        memory_service=svc,
        registry=CustomerRegistry(),
    )
    app = create_app(container=container)
    return TestClient(app)


def test_full_api_flow_health_customers_chat_compare_handoff_reset(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        customers = client.get("/api/customers")
        assert customers.status_code == 200
        customer_list = customers.json()["customers"]
        assert len(customer_list) == 8
        assert all("email" not in c for c in customer_list)

        sess = client.post("/api/sessions", json={"customer_id": "priya_sharma"})
        assert sess.status_code == 200
        assert "email" not in sess.json()["customer"]
        sid = sess.json()["session_id"]

        # Chat turn retains memory
        chat = client.post(
            "/api/chat",
            headers={"X-Customer-Id": "priya_sharma"},
            json={
                "session_id": sid,
                "message": "Xero sync failed again with XERO_AUTH_401!",
                "memory_enabled": True,
            },
        )
        assert chat.status_code == 200
        assert len(chat.json()["memories_retained"]) == 1

        # Compare OFF vs ON
        cmp = client.post(
            "/api/compare",
            headers={"X-Customer-Id": "priya_sharma"},
            json={
                "customer_id": "priya_sharma",
                "session_id": sid,
                "message": "Xero sync failed with XERO_AUTH_401",
            },
        )
        assert cmp.status_code == 200
        assert cmp.json()["without_memory"]["memory_enabled"] is False
        assert cmp.json()["with_memory"]["memory_enabled"] is True

        # Handoff brief
        brief = client.post(
            "/api/handoff",
            headers={"X-Customer-Id": "priya_sharma"},
            json={"session_id": sid},
        )
        assert brief.status_code == 200
        assert brief.json()["customer_id"] == "priya_sharma"

        # Reset session clears chat but keeps retained memories
        reset = client.post(
            f"/api/sessions/{sid}/reset",
            headers={"X-Customer-Id": "priya_sharma"},
        )
        assert reset.status_code == 200
        mems = client.get(
            f"/api/customers/priya_sharma/memories?session_id={sid}",
            headers={"X-Customer-Id": "priya_sharma"},
        )
        assert mems.status_code == 200
        assert len(mems.json()["memories"]) >= 1

        # Static learning curve endpoint works without private memories
        lc = client.get("/api/customers/priya_sharma/learning-curve")
        assert lc.status_code == 200
        assert len(lc.json()["learning_curve"]) == 3

        # SSE stream endpoint returns context, token, and done events
        stream_resp = client.post(
            "/api/chat/stream",
            headers={"X-Customer-Id": "priya_sharma"},
            json={
                "session_id": sid,
                "message": "Still seeing XERO_AUTH_401",
                "memory_enabled": True,
            },
        )
        assert stream_resp.status_code == 200
        assert "event: context" in stream_resp.text
        assert "event: token" in stream_resp.text
        assert "event: done" in stream_resp.text

        # Unknown customer returns 404
        unknown = client.post("/api/sessions", json={"customer_id": "nobody_here"})
        assert unknown.status_code == 404
