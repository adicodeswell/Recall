"""Integration tests for user isolation, demo-tier quota, and SQLite hydration."""

from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from app.core.config import Settings
from app.main import create_app
from app.schemas.assessment import EvidenceItem, GeneratedQuestion, QuestionBatch


class IsoEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, float(len(t))] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, float(len(text))]


class IsoChatModel(BaseChatModel):
    chunk_id: str = ""

    @property
    def _llm_type(self) -> str:
        return "iso-fake"

    def _generate(self, messages: list[Any], stop: list[str] | None = None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    def with_structured_output(self, schema: type[Any], **kwargs: Any) -> RunnableLambda:
        def invoke_fn(_input: Any) -> QuestionBatch:
            return QuestionBatch(
                questions=[
                    GeneratedQuestion(
                        question="Explain how a mutex works.",
                        topic="Mutex",
                        question_type="free_text",
                        difficulty="medium",
                        reference_answer="Enforces mutual exclusion.",
                        key_points=["Mutual exclusion"],
                        evidence=[
                            EvidenceItem(
                                chunk_id=self.chunk_id,
                                excerpt="mutex enforces mutual exclusion",
                            )
                        ],
                    )
                ]
            )

        return RunnableLambda(invoke_fn)


async def test_user_isolation_demo_quota_and_restart_hydration(tmp_path: Path) -> None:
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'multi.db'}"
    settings = Settings(
        byok_mode="optional",
        groq_api_key="server-demo-key",
        free_tier_daily_limit=1,
        database_url=db_url,
    )
    fake_llm = IsoChatModel()
    app = create_app(settings=settings, embeddings=IsoEmbeddings())
    app.state.chat_model_override = fake_llm

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Unauthenticated access is blocked
        unauth = await client.get("/api/v1/documents")
        assert unauth.status_code == 401

        # Login User A and User B
        a_tok = (await client.post("/api/v1/auth/dev-login", json={"email": "a@recall.local"})).json()["access_token"]
        b_tok = (await client.post("/api/v1/auth/dev-login", json={"email": "b@recall.local"})).json()["access_token"]
        a_hdr = {"Authorization": f"Bearer {a_tok}"}
        b_hdr = {"Authorization": f"Bearer {b_tok}"}

        # User A ingests a doc
        ing = await client.post(
            "/api/v1/documents/ingest-text",
            headers=a_hdr,
            json={"title": "OS", "text": "A mutex enforces mutual exclusion across threads."},
        )
        doc_id = ing.json()["document_id"]
        fake_llm.chunk_id = f"{doc_id}_c0"

        # User B cannot see or use User A's document
        assert (await client.get("/api/v1/documents", headers=b_hdr)).json() == []
        b_sess = await client.post(
            "/api/v1/sessions",
            headers=b_hdr,
            json={"document_ids": [doc_id], "question_count": 1},
        )
        assert b_sess.status_code == 404

        # User A uses 1 free demo call -> succeeds
        s1 = await client.post(
            "/api/v1/sessions",
            headers=a_hdr,
            json={"document_ids": [doc_id], "question_count": 1},
        )
        assert s1.status_code == 201
        session_id = s1.json()["session_id"]

        # User A's 2nd demo call without BYOK hits free_tier_daily_limit=1 -> 429
        s2 = await client.post(
            "/api/v1/sessions",
            headers=a_hdr,
            json={"document_ids": [doc_id], "question_count": 1},
        )
        assert s2.status_code == 429
        assert s2.json()["error"]["code"] == "DEMO_QUOTA_EXCEEDED"

        # User A supplies BYOK key -> bypasses demo quota!
        s3 = await client.post(
            "/api/v1/sessions",
            headers={**a_hdr, "X-LLM-Provider": "groq", "X-LLM-API-Key": "gsk_user_key"},
            json={"document_ids": [doc_id], "question_count": 1},
        )
        assert s3.status_code == 201

    # Simulate server restart: fresh app instance pointing to same SQLite DB
    restarted_app = create_app(settings=settings, embeddings=IsoEmbeddings())
    async with AsyncClient(transport=ASGITransport(app=restarted_app), base_url="http://test") as client2:
        docs_after = await client2.get("/api/v1/documents", headers=a_hdr)
        assert docs_after.status_code == 200
        assert len(docs_after.json()) == 1
        assert docs_after.json()[0]["document_id"] == doc_id

        sess_after = await client2.get(f"/api/v1/sessions/{session_id}", headers=a_hdr)
        assert sess_after.status_code == 200
        assert sess_after.json()["session_id"] == session_id


async def test_email_password_register_login_and_production_guards(tmp_path: Path) -> None:
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}"
    prod_settings = Settings(environment="production", database_url=db_url)
    app = create_app(settings=prod_settings, embeddings=IsoEmbeddings())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Dev login is disabled in production
        dev_resp = await client.post("/api/v1/auth/dev-login", json={"email": "x@recall.local"})
        assert dev_resp.status_code == 403

        # Register new user
        reg = await client.post(
            "/api/v1/auth/register",
            json={"email": "ada@uni.edu", "name": "Ada Lovelace", "password": "strongpassword123"},
        )
        assert reg.status_code == 201
        assert reg.json()["user"]["role"] == "user"

        # Duplicate registration -> 409
        dup = await client.post(
            "/api/v1/auth/register",
            json={"email": "ada@uni.edu", "name": "Ada", "password": "strongpassword123"},
        )
        assert dup.status_code == 409

        # Wrong password -> 401
        bad_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "ada@uni.edu", "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        # Valid login -> 200 + /me works
        good_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "ada@uni.edu", "password": "strongpassword123"},
        )
        assert good_login.status_code == 200
        token = good_login.json()["access_token"]
        me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "ada@uni.edu"
