"""FastAPI application for permission-aware-multi-tenant-rag."""

import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from . import config
from .auth import require_role, resolve_identity
from .chunking import chunk_text
from .embeddings import embed_texts
from .permissions import can_read, visible_documents
from .query import answer_question
from .seed_data import run_evaluation, seed_all
from .stats import compute_stats
from .store import get_store

app = FastAPI(
    title="permission-aware-multi-tenant-rag",
    version="1.0.0",
    # FastAPI 0.165.1 ships native telemetry that crashes against the
    # opentelemetry 1.46.0 API it pulls in as a dependency, so it is
    # switched off here. Prometheus metrics are served separately.
    telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False},
)

QUERIES_TOTAL = Counter("rag_queries_total", "Total queries handled")
DOCUMENTS_TOTAL = Counter("rag_documents_ingested_total", "Total documents ingested")
DENIALS_TOTAL = Counter("rag_denials_total", "Permission denials recorded")
RETRIEVAL_LATENCY = Histogram(
    "rag_retrieval_latency_seconds", "Retrieval latency in seconds"
)
QUERY_LATENCY = Histogram("rag_query_latency_seconds", "End to end query latency in seconds")


class TenantIn(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)


class UserIn(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    role: str = Field(min_length=1)


class DocumentIn(BaseModel):
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    tenant_id: str | None = None
    allowed_roles: list[str] = Field(default_factory=list)
    allowed_users: list[str] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
    chunk_size: int | None = None
    chunk_overlap: int | None = None


class QueryIn(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = 5


def _public_chunk(chunk: dict) -> dict:
    return {
        "id": chunk["id"],
        "doc_id": chunk["doc_id"],
        "tenant_id": chunk["tenant_id"],
        "chunk_index": chunk["chunk_index"],
        "text": chunk["text"],
        "metadata": chunk.get("metadata", {}),
        "allowed_roles": chunk.get("allowed_roles", []),
        "allowed_users": chunk.get("allowed_users", []),
        "dense_score": chunk.get("dense_score"),
        "bm25_score": chunk.get("bm25_score"),
        "fusion_score": chunk.get("fusion_score"),
        "rerank_score": chunk.get("rerank_score"),
    }


def _public_document(doc: dict) -> dict:
    public = dict(doc)
    public["chunks"] = [
        {k: v for k, v in chunk.items() if k != "embedding"}
        for chunk in doc.get("chunks", [])
    ]
    return public


def _deny(
    store,
    user: dict,
    action: str,
    target: str,
    detail: str,
) -> None:
    store.record_audit(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        role=user["role"],
        action=action,
        target=target,
        decision="denied",
        detail=detail,
    )
    DENIALS_TOTAL.inc()


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "embedding_provider": config.embedding_provider(),
        "vector_backend": config.vector_backend(),
        "llm_provider": config.llm_model(),
        "auth_mode": config.auth_mode(),
        "tenant_count": len(get_store().list_tenants()),
        "reranker": config.reranker_provider(),
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# -- tenants and users -------------------------------------------------
@app.post("/tenants", status_code=201)
def create_tenant(payload: TenantIn, user: dict = Depends(resolve_identity)) -> dict:
    require_role(user, "admin")
    return get_store().create_tenant(payload.id, payload.name)


@app.get("/tenants")
def list_tenants(user: dict = Depends(resolve_identity)) -> list[dict]:
    return get_store().list_tenants()


@app.post("/users", status_code=201)
def create_user(payload: UserIn, user: dict = Depends(resolve_identity)) -> dict:
    require_role(user, "admin")
    if payload.role not in ("admin", "member", "viewer"):
        raise HTTPException(status_code=400, detail="role must be admin, member, or viewer")
    if payload.tenant_id != user["tenant_id"]:
        _deny(get_store(), user, "user_create", payload.id, "target tenant is not the caller's tenant")
        raise HTTPException(status_code=403, detail="cannot create users in another tenant")
    return get_store().create_user(
        payload.id, payload.name, payload.tenant_id, payload.role
    )


@app.get("/users")
def list_users(
    tenant_id: str | None = None, user: dict = Depends(resolve_identity)
) -> list[dict]:
    if tenant_id and tenant_id != user["tenant_id"]:
        raise HTTPException(status_code=403, detail="cannot list users of another tenant")
    return get_store().list_users(user["tenant_id"])


@app.get("/demo/users")
def demo_users() -> list[dict]:
    """Public user directory for the demo page switcher.

    The seeded user ids are demo identities and the header auth is
    demo grade, so listing them is a convenience for trying the demo,
    not a leak of real credentials.
    """
    return get_store().list_users()


# -- documents ---------------------------------------------------------
@app.post("/documents", status_code=201)
def create_document(
    payload: DocumentIn, user: dict = Depends(resolve_identity)
) -> dict:
    tenant_id = payload.tenant_id or user["tenant_id"]
    if tenant_id != user["tenant_id"]:
        _deny(get_store(), user, "document_create", payload.title, "target tenant is not the caller's tenant")
        raise HTTPException(status_code=403, detail="cannot ingest into another tenant")
    for role in payload.allowed_roles:
        if role not in ("admin", "member", "viewer"):
            raise HTTPException(status_code=400, detail="allowed roles must be admin, member, or viewer")
    store = get_store()
    doc = store.create_document(
        payload.title,
        payload.content,
        tenant_id,
        allowed_roles=payload.allowed_roles,
        allowed_users=payload.allowed_users,
        metadata=payload.metadata,
    )
    size = payload.chunk_size or config.chunk_size()
    overlap = payload.chunk_overlap if payload.chunk_overlap is not None else config.chunk_overlap()
    chunks = chunk_text(payload.content, size, overlap)
    embeddings = embed_texts(chunks)
    for index, (text, emb) in enumerate(zip(chunks, embeddings)):
        store.add_chunk(
            doc["id"],
            tenant_id,
            index,
            text,
            emb,
            allowed_roles=payload.allowed_roles,
            allowed_users=payload.allowed_users,
            metadata=payload.metadata,
        )
    DOCUMENTS_TOTAL.inc()
    store.record_audit(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        role=user["role"],
        action="document_create",
        target=doc["id"],
        chunks_returned=len(chunks),
        decision="allowed",
    )
    doc = store.get_document(doc["id"])
    return _public_document(doc)  # type: ignore[arg-type]


@app.get("/documents")
def list_documents(user: dict = Depends(resolve_identity)) -> list[dict]:
    store = get_store()
    visible = visible_documents(user)
    hidden = len(store.list_documents(user["tenant_id"])) - len(visible)
    store.record_audit(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        role=user["role"],
        action="document_list",
        target="documents",
        chunks_returned=len(visible),
        chunks_filtered_out=hidden,
        decision="allowed",
    )
    return [_public_document(d) for d in visible]


@app.get("/documents/{doc_id}")
def get_document(doc_id: str, user: dict = Depends(resolve_identity)) -> dict:
    store = get_store()
    doc = store.get_document(doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="document not found")
    if doc["tenant_id"] != user["tenant_id"] or not can_read(user, doc):
        _deny(store, user, "document_read", doc_id, "document is not visible to this caller")
        raise HTTPException(status_code=403, detail="document is not visible to this caller")
    store.record_audit(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        role=user["role"],
        action="document_read",
        target=doc_id,
        chunks_returned=len(doc.get("chunks", [])),
        decision="allowed",
    )
    return _public_document(doc)


@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str, user: dict = Depends(resolve_identity)) -> dict:
    store = get_store()
    doc = store.get_document(doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="document not found")
    if doc["tenant_id"] != user["tenant_id"]:
        _deny(store, user, "document_delete", doc_id, "document belongs to another tenant")
        raise HTTPException(status_code=403, detail="cannot delete a document from another tenant")
    require_role(user, "admin")
    store.delete_document(doc_id)
    store.record_audit(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        role=user["role"],
        action="document_delete",
        target=doc_id,
        decision="allowed",
    )
    return {"deleted": doc_id}


# -- query -------------------------------------------------------------
@app.post("/query")
def query(payload: QueryIn, user: dict = Depends(resolve_identity)) -> dict:
    started = time.perf_counter()
    result = answer_question(payload.question, user, top_k=payload.top_k)
    QUERY_LATENCY.observe(time.perf_counter() - started)
    QUERIES_TOTAL.inc()
    result["chunks"] = [_public_chunk(c) for c in result["chunks"]]
    return result


@app.get("/query/history")
def query_history(limit: int = 50, user: dict = Depends(resolve_identity)) -> list[dict]:
    return get_store().list_query_history(limit=limit, tenant_id=user["tenant_id"])


# -- audit and stats ---------------------------------------------------
@app.get("/audit")
def audit(
    limit: int = 100,
    user_id: str | None = None,
    tenant_id: str | None = None,
    action: str | None = None,
    user: dict = Depends(resolve_identity),
) -> list[dict]:
    if tenant_id and tenant_id != user["tenant_id"]:
        raise HTTPException(status_code=403, detail="cannot read another tenant's audit log")
    return get_store().list_audit(
        limit=limit, user_id=user_id, tenant_id=user["tenant_id"], action=action
    )


@app.get("/stats")
def stats(user: dict = Depends(resolve_identity)) -> dict:
    full = compute_stats(tenant_id=user["tenant_id"])
    per_tenant = full["per_tenant"].get(user["tenant_id"], {"queries": 0, "chunks_returned": 0, "chunks_filtered_out": 0})
    return {
        "tenant_id": user["tenant_id"],
        "total_queries": per_tenant["queries"],
        "chunks_returned": per_tenant["chunks_returned"],
        "chunks_filtered_out": per_tenant["chunks_filtered_out"],
        "total_denials": full["denials_by_tenant"].get(user["tenant_id"], 0),
        "audit_entries": full["audit_entries"],
    }


# -- seed and evaluate -------------------------------------------------
@app.post("/seed")
def seed() -> dict:
    return seed_all()


@app.post("/evaluate")
def evaluate() -> dict:
    return run_evaluation()


@app.get("/", response_class=HTMLResponse)
def demo_page() -> str:
    page = Path(__file__).resolve().parent / "static" / "index.html"
    return page.read_text(encoding="utf-8")
