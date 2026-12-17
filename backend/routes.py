"""FastAPI API routes for SupportMind chat, memory recall, comparison, handoff, and analytics."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from backend.services import AppContainer
from memory.schemas import ChatTurn


def get_container(request: Request) -> AppContainer:
    """Dependency returning the AppContainer attached to FastAPI app.state."""
    return request.app.state.container


class CreateSessionRequest(BaseModel):
    customer_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=128)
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
    session_id: str | None = None


class HandoffRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=128)


router = APIRouter(prefix="/api", tags=["supportmind"])


@router.get("/health")
async def health(container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    """Report service health, active memory backend mode, and LLM configuration."""
    return {
        "status": "ok",
        "product": "SupportMind for CloudLedger",
        "memory_backend": container.memory.backend_mode,
        "hindsight_configured": container.settings.has_hindsight_credentials,
        "groq_configured": container.llm.is_configured,
        "primary_model": container.llm.primary_model,
        "fallback_model": container.llm.fallback_model,
        "customers_loaded": len(container.registry.list_customers()),
    }


@router.get("/customers")
async def list_customers(container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    """List seeded CloudLedger customers with plan, integrations, and ticket counts."""
    items = []
    for c in container.registry.list_customers():
        tickets = container.registry.get_tickets(c.customer_id)
        items.append(
            {
                **c.model_dump(),
                "ticket_count": len(tickets),
                "memory_count": len(tickets),
            }
        )
    return {"customers": items}


@router.post("/sessions")
async def create_session(
    body: CreateSessionRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Create a session strictly bound to one customer_id and return proactive greeting."""
    customer = container.registry.get_customer(body.customer_id)
    session = container.create_session(body.customer_id)
    proactive = await container.agent.proactive_greeting(customer)
    greeting = proactive["greeting"]
    session.history.append(ChatTurn(role="agent", content=greeting))
    return {
        "session_id": session.session_id,
        "customer": customer.model_dump(),
        "proactive_greeting": greeting,
        "recalled_memories": [m.model_dump() for m in proactive.get("recalled_memories", [])],
        "reflection_summary": proactive.get("reflection_summary"),
    }


@router.post("/sessions/{session_id}/reset")
async def reset_session(
    session_id: str,
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Clear active chat window WITHOUT clearing Hindsight memory to demonstrate persistence."""
    session = container.get_isolated_session(session_id, requested_customer_id=x_customer_id)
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
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Process one customer message through recall -> classify -> reply -> retain."""
    client_ip = request.client.host if request.client else "unknown"
    container.rate_limiter.check(f"chat:{client_ip}")

    session = container.get_isolated_session(body.session_id, requested_customer_id=x_customer_id)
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
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> StreamingResponse:
    """Stream SupportMind response via Server-Sent Events (SSE)."""
    client_ip = request.client.host if request.client else "unknown"
    container.rate_limiter.check(f"chat:{client_ip}")

    session = container.get_isolated_session(body.session_id, requested_customer_id=x_customer_id)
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
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Run the same customer message side-by-side with Memory OFF vs Memory ON."""
    client_ip = request.client.host if request.client else "unknown"
    container.rate_limiter.check(f"compare:{client_ip}")

    if body.session_id:
        session = container.get_isolated_session(
            body.session_id, requested_customer_id=body.customer_id
        )
        if x_customer_id and x_customer_id != session.customer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-customer access denied.",
            )
        history = session.history
    else:
        if x_customer_id and x_customer_id != body.customer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-customer access denied.",
            )
        history = []

    customer = container.registry.get_customer(body.customer_id)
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
            history=history,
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
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Generate a one-click memory-backed human escalation handoff brief."""
    session = container.get_isolated_session(body.session_id, requested_customer_id=x_customer_id)
    customer = container.registry.get_customer(session.customer_id)
    brief = await container.agent.generate_handoff_brief(
        customer=customer, history=session.history
    )
    return brief.model_dump()


@router.get("/customers/{customer_id}/memories")
async def get_customer_memories(
    customer_id: str,
    session_id: str | None = None,
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """List memories strictly for one customer, enforcing session & header isolation."""
    if x_customer_id and x_customer_id != customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied: cannot read another customer's memory bank.",
        )
    if session_id:
        container.get_isolated_session(session_id, requested_customer_id=customer_id)

    customer = container.registry.get_customer(customer_id)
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
    x_customer_id: str | None = Header(default=None, alias="X-Customer-Id"),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Return sentiment timeline, fix-effectiveness rankings, reflection, and learning curve."""
    if x_customer_id and x_customer_id != customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-customer access denied.",
        )
    if session_id:
        container.get_isolated_session(session_id, requested_customer_id=customer_id)

    customer = container.registry.get_customer(customer_id)
    timeline, fix_stats, memories = await asyncio.gather(
        container.memory.get_sentiment_timeline(customer_id),
        container.memory.get_fix_effectiveness(customer_id),
        container.memory.list_customer_memories(customer_id, limit=100),
    )
    reflection = await container.memory.refresh_reflection(customer_id)
    learning_curve = container.registry.get_learning_curve(customer_id)

    return {
        "customer_id": customer_id,
        "customer": customer.model_dump(),
        "sentiment_timeline": [p.model_dump() for p in timeline],
        "fix_effectiveness": [f.model_dump() for f in fix_stats],
        "reflection_summary": reflection,
        "learning_curve": learning_curve,
        "memories": [m.model_dump() for m in memories],
    }
