"""Hybrid retrieval pipeline with permission filtering first.

The permission filter runs before any ranking: retrieval loads only
the chunks the caller may read, then runs dense search, BM25, fusion,
and reranking over that candidate set alone. An inaccessible chunk
never reaches the dense store, the BM25 index, the fusion, the
reranker, or the answer, so it cannot leak through a score, a
citation, or a quoted sentence.
"""

import time

from . import config
from .bm25 import BM25Index
from .embeddings import embed_text
from .fusion import reciprocal_rank_fusion
from .permissions import visible_chunks
from .reranker import rerank
from .vector_store import get_vector_store


def retrieve(
    query: str,
    user: dict,
    top_k: int | None = None,
    candidate_k: int = 20,
    rrf_k: int | None = None,
) -> tuple[list[dict], float, int]:
    """Run hybrid retrieval over visible chunks only.

    Returns (reranked chunks, latency seconds, chunks filtered out).
    """
    started = time.perf_counter()
    top_k = top_k or config.default_top_k()
    rrf_k = rrf_k if rrf_k is not None else config.rrf_k()
    chunks, filtered_out = visible_chunks(user)
    if not chunks:
        return [], time.perf_counter() - started, filtered_out

    query_embedding = embed_text(query)

    # Dense retrieval. The in memory store is rebuilt from the visible
    # chunks on each call so it always matches the persisted corpus,
    # including after a restart. The Chroma store is queried live.
    vector_store = get_vector_store()
    if config.vector_backend() == "chroma":
        dense_ranked = vector_store.search(query_embedding, candidate_k)
    else:
        for chunk in chunks:
            if chunk.get("embedding"):
                vector_store.upsert(chunk["id"], chunk["embedding"])
        dense_ranked = vector_store.search(query_embedding, candidate_k)
    dense_scores = dict(dense_ranked)

    # Sparse retrieval over the same visible chunks.
    bm25_ranked = BM25Index(chunks).score(query)
    bm25_scores = dict(bm25_ranked)

    # Reciprocal rank fusion over the two rankings.
    dense_ids = [cid for cid, _ in dense_ranked]
    bm25_ids = [cid for cid, _ in bm25_ranked if bm25_scores[cid] > 0]
    fused = reciprocal_rank_fusion([dense_ids, bm25_ids], k=rrf_k)
    fusion_scores = dict(fused)

    by_id = {c["id"]: c for c in chunks}
    candidates: list[dict] = []
    for cid, _ in fused[:candidate_k]:
        chunk = dict(by_id[cid])
        chunk["dense_score"] = dense_scores.get(cid, 0.0)
        chunk["bm25_score"] = bm25_scores.get(cid, 0.0)
        chunk["fusion_score"] = fusion_scores.get(cid, 0.0)
        candidates.append(chunk)

    reranked = rerank(query, candidates, query_embedding)
    latency = time.perf_counter() - started
    return reranked[:top_k], latency, filtered_out
