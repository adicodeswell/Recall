"""Text chunking and duplicate removal using LangChain text splitters."""

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.schemas.document import IngestedPage


def _normalize_text(text: str) -> str:
    """Collapse whitespace and lowercase text for duplicate detection."""
    return " ".join(text.lower().split())


def _deduplicate_chunks(chunks: list[Document]) -> list[Document]:
    """Remove empty, exact-duplicate, or substring-duplicate chunks in order.

    Prevents overlapping splits or repeated slide text from generating duplicate
    questions while preserving the first occurrence of each chunk.
    """
    kept: list[Document] = []
    seen_normalized: list[str] = []

    for chunk in chunks:
        normalized = _normalize_text(chunk.page_content)
        if not normalized:
            continue

        is_duplicate = False
        for existing in seen_normalized:
            if normalized == existing or normalized in existing:
                is_duplicate = True
                break

        if not is_duplicate:
            kept.append(chunk)
            seen_normalized.append(normalized)

    return kept


def chunk_pages(
    document_id: str,
    source_name: str,
    pages: list[IngestedPage],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[Document]:
    """Entry point for splitting normalized pages into indexed text chunks.

    Uses LangChain's RecursiveCharacterTextSplitter, clamps invalid overlap
    values, removes duplicate chunks, and assigns traceable chunk_id metadata.
    """
    if chunk_overlap >= chunk_size:
        chunk_overlap = max(0, chunk_size // 5)

    page_docs: list[Document] = []
    for page in pages:
        page_docs.append(
            Document(
                page_content=page.text,
                metadata={
                    "document_id": document_id,
                    "source_name": source_name,
                    "page_index": page.page_index,
                    "page_number": page.page_number,
                    "char_offset": page.char_offset,
                },
            )
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    raw_chunks = splitter.split_documents(page_docs)
    unique_chunks = _deduplicate_chunks(raw_chunks)

    for index, chunk in enumerate(unique_chunks):
        chunk.metadata["chunk_index"] = index
        chunk.metadata["chunk_id"] = f"{document_id}_c{index}"
        chunk.metadata["char_count"] = len(chunk.page_content)

    return unique_chunks
