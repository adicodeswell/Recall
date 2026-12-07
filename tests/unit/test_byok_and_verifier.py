"""Unit tests for BYOK key resolution and question provenance verification."""

from typing import Any

import pytest
from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.core.security import resolve_llm_config
from app.schemas.assessment import EvidenceItem, GeneratedQuestion, MCQOption, QuestionBatch
from app.schemas.session import SessionConfigRequest
from app.services.ai.generator import generate_verified_questions
from app.services.ai.verifier import verify_question_batch


def test_byok_modes_and_header_resolution() -> None:
    optional_settings = Settings(byok_mode="optional", groq_api_key="server-groq-key")
    cfg_user = resolve_llm_config(optional_settings, "openai", "user-openai-key", "gpt-4o-mini")
    assert cfg_user.provider == "openai"
    assert cfg_user.api_key == "user-openai-key"

    cfg_fallback = resolve_llm_config(optional_settings, "groq", None, None)
    assert cfg_fallback.api_key == "server-groq-key"

    required_settings = Settings(byok_mode="required", groq_api_key="server-groq-key")
    with pytest.raises(RecallError) as missing_err:
        resolve_llm_config(required_settings, "groq", None, None)
    assert missing_err.value.code == "API_KEY_REQUIRED"
    assert missing_err.value.status_code == 401

    ollama_cfg = resolve_llm_config(required_settings, "ollama", None, "llama3.1")
    assert ollama_cfg.provider == "ollama"
    assert ollama_cfg.api_key is None


def test_verifier_rejects_fabricated_citations_and_invalid_mcq() -> None:
    chunks = [
        Document(
            page_content="A mutex enforces mutual exclusion and has thread ownership semantics.",
            metadata={"chunk_id": "doc1_c0", "page_number": 1},
        )
    ]

    valid_q = GeneratedQuestion(
        question="Why does a mutex require thread ownership?",
        topic="Mutex ownership",
        question_type="free_text",
        difficulty="medium",
        reference_answer="Only the locking thread can unlock it.",
        key_points=["Enforces mutual exclusion", "Has thread ownership semantics"],
        evidence=[EvidenceItem(chunk_id="doc1_c0", excerpt="has thread ownership semantics")],
    )
    bad_chunk_q = GeneratedQuestion(
        question="What is a semaphore?",
        topic="Semaphore",
        question_type="free_text",
        difficulty="easy",
        reference_answer="A signaling counter.",
        key_points=["Counter"],
        evidence=[EvidenceItem(chunk_id="fake_chunk", excerpt="has thread ownership semantics")],
    )
    bad_excerpt_q = GeneratedQuestion(
        question="Explain spinlocks.",
        topic="Spinlocks",
        question_type="free_text",
        difficulty="medium",
        reference_answer="Busy waiting.",
        key_points=["Busy wait"],
        evidence=[EvidenceItem(chunk_id="doc1_c0", excerpt="busy waiting loop")],
    )
    bad_mcq = GeneratedQuestion(
        question="Which statement about mutexes is true?",
        topic="Mutex",
        question_type="mcq",
        difficulty="easy",
        reference_answer="Mutexes have ownership.",
        key_points=["Ownership"],
        options=[
            MCQOption(option_id="a", text="Any thread can unlock it", is_correct=False),
            MCQOption(option_id="b", text="It is stateless", is_correct=False),
        ],
        evidence=[EvidenceItem(chunk_id="doc1_c0", excerpt="mutual exclusion")],
    )

    batch = QuestionBatch(questions=[valid_q, bad_chunk_q, bad_excerpt_q, bad_mcq])
    verified = verify_question_batch(batch, chunks)

    assert len(verified) == 1
    assert verified[0].topic == "Mutex ownership"


