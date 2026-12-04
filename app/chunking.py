"""Word boundary chunking with a configurable size and overlap."""

import re


def chunk_text(text: str, chunk_size: int = 800, chunk_overlap: int = 100) -> list[str]:
    """Split text into chunks of at most chunk_size characters.

    Splitting happens on word boundaries so words are never cut in half.
    Consecutive chunks share chunk_overlap characters of context, which
    keeps a sentence that straddles a boundary retrievable from either side.
    """
    if not text or not text.strip():
        return []
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be between 0 and chunk_size")

    words = re.findall(r"\S+\s*", text)
    chunks: list[str] = []
    current = ""
    for word in words:
        if current and len(current) + len(word) > chunk_size:
            chunks.append(current.strip())
            overlap = current[-chunk_overlap:] if chunk_overlap else ""
            # Keep the overlap aligned to a word boundary where possible.
            if overlap and not overlap.startswith(" "):
                cut = overlap.find(" ")
                overlap = overlap[cut + 1:] if cut != -1 else ""
            current = overlap + word
        else:
            current += word
    if current.strip():
        chunks.append(current.strip())
    return chunks
