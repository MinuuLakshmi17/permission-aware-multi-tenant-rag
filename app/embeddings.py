"""Embeddings: deterministic hash embeddings by default, OpenAI when a key is set.

The hash embedding needs no network and no key. Each token is hashed to a
position in a fixed dimension vector, the vector is L2 normalised, and
cosine similarity between two such vectors measures token overlap weighted
by hashing. It is deterministic: the same text always yields the same
vector, which makes retrieval and cache matching reproducible in tests
and in the demo.
"""

import hashlib
import math
import re

import httpx

from . import config

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def hash_embed(text: str, dim: int | None = None) -> list[float]:
    dim = dim or config.embedding_dim()
    vec = [0.0] * dim
    for token in tokenize(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts with the active provider."""
    if config.embedding_provider() == "openai":
        return _openai_embed(texts)
    return [hash_embed(t) for t in texts]


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def _openai_embed(texts: list[str]) -> list[list[float]]:
    model = "text-embedding-3-small"
    resp = httpx.post(
        "https://api.openai.com/v1/embeddings",
        headers={
            "Authorization": f"Bearer {config.openai_api_key()}",
            "Content-Type": "application/json",
        },
        json={"model": model, "input": texts},
        timeout=30.0,
    )
    resp.raise_for_status()
    data = resp.json()["data"]
    data.sort(key=lambda item: item["index"])
    return [item["embedding"] for item in data]