def test_verifier_accepts_smart_quotes_and_ellipsis_excerpts() -> None:
    chunks = [
        Document(
            page_content='A "mutex" enforces mutual exclusion—preventing race conditions—and has thread ownership.',
            metadata={"chunk_id": "doc1_c0", "page_number": 1},
        )
    ]
    q = GeneratedQuestion(
        question="What does a mutex enforce?",
        topic="Mutex",
        question_type="free_text",
        difficulty="easy",
        reference_answer="Mutual exclusion and thread ownership.",
        key_points=["Mutual exclusion"],
        evidence=[
            EvidenceItem(
                chunk_id="doc1_c0",
                excerpt="“mutex” enforces mutual exclusion...and has thread ownership",
            )
        ],
    )
    verified = verify_question_batch(QuestionBatch(questions=[q]), chunks)
    assert len(verified) == 1


class _SequenceChatModel(BaseChatModel):
    """Fake chat model returning pre-configured QuestionBatch responses in order."""

    batches: list[QuestionBatch]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "sequence-fake"

    def _generate(self, messages: list[Any], stop: list[str] | None = None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])

    def with_structured_output(self, schema: type[Any], **kwargs: Any) -> RunnableLambda:
        def _invoke(_input: Any) -> QuestionBatch:
            idx = min(self.calls, len(self.batches) - 1)
            self.calls += 1
            return self.batches[idx]

        return RunnableLambda(_invoke)


def _make_q(idx: int, chunk_id: str, excerpt: str) -> GeneratedQuestion:
    return GeneratedQuestion(
        question=f"Question {idx}: explain concept {idx}?",
        topic=f"Topic {idx}",
        question_type="free_text",
        difficulty="medium",
        reference_answer=f"Answer {idx}.",
        key_points=[f"Point {idx}"],
        evidence=[EvidenceItem(chunk_id=chunk_id, excerpt=excerpt)],
    )


def test_generator_tops_up_to_exact_requested_count() -> None:
    chunks = [
        Document(
            page_content="Mutual exclusion prevents race conditions. Semaphores use atomic counters.",
            metadata={"chunk_id": "doc1_c0", "page_number": 1},
        )
    ]
    # Request 5 questions: first batch has 3 valid + 1 invalid excerpt; second batch supplies 2 more valid.
    batch1 = QuestionBatch(
        questions=[
            _make_q(1, "doc1_c0", "Mutual exclusion prevents race conditions"),
            _make_q(2, "doc1_c0", "Semaphores use atomic counters"),
            _make_q(3, "doc1_c0", "nonexistent excerpt"),
            _make_q(4, "doc1_c0", "prevents race conditions"),
        ],
        insufficient_evidence_note="Partial batch",
    )
    batch2 = QuestionBatch(
        questions=[
            _make_q(1, "doc1_c0", "Mutual exclusion prevents race conditions"),  # duplicate, should be skipped
            _make_q(5, "doc1_c0", "Semaphores use atomic counters"),
            _make_q(6, "doc1_c0", "Mutual exclusion"),
        ]
    )
    model = _SequenceChatModel(batches=[batch1, batch2])
    config = SessionConfigRequest(document_ids=["doc1"], question_count=5)

    verified, note = generate_verified_questions(chunks=chunks, config=config, chat_model=model)
    assert len(verified) == 5
    assert note is None
    assert model.calls == 2


def test_generator_caps_excess_questions_to_requested_count() -> None:
    chunks = [
        Document(
            page_content="Mutual exclusion prevents race conditions.",
            metadata={"chunk_id": "doc1_c0", "page_number": 1},
        )
    ]
    batch = QuestionBatch(
        questions=[
            _make_q(1, "doc1_c0", "Mutual exclusion"),
            _make_q(2, "doc1_c0", "prevents race conditions"),
            _make_q(3, "doc1_c0", "Mutual exclusion prevents race conditions"),
        ]
    )
    model = _SequenceChatModel(batches=[batch])
    config = SessionConfigRequest(document_ids=["doc1"], question_count=2)

    verified, note = generate_verified_questions(chunks=chunks, config=config, chat_model=model)
    assert len(verified) == 2
    assert note is None
    assert model.calls == 1
