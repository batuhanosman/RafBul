"""Ürün açıklamasını arar. Raf kodu bu katmandan değil, katalog aracından gelir."""

from __future__ import annotations

import json

import faiss
from ollama import Client
from sentence_transformers import CrossEncoder, SentenceTransformer

from catalog import fold
from config import EMBEDDING_MODEL, OLLAMA_HOST, RAG_MODEL, RERANKER_MODEL, VECTOR_DIR


class ProductRAG:

    def __init__(self) -> None:
        index_path = VECTOR_DIR / "index.faiss"
        chunk_path = VECTOR_DIR / "chunks.json"
        if not index_path.exists() or not chunk_path.exists():
            raise FileNotFoundError(
                "Vektör indeks yok. Önce şu komutu çalıştırın: python build_index.py"
            )
        self.encoder = SentenceTransformer(EMBEDDING_MODEL)
        self.index = faiss.read_index(str(index_path))
        self.chunks = json.loads(chunk_path.read_text(encoding="utf-8"))
        if self.index.ntotal != len(self.chunks):
            raise ValueError("İndeks ile ürün sayısı uyuşmuyor. build_index.py yeniden çalıştırın.")
        self.reranker = None
        try:
            self.reranker = CrossEncoder(RERANKER_MODEL)
        except Exception as error:
            print(f"Reranker yüklenemedi, kelime örtüşmesi kullanılacak: {error}")
        self.llm = Client(host=OLLAMA_HOST)

    def retrieve(self, question: str, top_k: int = 5) -> list[dict]:
        vector = self.encoder.encode([question], normalize_embeddings=True).astype("float32")
        scores, indices = self.index.search(vector, top_k)
        hits = []
        for idx, score in zip(indices[0], scores[0]):
            if int(idx) < 0:
                continue
            hits.append({"id": int(idx), "text": self.chunks[int(idx)], "score": float(score)})
        return self._rerank(question, hits)

    def ask(self, question: str) -> str:
        evidence = self.retrieve(question)
        if not evidence:
            return "Katalog açıklamalarında bu isteğe uyan ürün bulunamadı."
        context = "\n\n".join(f"[{item['id']}] {item['text']}" for item in evidence[:3])
        response = self.llm.chat(
            model=RAG_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "/no_think\n"
                    "Sen Evim Depo ürün asistanısın. Yalnızca verilen ürün kartlarını kullan. "
                        "Ürün kodunu yaz. Koridor, raf veya kutu numarası uydurma; yer bilgisi bu kartlarda yoktur. "
                        "Uygun ürün yoksa katalogda bulunmadığını söyle. Türkçe yanıtla."
                    ),
                },
                {"role": "user", "content": f"URUNLER:\n{context}\n\nISTEK: {question}"},
            ],
            options={"temperature": 0, "num_predict": 280},
        )
        return response.message.content

    def _rerank(self, question: str, hits: list[dict]) -> list[dict]:
        if not hits:
            return []
        if self.reranker is not None:
            try:
                pairs = [(question, hit["text"]) for hit in hits]
                scores = self.reranker.predict(pairs)
                ranked = sorted(zip(hits, scores), key=lambda item: float(item[1]), reverse=True)
                return [{**hit, "rerank_score": float(score)} for hit, score in ranked]
            except Exception as error:
                print(f"Reranker atlandı: {error}")
        terms = set(fold(question).split())

        def overlap(hit: dict) -> float:
            words = set(fold(hit["text"]).split())
            if not terms:
                return 0.0
            return len(terms & words) / len(terms)

        return sorted(hits, key=overlap, reverse=True)


_RAG: ProductRAG | None = None


def get_rag() -> ProductRAG:
    global _RAG
    if _RAG is None:
        _RAG = ProductRAG()
    return _RAG


if __name__ == "__main__":
    print(get_rag().ask(input("Ne arıyorsun: ").strip()))
