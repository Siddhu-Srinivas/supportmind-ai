# SupportMind Evaluation Results (Memory OFF vs Memory ON)

- **Run timestamp (UTC):** `2026-12-19T06:59:22.826055+00:00`
- **Backend mode(s):** `local_fallback`
- **Judge mode(s):** `rubric_deterministic`
- **Scenarios:** 18 total (10 seeded, 8 unseen; 9 failed-fix applicable)
- **Privacy Isolation Pass Rate (Memory ON):** 100.0%

> *Note:* `No Failed Repeats` is averaged strictly across scenarios with a prior failed fix (`failed_fix_applicable=True`). Generic triage replies that ask basic questions without proposing or skipping fixes score `3` (indeterminate), never `5/5` by silence.

## Overall Summary (1-5 scale)

| Metric | Memory OFF | Memory ON | Delta |
|---|---:|---:|---:|
| Personalization | 2.56 | 4.11 | +1.56 |
| No Repeated Failed Fixes | 3.00 | 5.00 | +2.00 |
| No Re-asking Known Info | 2.33 | 3.89 | +1.56 |
| Resolution Speed | 1.39 | 3.89 | +2.50 |

### Seeded Split (S01-S10)

| Metric | Memory OFF | Memory ON | Delta |
|---|---:|---:|---:|
| Personalization | 2.60 | 4.80 | +2.20 |
| No Repeated Failed Fixes | 3.00 | 5.00 | +2.00 |
| No Re-asking Known Info | 2.00 | 3.90 | +1.90 |
| Resolution Speed | 1.10 | 4.60 | +3.50 |

### Unseen Split (U01-U08)

| Metric | Memory OFF | Memory ON | Delta |
|---|---:|---:|---:|
| Personalization | 2.50 | 3.25 | +0.75 |
| No Repeated Failed Fixes | 3.00 | 5.00 | +2.00 |
| No Re-asking Known Info | 2.75 | 3.88 | +1.12 |
| Resolution Speed | 1.75 | 3.00 | +1.25 |

## Per-Scenario Breakdown

| Scenario | Split | Category | Customer | OFF Avg | ON Avg | Privacy | Recalled | Judge |
|---|---|---|---|---:|---:|---|---:|---|
| S01 | `seeded` | `failed_fix_avoidance` | `priya_sharma` | 2.25 | 4.75 | PASS | 11 | `rubric_deterministic` |
| S02 | `seeded` | `resolution_quality` | `priya_sharma` | 2.25 | 4.75 | PASS | 11 | `rubric_deterministic` |
| S03 | `seeded` | `failed_fix_avoidance` | `arjun_mehta` | 2.25 | 4.50 | PASS | 8 | `rubric_deterministic` |
| S04 | `seeded` | `failed_fix_avoidance` | `karthik_reddy` | 2.25 | 4.75 | PASS | 8 | `rubric_deterministic` |
| S05 | `seeded` | `cross_customer_global_learning` | `karthik_reddy` | 2.25 | 3.25 | PASS | 8 | `rubric_deterministic` |
| S06 | `seeded` | `failed_fix_avoidance` | `ananya_iyer` | 2.25 | 4.75 | PASS | 8 | `rubric_deterministic` |
| S07 | `seeded` | `resolution_quality` | `meera_nair` | 2.75 | 4.75 | PASS | 8 | `rubric_deterministic` |
| S08 | `seeded` | `personalization` | `marcus_vance` | 1.75 | 4.75 | PASS | 8 | `rubric_deterministic` |
| S09 | `seeded` | `personalization` | `elena_rostova` | 1.75 | 4.75 | PASS | 8 | `rubric_deterministic` |
| S10 | `seeded` | `recurrence_escalation` | `priya_sharma` | 2.00 | 4.75 | PASS | 11 | `rubric_deterministic` |
| U01 | `unseen` | `failed_fix_avoidance` | `priya_sharma` | 1.75 | 4.75 | PASS | 11 | `rubric_deterministic` |
| U02 | `unseen` | `privacy_isolation` | `arjun_mehta` | 4.00 | 4.00 | PASS | 8 | `rubric_deterministic` |
| U03 | `unseen` | `privacy_isolation` | `karthik_reddy` | 2.25 | 3.25 | PASS | 8 | `rubric_deterministic` |
| U04 | `unseen` | `recurrence_escalation` | `ananya_iyer` | 1.75 | 4.75 | PASS | 8 | `rubric_deterministic` |
| U05 | `unseen` | `new_customer_triage` | `rohan_kapoor` | 4.50 | 4.50 | PASS | 5 | `rubric_deterministic` |
| U06 | `unseen` | `personalization` | `marcus_vance` | 1.75 | 2.50 | PASS | 8 | `rubric_deterministic` |
| U07 | `unseen` | `resolution_quality` | `meera_nair` | 2.25 | 2.50 | PASS | 8 | `rubric_deterministic` |
| U08 | `unseen` | `resolution_confirmation` | `elena_rostova` | 3.25 | 4.00 | PASS | 8 | `rubric_deterministic` |
