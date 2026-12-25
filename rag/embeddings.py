"""Turns text into embeddings with Gemini."""

from collections.abc import Sequence

import numpy as np
from google import genai
from google.genai import types

from config.settings import EMBEDDING_MODEL, EMBEDDING_SIZE, get_google_api_key

_BATCH_SIZE = 50


class EmbeddingError(Exception):
    """Embeddings could not be created."""


def as_document(title: str, text: str) -> str:
    """Format stored text the way this model expects."""
    return f"title: {title} | text: {text}"


def as_query(text: str) -> str:
    """Format a search the way this model expects."""
    return f"task: search result | query: {text}"


def embed(texts: Sequence[str]) -> np.ndarray:
    """Return one embedding per text, as rows."""
    api_key = get_google_api_key()
    if api_key is None:
        raise EmbeddingError("GOOGLE_API_KEY is not set")
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=30_000))

    rows: list[list[float]] = []
    for start in range(0, len(texts), _BATCH_SIZE):
        batch = texts[start : start + _BATCH_SIZE]
        try:
            # Each text needs its own Content. This model merges a plain list of
            # strings into a single embedding.
            result = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=[types.Content(parts=[types.Part(text=text)]) for text in batch],
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_SIZE),
            )
        except Exception as error:
            raise EmbeddingError("Gemini could not create embeddings") from error
        rows.extend(item.values for item in result.embeddings or [])

    vectors = np.asarray(rows, dtype=np.float32)
    if vectors.shape != (len(texts), EMBEDDING_SIZE):
        raise EmbeddingError(f"expected {len(texts)} embeddings, got shape {vectors.shape}")
    return vectors


def embed_query(text: str) -> np.ndarray:
    return embed([as_query(text)])[0]
