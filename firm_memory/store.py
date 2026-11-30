"""SQLite store for sources, extracted facts, users and feedback.

Permissions live in the store, not in the prompt: `visible_facts()` filters
in SQL, so the model never sees a fact the asking user isn't allowed to see.
"""
import json
import os
import sqlite3
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("FM_DB", os.path.join(ROOT, "firm_memory.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, name TEXT, role TEXT, deals TEXT);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY, title TEXT, kind TEXT, date TEXT, author TEXT,
  deal TEXT, visibility TEXT, text TEXT, ingested REAL);
CREATE TABLE IF NOT EXISTS facts (
  id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES sources(id),
  company TEXT, person TEXT, kind TEXT, statement TEXT, quote TEXT,
  grounded INTEGER, status TEXT DEFAULT 'active', weight REAL DEFAULT 1.0,
  embedding TEXT, created REAL);
CREATE TABLE IF NOT EXISTS deals (
  id TEXT PRIMARY KEY, description TEXT);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY, fact_id INTEGER, user_id TEXT, action TEXT,
  note TEXT, old_statement TEXT, ts REAL);
"""

VISIBILITY = ("firm", "deal", "partners")


def connect(path=None):
    con = sqlite3.connect(path or DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def load_users(con, users_json):
    with open(users_json) as f:
        users = json.load(f)
    for uid, u in users.items():
        con.execute("INSERT OR REPLACE INTO users VALUES (?,?,?,?)",
                    (uid, u["name"], u["role"], json.dumps(u["deals"])))
    con.commit()


def load_deals(con, deals_json):
    """CRM context: what each deal is. Joined onto facts so 'AP automation'
    finds Ledgerline calls even when nobody said 'AP automation' on the call."""
    with open(deals_json) as f:
        for did, desc in json.load(f).items():
            con.execute("INSERT OR REPLACE INTO deals VALUES (?,?)", (did, desc))
    con.commit()


def deal_context(con, deal):
    r = con.execute("SELECT description FROM deals WHERE id=?", (deal,)).fetchone()
    return r[0] if r else ""


def get_user(con, uid):
    r = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not r:
        raise KeyError(f"unknown user {uid}")
    return {"id": r["id"], "name": r["name"], "role": r["role"],
            "deals": json.loads(r["deals"])}


def add_source(con, meta, text):
    if meta["visibility"] not in VISIBILITY:
        raise ValueError(f"visibility must be one of {VISIBILITY}")
    cur = con.execute(
        "INSERT INTO sources (title,kind,date,author,deal,visibility,text,ingested)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (meta["title"], meta["kind"], meta["date"], meta["author"],
         meta.get("deal", "none"), meta["visibility"], text, time.time()))
    con.commit()
    return cur.lastrowid


def add_fact(con, source_id, f, grounded, embedding=None):
    cur = con.execute(
        "INSERT INTO facts (source_id,company,person,kind,statement,quote,grounded,"
        "embedding,created) VALUES (?,?,?,?,?,?,?,?,?)",
        (source_id, f.get("company", ""), f.get("person", ""), f.get("kind", ""),
         f["statement"], f["quote"], int(grounded),
         json.dumps(embedding) if embedding else None, time.time()))
    con.commit()
    return cur.lastrowid


ACL_SQL = """
  s.visibility = 'firm'
  OR s.author = :uid
  OR (:role = 'partner' AND s.visibility IN ('deal','partners'))
  OR (s.visibility = 'deal' AND s.deal IN (SELECT value FROM json_each(:deals)))
"""


def visible_facts(con, user, include_inactive=False):
    """Every fact this user may see. The permission check happens here, once."""
    status = "" if include_inactive else "AND f.status != 'rejected'"
    rows = con.execute(f"""
      SELECT f.*, s.title, s.kind AS source_kind, s.date, s.author, s.deal,
             s.visibility, COALESCE(d.description, '') AS deal_context
      FROM facts f JOIN sources s ON s.id = f.source_id
      LEFT JOIN deals d ON d.id = s.deal
      WHERE ({ACL_SQL}) {status} AND f.grounded = 1
    """, {"uid": user["id"], "role": user["role"],
          "deals": json.dumps(user["deals"])}).fetchall()
    return [dict(r) for r in rows]


def record_feedback(con, user, fact_id, action, note=""):
    """confirm -> weight up; correct -> new statement, old kept; reject -> hidden."""
    allowed = {f["id"] for f in visible_facts(con, user, include_inactive=True)}
    if fact_id not in allowed:
        raise PermissionError("user cannot see this fact")
    old = con.execute("SELECT statement FROM facts WHERE id=?", (fact_id,)).fetchone()[0]
    if action == "confirm":
        con.execute("UPDATE facts SET weight = MIN(weight + 0.25, 2.0) WHERE id=?", (fact_id,))
    elif action == "reject":
        con.execute("UPDATE facts SET status='rejected' WHERE id=?", (fact_id,))
    elif action == "correct":
        if not note.strip():
            raise ValueError("a correction needs the corrected statement")
        con.execute("UPDATE facts SET statement=?, status='corrected' WHERE id=?",
                    (note.strip(), fact_id))
    else:
        raise ValueError("action must be confirm, correct or reject")
    con.execute("INSERT INTO feedback (fact_id,user_id,action,note,old_statement,ts)"
                " VALUES (?,?,?,?,?,?)", (fact_id, user["id"], action, note, old, time.time()))
    con.commit()
