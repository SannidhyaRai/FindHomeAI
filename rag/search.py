"""Searches homes and guides by meaning, using ChromaDB."""

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple
from uuid import uuid4

import chromadb
import numpy as np
from chromadb.config import Settings

from data.listing import Listing
from rag.embeddings import embed_query
from rag.guides import GuideSection
from rag.index import index_texts, load_index
from utils.filters import ListingFilters, filter_listings


class HomeMatch(NamedTuple):
    listing: Listing
    similarity: float  # Higher is closer in meaning


class SectionMatch(NamedTuple):
    section: GuideSection
    similarity: float


class SearchIndex:
    """Homes and guide sections, kept in separate ChromaDB collections."""

    def __init__(
        self,
        listings: Sequence[Listing],
        sections: Sequence[GuideSection],
        vectors: Mapping[str, np.ndarray],
        embed_text: Callable[[str], np.ndarray] = embed_query,
    ) -> None:
        self._listings = {listing.id: listing for listing in listings}
        self._sections = {section.id: section for section in sections}
        self._embed_text = embed_text
        # In-memory clients share their data, so each index gets its own names.
        self._client = chromadb.EphemeralClient(Settings(anonymized_telemetry=False))
        self._homes = self._add_collection("homes", list(self._listings), vectors)
        self._guides = self._add_collection("guides", list(self._sections), vectors)

    def _add_collection(
        self, name: str, ids: list[str], vectors: Mapping[str, np.ndarray]
    ) -> chromadb.Collection:
        missing = [id_ for id_ in ids if id_ not in vectors]
        if missing:
            raise ValueError(
                f"{len(missing)} {name} have no saved embedding. Run: python -m rag.build_index"
            )
        collection = self._client.create_collection(
            f"{name}-{uuid4().hex}",
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,  # We always pass in our own embeddings
        )
        if ids:
            collection.add(ids=ids, embeddings=np.stack([vectors[id_] for id_ in ids]))
        return collection

    def _nearest(
        self, collection: chromadb.Collection, text: str, limit: int, ids: list[str] | None = None
    ) -> list[tuple[str, float]]:
        available = collection.count() if ids is None else len(ids)
        if available == 0 or limit < 1:
            return []
        result = collection.query(
            query_embeddings=[self._embed_text(text)],
            n_results=min(limit, available),
            ids=ids,
            include=["distances"],
        )
        return [
            (id_, 1 - distance)
            for id_, distance in zip(result["ids"][0], result["distances"][0], strict=True)
        ]

    def search_homes(
        self, text: str, filters: ListingFilters = ListingFilters(), limit: int = 10
    ) -> list[HomeMatch]:
        """Apply the filters as strict rules, then order what is left by meaning."""
        allowed = [listing.id for listing in filter_listings(self._listings.values(), filters)]
        return [
            HomeMatch(self._listings[id_], similarity)
            for id_, similarity in self._nearest(self._homes, text, limit, allowed)
        ]

    def search_guides(self, text: str, limit: int = 3) -> list[SectionMatch]:
        return [
            SectionMatch(self._sections[id_], similarity)
            for id_, similarity in self._nearest(self._guides, text, limit)
        ]


def load_search_index(
    listings: Sequence[Listing], sections: Sequence[GuideSection]
) -> SearchIndex:
    """Build the index from the embeddings saved in the repo."""
    return SearchIndex(listings, sections, load_index(index_texts(listings, sections)))
