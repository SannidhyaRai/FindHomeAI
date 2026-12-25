import json
from pathlib import Path

import numpy as np
import pytest

from config.settings import EMBEDDING_SIZE
from data.loader import load_sample_listings
from rag import embeddings
from rag.guides import load_guides, parse_guide
from rag.index import index_texts, listing_text, load_index, update_index
from rag.search import SearchIndex, load_search_index
from utils.filters import ListingFilters

GUIDE = """---
title: Test guide
region: India
checked: 2026-01-01
---

## First Part's rules

Some text.

Sources: [One](https://example.com/a); [Two](https://example.com/b)

## Second

More text.

Sources: [One](https://example.com/a)
"""


def fake_embed(texts):
    """Give each text its own direction, so nothing calls Gemini."""
    vectors = np.zeros((len(texts), EMBEDDING_SIZE), dtype=np.float32)
    vectors[np.arange(len(texts)), np.arange(len(texts))] = 1
    return vectors


@pytest.fixture(scope="module")
def listings():
    return load_sample_listings("bangalore")


@pytest.fixture(scope="module")
def sections():
    return load_guides()


@pytest.fixture(scope="module")
def saved(listings, sections):
    return load_index(index_texts(listings, sections))


# Guides


def test_guide_is_split_into_sections_with_sources():
    first, second = parse_guide("test", GUIDE)
    assert first.id == "test/first-part-s-rules"
    assert first.text == "Some text."
    assert [source.url for source in first.sources] == [
        "https://example.com/a",
        "https://example.com/b",
    ]
    assert second.heading == "Second"


def test_section_without_sources_is_rejected():
    with pytest.raises(ValueError, match="no sources"):
        parse_guide("test", GUIDE.replace("\nSources: [One](https://example.com/a)\n", "\n"))


def test_section_ids_are_unique(sections):
    assert len({section.id for section in sections}) == len(sections) >= 25


# Saved embeddings


def test_every_item_has_an_up_to_date_embedding(listings, sections, saved):
    """If this fails, run: python -m rag.build_index"""
    assert saved.keys() == index_texts(listings, sections).keys()


def test_only_new_or_changed_text_is_embedded_again(tmp_path):
    path = tmp_path / "index.npz"
    assert update_index({"a": "one", "b": "two"}, path, fake_embed) == 2
    assert update_index({"a": "one", "b": "two"}, path, fake_embed) == 0
    assert update_index({"a": "one", "b": "changed", "c": "new"}, path, fake_embed) == 2
    assert load_index({"a": "one", "b": "old text"}, path).keys() == {"a"}


def test_home_text_leaves_out_price(make_listing):
    text = listing_text(make_listing(description="Quiet lane.", amenities=("garden",)))
    assert "Quiet lane." in text and "garden" in text
    assert "10000000" not in text and "Crore" not in text


# Search


def test_filters_are_strict_even_for_the_closest_match(listings, sections, saved):
    best = next(listing for listing in listings if listing.title == "Nilgrove Amberwood")
    index = SearchIndex(listings, sections, saved, embed_text=lambda _: saved[best.id])
    assert index.search_homes("anything")[0].listing == best

    limit = best.price - 1
    matches = index.search_homes("anything", ListingFilters(max_price=limit), limit=50)
    assert matches
    assert all(match.listing.price <= limit for match in matches)


def test_no_matching_homes_makes_no_embedding_call(listings, sections, saved):
    def fail(_):
        raise AssertionError("should not be called")

    index = SearchIndex(listings, sections, saved, embed_text=fail)
    assert index.search_homes("anything", ListingFilters(max_price=100_000)) == []


def test_guide_search_returns_closest_sections_in_order(listings, sections, saved):
    target = sections[5]
    index = SearchIndex(listings, sections, saved, embed_text=lambda _: saved[target.id])
    matches = index.search_guides("anything", limit=3)
    assert len(matches) == 3
    assert matches[0].section == target
    assert matches[0].similarity == pytest.approx(1, abs=1e-4)
    assert [m.similarity for m in matches] == sorted((m.similarity for m in matches), reverse=True)


def test_missing_embeddings_give_a_clear_error(make_listing):
    with pytest.raises(ValueError, match="rag.build_index"):
        load_search_index([make_listing(id="not-saved")], [])


# Gemini calls


def test_missing_key_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(embeddings, "get_google_api_key", lambda: None)
    with pytest.raises(embeddings.EmbeddingError, match="GOOGLE_API_KEY"):
        embeddings.embed(["text"])


def test_each_text_is_sent_separately(monkeypatch):
    """A plain list of strings would come back as one merged embedding."""
    sent = []

    class FakeClient:
        def __init__(self, **_):
            self.models = self

        def embed_content(self, contents, **_):
            sent.append(contents)
            item = type("Item", (), {"values": [0.0] * EMBEDDING_SIZE})
            return type("Result", (), {"embeddings": [item] * len(contents)})

    monkeypatch.setattr(embeddings, "get_google_api_key", lambda: "test-key")
    monkeypatch.setattr(embeddings.genai, "Client", FakeClient)
    assert embeddings.embed([f"text {n}" for n in range(60)]).shape == (60, EMBEDDING_SIZE)
    assert [len(batch) for batch in sent] == [50, 10]
    assert sent[0][1].parts[0].text == "text 1"


# Test questions


def test_search_cases_expect_things_that_exist(listings, sections):
    path = Path(__file__).resolve().parent.parent / "evals" / "search_cases.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    known = {
        "guides": {section.id for section in sections},
        "homes": {listing.title for listing in listings},
    }
    for group, items in cases.items():
        for case in items:
            assert set(case["expected"]) <= known[group], case["question"]
