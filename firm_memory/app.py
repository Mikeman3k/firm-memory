"""Local web UI. `python3 -m firm_memory.app` then open http://localhost:8765"""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import answer, extract, store

HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.html")
PORT = int(os.environ.get("FM_PORT", "8765"))


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        con = store.connect()
        if u.path == "/":
            with open(HTML, "rb") as fh:
                return self._send(200, fh.read(), "text/html; charset=utf-8")
        if u.path == "/api/users":
            return self._send(200, [store.get_user(con, r[0]) for r in con.execute("SELECT id FROM users")])
        if u.path == "/api/facts":
            uid = parse_qs(u.query).get("user", [""])[0]
            facts = store.visible_facts(con, store.get_user(con, uid))
            for f in facts:
                f.pop("embedding", None)
            return self._send(200, sorted(facts, key=lambda f: -f["id"]))
        self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        con = store.connect()
        try:
            user = store.get_user(con, body["user"])
            if self.path == "/api/ask":
                out = answer.ask(con, user, body["q"])
                for f in out["facts"]:
                    f.pop("embedding", None)
                return self._send(200, out)
            if self.path == "/api/ingest":
                meta = {k: body[k] for k in ("title", "kind", "date", "deal", "visibility")}
                meta["author"] = user["id"]
                t0 = time.time()
                sid, kept, dropped = extract.ingest(con, meta=meta, text=body["text"])
                return self._send(200, {"source_id": sid, "kept": kept, "dropped": dropped,
                                        "seconds": round(time.time() - t0)})
            if self.path == "/api/feedback":
                store.record_feedback(con, user, int(body["fact"]), body["action"], body.get("note", ""))
                return self._send(200, {"ok": True})
        except PermissionError as e:
            return self._send(403, {"error": str(e)})
        except Exception as e:  # surface errors in the UI
            return self._send(400, {"error": f"{type(e).__name__}: {e}"})
        self._send(404, {"error": "not found"})


def main():
    print(f"Firm Memory running at http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
