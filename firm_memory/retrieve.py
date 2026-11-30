"""Hybrid retrieval (BM25 + embeddings) over the facts a user is allowed to see."""
import json
import math
import re
from collections import Counter

from . import llm, store

STOP = set("""a an and are as at be by did do does for from had has have how i in is it
its of on or our say said says that the their them they this to was we were what when where
which who why will with you your about any there been""".split())


def _tok(s):
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP]


def _doc(f):
    return (f"{f['company']} {f['person']} {f['kind']} {f['statement']} {f['quote']} "
            f"{f['title']} {f.get('deal_context', '')}")


def bm25(query, docs, k1=1.4, b=0.75):
    toks = [_tok(d) for d in docs]
    n = len(toks) or 1
    avg = sum(map(len, toks)) / n
    df = Counter(w for t in toks for w in set(t))
    q = _tok(query)
    scores = []
    for t in toks:
        tf = Counter(t)
        s = 0.0
        for w in q:
            if w not in tf:
                continue
            idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
            s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(t) / avg))
        scores.append(s)
    return scores


def _cos(a, b):
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


def search(con, user, query, k=6, min_score=0.15):
    facts = store.visible_facts(con, user)          # permission filter FIRST
    if not facts:
        return []
    lex = bm25(query, [_doc(f) for f in facts])
    top = max(lex) or 1.0
    lex = [s / top for s in lex]
    sem = [0.0] * len(facts)
    if all(f["embedding"] for f in facts):
        qv = llm.embed([query])
        if qv:
            sem = [max(0.0, _cos(qv[0], json.loads(f["embedding"]))) for f in facts]
            # rescale so unrelated facts fall toward 0
            sem = [max(0.0, (s - 0.45) / 0.55) for s in sem]
    has_sem = any(sem)
    scored = []
    for f, l, s in zip(facts, lex, sem):
        score = (0.5 * l + 0.5 * s) if has_sem else l
        score *= f["weight"]
        if score >= min_score:
            scored.append((score, f))
    scored.sort(key=lambda x: -x[0])
    return [dict(f, score=round(sc, 3)) for sc, f in scored[:k]]
