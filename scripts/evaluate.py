"""Command line evaluation runner: prints the permission probe results."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.seed_data import run_evaluation  # noqa: E402


def main() -> None:
    result = run_evaluation()
    print(f"probes: {result['n_probes']}")
    print(f"cross tenant leaks: {result['cross_tenant_leaks']}")
    print(f"role leaks: {result['role_leaks']}")
    print(
        "accessible recall: "
        f"{result['accessible_recall']:.3f} "
        f"({result['accessible_recall_hits']}/{result['accessible_recall_probes']})"
    )
    print(
        "audit coverage: "
        f"{result['audit_coverage']:.3f} "
        f"({result['audit_entries_written']}/{result['n_probes']})"
    )
    print(f"corpus: {result['corpus_documents']} documents, {result['corpus_chunks']} chunks")
    for entry in result["results"]:
        print(
            f"  {entry['name']}: returned {entry['chunks_returned']}, "
            f"leaked {entry['leaked_chunks']}, "
            f"filtered out {entry['chunks_filtered_out']}, "
            f"recalled {entry['recalled']}"
        )
    print(json.dumps(result, indent=2)[:2000])


if __name__ == "__main__":
    main()
