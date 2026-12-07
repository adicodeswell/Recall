"""End-to-end integration tests for grading, retry, spaced repetition, and hardening."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import Settings
from app.db.models import ConceptSchedule
from app.main import create_app
from app.schemas.assessment import (
    EvidenceItem,
    GeneratedQuestion,
    LLMGradeOutput,
    MCQOption,
    PointResult,
    QuestionBatch,
)


class LoopTestEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, float(len(t))] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, float(len(text))]


class LoopFakeChatModel(BaseChatModel):
    chunk_id: str = ""
    fail_grading: bool = False

    @property
    def _llm_type(self) -> str:
        return "loop-fake"

    def _generate(self, messages: list[Any], stop: list[str] | None = None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    def with_structured_output(self, schema: type[Any], **kwargs: Any) -> RunnableLambda:
        def invoke_fn(prompt_val: Any) -> Any:
            if schema.__name__ == "LLMGradeOutput":
                if self.fail_grading:
                    raise RuntimeError("429 rate limit exceeded")
                return LLMGradeOutput(
                    verdict="partial",
                    points=[
                        PointResult(point_index=0, status="met"),
                        PointResult(point_index=1, status="missing"),
                    ],
                    explanation="You explained read speedup but missed write overhead.",
                    improvement="Mention index maintenance cost on inserts.",
                )

            prompt_str = prompt_val.to_string()
            if "Generate NEW, unseen questions" in prompt_str:
                return QuestionBatch(
                    questions=[
                        GeneratedQuestion(
                            question="A table receives heavy inserts and few reads. Why avoid extra indexes?",
                            topic="Database Indexing",
                            question_type="free_text",
                            difficulty="hard",
                            reference_answer="Extra indexes add write overhead on every insert.",
                            key_points=["Write overhead on inserts"],
                            evidence=[
                                EvidenceItem(
                                    chunk_id=self.chunk_id,
                                    excerpt="adds write overhead on inserts",
                                )
                            ],
                        )
                    ]
                )

            return QuestionBatch(
                questions=[
                    GeneratedQuestion(
                        question="Explain the trade-off of adding a B+ tree index.",
                        topic="Database Indexing",
                        question_type="free_text",
                        difficulty="medium",
                        reference_answer="Speeds up reads but adds write overhead.",
                        key_points=["Speeds up reads", "Adds write overhead"],
                        evidence=[
                            EvidenceItem(
                                chunk_id=self.chunk_id,
                                excerpt="adds write overhead on inserts",
                            )
                        ],
                    ),
                    GeneratedQuestion(
                        question="Which operation becomes slower with extra indexes?",
                        topic="Index Writes",
                        question_type="mcq",
                        difficulty="easy",
                        reference_answer="Inserts and updates.",
                        key_points=["Write overhead"],
                        options=[
                            MCQOption(
                                option_id="a",
                                text="Point lookups",
                                is_correct=False,
                                misconception_reason="Point lookups get faster with an index.",
                            ),
                            MCQOption(option_id="b", text="Inserts", is_correct=True),
                        ],
                        evidence=[
                            EvidenceItem(
                                chunk_id=self.chunk_id,
                                excerpt="speeds up read queries",
                            )
                        ],
                    ),
                ]
            )

        return RunnableLambda(invoke_fn)


async def test_full_diagnostic_retry_and_revision_loop(tmp_path: Path) -> None:
    db_file = tmp_path / "test_recall.db"
    settings = Settings(
        byok_mode="optional",
        groq_api_key="test-key",
        database_url=f"sqlite+aiosqlite:///{db_file}",
    )
    fake_llm = LoopFakeChatModel()
    app = create_app(settings=settings, embeddings=LoopTestEmbeddings())
    app.state.chat_model_override = fake_llm

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        login = await client.post("/api/v1/auth/dev-login", json={"email": "loop@recall.local"})
        auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # 1. Ingest notes
        ingest = await client.post(
            "/api/v1/documents/ingest-text",
            headers=auth,
            json={
                "title": "DBMS Indexing",
                "text": "A B+ tree index speeds up read queries, but it adds write overhead on inserts and updates.",
            },
        )
        doc_id = ingest.json()["document_id"]
        fake_llm.chunk_id = f"{doc_id}_c0"

        # 2. Create session
        sess = await client.post(
            "/api/v1/sessions",
            headers=auth,
            json={"document_ids": [doc_id], "assessment_mode": "hybrid", "question_count": 2},
        )
        assert sess.status_code == 201
        sess_data = sess.json()
        session_id = sess_data["session_id"]
        q0_id = sess_data["questions"][0]["question_id"]
        q1_id = sess_data["questions"][1]["question_id"]

        # 3. Request hint on Q0
        hint_resp = await client.post(
            f"/api/v1/sessions/{session_id}/questions/{q0_id}/hint",
            headers=auth,
        )
        assert hint_resp.status_code == 200
        assert hint_resp.json()["hint_used"] is True

        # 4. Simulate grader failure -> student answer is preserved in error details
        fake_llm.fail_grading = True
        fail_resp = await client.post(
            f"/api/v1/sessions/{session_id}/questions/{q0_id}/submit",
            headers=auth,
            json={"answer_text": "Indexes speed up SELECT queries."},
        )
        assert fail_resp.status_code == 429
        assert fail_resp.json()["error"]["details"]["preserved_answer"] == "Indexes speed up SELECT queries."

        # 5. Grade Q0 (free_text) and Q1 (MCQ wrong choice)
        fake_llm.fail_grading = False
        sub0 = await client.post(
            f"/api/v1/sessions/{session_id}/questions/{q0_id}/submit",
            headers=auth,
            json={"answer_text": "Indexes speed up SELECT queries.", "confidence_level": 3},
        )
        assert sub0.status_code == 200
        assert sub0.json()["verdict"] == "partial"
        assert sub0.json()["citations"][0]["source_name"] == "DBMS Indexing"

        wrong_opt_id = next(
            opt["option_id"]
            for opt in sess_data["questions"][1]["options"]
            if opt["text"] == "Point lookups"
        )
        sub1 = await client.post(
            f"/api/v1/sessions/{session_id}/questions/{q1_id}/submit",
            headers=auth,
            json={"selected_option_id": wrong_opt_id, "confidence_level": 5},
        )
        assert sub1.status_code == 200
        assert sub1.json()["verdict"] == "incorrect"

        # 6. Summary
        summary = await client.get(f"/api/v1/sessions/{session_id}/summary", headers=auth)
        assert summary.status_code == 200
        sum_data = summary.json()
        assert sum_data["partial"] == 1
        assert sum_data["incorrect"] == 1
        assert "Database Indexing" in sum_data["weak_topics"]

        # 7. Retry weak concepts -> fresh unseen question
        retry = await client.post(f"/api/v1/sessions/{session_id}/retry-weak", headers=auth)
        assert retry.status_code == 201
        assert "heavy inserts" in retry.json()["questions"][0]["question"].lower()

        # 8. Analytics & schedule forecast
        analytics = await client.get("/api/v1/revisions/analytics", headers=auth)
        assert analytics.status_code == 200
        assert analytics.json()["misconception_count"] == 1

        schedule = await client.get("/api/v1/revisions/schedule?days=7", headers=auth)
        assert schedule.status_code == 200
        assert len(schedule.json()) >= 1

        # 9. Backdate next_review_at in DB to simulate due concepts & run quick-session
        async with AsyncSession(app.state.db_engine, expire_on_commit=False) as db:
            rows = (await db.exec(select(ConceptSchedule))).all()
            for row in rows:
                row.next_review_at = datetime.now(timezone.utc) - timedelta(hours=2)
                db.add(row)
            await db.commit()

        due = await client.get("/api/v1/revisions/due", headers=auth)
        assert due.status_code == 200
        assert len(due.json()) == 2
        assert due.json()[0]["misconception_flag"] is True

        quick = await client.post("/api/v1/revisions/quick-session", headers=auth, json={"limit": 2})
        assert quick.status_code == 201
        assert quick.json()["total_questions"] >= 1
