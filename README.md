# SupportMind — The Support Agent That Remembers

**HackwithHyderabad 3.0** | Theme: *AI Agents That Learn Using Hindsight*

SupportMind is a memory-native customer support agent built for **CloudLedger** (a fictional SaaS invoicing and billing platform). Unlike stateless chatbots that force customers to repeat their story and endure the same failed troubleshooting steps, SupportMind uses **Hindsight** (`hindsight-client`) and **Groq** (`openai/gpt-oss-120b` + `qwen/qwen3-32b`) to remember each customer's integrations, failed vs. working fixes, frustration trajectory, and preferences—and learns anonymized solutions across customers.

---

## Key Features

1. **Frustration & Tone Memory**: Tracks customer sentiment (1–5) across interactions, plots a live per-customer sentiment timeline chart, and triggers concise apology + human escalation policies when frustration reaches 4–5 or an issue recurs.
2. **Fix-Effectiveness Learning**: Logs `fix_attempted` and `outcome` (`worked`/`failed`/`unknown`), ranks fixes by success rate, **never repeats a fix that previously failed** for that customer, and prioritizes fixes that worked.
3. **Cross-Customer Learning with Privacy**: Resolved fixes are stripped of PII/tenant identifiers (`memory/pii.py`) and retained in `supportmind-global-solutions` so Customer B benefits from fixes that worked for Customer A without leaking A's data.
4. **Proactive Recall**: Opening a chat immediately recalls recent context (`"Welcome back, Priya. I see your Xero issue from 2026-12-10..."`).
5. **One-Click Human Handoff Brief**: Generates an executive escalation brief with chronological timeline, failed vs. worked fixes, sentiment trend, customer preferences, open promises, and recommended engineering next step.
6. **Memory ON/OFF Side-by-Side Comparison**: Compare stateless vs. Hindsight-backed answers for the exact same prompt in one click.
7. **Learning Curve Replay**: Replay how SupportMind improves from Interaction #1 → #5 → #20 for Priya Sharma.
8. **Live Memory Recall Drawer**: Shows recalled personal & global memories with relevance scores, dates, and highlighted phrases used in the generated reply, plus a live-updating Retained Memories list.

---

## Architecture

```mermaid
flowchart LR
    UI["Dark-Theme SPA (frontend/)"] -->|SSE / REST| API["FastAPI Backend (backend/)"]
    API --> ISOL["Session & Customer Isolation (403 Guard)"]
    ISOL --> AGENT["SupportAgent (agent/)"]
    AGENT --> CLS["Classifier & Fact Extractor"]
    AGENT --> POL["Frustration & Fix-Avoidance Policies"]
    AGENT --> GROQ["Groq LLM Wrapper (gpt-oss-120b -> qwen3-32b)"]
    AGENT --> MEM["MemoryService (memory/)"]
    MEM -->|Personal Bank: supportmind-{customer_id}| HS["Hindsight Cloud / Local Fallback"]
    MEM -->|PII Redactor -> supportmind-global-solutions| HS
```

---

## How Hindsight Memory Is Used

SupportMind treats memory as a first-class stateful loop rather than a raw chat log:

### 1. Memory Banks (Strict Isolation + Shared Knowledge)
- **Per-customer banks** (`supportmind-{customer_id}`): Provisioned via `acreate_bank()` with a tailored `reflect_mission` and `retain_mission`. Every API session is strictly bound to one `customer_id`; cross-customer requests are rejected with HTTP `403`.
- **Shared global solutions bank** (`supportmind-global-solutions`): Stores anonymized `Problem -> Fix -> Outcome` entries after `memory/pii.py` strips emails, phones, card numbers, API keys, tenant IDs, and customer/company names.

### 2. `recall` (`arecall`) — Before Every Reply
On each customer message, SupportMind runs two scoped recalls:
- **Personal recall** on `supportmind-{customer_id}` (`budget="mid"`) to retrieve past issues, error codes, failed fixes, worked fixes, preferences, and sentiment history.
- **Global recall** on `supportmind-global-solutions` (`budget="low"`) to surface proven cross-customer fixes for matching integrations (e.g., Stripe `STRIPE_WH_409` idempotency deduplication).

### 3. `retain` (`aretain`) — After Every Exchange
After generating a reply, the structured fact extractor captures `{issue, product_area, integration, error_codes, fix_attempted, outcome, sentiment_score, customer_preferences, promises_made, resolved}` and calls `aretain` with clean self-contained text, ISO timestamp, tags, and string metadata. When resolved/worked, an anonymized summary is retained into `supportmind-global-solutions`.

### 4. `reflect` (`areflect`) — Higher-Level Customer Insights
SupportMind periodically calls `areflect` to synthesize durable observations (e.g., *"Uses Xero, Razorpay; prefers concise answers; avoid repeating clearing browser cache; elevated frustration during month-end GST close"*), powering proactive greetings and human handoff briefs.

### 5. Verified Before/After Impact (`scripts/eval.py`)
Evaluated across 10 scripted CloudLedger support scenarios (`docs/eval_results.md`, live `groq_llm` judge + Hindsight Cloud):

| Metric (1–5 scale) | Memory OFF | Hindsight Memory ON | Improvement |
|---|---:|---:|---:|
| Personalization | 4.40 | **5.00** | **+0.60** |
| No Repeated Failed Fixes | 4.60 | **5.00** | **+0.40** |
| No Re-asking Known Info | 3.10 | **5.00** | **+1.90** |
| Resolution Speed | 2.60 | **5.00** | **+2.40** |

> Run `python scripts/eval.py` anytime to re-score against your configured Hindsight Cloud and Groq models.

---

## 5-Minute Setup

### Prerequisites
- Python 3.11+
- (Optional for live cloud mode) Hindsight Cloud API key and Groq API key

### 1. Install Dependencies
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Configure Environment
```bash
cp .env.example .env
# Edit .env and add HINDSIGHT_API_KEY, HINDSIGHT_BASE_URL, and GROQ_API_KEY
```
*(If keys are left blank, SupportMind automatically runs with its persistent local memory store at `data/local_memory_store.json` and deterministic fallback responder so you can test the entire app offline.)*

### 3. Verify Hindsight Smoke Test & Seed Data
```bash
python scripts/smoke_test_hindsight.py
python scripts/generate_seed.py
python scripts/seed.py
```

### 4. Run the Application
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Open **http://localhost:8000** in your browser.

### 5. Run Tests, Lint, and Evaluation
```bash
pytest -v
ruff check .
python scripts/eval.py
```

---

## Demo Walkthrough

See [`docs/demo.md`](docs/demo.md) for the exact 60-second live demo script, or click **"▶ Run Demo Story"** in the top bar of the UI.

## Screenshots & Evaluation Chart

- Evaluation comparison chart: [`docs/eval_chart.png`](docs/eval_chart.png)
- *UI screenshots placeholder*: add screenshots of (1) Priya Sharma chat + Memory Recall drawer, (2) Side-by-Side Compare modal, and (3) Handoff Brief modal into `docs/screenshots/`.

## Additional Documentation
- [`docs/architecture.md`](docs/architecture.md) — System design, security boundaries, and failure-mode fallbacks
- [`docs/hindsight-usage.md`](docs/hindsight-usage.md) — Verified `hindsight-client` SDK integration details
- [`docs/demo.md`](docs/demo.md) — 60-second live demo script
- [`docs/pitch.md`](docs/pitch.md) — 3-minute hackathon pitch & judge Q&A
- [`docs/content/`](docs/content/) — Hackathon article, LinkedIn post, and 60–90s video script
