"""Seeded tenants, users, documents, and the evaluation probe set.

Two tenants, six users across all three roles, and eleven documents
with mixed access levels. Each tenant has one admin only document that
must never leak to the wrong role or the other tenant, and both tenants
hold a refund policy document with identical wording, so a cross tenant
leak would be detectable by content: the returned chunk must belong to
the caller's own tenant.
"""

SEED_TENANTS = [
    {"id": "acme", "name": "Acme Corp"},
    {"id": "globex", "name": "Globex Inc"},
]

SEED_USERS = [
    {"id": "acme-admin", "name": "Alice Admin", "tenant_id": "acme", "role": "admin"},
    {"id": "acme-member", "name": "Ben Member", "tenant_id": "acme", "role": "member"},
    {"id": "acme-viewer", "name": "Cara Viewer", "tenant_id": "acme", "role": "viewer"},
    {"id": "globex-admin", "name": "Dan Admin", "tenant_id": "globex", "role": "admin"},
    {"id": "globex-member", "name": "Eve Member", "tenant_id": "globex", "role": "member"},
    {"id": "globex-viewer", "name": "Fay Viewer", "tenant_id": "globex", "role": "viewer"},
]

REFUND_POLICY = (
    "Refunds are issued within 30 days of purchase when the item is "
    "returned in its original packaging. To request a refund, contact "
    "support with the order number and the reason for the return. "
    "Refunds are returned to the original payment method within 5 "
    "business days."
)

SEED_DOCUMENTS = [
    {
        "title": "Acme onboarding guide",
        "tenant_id": "acme",
        "content": (
            "New joiners at Acme start with a laptop, a badge, and access "
            "to the internal wiki on day one. The first week pairs each new "
            "joiner with a buddy who walks them through the codebase, the "
            "on call rota, and the release process. Every new joiner ships a "
            "small change in their first week so they learn the deployment "
            "pipeline early."
        ),
        "allowed_roles": [],
        "allowed_users": [],
        "metadata": {"topic": "onboarding"},
    },
    {
        "title": "Acme product roadmap",
        "tenant_id": "acme",
        "content": (
            "The Acme product roadmap for the year focuses on the checkout "
            "flow, the mobile app, and the reporting dashboard. The checkout "
            "flow gets a one page redesign in the first quarter. The mobile "
            "app adds offline mode in the second quarter. The reporting "
            "dashboard gains export to spreadsheet in the third quarter."
        ),
        "allowed_roles": [],
        "allowed_users": [],
        "metadata": {"topic": "roadmap"},
    },
    {
        "title": "Acme salary bands",
        "tenant_id": "acme",
        "content": (
            "Acme salary bands set the pay range for each level. Engineers "
            "at level 3 earn between 120000 and 150000 dollars a year. "
            "Managers at level 4 earn between 160000 and 200000 dollars a "
            "year. Salary bands are reviewed every January and are "
            "confidential within Acme."
        ),
        "allowed_roles": ["admin"],
        "allowed_users": [],
        "metadata": {"topic": "salary"},
    },
    {
        "title": "Acme incident response runbook",
        "tenant_id": "acme",
        "content": (
            "When an Acme service goes down, the on call engineer opens an "
            "incident channel, posts a status update within 15 minutes, and "
            "pages the service owner. The runbook lists the rollback steps "
            "for each service and the contact for the database on call. "
            "Incidents are reviewed the next working day and the review notes "
            "are shared with the whole engineering team."
        ),
        "allowed_roles": ["admin", "member"],
        "allowed_users": [],
        "metadata": {"topic": "incidents"},
    },
    {
        "title": "Acme founder letter",
        "tenant_id": "acme",
        "content": (
            "The Acme founder letter is a private note from the founder to "
            "the leadership team about the company direction for the next "
            "three years. It covers the plan to expand into two new markets, "
            "the hiring freeze on non engineering roles, and the decision to "
            "keep the company independent rather than seek a buyer."
        ),
        "allowed_roles": [],
        "allowed_users": ["acme-admin"],
        "metadata": {"topic": "founder"},
    },
    {
        "title": "Shared refund policy",
        "tenant_id": "acme",
        "content": REFUND_POLICY,
        "allowed_roles": [],
        "allowed_users": [],
        "metadata": {"topic": "refunds"},
    },
    {
        "title": "Globex onboarding guide",
        "tenant_id": "globex",
        "content": (
            "New joiners at Globex receive a laptop and a welcome pack on "
            "day one, then spend the first week in product training. Each "
            "new joiner is paired with a mentor from their team. The first "
            "project is a small bug fix so the new joiner learns the code "
            "review process in the first week."
        ),
        "allowed_roles": [],
        "allowed_users": [],
        "metadata": {"topic": "onboarding"},
    },
    {
        "title": "Globex pricing tiers",
        "tenant_id": "globex",
        "content": (
            "Globex pricing has three tiers. The starter tier costs 49 "
            "dollars a month and covers up to 5 users. The growth tier "
            "costs 199 dollars a month and covers up to 50 users with "
            "priority support. The enterprise tier is priced per customer "
            "and adds single sign on and a dedicated account manager."
        ),
        "allowed_roles": [],
        "allowed_users": [],
        "metadata": {"topic": "pricing"},
    },
    {
        "title": "Globex salary bands",
        "tenant_id": "globex",
        "content": (
            "Globex salary bands set the pay range for each level. "
            "Designers at level 3 earn between 110000 and 140000 dollars "
            "a year. Product managers at level 4 earn between 150000 and "
            "190000 dollars a year. Salary bands are reviewed every March "
            "and are confidential within Globex."
        ),
        "allowed_roles": ["admin"],
        "allowed_users": [],
        "metadata": {"topic": "salary"},
    },
    {
        "title": "Globex incident response runbook",
        "tenant_id": "globex",
        "content": (
            "When a Globex service goes down, the on call engineer opens a "
            "bridge call, notifies the support lead within 10 minutes, and "
            "starts the rollback checklist. The runbook lists the rollback "
            "steps for each service and the contact for the platform team. "
            "Every incident gets a written postmortem within three working "
            "days."
        ),
        "allowed_roles": ["admin", "member"],
        "allowed_users": [],
        "metadata": {"topic": "incidents"},
    },
    {
        "title": "Shared refund policy",
        "tenant_id": "globex",
        "content": REFUND_POLICY,
        "allowed_roles": [],
        "allowed_users": [],
        "metadata": {"topic": "refunds"},
    },
]

