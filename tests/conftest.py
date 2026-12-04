import os

import pytest
from fastapi.testclient import TestClient

USERS = {
    "acme-admin": {"X-User-Id": "acme-admin", "X-Tenant-Id": "acme"},
    "acme-member": {"X-User-Id": "acme-member", "X-Tenant-Id": "acme"},
    "acme-viewer": {"X-User-Id": "acme-viewer", "X-Tenant-Id": "acme"},
    "globex-admin": {"X-User-Id": "globex-admin", "X-Tenant-Id": "globex"},
    "globex-member": {"X-User-Id": "globex-member", "X-Tenant-Id": "globex"},
    "globex-viewer": {"X-User-Id": "globex-viewer", "X-Tenant-Id": "globex"},
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CHROMA_URL", raising=False)
    from app.main import app

    return TestClient(app)


@pytest.fixture()
def seeded_client(client):
    resp = client.post("/seed")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"tenants": 2, "users": 6, "documents": 11}
    return client


def as_user(user_id: str) -> dict:
    return dict(USERS[user_id])


def _ask(client, question, user_id, **kwargs):
    payload = {"question": question}
    payload.update(kwargs)
    resp = client.post("/query", json=payload, headers=as_user(user_id))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _doc_titles(client, user_id):
    resp = client.get("/documents", headers=as_user(user_id))
    assert resp.status_code == 200, resp.text
    return [d["title"] for d in resp.json()]


def _doc_id(client, user_id, tenant_id, title):
    from app.store import get_store

    for doc in get_store().list_documents(tenant_id):
        if doc["title"] == title:
            return doc["id"]
    raise AssertionError(f"no document titled {title!r} in tenant {tenant_id}")
