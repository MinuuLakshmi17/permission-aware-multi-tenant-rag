"""Reranking: deterministic local reranker by default.

The local reranker scores a chunk by combining its embedding cosine
similarity with the query and the share of query terms it contains. Both
signals are in [0, 1], so the combined score is too. A cross encoder can
be selected with RAG_RERANKER=cross-encoder; it is used only when the
sentence-transformers package is importable, otherwise the local reranker
is used and the health endpoint reports local.
"""

from . import config
from .embeddings import cosine, embed_text, tokenize


def rerank(
    query: str,
    candidates: list[dict],
    query_embedding: list[float] | None = None,
) -> list[dict]:
    """Attach a rerank_score to each candidate and sort descending."""
    if config.reranker_provider() == "cross-encoder":
        return _cross_encoder_rerank(query, candidates)
    return _local_rerank(query, candidates, query_embedding)


def _local_rerank(
    query: str,
    candidates: list[dict],
    query_embedding: list[float] | None = None,
) -> list[dict]:
    query_terms = set(tokenize(query))
    q_emb = query_embedding if query_embedding is not None else embed_text(query)
    scored: list[dict] = []
    for cand in candidates:
        chunk_terms = set(tokenize(cand["text"]))
        overlap = (
            len(query_terms & chunk_terms) / len(query_terms) if query_terms else 0.0
        )
        sim = cosine(q_emb, cand.get("embedding") or embed_text(cand["text"]))
        item = dict(cand)
        item["rerank_score"] = 0.5 * sim + 0.5 * overlap
        scored.append(item)
    scored.sort(key=lambda item: item["rerank_score"], reverse=True)
    return scored


def _cross_encoder_rerank(query: str, candidates: list[dict]) -> list[dict]:
    from sentence_transformers import CrossEncoder

    model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    pairs = [(query, cand["text"]) for cand in candidates]
    scores = model.predict(pairs)
    scored: list[dict] = []
    for cand, raw in zip(candidates, scores):
        item = dict(cand)
        item["rerank_score"] = float(raw)
        scored.append(item)
    scored.sort(key=lambda item: item["rerank_score"], reverse=True)
    return scored
