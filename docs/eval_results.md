# SupportMind Evaluation Results (Memory OFF vs Memory ON)

Evaluated 10 scripted CloudLedger scenarios (judge mode: `groq_llm`).

| Metric (1-5 scale) | Memory OFF | Memory ON (Hindsight) | Delta |
|---|---:|---:|---:|
| Personalization | 4.40 | 5.00 | +0.60 |
| No Repeated Failed Fixes | 4.60 | 5.00 | +0.40 |
| No Re-asking Known Info | 3.10 | 5.00 | +1.90 |
| Resolution Speed | 2.60 | 5.00 | +2.40 |

## Per-Scenario Breakdown

| Scenario | Customer | OFF Avg | ON Avg | Recalled |
|---|---|---:|---:|---:|
| S01 | `priya_sharma` | 4.25 | 5.00 | 122 |
| S02 | `priya_sharma` | 3.00 | 5.00 | 123 |
| S03 | `arjun_mehta` | 4.00 | 5.00 | 92 |
| S04 | `karthik_reddy` | 3.50 | 5.00 | 96 |
| S05 | `karthik_reddy` | 4.50 | 5.00 | 97 |
| S06 | `ananya_iyer` | 3.25 | 5.00 | 101 |
| S07 | `meera_nair` | 4.50 | 5.00 | 97 |
| S08 | `marcus_vance` | 2.75 | 5.00 | 94 |
| S09 | `elena_rostova` | 4.25 | 5.00 | 98 |
| S10 | `priya_sharma` | 2.75 | 5.00 | 122 |
