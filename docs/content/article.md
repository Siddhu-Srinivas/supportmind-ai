# How I Built a Support Agent That Remembers With Hindsight

Most AI support chatbots suffer from selective amnesia. Every time a customer opens a new chat window, the agent greets them like a stranger, asks which integration they use, and cheerfully recommends the exact same "clear your browser cache" troubleshooting step that failed last week. For customers dealing with urgent billing or tax-compliance issues, repeating themselves isn't just annoying—it erodes trust.

For **HackwithHyderabad 3.0**, I built **SupportMind** for a fictional SaaS invoicing platform called **CloudLedger** to answer a simple question: *What happens when a support agent actually remembers, learns from outcomes, and gets smarter with every interaction?*

## Moving Beyond Stateless Chat Logs

Dumping raw conversation transcripts into a vector database isn't enough for customer support. If an agent retrieves an old transcript where someone tried "clear cache" and it *failed*, a naive RAG chatbot may accidentally recommend that exact step again.

SupportMind solves this using **Hindsight** (`hindsight-client`) and its three core primitives—**retain**, **recall**, and **reflect**—paired with **Groq** (`openai/gpt-oss-120b` primary, `qwen/qwen3-32b` fallback) on a **FastAPI** backend.

## Architecture: Isolated Customer Memory + Anonymized Global Learning

SupportMind partitions memory into two tiers:

1. **Per-Customer Memory Banks (`supportmind-{customer_id}`)**: Every customer gets a dedicated Hindsight bank. Session identifiers are bound server-side to a single `customer_id`, and any cross-customer access attempt is rejected with `403 Forbidden`.
2. **Global Solutions Bank (`supportmind-global-solutions`)**: When an issue is marked resolved, a PII redactor strips emails, phone numbers, card numbers, API keys, tenant IDs, and customer/company names before retaining an anonymized `Problem -> Fix -> Outcome` record.

This gives SupportMind **cross-customer learning with privacy**: if Elena at NordicPulse resolves a `STRIPE_WH_409` duplicate webhook issue by enabling idempotency key deduplication, Karthik at Deccan MedTech gets that proven solution suggested automatically—without ever seeing Elena's name or company.

## The Agent Loop: Recall → Policy → Reply → Retain

On every incoming message, SupportMind executes a structured loop:

1. **Classify**: Extracts issue category, product area, integration (`Xero`, `Tally`, `Zoho`, `Stripe`, `Razorpay`), urgency, and frustration score (`1–5`).
2. **Recall**: Queries both `supportmind-{customer_id}` and `supportmind-global-solutions` via `arecall`, plus `areflect` for a synthesized customer profile (e.g., *"prefers concise answers, uses Xero, frustrated by repeated Tier-1 checks"*).
3. **Evaluate Policies**:
   - **Failed-Fix Guard**: Any fix tagged `outcome="failed"` in recalled memory is blocked from being suggested again.
   - **Fix-Effectiveness Ranking**: Fixes that previously worked are prioritized.
   - **Frustration & Recurrence Escalation**: If frustration is `4–5` or the issue is recurring, the agent apologizes concisely, skips basic diagnostics, and offers immediate Tier-2 escalation.
4. **Generate & Highlight**: Streams the response via SSE and highlights the exact recalled phrases used inside the **Memory Recall** drawer.
5. **Retain**: Extracts structured facts (`fix_attempted`, `outcome`, `sentiment_score`, `preferences`, `promises_made`) and stores them back into Hindsight via `aretain` so memory persists across session resets and server restarts.

## Innovation Features Built for Support Teams

- **Proactive Recall**: Returning customers are greeted with immediate context (*"Welcome back, Priya. I see your Xero issue from 2026-12-10..."*).
- **One-Click Human Handoff Brief**: Tier-2 engineers get a structured brief with timeline, failed vs. worked fixes, sentiment trend, and recommended next step.
- **Side-by-Side Memory Comparison**: Judges can test any prompt with **Memory OFF vs. Memory ON** simultaneously.
- **Sentiment Timeline & Learning Curve**: Live visualization of frustration over time and replayable improvement from Interaction #1 → #5 → #20.

## Measuring the Difference

Using `scripts/eval.py` across 10 scripted CloudLedger support scenarios with a live Groq LLM judge (`groq_llm`) against Hindsight Cloud, enabling Hindsight memory achieved **5.00 / 5.00** across all four dimensions:
- **Personalization**: `4.40 → 5.00` (+0.60)
- **No Repeated Failed Fixes**: `4.60 → 5.00` (+0.40)
- **No Re-asking Known Info**: `3.10 → 5.00` (+1.90)
- **Resolution Speed**: `2.60 → 5.00` (+2.40)

Memory turns AI support from a stateless FAQ bot into an institutional engineer that respects your customers' time.
