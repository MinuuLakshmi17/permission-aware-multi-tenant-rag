"""Permission filtering for documents and chunks.

The rule is checked on the access metadata carried by every document
and copied onto its chunks:

* the owning tenant must equal the caller's tenant;
* the allowed roles list, when non empty, must contain the caller's
  role (an empty list means every role in the tenant may read it);
* the allowed users list, when non empty, must contain the caller's
  user id (an empty list means no per user restriction applies).

The filter runs before ranking, so an inaccessible chunk never reaches
the dense search, the BM25 search, the fusion, the reranker, the
answer, or the citations. It also gates the document list and document
detail endpoints, so a caller cannot even learn that a restricted
document exists through those routes.
"""

from .store import get_store


def can_read(user: dict, item: dict) -> bool:
    """True when the caller may read a document or chunk."""
    if item.get("tenant_id") != user["tenant_id"]:
        return False
    allowed_roles = item.get("allowed_roles") or []
    if allowed_roles and user["role"] not in allowed_roles:
        return False
    allowed_users = item.get("allowed_users") or []
    if allowed_users and user["id"] not in allowed_users:
        return False
    return True


def visible_documents(user: dict) -> list[dict]:
    """Documents in the caller's tenant that the caller may read."""
    store = get_store()
    return [d for d in store.list_documents(user["tenant_id"]) if can_read(user, d)]


def visible_chunks(user: dict) -> tuple[list[dict], int]:
    """Chunks the caller may read, plus the count filtered out.

    The second value counts every chunk in the caller's tenant that the
    caller may not read, which is the number the permission filter
    removed before ranking. Chunks from other tenants are never counted
    here: they are not part of the caller's corpus at all.
    """
    store = get_store()
    all_chunks = store.list_chunks(user["tenant_id"])
    visible = [c for c in all_chunks if can_read(user, c)]
    return visible, len(all_chunks) - len(visible)
