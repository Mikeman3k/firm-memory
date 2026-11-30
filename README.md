# Firm Memory

![Firm Memory web UI](ui-screenshot.png)

**One-page memo:** [PrimaryOS: getting from "real but modest" to a learning loop](memo/PrimaryOS-memo.pdf)

A small working prototype of one piece of an AI operating system for a venture firm:
**capture what people say in calls, keep it permissioned, and make it askable, with
receipts.**

Built by Michael Trainor, with an AI coding agent, as a work sample for the Primary
Venture Partners Head of AI role. All companies, people and conversations in `data/`
are made up.

## What it does

1. **Capture.** Paste a call transcript or notes (customer call, reference check,
   founder call, portfolio check-in, operator conversation). A local model pulls out
   durable facts: metrics, risks, asks, churn reasons, fundraise terms, reference
   strengths and concerns.
2. **Ground.** Every fact must carry a verbatim quote from the transcript. The code
   checks it. If the model's quote isn't in the source, the system looks for the
   source sentence that supports the fact; if there isn't one, the fact is stored
   as ungrounded and never used. The model can't put words in a founder's mouth.
3. **Permission.** Each conversation is marked *whole firm*, *deal team* or
   *partners only*. The access check runs in the database **before** retrieval, so
   the model never sees a fact the person asking isn't allowed to see. A reference
   check stays with partners even when the analyst asks about that candidate by name.
4. **Ask.** Questions are answered only from facts the asker can see, with inline
   citations like `[F12]` that link back to the quote, speaker and date. The code
   drops any citation to a fact the model wasn't given, and the model says so when
   the firm has no record, without guessing.
5. **Learn.** Anyone who can see a fact can confirm it (it ranks higher), correct it
   (the original is kept in history) or reject it (it stops being used).

## Run it

Needs Python 3.10+ and [Ollama](https://ollama.com) with two free models:

```bash
ollama pull llama3.1:8b
ollama pull nomic-embed-text

python3 -m firm_memory seed          # load sample users and 6 conversations (~1 min each on an M1)
python3 -m firm_memory.app           # web UI at http://localhost:8765
python3 evals/run_evals.py           # writes evals/report.md
```

Command line:

```bash
python3 -m firm_memory ask sam "What have Ledgerline's customers said about integration?"
python3 -m firm_memory ask riley "What did the reference say about Dana Whitfield?"   # analyst: no access
python3 -m firm_memory facts morgan
python3 -m firm_memory feedback alex 12 reject
```

No cloud calls and no third-party Python packages. The database is one SQLite file.

## Sample users

| User | Role | Deal teams |
|---|---|---|
| Alex Rivera | Partner | all |
| Sam Chen | Principal | Ledgerline |
| Morgan Lee | Platform (portfolio support) | Kestrel |
| Riley Ortiz | Analyst | none |

## Evals

`evals/run_evals.py` checks, in order of what matters most to a firm:

1. **Permissions:** every user against every fact, compared with an independent
   restatement of the access rule.
2. **Grounding:** share of extracted facts whose quote is verbatim in the source.
3. **Extraction recall:** hand-labelled key facts per conversation (`evals/gold.json`).
4. **Questions:** retrieval hit rate, leaks into retrieval, correct answer-vs-abstain,
   invalid citations.
5. **Feedback:** reject and correct actually change what gets retrieved.

Results from the last run are in `evals/report.md`.

## What it deliberately isn't

- Not connected to real systems. In a firm this would sit behind the tools people
  already use (call recorder, CRM, Slack, email), so capture happens without anyone
  filling in a form.
- Not tuned. It runs an 8B model on a laptop. A frontier model would extract more,
  and the evals are there to show whether it does.
- Permissions are three tiers plus deal teams. A real firm needs per-person
  exceptions, LP-sensitive data and audit logs.

## Files

```
firm_memory/  llm.py (Ollama client) · store.py (SQLite + access rule + feedback)
              extract.py (facts + grounding) · retrieve.py (BM25 + embeddings)
              answer.py (cited answers) · cli.py · app.py + ui.html (web UI)
data/         users.json · sources/*.md (sample conversations)
evals/        gold.json · run_evals.py · report.md
```
