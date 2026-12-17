# SupportMind 60-Second Live Demo Script

**Setup before demo:** Server running at `http://localhost:8000` with seeded data (`python scripts/seed.py`).

| Time | Step | Action | Expected Output |
|---:|---|---|---|
| 0:00–0:10 | **1. The Problem** | Explain to judges: *"SaaS customers repeat their story every ticket, get suggested the same failed fixes, and human agents lack context."* | Audience sees CloudLedger workspace with 8 customers on the left. |
| 0:10–0:18 | **2. New Customer, Memory OFF** | Select **Rohan Kapoor (New)**, toggle **Memory OFF**, send: `"Our Stripe checkout webhook is failing with STRIPE_WH_409."` | Generic Tier-1 diagnostic reply asking basic questions; `0 memories recalled`. |
| 0:18–0:30 | **3. Returning Customer, Memory ON** | Toggle **Memory ON** and select **Priya Sharma (FinEdge Logistics)**. | Agent greets proactively with context from her 2026-12-10 Xero ticket. Send: `"Xero sync failed again with XERO_AUTH_401 right before GST close!"` → Agent skips failed fixes (*clear browser cache*, *recreate webhook*), goes straight to *OAuth2 offline_access*, and offers Tier-2 escalation due to 5/5 frustration + recurrence. |
| 0:30–0:38 | **4. Memory Recall Drawer** | Point to the right **Memory Recall** drawer and click **Analytics** tab. | Shows recalled personal + global memories with relevance scores, highlighted phrases used in the reply, sentiment timeline chart, and fix-effectiveness bars. |
| 0:38–0:45 | **5. Persistence Proof** | Click **Reset Session** (clears chat) or restart `uvicorn` and reload page, then ask Priya's Xero question again. | Chat clears, Hindsight memories persist; agent still remembers Priya's full history! |
| 0:45–0:50 | **6. Customer Isolation** | Switch to **Arjun Mehta** or **Karthik Reddy**. | Bank switches to `supportmind-arjun_mehta` / `supportmind-karthik_reddy`; zero leak of Priya's details, while Karthik receives Elena's *anonymized* `STRIPE_WH_409` fix from `supportmind-global-solutions`. |
| 0:50–0:55 | **7. Handoff Brief** | Switch back to **Priya** and click **Handoff Brief** (and optionally **Compare**). | One-click Tier-2 engineering brief with timeline, failed vs. worked fixes, sentiment trend, and next step. |
| 0:55–1:00 | **8. Evaluation Proof** | Show `docs/eval_chart.png` (`scripts/eval.py`). | Live Groq LLM judge across 10 scenarios hits **5.00/5.00** across all 4 metrics: personalization (**4.40 → 5.00**), no repeated failed fixes (**4.60 → 5.00**), no re-asking (**3.10 → 5.00**), and resolution speed (**2.60 → 5.00**). |

> Tip: You can also click **"▶ Run Demo Story"** in the top-right bar to automate steps 2–4 live!
