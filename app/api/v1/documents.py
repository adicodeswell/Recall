"""Document ingestion, indexing, management, and evidence retrieval endpoints."""

import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from langchain_core.documents import Document
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel import delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import get_current_user
from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.db.database import get_db_engine
from app.db.models import ChunkRecord, DocumentRecord, User
from app.schemas.document import (
    ChunkMetadata,
    DocumentIngestResponse,
    DocumentSummary,
    EvidenceSearchRequest,
    EvidenceSearchResponse,
    TextIngestRequest,
)
from app.services.ingestion.loaders import ingest_file_bytes, ingest_raw_text
from app.services.retrieval.chunker import chunk_pages
from app.services.retrieval.embeddings import get_embeddings
from app.services.retrieval.selector import select_evidence
from app.services.retrieval.vector_store import DocumentIndexStore

router = APIRouter(prefix="/documents", tags=["documents"])


async def get_index_store(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    engine: AsyncEngine = Depends(get_db_engine),
) -> DocumentIndexStore:
    """Return the app-scoped DocumentIndexStore, hydrating from SQLite on first use."""
    store = getattr(request.app.state, "index_store", None)
    if store is None:
        embeddings = getattr(request.app.state, "embeddings", None)
        if embeddings is None:
            embeddings = get_embeddings(settings.embedding_model)
        store = DocumentIndexStore(embeddings=embeddings)

        async with AsyncSession(engine, expire_on_commit=False) as db:
            doc_rows = list((await db.exec(select(DocumentRecord))).all())
            chunk_rows = list((await db.exec(select(ChunkRecord))).all())

        chunks_by_doc: dict[str, list[Document]] = {}
        for c in chunk_rows:
            chunks_by_doc.setdefault(c.document_id, []).append(
                Document(
                    page_content=c.text,
                    metadata={
                        "chunk_id": c.id,
                        "document_id": c.document_id,
                        "source_name": c.source_name,
                        "page_index": c.page_index,
                        "page_number": c.page_number,
                        "char_offset": c.char_offset,
                        "char_count": c.char_count,
                    },
                )
            )

        for d in doc_rows:
            summary = DocumentSummary(
                document_id=d.id,
                source_name=d.source_name,
                file_type=d.file_type,
                subject_tag=d.subject_tag,
                page_count=d.page_count,
                chunk_count=d.chunk_count,
                total_chars=d.total_chars,
                created_at=d.created_at.isoformat(),
            )
            store.index_document(summary, chunks_by_doc.get(d.id, []), user_id=d.user_id)

        request.app.state.index_store = store
    return store


def _compute_content_hash(
    raw_bytes: bytes,
    start_page: int | None,
    end_page: int | None,
    chunk_size: int,
    chunk_overlap: int,
) -> str:
    """Create a deterministic hash of file content and chunking/page scope."""
    hasher = hashlib.sha256()
    hasher.update(raw_bytes)
    scope = f"|{start_page}|{end_page}|{chunk_size}|{chunk_overlap}"
    hasher.update(scope.encode("utf-8"))
    return hasher.hexdigest()


