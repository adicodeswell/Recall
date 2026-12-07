"""Document ingestion request and response schemas."""

from pydantic import BaseModel, Field


class IngestedPage(BaseModel):
    """Normalized page or text section extracted from a document."""

    page_index: int
    page_number: int
    char_offset: int
    char_count: int
    text: str


class DocumentIngestResponse(BaseModel):
    """Response returned after validating and loading a document."""

    document_id: str
    source_name: str
    file_type: str
    subject_tag: str | None = None
    page_count: int
    chunk_count: int = 0
    indexed: bool = False
    already_existed: bool = False
    total_chars: int
    pages: list[IngestedPage]


class TextIngestRequest(BaseModel):
    """Payload for ingesting raw pasted study notes."""

    text: str = Field(min_length=1)
    title: str = Field(default="Pasted Notes", min_length=1, max_length=200)
    subject_tag: str | None = Field(default=None, max_length=100)
    chunk_size: int | None = Field(default=None, ge=200, le=4000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1000)


class ChunkMetadata(BaseModel):
    """A single indexed text chunk with traceable source metadata."""

    chunk_id: str
    document_id: str
    source_name: str
    page_index: int
    page_number: int
    char_offset: int
    char_count: int
    text: str


class DocumentSummary(BaseModel):
    """Summary metadata for an ingested and indexed document."""

    document_id: str
    source_name: str
    file_type: str
    subject_tag: str | None = None
    page_count: int
    chunk_count: int
    total_chars: int
    created_at: str | None = None


class EvidenceSearchRequest(BaseModel):
    """Query parameters for selecting relevant or diverse evidence chunks."""

    document_ids: list[str] = Field(min_length=1)
    topic: str | None = None
    top_k: int = Field(default=6, ge=1, le=20)


class EvidenceSearchResponse(BaseModel):
    """Selected evidence chunks returned by the retrieval pipeline."""

    topic: str | None = None
    count: int
    chunks: list[ChunkMetadata]
