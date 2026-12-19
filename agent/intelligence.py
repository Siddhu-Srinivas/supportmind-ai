"""Phase 4 Advanced AI Intelligence built on Hindsight memory, SQLite tickets, and Groq LLMs.

Hindsight remains the single primary memory and retrieval system — no external vector DB is used.
All ticket text passed to the LLM is wrapped inside <ticket_content> delimiters to guard against
prompt injection, and every deterministic fallback works cleanly when offline.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime

from pydantic import BaseModel

from agent.llm import GroqLLMClient
from backend.ticket_store import TicketStore
from memory.memory_service import MemoryService
from memory.schemas import (
    CopilotBrief,
    CustomerProfile,
    EscalationRisk,
    ExtractedFact,
    ResolutionRecommendation,
    RootCauseCluster,
    SimilarItem,
    Ticket,
)

logger = logging.getLogger(__name__)


class _DraftReplyLLM(BaseModel):
    draft_reply: str


async def find_similar_items(
    *,
    ticket: Ticket,
    memory: MemoryService,
    ticket_store: TicketStore,
    limit: int = 8,
) -> list[SimilarItem]:
    """Retrieve similar tickets & Hindsight memories (personal + anonymized global)."""
    query = f"{ticket.integration} {ticket.error_code or ''} {ticket.subject} {ticket.description[:220]}"
    bundle = await memory.recall_context(
        customer_id=ticket.customer_id,
        query=query,
        include_reflection=False,
    )

    items: list[SimilarItem] = []

    # 1. Matching SQLite tickets for the same customer (excluding current ticket)
    for t in ticket_store.list_tickets(customer_id=ticket.customer_id):
        if t.ticket_id == ticket.ticket_id:
            continue
        score = 0.0
        if ticket.error_code and t.error_code and t.error_code.lower() == ticket.error_code.lower():
            score += 0.65
        if ticket.integration != "none" and t.integration.lower() == ticket.integration.lower():
            score += 0.25
        if t.issue_category == ticket.issue_category:
            score += 0.10
        if score >= 0.25:
            items.append(
                SimilarItem(
                    id=t.ticket_id,
                    source="ticket",
                    title=t.subject,
                    integration=t.integration,
                    error_code=t.error_code,
                    fix_attempted=t.fix_attempted,
                    outcome=t.outcome,
                    score=round(min(0.99, score), 3),
                    occurred_at=t.created_at,
                )
            )

    # 2. Hindsight personal memories
    for m in bundle.personal_memories:
        meta = m.metadata or {}
        outcome = meta.get("outcome", "unknown").lower()
        if outcome not in ("worked", "failed", "unknown"):
            outcome = "unknown"
        items.append(
            SimilarItem(
                id=m.id,
                source="personal_memory",
                title=meta.get("issue") or m.text[:140],
                integration=meta.get("integration", "none"),
                error_code=meta.get("error_codes") or None,
                fix_attempted=meta.get("fix_attempted", ""),
                outcome=outcome,  # type: ignore[arg-type]
                score=round(float(m.score or 0.0), 3),
                occurred_at=m.occurred_at,
            )
        )

    # 3. Hindsight anonymized global solutions
    for g in bundle.global_memories:
        meta = g.metadata or {}
        outcome = meta.get("outcome", "unknown").lower()
        if outcome not in ("worked", "failed", "unknown"):
            outcome = "unknown"
        items.append(
            SimilarItem(
                id=g.id,
                source="global_memory",
                title=g.text[:160],
                integration=meta.get("integration", "none"),
                error_code=None,
                fix_attempted=meta.get("fix_attempted", ""),
                outcome=outcome,  # type: ignore[arg-type]
                score=round(float(g.score or 0.0), 3),
                occurred_at=g.occurred_at,
            )
        )

    items.sort(key=lambda x: x.score, reverse=True)
    return items[:limit]


def build_recommendations(similar_items: list[SimilarItem]) -> list[ResolutionRecommendation]:
    """Aggregate similar-item outcomes into proven / avoid / unverified recommendations."""
    buckets: dict[str, dict] = {}
    for item in similar_items:
        fix = (item.fix_attempted or "").strip()
        if not fix:
            continue
        key = fix.lower()
        b = buckets.setdefault(
            key,
            {"fix": fix, "worked": 0, "failed": 0, "unknown": 0, "refs": []},
        )
        b[item.outcome] += 1
        if item.id not in b["refs"]:
            b["refs"].append(item.id)

    recs: list[ResolutionRecommendation] = []
    for b in buckets.values():
        w, f, u = b["worked"], b["failed"], b["unknown"]
        if f > 0 and w == 0:
            status_val = "avoid"
            confidence = "high" if f >= 2 else "medium"
            rationale = f"Previously failed {f} time(s) on similar tickets/memories — do not repeat."
        elif w > 0 and f == 0:
            status_val = "proven"
            confidence = "high" if w >= 2 else "medium"
            rationale = f"Succeeded {w} time(s) with zero recorded failures across similar history."
        elif w > 0 and f > 0:
            status_val = "unverified"
            confidence = "low"
            rationale = f"Mixed evidence ({w} worked, {f} failed) — verify preconditions before applying."
        else:
            status_val = "unverified"
            confidence = "low"
            rationale = f"Mentioned {u} time(s) with unknown outcome — not yet confirmed as a proven fix."

        recs.append(
            ResolutionRecommendation(
                fix=b["fix"],
                status=status_val,  # type: ignore[arg-type]
                confidence=confidence,  # type: ignore[arg-type]
                worked_count=w,
                failed_count=f,
                source_refs=b["refs"][:5],
                rationale=rationale,
            )
        )

    order = {"proven": 0, "unverified": 1, "avoid": 2}
    recs.sort(key=lambda r: (order.get(r.status, 3), -r.worked_count, r.failed_count))
    return recs


def analyze_root_causes(
    *,
    customer_id: str,
    ticket_store: TicketStore,
    min_cluster_size: int = 1,
) -> list[RootCauseCluster]:
    """Deterministically cluster a customer's tickets into evidence-backed root-cause hypotheses."""
    tickets = ticket_store.list_tickets(customer_id=customer_id)
    groups: dict[tuple[str, str], list[Ticket]] = defaultdict(list)
    for t in tickets:
        key_part = t.error_code or t.issue_category or t.product_area
        groups[(t.integration or "General", key_part)].append(t)

    clusters: list[RootCauseCluster] = []
    for (integration, code_or_cat), group in groups.items():
        if len(group) < min_cluster_size:
            continue
        open_count = sum(1 for t in group if t.status in {"open", "in_progress", "pending"})
        failed_count = sum(1 for t in group if t.outcome == "failed")
        avg_sent = round(sum(t.sentiment_score for t in group) / len(group), 2)
        error_code = next((t.error_code for t in group if t.error_code), None)
        issue_cat = group[0].issue_category
        failed_fixes = sorted({t.fix_attempted for t in group if t.outcome == "failed" and t.fix_attempted})

        hypothesis = (
            f"Hypothesis based on {len(group)} ticket(s) ({open_count} open, {failed_count} failed fix): "
            f"recurring {integration} issue around {error_code or issue_cat}."
        )
        if failed_fixes:
            hypothesis += f" Previous ineffective step(s): {'; '.join(failed_fixes)}."

        clusters.append(
            RootCauseCluster(
                cluster_key=f"{integration.lower()}:{code_or_cat.lower()}",
                integration=integration,
                error_code=error_code,
                issue_category=issue_cat,
                ticket_count=len(group),
                open_count=open_count,
                failed_count=failed_count,
                avg_sentiment=avg_sent,
                ticket_ids=[t.ticket_id for t in group],
                hypothesis=hypothesis,
                status="hypothesis",
            )
        )

    clusters.sort(key=lambda c: (c.open_count, c.ticket_count, c.avg_sentiment), reverse=True)
    return clusters


