from app.services.chunker import PageText, chunk_pages


def test_chunk_pages_single_and_multi_page() -> None:
    # 600 words per page -> ~780 tokens per page; 2 pages = ~1560 tokens
    p1_words = " ".join(f"p1w{i}" for i in range(600))
    p2_words = " ".join(f"p2w{i}" for i in range(600))
    pages = [
        PageText(page_number=1, text=p1_words),
        PageText(page_number=2, text=p2_words),
    ]

    chunks = chunk_pages(pages, target_tokens=800, overlap_tokens=100)

    assert len(chunks) >= 2
    assert chunks[0].chunk_index == 0
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 2
    assert chunks[-1].page_end == 2
    # Verify overlap: last words of chunk 0 appear at start of chunk 1
    c0_words = chunks[0].content.split()
    c1_words = chunks[1].content.split()
    assert c0_words[-10:] == c1_words[:10] or any(w in c1_words[:100] for w in c0_words[-50:])


def test_chunk_pages_empty_returns_empty() -> None:
    pages = [
        PageText(page_number=1, text="   "),
        PageText(page_number=2, text="\n\t"),
    ]
    assert chunk_pages(pages) == []


def test_chunk_pages_preserves_page_numbers_on_small_doc() -> None:
    pages = [
        PageText(page_number=1, text="Abstract: transformers are useful."),
        PageText(page_number=3, text="Conclusion: we achieved state of the art."),
    ]
    chunks = chunk_pages(pages, target_tokens=800, overlap_tokens=100)
    assert len(chunks) == 1
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 3
