"""Application services: customer catalog, session isolation store, and rate limiter."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import HTTPException, status

from agent.llm import GroqLLMClient
from agent.support_agent import SupportAgent
from backend.config import DATA_DIR, INSECURE_SESSION_SECRETS, Settings, get_settings
from backend.ticket_store import TicketStore
from memory.memory_service import MemoryService
from memory.schemas import ChatTurn, CustomerProfile, TicketRecord

logger = logging.getLogger(__name__)


@dataclass
class SessionState:
    """In-memory session strictly bound to a single customer_id."""

    session_id: str
    customer_id: str
    expires_at: int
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
        ticket_store: TicketStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.validate_security()
        self._signing_key = self._init_session_signing_key()
        self.memory = memory_service or MemoryService(settings=self.settings)
        self.llm = llm_client or GroqLLMClient(self.settings)
        self.agent = SupportAgent(self.memory, self.llm)
        self.registry = registry or CustomerRegistry()
        self.tickets = ticket_store or TicketStore(db_path=self.settings.tickets_db_path)
        self.rate_limiter = SlidingWindowRateLimiter(self.settings.rate_limit_per_minute)
        self.sessions: dict[str, SessionState] = {}

    def _init_session_signing_key(self) -> bytes:
        secret = self.settings.session_secret
        if secret:
            if secret.lower() in INSECURE_SESSION_SECRETS:
                raise RuntimeError("Insecure SESSION_SECRET rejected.")
            if (
                secret == self.settings.hindsight_api_key
                or secret == self.settings.groq_api_key
            ):
                raise RuntimeError("SESSION_SECRET must not reuse API keys.")
            if self.settings.is_production and len(secret) < 32:
                raise RuntimeError("SESSION_SECRET must be at least 32 characters in production.")
            return hashlib.sha256(secret.encode("utf-8")).digest()

        if self.settings.is_production:
            raise RuntimeError("SESSION_SECRET is required in production.")

        logger.warning(
            "SESSION_SECRET is not set; using ephemeral in-process signing key for %s mode. "
            "Sessions will be invalidated on restart.",
            self.settings.app_env,
        )
        return secrets.token_bytes(32)

    def _sign_session(self, nonce: str, customer_id: str, expires_at: int) -> str:
        payload = f"{nonce}.{customer_id}.{expires_at}".encode()
        return hmac.new(self._signing_key, payload, hashlib.sha256).hexdigest()[:32]

    @staticmethod
    def _unauthorized(detail: str) -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )

    def create_session(self, customer_id: str) -> SessionState:
        self.registry.get_customer(customer_id)
        nonce = secrets.token_hex(8)
        expires_at = int(time.time()) + self.settings.session_ttl_seconds
        sig = self._sign_session(nonce, customer_id, expires_at)
        session_id = f"{nonce}.{customer_id}.{expires_at}.{sig}"
        session = SessionState(
            session_id=session_id,
            customer_id=customer_id,
            expires_at=expires_at,
        )
        self.sessions[session_id] = session
        return session

    def get_isolated_session(
        self,
        session_id: str | None,
        requested_customer_id: str | None = None,
    ) -> SessionState:
        """Verify signed session token (401 on missing/invalid/expired) and enforce customer binding (403)."""
        if not session_id or not session_id.strip():
            raise self._unauthorized("Authentication required: missing session token.")

        parts = session_id.strip().split(".")
        if len(parts) != 4:
            raise self._unauthorized("Invalid session token format.")

        nonce, embedded_cid, exp_raw, sig = parts
        if not nonce or not embedded_cid or not sig:
            raise self._unauthorized("Invalid session token format.")

        try:
            expires_at = int(exp_raw)
        except ValueError as exc:
            raise self._unauthorized("Invalid session token expiration.") from exc

        expected_sig = self._sign_session(nonce, embedded_cid, expires_at)
        if not hmac.compare_digest(sig, expected_sig):
            raise self._unauthorized("Invalid session token signature.")

        now = int(time.time())
        if now >= expires_at:
            self.sessions.pop(session_id, None)
            raise self._unauthorized("Session expired. Please start a new support session.")

        session = self.sessions.get(session_id)
        if not session:
            try:
                self.registry.get_customer(embedded_cid)
            except HTTPException as exc:
                raise self._unauthorized("Session references an unknown customer.") from exc
            session = SessionState(
                session_id=session_id,
                customer_id=embedded_cid,
                expires_at=expires_at,
            )
            self.sessions[session_id] = session

        if requested_customer_id and requested_customer_id != session.customer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-customer access denied: session is bound to a different customer.",
            )
        return session
