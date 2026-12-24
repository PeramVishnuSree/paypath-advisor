"""Embedding-based retriever (roadmap M6 upgrade path).

Semantic retrieval over the policy corpus using sentence-transformers. Same
``search()`` interface as the TF-IDF ``PolicyRetriever``, so it is a drop-in backend
selected by ``RETRIEVER_BACKEND=embedding``. Heavy deps (sentence-transformers, numpy)
are imported lazily inside ``_build`` so importing this module never forces a torch
install; if the package is missing, ``retriever._build_default_retriever`` falls back
to TF-IDF.

Install:  pip install sentence-transformers
"""
from __future__ import annotations

from src import config
from src.tools.retriever import _load_and_chunk


class EmbeddingRetriever:
    def __init__(self, docs_dir: str | None = None,
                 model_name: str = "all-MiniLM-L6-v2"):
        self.docs_dir = docs_dir or config.REPAYMENT_DOCS_DIR
        self.model_name = model_name
        self._chunks = []
        self._emb = None
        self._model = None
        self._built = False

    def _build(self) -> None:
        from sentence_transformers import SentenceTransformer  # lazy / optional

        self._model = SentenceTransformer(self.model_name)
        self._chunks = _load_and_chunk(self.docs_dir)
        if self._chunks:
            self._emb = self._model.encode(
                [c.text for c in self._chunks], normalize_embeddings=True
            )
        self._built = True

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        if not self._built:
            self._build()
        if not self._chunks:
            return []
        q = self._model.encode([query], normalize_embeddings=True)[0]
        scores = self._emb @ q  # cosine similarity (vectors are normalized)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        hits = []
        for i in ranked[:top_k]:
            if scores[i] <= 0:
                continue
            c = self._chunks[i]
            hits.append(
                {"source": c.source, "score": round(float(scores[i]), 3), "text": c.text}
            )
        return hits
