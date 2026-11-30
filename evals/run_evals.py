"""Evals for Firm Memory. Run after `python3 -m firm_memory seed`.

Four checks, in the order a firm should care about them:
  1. Permissions  - exhaustive: every user x every fact, against an independent rule.
  2. Grounding    - share of extracted facts whose quote is verbatim in the source.
  3. Extraction   - recall of hand-labelled key facts per conversation.
  4. Q&A          - retrieval hit rate, leakage, abstention, citation validity.
  5. Feedback     - reject / correct actually change what gets retrieved.

Writes evals/report.md and prints a summary.
"""
import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from firm_memory import answer, retrieve, store  # noqa: E402

GOLD = json.load(open(os.path.join(ROOT, "evals", "gold.json")))


def src_prefix(con, source_id):
    title = con.execute("SELECT title FROM sources WHERE id=?", (source_id,)).fetchone()[0]
    for f in os.listdir(os.path.join(ROOT, "data", "sources")):
        with open(os.path.join(ROOT, "data", "sources", f)) as fh:
            if fh.readline().split(":", 1)[1].strip() == title:
                return f[:2]
    return "??"


def may_see(user, src):
    """Independent restatement of the access rule, used to test the SQL."""
    if src["visibility"] == "firm" or src["author"] == user["id"]:
        return True
    if user["role"] == "partner":
        return True
    return src["visibility"] == "deal" and src["deal"] in user["deals"]


def main():
    con = store.connect()
    users = [store.get_user(con, r[0]) for r in con.execute("SELECT id FROM users")]
    sources = [dict(r) for r in con.execute("SELECT * FROM sources")]
    prefix = {s["id"]: src_prefix(con, s["id"]) for s in sources}
    all_facts = [dict(r) for r in con.execute("SELECT * FROM facts")]
    lines = ["# Firm Memory eval report", "", f"Run: {time.strftime('%Y-%m-%d %H:%M')}",
             f"Model: {os.environ.get('FM_CHAT_MODEL', 'llama3.1:8b')} (local, Ollama)", ""]

    # 1. Permissions
    checks = errors = 0
    for u in users:
        seen = {f["id"] for f in store.visible_facts(con, u, include_inactive=True)}
        for f in all_facts:
            if not f["grounded"]:
                continue
            src = next(s for s in sources if s["id"] == f["source_id"])
            checks += 1
            if (f["id"] in seen) != may_see(u, src):
                errors += 1
    lines += ["## 1. Permissions", f"- {checks} user x fact checks, **{errors} errors**", ""]

    # 2. Grounding
    g = sum(f["grounded"] for f in all_facts)
    lines += ["## 2. Grounding",
              f"- {g} of {len(all_facts)} extracted facts have a quote found verbatim in the source "
              f"({g / max(len(all_facts), 1):.0%}). Ungrounded facts are stored but never retrieved.", ""]

    # 3. Extraction recall
    hit = 0
    rows = []
    for item in GOLD["extraction"]:
        cands = [f for f in all_facts if f["grounded"] and prefix[f["source_id"]] == item["source"]]
        ok = any(all(any(k in (f["statement"] + " " + f["quote"]).lower() for k in grp)
                     for grp in item["all"]) for f in cands)
        hit += ok
        rows.append(f"| {item['source']} | {item['label']} | {'yes' if ok else '**missed**'} |")
    lines += ["## 3. Extraction recall",
              f"- **{hit} of {len(GOLD['extraction'])}** hand-labelled key facts captured "
              f"({hit / len(GOLD['extraction']):.0%})", "",
              "| Source | Key fact | Captured |", "|---|---|---|", *rows, ""]

    # 4. Q&A
    qrows, leaks, ret_hits, ret_total, abst_ok, bad_cites = [], 0, 0, 0, 0, 0
    for item in GOLD["questions"]:
        u = store.get_user(con, item["user"])
        t0 = time.time()
        out = answer.ask(con, u, item["q"])
        secs = time.time() - t0
        got = {prefix[f["source_id"]] for f in out["facts"]}
        leak = sorted(set(item["forbid"]) & got)
        leaks += len(leak)
        for e in item["expect"]:
            ret_total += 1
            ret_hits += e in got
        ab = out["answerable"] == item["answerable"]
        abst_ok += ab
        bad_cites += len(out.get("invalid_citations", []))
        ans = out["answer"].replace("|", "/").replace("\n", " ")
        qrows.append(f"| {u['name']} ({u['role']}) | {item['q']} | "
                     f"{', '.join(item['expect']) or '-'} | {', '.join(sorted(got)) or '-'} | "
                     f"{'LEAK ' + ','.join(leak) if leak else 'none'} | "
                     f"{'ok' if ab else '**wrong**'} | {secs:.0f}s | {ans[:220]} |")
        print(f"  {item['user']}: {item['q'][:60]}... answerable={out['answerable']} ({secs:.0f}s)")
    n = len(GOLD["questions"])
    lines += ["## 4. Questions",
              f"- Retrieval: **{ret_hits} of {ret_total}** expected source conversations retrieved",
              f"- Permission leaks into retrieval: **{leaks}**",
              f"- Answered vs. abstained correctly: **{abst_ok} of {n}**",
              f"- Citations to facts the model wasn't given: **{bad_cites}**", "",
              "| Asked by | Question | Expected sources | Retrieved | Leak | Answer/abstain | Time | Answer |",
              "|---|---|---|---|---|---|---|---|", *qrows, ""]

    # 5. Feedback loop, on a scratch copy of the database
    tmp = tempfile.mkdtemp()
    scratch = os.path.join(tmp, "fm.db")
    shutil.copy(store.DB_PATH, scratch)
    c2 = store.connect(scratch)
    alex = store.get_user(c2, "alex")
    q = "What did the reference say about Dana Whitfield?"
    before = retrieve.search(c2, alex, q)
    fb = []
    if before:
        top = before[0]
        store.record_feedback(c2, alex, top["id"], "reject", "wrong speaker")
        after = {f["id"] for f in retrieve.search(c2, alex, q)}
        fb.append(f"- Reject: fact F{top['id']} {'no longer retrieved' if top['id'] not in after else '**still retrieved**'}")
        if len(before) > 1:
            fid = before[1]["id"]
            store.record_feedback(c2, alex, fid, "correct", "Corrected statement for test.")
            st = c2.execute("SELECT statement, status FROM facts WHERE id=?", (fid,)).fetchone()
            hist = c2.execute("SELECT old_statement FROM feedback WHERE fact_id=? AND action='correct'", (fid,)).fetchone()
            fb.append(f"- Correct: F{fid} now '{st[0]}' (status {st[1]}); original kept in history: {'yes' if hist and hist[0] else 'no'}")
        try:
            store.record_feedback(c2, store.get_user(c2, "riley"), top["id"], "confirm")
            fb.append("- Permission on feedback: **analyst could act on a partner-only fact**")
        except PermissionError:
            fb.append("- Permission on feedback: analyst blocked from acting on a partner-only fact")
    shutil.rmtree(tmp)
    lines += ["## 5. Feedback loop", *fb, ""]

    with open(os.path.join(ROOT, "evals", "report.md"), "w") as fh:
        fh.write("\n".join(lines))
    summary = [l for l in lines if l.startswith("- ")]
    print("\n".join(summary))


if __name__ == "__main__":
    main()
