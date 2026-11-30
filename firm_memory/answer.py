"""Answer a question from firm memory, with citations the code can check."""
import re

from . import llm, retrieve

SCHEMA = {
    "type": "object",
    "properties": {
        "answerable": {"type": "boolean"},
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["answerable", "answer", "citations"],
}

SYSTEM = """You answer questions for people at a venture firm using ONLY the numbered
facts provided. Each fact came from a real conversation.

Rules:
- Use only the facts given. If they don't answer the question, set answerable=false
  and say briefly what the firm has no record of. Do not guess.
- A fact about a different company or person than the one asked about does NOT answer
  the question.
- Cite every fact you use inline as [F12], and list the ids in "citations".
- When several conversations say the same thing, say so: repeated signals matter.
- When the facts include both strengths and concerns (for example in a reference
  check), report both. Leaving out a concern is a wrong answer.
- Name the company AND give the specifics. "Kestrel Health" alone is too short;
  say what they need and why.
- Two to five full sentences with the specifics (numbers, names, dates). Plain language.
"""

NO_MEMORY = "The firm has no record you can access on this."


def _fmt(f):
    ctx = f" [About: {f['deal_context']}]" if f.get("deal_context") else ""
    return (f"[F{f['id']}] ({f['source_kind']}, {f['date']}, {f['person']}) "
            f"{f['statement']} Quote: \"{f['quote']}\"{ctx}")


def ask(con, user, question, k=6):
    hits = retrieve.search(con, user, question, k=k)
    if not hits:
        return {"answerable": False, "answer": NO_MEMORY, "citations": [], "facts": []}
    prompt = "Facts:\n" + "\n".join(_fmt(f) for f in hits) + f"\n\nQuestion: {question}"
    out = llm.chat_json(SYSTEM, prompt, SCHEMA)
    allowed = {f["id"] for f in hits}
    inline = {int(x) for x in re.findall(r"\[F(\d+)\]", out.get("answer", ""))}
    cited = set(out.get("citations", [])) | inline
    bad = sorted(cited - allowed)
    out["invalid_citations"] = bad           # surfaced to the user, never hidden
    out["citations"] = sorted(cited & allowed)
    if not out["answerable"]:
        out["citations"] = []
    out["facts"] = hits
    return out
