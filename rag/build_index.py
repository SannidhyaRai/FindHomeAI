"""Update the saved embeddings after changing listings or guides.

Run with: python -m rag.build_index
"""

from config.settings import DEFAULT_CITY
from data.loader import load_sample_listings
from rag.guides import load_guides
from rag.index import index_texts, update_index

if __name__ == "__main__":
    texts = index_texts(load_sample_listings(DEFAULT_CITY), load_guides())
    print(f"Embedded {update_index(texts)} of {len(texts)} items")
