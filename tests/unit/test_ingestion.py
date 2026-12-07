"""Unit tests for Phase 1 ingestion loaders and validators."""

import fitz
import pytest

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.services.ingestion.loaders import ingest_file_bytes, ingest_raw_text


def _make_pdf_bytes(pages: list[str]) -> bytes:
    """Create an in-memory PDF with the given page texts."""
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_ingest_valid_txt_and_md() -> None:
    settings = Settings()
    sample = "A mutex enforces mutual exclusion and has thread ownership semantics."

    txt_result = ingest_file_bytes("os_notes.txt", sample.encode("utf-8"), settings)
    md_result = ingest_file_bytes("os_notes.md", sample.encode("utf-8"), settings)

    assert txt_result.file_type == "txt"
    assert txt_result.page_count == 1
    assert txt_result.pages[0].page_index == 0
    assert txt_result.pages[0].page_number == 1
    assert txt_result.pages[0].char_offset == 0
    assert md_result.file_type == "md"


def test_ingest_valid_pdf_and_page_range() -> None:
    settings = Settings(min_chars_per_pdf_page=20)
    pdf_bytes = _make_pdf_bytes(
        [
            "Page 1: Process synchronization uses mutexes and semaphores for coordination.",
            "Page 2: A counting semaphore tracks available resource permits without ownership.",
        ]
    )

    full = ingest_file_bytes("sync.pdf", pdf_bytes, settings)
    assert full.file_type == "pdf"
    assert full.page_count == 2
    assert full.pages[0].page_number == 1
    assert full.pages[1].page_number == 2
    assert full.pages[1].char_offset == full.pages[0].char_count

    scoped = ingest_file_bytes("sync.pdf", pdf_bytes, settings, start_page=2, end_page=2)
    assert scoped.page_count == 1
    assert scoped.pages[0].page_number == 2


def test_rejects_empty_oversized_and_unsupported_files() -> None:
    settings = Settings(max_file_size_mb=1)

    with pytest.raises(RecallError) as empty_err:
        ingest_file_bytes("empty.txt", b"", settings)
    assert empty_err.value.code == "EMPTY_FILE"

    with pytest.raises(RecallError) as big_err:
        ingest_file_bytes("big.txt", b"a" * (2 * 1024 * 1024), settings)
    assert big_err.value.code == "FILE_TOO_LARGE"

    with pytest.raises(RecallError) as ext_err:
        ingest_file_bytes("image.png", b"fake-png-bytes", settings)
    assert ext_err.value.code == "UNSUPPORTED_FILE_TYPE"


def test_rejects_scanned_pdf_and_page_limit() -> None:
    settings = Settings(min_chars_per_pdf_page=50, max_pages=2)
    scanned_pdf = _make_pdf_bytes(["", ""])

    with pytest.raises(RecallError) as scanned_err:
        ingest_file_bytes("scanned.pdf", scanned_pdf, settings)
    assert scanned_err.value.code == "UNREADABLE_PDF"
    assert scanned_err.value.status_code == 422

    too_long_pdf = _make_pdf_bytes(
        [
            "Page 1 has enough readable text for testing page count limits cleanly.",
            "Page 2 has enough readable text for testing page count limits cleanly.",
            "Page 3 exceeds the max_pages=2 limit configured in settings.",
        ]
    )
    with pytest.raises(RecallError) as pages_err:
        ingest_file_bytes("long.pdf", too_long_pdf, settings)
    assert pages_err.value.code == "TOO_MANY_PAGES"


def test_ingest_raw_text_validation() -> None:
    settings = Settings(min_text_chars=20)
    result = ingest_raw_text(
        text="Database indexes speed up reads but add maintenance overhead on writes.",
        title="DBMS Indexing",
        settings=settings,
        subject_tag="DBMS",
    )
    assert result.source_name == "DBMS Indexing"
    assert result.subject_tag == "DBMS"
    assert result.file_type == "text"

    with pytest.raises(RecallError) as short_err:
        ingest_raw_text(text="Too short", title="Short", settings=settings)
    assert short_err.value.code == "INSUFFICIENT_TEXT"
