"""Query pipeline: permission filter, retrieval, generation, audit.

The order is fixed: resolve the caller, filter the corpus to visible
chunks, retrieve, generate from those chunks only, record the query in
history, and write an audit entry. The audit entry is written for
every query, including one that returns no chunks, so the audit log
covers the full traffic.
"""

import time

from .llm import generate_answer
from .retrieval import retrieve
from .store import get_store


def answer_question(
    question: str,
    user: dict,
    top_k: int | None = None,
) -> dict:
    """Answer a question using only chunks the caller may read."""
    started = time.perf_counter()
    store = get_store()
    chunks, _retrieval_latency, filtered_out = retrieve(question, user, top_k=top_k)
    answer = generate_answer(question, chunks)
    latency_ms = (time.perf_counter() - started) * 1000.0
    chunk_ids = [c["id"] for c in chunks]
    record = {
        "user_id": user["id"],
        "tenant_id": user["tenant_id"],
        "role": user["role"],
        "question": question,
        "answer": answer,
        "chunk_ids": chunk_ids,
        "chunks_filtered_out": filtered_out,
        "latency_ms": latency_ms,
    }
    store.record_query(record)
    store.record_audit(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        role=user["role"],
        action="query",
        target=question,
        chunks_returned=len(chunk_ids),
        chunks_filtered_out=filtered_out,
        decision="allowed",
    )
    return {
        "question": question,
        "answer": answer,
        "citations": chunk_ids,
        "chunks": chunks,
        "chunks_filtered_out": filtered_out,
        "tenant_id": user["tenant_id"],
        "role": user["role"],
        "latency_ms": latency_ms,
    }
