"""SQLite persistence via the standard library sqlite3 module.

Tenants, users, documents, chunks, query history, and the audit log live
in a single SQLite file under RAG_DATA_DIR, so the corpus and the audit
trail survive a server restart in the same data directory. One
connection per store instance, guarded by a lock, is enough for this
service.

Access metadata lives on every document and is copied onto its chunks:
the owning tenant id, the list of roles allowed to read it, and the
optional list of specific users allowed to read it. An empty allowed
roles list means every role in the tenant may read it; an empty allowed
users list means no per user restriction applies. Retrieval filters on
this metadata before any ranking happens.
"""

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import config

_stores: dict[str, "Store"] = {}


def get_store() -> "Store":
    path = str(config.db_path())
    if path not in _stores:
        _stores[path] = Store(config.db_path())
    return _stores[path]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tenants (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    tenant_id TEXT NOT NULL REFERENCES tenants(id),
                    role TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    allowed_roles_json TEXT NOT NULL DEFAULT '[]',
                    allowed_users_json TEXT NOT NULL DEFAULT '[]',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL REFERENCES documents(id),
                    tenant_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    embedding_json TEXT NOT NULL DEFAULT '[]',
                    allowed_roles_json TEXT NOT NULL DEFAULT '[]',
                    allowed_users_json TEXT NOT NULL DEFAULT '[]',
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS query_history (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    chunk_ids_json TEXT NOT NULL DEFAULT '[]',
                    chunks_filtered_out INTEGER NOT NULL DEFAULT 0,
                    latency_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    chunks_returned INTEGER NOT NULL DEFAULT 0,
                    chunks_filtered_out INTEGER NOT NULL DEFAULT 0,
                    decision TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            self.conn.commit()

    # -- tenants -------------------------------------------------------
    def create_tenant(self, tenant_id: str, name: str) -> dict:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO tenants (id, name, created_at)"
                " VALUES (?, ?, ?)",
                (tenant_id, name, _now()),
            )
            self.conn.commit()
        return {"id": tenant_id, "name": name}

    def get_tenant(self, tenant_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM tenants WHERE id = ?", (tenant_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def list_tenants(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM tenants ORDER BY created_at"
        ).fetchall()
        return [dict(r) for r in rows]

    # -- users ---------------------------------------------------------
    def create_user(
        self, user_id: str, name: str, tenant_id: str, role: str
    ) -> dict:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO users (id, name, tenant_id, role, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (user_id, name, tenant_id, role, _now()),
            )
            self.conn.commit()
        return {"id": user_id, "name": name, "tenant_id": tenant_id, "role": role}

    def get_user(self, user_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def list_users(self, tenant_id: str | None = None) -> list[dict]:
        if tenant_id:
            rows = self.conn.execute(
                "SELECT * FROM users WHERE tenant_id = ? ORDER BY created_at",
                (tenant_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM users ORDER BY created_at"
            ).fetchall()
        return [dict(r) for r in rows]

    # -- documents -----------------------------------------------------
    def create_document(
        self,
        title: str,
        content: str,
        tenant_id: str,
        allowed_roles: list[str] | None = None,
        allowed_users: list[str] | None = None,
        metadata: dict | None = None,
    ) -> dict:
        doc_id = uuid.uuid4().hex[:12]
        with self._lock:
            self.conn.execute(
                "INSERT INTO documents"
                " (id, tenant_id, title, content, allowed_roles_json,"
                " allowed_users_json, metadata_json, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    doc_id,
                    tenant_id,
                    title,
                    content,
                    json.dumps(allowed_roles or []),
                    json.dumps(allowed_users or []),
                    json.dumps(metadata or {}),
                    _now(),
                ),
            )
            self.conn.commit()
        return self.get_document(doc_id)  # type: ignore[return-value]

    def get_document(self, doc_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if row is None:
            return None
        doc = dict(row)
        doc["allowed_roles"] = json.loads(doc.pop("allowed_roles_json"))
        doc["allowed_users"] = json.loads(doc.pop("allowed_users_json"))
        doc["metadata"] = json.loads(doc.pop("metadata_json"))
        doc["chunks"] = self.get_chunks(doc_id)
        return doc

    def list_documents(self, tenant_id: str | None = None) -> list[dict]:
        if tenant_id:
            rows = self.conn.execute(
                "SELECT * FROM documents WHERE tenant_id = ? ORDER BY created_at DESC",
                (tenant_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM documents ORDER BY created_at DESC"
            ).fetchall()
        docs = []
        for row in rows:
            doc = dict(row)
            doc["allowed_roles"] = json.loads(doc.pop("allowed_roles_json"))
            doc["allowed_users"] = json.loads(doc.pop("allowed_users_json"))
            doc["metadata"] = json.loads(doc.pop("metadata_json"))
            doc["chunk_count"] = self.conn.execute(
                "SELECT COUNT(*) FROM chunks WHERE doc_id = ?", (doc["id"],)
            ).fetchone()[0]
            docs.append(doc)
        return docs

    def delete_document(self, doc_id: str) -> bool:
        with self._lock:
            self.conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            cur = self.conn.execute(
                "DELETE FROM documents WHERE id = ?", (doc_id,)
            )
            self.conn.commit()
        return cur.rowcount > 0

    # -- chunks --------------------------------------------------------
    def add_chunk(
        self,
        doc_id: str,
        tenant_id: str,
        chunk_index: int,
        text: str,
        embedding: list[float],
        allowed_roles: list[str] | None = None,
        allowed_users: list[str] | None = None,
        metadata: dict | None = None,
    ) -> dict:
        chunk_id = f"{doc_id}-{chunk_index}"
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO chunks"
                " (id, doc_id, tenant_id, chunk_index, text, embedding_json,"
                " allowed_roles_json, allowed_users_json, metadata_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    chunk_id,
                    doc_id,
                    tenant_id,
                    chunk_index,
                    text,
                    json.dumps(embedding),
                    json.dumps(allowed_roles or []),
                    json.dumps(allowed_users or []),
                    json.dumps(metadata or {}),
                ),
            )
            self.conn.commit()
        return self.get_chunk(chunk_id)  # type: ignore[return-value]

    def get_chunk(self, chunk_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM chunks WHERE id = ?", (chunk_id,)
        ).fetchone()
        if row is None:
            return None
        return self._chunk_dict(row)

    def get_chunks(self, doc_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM chunks WHERE doc_id = ? ORDER BY chunk_index",
            (doc_id,),
        ).fetchall()
        return [self._chunk_dict(r) for r in rows]

    def list_chunks(self, tenant_id: str | None = None) -> list[dict]:
        if tenant_id:
            rows = self.conn.execute(
                "SELECT * FROM chunks WHERE tenant_id = ? ORDER BY doc_id, chunk_index",
                (tenant_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM chunks ORDER BY doc_id, chunk_index"
            ).fetchall()
        return [self._chunk_dict(r) for r in rows]

    @staticmethod
    def _chunk_dict(row: sqlite3.Row) -> dict:
        chunk = dict(row)
        chunk["embedding"] = json.loads(chunk.pop("embedding_json"))
        chunk["allowed_roles"] = json.loads(chunk.pop("allowed_roles_json"))
        chunk["allowed_users"] = json.loads(chunk.pop("allowed_users_json"))
        chunk["metadata"] = json.loads(chunk.pop("metadata_json"))
        return chunk

    # -- query history -------------------------------------------------
    def record_query(self, record: dict) -> dict:
        qid = uuid.uuid4().hex[:12]
        with self._lock:
            self.conn.execute(
                "INSERT INTO query_history"
                " (id, user_id, tenant_id, role, question, answer,"
                " chunk_ids_json, chunks_filtered_out, latency_ms, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    qid,
                    record["user_id"],
                    record["tenant_id"],
                    record["role"],
                    record["question"],
                    record["answer"],
                    json.dumps(record.get("chunk_ids", [])),
                    record.get("chunks_filtered_out", 0),
                    record["latency_ms"],
                    _now(),
                ),
            )
            self.conn.commit()
        return dict(record, id=qid)

    def list_query_history(
        self, limit: int = 50, tenant_id: str | None = None
    ) -> list[dict]:
        if tenant_id:
            rows = self.conn.execute(
                "SELECT * FROM query_history WHERE tenant_id = ?"
                " ORDER BY created_at DESC LIMIT ?",
                (tenant_id, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM query_history ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["chunk_ids"] = json.loads(item.pop("chunk_ids_json"))
            out.append(item)
        return out

    # -- audit log -----------------------------------------------------
    def record_audit(
        self,
        user_id: str,
        tenant_id: str,
        role: str,
        action: str,
        target: str,
        chunks_returned: int = 0,
        chunks_filtered_out: int = 0,
        decision: str = "allowed",
        detail: str = "",
    ) -> dict:
        entry_id = uuid.uuid4().hex[:12]
        with self._lock:
            self.conn.execute(
                "INSERT INTO audit_log"
                " (id, user_id, tenant_id, role, action, target,"
                " chunks_returned, chunks_filtered_out, decision, detail,"
                " created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    entry_id,
                    user_id,
                    tenant_id,
                    role,
                    action,
                    target,
                    chunks_returned,
                    chunks_filtered_out,
                    decision,
                    detail,
                    _now(),
                ),
            )
            self.conn.commit()
        return {
            "id": entry_id,
            "user_id": user_id,
            "tenant_id": tenant_id,
            "role": role,
            "action": action,
            "target": target,
            "chunks_returned": chunks_returned,
            "chunks_filtered_out": chunks_filtered_out,
            "decision": decision,
            "detail": detail,
        }

    def list_audit(
        self,
        limit: int = 100,
        user_id: str | None = None,
        tenant_id: str | None = None,
        action: str | None = None,
    ) -> list[dict]:
        query = "SELECT * FROM audit_log WHERE 1 = 1"
        params: list = []
        if user_id:
            query += " AND user_id = ?"
            params.append(user_id)
        if tenant_id:
            query += " AND tenant_id = ?"
            params.append(tenant_id)
        if action:
            query += " AND action = ?"
            params.append(action)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