def predict_escalation_risk(
    *,
    ticket: Ticket,
    ticket_store: TicketStore,
) -> EscalationRisk:
    """Compute transparent 0-100 escalation risk score separate from actual escalation history."""
    score = 0
    factors: list[str] = []

    # 1. Sentiment / frustration (max 30)
    sent_pts = {1: 0, 2: 5, 3: 12, 4: 22, 5: 30}.get(ticket.sentiment_score, 12)
    score += sent_pts
    if sent_pts >= 22:
        factors.append(f"High customer frustration ({ticket.sentiment_score}/5, +{sent_pts})")

    # 2. Unresolved recurrence (max 25)
    same_customer = ticket_store.list_tickets(customer_id=ticket.customer_id)
    recurring = sum(
        1
        for other in same_customer
        if other.ticket_id != ticket.ticket_id
        and other.status in {"open", "in_progress", "pending"}
        and (
            (ticket.error_code and other.error_code == ticket.error_code)
            or (ticket.integration != "none" and other.integration == ticket.integration)
        )
    )
    if recurring > 0:
        rec_pts = min(25, recurring * 12)
        score += rec_pts
        factors.append(f"{recurring} related unresolved ticket(s) (+{rec_pts})")

    # 3. Ticket priority (max 20)
    pri_pts = {"low": 0, "medium": 6, "high": 14, "critical": 20}.get(ticket.priority, 6)
    score += pri_pts
    if pri_pts >= 14:
        factors.append(f"Elevated priority '{ticket.priority}' (+{pri_pts})")

    # 4. SLA status (max 20)
    if ticket.sla_breached:
        score += 20
        factors.append("SLA breached (+20)")
    elif ticket.sla_due_at and ticket.status not in {"resolved", "closed"}:
        try:
            due = datetime.fromisoformat(ticket.sla_due_at.replace("Z", "+00:00"))
            created = datetime.fromisoformat(ticket.created_at.replace("Z", "+00:00"))
            total_s = max(1.0, (due - created).total_seconds())
            remaining_s = (due - datetime.now(UTC)).total_seconds()
            if remaining_s / total_s <= 0.25:
                score += 10
                factors.append("Less than 25% SLA window remaining (+10)")
        except ValueError:
            pass

    # 5. Failed fix history (max 5)
    if ticket.outcome == "failed":
        score += 5
        factors.append("Current fix outcome failed (+5)")

    score = max(0, min(100, score))
    level = (
        "critical"
        if score >= 75
        else ("high" if score >= 50 else ("medium" if score >= 25 else "low"))
    )

    events = ticket_store.list_events(ticket.ticket_id)
    actual_escalated = any(
        ev.new_value and "tier2" in str(ev.new_value.get("assignee_id", "")).lower()
        for ev in events
    ) or bool(ticket.assignee_id and "tier2" in ticket.assignee_id.lower())

    recommendation = (
        "Immediate Tier-2 escalation recommended — share full Handoff Brief."
        if level in {"critical", "high"}
        else "Standard active handling; monitor SLA and customer sentiment."
    )

    return EscalationRisk(
        ticket_id=ticket.ticket_id,
        risk_score=score,
        risk_level=level,  # type: ignore[arg-type]
        factors=factors or ["No elevated risk factors detected."],
        actual_escalated=actual_escalated,
        recommendation=recommendation,
    )


