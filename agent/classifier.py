"""Message classifier and post-turn structured fact extractor."""

from __future__ import annotations

import logging
import re

from agent.llm import GroqLLMClient
from agent.prompts import CLASSIFIER_SYSTEM_PROMPT, FACT_EXTRACTOR_SYSTEM_PROMPT
from memory.schemas import ClassificationResult, CustomerProfile, ExtractedFact

logger = logging.getLogger(__name__)

_INTEGRATIONS = ("Xero", "Tally", "Zoho", "Stripe", "Razorpay")
_ERROR_CODE_RE = re.compile(r"\b[A-Z]{2,}_[A-Z0-9_]{2,}\b|\b(?:ERR|HTTP|CODE)[_-]?\d{3,4}\b")


def heuristic_classify(message: str, customer: CustomerProfile | None = None) -> ClassificationResult:
    """Deterministic fallback classifier used when Groq is unavailable or unconfigured."""
    lower = message.lower()

    integration = "none"
    for name in _INTEGRATIONS:
        if name.lower() in lower:
            integration = name
            break
    if integration == "none" and customer and len(customer.integrations) == 1:
        integration = customer.integrations[0]

    product_area = "general"
    issue_category = "general_support"
    if any(k in lower for k in ("sync", "oauth", "token", "webhook", "export", "xero", "tally", "zoho")):
        product_area = "integrations"
        issue_category = f"{integration.lower()}_sync" if integration != "none" else "integration_sync"
    elif any(k in lower for k in ("stripe", "razorpay", "payment", "payout", "charge", "refund")):
        product_area = "payments"
        issue_category = f"{integration.lower()}_payment" if integration != "none" else "payment_gateway"
    elif any(k in lower for k in ("gst", "tax", "hsn", "tds")):
        product_area = "tax_compliance"
        issue_category = "tax_gst_calculation"
    elif any(k in lower for k in ("invoice", "pdf", "template", "numbering")):
        product_area = "invoicing"
        issue_category = "invoice_generation"
    elif any(k in lower for k in ("plan", "subscription", "billing", "seat", "upgrade")):
        product_area = "billing"
        issue_category = "subscription_billing"

    frustration = 2
    high_frust_markers = (
        "again", "third time", "3rd time", "still failing", "unacceptable",
        "already tried", "ridiculous", "losing money", "blocked", "broken",
        "weeks", "fed up", "escalate", "terrible", "useless", "furious",
    )
    hits = sum(1 for m in high_frust_markers if m in lower)
    if hits >= 2 or "!!" in message:
        frustration = 5
    elif hits == 1:
        frustration = 4
    elif any(k in lower for k in ("failing", "error", "doesn't work", "not working", "failed")):
        frustration = 3

    is_resolved = any(
        k in lower
        for k in (
            "that worked", "fixed it", "resolved now", "working now",
            "issue is resolved", "thank you, it works", "synced successfully",
        )
    )
    if is_resolved:
        frustration = 1

    urgency = "critical" if frustration >= 5 else ("high" if frustration == 4 else "medium")

    return ClassificationResult(
        issue_category=issue_category,
        product_area=product_area,
        integration=integration,
        urgency=urgency,  # type: ignore[arg-type]
        frustration=frustration,
        is_resolution_confirmation=is_resolved,
        summary=message.strip()[:160],
    )


def heuristic_extract_facts(
    message: str,
    reply: str,
    classification: ClassificationResult,
) -> ExtractedFact:
    """Deterministic fallback fact extractor when Groq JSON extraction is unavailable."""
    lower_msg = message.lower()
    lower_reply = reply.lower()
    error_codes = sorted(set(_ERROR_CODE_RE.findall(message)))

    outcome = "unknown"
    if classification.is_resolution_confirmation:
        outcome = "worked"
    elif any(
        p in lower_msg
        for p in ("didn't work", "did not work", "still failing", "already tried", "no luck", "same error")
    ):
        outcome = "failed"

    fix_attempted = ""
    fix_patterns = (
        ("re-authorize oauth", "Re-authorize OAuth2 integration token"),
        ("oauth", "Refresh OAuth2 token"),
        ("clear cache", "Clear browser cache and cookies"),
        ("browser cache", "Clear browser cache"),
        ("webhook secret", "Rotate webhook signing secret"),
        ("idempotency", "Enable idempotency key deduplication"),
        ("re-sync", "Trigger manual ledger re-sync"),
        ("api key", "Regenerate API key"),
        ("gstin", "Re-validate GSTIN mapping"),
        ("xml schema", "Update Tally XML export schema"),
        ("reconnect", "Disconnect and reconnect integration"),
    )
    for needle, label in fix_patterns:
        if needle in lower_msg or needle in lower_reply:
            fix_attempted = label
            break

    prefs: list[str] = []
    if any(p in lower_msg for p in ("short", "concise", "quick", "no fluff", "straight to")):
        prefs.append("prefers concise answers")
    if "email" in lower_msg:
        prefs.append("prefers email follow-up")

    promises: list[str] = []
    if "escalat" in lower_reply:
        promises.append("Offered Tier-2 escalation if unresolved")

    return ExtractedFact(
        issue=classification.summary or message[:120],
        product_area=classification.product_area,
        integration=classification.integration,
        error_codes=error_codes,
        fix_attempted=fix_attempted,
        outcome=outcome,  # type: ignore[arg-type]
        sentiment_score=classification.frustration,
        customer_preferences=prefs,
        promises_made=promises,
        resolved=classification.is_resolution_confirmation,
    )


async def classify_message(
    llm: GroqLLMClient,
    message: str,
    customer: CustomerProfile | None = None,
) -> ClassificationResult:
    """Classify incoming message with Groq JSON mode and heuristic fallback."""
    if not llm.is_configured:
        return heuristic_classify(message, customer)
    try:
        user_prompt = f"<customer_message>\n{message[:2000]}\n</customer_message>"
        result, _ = await llm.complete_json(
            system_prompt=CLASSIFIER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema_cls=ClassificationResult,
        )
        return result
    except Exception as exc:  # noqa: BLE001
        logger.warning("Classification fell back to heuristics: %s", exc)
        return heuristic_classify(message, customer)


async def extract_facts(
    llm: GroqLLMClient,
    message: str,
    reply: str,
    classification: ClassificationResult,
) -> ExtractedFact:
    """Extract structured support facts after an exchange, with heuristic fallback."""
    if not llm.is_configured:
        return heuristic_extract_facts(message, reply, classification)
    try:
        user_prompt = (
            f"Customer message:\n<customer_message>\n{message[:1800]}\n</customer_message>\n\n"
            f"Agent reply:\n{reply[:1800]}\n\n"
            f"Initial classification: {classification.model_dump_json()}"
        )
        facts, _ = await llm.complete_json(
            system_prompt=FACT_EXTRACTOR_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema_cls=ExtractedFact,
        )
        return facts
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fact extraction fell back to heuristics: %s", exc)
        return heuristic_extract_facts(message, reply, classification)
