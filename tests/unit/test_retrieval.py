"""Unit tests for Phase 2 chunking, vector store, and evidence selection."""

from langchain_core.embeddings import Embeddings

from app.schemas.document import DocumentSummary, IngestedPage
from app.services.retrieval.chunker import chunk_pages
from app.services.retrieval.selector import select_evidence
from app.services.retrieval.vector_store import DocumentIndexStore


class KeywordEmbeddings(Embeddings):
    """Simple deterministic embeddings for offline retrieval hit@k tests."""

    _vocab = [
        "mutex",
        "semaphore",
        "deadlock",
        "index",
        "btree",
        "transaction",
        "tcp",
        "handshake",
        "congestion",
    ]

    def _embed(self, text: str) -> list[float]:
        lowered = text.lower()
        vector: list[float] = []
        for term in self._vocab:
            vector.append(float(lowered.count(term)))
        if sum(vector) == 0.0:
            vector[0] = 0.01
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vectors.append(self._embed(text))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def test_chunk_pages_preserves_metadata_and_deduplicates() -> None:
    pages = [
        IngestedPage(
            page_index=0,
            page_number=1,
            char_offset=0,
            char_count=120,
            text="Mutexes enforce mutual exclusion and have thread ownership semantics.",
        ),
        IngestedPage(
            page_index=1,
            page_number=2,
            char_offset=120,
            char_count=120,
            text="Mutexes enforce mutual exclusion and have thread ownership semantics.",
        ),
    ]

    chunks = chunk_pages(
        document_id="doc-1",
        source_name="os.pdf",
        pages=pages,
        chunk_size=500,
        chunk_overlap=50,
    )

    assert len(chunks) == 1
    assert chunks[0].metadata["chunk_id"] == "doc-1_c0"
    assert chunks[0].metadata["source_name"] == "os.pdf"
    assert chunks[0].metadata["page_number"] == 1


def test_retrieval_hit_at_k_across_cs_subjects() -> None:
    store = DocumentIndexStore(embeddings=KeywordEmbeddings())

    subjects = [
        (
            "os-doc",
            "os_notes.txt",
            [
                "A mutex enforces mutual exclusion with ownership by one thread.",
                "Deadlock occurs when circular wait, hold and wait, no preemption, and mutual exclusion hold.",
            ],
        ),
        (
            "dbms-doc",
            "dbms_notes.txt",
            [
                "A BTree index speeds up read queries but adds write overhead on inserts.",
                "ACID transactions guarantee atomicity, consistency, isolation, and durability.",
            ],
        ),
        (
            "net-doc",
            "networks_notes.txt",
            [
                "TCP uses a three-way handshake with SYN, SYN-ACK, and ACK packets.",
                "TCP congestion control adjusts the congestion window using slow start.",
            ],
        ),
    ]

    for doc_id, name, texts in subjects:
        pages: list[IngestedPage] = []
        offset = 0
        for idx, text in enumerate(texts):
            pages.append(
                IngestedPage(
                    page_index=idx,
                    page_number=idx + 1,
                    char_offset=offset,
                    char_count=len(text),
                    text=text,
                )
            )
            offset += len(text)
        chunks = chunk_pages(doc_id, name, pages, chunk_size=500, chunk_overlap=50)
        summary = DocumentSummary(
            document_id=doc_id,
            source_name=name,
            file_type="txt",
            page_count=len(pages),
            chunk_count=len(chunks),
            total_chars=offset,
        )
        store.index_document(summary, chunks)

    # Targeted query: DBMS index
    dbms_hits = select_evidence(store, ["os-doc", "dbms-doc", "net-doc"], topic="index", top_k=2)
    assert any("index" in hit.page_content.lower() for hit in dbms_hits)

    # Targeted query: TCP handshake
    net_hits = select_evidence(store, ["net-doc"], topic="TCP handshake", top_k=1)
    assert len(net_hits) == 1
    assert "handshake" in net_hits[0].page_content.lower()

    # Untargeted breadth sampling
    sampled = select_evidence(store, ["os-doc", "dbms-doc", "net-doc"], topic=None, top_k=3)
    assert len(sampled) == 3


def test_page_cluster_prefers_primary_section_over_isolated_mention() -> None:
    class SchedulingEmbeddings(Embeddings):
        _terms = ["cpu", "scheduling", "fcfs", "disk", "memory"]

        def _embed(self, text: str) -> list[float]:
            lowered = text.lower()
            vec = [float(lowered.count(term)) for term in self._terms]
            if sum(vec) == 0.0:
                vec[-1] = 0.01
            return vec

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [self._embed(t) for t in texts]

        def embed_query(self, text: str) -> list[float]:
            return self._embed(text)

    store = DocumentIndexStore(embeddings=SchedulingEmbeddings())

    pages: list[IngestedPage] = []
    # Pages 48-51: dense CPU Scheduling chapter
    for page_num in (48, 49, 50, 51):
        text = f"Page {page_num}: CPU Scheduling decides which ready process runs on the CPU next."
        pages.append(
            IngestedPage(
                page_index=page_num - 1,
                page_number=page_num,
                char_offset=page_num * 100,
                char_count=len(text),
                text=text,
            )
        )

    # Page 151: isolated mention in Disk Scheduling
    isolated_text = "Page 151: Disk arm movement can use FCFS scheduling or SCAN."
    pages.append(
        IngestedPage(
            page_index=150,
            page_number=151,
            char_offset=15000,
            char_count=len(isolated_text),
            text=isolated_text,
        )
    )

    chunks = chunk_pages("os-161", "OperatingSystem.pdf", pages, chunk_size=500, chunk_overlap=50)
    summary = DocumentSummary(
        document_id="os-161",
        source_name="OperatingSystem.pdf",
        file_type="pdf",
        page_count=len(pages),
        chunk_count=len(chunks),
        total_chars=15500,
    )
    store.index_document(summary, chunks)

    selected = select_evidence(store, ["os-161"], topic="CPU Scheduling", top_k=4)
    selected_pages = [doc.metadata["page_number"] for doc in selected]

    assert len(selected) == 4
    assert all(48 <= page <= 51 for page in selected_pages)
    assert 151 not in selected_pages
