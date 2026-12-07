"""Integration tests for provider validation, session creation, and zero rubric leakage."""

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
from app.schemas.assessment import EvidenceItem, GeneratedQuestion, MCQOption, QuestionBatch


class DeterministicEmbeddings(Embeddings):
    """Lightweight embeddings for offline session integration tests."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(t)), 1.0] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 1.0]


class FakeStructuredChatModel(BaseChatModel):
    """Mock LangChain BaseChatModel supporting with_structured_output."""

    chunk_id_to_cite: str = ""
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake-structured"

    def _generate(self, messages: list[Any], stop: list[str] | None = None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    def with_structured_output(self, schema: type[Any], **kwargs: Any) -> RunnableLambda:
        def invoke_schema(_input: Any) -> Any:
            if schema.__name__ == "_PingOutput":
                return schema(ok=True)

            self.calls += 1
            return QuestionBatch(
                questions=[
                    GeneratedQuestion(
                        question="Explain what trade-off a B+ tree index introduces on write operations.",
                        topic="Database Indexing",
                        question_type="free_text",
                        difficulty="medium",
                        reference_answer="Reads become faster, but inserts/updates/deletes incur index maintenance overhead.",
                        key_points=["Speeds up read lookups", "Adds write overhead"],
                        evidence=[
                            EvidenceItem(
                                chunk_id=self.chunk_id_to_cite,
                                excerpt="adds write overhead on inserts",
                            )
                        ],
                    ),
                    GeneratedQuestion(
                        question="Which statement about B+ tree indexes is accurate?",
                        topic="Index Trade-offs",
                        question_type="mcq",
                        difficulty="easy",
                        reference_answer="Indexes speed up reads while adding write overhead.",
                        key_points=["Read speedup vs write overhead"],
                        options=[
                            MCQOption(
                                option_id="a",
                                text="They speed up both reads and inserts equally",
                                is_correct=False,
                                misconception_reason="Inserts must update the index structure.",
                            ),
                            MCQOption(
                                option_id="b",
                                text="They speed up reads but add write overhead",
                                is_correct=True,
                            ),
                        ],
                        evidence=[
                            EvidenceItem(
                                chunk_id=self.chunk_id_to_cite,
                                excerpt="speeds up read queries",
                            )
                        ],
                    ),
                ]
            )

        return RunnableLambda(invoke_schema)


async def test_provider_validate_and_session_zero_rubric_leakage(tmp_path: Path) -> None:
    fake_llm = FakeStructuredChatModel()
    app = create_app(
        settings=Settings(
            byok_mode="required",
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'sess.db'}",
        ),
        embeddings=DeterministicEmbeddings(),
    )
    app.state.chat_model_override = fake_llm

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login = await client.post("/api/v1/auth/dev-login", json={"email": "sess@recall.local"})
        auth_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # 1. Validate user key (requires auth)
        unauth_val = await client.post(
            "/api/v1/providers/validate",
            json={"provider": "groq", "api_key": "gsk_user_test_key"},
        )
        assert unauth_val.status_code == 401

        val_resp = await client.post(
            "/api/v1/providers/validate",
            headers=auth_headers,
            json={"provider": "groq", "api_key": "gsk_user_test_key"},
        )
        assert val_resp.status_code == 200
        assert val_resp.json()["valid"] is True

        # 2. Ingest notes
        ingest_resp = await client.post(
            "/api/v1/documents/ingest-text",
            headers=auth_headers,
            json={
                "title": "DBMS Indexing",
                "text": "A B+ tree index speeds up read queries, but it adds write overhead on inserts and updates.",
            },
        )
        assert ingest_resp.status_code == 201
        doc_id = ingest_resp.json()["document_id"]
        fake_llm.chunk_id_to_cite = f"{doc_id}_c0"

        # 3. Missing BYOK key when required -> 401
        no_key_resp = await client.post(
            "/api/v1/sessions",
            headers=auth_headers,
            json={"document_ids": [doc_id], "assessment_mode": "hybrid", "question_count": 2},
        )
        assert no_key_resp.status_code == 401
        assert no_key_resp.json()["error"]["code"] == "API_KEY_REQUIRED"

        # 4. Create session with BYOK headers
        sess_resp = await client.post(
            "/api/v1/sessions",
            headers={
                **auth_headers,
                "X-LLM-Provider": "groq",
                "X-LLM-API-Key": "gsk_user_test_key",
            },
            json={
                "document_ids": [doc_id],
                "topic": "Indexing",
                "assessment_mode": "hybrid",
                "question_count": 2,
            },
        )
        assert sess_resp.status_code == 201
        sess_data = sess_resp.json()
        assert sess_data["total_questions"] == 2

        # 5. Fetch session and confirm zero rubric leakage
        get_resp = await client.get(
            f"/api/v1/sessions/{sess_data['session_id']}",
            headers=auth_headers,
        )
        assert get_resp.status_code == 200
        raw_text = get_resp.text
        assert "reference_answer" not in raw_text
        assert "key_points" not in raw_text
        assert "is_correct" not in raw_text
        assert "misconception_reason" not in raw_text
        assert "evidence" not in get_resp.json()["questions"][0]
