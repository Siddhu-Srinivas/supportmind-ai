# How Hindsight Memory Is Used in SupportMind

Verified against `hindsight-client==1.3.2` (`hindsight_client.Hindsight`).

## Verified SDK Methods Used

| Operation | SDK Method | Where Used | Purpose |
|---|---|---|---|
| Bank Provisioning | `await client.acreate_bank(bank_id, name, reflect_mission, retain_mission)` | `memory/hindsight_wrapper.py` | Creates isolated customer banks (`supportmind-{customer_id}`) and `supportmind-global-solutions` |
| Retain Memory | `await client.aretain(bank_id, content, timestamp, context, metadata, tags)` | `memory/memory_service.py` | Persists self-contained support facts after every turn and anonymized global fixes on resolution |
| Recall Memories | `await client.arecall(bank_id, query, max_tokens, budget, tags)` | `memory/memory_service.py` | Multi-strategy retrieval (semantic, keyword, graph, temporal) before generating a reply |
| Reflect Insights | `await client.areflect(bank_id, query, budget, context)` | `memory/memory_service.py` | Synthesizes higher-level preferences, integrations, and recurring frustration patterns |
| List Memories | `await client.alist_memories(bank_id, limit)` | `memory/memory_service.py` | Powers the "Retained" drawer tab, sentiment timeline chart, fix stats, and handoff briefs |

## What Is Stored

1. **Personal Bank (`supportmind-{customer_id}`)**:
   - Self-contained narrative fact: `[YYYY-MM-DD] Customer <Name> (<Plan>, integration: <Integration>) reported <area> issue: <issue>. Error codes: <codes>. Fix attempted: <fix> (outcome: worked|failed|unknown). Frustration: <1-5>/5. Preferences: ... Agent promised: ...`
   - String metadata dictionary (`issue`, `product_area`, `integration`, `fix_attempted`, `outcome`, `sentiment_score`, `preferences`, `promises`, `resolved`, `error_codes`) and tags (`area:...`, `integration:...`, `outcome:...`).
2. **Global Solutions Bank (`supportmind-global-solutions`)**:
   - Strictly anonymized via `memory/pii.py` (`redact_pii`) before write:
     `Problem (<area>, integration=<integration>, errors=<codes>): <redacted_issue> -> Fix: <redacted_fix> -> Outcome: worked.`

## Why Hindsight Matters Here

Unlike simple vector chunking of raw chat transcripts, Hindsight separates **experience retention**, **temporal/entity-aware recall**, and **synthesized reflection** (`areflect`). SupportMind can therefore:
- Distinguish *fixes that failed* from *fixes that worked* for the exact same error code (`XERO_AUTH_401`),
- Track frustration escalation across weeks, and
- Surface anonymized cross-customer fixes (e.g., Elena's `STRIPE_WH_409` idempotency fix helping Karthik) without cross-tenant data leakage.
