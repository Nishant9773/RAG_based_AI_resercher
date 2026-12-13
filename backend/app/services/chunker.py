from dataclasses import dataclass


@dataclass(frozen=True)
class PageText:
    page_number: int
    text: str


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    content: str
    page_start: int
    page_end: int


def _estimate_tokens(word_count: int) -> int:
    # Approximate 1.3 tokens per whitespace-delimited word for academic text
    return int(word_count * 1.3)


def chunk_pages(
    pages: list[PageText],
    target_tokens: int = 800,
    overlap_tokens: int = 100,
) -> list[TextChunk]:
    """Split per-page text into overlapping chunks while preserving page_start and page_end."""
    if target_tokens <= 0:
        raise ValueError("target_tokens must be positive")
    if overlap_tokens < 0 or overlap_tokens >= target_tokens:
        raise ValueError("overlap_tokens must be in [0, target_tokens)")

    max_words = max(1, int(target_tokens / 1.3))
    overlap_words = int(overlap_tokens / 1.3)
    step_words = max(1, max_words - overlap_words)

    word_stream: list[tuple[str, int]] = []
    for page in pages:
        cleaned = page.text.strip()
        if not cleaned:
            continue
        for word in cleaned.split():
            word_stream.append((word, page.page_number))

    if not word_stream:
        return []

    chunks: list[TextChunk] = []
    start = 0
    chunk_idx = 0
    total_words = len(word_stream)

    while start < total_words:
        end = min(start + max_words, total_words)
        window = word_stream[start:end]
        content = " ".join(w for w, _ in window)
        page_start = window[0][1]
        page_end = window[-1][1]
        chunks.append(
            TextChunk(
                chunk_index=chunk_idx,
                content=content,
                page_start=page_start,
                page_end=page_end,
            )
        )
        if end >= total_words:
            break
        start += step_words
        chunk_idx += 1

    return chunks
