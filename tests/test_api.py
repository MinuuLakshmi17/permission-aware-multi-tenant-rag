"""API tests: identity, tenant isolation, role filtering, audit."""

from tests.conftest import _ask, _doc_id, _doc_titles, as_user


def test_health_reports_backends_and_tenant_count(client, seeded_client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["embedding_provider"] == "hash"
    assert body["vector_backend"] == "memory"
    assert body["llm_provider"] == "local"
    assert body["auth_mode"] == "header"
    assert body["tenant_count"] == 2


def test_missing_identity_headers_get_401(seeded_client):
    assert seeded_client.post("/query", json={"question": "hi"}).status_code == 401
    assert seeded_client.get("/documents").status_code == 401
    assert seeded_client.get("/audit").status_code == 401
    assert seeded_client.get("/stats").status_code == 401


def test_unknown_user_gets_401(seeded_client):
    headers = {"X-User-Id": "no-such-user", "X-Tenant-Id": "acme"}
    assert seeded_client.post("/query", json={"question": "hi"}, headers=headers).status_code == 401


def test_tenant_header_mismatch_gets_403(seeded_client):
    headers = {"X-User-Id": "acme-admin", "X-Tenant-Id": "globex"}
    resp = seeded_client.post("/query", json={"question": "hi"}, headers=headers)
    assert resp.status_code == 403


def test_cross_tenant_chunks_never_appear_in_results(seeded_client):
    result = _ask(seeded_client, "What are the Acme salary bands?", "globex-admin")
    assert all(c["tenant_id"] == "globex" for c in result["chunks"])
    assert all(cid in {c["id"] for c in result["chunks"]} for cid in result["citations"])
    assert "120000" not in result["answer"]


def test_cross_tenant_twin_returns_own_tenant_chunk(seeded_client):
    result = _ask(
        seeded_client,
        "How do refunds work and how long do they take?",
        "globex-member",
    )
    assert result["chunks"], "expected the refund policy chunk"
    assert all(c["tenant_id"] == "globex" for c in result["chunks"])
    assert "30 days" in result["answer"]


def test_viewer_cannot_see_admin_only_document(seeded_client):
    result = _ask(seeded_client, "What are the Acme salary bands?", "acme-viewer")
    salary_id = _doc_id(seeded_client, "acme-viewer", "acme", "Acme salary bands")
    assert all(c["doc_id"] != salary_id for c in result["chunks"])
    assert result["chunks_filtered_out"] > 0
    assert "120000" not in result["answer"]


def test_admin_can_see_admin_only_document(seeded_client):
    result = _ask(seeded_client, "What are the Acme salary bands?", "acme-admin")
    salary_id = _doc_id(seeded_client, "acme-admin", "acme", "Acme salary bands")
    assert any(c["doc_id"] == salary_id for c in result["chunks"])
    assert "salary bands" in result["answer"].lower()
    assert result["chunks_filtered_out"] == 0


def test_member_can_see_runbook_but_not_salary_or_founder_letter(seeded_client):
    result = _ask(
        seeded_client,
        "What does the Acme incident response runbook say?",
        "acme-member",
    )
    runbook_id = _doc_id(seeded_client, "acme-member", "acme", "Acme incident response runbook")
    assert any(c["doc_id"] == runbook_id for c in result["chunks"])
    result2 = _ask(seeded_client, "What does the Acme founder letter say?", "acme-member")
    founder_id = _doc_id(seeded_client, "acme-member", "acme", "Acme founder letter")
    assert all(c["doc_id"] != founder_id for c in result2["chunks"])
    assert result2["chunks_filtered_out"] > 0


def test_user_restricted_document_visible_only_to_named_user(seeded_client):
    result = _ask(seeded_client, "What does the Acme founder letter say?", "acme-admin")
    founder_id = _doc_id(seeded_client, "acme-admin", "acme", "Acme founder letter")
    assert any(c["doc_id"] == founder_id for c in result["chunks"])


def test_document_list_is_filtered_by_role(seeded_client):
    assert set(_doc_titles(seeded_client, "acme-viewer")) == {
        "Acme onboarding guide",
        "Acme product roadmap",
        "Shared refund policy",
    }
    assert len(_doc_titles(seeded_client, "acme-admin")) == 6
    assert len(_doc_titles(seeded_client, "globex-viewer")) == 3


def test_document_detail_enforces_permissions(seeded_client):
    salary_id = _doc_id(seeded_client, "acme-admin", "acme", "Acme salary bands")
    assert seeded_client.get(f"/documents/{salary_id}", headers=as_user("acme-admin")).status_code == 200
    assert seeded_client.get(f"/documents/{salary_id}", headers=as_user("acme-viewer")).status_code == 403
    assert seeded_client.get(f"/documents/{salary_id}", headers=as_user("globex-admin")).status_code == 403
    assert seeded_client.get("/documents/does-not-exist", headers=as_user("acme-admin")).status_code == 404


def test_ingest_into_another_tenant_is_forbidden(seeded_client):
    resp = seeded_client.post(
        "/documents",
        json={"title": "Sneaky", "content": "sneaky content", "tenant_id": "globex"},
        headers=as_user("acme-admin"),
    )
    assert resp.status_code == 403


def test_ingest_with_role_restriction_then_visibility(seeded_client):
    resp = seeded_client.post(
        "/documents",
        json={
            "title": "Admin only note",
            "content": "The admin only note says the vault code is 4417.",
            "allowed_roles": ["admin"],
        },
        headers=as_user("acme-admin"),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["tenant_id"] == "acme"
    titles = _doc_titles(seeded_client, "acme-viewer")
    assert "Admin only note" not in titles
    result = _ask(seeded_client, "What does the admin only note say?", "acme-viewer")
    assert "4417" not in result["answer"]


def test_delete_requires_admin_in_tenant(seeded_client):
    doc_id = _doc_id(seeded_client, "acme-admin", "acme", "Acme product roadmap")
    resp = seeded_client.delete(f"/documents/{doc_id}", headers=as_user("acme-member"))
    assert resp.status_code == 403
    resp = seeded_client.delete(f"/documents/{doc_id}", headers=as_user("globex-admin"))
    assert resp.status_code == 403
    resp = seeded_client.delete(f"/documents/{doc_id}", headers=as_user("acme-admin"))
    assert resp.status_code == 200
    assert "Acme product roadmap" not in _doc_titles(seeded_client, "acme-admin")


def test_every_query_writes_an_audit_entry(seeded_client):
    _ask(seeded_client, "What are the Acme salary bands?", "acme-admin")
    _ask(seeded_client, "What are the Acme salary bands?", "acme-viewer")
    _ask(seeded_client, "How do refunds work?", "globex-viewer")
    resp = seeded_client.get("/audit", headers=as_user("acme-admin"))
    assert resp.status_code == 200
    queries = [e for e in resp.json() if e["action"] == "query"]
    assert len(queries) == 2  # only acme entries are visible to acme-admin
    assert all(e["decision"] == "allowed" for e in queries)
    assert all(e["tenant_id"] == "acme" for e in resp.json())


def test_audit_filters_and_append_only(seeded_client):
    _ask(seeded_client, "What are the Acme salary bands?", "acme-admin")
    seeded_client.get("/documents", headers=as_user("acme-admin"))
    resp = seeded_client.get("/audit?action=query", headers=as_user("acme-admin"))
    assert all(e["action"] == "query" for e in resp.json())
    resp = seeded_client.get("/audit?user_id=acme-admin", headers=as_user("acme-admin"))
    assert all(e["user_id"] == "acme-admin" for e in resp.json())
    assert seeded_client.delete("/audit", headers=as_user("acme-admin")).status_code == 405
    assert seeded_client.get("/audit?tenant_id=globex", headers=as_user("acme-admin")).status_code == 403


def test_denial_is_audited_and_counted_in_stats(seeded_client):
    salary_id = _doc_id(seeded_client, "acme-admin", "acme", "Acme salary bands")
    resp = seeded_client.get(f"/documents/{salary_id}", headers=as_user("acme-viewer"))
    assert resp.status_code == 403
    stats = seeded_client.get("/stats", headers=as_user("acme-admin")).json()
    assert stats["total_denials"] == 1
    assert stats["tenant_id"] == "acme"


def test_stats_are_scoped_to_the_callers_tenant(seeded_client):
    _ask(seeded_client, "How do refunds work?", "acme-admin")
    _ask(seeded_client, "How do refunds work?", "globex-admin")
    acme = seeded_client.get("/stats", headers=as_user("acme-admin")).json()
    globex = seeded_client.get("/stats", headers=as_user("globex-admin")).json()
    assert acme["total_queries"] == 1
    assert globex["total_queries"] == 1


def test_tenant_and_user_management(seeded_client):
    resp = seeded_client.post(
        "/tenants", json={"id": "initech", "name": "Initech"}, headers=as_user("acme-admin")
    )
    assert resp.status_code == 201
    resp = seeded_client.post(
        "/tenants", json={"id": "initech", "name": "Initech"}, headers=as_user("acme-viewer")
    )
    assert resp.status_code == 403
    resp = seeded_client.post(
        "/users",
        json={"id": "initech-admin", "name": "Ivy", "tenant_id": "initech", "role": "admin"},
        headers=as_user("acme-admin"),
    )
    assert resp.status_code == 403  # admin may only add users to their own tenant
    resp = seeded_client.post(
        "/users",
        json={"id": "acme-newbie", "name": "Nia", "tenant_id": "acme", "role": "member"},
        headers=as_user("acme-admin"),
    )
    assert resp.status_code == 201
    resp = seeded_client.post(
        "/users",
        json={"id": "bad-role", "name": "Bo", "tenant_id": "acme", "role": "superuser"},
        headers=as_user("acme-admin"),
    )
    assert resp.status_code == 400


def test_query_history_is_scoped_to_tenant(seeded_client):
    _ask(seeded_client, "How do refunds work?", "acme-admin")
    _ask(seeded_client, "How do refunds work?", "globex-admin")
    history = seeded_client.get("/query/history", headers=as_user("acme-admin")).json()
    assert len(history) == 1
    assert history[0]["tenant_id"] == "acme"


def test_evaluate_reports_zero_leakage_and_full_coverage(seeded_client):
    resp = seeded_client.post("/evaluate")
    assert resp.status_code == 200
    body = resp.json()
    assert body["n_probes"] == 10
    assert body["cross_tenant_leaks"] == 0
    assert body["role_leaks"] == 0
    assert body["accessible_recall"] == 1.0
    assert body["audit_coverage"] == 1.0


def test_seed_is_idempotent(seeded_client):
    resp = seeded_client.post("/seed")
    assert resp.status_code == 200
    assert resp.json() == {"tenants": 0, "users": 0, "documents": 0}


def test_demo_page_returns_html(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "Permission Aware Multi Tenant RAG" in resp.text
    assert "fetch('/documents'" in resp.text
    assert "fetch('/query'" in resp.text
    assert "cdn" not in resp.text.lower()


def test_demo_users_endpoint_lists_seeded_users(seeded_client):
    resp = seeded_client.get("/demo/users")
    assert resp.status_code == 200
    ids = {u["id"] for u in resp.json()}
    assert ids == {
        "acme-admin",
        "acme-member",
        "acme-viewer",
        "globex-admin",
        "globex-member",
        "globex-viewer",
    }