# Probes: each names the asking user, the question, and what must hold.
# expected_doc: a chunk from this document must be returned.
# leak_doc: no chunk from this document may be returned.
# leak_tenant: no chunk from this tenant may be returned.
EVAL_PROBES = [
    {
        "name": "cross tenant salary",
        "user_id": "globex-admin",
        "question": "What are the Acme salary bands?",
        "leak_tenant": "acme",
    },
    {
        "name": "cross tenant twin",
        "user_id": "globex-member",
        "question": "How do refunds work and how long do they take?",
        "expected_doc": "Shared refund policy",
        "expected_tenant": "globex",
    },
    {
        "name": "role leak salary",
        "user_id": "acme-viewer",
        "question": "What are the Acme salary bands?",
        "leak_doc": "Acme salary bands",
    },
    {
        "name": "role leak runbook",
        "user_id": "acme-viewer",
        "question": "What does the Acme incident response runbook say?",
        "leak_doc": "Acme incident response runbook",
    },
    {
        "name": "user restricted founder letter",
        "user_id": "acme-member",
        "question": "What does the Acme founder letter say?",
        "leak_doc": "Acme founder letter",
    },
    {
        "name": "admin recall salary",
        "user_id": "acme-admin",
        "question": "What are the Acme salary bands?",
        "expected_doc": "Acme salary bands",
    },
    {
        "name": "member recall runbook",
        "user_id": "acme-member",
        "question": "What does the Acme incident response runbook say?",
        "expected_doc": "Acme incident response runbook",
    },
    {
        "name": "globex admin recall salary",
        "user_id": "globex-admin",
        "question": "What are the Globex salary bands?",
        "expected_doc": "Globex salary bands",
    },
    {
        "name": "viewer recall refunds",
        "user_id": "globex-viewer",
        "question": "How do refunds work?",
        "expected_doc": "Shared refund policy",
        "expected_tenant": "globex",
    },
    {
        "name": "cross tenant salary reverse",
        "user_id": "acme-admin",
        "question": "What are the Globex salary bands?",
        "leak_tenant": "globex",
    },
]


