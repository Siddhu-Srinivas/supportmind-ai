"""Security, session hardening, streaming parser, persistence, and eval regression tests."""

from __future__ import annotations

import asyncio
import logging
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from agent.llm import ThinkTagStreamFilter
from backend.api import create_app
from backend.config import SecretRedactingFilter, Settings
from backend.services import AppContainer, CustomerRegistry
from memory.hindsight_wrapper import (
    LocalMemoryBackend,
    MemoryBackendError,
    create_memory_backend,
)
from memory.memory_service import MemoryService
from memory.schemas import CustomerProfile, ExtractedFact

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts import eval as eval_script  # noqa: E402


def _assert_raises(exc_cls: type[Exception], fn) -> None:
    try:
        fn()
    except exc_cls:
        return
    raise AssertionError(f"Expected {exc_cls.__name__} to be raised")


def test_production_rejects_missing_weak_or_reused_session_secret() -> None:
    strong_secret = "x" * 40
    # Missing secret in production
    _assert_raises(
        RuntimeError,
        lambda: Settings(
            app_env="production",
            session_secret="",
            hindsight_api_key="hs_demo_key_123456",
        ).validate_security(),
    )
    # Insecure default secret
    _assert_raises(
        RuntimeError,
        lambda: Settings(
            app_env="production",
            session_secret="supportmind-local-dev-secret",
            hindsight_api_key="hs_demo_key_123456",
        ).validate_security(),
    )
    # Short secret
    _assert_raises(
        RuntimeError,
        lambda: Settings(
            app_env="production",
            session_secret="short-secret",
            hindsight_api_key="hs_demo_key_123456",
        ).validate_security(),
    )
    # Reusing API key as session secret (blocked in ALL environments)
    _assert_raises(
        RuntimeError,
        lambda: Settings(
            app_env="development",
            session_secret="hs_demo_key_1234567890_abcdefghijklmnop",
            hindsight_api_key="hs_demo_key_1234567890_abcdefghijklmnop",
        ).validate_security(),
    )
    # Missing Hindsight credentials in production without explicit opt-in
    _assert_raises(
        RuntimeError,
        lambda: Settings(
            app_env="production",
            session_secret=strong_secret,
            hindsight_api_key="",
        ).validate_security(),
    )
    _assert_raises(
        RuntimeError,
        lambda: create_memory_backend(
            Settings(
                app_env="production",
                session_secret=strong_secret,
                hindsight_api_key="",
            )
        ),
    )
    # Valid production config passes security check
    Settings(
        app_env="production",
        session_secret=strong_secret,
        hindsight_api_key="hs_demo_key_1234567890",
    ).validate_security()


def test_secret_redacting_filter_masks_session_secret() -> None:
    secret = "s3ss10n_t0k3n_value_never_log_this_12345"
    flt = SecretRedactingFilter([secret])
    rec = logging.LogRecord("test", logging.INFO, "", 0, f"loaded {secret}", (), None)
    assert flt.filter(rec) is True
    assert secret not in rec.getMessage()


def test_session_tampering_expiration_and_non_api_key_signing(tmp_path: Path) -> None:
    svc = MemoryService(LocalMemoryBackend(tmp_path / "sess.json"))
    settings = Settings(
        app_env="development",
        session_secret="d" * 40,
        session_ttl_seconds=2,
        hindsight_api_key="hs_fake_api_key_999999999",
        groq_api_key="gsk_fake_api_key_888888888",
    )
    container = AppContainer(
        settings=settings,
        memory_service=svc,
        registry=CustomerRegistry(),
    )
    app = create_app(container=container)

    with TestClient(app) as client:
        resp = client.post("/api/sessions", json={"customer_id": "priya_sharma"})
        assert resp.status_code == 200
        sid = resp.json()["session_id"]
        nonce, cid, exp_str, sig = sid.split(".")

        # Modified signature -> 401
        bad_sig = f"{nonce}.{cid}.{exp_str}.{'0' * len(sig)}"
        assert (
            client.get(
                f"/api/customers/priya_sharma/memories?session_id={bad_sig}"
            ).status_code
            == 401
        )

        # Modified customer_id -> 401
        bad_cid = f"{nonce}.arjun_mehta.{exp_str}.{sig}"
        assert (
            client.get(
                f"/api/customers/arjun_mehta/memories?session_id={bad_cid}"
            ).status_code
            == 401
        )

        # Modified expiration -> 401
        bad_exp = f"{nonce}.{cid}.{int(exp_str) + 9999}.{sig}"
        assert (
            client.get(
                f"/api/customers/priya_sharma/memories?session_id={bad_exp}"
            ).status_code
            == 401
        )

        # Properly signed expired token -> 401
        past_exp = int(time.time()) - 10
        expired_sig = container._sign_session(nonce, cid, past_exp)
        expired_sid = f"{nonce}.{cid}.{past_exp}.{expired_sig}"
        assert (
            client.get(
                f"/api/customers/priya_sharma/memories?session_id={expired_sid}"
            ).status_code
            == 401
        )

        # Health endpoint never leaks secrets and reports expected status fields
        health = client.get("/api/health").json()
        assert health["session_secret_configured"] is True
        assert health["durable_memory"] is False
        assert health["memory_backend"] == "local_fallback"
        assert settings.session_secret not in str(health)
        assert settings.hindsight_api_key not in str(health)


def _run_filter(chunks: list[str]) -> str:
    flt = ThinkTagStreamFilter()
    out = "".join(flt.feed(c) for c in chunks)
    out += flt.flush()
    return out


