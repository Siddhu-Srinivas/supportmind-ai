"""Support agent policies: frustration escalation, failed-fix avoidance, and phrase matching."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from memory.schemas import ClassificationResult, MemoryContextBundle, MemoryItem


@dataclass
class PolicyDecision:
    """Directives and telemetry computed from classification + recalled memory."""

    directives: list[str] = field(default_factory=list)
    should_escalate: bool = False
    is_recurring: bool = False
    is_high_frustration: bool = False
    avoid_fixes: list[str] = field(default_factory=list)
    preferred_fixes: list[str] = field(default_factory=list)
    suggested_quick_replies: list[str] = field(default_factory=list)


def evaluate_policy(
    *,
    classification: ClassificationResult,
    memory_bundle: MemoryContextBundle | None,
    memory_enabled: bool,
) -> PolicyDecision:
    """Evaluate support rules based on sentiment, recurrence, and fix history."""
    decision = PolicyDecision()

    if not memory_enabled or memory_bundle is None:
        decision.suggested_quick_replies = [
            "Here is the exact error code I see",
            "I already tried clearing cache",
            "Can you check my integration status?",
        ]
        return decision

    recent_high = any(s >= 4 for s in memory_bundle.sentiment_history[-2:])
    decision.is_high_frustration = classification.frustration >= 4 or (
        classification.frustration >= 3 and recent_high
    )
    decision.is_recurring = memory_bundle.recurrence_count >= 2
    decision.should_escalate = decision.is_high_frustration or decision.is_recurring
    decision.avoid_fixes = list(dict.fromkeys(memory_bundle.failed_fixes))
    decision.preferred_fixes = list(dict.fromkeys(memory_bundle.worked_fixes))

    if decision.avoid_fixes:
        decision.directives.append(
            "DO NOT suggest or repeat these previously FAILED fixes: "
            + "; ".join(decision.avoid_fixes)
        )

    if decision.preferred_fixes:
        decision.directives.append(
            "PRIORITIZE these previously SUCCESSFUL fixes: "
            + "; ".join(decision.preferred_fixes)
        )
    elif memory_bundle.global_memories:
        decision.directives.append(
            "Reference proven anonymized fixes from CloudLedger's global solutions bank when relevant."
        )

    if decision.is_high_frustration or decision.is_recurring:
        reason = []
        if decision.is_high_frustration:
            reason.append(f"high frustration ({classification.frustration}/5)")
        if decision.is_recurring:
            reason.append(f"recurring issue ({memory_bundle.recurrence_count + 1}x)")
        decision.directives.append(
            f"ESCALATION POLICY TRIGGERED ({', '.join(reason)}): Apologize briefly without fluff, "
            "skip basic Tier-1 checks, state the most promising targeted fix, and explicitly offer "
            "immediate Tier-2 human specialist handoff."
        )

    if not memory_bundle.personal_memories:
        decision.directives.append(
            "Memory bank is empty for this customer. Behave as a crisp support agent and ask 2-3 smart diagnostic questions."
        )
        decision.suggested_quick_replies = [
            "Which error code appears?",
            "It's on our Xero / Stripe setup",
            "This started right after our plan change",
        ]
    else:
        decision.suggested_quick_replies = [
            "Yes, that resolved the issue!",
            "Still seeing the same error after trying that",
            "Please escalate this to a specialist",
        ]

    return decision


_STOPWORDS = {
    "about", "after", "again", "already", "always", "another", "because", "before",
    "being", "between", "could", "customer", "during", "every", "first", "found",
    "from", "have", "issue", "issues", "just", "last", "more", "never", "other",
    "please", "problem", "reported", "should", "since", "still", "support", "system",
    "their", "there", "these", "thing", "think", "those", "through", "today", "tried",
    "using", "very", "what", "when", "where", "which", "while", "with", "would", "your",
    "cloudledger", "memory", "ticket", "fixed", "failed", "worked",
}


def annotate_used_phrases(reply: str, memories: list[MemoryItem]) -> list[MemoryItem]:
    """Identify meaningful phrases/keywords from each recalled memory that appear in the reply."""
    reply_lower = reply.lower()
    reply_tokens = set(re.findall(r"[a-z0-9_-]{3,}", reply_lower)) - _STOPWORDS
    annotated: list[MemoryItem] = []

    for mem in memories:
        matched: list[str] = []
        # Check error codes, integrations, dates, and fix names first
        candidates: list[str] = []
        meta = mem.metadata or {}
        for key in ("integration", "fix_attempted", "error_codes", "product_area"):
            val = meta.get(key, "")
            if val and val.lower() not in ("none", "unknown", "general"):
                candidates.append(val)
        if mem.occurred_at and len(mem.occurred_at) >= 10:
            candidates.append(mem.occurred_at[:10])

        for cand in candidates:
            for part in re.split(r"[,;]+", cand):
                p = part.strip()
                if len(p) >= 3 and p.lower() in reply_lower and p not in matched:
                    matched.append(p)

        mem_tokens = set(re.findall(r"[a-z0-9_-]{4,}", mem.text.lower())) - _STOPWORDS
        overlap = sorted(mem_tokens & reply_tokens)
        for tok in overlap[:5]:
            if not any(tok in m.lower() for m in matched):
                matched.append(tok)

        copy_item = mem.model_copy(update={"matched_phrases": matched[:6]})
        annotated.append(copy_item)

    return annotated