async def _find_existing_document(
    engine: AsyncEngine,
    user_id: str,
    content_hash: str,
    store: DocumentIndexStore,
) -> DocumentIngestResponse | None:
    """Return an existing DocumentIngestResponse if the user already indexed this exact content."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        stmt = select(DocumentRecord).where(
            DocumentRecord.user_id == user_id,
            DocumentRecord.content_hash == content_hash,
        )
        existing = (await db.exec(stmt)).first()

    if existing is None or store.get_document(existing.id, user_id=user_id) is None:
        return None

    return DocumentIngestResponse(
        document_id=existing.id,
        source_name=existing.source_name,
        file_type=existing.file_type,
        subject_tag=existing.subject_tag,
        page_count=existing.page_count,
        chunk_count=existing.chunk_count,
        indexed=True,
        already_existed=True,
        total_chars=existing.total_chars,
        pages=[],
    )


async def _index_and_persist(
    result: DocumentIngestResponse,
    user_id: str,
    content_hash: str,
    store: DocumentIndexStore,
    engine: AsyncEngine,
    chunk_size: int,
    chunk_overlap: int,
) -> DocumentIngestResponse:
    """Chunk, vector-index, and persist a document and its chunks to SQLite."""
    chunks = chunk_pages(
        document_id=result.document_id,
        source_name=result.source_name,
        pages=result.pages,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    created_at = datetime.now(timezone.utc)
    summary = DocumentSummary(
        document_id=result.document_id,
        source_name=result.source_name,
        file_type=result.file_type,
        subject_tag=result.subject_tag,
        page_count=result.page_count,
        chunk_count=len(chunks),
        total_chars=result.total_chars,
        created_at=created_at.isoformat(),
    )
    store.index_document(summary=summary, chunks=chunks, user_id=user_id)

    async with AsyncSession(engine, expire_on_commit=False) as db:
        db.add(
            DocumentRecord(
                id=result.document_id,
                user_id=user_id,
                source_name=result.source_name,
                file_type=result.file_type,
                subject_tag=result.subject_tag,
                content_hash=content_hash,
                page_count=result.page_count,
                chunk_count=len(chunks),
                total_chars=result.total_chars,
                created_at=created_at,
            )
        )
        for chunk in chunks:
            db.add(
                ChunkRecord(
                    id=chunk.metadata["chunk_id"],
                    document_id=result.document_id,
                    user_id=user_id,
                    source_name=chunk.metadata["source_name"],
                    page_index=chunk.metadata["page_index"],
                    page_number=chunk.metadata["page_number"],
                    char_offset=chunk.metadata["char_offset"],
                    char_count=chunk.metadata["char_count"],
                    text=chunk.page_content,
                )
            )
        await db.commit()

    result.chunk_count = len(chunks)
    result.indexed = True
    return result


@router.post(
    "/ingest",
    response_model=DocumentIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest and index a PDF, TXT, MD, or DOCX file",
)
async def ingest_document(
    file: UploadFile = File(...),
    subject_tag: str | None = Form(default=None),
    start_page: int | None = Form(default=None, ge=1),
    end_page: int | None = Form(default=None, ge=1),
    chunk_size: int | None = Form(default=None, ge=200, le=4000),
    chunk_overlap: int | None = Form(default=None, ge=0, le=1000),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
    store: DocumentIndexStore = Depends(get_index_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> DocumentIngestResponse:
    """Validate, extract, chunk, and index an uploaded study document for the user."""
    content = await file.read()
    resolved_chunk_size = chunk_size or settings.default_chunk_size
    resolved_overlap = (
        chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap
    )
    content_hash = _compute_content_hash(
        content, start_page, end_page, resolved_chunk_size, resolved_overlap
    )
    existing = await _find_existing_document(engine, user.id, content_hash, store)
    if existing is not None:
        return existing

    result = ingest_file_bytes(
        filename=file.filename,
        content=content,
        settings=settings,
        subject_tag=subject_tag,
        start_page=start_page,
        end_page=end_page,
    )
    return await _index_and_persist(
        result=result,
        user_id=user.id,
        content_hash=content_hash,
        store=store,
        engine=engine,
        chunk_size=resolved_chunk_size,
        chunk_overlap=resolved_overlap,
    )


@router.post(
    "/ingest-text",
    response_model=DocumentIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest and index raw pasted study notes",
)
async def ingest_text(
    payload: TextIngestRequest,
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
    store: DocumentIndexStore = Depends(get_index_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> DocumentIngestResponse:
    """Validate, chunk, and index raw pasted text notes for the user."""
    resolved_chunk_size = payload.chunk_size or settings.default_chunk_size
    resolved_overlap = (
        payload.chunk_overlap
        if payload.chunk_overlap is not None
        else settings.default_chunk_overlap
    )
    content_hash = _compute_content_hash(
        payload.text.strip().encode("utf-8"),
        None,
        None,
        resolved_chunk_size,
        resolved_overlap,
    )
    existing = await _find_existing_document(engine, user.id, content_hash, store)
    if existing is not None:
        return existing

    result = ingest_raw_text(
        text=payload.text,
        title=payload.title,
        settings=settings,
        subject_tag=payload.subject_tag,
    )
    return await _index_and_persist(
        result=result,
        user_id=user.id,
        content_hash=content_hash,
        store=store,
        engine=engine,
        chunk_size=resolved_chunk_size,
        chunk_overlap=resolved_overlap,
    )


def _created_at_sort_key(doc: DocumentSummary) -> str:
    """Sort key for ordering documents newest-first by creation timestamp."""
    return doc.created_at or ""


@router.get(
    "",
    response_model=list[DocumentSummary],
    summary="List indexed documents for the current user",
)
async def list_documents(
    user: User = Depends(get_current_user),
    store: DocumentIndexStore = Depends(get_index_store),
) -> list[DocumentSummary]:
    """Return summaries of all documents owned by the authenticated user, newest first."""
    docs = store.list_documents(user_id=user.id)
    docs.sort(key=_created_at_sort_key, reverse=True)
    return docs


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an indexed document",
)
async def delete_document(
    document_id: str,
    user: User = Depends(get_current_user),
    store: DocumentIndexStore = Depends(get_index_store),
    engine: AsyncEngine = Depends(get_db_engine),
) -> None:
    """Remove a user's document and its chunks from both vector index and SQLite."""
    deleted = store.delete_document(document_id, user_id=user.id)
    if not deleted:
        raise RecallError(
            code="DOCUMENT_NOT_FOUND",
            message=f"Document '{document_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    async with AsyncSession(engine, expire_on_commit=False) as db:
        await db.exec(delete(ChunkRecord).where(ChunkRecord.document_id == document_id))
        await db.exec(delete(DocumentRecord).where(DocumentRecord.id == document_id))
        await db.commit()


@router.post(
    "/search",
    response_model=EvidenceSearchResponse,
    summary="Select relevant or diverse evidence chunks",
)
async def search_evidence(
    payload: EvidenceSearchRequest,
    user: User = Depends(get_current_user),
    store: DocumentIndexStore = Depends(get_index_store),
) -> EvidenceSearchResponse:
    """Retrieve top-k topic chunks or stratified breadth samples for user documents."""
    docs = select_evidence(
        store=store,
        document_ids=payload.document_ids,
        topic=payload.topic,
        top_k=payload.top_k,
        user_id=user.id,
    )

    chunks: list[ChunkMetadata] = []
    for doc in docs:
        chunks.append(
            ChunkMetadata(
                chunk_id=doc.metadata["chunk_id"],
                document_id=doc.metadata["document_id"],
                source_name=doc.metadata["source_name"],
                page_index=doc.metadata["page_index"],
                page_number=doc.metadata["page_number"],
                char_offset=doc.metadata["char_offset"],
                char_count=doc.metadata["char_count"],
                text=doc.page_content,
            )
        )

    return EvidenceSearchResponse(
        topic=payload.topic,
        count=len(chunks),
        chunks=chunks,
    )
