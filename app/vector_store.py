"""Vector store: in memory by default, ChromaDB when CHROMA_URL is set.

The in memory store keeps chunk id to embedding mappings in a dict and
ranks by cosine similarity. The ChromaDB store talks to a Chroma server
over its HTTP API, creating one collection for the corpus. Both stores
expose the same upsert and search interface, so retrieval code does not
care which backend is active.
"""

import httpx

from . import config
from .embeddings import cosine


class MemoryVectorStore:
    def __init__(self):
        self._vectors: dict[str, list[float]] = {}

    def upsert(self, chunk_id: str, embedding: list[float]) -> None:
        self._vectors[chunk_id] = embedding

    def delete(self, chunk_id: str) -> None:
        self._vectors.pop(chunk_id, None)

    def search(self, query_embedding: list[float], top_k: int) -> list[tuple[str, float]]:
        scored = [
            (cid, cosine(query_embedding, vec)) for cid, vec in self._vectors.items()
        ]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


class ChromaVectorStore:
    """ChromaDB server accessed through its v2 HTTP API."""

    def __init__(self, base_url: str, collection: str = "rag_chunks"):
        self.base_url = base_url.rstrip("/")
        self.collection = collection
        self._collection_id: str | None = None

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=30.0)

    def _ensure_collection(self) -> str:
        if self._collection_id:
            return self._collection_id
        with self._client() as client:
            resp = client.get(f"/api/v2/tenants/default_tenant/databases/default_database/collections/{self.collection}")
            if resp.status_code == 200:
                self._collection_id = resp.json()["id"]
                return self._collection_id
            resp = client.post(
                "/api/v2/tenants/default_tenant/databases/default_database/collections",
                json={"name": self.collection},
            )
            resp.raise_for_status()
            self._collection_id = resp.json()["id"]
            return self._collection_id

    def upsert(self, chunk_id: str, embedding: list[float]) -> None:
        cid = self._ensure_collection()
        with self._client() as client:
            resp = client.post(
                f"/api/v2/tenants/default_tenant/databases/default_database/collections/{cid}/add",
                json={"ids": [chunk_id], "embeddings": [embedding]},
            )
            resp.raise_for_status()

    def delete(self, chunk_id: str) -> None:
        cid = self._ensure_collection()
        with self._client() as client:
            client.post(
                f"/api/v2/tenants/default_tenant/databases/default_database/collections/{cid}/delete",
                json={"ids": [chunk_id]},
            )

    def search(self, query_embedding: list[float], top_k: int) -> list[tuple[str, float]]:
        cid = self._ensure_collection()
        with self._client() as client:
            resp = client.post(
                f"/api/v2/tenants/default_tenant/databases/default_database/collections/{cid}/query",
                json={"query_embeddings": [query_embedding], "n_results": top_k},
            )
            resp.raise_for_status()
            data = resp.json()
        ids = data["ids"][0]
        distances = data["distances"][0]
        # Chroma returns squared L2 distance for normalised vectors;
        # cosine similarity is 1 minus half the squared distance.
        return [(cid_, 1.0 - d / 2.0) for cid_, d in zip(ids, distances)]


def get_vector_store():
    if config.vector_backend() == "chroma":
        return ChromaVectorStore(config.chroma_url())
    return MemoryVectorStore()
