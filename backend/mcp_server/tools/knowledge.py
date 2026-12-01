"""Read-only knowledge tools: fleet incident history, SOPs, safety protocols.

`search_sop` supports two retrievers, selected with the `SOP_RETRIEVER`
environment variable:

  keyword    (default) term-frequency scoring, zero dependencies.
  embedding  dense retrieval with a Hugging Face sentence-transformers model
             (`SOP_EMBEDDING_MODEL`, default all-MiniLM-L6-v2). Requires
             `pip install -r requirements-hf.txt`. If the package or model is
             unavailable the tool falls back to keyword scoring and says so in
             the `retriever` field, so a missing optional dependency can never
             break a run.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

from ._store import DATA_DIR, load_json
from .telemetry import fetch_equipment_specs

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_EXCERPT_CHARS = 600


def search_incident_database(query: str, asset_class: str | None = None, limit: int = 5) -> dict[str, Any]:
    q = query.lower()
    scored = []
    for inc in load_json("incidents.json"):
        if asset_class and inc["asset_class"] != asset_class:
            continue
        haystack = " ".join([inc["root_cause"], *inc["symptoms"]]).lower()
        score = sum(1 for term in q.split() if term in haystack)
        if score:
            scored.append((score, inc))
    scored.sort(key=lambda x: -x[0])
    return {"matches": [i for _, i in scored[:limit]], "query": query}


def get_safety_protocols(asset_id: str | None = None, asset_class: str | None = None) -> dict[str, Any]:
    protocols = load_json("safety_protocols.json")
    cls = asset_class
    if asset_id and not cls:
        spec = fetch_equipment_specs(asset_id)
        cls = spec.get("class") if isinstance(spec, dict) else None
    if not cls:
        return {"error": "must provide asset_id or asset_class"}
    return {"asset_class": cls, "protocols": protocols.get(cls, [])}


# --- SOP retrieval ------------------------------------------------------------
@lru_cache(maxsize=1)
def _sop_sections() -> tuple[dict[str, str], ...]:
    """Parse `sop_documents.md` into one section per `## SOP-...` heading."""
    sop_path = DATA_DIR / "sop_documents.md"
    if not sop_path.exists():
        return ()
    sections: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in sop_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## SOP-"):
            if current:
                sections.append(current)
            # Heading format: `## SOP-XXX-NN: Title` or `## SOP-XXX-NN Title`.
            # The SOP id is always the first whitespace-delimited token.
            header = line[3:].strip()
            current = {"id": header.split()[0].rstrip(":"), "heading": header, "body": ""}
        elif current is not None:
            current["body"] += line + "\n"
    if current:
        sections.append(current)
    return tuple(sections)


def _keyword_rank(query: str, sections: tuple[dict[str, str], ...]) -> list[tuple[float, dict[str, str]]]:
    terms = [t for t in query.lower().split() if len(t) > 2]
    scored = []
    for s in sections:
        haystack = (s["heading"] + " " + s["body"]).lower()
        score = sum(haystack.count(term) for term in terms)
        if score:
            scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    return scored


@lru_cache(maxsize=1)
def _embedding_index(model_name: str):
    """Load the encoder and embed every SOP once. Returns None if unavailable."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        return None
    try:
        model = SentenceTransformer(model_name)
    except Exception:
        return None
    sections = _sop_sections()
    texts = [s["heading"] + "\n" + s["body"] for s in sections]
    return model, model.encode(texts, normalize_embeddings=True)


def _embedding_rank(query: str, sections: tuple[dict[str, str], ...]) -> list[tuple[float, dict[str, str]]] | None:
    index = _embedding_index(os.environ.get("SOP_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL))
    if index is None:
        return None
    model, doc_vectors = index
    query_vector = model.encode([query], normalize_embeddings=True)[0]
    scores = doc_vectors @ query_vector  # cosine similarity on unit vectors
    ranked = sorted(zip(scores.tolist(), sections, strict=True), key=lambda x: -x[0])
    return [(round(score, 4), s) for score, s in ranked]


def search_sop(query: str, limit: int = 3) -> dict[str, Any]:
    """Search the SOP corpus. Used by the Safety Critic to cite procedures."""
    sections = _sop_sections()
    if not sections:
        return {"error": "sop_documents.md not found"}

    retriever = "keyword"
    ranked: list[tuple[float, dict[str, str]]] | None = None
    if os.environ.get("SOP_RETRIEVER", "keyword").lower() == "embedding":
        ranked = _embedding_rank(query, sections)
        retriever = "embedding" if ranked is not None else "keyword (embedding unavailable)"
    if ranked is None:
        ranked = _keyword_rank(query, sections)

    matches = []
    for score, s in ranked[:limit]:
        body = s["body"].strip()
        if len(body) > _EXCERPT_CHARS:
            body = body[:_EXCERPT_CHARS] + "…"
        matches.append({"sop_id": s["id"], "heading": s["heading"], "excerpt": body, "score": score})
    return {"query": query, "matches": matches, "total_sops": len(sections), "retriever": retriever}
