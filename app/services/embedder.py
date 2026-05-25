"""Multilingual title embedding using multilingual-e5-small (384 dims).

multilingual-e5 requires a prefix:
  - passages (stored titles): "passage: <text>"
  - queries (search input):   "query: <text>"
"""

from functools import lru_cache

from sentence_transformers import SentenceTransformer

_MODEL_NAME = "intfloat/multilingual-e5-small"


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(_MODEL_NAME)


def embed_passage(text: str) -> list[float]:
    """Embed a title for storage (passage prefix)."""
    return _model().encode(f"passage: {text}", normalize_embeddings=True).tolist()


def embed_query(text: str) -> list[float]:
    """Embed a search query (query prefix)."""
    return _model().encode(f"query: {text}", normalize_embeddings=True).tolist()