async def build_copilot_brief(
    *,
    ticket: Ticket,
    customer: CustomerProfile,
    memory: MemoryService,
    ticket_store: TicketStore,
    llm: GroqLLMClient,
) -> CopilotBrief:
    """Build advisory-only AI Support Copilot payload for a ticket."""
    similar = await find_similar_items(ticket=ticket, memory=memory, ticket_store=ticket_store)
    recs = build_recommendations(similar)
    risk = predict_escalation_risk(ticket=ticket, ticket_store=ticket_store)

    proven = [r.fix for r in recs if r.status == "proven"]
    avoid = [r.fix for r in recs if r.status == "avoid"]

    draft = (
        f"Hi {customer.name}, thanks for your patience regarding {ticket.subject}. "
        + (f"We are skipping previously ineffective step(s) ({'; '.join(avoid)}). " if avoid else "")
        + (
            f"Based on proven resolution history, let's apply '{proven[0]}' next."
            if proven
            else "I am reviewing your integration configuration and logs now and will share the targeted next step shortly."
        )
    )
    model_used = "rule-based-fallback"

    if llm.is_configured:
        try:
            prompt = (
                f"Customer: {customer.name} ({customer.company}, {customer.plan} plan)\n"
                f"<ticket_content>\n"
                f"Ticket: {ticket.ticket_id} | {ticket.integration} | {ticket.error_code or 'none'}\n"
                f"Subject: {ticket.subject}\nDescription: {ticket.description[:1200]}\n"
                f"</ticket_content>\n"
                f"Proven fixes to prioritize: {proven}\n"
                f"Failed fixes to avoid: {avoid}\n"
                f"Escalation risk: {risk.risk_level} ({risk.risk_score}/100)\n\n"
                "Draft a concise, empathetic customer reply (2-4 sentences). "
                "Do NOT claim unverified fixes are guaranteed. Return JSON: {\"draft_reply\": \"...\"}"
            )
            res, used = await llm.complete_json(
                system_prompt="You are SupportMind Copilot drafting editable replies for a human agent. Return JSON only.",
                user_prompt=prompt,
                schema_cls=_DraftReplyLLM,
            )
            if res.draft_reply.strip():
                draft = res.draft_reply.strip()
                model_used = used
        except Exception as exc:  # noqa: BLE001
            logger.warning("Copilot LLM draft fell back to deterministic template: %s", exc)

    return CopilotBrief(
        ticket_id=ticket.ticket_id,
        advisory_only=True,
        issue_summary=ticket.ai_summary or ticket.subject,
        similar_items=similar,
        recommendations=recs,
        draft_reply=draft,
        escalation_risk=risk,
        model_used=model_used,
    )


