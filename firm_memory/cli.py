"""Command line: seed, ingest, ask, facts, feedback, reset."""
import argparse
import glob
import json
import os
import sys

from . import answer, extract, store

ROOT = store.ROOT


def cmd_reset(a):
    if os.path.exists(store.DB_PATH):
        os.remove(store.DB_PATH)
    print("database removed")


def cmd_seed(a):
    con = store.connect()
    store.load_users(con, os.path.join(ROOT, "data", "users.json"))
    store.load_deals(con, os.path.join(ROOT, "data", "deals.json"))
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "sources", "*.md"))):
        with open(path) as fh:
            sid, kept, dropped = extract.ingest(con, raw=fh.read())
        print(f"{os.path.basename(path)}: {len(kept)} facts kept, {len(dropped)} dropped (quote not found)")


def cmd_ingest(a):
    con = store.connect()
    with open(a.file) as fh:
        sid, kept, dropped = extract.ingest(con, raw=fh.read())
    for f in kept:
        print(f"  [F{f['id']}] {f['statement']}")
    for f in dropped:
        print(f"  DROPPED (ungrounded): {f['statement']}")


def cmd_ask(a):
    con = store.connect()
    user = store.get_user(con, a.user)
    out = answer.ask(con, user, a.question)
    print(f"\n{user['name']} ({user['role']}) asks: {a.question}\n")
    print(out["answer"])
    if out.get("invalid_citations"):
        print(f"\n(warning: model cited facts it wasn't given: {out['invalid_citations']})")
    for f in out["facts"]:
        if f["id"] in out["citations"]:
            print(f"\n  [F{f['id']}] {f['title']} - {f['date']}\n      \"{f['quote']}\"")


def cmd_facts(a):
    con = store.connect()
    user = store.get_user(con, a.user)
    for f in store.visible_facts(con, user):
        print(f"[F{f['id']}] ({f['visibility']}/{f['deal']}) {f['statement']}")


def cmd_feedback(a):
    con = store.connect()
    store.record_feedback(con, store.get_user(con, a.user), a.fact, a.action, a.note or "")
    print("recorded")


def main(argv=None):
    p = argparse.ArgumentParser(prog="firm_memory")
    sub = p.add_subparsers(required=True)
    sub.add_parser("reset").set_defaults(fn=cmd_reset)
    sub.add_parser("seed", help="load users and the sample conversations").set_defaults(fn=cmd_seed)
    s = sub.add_parser("ingest"); s.add_argument("file"); s.set_defaults(fn=cmd_ingest)
    s = sub.add_parser("ask"); s.add_argument("user"); s.add_argument("question"); s.set_defaults(fn=cmd_ask)
    s = sub.add_parser("facts"); s.add_argument("user"); s.set_defaults(fn=cmd_facts)
    s = sub.add_parser("feedback"); s.add_argument("user"); s.add_argument("fact", type=int)
    s.add_argument("action", choices=["confirm", "correct", "reject"]); s.add_argument("--note")
    s.set_defaults(fn=cmd_feedback)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
