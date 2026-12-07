"""Ingestion validation helpers for uploaded files, PDFs, and raw text."""

from pathlib import Path

from fastapi import status
from langchain_core.documents import Document

from app.core.config import Settings
from app.core.exceptions import RecallError

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx"}


def validate_file_upload(filename: str | None, size_bytes: int, settings: Settings) -> str:
    """Validate an uploaded file before loading its contents.

    Checks that a filename exists, the extension is supported (.pdf, .txt, .md,
    .docx), the file is non-empty, and its size is within max_file_size_mb.
    Returns the lowercase file extension.
    """
    if not filename:
        raise RecallError(
            code="MISSING_FILENAME",
            message="Uploaded file must have a filename.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise RecallError(
            code="UNSUPPORTED_FILE_TYPE",
            message=f"Unsupported file type '{ext}'. Allowed: .pdf, .txt, .md, .docx.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    if size_bytes == 0:
        raise RecallError(
            code="EMPTY_FILE",
            message="Uploaded file is empty.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise RecallError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds the {settings.max_file_size_mb} MB limit.",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )

    return ext


def validate_extracted_docs(
    docs: list[Document], is_pdf: bool, settings: Settings
) -> None:
    """Verify that extracted pages contain enough readable text to quiz on.

    Rejects empty documents, documents exceeding max_pages, and PDFs whose
    average characters per page fall below min_chars_per_pdf_page (scanned PDFs).
    """
    if not docs:
        code = "UNREADABLE_PDF" if is_pdf else "EMPTY_DOCUMENT"
        message = (
            "Could not extract any pages from PDF."
            if is_pdf
            else "Document contains no readable text."
        )
        raise RecallError(
            code=code,
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    if len(docs) > settings.max_pages:
        raise RecallError(
            code="TOO_MANY_PAGES",
            message=f"Document has {len(docs)} pages, exceeding the {settings.max_pages} page limit.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    total_chars = 0
    for doc in docs:
        total_chars += len(doc.page_content.strip())

    if total_chars < settings.min_text_chars:
        code = "UNREADABLE_PDF" if is_pdf else "INSUFFICIENT_TEXT"
        message = (
            "PDF appears to be empty or scanned/image-only. V1 requires text-readable notes."
            if is_pdf
            else "Document text is too short to generate diagnostic questions."
        )
        raise RecallError(
            code=code,
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    if is_pdf:
        avg_chars = total_chars / len(docs)
        if avg_chars < settings.min_chars_per_pdf_page:
            raise RecallError(
                code="UNREADABLE_PDF",
                message="PDF has too little selectable text per page and appears scanned/image-only.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )


def validate_raw_text(text: str, settings: Settings) -> str:
    """Trim pasted notes and ensure they meet the minimum character length."""
    cleaned = text.strip()
    if len(cleaned) < settings.min_text_chars:
        raise RecallError(
            code="INSUFFICIENT_TEXT",
            message=f"Text must be at least {settings.min_text_chars} characters.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return cleaned
