"""Statistics computed from the query history and the audit log."""

from .store import get_store


def compute_stats(tenant_id: str | None = None) -> dict:
    """Per tenant query counts, filtered out totals, denial counts.

    When tenant_id is given, every number is scoped to that tenant.
    """
    store = get_store()
    history = store.list_query_history(limit=10000, tenant_id=tenant_id)
    audit = store.list_audit(limit=10000, tenant_id=tenant_id)

    per_tenant: dict[str, dict] = {}
    for record in history:
        tenant = record["tenant_id"]
        slot = per_tenant.setdefault(
            tenant, {"queries": 0, "chunks_returned": 0, "chunks_filtered_out": 0}
        )
        slot["queries"] += 1
        slot["chunks_returned"] += len(record.get("chunk_ids", []))
        slot["chunks_filtered_out"] += record.get("chunks_filtered_out", 0)

    denials = 0
    denied_by_tenant: dict[str, int] = {}
    for entry in audit:
        if entry["decision"] == "denied":
            denials += 1
            denied_by_tenant[entry["tenant_id"]] = (
                denied_by_tenant.get(entry["tenant_id"], 0) + 1
            )

    return {
        "total_queries": len(history),
        "total_denials": denials,
        "per_tenant": per_tenant,
        "denials_by_tenant": denied_by_tenant,
        "audit_entries": len(audit),
    }
