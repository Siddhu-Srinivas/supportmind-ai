"""High-level SupportMind memory service orchestrating isolated customer banks and global fix knowledge."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

from backend.config import GLOBAL_SOLUTIONS_BANK_ID, Settings, customer_bank_id
from memory.hindsight_wrapper import (
    MemoryBackendError,
    MemoryBackendProtocol,
    create_memory_backend,
)
from memory.pii import contains_pii, redact_pii
from memory.schemas import (
    CustomerProfile,
    ExtractedFact,
    FixStat,
    MemoryContextBundle,
    MemoryItem,
    SentimentPoint,
)

logger = logging.getLogger(__name__)


def _parse_int(val: Any, default: int = 3) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def extract_fix_signals(memories: list[MemoryItem]) -> tuple[list[str], list[str], list[int]]:
    """Extract failed fixes, worked fixes, and sentiment scores from recalled memories."""
    failed: list[str] = []
    worked: list[str] = []
    sentiments: list[int] = []

    for m in memories:
        meta = m.metadata or {}
        outcome = meta.get("outcome", "").lower()
        fix = meta.get("fix_attempted", "").strip()
        if not fix:
            # Heuristic parse from memory text if metadata omitted by remote consolidation
            match_attempt = re.search(
                r"fix attempted:\s*([^.(;\n]+?)\s*\(outcome:\s*(worked|failed)\)",
                m.text,
                re.IGNORECASE,
            )
            if match_attempt:
                cand_fix = match_attempt.group(1).strip()
                cand_out = match_attempt.group(2).lower()
                if cand_out == "failed" and cand_fix not in failed:
                    failed.append(cand_fix)
                elif cand_out == "worked" and cand_fix not in worked:
                    worked.append(cand_fix)
            else:
                match_failed = re.search(
                    r"(?:failed fix:\s*([^.;\n]+)|([^.;\n]+?)\s+failed to resolve)",
                    m.text,
                    re.IGNORECASE,
                )
                match_worked = re.search(
                    r"(?:worked fix:\s*([^.;\n]+)|([^.;\n]+?)\s+successfully resolved)",
                    m.text,
                    re.IGNORECASE,
                )
                if match_failed:
                    val = (match_failed.group(1) or match_failed.group(2) or "").strip()
                    if val and val not in failed:
                        failed.append(val)
                if match_worked:
                    val = (match_worked.group(1) or match_worked.group(2) or "").strip()
                    if val and val not in worked:
                        worked.append(val)
        else:
            if outcome == "failed" and fix not in failed:
                failed.append(fix)
            elif outcome == "worked" and fix not in worked:
                worked.append(fix)

        if "sentiment_score" in meta:
            score = max(1, min(5, _parse_int(meta.get("sentiment_score"), 3)))
            sentiments.append(score)
        else:
            sent_match = re.search(r"frustration(?:\s+level)?[:\s]+(\d)/5", m.text, re.IGNORECASE)
            if sent_match:
                sentiments.append(max(1, min(5, int(sent_match.group(1)))))

    return failed, worked, sentiments


class MemoryService:
    """Domain-level memory orchestrator with strict customer isolation and PII redaction."""

    def __init__(
        self,
        backend: MemoryBackendProtocol | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.backend = backend or create_memory_backend(settings)
        self._reflection_cache: dict[str, str] = {}
        self._turn_counter: dict[str, int] = {}
        self._health_status: str = "ok"

    @property
    def backend_mode(self) -> str:
        return getattr(self.backend, "mode", "local_fallback")

    @property
    def health_status(self) -> str:
        return self._health_status

    async def ensure_customer_bank(self, customer: CustomerProfile) -> str:
        """Create/ensure the isolated Hindsight bank for a customer."""
        bank_id = customer_bank_id(customer.customer_id)
        try:
            await self.backend.ensure_bank(
                bank_id=bank_id,
                name=f"CloudLedger Support - {customer.name}",
                mission=(
                    f"Remember support history, integrations ({', '.join(customer.integrations)}), "
                    "attempted fixes, outcomes, frustration levels, and preferences for this customer."
                ),
            )
        except MemoryBackendError as exc:
            logger.warning("ensure_customer_bank degraded for %s: %s", customer.customer_id, exc)
        return bank_id

    async def ensure_global_bank(self) -> str:
        """Create/ensure the shared anonymized global solutions bank."""
        try:
            await self.backend.ensure_bank(
                bank_id=GLOBAL_SOLUTIONS_BANK_ID,
                name="CloudLedger Global Anonymized Fix Knowledge",
                mission=(
                    "Store and retrieve anonymized problem -> fix -> outcome patterns across "
                    "CloudLedger customers without any personally identifiable information."
                ),
            )
        except MemoryBackendError as exc:
            logger.warning("ensure_global_bank degraded: %s", exc)
        return GLOBAL_SOLUTIONS_BANK_ID

    async def recall_context(
        self,
        customer_id: str,
        query: str,
        *,
        include_reflection: bool = True,
    ) -> MemoryContextBundle:
        """Recall personal customer memories, global solutions, and synthesized reflection."""
        bank_id = customer_bank_id(customer_id)
        personal: list[MemoryItem] = []
        global_items: list[MemoryItem] = []
        reflection_summary: str | None = self._reflection_cache.get(customer_id)
        degraded_reason: str | None = None

        try:
            personal = await self.backend.recall(
                bank_id=bank_id,
                query=query,
                budget="mid",
                source="personal",
            )
        except MemoryBackendError as exc:
            logger.error("Personal recall failed for %s: %s", customer_id, exc)
            self._health_status = "degraded"
            degraded_reason = str(exc)

        try:
            global_items = await self.backend.recall(
                bank_id=GLOBAL_SOLUTIONS_BANK_ID,
                query=query,
                budget="low",
                source="global",
            )
        except MemoryBackendError as exc:
            logger.error("Global recall failed: %s", exc)
            self._health_status = "degraded"
            degraded_reason = degraded_reason or str(exc)

        if not degraded_reason:
            self._health_status = "ok"

        if include_reflection and personal:
            try:
                reflection_summary = await self.backend.reflect(
                    bank_id=bank_id,
                    query=(
                        "Summarize this customer's technical environment, recurring issues, "
                        "communication preferences, fixes that failed, and fixes that worked."
                    ),
                    budget="low",
                )
                if reflection_summary:
                    self._reflection_cache[customer_id] = reflection_summary
            except MemoryBackendError as exc:
                logger.warning("Reflect failed for %s: %s", customer_id, exc)

        failed, worked, sentiments = extract_fix_signals(personal)

        # Count recurring mentions of similar issue keywords in personal memories
        q_words = {w for w in re.findall(r"[a-z0-9_]{4,}", query.lower())}
        recurrence = sum(
            1
            for m in personal
            if len(q_words & set(re.findall(r"[a-z0-9_]{4,}", m.text.lower()))) >= 2
        )

        return MemoryContextBundle(
            personal_memories=personal,
            global_memories=global_items,
            reflection_summary=reflection_summary,
            failed_fixes=failed,
            worked_fixes=worked,
            sentiment_history=sentiments,
            recurrence_count=recurrence,
            memory_status="degraded" if degraded_reason else "ok",
            backend_mode="hindsight_cloud"
            if self.backend_mode == "hindsight_cloud"
            else "local_fallback",
            degraded_reason=degraded_reason,
        )

    async def retain_interaction(
        self,
        customer: CustomerProfile,
        customer_message: str,
        agent_reply: str,
        facts: ExtractedFact,
        *,
        timestamp: str | None = None,
    ) -> list[MemoryItem]:
        """Retain structured self-contained memories into the customer's bank and, if resolved, global bank."""
        bank_id = customer_bank_id(customer.customer_id)
        ts = timestamp or datetime.now(UTC).isoformat()
        date_label = ts[:10]

        error_str = f" Error codes: {', '.join(facts.error_codes)}." if facts.error_codes else ""
        fix_str = (
            f" Fix attempted: {facts.fix_attempted} (outcome: {facts.outcome})."
            if facts.fix_attempted
            else ""
        )
        pref_str = (
            f" Preferences: {', '.join(facts.customer_preferences)}."
            if facts.customer_preferences
            else ""
        )
        promise_str = (
            f" Agent promised: {', '.join(facts.promises_made)}."
            if facts.promises_made
            else ""
        )

        personal_content = (
            f"[{date_label}] Customer {customer.name} ({customer.plan} plan, "
            f"integration: {facts.integration}) reported {facts.product_area} issue: "
            f"{facts.issue or customer_message[:140]}.{error_str}{fix_str}"
            f" Frustration: {facts.sentiment_score}/5.{pref_str}{promise_str}"
        )

        metadata = {
            "customer_id": customer.customer_id,
            "issue": facts.issue[:160],
            "product_area": facts.product_area,
            "integration": facts.integration,
            "fix_attempted": facts.fix_attempted[:160],
            "outcome": facts.outcome,
            "sentiment_score": str(facts.sentiment_score),
            "preferences": ", ".join(facts.customer_preferences)[:160],
            "promises": ", ".join(facts.promises_made)[:160],
            "resolved": str(facts.resolved).lower(),
            "error_codes": ", ".join(facts.error_codes)[:120],
        }
        tags = [
            f"area:{facts.product_area}",
            f"integration:{facts.integration}",
            f"outcome:{facts.outcome}",
        ]

        retained_items: list[MemoryItem] = []
        try:
            await self.ensure_customer_bank(customer)
            await self.backend.retain(
                bank_id=bank_id,
                content=personal_content,
                context="support_interaction",
                timestamp=ts,
                metadata=metadata,
                tags=tags,
            )
            retained_items.append(
                MemoryItem(
                    id=f"ret-{customer.customer_id}-{ts}",
                    text=personal_content,
                    memory_type="experience",
                    source="personal",
                    score=1.0,
                    occurred_at=ts,
                    context="support_interaction",
                    metadata=metadata,
                    tags=tags,
                )
            )
        except MemoryBackendError as exc:
            self._health_status = "degraded"
            logger.error(
                "CRITICAL: Memory retain failed for customer_id=%s backend=%s: %s",
                customer.customer_id,
                self.backend_mode,
                exc,
            )

        # Retain anonymized problem -> fix -> outcome to global bank when resolved and fix worked
        if (facts.resolved or facts.outcome == "worked") and facts.fix_attempted:
            await self.retain_global_solution(
                customer=customer,
                issue=facts.issue or customer_message[:140],
                product_area=facts.product_area,
                integration=facts.integration,
                error_codes=facts.error_codes,
                fix=facts.fix_attempted,
                outcome="worked",
                timestamp=ts,
            )

        # Periodic reflection refresh every 3 turns
        count = self._turn_counter.get(customer.customer_id, 0) + 1
        self._turn_counter[customer.customer_id] = count
        if count % 3 == 0:
            await self.refresh_reflection(customer.customer_id)

        return retained_items

    async def retain_global_solution(
        self,
        *,
        customer: CustomerProfile | None,
        issue: str,
        product_area: str,
        integration: str,
        error_codes: list[str],
        fix: str,
        outcome: str = "worked",
        timestamp: str | None = None,
    ) -> str | None:
        """Strip all PII/tenant identifiers and retain an anonymized fix entry into the global bank."""
        extra_terms: list[str] = []
        if customer:
            extra_terms.extend([customer.name, customer.company, customer.email, customer.customer_id])
            extra_terms.extend(part for part in customer.name.split() if len(part) > 2)

        raw_entry = (
            f"Problem ({product_area}, integration={integration}, "
            f"errors={', '.join(error_codes) or 'none'}): {issue} -> "
            f"Fix: {fix} -> Outcome: {outcome}."
        )
        anonymized = redact_pii(raw_entry, extra_terms=extra_terms)
        anonymized_fix = redact_pii(fix, extra_terms=extra_terms)[:160]
        if contains_pii(anonymized, extra_terms=extra_terms) or contains_pii(
            anonymized_fix, extra_terms=extra_terms
        ):
            logger.error(
                "Blocked global solution retain: PII/identifier detected after redaction "
                "(integration=%s, area=%s).",
                integration,
                product_area,
            )
            return None

        try:
            await self.ensure_global_bank()
            await self.backend.retain(
                bank_id=GLOBAL_SOLUTIONS_BANK_ID,
                content=anonymized,
                context="global_resolution",
                timestamp=timestamp,
                metadata={
                    "product_area": redact_pii(product_area, extra_terms=extra_terms)[:80],
                    "integration": redact_pii(integration, extra_terms=extra_terms)[:80],
                    "fix_attempted": anonymized_fix,
                    "outcome": outcome,
                    "anonymized": "true",
                },
                tags=[f"area:{product_area}", f"integration:{integration}", f"outcome:{outcome}"],
            )
            return anonymized
        except MemoryBackendError as exc:
            self._health_status = "degraded"
            logger.error("Global retain failed: %s", exc)
            return None

    async def refresh_reflection(self, customer_id: str) -> str | None:
        """Trigger Hindsight REFLECT to synthesize higher-level customer insights."""
        bank_id = customer_bank_id(customer_id)
        try:
            summary = await self.backend.reflect(
                bank_id=bank_id,
                query=(
                    "Synthesize high-level insights for this customer: preferred tone, "
                    "integrations used, triggers for frustration, fixes that failed vs worked."
                ),
                budget="low",
            )
            if summary:
                self._reflection_cache[customer_id] = summary
            return summary
        except MemoryBackendError as exc:
            logger.warning("Refresh reflection failed for %s: %s", customer_id, exc)
            return None

    async def list_customer_memories(self, customer_id: str, limit: int = 100) -> list[MemoryItem]:
        """List stored memories strictly from this customer's bank."""
        bank_id = customer_bank_id(customer_id)
        try:
            return await self.backend.list_memories(bank_id=bank_id, limit=limit)
        except MemoryBackendError as exc:
            logger.warning("list_customer_memories failed for %s: %s", customer_id, exc)
            return []

    async def get_sentiment_timeline(self, customer_id: str) -> list[SentimentPoint]:
        """Build chronological sentiment timeline from customer's memory bank."""
        memories = await self.list_customer_memories(customer_id, limit=100)
        points: list[SentimentPoint] = []
        for idx, m in enumerate(memories):
            meta = m.metadata or {}
            score = max(1, min(5, _parse_int(meta.get("sentiment_score"), 3)))
            ts = m.occurred_at or f"interaction-{idx + 1}"
            label = ts[:10] if len(ts) >= 10 else ts
            points.append(
                SentimentPoint(
                    timestamp=ts,
                    score=score,
                    label=label,
                    issue=meta.get("issue") or m.text[:60],
                    outcome=meta.get("outcome", "unknown"),
                )
            )
        points.sort(key=lambda p: p.timestamp)
        return points

    async def get_fix_effectiveness(self, customer_id: str) -> list[FixStat]:
        """Aggregate worked/failed counts per fix across customer bank + global bank."""
        personal = await self.list_customer_memories(customer_id, limit=100)
        try:
            global_items = await self.backend.list_memories(GLOBAL_SOLUTIONS_BANK_ID, limit=100)
        except MemoryBackendError:
            global_items = []

        stats: dict[tuple[str, str], dict[str, Any]] = {}
        for source_label, items in (("personal", personal), ("global", global_items)):
            for m in items:
                meta = m.metadata or {}
                fix = meta.get("fix_attempted", "").strip()
                outcome = meta.get("outcome", "unknown").lower()
                if not fix or outcome not in ("worked", "failed"):
                    continue
                key = (fix, source_label)
                bucket = stats.setdefault(
                    key,
                    {
                        "fix_name": fix,
                        "issue_category": meta.get("product_area", "general"),
                        "integration": meta.get("integration", "none"),
                        "worked": 0,
                        "failed": 0,
                        "source": source_label,
                    },
                )
                if outcome == "worked":
                    bucket["worked"] += 1
                else:
                    bucket["failed"] += 1

        results: list[FixStat] = []
        for bucket in stats.values():
            total = bucket["worked"] + bucket["failed"]
            rate = round(bucket["worked"] / total, 2) if total > 0 else 0.0
            results.append(
                FixStat(
                    fix_name=bucket["fix_name"],
                    issue_category=bucket["issue_category"],
                    integration=bucket["integration"],
                    worked_count=bucket["worked"],
                    failed_count=bucket["failed"],
                    success_rate=rate,
                    source=bucket["source"],
                )
            )
        results.sort(key=lambda s: (s.source == "personal", s.success_rate, s.worked_count), reverse=True)
        return results

    async def close(self) -> None:
        await self.backend.close()
