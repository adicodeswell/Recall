"""Evidence selection for targeted topics and untargeted breadth sampling."""

from fastapi import status
from langchain_core.documents import Document

from app.core.exceptions import RecallError
from app.services.retrieval.vector_store import DocumentIndexStore


def _sample_across_chunks(chunks: list[Document], count: int) -> list[Document]:
    """Pick evenly spaced chunks across the full document for broad revision.

    Used when the user does not specify a topic so questions cover different
    sections instead of clustering at the start of the notes.
    """
    if len(chunks) <= count:
        return chunks

    selected: list[Document] = []
    step = len(chunks) / count
    for index in range(count):
        target = int(index * step)
        selected.append(chunks[target])
    return selected


def select_evidence(
    store: DocumentIndexStore,
    document_ids: list[str],
    topic: str | None = None,
    top_k: int = 6,
    user_id: str | None = None,
) -> list[Document]:
    """Entry point for choosing evidence chunks for a practice session.

    Verifies all document_ids exist and belong to user_id (raising
    DOCUMENT_NOT_FOUND otherwise), then runs MMR similarity search or
    stratified sampling if topic is None.
    """
    for doc_id in document_ids:
        if store.get_document(doc_id, user_id=user_id) is None:
            raise RecallError(
                code="DOCUMENT_NOT_FOUND",
                message=f"Document '{doc_id}' was not found in the index.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    cleaned_topic = topic.strip() if topic else ""
    if cleaned_topic:
        return store.search_similar(
            query=cleaned_topic,
            document_ids=document_ids,
            k=top_k,
            use_mmr=True,
        )

    all_chunks = store.get_chunks(document_ids)
    return _sample_across_chunks(all_chunks, top_k)