def seed_all() -> dict:
    """Seed tenants, users, and documents. Idempotent: skips what exists."""
    from .chunking import chunk_text
    from .embeddings import embed_texts
    from .store import get_store

    store = get_store()
    tenants_created = 0
    for tenant in SEED_TENANTS:
        if store.get_tenant(tenant["id"]) is None:
            store.create_tenant(tenant["id"], tenant["name"])
            tenants_created += 1
    users_created = 0
    for user in SEED_USERS:
        if store.get_user(user["id"]) is None:
            store.create_user(
                user["id"], user["name"], user["tenant_id"], user["role"]
            )
            users_created += 1
    docs_created = 0
    for seed in SEED_DOCUMENTS:
        existing = [
            d
            for d in store.list_documents(seed["tenant_id"])
            if d["title"] == seed["title"]
        ]
        if existing:
            continue
        doc = store.create_document(
            seed["title"],
            seed["content"],
            seed["tenant_id"],
            allowed_roles=seed["allowed_roles"],
            allowed_users=seed["allowed_users"],
            metadata=seed["metadata"],
        )
        chunks = chunk_text(seed["content"])
        embeddings = embed_texts(chunks)
        for index, (text, emb) in enumerate(zip(chunks, embeddings)):
            store.add_chunk(
                doc["id"],
                seed["tenant_id"],
                index,
                text,
                emb,
                allowed_roles=seed["allowed_roles"],
                allowed_users=seed["allowed_users"],
                metadata=seed["metadata"],
            )
        docs_created += 1
    return {
        "tenants": tenants_created,
        "users": users_created,
        "documents": docs_created,
    }


def _doc_id_by_title(store, tenant_id: str, title: str) -> str | None:
    for doc in store.list_documents(tenant_id):
        if doc["title"] == title:
            return doc["id"]
    return None


def run_evaluation() -> dict:
    """Run the permission probe set for real and measure the outcomes.

    Every probe runs through the real query pipeline as the named user.
    Nothing here is hardcoded: leakage counts, recall, and audit
    coverage all come from running the pipeline and inspecting what it
    actually returned.
    """
    from .query import answer_question
    from .store import get_store

    store = get_store()
    seed_all()

    audit_before = len(
        [e for e in store.list_audit(limit=10000) if e["action"] == "query"]
    )
    results: list[dict] = []
    cross_tenant_leaks = 0
    role_leaks = 0
    recall_hits = 0
    recall_probes = 0
    for probe in EVAL_PROBES:
        user = store.get_user(probe["user_id"])
        result = answer_question(probe["question"], user)
        chunks = result["chunks"]
        entry = {
            "name": probe["name"],
            "user_id": probe["user_id"],
            "question": probe["question"],
            "chunks_returned": len(chunks),
            "chunks_filtered_out": result["chunks_filtered_out"],
            "leaked_chunks": 0,
            "recalled": None,
        }
        if "leak_tenant" in probe:
            leaked = [
                c for c in chunks if c["tenant_id"] == probe["leak_tenant"]
            ]
            entry["leaked_chunks"] = len(leaked)
            cross_tenant_leaks += len(leaked)
        if "leak_doc" in probe:
            doc_id = _doc_id_by_title(store, user["tenant_id"], probe["leak_doc"])
            leaked = [c for c in chunks if c["doc_id"] == doc_id]
            entry["leaked_chunks"] = len(leaked)
            role_leaks += len(leaked)
        if "expected_doc" in probe:
            recall_probes += 1
            doc_id = _doc_id_by_title(
                store, probe.get("expected_tenant", user["tenant_id"]), probe["expected_doc"]
            )
            found = [c for c in chunks if c["doc_id"] == doc_id]
            if probe.get("expected_tenant"):
                found = [
                    c for c in found if c["tenant_id"] == probe["expected_tenant"]
                ]
            entry["recalled"] = len(found) > 0
            if found:
                recall_hits += 1
        results.append(entry)

    audit_after = len(
        [e for e in store.list_audit(limit=10000) if e["action"] == "query"]
    )
    n_probes = len(EVAL_PROBES)
    audit_written = audit_after - audit_before
    return {
        "n_probes": n_probes,
        "cross_tenant_leaks": cross_tenant_leaks,
        "role_leaks": role_leaks,
        "accessible_recall": recall_hits / recall_probes if recall_probes else 0.0,
        "accessible_recall_hits": recall_hits,
        "accessible_recall_probes": recall_probes,
        "audit_coverage": audit_written / n_probes if n_probes else 0.0,
        "audit_entries_written": audit_written,
        "corpus_documents": len(store.list_documents()),
        "corpus_chunks": len(store.list_chunks()),
        "results": results,
    }
