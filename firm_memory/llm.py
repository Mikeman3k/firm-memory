"""Thin client for a local Ollama server. Standard library only."""
import json
import os
import urllib.request

OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
CHAT_MODEL = os.environ.get("FM_CHAT_MODEL", "llama3.1:8b")
EMBED_MODEL = os.environ.get("FM_EMBED_MODEL", "nomic-embed-text")


def _post(path, payload, timeout=900):
    req = urllib.request.Request(
        OLLAMA + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def chat_json(system, user, schema, temperature=0.0):
    """Ask the model for JSON that matches `schema` (Ollama structured outputs)."""
    out = _post("/api/chat", {
        "model": CHAT_MODEL,
        "stream": False,
        "format": schema,
        "options": {"temperature": temperature, "num_ctx": 8192, "num_predict": 1400},
        "keep_alive": "30m",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    })
    return json.loads(out["message"]["content"])


_embed_ok = None


def embed(texts):
    """Return embeddings, or None if the embedding model isn't installed."""
    global _embed_ok
    if _embed_ok is False:
        return None
    try:
        out = _post("/api/embed", {"model": EMBED_MODEL, "input": texts}, timeout=120)
        _embed_ok = True
        return out["embeddings"]
    except Exception:
        _embed_ok = False
        return None
