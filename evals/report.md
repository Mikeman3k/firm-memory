# Firm Memory eval report

Run: 2026-12-01 12:44
Model: llama3.1:8b (local, Ollama)

## 1. Permissions
- 116 user x fact checks, **0 errors**

## 2. Grounding
- 29 of 33 extracted facts have a quote found verbatim in the source (88%). Ungrounded facts are stored but never retrieved.

## 3. Extraction recall
- **17 of 18** hand-labelled key facts captured (94%)

| Source | Key fact | Captured |
|---|---|---|
| 01 | Month-end close went from 9 days to 5 | yes |
| 01 | NetSuite integration took 11 weeks vs 4 promised | yes |
| 01 | Would pay more for multi-entity support | yes |
| 01 | Trialed Bill.com before Ledgerline | yes |
| 02 | ERP integration took about 3 months | yes |
| 02 | Churn risk if no multi-entity by Q2 | yes |
| 03 | Best engineering recruiter the reference has worked with | yes |
| 03 | Built team from 6 to 40 in 18 months | yes |
| 03 | Cloud spend doubled; weak cost discipline | yes |
| 03 | Left after scope cut in post-Series C reorg | yes |
| 04 | Raising $3M pre-seed | yes |
| 04 | Two signed LOIs | yes |
| 04 | Needs intro to defense prime BD lead | yes |
| 05 | Burn up ~30% from pulled-forward hiring | yes |
| 05 | Needs intro to a NYC hospital CIO | yes |
| 05 | Per-bed pricing may leave money on the table | **missed** |
| 06 | AP vendors lose when ERP integration drags past a quarter | yes |
| 06 | Single-entity tools get thrown out after first acquisition | yes |

## 4. Questions
- Retrieval: **9 of 9** expected source conversations retrieved
- Permission leaks into retrieval: **0**
- Answered vs. abstained correctly: **10 of 10**
- Citations to facts the model wasn't given: **1**

| Asked by | Question | Expected sources | Retrieved | Leak | Answer/abstain | Time | Answer |
|---|---|---|---|---|---|---|---|
| Sam Chen (principal) | What have Ledgerline's customers said about integration? | 01, 02 | 01, 02, 06 | none | ok | 21s | Ledgerline's customers have reported varying integration times. Harbor & Pine Logistics' integration took eleven weeks, while Brightwater Foods' integration took about three months. According to Elena Vasquez, former CFO |
| Sam Chen (principal) | Is missing multi-entity support a churn risk for Ledgerline? | 02 | 01, 02, 06 | none | ok | 12s | Yes, missing multi-entity support is a churn risk for Ledgerline. |
| Alex Rivera (partner) | What did the reference say about Dana Whitfield? | 03 | 03 | none | ok | 21s | The reference said that Dana Whitfield is the best engineering recruiter they've worked with, and that she built a team from six to forty in eighteen months. However, there were also concerns about her team's cloud spend |
| Riley Ortiz (analyst) | What did the reference say about Dana Whitfield? | - | - | none | ok | 0s | The firm has no record you can access on this. |
| Morgan Lee (platform) | What did the reference check on Dana Whitfield find? | - | 05 | none | ok | 10s | The firm has no record of a reference check on Dana Whitfield. |
| Morgan Lee (platform) | How much did Ledgerline cut month-end close for its customer? | - | 05 | none | ok | 6s | The firm has no record of Ledgerline cutting month-end close for its customer. |
| Morgan Lee (platform) | Which portfolio company needs an intro to a hospital CIO? | 05 | 05 | none | ok | 10s | Kestrel Health needs an introduction to a hospital CIO in New York. |
| Riley Ortiz (analyst) | How much is Orbitra raising? | 04 | 04 | none | ok | 10s | Orbitra is raising $3 million, pre-seed. |
| Alex Rivera (partner) | What did the founder of Nimbus Robotics say about churn? | - | 04 | none | ok | 8s | The firm has no record of the founder of Nimbus Robotics discussing churn. |
| Alex Rivera (partner) | Across our conversations, what keeps coming up about why AP automation buyers stay or leave? | 01, 02, 06 | 01, 02, 05, 06 | none | ok | 17s | AP automation buyers stay or leave due to multi-entity support and ERP integration speed. Buyers leave if single-entity AP tools are not scalable after an acquisition, and if ERP integration takes too long, risking losin |

## 5. Feedback loop
- Reject: fact F17 no longer retrieved
- Correct: F13 now 'Corrected statement for test.' (status corrected); original kept in history: yes
- Permission on feedback: analyst blocked from acting on a partner-only fact
