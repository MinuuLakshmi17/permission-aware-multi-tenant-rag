"""Reciprocal rank fusion for combining dense and sparse rankings."""


def reciprocal_rank_fusion(
    rankings: list[list[str]], k: int = 60
) -> list[tuple[str, float]]:
    """Fuse ranked id lists. Each list is ordered best first.

    An id at rank r (0 based) in a list contributes 1 / (k + r + 1).
    Scores are summed across lists, so an id ranked highly by both dense
    and sparse retrieval outscores an id ranked highly by only one.
    """
    fused: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking):
            fused[doc_id] = fused.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(fused.items(), key=lambda pair: pair[1], reverse=True)
