from app.rag.chunking import chunk_text


def test_empty_text_yields_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


def test_short_text_is_single_chunk():
    chunks = chunk_text("Hello world. This is a short FAQ answer.")
    assert len(chunks) == 1
    assert chunks[0].index == 0


def test_long_text_splits_with_overlap():
    para = "word " * 400  # ~2000 chars, exceeds max_chars
    chunks = chunk_text(para, max_chars=800, overlap_chars=120)
    assert len(chunks) >= 2
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_paragraphs_packed_under_budget():
    text = "\n\n".join(["Para one.", "Para two.", "Para three."])
    chunks = chunk_text(text, max_chars=800)
    assert len(chunks) == 1  # all three small paragraphs fit in one chunk
