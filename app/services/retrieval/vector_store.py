"""Vector store wrapper built on LangChain InMemoryVectorStore."""

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from app.schemas.document import DocumentSummary


class DocumentIndexStore:
    """Manages indexed documents, chunks, and semantic vector search."""

    def __init__(self, embeddings: Embeddings) -> None:
        """Initialize an in-memory vector store and document lookup maps."""
        self._embeddings = embeddings
        self._vector_store = InMemoryVectorStore(embedding=embeddings)
        self._documents: dict[str, DocumentSummary] = {}
        self._chunks_by_doc: dict[str, list[Document]] = {}
        self._doc_owners: dict[str, str] = {}

    def index_document(
        self,
        summary: DocumentSummary,
        chunks: list[Document],
        user_id: str | None = None,
    ) -> None:
        """Store document metadata and add its chunks to the vector index."""
        doc_id = summary.document_id
        if doc_id in self._documents:
            self.delete_document(doc_id)

        self._documents[doc_id] = summary
        self._chunks_by_doc[doc_id] = chunks
        if user_id is not None:
            self._doc_owners[doc_id] = user_id

        if chunks:
            ids: list[str] = []
            for chunk in chunks:
                ids.append(chunk.metadata["chunk_id"])
            self._vector_store.add_documents(documents=chunks, ids=ids)

    def list_documents(self, user_id: str | None = None) -> list[DocumentSummary]:
        """Return summaries of indexed documents, optionally filtered by user_id."""
        if user_id is None:
            return list(self._documents.values())
        return [
            doc
            for doc_id, doc in self._documents.items()
            if self._doc_owners.get(doc_id) == user_id
        ]

    def get_document(
        self, document_id: str, user_id: str | None = None
    ) -> DocumentSummary | None:
        """Return summary metadata for one document if found and owned by user_id."""
        doc = self._documents.get(document_id)
        if doc is None:
            return None
        if user_id is not None and self._doc_owners.get(document_id) != user_id:
            return None
        return doc

    def get_chunks(self, document_ids: list[str]) -> list[Document]:
        """Return all stored chunks belonging to the requested document IDs."""
        collected: list[Document] = []
        for doc_id in document_ids:
            chunks = self._chunks_by_doc.get(doc_id, [])
            collected.extend(chunks)
        return collected

    def delete_document(self, document_id: str, user_id: str | None = None) -> bool:
        """Remove a document and its chunks if it exists and is owned by user_id."""
        if document_id not in self._documents:
            return False
        if user_id is not None and self._doc_owners.get(document_id) != user_id:
            return False

        chunks = self._chunks_by_doc.pop(document_id, [])
        chunk_ids: list[str] = []
        for chunk in chunks:
            chunk_id = chunk.metadata.get("chunk_id")
            if chunk_id:
                chunk_ids.append(chunk_id)

        if chunk_ids:
            self._vector_store.delete(ids=chunk_ids)

        del self._documents[document_id]
        self._doc_owners.pop(document_id, None)
        return True

    def search_similar(
        self,
        query: str,
        document_ids: list[str],
        k: int = 6,
        use_mmr: bool = True,
    ) -> list[Document]:
        """Retrieve top-k chunks for a topic query restricted to document_ids."""
        allowed_ids = set(document_ids)

        def filter_by_doc(doc: Document) -> bool:
            """Keep only chunks belonging to the requested document IDs."""
            return doc.metadata.get("document_id") in allowed_ids

        if use_mmr:
            fetch_k = max(k * 3, 12)
            return self._vector_store.max_marginal_relevance_search(
                query=query,
                k=k,
                fetch_k=fetch_k,
                filter=filter_by_doc,
            )

        return self._vector_store.similarity_search(
            query=query,
            k=k,
            filter=filter_by_doc,
        )

    def search_with_scores(
        self,
        query: str,
        document_ids: list[str],
        k: int = 24,
    ) -> list[tuple[Document, float]]:
        """Retrieve top-k chunks with similarity scores restricted to document_ids."""
        allowed_ids = set(document_ids)

        def filter_by_doc(doc: Document) -> bool:
            """Keep only chunks belonging to the requested document IDs."""
            return doc.metadata.get("document_id") in allowed_ids

        return self._vector_store.similarity_search_with_score(
            query=query,
            k=k,
            filter=filter_by_doc,
        )
