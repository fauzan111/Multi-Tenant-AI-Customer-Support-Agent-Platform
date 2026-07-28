"""Text chunking for ingestion. Paragraph-aware with a token-ish size budget
and overlap so retrieval keeps context across chunk boundaries."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Chunk:
    index: int
    text: str


def chunk_text(text: str, *, max_chars: int = 800, overlap_chars: int = 120) -> list[Chunk]:
    """Split into overlapping chunks, preferring paragraph boundaries.

    Deterministic and dependency-free so ingestion is testable without a
    tokenizer download. ``max_chars`` approximates a target chunk size.
    """
    normalized = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not normalized:
        return []

    paragraphs = [p.strip() for p in normalized.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buffer = ""

    for para in paragraphs:
        if len(para) > max_chars:
            # Long paragraph: hard-split with overlap.
            if buffer:
                chunks.append(buffer)
                buffer = ""
            chunks.extend(_split_with_overlap(para, max_chars, overlap_chars))
            continue
        if len(buffer) + len(para) + 2 <= max_chars:
            buffer = f"{buffer}\n\n{para}" if buffer else para
        else:
            chunks.append(buffer)
            buffer = para
    if buffer:
        chunks.append(buffer)

    return [Chunk(index=i, text=c) for i, c in enumerate(chunks)]


def _split_with_overlap(text: str, max_chars: int, overlap: int) -> list[str]:
    out: list[str] = []
    start = 0
    step = max(1, max_chars - overlap)
    while start < len(text):
        out.append(text[start : start + max_chars])
        start += step
    return out
