"""Local embedding model loader using LangChain HuggingFaceEmbeddings."""

from functools import lru_cache

from langchain_core.embeddings import Embeddings
from langchain_huggingface import HuggingFaceEmbeddings


@lru_cache(maxsize=2)
def get_embeddings(model_name: str = "BAAI/bge-small-en-v1.5") -> Embeddings:
    """Load and cache the local HuggingFace embedding model."""
    return HuggingFaceEmbeddings(
        model_name=model_name,
        encode_kwargs={"normalize_embeddings": True},
    )
