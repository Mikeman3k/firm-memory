"""Turn a call transcript or note into grounded, structured facts.

Every fact must carry a verbatim quote. `ground()` checks the quote against
the source text; facts whose quote can't be found are stored but marked
ungrounded and never retrieved. That is the trust primitive: the system
can't invent something a founder or customer "said".
"""
import difflib
import re

from . import llm, store

FACT_KINDS = ["customer_feedback", "metric", "risk", "ask_or_need", "fundraise",
              "competitor", "reference_strength", "reference_concern", "market_pattern",
              "other"]

SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "company": {"type": "string"},
                    "person": {"type": "string"},
                    "kind": {"type": "string", "enum": FACT_KINDS},
                    "statement": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["company", "person", "kind", "statement", "quote"],
            },
        }
    },
    "required": ["facts"],
}

SYSTEM = """You extract durable facts from venture-firm conversations (customer calls,
reference checks, founder calls, portfolio check-ins, operator conversations).

Rules:
- One fact per distinct claim. Prefer facts a partner would want months later:
  metrics, risks, asks, churn reasons, fundraising terms, competitor mentions,
  reference strengths and concerns, patterns about a market.
- "statement": one plain sentence, third person, naming the company and speaker.
- "quote": copy the speaker's words EXACTLY from the transcript, 5 to 30 words.
  Do not paraphrase the quote. Do not quote the interviewer.
- "company": the company the fact is about. "person": who said it, with role.
- Skip greetings, small talk and the interviewer's questions.
- For reference checks, capture both the strongest praise and every concern.
- Use full names from the source title, e.g. "Dana Whitfield", not "she".
- Example: {"company": "Acme", "person": "Jo Smith (CFO, Acme customer)", "kind": "metric",
  "statement": "Jo Smith (CFO) says Acme cut her team's invoice processing time in half.",
  "quote": "we process invoices in half the time now"}
- Never add dates, years or numbers that are not in the transcript.
- Return at most 8 facts.
"""


def parse_source(raw):
    """Header lines `key: value`, a blank line, then the transcript."""
    head, _, body = raw.partition("\n\n")
    meta = {}
    for line in head.splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return meta, body.strip()


def _norm(s):
    s = s.lower().replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                "twelve", "fifteen", "twenty", "thirty", "forty", "fifty", "hundred", "thousand", "million",
                "billion", "half", "double", "twice", "percent"}


def ground(quote, text, threshold=0.85):
    """True if the quote (nearly) appears verbatim in the source text and is
    long enough to mean something (4+ words)."""
    q, t = _norm(quote), _norm(text)
    if len(q.split()) < 4:
        return False
    if q in t:
        return True
    # A near match may differ in small words, never in numbers: "nine days to two" is not a
    # quote of "nine days to five".
    t_words = set(t.split())
    if any(w not in t_words for w in q.split() if w.isdigit() or w in NUMBER_WORDS):
        return False
    m = difflib.SequenceMatcher(None, q, t, autojunk=False).find_longest_match(0, len(q), 0, len(t))
    return m.size / len(q) >= threshold


def _speakers(text):
    return [l.partition(":")[0].strip() for l in text.splitlines() if ":" in l]


def _sentences(text):
    """Sentences said by the people interviewed (the first speaker is the interviewer)."""
    sp = _speakers(text)
    interviewer = sp[0] if sp else None
    out = []
    for line in text.splitlines():
        who, _, said = line.partition(":")
        if who.strip() == interviewer:
            continue
        for s in re.split(r"(?<=[.!?])\s+", said.strip()):
            if len(s.split()) >= 4:
                out.append(s.strip())
    return out


def best_supporting_sentence(statement, text, min_overlap=0.5):
    """Fallback when the model's quote is missing or wrong: find the source
    sentence that best supports the statement. The quote stays verbatim."""
    words = lambda s: {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 3}
    target = words(statement)
    best, score = None, 0.0
    for s in _sentences(text):
        ws = words(s)
        if not ws:
            continue
        ov = len(target & ws) / len(ws)
        if ov > score:
            best, score = s, ov
    return best if score >= min_overlap else None


def extract(text, meta):
    prompt = (f"Source: {meta['title']} ({meta['kind']}, {meta['date']})\n\n"
              f"Transcript:\n{text}\n\nReturn the facts as JSON.")
    return llm.chat_json(SYSTEM, prompt, SCHEMA).get("facts", [])


def ingest(con, raw=None, meta=None, text=None):
    """Store a source and its facts. Returns (source_id, facts_kept, facts_dropped)."""
    if raw is not None:
        meta, text = parse_source(raw)
    sid = store.add_source(con, meta, text)
    facts = extract(text, meta)
    kept, dropped = [], []
    grounded, seen = [], set()
    for f in facts:
        if not f.get("statement"):
            continue
        ok = ground(f.get("quote", ""), text)
        if not ok:
            alt = best_supporting_sentence(f["statement"], text)
            if alt:
                f["quote"], ok = alt, True
        key = _norm(f.get("quote", ""))
        if ok and key in seen:          # same quote already captured as a fact
            continue
        seen.add(key)
        grounded.append((f, ok))
    ctx = store.deal_context(con, meta.get("deal", "none"))
    to_embed = [f"{f['company']} {f['person']}: {f['statement']} {ctx}" for f, ok in grounded if ok]
    vecs = llm.embed(to_embed) if to_embed else None
    vi = 0
    for f, ok in grounded:
        vec = None
        if ok and vecs:
            vec, vi = vecs[vi], vi + 1
        fid = store.add_fact(con, sid, f, ok, vec)
        (kept if ok else dropped).append({**f, "id": fid})
    return sid, kept, dropped
