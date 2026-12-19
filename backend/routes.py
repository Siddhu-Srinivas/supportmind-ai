"""FastAPI API routes for SupportMind chat, memory recall, comparison, handoff, and analytics."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from agent.classifier import classify_message
from agent.intelligence import (
    analyze_root_causes,
    build_copilot_brief,
    find_similar_items,
    predict_escalation_risk,
    sync_ticket_outcome_to_memory,
)
from backend.services import AppContainer
from backend.ticket_store import (
    AGENT_ROSTER,
    InvalidTransitionError,
    TicketConflictError,
)
from memory.schemas import ChatTurn, TicketPriority, TicketStatus


def get_container(request: Request) -> AppContainer:
    """Dependency returning the AppContainer attached to FastAPI app.state."""
    return request.app.state.container


def _public_customer(customer: Any) -> dict[str, Any]:
    """Serialize customer profile for API responses without exposing unnecessary PII (email)."""
    return customer.model_dump(exclude={"email"})


def _extract_session_token(
    *,
    explicit_session_id: str | None = None,
    authorization: str | None = None,
    x_session_id: str | None = None,
) -> str | None:
    """Extract session token from Authorization Bearer, X-Session-Id, or explicit session_id."""
    bearer_token: str | None = None
    if authorization:
        scheme, _, creds = authorization.strip().partition(" ")
        if scheme.lower() != "bearer" or not creds.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Authorization header format. Expected 'Bearer <token>'.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        bearer_token = creds.strip()

    candidates = [t for t in (bearer_token, x_session_id.strip() if x_session_id else None, explicit_session_id.strip() if explicit_session_id else None) if t]
    if not candidates:
        return None
    if len(set(candidates)) > 1:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Conflicting session credentials supplied.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return candidates[0]


def _verify_customer_headers_and_target(
    *,
    session_customer_id: str,
    target_customer_id: str | None = None,
    x_customer_id: str | None = None,
) -> None:
    """Reject any cross-customer target or header mismatch with HTTP 403."""
    if target_customer_id and target_customer_id != session_customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: session is bound to a different customer.",
        )
    if x_customer_id and x_customer_id != session_customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: header does not match authenticated session.",
        )


class CreateSessionRequest(BaseModel):
    customer_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class ChatRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=256)
    message: str = Field(..., min_length=1, max_length=4000)
    memory_enabled: bool = True
    history: list[ChatTurn] = Field(default_factory=list)

    @field_validator("message")
    @classmethod
    def strip_and_validate(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty")
        return cleaned


class CompareRequest(BaseModel):
    customer_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=256)


class HandoffRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=256)


class CreateTicketRequest(BaseModel):
    subject: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=3, max_length=4000)
    priority: TicketPriority | None = None
    integration: str | None = Field(default=None, max_length=64)
    error_code: str | None = Field(default=None, max_length=64)
    assignee_id: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=256)


class UpdateTicketRequest(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assignee_id: str | None = Field(default=None, max_length=64)
    fix_attempted: str | None = Field(default=None, max_length=300)
    outcome: Literal["worked", "failed", "unknown"] | None = None
    expected_version: int | None = Field(default=None, ge=1)
    session_id: str | None = Field(default=None, max_length=256)


class _TicketSummaryLLM(BaseModel):
    summary: str


router = APIRouter(prefix="/api", tags=["supportmind"])


@router.get("/health")
async def health(container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    """Report service health, persistence durability, memory backend mode, and LLM configuration."""
    memory_mode = container.memory.backend_mode
    memory_status = container.memory.health_status
    durable_memory = memory_mode == "hindsight_cloud"
    return {
        "status": "ok" if memory_status == "ok" else "degraded",
        "product": "SupportMind for CloudLedger",
        "environment": container.settings.app_env,
        "is_production": container.settings.is_production,
        "demo_mode": container.settings.demo_mode,
        "auth_mode": "demo_session_selector" if container.settings.demo_mode else "idp_required",
        "memory_backend": memory_mode,
        "durable_memory": durable_memory,
        "memory_status": memory_status,
        "hindsight_configured": container.settings.has_hindsight_credentials,
        "groq_configured": container.llm.is_configured,
        "session_secret_configured": container.settings.has_valid_session_secret,
        "session_ttl_seconds": container.settings.session_ttl_seconds,
        "primary_model": container.llm.primary_model,
        "fallback_model": container.llm.fallback_model,
        "customers_loaded": len(container.registry.list_customers()),
    }


@router.get("/customers")
async def list_customers(container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    """List synthetic demo CloudLedger customers (emails omitted) for the demo workspace selector."""
    if not container.settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo customer catalog is disabled. Configure authenticated tenant lookup for production.",
        )
    items = []
    for c in container.registry.list_customers():
        tickets = container.registry.get_tickets(c.customer_id)
        items.append(
            {
                **_public_customer(c),
                "ticket_count": len(tickets),
                "memory_count": len(tickets),
            }
        )
    return {"customers": items}


@router.get("/customers/{customer_id}/learning-curve")
async def get_customer_learning_curve(
    customer_id: str,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Return static showcase learning curve progression (contains no private memory records)."""
    container.registry.get_customer(customer_id)
    return {
        "customer_id": customer_id,
        "learning_curve": container.registry.get_learning_curve(customer_id),
    }


