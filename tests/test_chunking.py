"""Chunking and embedding unit tests."""

import pytest

from app.chunking import chunk_text
from app.embeddings import cosine, hash_embed


def test_short_text_is_one_chunk():
    chunks = chunk_text("Hello world, this is a short text.")
    assert chunks == ["Hello world, this is a short text."]


def test_empty_text_has_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunks_respect_size_and_overlap():
    text = " ".join(f"word{i}" for i in range(100))
    chunks = chunk_text(text, chunk_size=60, chunk_overlap=10)
    assert len(chunks) > 1
    assert all(len(c) <= 60 for c in chunks)
    # Overlap: the last whole word of one chunk appears in the next chunk.
    assert chunks[0].split()[-1] in chunks[1].split()


def test_invalid_chunk_size_raises():
    with pytest.raises(ValueError):
        chunk_text("some text", chunk_size=0)
    with pytest.raises(ValueError):
        chunk_text("some text", chunk_size=50, chunk_overlap=50)


def test_hash_embedding_is_deterministic():
    a = hash_embed("vector databases store embeddings")
    b = hash_embed("vector databases store embeddings")
    assert a == b
    assert cosine(a, b) == pytest.approx(1.0)


def test_identical_texts_have_similarity_one():
    assert cosine(hash_embed("cats sit on mats"), hash_embed("cats sit on mats")) == pytest.approx(1.0)


def test_unrelated_texts_have_low_similarity():
    sim = cosine(hash_embed("vector database embeddings"), hash_embed("bake sourdough bread at home"))
    assert sim < 0.4


def test_paraphrase_has_high_similarity():
    sim = cosine(
        hash_embed("What does a vector database do?"),
        hash_embed("What does a vector database do for you?"),
    )
    assert sim >= 0.85
