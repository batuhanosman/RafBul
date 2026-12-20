"""Ürün kartlarından FAISS indeksini üretir."""

from __future__ import annotations

import json

import faiss
from sentence_transformers import SentenceTransformer

from catalog import iter_chunks
from config import EMBEDDING_MODEL, VECTOR_DIR


def main() -> None:
    chunks = iter_chunks()
    print(f"Ürün kartı: {len(chunks)}")
    model = SentenceTransformer(EMBEDDING_MODEL)
    vectors = model.encode(chunks, normalize_embeddings=True).astype("float32")
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    faiss.write_index(index, str(VECTOR_DIR / "index.faiss"))
    (VECTOR_DIR / "chunks.json").write_text(
        json.dumps(chunks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"İndeks yazıldı: {VECTOR_DIR}")


if __name__ == "__main__":
    main()
