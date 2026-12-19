"""Pydantic schemas for SupportMind memory records, customers, and analytics."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class MemoryItem(BaseModel):
    """A single recalled or retained memory unit surfaced to the agent and UI."""

    id: str
    text: str
    memory_type: str = "experience"
    source: Literal["personal", "global"] = "personal"
    score: float = 0.0
    occurred_at: str | None = None
    context: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    matched_phrases: list[str] = Field(default_factory=list)


class ExtractedFact(BaseModel):
    """Structured facts extracted after each customer-agent turn."""

    issue: str = ""
    product_area: str = "general"
    integration: str = "none"
    error_codes: list[str] = Field(default_factory=list)
    fix_attempted: str = ""
    outcome: Literal["worked", "failed", "unknown"] = "unknown"
    sentiment_score: int = Field(default=3, ge=1, le=5)
    customer_preferences: list[str] = Field(default_factory=list)
    promises_made: list[str] = Field(default_factory=list)
    resolved: bool = False


class ClassificationResult(BaseModel):
    """Issue classification for an incoming customer message."""

    issue_category: str = "general_billing"
    product_area: str = "invoicing"
    integration: str = "none"
    urgency: Literal["low", "medium", "high", "critical"] = "medium"
    frustration: int = Field(default=2, ge=1, le=5)
    is_resolution_confirmation: bool = False
    summary: str = ""


class SentimentPoint(BaseModel):
    """Single point on a customer's frustration/sentiment timeline."""

    timestamp: str
    score: int = Field(ge=1, le=5)
    label: str
    issue: str = ""
    outcome: str = "unknown"


class FixStat(BaseModel):
    """Aggregated effectiveness stats for a troubleshooting fix."""

    fix_name: str
    issue_category: str = "general"
    integration: str = "none"
    worked_count: int = 0
    failed_count: int = 0
    success_rate: float = 0.0
    source: Literal["personal", "global"] = "personal"


class CustomerProfile(BaseModel):
    """Customer metadata for CloudLedger support."""

    customer_id: str
    name: str
    company: str
    email: str
    plan: str
    integrations: list[str] = Field(default_factory=list)
    preferred_tone: str = "concise"
    preferred_channel: str = "chat"
    avatar_initials: str = "CL"
    is_new: bool = False
    current_sentiment: int = 3
    tags: list[str] = Field(default_factory=list)


class TicketRecord(BaseModel):
    """Historical or seeded ticket entry for a customer."""

    ticket_id: str
    timestamp: str
    issue: str
    product_area: str
    integration: str
    error_code: str | None = None
    customer_message: str
    agent_reply: str
    fix_attempted: str
    outcome: Literal["worked", "failed", "unknown"]
    sentiment_score: int = Field(ge=1, le=5)
    preferences_noted: list[str] = Field(default_factory=list)
    promises_made: list[str] = Field(default_factory=list)


TicketStatus = Literal["open", "in_progress", "pending", "resolved", "closed"]
TicketPriority = Literal["low", "medium", "high", "critical"]


class TicketEvent(BaseModel):
    """Append-only audit trail entry for a ticket mutation."""

    event_id: str
    ticket_id: str
    customer_id: str
    actor_type: Literal["customer", "agent", "system"] = "system"
    actor_id: str = "supportmind"
    event_type: str
    old_value: dict[str, str | int | None] | None = None
    new_value: dict[str, str | int | None] | None = None
    created_at: str


class Ticket(BaseModel):
    """Persistent smart support ticket stored in SQLite."""

    ticket_id: str
    customer_id: str
    session_id: str | None = None
    subject: str
    description: str
    issue_category: str = "general_support"
    product_area: str = "general"
    integration: str = "none"
    error_code: str | None = None
    status: TicketStatus = "open"
    priority: TicketPriority = "medium"
    outcome: Literal["worked", "failed", "unknown"] = "unknown"
    sentiment_score: int = Field(default=3, ge=1, le=5)
    assignee_id: str | None = None
    ai_summary: str | None = None
    fix_attempted: str = ""
    sla_due_at: str | None = None
    sla_breached: bool = False
    first_response_at: str | None = None
    resolved_at: str | None = None
    version: int = 1
    created_at: str
    updated_at: str


