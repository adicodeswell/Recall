"""Integration tests for /api/v1/documents ingestion, indexing, listing, search, and delete."""

from pathlib import Path

import pymupdf
from httpx import ASGITransport, AsyncClient
from langchain_core.embeddings import Embeddings

from app.core.config import Settings
from app.main import create_app


class SimpleTestEmbeddings(Embeddings):
    """Lightweight deterministic embeddings for API integration tests."""

    def _embed(self, text: str) -> list[float]:
        lowered = text.lower()
        return [
            float(lowered.count("virtual")),
            float(lowered.count("tcp")),
            float(lowered.count("handshake")),
            1.0,
        ]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def _sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Virtual memory separates logical addresses from physical RAM using page tables.",
    )
    data = doc.tobytes()
    doc.close()
    return data


async def test_ingest_list_search_and_delete_flow(tmp_path: Path) -> None:
    app = create_app(
        settings=Settings(
            min_chars_per_pdf_page=20,
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'docs.db'}",
        ),
        embeddings=SimpleTestEmbeddings(),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login = await client.post("/api/v1/auth/dev-login", json={"email": "docuser@recall.local"})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        pdf_bytes = _sample_pdf_bytes()
        pdf_resp = await client.post(
            "/api/v1/documents/ingest",
            headers=headers,
            files={"file": ("vm.pdf", pdf_bytes, "application/pdf")},
            data={"subject_tag": "Operating Systems"},
        )
        dup_pdf_resp = await client.post(
            "/api/v1/documents/ingest",
            headers=headers,
            files={"file": ("vm.pdf", pdf_bytes, "application/pdf")},
            data={"subject_tag": "Operating Systems"},
        )
        text_resp = await client.post(
            "/api/v1/documents/ingest-text",
            headers=headers,
            json={
                "title": "TCP Handshake",
                "subject_tag": "Computer Networks",
                "text": "TCP uses a three-way handshake (SYN, SYN-ACK, ACK) to establish a connection.",
            },
        )
        list_resp = await client.get("/api/v1/documents", headers=headers)
        search_resp = await client.post(
            "/api/v1/documents/search",
            headers=headers,
            json={
                "document_ids": [pdf_resp.json()["document_id"], text_resp.json()["document_id"]],
                "topic": "TCP handshake",
                "top_k": 1,
            },
        )
        del_resp = await client.delete(
            f"/api/v1/documents/{pdf_resp.json()['document_id']}", headers=headers
        )
        empty_resp = await client.post(
            "/api/v1/documents/ingest",
            headers=headers,
            files={"file": ("empty.txt", b"", "text/plain")},
        )

    assert pdf_resp.status_code == 201
    assert pdf_resp.json()["indexed"] is True
    assert pdf_resp.json()["chunk_count"] >= 1
    assert dup_pdf_resp.status_code == 201
    assert dup_pdf_resp.json()["already_existed"] is True
    assert dup_pdf_resp.json()["document_id"] == pdf_resp.json()["document_id"]

    assert text_resp.status_code == 201
    assert text_resp.json()["indexed"] is True

    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 2

    assert search_resp.status_code == 200
    assert search_resp.json()["count"] == 1
    assert "handshake" in search_resp.json()["chunks"][0]["text"].lower()

    assert del_resp.status_code == 204
    assert empty_resp.status_code == 422
    assert empty_resp.json()["error"]["code"] == "EMPTY_FILE"