async def sync_ticket_outcome_to_memory(
    *,
    ticket: Ticket,
    customer: CustomerProfile,
    memory: MemoryService,
    ticket_store: TicketStore,
) -> bool:
    """Persist verified ticket outcomes (worked/failed) back into Hindsight without duplicates."""
    if ticket.outcome not in ("worked", "failed") or not ticket.fix_attempted.strip():
        return False

    # Deduplicate using immutable ticket_events marker
    marker = f"learning_synced:{ticket.outcome}"
    existing_events = ticket_store.list_events(ticket.ticket_id)
    if any(
        ev.event_type == "learning_synced"
        and ev.new_value
        and ev.new_value.get("outcome") == ticket.outcome
        and ev.new_value.get("fix_attempted") == ticket.fix_attempted.strip()
        for ev in existing_events
    ):
        return False

    facts = ExtractedFact(
        issue=ticket.subject,
        product_area=ticket.product_area,
        integration=ticket.integration,
        error_codes=[ticket.error_code] if ticket.error_code else [],
        fix_attempted=ticket.fix_attempted.strip(),
        outcome=ticket.outcome,
        sentiment_score=ticket.sentiment_score,
        resolved=(ticket.status in {"resolved", "closed"} and ticket.outcome == "worked"),
    )
    retained = await memory.retain_interaction(
        customer=customer,
        customer_message=f"[{ticket.ticket_id}] {ticket.subject}: {ticket.description[:300]}",
        agent_reply=f"Fix attempted: {ticket.fix_attempted} (outcome: {ticket.outcome}).",
        facts=facts,
    )
    if retained:
        with ticket_store._lock, ticket_store._connect() as conn:
            ticket_store._insert_event(
                conn,
                ticket_id=ticket.ticket_id,
                customer_id=ticket.customer_id,
                event_type="learning_synced",
                actor_type="system",
                actor_id=marker,
                new_value={
                    "outcome": ticket.outcome,
                    "fix_attempted": ticket.fix_attempted.strip(),
                },
            )
        return True
    return False