class SimilarItem(BaseModel):
    """Semantically/lexically similar historical ticket or Hindsight memory."""

    id: str
    source: Literal["ticket", "personal_memory", "global_memory"]
    title: str
    integration: str = "none"
    error_code: str | None = None
    fix_attempted: str = ""
    outcome: Literal["worked", "failed", "unknown"] = "unknown"
    score: float = 0.0
    occurred_at: str | None = None


class ResolutionRecommendation(BaseModel):
    """Evidence-backed troubleshooting recommendation distinguishing proven vs avoided fixes."""

    fix: str
    status: Literal["proven", "avoid", "unverified"]
    confidence: Literal["high", "medium", "low"]
    worked_count: int = 0
    failed_count: int = 0
    source_refs: list[str] = Field(default_factory=list)
    rationale: str


class RootCauseCluster(BaseModel):
    """Deterministic pattern cluster across recurring tickets with evidence-based hypothesis."""

    cluster_key: str
    integration: str
    error_code: str | None = None
    issue_category: str
    ticket_count: int
    open_count: int
    failed_count: int
    avg_sentiment: float
    ticket_ids: list[str] = Field(default_factory=list)
    hypothesis: str
    status: Literal["hypothesis"] = "hypothesis"


class EscalationRisk(BaseModel):
    """Transparent 0-100 escalation risk score kept distinct from actual escalation history."""

    ticket_id: str
    risk_score: int = Field(ge=0, le=100)
    risk_level: Literal["low", "medium", "high", "critical"]
    factors: list[str] = Field(default_factory=list)
    actual_escalated: bool = False
    recommendation: str


class CopilotBrief(BaseModel):
    """Advisory-only AI Support Copilot payload for an active ticket."""

    ticket_id: str
    advisory_only: bool = True
    issue_summary: str
    similar_items: list[SimilarItem] = Field(default_factory=list)
    recommendations: list[ResolutionRecommendation] = Field(default_factory=list)
    draft_reply: str
    escalation_risk: EscalationRisk
    model_used: str = "rule-based-fallback"


class HandoffBrief(BaseModel):
    """One-click memory-backed summary for a human support specialist."""

    customer_id: str
    customer_name: str
    company: str
    plan: str
    generated_at: str
    summary: str
    timeline: list[str] = Field(default_factory=list)
    fixes_tried_and_worked: list[str] = Field(default_factory=list)
    fixes_tried_and_failed: list[str] = Field(default_factory=list)
    current_sentiment: int = 3
    sentiment_trend: str = "stable"
    customer_preferences: list[str] = Field(default_factory=list)
    open_promises: list[str] = Field(default_factory=list)
    recommended_next_step: str = ""
    reflect_insight: str | None = None


class MemoryContextBundle(BaseModel):
    """Bundle of personal + global memories and synthesized reflection."""

    personal_memories: list[MemoryItem] = Field(default_factory=list)
    global_memories: list[MemoryItem] = Field(default_factory=list)
    reflection_summary: str | None = None
    failed_fixes: list[str] = Field(default_factory=list)
    worked_fixes: list[str] = Field(default_factory=list)
    sentiment_history: list[int] = Field(default_factory=list)
    recurrence_count: int = 0
    memory_status: Literal["ok", "degraded", "disabled"] = "ok"
    backend_mode: Literal["hindsight_cloud", "local_fallback"] = "hindsight_cloud"
    degraded_reason: str | None = None


class ChatTurn(BaseModel):
    """Single message in an active chat session."""

    role: Literal["customer", "agent"]
    content: str
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
