"""Core SupportMind agent orchestrating recall, classification, policy, generation, and retain."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from agent.classifier import classify_message, extract_facts
from agent.llm import GroqLLMClient
from agent.policies import PolicyDecision, annotate_used_phrases, evaluate_policy
from agent.prompts import HANDOFF_SYSTEM_PROMPT, build_support_system_prompt
from memory.memory_service import MemoryService
from memory.schemas import (
    ChatTurn,
    ClassificationResult,
    CustomerProfile,
    HandoffBrief,
    MemoryContextBundle,
    MemoryItem,
)

logger = logging.getLogger(__name__)


class _HandoffSummaryLLM(BaseModel):
    summary: str
    sentiment_trend: str = "stable"
    recommended_next_step: str


class AgentTurnResult(BaseModel):
    """Complete result returned for a single customer chat turn."""

    reply: str
    customer_id: str
    memory_enabled: bool
    model_used: str
    classification: ClassificationResult
    personal_memories_recalled: list[MemoryItem] = []
    global_memories_recalled: list[MemoryItem] = []
    memories_retained: list[MemoryItem] = []
    reflection_summary: str | None = None
    should_escalate: bool = False
    avoided_fixes: list[str] = []
    preferred_fixes: list[str] = []
    suggested_quick_replies: list[str] = []
    memory_status: str = "ok"
    backend_mode: str = "hindsight_cloud"


class SupportAgent:
    """SupportMind stateful support agent backed by Hindsight memory and Groq LLMs."""

    def __init__(self, memory_service: MemoryService, llm_client: GroqLLMClient) -> None:
        self.memory = memory_service
        self.llm = llm_client

    def _build_offline_reply(
        self,
        *,
        customer: CustomerProfile,
        message: str,
        memory_enabled: bool,
        memory_bundle: MemoryContextBundle | None,
        classification: ClassificationResult,
        policy: PolicyDecision,
    ) -> str:
        """Deterministic high-quality fallback when Groq API is unreachable or unconfigured."""
        if not memory_enabled or memory_bundle is None or not memory_bundle.personal_memories:
            if classification.integration != "none":
                return (
                    f"Thanks for reaching out to CloudLedger Support, {customer.name}. "
                    f"I'd be happy to help investigate the {classification.integration} {classification.product_area} issue. "
                    "Could you share the exact error code you're seeing, when it started, and any steps you have already tried?"
                )
            return (
                f"Thanks for contacting CloudLedger Support, {customer.name}. "
                "To get this resolved quickly, could you let me know which integration or billing area is affected, "
                "any error code displayed, and what troubleshooting steps you've tried so far?"
            )

        # Memory ON with existing memories
        parts: list[str] = []
        if policy.is_high_frustration or policy.is_recurring:
            parts.append(
                f"I'm really sorry this {classification.integration if classification.integration != 'none' else classification.product_area} "
                "issue is still impacting your team, " + f"{customer.name}."
            )
        else:
            parts.append(f"Welcome back, {customer.name}.")

        latest = memory_bundle.personal_memories[0]
        date_hint = latest.occurred_at[:10] if latest.occurred_at else "recently"
        if classification.integration != "none":
            parts.append(
                f"I see from your {date_hint} ticket on your {classification.integration} setup that we already have full context."
            )

        if policy.avoid_fixes:
            parts.append(
                f"We are skipping the {len(policy.avoid_fixes)} earlier troubleshooting step(s) that already failed on your account."
            )

        if policy.preferred_fixes:
            parts.append(
                f"Since '{policy.preferred_fixes[0]}' resolved this for you previously, let's apply that directly right now."
            )
        elif memory_bundle.global_memories:
            global_tip = memory_bundle.global_memories[0].text
            parts.append(
                f"Based on a verified anonymized CloudLedger resolution for a similar issue: {global_tip}"
            )
        else:
            parts.append(
                "Let's jump straight to a targeted diagnostic on your integration logs rather than basic checks."
            )

        if policy.should_escalate:
            parts.append(
                "Because of the repeated impact, I can also escalate this directly to a Tier-2 billing engineer with a full handoff brief—just say the word."
            )

        return " ".join(parts)

    async def proactive_greeting(self, customer: CustomerProfile) -> dict[str, Any]:
        """Generate a proactive context-aware greeting when a customer opens chat."""
        if customer.is_new:
            return {
                "greeting": (
                    f"Hi {customer.name}! Welcome to CloudLedger Support. "
                    "How can I help with your invoicing, billing, or accounting integrations today?"
                ),
                "recalled_memories": [],
                "reflection_summary": None,
            }

        bundle = await self.memory.recall_context(
            customer_id=customer.customer_id,
            query=f"latest unresolved issue, integration, and recent interaction for {customer.name}",
            include_reflection=True,
        )
        if not bundle.personal_memories:
            return {
                "greeting": (
                    f"Hi {customer.name}! Welcome to CloudLedger Support. "
                    "How can I help you today?"
                ),
                "recalled_memories": [],
                "reflection_summary": bundle.reflection_summary,
            }

        latest = bundle.personal_memories[0]
        meta = latest.metadata or {}
        date_str = latest.occurred_at[:10] if latest.occurred_at else "recently"
        integration = meta.get("integration") or (
            customer.integrations[0] if customer.integrations else "CloudLedger"
        )
        issue = meta.get("issue") or "your recent issue"
        outcome = meta.get("outcome", "unknown")

        if self.llm.is_configured:
            try:
                prompt = (
                    f"Write a warm, 1-2 sentence proactive support greeting for {customer.name} ({customer.company}). "
                    f"Latest memory ({date_str}): {latest.text}. "
                    f"Reflection: {bundle.reflection_summary or 'N/A'}. "
                    "Ask naturally if their recent issue is resolved or if they're following up on it. Do not invent details."
                )
                text, _ = await self.llm.complete_text(
                    system_prompt="You are SupportMind for CloudLedger. Write concise, personalized support greetings.",
                    user_prompt=prompt,
                    temperature=0.3,
                    max_tokens=600,
                )
                return {
                    "greeting": text,
                    "recalled_memories": bundle.personal_memories[:3],
                    "reflection_summary": bundle.reflection_summary,
                }
            except Exception as exc:  # noqa: BLE001
                logger.warning("Proactive greeting LLM fallback: %s", exc)

        if outcome == "failed":
            greeting = (
                f"Welcome back, {customer.name}. I see your {integration} issue from {date_str} "
                f"({issue[:70]}) wasn't resolved yet—are you following up on that, or is something else blocking you?"
            )
        else:
            greeting = (
                f"Welcome back, {customer.name}! Checking in on your {integration} setup from {date_str} "
                f"({issue[:70]})—is everything still running smoothly, or can I help with something new?"
            )

        return {
            "greeting": greeting,
            "recalled_memories": bundle.personal_memories[:3],
            "reflection_summary": bundle.reflection_summary,
        }

    async def respond(
        self,
        *,
        customer: CustomerProfile,
        message: str,
        history: list[ChatTurn],
        memory_enabled: bool = True,
        retain_after_turn: bool = True,
    ) -> AgentTurnResult:
        """Execute the full SupportMind loop for a single message."""
        classification = await classify_message(self.llm, message, customer)

        memory_bundle: MemoryContextBundle | None = None
        if memory_enabled:
            recall_query = (
                f"{classification.issue_category} {classification.integration} "
                f"{classification.product_area} {message[:250]}"
            )
            memory_bundle = await self.memory.recall_context(
                customer_id=customer.customer_id,
                query=recall_query,
                include_reflection=True,
            )

        policy = evaluate_policy(
            classification=classification,
            memory_bundle=memory_bundle,
            memory_enabled=memory_enabled,
        )

        system_prompt = build_support_system_prompt(
            customer=customer,
            memory_enabled=memory_enabled,
            memory_bundle=memory_bundle,
            classification=classification,
            policy_directives=policy.directives,
        )

        # Windowed history (last 6 turns)
        llm_history = [
            {
                "role": "user" if t.role == "customer" else "assistant",
                "content": t.content[:1000],
            }
            for t in history[-6:]
        ]
        wrapped_user_message = (
            f"<customer_message>\n{message}\n</customer_message>\n\n"
            "Respond directly to the customer as SupportMind."
        )

        model_used = "rule-based-fallback"
        if self.llm.is_configured:
            try:
                reply, model_used = await self.llm.complete_text(
                    system_prompt=system_prompt,
                    user_prompt=wrapped_user_message,
                    history=llm_history,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("LLM reply failed, using offline fallback: %s", exc)
                reply = self._build_offline_reply(
                    customer=customer,
                    message=message,
                    memory_enabled=memory_enabled,
                    memory_bundle=memory_bundle,
                    classification=classification,
                    policy=policy,
                )
        else:
            reply = self._build_offline_reply(
                customer=customer,
                message=message,
                memory_enabled=memory_enabled,
                memory_bundle=memory_bundle,
                classification=classification,
                policy=policy,
            )

        personal_recalled = (
            annotate_used_phrases(reply, memory_bundle.personal_memories)
            if memory_bundle
            else []
        )
        global_recalled = (
            annotate_used_phrases(reply, memory_bundle.global_memories)
            if memory_bundle
            else []
        )

        retained_items: list[MemoryItem] = []
        if memory_enabled and retain_after_turn:
            facts = await extract_facts(self.llm, message, reply, classification)
            retained_items = await self.memory.retain_interaction(
                customer=customer,
                customer_message=message,
                agent_reply=reply,
                facts=facts,
            )

        memory_status = (
            "disabled"
            if not memory_enabled
            else ("degraded" if (memory_bundle and memory_bundle.memory_status == "degraded") or (retain_after_turn and not retained_items and self.memory.health_status == "degraded") else "ok")
        )
        return AgentTurnResult(
            reply=reply,
            customer_id=customer.customer_id,
            memory_enabled=memory_enabled,
            model_used=model_used,
            classification=classification,
            personal_memories_recalled=personal_recalled,
            global_memories_recalled=global_recalled,
            memories_retained=retained_items,
            reflection_summary=memory_bundle.reflection_summary if memory_bundle else None,
            should_escalate=policy.should_escalate,
            avoided_fixes=policy.avoid_fixes,
            preferred_fixes=policy.preferred_fixes,
            suggested_quick_replies=policy.suggested_quick_replies,
            memory_status=memory_status,
            backend_mode=memory_bundle.backend_mode if memory_bundle else self.memory.backend_mode,
        )

    async def stream_respond(
        self,
        *,
        customer: CustomerProfile,
        message: str,
        history: list[ChatTurn],
        memory_enabled: bool = True,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream SSE events for recall -> tokens -> retain/done."""
        classification = await classify_message(self.llm, message, customer)
        memory_bundle: MemoryContextBundle | None = None
        if memory_enabled:
            recall_query = (
                f"{classification.issue_category} {classification.integration} "
                f"{classification.product_area} {message[:250]}"
            )
            memory_bundle = await self.memory.recall_context(
                customer_id=customer.customer_id,
                query=recall_query,
                include_reflection=True,
            )

        policy = evaluate_policy(
            classification=classification,
            memory_bundle=memory_bundle,
            memory_enabled=memory_enabled,
        )
        yield {
            "event": "context",
            "data": {
                "classification": classification.model_dump(),
                "personal_memories": [
                    m.model_dump() for m in (memory_bundle.personal_memories if memory_bundle else [])
                ],
                "global_memories": [
                    m.model_dump() for m in (memory_bundle.global_memories if memory_bundle else [])
                ],
                "reflection_summary": memory_bundle.reflection_summary if memory_bundle else None,
                "should_escalate": policy.should_escalate,
                "avoided_fixes": policy.avoid_fixes,
                "preferred_fixes": policy.preferred_fixes,
            },
        }

        system_prompt = build_support_system_prompt(
            customer=customer,
            memory_enabled=memory_enabled,
            memory_bundle=memory_bundle,
            classification=classification,
            policy_directives=policy.directives,
        )
        llm_history = [
            {
                "role": "user" if t.role == "customer" else "assistant",
                "content": t.content[:1000],
            }
            for t in history[-6:]
        ]
        wrapped_user_message = (
            f"<customer_message>\n{message}\n</customer_message>\n\n"
            "Respond directly to the customer as SupportMind."
        )

        chunks: list[str] = []
        model_used = "rule-based-fallback"
        if self.llm.is_configured:
            try:
                async for token, used_model in self.llm.stream_text(
                    system_prompt=system_prompt,
                    user_prompt=wrapped_user_message,
                    history=llm_history,
                ):
                    model_used = used_model
                    chunks.append(token)
                    yield {"event": "token", "data": {"token": token}}
            except Exception as exc:  # noqa: BLE001
                logger.warning("Streaming error, falling back offline: %s", exc)

        if not chunks:
            fallback = self._build_offline_reply(
                customer=customer,
                message=message,
                memory_enabled=memory_enabled,
                memory_bundle=memory_bundle,
                classification=classification,
                policy=policy,
            )
            chunks.append(fallback)
            yield {"event": "token", "data": {"token": fallback}}

        full_reply = "".join(chunks)
        personal_recalled = (
            annotate_used_phrases(full_reply, memory_bundle.personal_memories)
            if memory_bundle
            else []
        )
        global_recalled = (
            annotate_used_phrases(full_reply, memory_bundle.global_memories)
            if memory_bundle
            else []
        )

        retained_items: list[MemoryItem] = []
        if memory_enabled:
            facts = await extract_facts(self.llm, message, full_reply, classification)
            retained_items = await self.memory.retain_interaction(
                customer=customer,
                customer_message=message,
                agent_reply=full_reply,
                facts=facts,
            )

        stream_memory_status = (
            "disabled"
            if not memory_enabled
            else ("degraded" if (memory_bundle and memory_bundle.memory_status == "degraded") or (not retained_items and self.memory.health_status == "degraded") else "ok")
        )
        result = AgentTurnResult(
            reply=full_reply,
            customer_id=customer.customer_id,
            memory_enabled=memory_enabled,
            model_used=model_used,
            classification=classification,
            personal_memories_recalled=personal_recalled,
            global_memories_recalled=global_recalled,
            memories_retained=retained_items,
            reflection_summary=memory_bundle.reflection_summary if memory_bundle else None,
            should_escalate=policy.should_escalate,
            avoided_fixes=policy.avoid_fixes,
            preferred_fixes=policy.preferred_fixes,
            suggested_quick_replies=policy.suggested_quick_replies,
            memory_status=stream_memory_status,
            backend_mode=memory_bundle.backend_mode if memory_bundle else self.memory.backend_mode,
        )
        yield {"event": "done", "data": result.model_dump()}

    async def generate_handoff_brief(
        self,
        *,
        customer: CustomerProfile,
        history: list[ChatTurn],
    ) -> HandoffBrief:
        """Generate a one-click memory-backed human escalation brief."""
        memories = await self.memory.list_customer_memories(customer.customer_id, limit=50)
        reflection = await self.memory.refresh_reflection(customer.customer_id)

        timeline: list[str] = []
        worked: list[str] = []
        failed: list[str] = []
        prefs: list[str] = []
        promises: list[str] = []
        sentiments: list[int] = []

        for m in memories:
            meta = m.metadata or {}
            ts = (m.occurred_at or "")[:10] or "past"
            issue = meta.get("issue") or m.text[:90]
            outcome = meta.get("outcome", "unknown")
            timeline.append(f"[{ts}] {issue} (outcome: {outcome})")

            fix = meta.get("fix_attempted", "").strip()
            if fix and outcome == "worked" and fix not in worked:
                worked.append(fix)
            elif fix and outcome == "failed" and fix not in failed:
                failed.append(fix)

            if meta.get("preferences"):
                for p in meta["preferences"].split(","):
                    if p.strip() and p.strip() not in prefs:
                        prefs.append(p.strip())
            if meta.get("promises"):
                for pr in meta["promises"].split(","):
                    if pr.strip() and pr.strip() not in promises:
                        promises.append(pr.strip())
            if meta.get("sentiment_score"):
                try:
                    sentiments.append(int(meta["sentiment_score"]))
                except ValueError:
                    pass

        current_sentiment = sentiments[-1] if sentiments else customer.current_sentiment
        trend = "stable"
        if len(sentiments) >= 2:
            if sentiments[-1] > sentiments[0]:
                trend = "worsening"
            elif sentiments[-1] < sentiments[0]:
                trend = "improving"
        if current_sentiment >= 4:
            trend = "critical" if current_sentiment == 5 else "worsening"

        summary = (
            f"{customer.name} ({customer.company}, {customer.plan} plan) has {len(memories)} "
            f"recorded support memories across {', '.join(customer.integrations) or 'CloudLedger'}. "
            f"Failed fixes to avoid: {', '.join(failed) or 'none'}. "
            f"Previously working fixes: {', '.join(worked) or 'none'}."
        )
        next_step = (
            f"Skip failed steps ({', '.join(failed)}). " if failed else ""
        ) + (
            f"Verify/re-apply '{worked[0]}' and inspect backend audit logs."
            if worked
            else "Inspect tenant webhook/OAuth token audit logs directly and send proactive status update."
        )

        if self.llm.is_configured and memories:
            try:
                user_prompt = (
                    f"Customer: {customer.name} ({customer.company}, {customer.plan})\n"
                    f"Reflection: {reflection}\n"
                    f"Timeline:\n" + "\n".join(timeline[-8:]) + "\n"
                    f"Worked: {worked}\nFailed: {failed}\n"
                    f"Recent chat:\n" + "\n".join(f"{t.role}: {t.content[:200]}" for t in history[-4:])
                )
                llm_brief, _ = await self.llm.complete_json(
                    system_prompt=HANDOFF_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    schema_cls=_HandoffSummaryLLM,
                )
                summary = llm_brief.summary
                trend = llm_brief.sentiment_trend
                next_step = llm_brief.recommended_next_step
            except Exception as exc:  # noqa: BLE001
                logger.warning("Handoff LLM summary fallback: %s", exc)

        return HandoffBrief(
            customer_id=customer.customer_id,
            customer_name=customer.name,
            company=customer.company,
            plan=customer.plan,
            generated_at=datetime.now(UTC).isoformat(),
            summary=summary,
            timeline=timeline[-10:],
            fixes_tried_and_worked=worked,
            fixes_tried_and_failed=failed,
            current_sentiment=current_sentiment,
            sentiment_trend=trend,
            customer_preferences=prefs or [customer.preferred_tone],
            open_promises=promises,
            recommended_next_step=next_step,
            reflect_insight=reflection,
        )