@router.post("/sessions")
async def create_session(
    body: CreateSessionRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Issue a signed session bound to a synthetic demo customer_id (DEMO_MODE only).

    Production multi-tenant deployments MUST disable DEMO_MODE and issue sessions
    only after verifying user identity via OIDC/OAuth2/SSO.
    """
    if not container.settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo session selector is disabled. Authenticate via your identity provider.",
        )
    customer = container.registry.get_customer(body.customer_id)
    session = container.create_session(body.customer_id)
    proactive = await container.agent.proactive_greeting(customer)
    greeting = proactive["greeting"]
    session.history.append(ChatTurn(role="agent", content=greeting))
    return {
        "session_id": session.session_id,
        "expires_at": session.expires_at,
        "customer": _public_customer(customer),
        "proactive_greeting": greeting,
        "recalled_memories": [m.model_dump() for m in proactive.get("recalled_memories", [])],
        "reflection_summary": proactive.get("reflection_summary"),
    }


@router.post("/sessions/{session_id}/reset")
async def reset_session(
    session_id: str,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Clear active chat window WITHOUT clearing Hindsight memory to demonstrate persistence."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    session.history.clear()
    customer = container.registry.get_customer(session.customer_id)
    proactive = await container.agent.proactive_greeting(customer)
    session.history.append(ChatTurn(role="agent", content=proactive["greeting"]))
    return {
        "session_id": session.session_id,
        "customer_id": session.customer_id,
        "reset": True,
        "proactive_greeting": proactive["greeting"],
        "recalled_memories": [m.model_dump() for m in proactive.get("recalled_memories", [])],
    }


@router.post("/chat")
async def chat(
    body: ChatRequest,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Process one customer message through recall -> classify -> reply -> retain."""
    client_ip = request.client.host if request.client else "unknown"
    container.rate_limiter.check(f"chat:{client_ip}")

    token = _extract_session_token(
        explicit_session_id=body.session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    customer = container.registry.get_customer(session.customer_id)
    effective_history = session.history or body.history

    result = await container.agent.respond(
        customer=customer,
        message=body.message,
        history=effective_history,
        memory_enabled=body.memory_enabled,
        retain_after_turn=True,
    )
    session.history.append(ChatTurn(role="customer", content=body.message))
    session.history.append(ChatTurn(role="agent", content=result.reply))
    return result.model_dump()


@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> StreamingResponse:
    """Stream SupportMind response via Server-Sent Events (SSE)."""
    client_ip = request.client.host if request.client else "unknown"
    container.rate_limiter.check(f"chat:{client_ip}")

    token = _extract_session_token(
        explicit_session_id=body.session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    customer = container.registry.get_customer(session.customer_id)
    effective_history = session.history or body.history

    async def event_generator():
        final_reply = ""
        async for evt in container.agent.stream_respond(
            customer=customer,
            message=body.message,
            history=effective_history,
            memory_enabled=body.memory_enabled,
        ):
            if evt["event"] == "done":
                final_reply = evt["data"].get("reply", "")
            payload = json.dumps(evt["data"], ensure_ascii=False)
            yield f"event: {evt['event']}\ndata: {payload}\n\n"
        if final_reply:
            session.history.append(ChatTurn(role="customer", content=body.message))
            session.history.append(ChatTurn(role="agent", content=final_reply))

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/compare")
async def compare_memory_modes(
    body: CompareRequest,
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Run the same customer message side-by-side with Memory OFF vs Memory ON."""
    client_ip = request.client.host if request.client else "unknown"
    container.rate_limiter.check(f"compare:{client_ip}")

    token = _extract_session_token(
        explicit_session_id=body.session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token)
    _verify_customer_headers_and_target(
        session_customer_id=session.customer_id,
        target_customer_id=body.customer_id,
        x_customer_id=x_customer_id,
    )

    customer = container.registry.get_customer(session.customer_id)
    without_memory, with_memory = await asyncio.gather(
        container.agent.respond(
            customer=customer,
            message=body.message,
            history=[],
            memory_enabled=False,
            retain_after_turn=False,
        ),
        container.agent.respond(
            customer=customer,
            message=body.message,
            history=session.history,
            memory_enabled=True,
            retain_after_turn=False,
        ),
    )
    return {
        "customer_id": customer.customer_id,
        "message": body.message,
        "without_memory": without_memory.model_dump(),
        "with_memory": with_memory.model_dump(),
    }


@router.post("/handoff")
async def generate_handoff(
    body: HandoffRequest,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Generate a one-click memory-backed human escalation handoff brief."""
    token = _extract_session_token(
        explicit_session_id=body.session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    customer = container.registry.get_customer(session.customer_id)
    brief = await container.agent.generate_handoff_brief(
        customer=customer, history=session.history
    )
    return brief.model_dump()


@router.get("/customers/{customer_id}/memories")
async def get_customer_memories(
    customer_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """List memories strictly for the authenticated session's customer."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token)
    _verify_customer_headers_and_target(
        session_customer_id=session.customer_id,
        target_customer_id=customer_id,
        x_customer_id=x_customer_id,
    )

    customer = container.registry.get_customer(session.customer_id)
    memories = await container.memory.list_customer_memories(customer.customer_id, limit=100)
    return {
        "customer_id": customer.customer_id,
        "bank_id": f"supportmind-{customer.customer_id}",
        "memories": [m.model_dump() for m in memories],
    }


@router.get("/customers/{customer_id}/analytics")
async def get_customer_analytics(
    customer_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Return sentiment timeline, fix-effectiveness rankings, reflection, and learning curve."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token)
    _verify_customer_headers_and_target(
        session_customer_id=session.customer_id,
        target_customer_id=customer_id,
        x_customer_id=x_customer_id,
    )

    customer = container.registry.get_customer(session.customer_id)
    timeline, fix_stats, memories = await asyncio.gather(
        container.memory.get_sentiment_timeline(customer.customer_id),
        container.memory.get_fix_effectiveness(customer.customer_id),
        container.memory.list_customer_memories(customer.customer_id, limit=100),
    )
    reflection = await container.memory.refresh_reflection(customer.customer_id)
    learning_curve = container.registry.get_learning_curve(customer.customer_id)

    return {
        "customer_id": customer.customer_id,
        "customer": _public_customer(customer),
        "sentiment_timeline": [p.model_dump() for p in timeline],
        "fix_effectiveness": [f.model_dump() for f in fix_stats],
        "reflection_summary": reflection,
        "learning_curve": learning_curve,
        "memories": [m.model_dump() for m in memories],
    }


@router.get("/tickets")
async def list_tickets(
    status_filter: str | None = None,
    priority: str | None = None,
    integration: str | None = None,
    outcome: str | None = None,
    assignee_id: str | None = None,
    search: str | None = None,
    sort: str = "newest",
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """List persistent smart tickets strictly scoped to the authenticated customer."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    tickets = container.tickets.list_tickets(
        customer_id=session.customer_id,
        status=status_filter,
        priority=priority,
        integration=integration,
        outcome=outcome,
        assignee_id=assignee_id,
        search=search,
        sort=sort,
    )
    return {
        "customer_id": session.customer_id,
        "tickets": [t.model_dump() for t in tickets],
        "agents": AGENT_ROSTER,
    }


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
async def create_ticket(
    body: CreateTicketRequest,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Create a persistent ticket with AI classification, priority, and SLA target."""
    token = _extract_session_token(
        explicit_session_id=body.session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    customer = container.registry.get_customer(session.customer_id)

    classification = await classify_message(
        container.llm, f"{body.subject}\n{body.description}", customer
    )
    chosen_priority: TicketPriority = body.priority or classification.urgency
    chosen_integration = body.integration or classification.integration
    ai_summary = (
        classification.summary
        or f"{chosen_integration}: {body.subject.strip()[:140]}"
    )

    ticket = container.tickets.create_ticket(
        customer_id=session.customer_id,
        session_id=session.session_id,
        subject=body.subject,
        description=body.description,
        issue_category=classification.issue_category,
        product_area=classification.product_area,
        integration=chosen_integration,
        error_code=body.error_code,
        priority=chosen_priority,
        sentiment_score=classification.frustration,
        assignee_id=body.assignee_id,
        ai_summary=ai_summary,
    )
    return {
        "ticket": ticket.model_dump(),
        "classification": classification.model_dump(),
    }


@router.get("/tickets/{ticket_id}")
async def get_ticket_detail(
    ticket_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Fetch a single ticket and its immutable activity history (ownership enforced)."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    ticket = container.tickets.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )
    events = container.tickets.list_events(ticket_id)
    return {
        "ticket": ticket.model_dump(),
        "events": [e.model_dump() for e in events],
        "agents": AGENT_ROSTER,
    }


@router.patch("/tickets/{ticket_id}")
async def patch_ticket(
    ticket_id: str,
    body: UpdateTicketRequest,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Update ticket lifecycle status, priority, assignment, or fix outcome with audit trail."""
    token = _extract_session_token(
        explicit_session_id=body.session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    existing = container.tickets.get_ticket(ticket_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if existing.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )

    updates = body.model_dump(exclude_unset=True, exclude={"expected_version", "session_id"})
    try:
        updated = container.tickets.update_ticket(
            ticket_id=ticket_id,
            updates=updates,
            actor_id=f"session:{session.customer_id}",
            expected_version=body.expected_version,
        )
    except InvalidTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except TicketConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    learning_synced = False
    if updated and updated.outcome in ("worked", "failed") and updated.fix_attempted.strip():
        customer = container.registry.get_customer(session.customer_id)
        learning_synced = await sync_ticket_outcome_to_memory(
            ticket=updated,
            customer=customer,
            memory=container.memory,
            ticket_store=container.tickets,
        )

    events = container.tickets.list_events(ticket_id)
    return {
        "ticket": updated.model_dump() if updated else None,
        "events": [e.model_dump() for e in events],
        "learning_synced": learning_synced,
    }


@router.post("/tickets/{ticket_id}/summarize")
async def summarize_ticket(
    ticket_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Generate and persist an AI summary for a ticket (with deterministic fallback)."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    ticket = container.tickets.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )

    summary = (
        f"{ticket.integration} ({ticket.error_code or ticket.product_area}): "
        f"{ticket.subject}. Status: {ticket.status}, priority: {ticket.priority}."
        + (f" Fix attempted: {ticket.fix_attempted} ({ticket.outcome})." if ticket.fix_attempted else "")
    )
    if container.llm.is_configured:
        try:
            prompt = (
                f"Ticket {ticket.ticket_id} | Integration: {ticket.integration} | "
                f"Status: {ticket.status} | Priority: {ticket.priority} | "
                f"Error: {ticket.error_code or 'none'}\n"
                f"Subject: {ticket.subject}\nDescription: {ticket.description[:1500]}\n"
                f"Fix attempted: {ticket.fix_attempted or 'none'} (outcome: {ticket.outcome})\n"
                "Write a crisp 1-2 sentence executive ticket summary. Return JSON: {\"summary\": \"...\"}"
            )
            res, _ = await container.llm.complete_json(
                system_prompt="You summarize B2B SaaS support tickets concisely. Return JSON only.",
                user_prompt=prompt,
                schema_cls=_TicketSummaryLLM,
            )
            if res.summary.strip():
                summary = res.summary.strip()
        except Exception:  # noqa: BLE001
            pass

    updated = container.tickets.update_ticket(
        ticket_id=ticket_id,
        updates={"ai_summary": summary},
        actor_id="supportmind-ai",
    )
    return {
        "ticket": updated.model_dump() if updated else ticket.model_dump(),
        "ai_summary": summary,
    }


@router.get("/tickets/{ticket_id}/events")
async def get_ticket_events(
    ticket_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Return chronological audit trail events for a ticket."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    ticket = container.tickets.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )
    events = container.tickets.list_events(ticket_id)
    return {"ticket_id": ticket_id, "events": [e.model_dump() for e in events]}


@router.get("/tickets/{ticket_id}/similar")
async def get_similar_tickets(
    ticket_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Retrieve semantically/lexically similar tickets & Hindsight memories for a ticket."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    ticket = container.tickets.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )
    items = await find_similar_items(
        ticket=ticket,
        memory=container.memory,
        ticket_store=container.tickets,
    )
    return {"ticket_id": ticket_id, "similar_items": [i.model_dump() for i in items]}


@router.get("/tickets/{ticket_id}/escalation-risk")
async def get_ticket_escalation_risk(
    ticket_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Compute transparent 0-100 escalation risk score for a ticket."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    ticket = container.tickets.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )
    risk = predict_escalation_risk(ticket=ticket, ticket_store=container.tickets)
    return risk.model_dump()


@router.post("/tickets/{ticket_id}/copilot")
async def get_ticket_copilot(
    ticket_id: str,
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Generate advisory-only AI Support Copilot brief (summary, recs, draft reply, risk)."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    ticket = container.tickets.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.customer_id != session.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: ticket belongs to a different customer.",
        )
    customer = container.registry.get_customer(session.customer_id)
    brief = await build_copilot_brief(
        ticket=ticket,
        customer=customer,
        memory=container.memory,
        ticket_store=container.tickets,
        llm=container.llm,
    )
    return brief.model_dump()


@router.get("/intelligence/root-causes")
async def get_root_causes(
    session_id: str | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Return deterministic recurring-issue root-cause hypotheses for the authenticated customer."""
    token = _extract_session_token(
        explicit_session_id=session_id,
        authorization=authorization,
        x_session_id=x_session_id,
    )
    session = container.get_isolated_session(token, requested_customer_id=x_customer_id)
    clusters = analyze_root_causes(
        customer_id=session.customer_id,
        ticket_store=container.tickets,
    )
    return {
        "customer_id": session.customer_id,
        "root_causes": [c.model_dump() for c in clusters],
    }
