"""Configuration for permission-aware-multi-tenant-rag.

Every setting is read from the environment at call time so tests can
point the app at a throwaway data directory without a restart.
"""

import os
from pathlib import Path


def data_dir() -> Path:
    return Path(os.environ.get("RAG_DATA_DIR", "./data"))


def db_path() -> Path:
    return data_dir() / "rag.db"


def chunk_size() -> int:
    return int(os.environ.get("RAG_CHUNK_SIZE", "800"))


def chunk_overlap() -> int:
    return int(os.environ.get("RAG_CHUNK_OVERLAP", "100"))


def embedding_dim() -> int:
    return int(os.environ.get("RAG_EMBEDDING_DIM", "384"))


def rrf_k() -> int:
    return int(os.environ.get("RAG_RRF_K", "60"))


def default_top_k() -> int:
    return int(os.environ.get("RAG_TOP_K", "5"))


def openai_api_key() -> str:
    return os.environ.get("OPENAI_API_KEY", "")


def anthropic_api_key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "")


def chroma_url() -> str:
    return os.environ.get("CHROMA_URL", "").rstrip("/")


def llm_model() -> str:
    """Model for generation. Hosted when a key is set, else local."""
    override = os.environ.get("RAG_LLM_MODEL", "")
    if override:
        return override
    if openai_api_key():
        return "gpt-4o"
    if anthropic_api_key():
        return "claude-sonnet-4"
    return "local"


def embedding_provider() -> str:
    return "openai" if openai_api_key() else "hash"


def vector_backend() -> str:
    return "chroma" if chroma_url() else "memory"


def reranker_name() -> str:
    return os.environ.get("RAG_RERANKER", "local")


def reranker_provider() -> str:
    if reranker_name() == "cross-encoder":
        try:
            import sentence_transformers  # noqa: F401

            return "cross-encoder"
        except Exception:
            return "local"
    return "local"


def auth_mode() -> str:
    """Header auth: callers identify with X-User-Id and X-Tenant-Id."""
    return "header"
