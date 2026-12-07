"""Unit tests for BYOK key resolution and question provenance verification."""

import pytest
from langchain_core.documents import Document

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.core.security import resolve_llm_config
from app.schemas.assessment import EvidenceItem, GeneratedQuestion, MCQOption, QuestionBatch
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
