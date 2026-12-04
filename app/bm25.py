"""BM25 sparse retrieval implemented in this project, no external service.

Standard BM25 with k1 1.5 and b 0.75. The index is rebuilt from the chunk
store on each search so it always reflects the current corpus, which is
the right trade off for a corpus of this size.
"""

import math

from .embeddings import tokenize


class BM25Index:
    def __init__(self, docs: list[dict], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.docs = docs
        self.doc_tokens = [tokenize(d["text"]) for d in docs]
        self.doc_len = [len(t) for t in self.doc_tokens]
        self.avg_len = sum(self.doc_len) / len(self.doc_len) if self.doc_len else 0.0
        self.doc_freq: dict[str, int] = {}
        for tokens in self.doc_tokens:
            for term in set(tokens):
                self.doc_freq[term] = self.doc_freq.get(term, 0) + 1
        self.n_docs = len(docs)

    def _idf(self, term: str) -> float:
        df = self.doc_freq.get(term, 0)
        return math.log(1 + (self.n_docs - df + 0.5) / (df + 0.5))

    def score(self, query: str) -> list[tuple[str, float]]:
        """Return (chunk_id, score) pairs sorted by descending score."""
        if not self.docs or self.avg_len == 0:
            return []
        query_terms = tokenize(query)
        scores: list[tuple[str, float]] = []
        for doc, tokens, length in zip(self.docs, self.doc_tokens, self.doc_len):
            tf: dict[str, int] = {}
            for term in tokens:
                tf[term] = tf.get(term, 0) + 1
            total = 0.0
            for term in query_terms:
                if term not in tf:
                    continue
                idf = self._idf(term)
                freq = tf[term]
                denom = freq + self.k1 * (1 - self.b + self.b * length / self.avg_len)
                total += idf * freq * (self.k1 + 1) / denom
            scores.append((doc["id"], total))
        scores.sort(key=lambda pair: pair[1], reverse=True)
        return scores