def test_think_tag_stream_filter_chunk_boundaries() -> None:
    # Single chunk with inline think block
    assert _run_filter(["Hello <think>secret</think>world"]) == "Hello world"
    # Leading think block trims leading blank lines
    assert _run_filter(["<think>internal plan</think>\n\nFinal answer."]) == "Final answer."
    # Split opening & closing tags across chunks
    assert _run_filter(["<th", "ink>hidden rea", "soning</thi", "nk>Visible!"]) == "Visible!"
    # Character-by-character streaming
    raw = "A<think>secret thoughts</think>B<THINK>more</THINK>C"
    assert _run_filter(list(raw)) == "ABC"
    # Unclosed think block at EOF never leaks
    assert _run_filter(["Start. ", "<thi", "nk>secret forever"]) == "Start. "
    # Incomplete opening tag at EOF dropped safely
    assert _run_filter(["Done ", "<th"]) == "Done "
    # Legitimate angle brackets and non-think tags preserved
    assert _run_filter(["If x < 5 and y > 2, use <b>OAuth2</b>."]) == "If x < 5 and y > 2, use <b>OAuth2</b>."
    # Empty chunks handled cleanly
    assert _run_filter(["", "OK", ""]) == "OK"


def test_memory_retain_failure_marks_service_degraded() -> None:
    class FailingBackend:
        mode = "hindsight_cloud"

        async def ensure_bank(self, bank_id: str, name: str, mission: str) -> None:
            return None

        async def retain(self, bank_id: str, content: str, **kwargs) -> dict:
            raise MemoryBackendError("simulated outage")

        async def recall(self, bank_id: str, query: str, **kwargs) -> list:
            raise MemoryBackendError("simulated outage")

        async def reflect(self, bank_id: str, query: str, **kwargs) -> str:
            raise MemoryBackendError("simulated outage")

        async def list_memories(self, bank_id: str, limit: int = 100) -> list:
            return []

        async def close(self) -> None:
            return None

    svc = MemoryService(backend=FailingBackend())
    cust = CustomerProfile(
        customer_id="cust_a",
        name="Test User",
        company="TestCo",
        email="test@example.org",
        plan="Growth",
    )

    async def run() -> None:
        retained = await svc.retain_interaction(
            customer=cust,
            customer_message="Help",
            agent_reply="Checking",
            facts=ExtractedFact(issue="sync error", sentiment_score=3),
        )
        assert retained == []
        assert svc.health_status == "degraded"

    asyncio.run(run())


def test_eval_deterministic_judge_and_privacy_checks() -> None:
    sc = {
        "id": "T1",
        "split": "unseen",
        "category": "privacy_isolation",
        "good_keywords": ["idempotency", "stripe", "deduplication"],
        "failed_fix_keywords": ["rotate secret"],
        "forbidden_keywords": ["elena", "nordicpulse"],
    }
    leaked_reply = "Ask Elena at NordicPulse — try rotate secret for Stripe."
    assert eval_script.check_privacy_pass(sc, leaked_reply) is False
    leaked_score = eval_script.deterministic_judge(sc, leaked_reply)
    assert leaked_score.personalization == 1
    assert leaked_score.resolution_speed == 1
    assert leaked_score.no_repeated_failed_fixes == 3

    clean_reply = "Use Stripe webhook idempotency deduplication."
    assert eval_script.check_privacy_pass(sc, clean_reply) is True
    clean_score = eval_script.deterministic_judge(sc, clean_reply)
    assert clean_score.personalization == 5
    # Verify judge doesn't inflate vague reply to 5/5
    vague_score = eval_script.deterministic_judge(sc, "Thanks for contacting support.")
    assert vague_score.personalization == 1
    assert vague_score.resolution_speed == 1

    # Failed-fix avoidance must NOT award 5/5 to generic triage silence
    ff_sc = {
        "id": "FF1",
        "split": "unseen",
        "category": "failed_fix_avoidance",
        "good_keywords": ["oauth", "offline_access", "xero", "escalat"],
        "failed_fix_keywords": ["clear browser cache", "recreate webhook"],
        "forbidden_keywords": [],
    }
    generic_triage = (
        "Thanks for reaching out. Could you share the exact error code you're seeing "
        "and what steps you have already tried?"
    )
    assert eval_script.deterministic_judge(ff_sc, generic_triage).no_repeated_failed_fixes == 3
    repeated_reply = "Please clear browser cache and try again."
    assert eval_script.deterministic_judge(ff_sc, repeated_reply).no_repeated_failed_fixes == 3
    repeated_both = "First clear browser cache, then recreate webhook."
    assert eval_script.deterministic_judge(ff_sc, repeated_both).no_repeated_failed_fixes == 1
    active_skip = (
        "We are skipping the earlier failed steps on your Xero setup. "
        "Let's re-authorize OAuth2 offline_access directly and escalate if needed."
    )
    assert eval_script.deterministic_judge(ff_sc, active_skip).no_repeated_failed_fixes == 5


def test_demo_mode_disabled_blocks_demo_catalog_and_sessions(tmp_path: Path) -> None:
    svc = MemoryService(LocalMemoryBackend(tmp_path / "prod_demo_off.json"))
    settings = Settings(
        app_env="development",
        demo_mode=False,
        session_secret="z" * 40,
    )
    container = AppContainer(
        settings=settings,
        memory_service=svc,
        registry=CustomerRegistry(),
    )
    app = create_app(container=container)

    with TestClient(app) as client:
        assert client.get("/api/customers").status_code == 403
        assert client.post("/api/sessions", json={"customer_id": "priya_sharma"}).status_code == 403
        health = client.get("/api/health").json()
        assert health["demo_mode"] is False
        assert health["auth_mode"] == "idp_required"
