"""LangChain-based document loaders and normalization helpers."""

from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from fastapi import status
from langchain_community.document_loaders import Docx2txtLoader, PyMuPDFLoader, PyPDFLoader
from langchain_core.documents import Document

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.schemas.document import DocumentIngestResponse, IngestedPage
from app.services.ingestion.validators import (
    validate_extracted_docs,
    validate_file_upload,
    validate_raw_text,
)


def _load_pdf_with_fallback(file_path: str) -> list[Document]:
    """Load pages from a PDF using PyPDFLoader, falling back to PyMuPDFLoader.

    Falls back when PyPDFLoader fails or extracts no readable text, and raises
    UNREADABLE_PDF if both loaders fail.
    """
    try:
        docs = PyPDFLoader(file_path).load()
        if any(doc.page_content.strip() for doc in docs):
            return docs
    except Exception:
        pass

    try:
        return PyMuPDFLoader(file_path).load()
    except Exception as exc:
        raise RecallError(
            code="UNREADABLE_PDF",
            message="Failed to read PDF file.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc


def _load_docs(content: bytes, ext: str) -> list[Document]:
    """Convert raw file bytes into LangChain Documents based on file extension.

    Decodes .txt and .md files directly in memory (raising INVALID_ENCODING on
    non-UTF-8 input) and writes .pdf or .docx files to a temporary file for loading.
    """
    if ext in {".txt", ".md"}:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise RecallError(
                code="INVALID_ENCODING",
                message="Text files must be UTF-8 encoded.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            ) from exc
        return [Document(page_content=text, metadata={"page": 0})]

    with NamedTemporaryFile(suffix=ext, delete=True) as tmp:
        tmp.write(content)
        tmp.flush()
        if ext == ".pdf":
            return _load_pdf_with_fallback(tmp.name)
        if ext == ".docx":
            return Docx2txtLoader(tmp.name).load()

    raise RecallError(
        code="UNSUPPORTED_FILE_TYPE",
        message=f"Unsupported file type '{ext}'.",
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    )


def _filter_page_range(
    docs: list[Document], start_page: int | None, end_page: int | None
) -> list[Document]:
    """Keep only pages within the 1-based inclusive [start_page, end_page] range.

    Returns all pages when no range is given, and raises INVALID_PAGE_RANGE if
    start_page is greater than end_page.
    """
    if start_page is not None and end_page is not None and start_page > end_page:
        raise RecallError(
            code="INVALID_PAGE_RANGE",
            message="start_page cannot be greater than end_page.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if start_page is None and end_page is None:
        return docs

    filtered: list[Document] = []
    for index, doc in enumerate(docs):
        page_number = int(doc.metadata.get("page", index)) + 1
        if start_page is not None and page_number < start_page:
            continue
        if end_page is not None and page_number > end_page:
            continue
        filtered.append(doc)
    return filtered


def _to_ingest_response(
    docs: list[Document],
    source_name: str,
    file_type: str,
    subject_tag: str | None,
) -> DocumentIngestResponse:
    """Normalize loaded LangChain Documents into a DocumentIngestResponse.

    Builds 1-based page numbers, character offsets, and total character counts
    so downstream chunking and citations stay consistent across file types.
    """
    pages: list[IngestedPage] = []
    char_offset = 0

    for index, doc in enumerate(docs):
        text = doc.page_content.strip()
        page_index = int(doc.metadata.get("page", index))
        char_count = len(text)
        pages.append(
            IngestedPage(
                page_index=page_index,
                page_number=page_index + 1,
                char_offset=char_offset,
                char_count=char_count,
                text=text,
            )
        )
        char_offset += char_count

    return DocumentIngestResponse(
        document_id=str(uuid4()),
        source_name=source_name,
        file_type=file_type,
        subject_tag=subject_tag,
        page_count=len(pages),
        total_chars=char_offset,
        pages=pages,
    )


def ingest_file_bytes(
    filename: str | None,
    content: bytes,
    settings: Settings,
    subject_tag: str | None = None,
    start_page: int | None = None,
    end_page: int | None = None,
) -> DocumentIngestResponse:
    """Entry point for ingesting uploaded files (.pdf, .txt, .md, .docx).

    Validates file type and size, extracts text pages, applies optional page-range
    filtering, rejects empty or scanned PDFs, and returns normalized pages.
    """
    ext = validate_file_upload(filename, len(content), settings)
    source_name = Path(filename or "uploaded").name

    raw_docs = _load_docs(content, ext)
    docs = _filter_page_range(raw_docs, start_page, end_page)
    validate_extracted_docs(docs, is_pdf=(ext == ".pdf"), settings=settings)

    return _to_ingest_response(docs, source_name, ext.lstrip("."), subject_tag)


def ingest_raw_text(
    text: str,
    title: str,
    settings: Settings,
    subject_tag: str | None = None,
) -> DocumentIngestResponse:
    """Entry point for ingesting raw pasted study notes without a file upload.

    Rejects text shorter than the configured minimum and wraps valid notes as a
    single-page DocumentIngestResponse so retrieval treats it like any uploaded file.
    """
    cleaned = validate_raw_text(text, settings)
    doc = Document(page_content=cleaned, metadata={"page": 0})
    return _to_ingest_response([doc], title, "text", subject_tag)
