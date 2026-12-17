# SupportMind Architecture

## System Overview

SupportMind separates **stateless request handling**, **isolated memory orchestration**, and **resilient LLM inference** across four packages:

- `backend/` — FastAPI app factory, request-ID middleware, sliding-window rate limiter, strict session-to-customer isolation (`403` enforcement), and REST/SSE routes.
- `memory/` — `HindsightCloudBackend` (`hindsight-client` 1.3.2 async SDK), `LocalMemoryBackend` (JSON-persisted offline fallback), `redact_pii()` anonymizer, and `MemoryService` orchestrator.
- `agent/` — `GroqLLMClient` (`openai/gpt-oss-120b` primary → `qwen/qwen3-32b` fallback with exponential backoff & JSON repair), classifier/extractor, escalation & fix-avoidance policies, and `SupportAgent`.
- `frontend/` — Accessible dark-theme SPA with SSE streaming, live Memory Recall drawer, sentiment SVG chart, fix-effectiveness bars, Compare modal, Handoff Brief modal, Learning Curve replay, and one-click Demo Story.

## Core Turn Data Flow

1. **Session & Identity Check**: `customer_id` comes strictly from the authenticated `SessionState` created at `/api/sessions` (never parsed from message text). `X-Customer-Id` mismatches return `403 Forbidden`.
2. **Classify**: `classify_message()` extracts `issue_category`, `product_area`, `integration`, `urgency`, and `frustration` (1–5).
3. **Recall**: `MemoryService.recall_context()` queries:
   - `supportmind-{customer_id}` (`budget="mid"`) for personal history, failed fixes, worked fixes, preferences, and sentiment.
   - `supportmind-global-solutions` (`budget="low"`) for anonymized cross-customer solutions.
   - `areflect()` to obtain high-level synthesized customer insights.
4. **Policy Evaluation**: `evaluate_policy()` locks out previously failed fixes, prioritizes worked fixes, and enables Tier-2 escalation guidance if `frustration >= 4` or `recurrence_count >= 2`.
5. **Prompt & Generate**: System prompt wraps customer text in `<customer_message>` delimiters with prompt-injection defenses and streams tokens via SSE.
6. **Retain & Anonymize**: `extract_facts()` produces structured facts, calls `aretain` on the customer's bank, and—if resolved—strips all PII via `redact_pii()` before calling `aretain` on `supportmind-global-solutions`.

## Reliability & Security Guardrails

- **Prompt Injection Defense**: Untrusted user input is isolated inside `<customer_message>` tags; system rules forbid switching banks or revealing instructions.
- **Secret Masking**: `SecretRedactingFilter` scrubs `HINDSIGHT_API_KEY` and `GROQ_API_KEY` from logs.
- **Timeouts & Fallbacks**: Hindsight calls are wrapped in `asyncio.wait_for` (`HINDSIGHT_TIMEOUT_SECONDS`); Groq calls retry with jittered backoff, switch to `qwen/qwen3-32b`, repair malformed JSON (`<think>` tags, code fences, trailing commas), and fall back to deterministic rule-based support responses if upstream APIs are unavailable.
