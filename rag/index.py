"""Saves embeddings in the repo, so starting the app uses no Gemini quota."""

import hashlib
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from config.settings import EMBEDDING_MODEL, EMBEDDING_SIZE, INDEX_FILE
from data.listing import Listing
from rag.embeddings import as_document, embed
from rag.guides import GuideSection
from utils.formatters import format_home_type


def listing_text(listing: Listing) -> str:
    """What a home is like. Price and size are left to the filters."""
    parts = [f"{format_home_type(listing)} in {listing.locality}.", listing.description or ""]
    if listing.amenities:
        parts.append("Amenities: " + ", ".join(listing.amenities) + ".")
    return as_document(listing.title, " ".join(part for part in parts if part))


def section_text(section: GuideSection) -> str:
    return as_document(f"{section.guide}: {section.heading}", section.text)


def index_texts(listings: Sequence[Listing], sections: Sequence[GuideSection]) -> dict[str, str]:
    """Everything that needs an embedding, by ID."""
    return {listing.id: listing_text(listing) for listing in listings} | {
        section.id: section_text(section) for section in sections
    }


def _fingerprint(text: str) -> str:
    """Changes when the text or the model changes."""
    return hashlib.sha256(f"{EMBEDDING_MODEL}:{EMBEDDING_SIZE}:{text}".encode()).hexdigest()


def load_index(texts: dict[str, str], path: Path = INDEX_FILE) -> dict[str, np.ndarray]:
    """Return the saved embeddings that still match their text."""
    if not path.exists():
        return {}
    with np.load(path, allow_pickle=False) as saved:
        rows = zip(saved["ids"], saved["fingerprints"], saved["vectors"], strict=True)
        return {
            str(id_): vector
            for id_, fingerprint, vector in rows
            if str(id_) in texts and fingerprint == _fingerprint(texts[str(id_)])
        }


def update_index(
    texts: dict[str, str],
    path: Path = INDEX_FILE,
    embed_texts: Callable[[Sequence[str]], np.ndarray] = embed,
) -> int:
    """Embed anything new or changed, save the result, and return how many were embedded."""
    vectors = load_index(texts, path)
    missing = [id_ for id_ in texts if id_ not in vectors]
    if missing:
        new_vectors = embed_texts([texts[id_] for id_ in missing])
        vectors.update(zip(missing, new_vectors, strict=True))

    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        ids=np.array(list(texts)),
        fingerprints=np.array([_fingerprint(text) for text in texts.values()]),
        vectors=np.stack([vectors[id_] for id_ in texts]),
    )
    return len(missing)
