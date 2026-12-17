"""Application services: customer catalog, session isolation store, and rate limiter."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import HTTPException, status

from agent.llm import GroqLLMClient
from agent.support_agent import SupportAgent
from backend.config import DATA_DIR, Settings, get_settings
from memory.memory_service import MemoryService
from memory.schemas import ChatTurn, CustomerProfile, TicketRecord


@dataclass
class SessionState:
    """In-memory session strictly bound to a single customer_id."""

    session_id: str
    customer_id: str
    history: list[ChatTurn] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)


class SlidingWindowRateLimiter:
    """Simple per-client sliding-window rate limiter."""

    def __init__(self, max_per_minute: int = 60) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str) -> None:
        now = time.time()
        window_start = now - 60.0
        timestamps = [ts for ts in self._hits[key] if ts > window_start]
        if len(timestamps) >= self.max_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait a moment before sending more messages.",
            )
        timestamps.append(now)
        self._hits[key] = timestamps


class CustomerRegistry:
    """Loads seeded CloudLedger customer profiles and historical tickets."""

    def __init__(self, seed_path: Path | None = None) -> None:
        self.seed_path = seed_path or (DATA_DIR / "seed.json")
        self._customers: dict[str, CustomerProfile] = {}
        self._tickets: dict[str, list[TicketRecord]] = {}
        self._learning_curves: dict[str, list[dict[str, str]]] = {}
        self.reload()

    def reload(self) -> None:
        if not self.seed_path.exists():
            self._customers = {}
            self._tickets = {}
            self._learning_curves = {}
            return
        payload = json.loads(self.seed_path.read_text(encoding="utf-8"))
        self._customers = {}
        self._tickets = {}
        for entry in payload.get("customers", []):
            profile = CustomerProfile.model_validate(entry["profile"])
            self._customers[profile.customer_id] = profile
            self._tickets[profile.customer_id] = [
                TicketRecord.model_validate(t) for t in entry.get("tickets", [])
            ]
        self._learning_curves = payload.get("learning_curves", {})

    def list_customers(self) -> list[CustomerProfile]:
        return list(self._customers.values())

    def get_customer(self, customer_id: str) -> CustomerProfile:
        customer = self._customers.get(customer_id)
        if not customer:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown customer_id '{customer_id}'.",
            )
        return customer

    def get_tickets(self, customer_id: str) -> list[TicketRecord]:
        return self._tickets.get(customer_id, [])

    def get_learning_curve(self, customer_id: str) -> list[dict[str, str]]:
        return self._learning_curves.get(customer_id, [])


class AppContainer:
    """Dependency container holding shared backend services."""

    def __init__(
        self,
        settings: Settings | None = None,
        memory_service: MemoryService | None = None,
        llm_client: GroqLLMClient | None = None,
        registry: CustomerRegistry | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.memory = memory_service or MemoryService()
        self.llm = llm_client or GroqLLMClient(self.settings)
        self.agent = SupportAgent(self.memory, self.llm)
        self.registry = registry or CustomerRegistry()
        self.rate_limiter = SlidingWindowRateLimiter(self.settings.rate_limit_per_minute)
        self.sessions: dict[str, SessionState] = {}

    def _session_signing_key(self) -> bytes:
        seed = (
            os.getenv("SESSION_SECRET")
            or self.settings.hindsight_api_key
            or self.settings.groq_api_key
            or "supportmind-local-dev-secret"
        )
        return hashlib.sha256(seed.encode("utf-8")).digest()

    def _sign_session(self, nonce: str, customer_id: str) -> str:
        payload = f"{nonce}.{customer_id}".encode()
        return hmac.new(self._session_signing_key(), payload, hashlib.sha256).hexdigest()[:16]

    def create_session(self, customer_id: str) -> SessionState:
        self.registry.get_customer(customer_id)
        nonce = uuid.uuid4().hex[:10]
        sig = self._sign_session(nonce, customer_id)
        session_id = f"{nonce}.{customer_id}.{sig}"
        session = SessionState(session_id=session_id, customer_id=customer_id)
        self.sessions[session_id] = session
        return session

    def get_isolated_session(
        self,
        session_id: str,
        requested_customer_id: str | None = None,
    ) -> SessionState:
        """Fetch session (or reconstruct from signed token) and reject cross-customer access with 403."""
        session = self.sessions.get(session_id)
        if not session:
            parts = session_id.split(".")
            if len(parts) == 3:
                nonce, embedded_cid, sig = parts
                expected_sig = self._sign_session(nonce, embedded_cid)
                if hmac.compare_digest(sig, expected_sig):
                    self.registry.get_customer(embedded_cid)
                    session = SessionState(session_id=session_id, customer_id=embedded_cid)
                    self.sessions[session_id] = session

        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found. Please start a new support session.",
            )
        if requested_customer_id and requested_customer_id != session.customer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-customer access denied: session is bound to a different customer.",
            )
        return session
