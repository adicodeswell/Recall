"""Evidence selection using page-cluster re-ranking and stratified sampling."""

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


def _lexical_bonus(text: str, topic: str) -> float:
    """Compute a small keyword boost when the exact topic or its terms appear."""
    lowered_text = text.lower()
    lowered_topic = topic.lower().strip()
    bonus = 0.0

    if lowered_topic in lowered_text:
        bonus += 0.20

    terms = [word for word in lowered_topic.split() if len(word) >= 3]
    matched = 0
    for term in terms:
        if term in lowered_text:
            matched += 1
    if terms:
        bonus += 0.10 * (matched / len(terms))

    return bonus


def _score_by_value(item: tuple[Document, float]) -> float:
    """Sort key returning the combined relevance score for a candidate chunk."""
    return item[1]


def _find_primary_cluster(
    scored: list[tuple[Document, float]],
    window_radius: int = 3,
) -> tuple[str, int] | None:
    """Identify the (document_id, center_page) with the densest high-scoring hits.

    Distinguishes a comprehensive multi-page chapter (many clustered hits)
    from an isolated mention on a distant page.
    """
    if not scored:
        return None

    best_key: tuple[str, int] | None = None
    best_cluster_score = -1.0

    for doc, _score in scored:
        doc_id = str(doc.metadata.get("document_id", ""))
        page_num = int(doc.metadata.get("page_number", 1))

        cluster_score = 0.0
        for other_doc, other_score in scored:
            other_doc_id = str(other_doc.metadata.get("document_id", ""))
            other_page = int(other_doc.metadata.get("page_number", 1))
            if other_doc_id == doc_id and abs(other_page - page_num) <= window_radius:
                cluster_score += other_score

        if cluster_score > best_cluster_score:
            best_cluster_score = cluster_score
            best_key = (doc_id, page_num)

    return best_key


def _add_neighbor_chunks(
    selected: list[Document],
    store: DocumentIndexStore,
    document_id: str,
    top_k: int,
) -> list[Document]:
    """Fill remaining budget with adjacent (+/-1) chunks for contiguous context."""
    if len(selected) >= top_k:
        return selected[:top_k]

    all_doc_chunks = store.get_chunks([document_id])
    by_index: dict[int, Document] = {}
    for chunk in all_doc_chunks:
        idx = chunk.metadata.get("chunk_index")
        if idx is not None:
            by_index[int(idx)] = chunk

    seen_ids = {str(doc.metadata.get("chunk_id")) for doc in selected}
    expanded = list(selected)

    for doc in selected:
        if len(expanded) >= top_k:
            break
        idx = doc.metadata.get("chunk_index")
        if idx is None:
            continue
        for offset in (1, -1):
            neighbor = by_index.get(int(idx) + offset)
            if neighbor is None:
                continue
            neighbor_id = str(neighbor.metadata.get("chunk_id"))
            if neighbor_id not in seen_ids:
                seen_ids.add(neighbor_id)
                expanded.append(neighbor)
                if len(expanded) >= top_k:
                    break

    return expanded


def _select_topic_evidence(
    store: DocumentIndexStore,
    document_ids: list[str],
    topic: str,
    top_k: int,
) -> list[Document]:
    """Retrieve a candidate pool, anchor on the densest page cluster, and add neighbors."""
    candidate_k = max(top_k * 4, 24)
    raw_candidates = store.search_with_scores(
        query=topic,
        document_ids=document_ids,
        k=candidate_k,
    )
    if not raw_candidates:
        return []

    reranked: list[tuple[Document, float]] = []
    for doc, sim_score in raw_candidates:
        combined = float(sim_score) + _lexical_bonus(doc.page_content, topic)
        reranked.append((doc, combined))

    reranked.sort(key=_score_by_value, reverse=True)
    primary = _find_primary_cluster(reranked, window_radius=3)
    if primary is None:
        return [doc for doc, _ in reranked[:top_k]]

    target_doc_id, center_page = primary
    section_radius = 5

    in_section: list[Document] = []
    outside_section: list[Document] = []
    for doc, _score in reranked:
        doc_id = str(doc.metadata.get("document_id", ""))
        page_num = int(doc.metadata.get("page_number", 1))
        if doc_id == target_doc_id and abs(page_num - center_page) <= section_radius:
            in_section.append(doc)
        else:
            outside_section.append(doc)

    # Expand with adjacent chunks inside the primary section before falling back.
    chosen = _add_neighbor_chunks(in_section[:top_k], store, target_doc_id, top_k)
    if len(chosen) < top_k:
        seen_ids = {str(doc.metadata.get("chunk_id")) for doc in chosen}
        for extra in outside_section:
            extra_id = str(extra.metadata.get("chunk_id"))
            if extra_id not in seen_ids:
                seen_ids.add(extra_id)
                chosen.append(extra)
                if len(chosen) >= top_k:
                    break

    return chosen


def select_evidence(
    store: DocumentIndexStore,
    document_ids: list[str],
    topic: str | None = None,
    top_k: int = 6,
    user_id: str | None = None,
) -> list[Document]:
    """Entry point for choosing evidence chunks for a practice session.

    Verifies all document_ids exist and belong to user_id (raising
    DOCUMENT_NOT_FOUND otherwise), then runs page-cluster re-ranking for a
    given topic or stratified sampling if topic is None.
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
        return _select_topic_evidence(store, document_ids, cleaned_topic, top_k)

    all_chunks = store.get_chunks(document_ids)
    return _sample_across_chunks(all_chunks, top_k)
