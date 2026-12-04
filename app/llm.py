"""Answer generation: deterministic local model by default.

The local model builds an answer from the retrieved chunks themselves:
it picks the sentences that share the most terms with the question and
quotes them with their chunk ids as citations. It needs no key and no
network. When a model name is a hosted OpenAI model the answer comes
from ChatOpenAI over plain HTTPS, and when it is a hosted Anthropic
model it comes from ChatAnthropic. Both remote paths receive the same
retrieved context and the same instruction to cite chunk ids.
"""

import re

import httpx

from . import config
from .embeddings import tokenize

_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]?")


def generate_answer(question: str, chunks: list[dict], model: str | None = None) -> str:
    """Generate an answer with the given model name.

    model is one of "local", "gpt-4o-mini", "gpt-4o", "claude-sonnet-4".
    When None, the model follows the configured provider: hosted when a
    key is set, local otherwise.
    """
    if model is None:
        # No model named: hosted mode uses the hosted model, local only
        # mode uses the local model.
        model = config.llm_model()
    if model == "local":
        return _local_answer(question, chunks)
    if model.startswith("gpt-"):
        return _openai_answer(question, chunks, model)
    if model.startswith("claude-"):
        return _anthropic_answer(question, chunks, model)
    return _local_answer(question, chunks)


def _context(chunks: list[dict]) -> str:
    parts = []
    for chunk in chunks:
        parts.append(f"[{chunk['id']}] {chunk['text']}")
    return "\n\n".join(parts)


def _local_answer(question: str, chunks: list[dict]) -> str:
    if not chunks:
        return "No relevant passages were found in the corpus for this question."
    query_terms = set(tokenize(question))
    scored_sentences: list[tuple[int, str, str]] = []
    for chunk in chunks:
        for sentence in _SENTENCE_RE.findall(chunk["text"]):
            sentence = sentence.strip()
            if not sentence:
                continue
            overlap = len(query_terms & set(tokenize(sentence)))
            scored_sentences.append((overlap, sentence, chunk["id"]))
    scored_sentences.sort(key=lambda item: item[0], reverse=True)
    picked = scored_sentences[:3]
    if not picked or picked[0][0] == 0:
        # No sentence shares a term with the question: quote the top chunk.
        top = chunks[0]
        first = _SENTENCE_RE.findall(top["text"])
        sentence = first[0].strip() if first else top["text"][:200]
        return (
            "Based on the retrieved passages, the most relevant passage says: "
            f"{sentence} [{top['id']}]"
        )
    lines = ["Based on the retrieved passages:"]
    for _, sentence, chunk_id in picked:
        lines.append(f"{sentence} [{chunk_id}]")
    return " ".join(lines)


def _openai_answer(question: str, chunks: list[dict], model: str) -> str:
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Answer the question using only the passages provided. "
                    "Cite every claim with the chunk id in square brackets, "
                    "for example [abc-0]. If the passages do not contain the "
                    "answer, say so."
                ),
            },
            {
                "role": "user",
                "content": f"Question: {question}\n\nPassages:\n{_context(chunks)}",
            },
        ],
        "temperature": 0.2,
    }
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {config.openai_api_key()}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def _anthropic_answer(question: str, chunks: list[dict], model: str) -> str:
    model_id = {
        "claude-sonnet-4": "claude-sonnet-4-20250514",
    }.get(model, model)
    payload = {
        "model": model_id,
        "max_tokens": 1024,
        "system": (
            "Answer the question using only the passages provided. "
            "Cite every claim with the chunk id in square brackets, "
            "for example [abc-0]. If the passages do not contain the "
            "answer, say so."
        ),
        "messages": [
            {
                "role": "user",
                "content": f"Question: {question}\n\nPassages:\n{_context(chunks)}",
            }
        ],
    }
    resp = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": config.anthropic_api_key(),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=60.0,
    )
    resp.raise_for_status()
    blocks = resp.json()["content"]
    return "".join(b.get("text", "") for b in blocks).strip()
