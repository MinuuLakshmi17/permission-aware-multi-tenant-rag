"""Permission filter unit tests: roles, users, tenants, levels."""

from app.permissions import can_read, visible_chunks
from app.store import get_store


def _user(user_id, tenant_id, role):
    return {"id": user_id, "tenant_id": tenant_id, "role": role}


def _item(tenant_id, roles=None, users=None):
    return {
        "tenant_id": tenant_id,
        "allowed_roles": roles or [],
        "allowed_users": users or [],
    }


def test_public_document_readable_by_every_role_in_tenant():
    item = _item("acme")
    for role in ("admin", "member", "viewer"):
        assert can_read(_user("u1", "acme", role), item)


def test_public_document_not_readable_from_another_tenant():
    item = _item("acme")
    assert not can_read(_user("u1", "globex", "admin"), item)


def test_role_restricted_document_blocks_lower_roles():
    item = _item("acme", roles=["admin"])
    assert can_read(_user("u1", "acme", "admin"), item)
    assert not can_read(_user("u1", "acme", "member"), item)
    assert not can_read(_user("u1", "acme", "viewer"), item)


def test_role_restricted_document_allows_listed_roles():
    item = _item("acme", roles=["admin", "member"])
    assert can_read(_user("u1", "acme", "admin"), item)
    assert can_read(_user("u1", "acme", "member"), item)
    assert not can_read(_user("u1", "acme", "viewer"), item)


def test_user_restricted_document_blocks_other_users_in_tenant():
    item = _item("acme", users=["acme-admin"])
    assert can_read(_user("acme-admin", "acme", "admin"), item)
    assert not can_read(_user("acme-member", "acme", "member"), item)
    assert not can_read(_user("acme-viewer", "acme", "viewer"), item)


def test_role_and_user_restrictions_combine():
    item = _item("acme", roles=["admin"], users=["acme-admin"])
    assert can_read(_user("acme-admin", "acme", "admin"), item)
    assert not can_read(_user("other-admin", "acme", "admin"), item)


def test_visible_chunks_counts_filtered_out(seeded_client):
    # A viewer in acme may not read the admin only salary doc, the
    # member and admin runbook, or the founder letter: 3 chunks hidden.
    viewer = _user("acme-viewer", "acme", "viewer")
    visible, filtered_out = visible_chunks(viewer)
    assert filtered_out == 3
    assert all(c["tenant_id"] == "acme" for c in visible)
    assert len(visible) == 3  # onboarding, roadmap, refund policy

    admin = _user("acme-admin", "acme", "admin")
    visible, filtered_out = visible_chunks(admin)
    assert filtered_out == 0
    assert len(visible) == 6  # all six acme documents, one chunk each

    member = _user("acme-member", "acme", "member")
    visible, filtered_out = visible_chunks(member)
    assert filtered_out == 2  # salary doc and founder letter
    assert len(visible) == 4


def test_visible_chunks_never_include_another_tenant(seeded_client):
    store = get_store()
    assert len(store.list_chunks("acme")) == 6
    assert len(store.list_chunks("globex")) == 5
    viewer = _user("globex-viewer", "globex", "viewer")
    visible, _ = visible_chunks(viewer)
    assert all(c["tenant_id"] == "globex" for c in visible)
