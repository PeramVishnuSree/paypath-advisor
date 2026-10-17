"""RAG over federal repayment/aid policy documents.

Loads plain-text/markdown docs from data/repayment_docs/, chunks them, and returns
the most relevant chunks for a query along with their source filenames so the
assistant can cite them.

Design note: this scaffold uses TF-IDF (scikit-learn) so it runs with NO API key
and NO GPU — good enough to build and evaluate against. The upgrade path to
embedding-based retrieval (sentence-transformers + FAISS) is marked with TODOs;
swapping it in is a clean, self-contained change and is a natural "chunking /
retrieval settings" comparison for the eval.
"""
from __future__ import annotations

import glob
import os
from dataclasses import dataclass

from src import config


@dataclass
class Chunk:
    text: str
    source: str   # filename, used for citations
    chunk_id: int


def _load_and_chunk(docs_dir: str, chunk_chars: int = 900, overlap: int = 150) -> list[Chunk]:
    """Read every .txt/.md file in docs_dir and split into overlapping char chunks."""
    chunks: list[Chunk] = []
    paths = sorted(glob.glob(os.path.join(docs_dir, "*.txt")) +
                   glob.glob(os.path.join(docs_dir, "*.md")))
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        source = os.path.basename(path)
        start = 0
        cid = 0
        while start < len(text):
            piece = text[start : start + chunk_chars]
            chunks.append(Chunk(text=piece.strip(), source=source, chunk_id=cid))
            cid += 1
            start += chunk_chars - overlap
    return chunks


class PolicyRetriever:
    """Lazy TF-IDF retriever over the repayment-doc corpus."""

    def __init__(self, docs_dir: str | None = None):
        self.docs_dir = docs_dir or config.REPAYMENT_DOCS_DIR
        self._chunks: list[Chunk] = []
        self._matrix = None
        self._vectorizer = None
        self._built = False

    def _build(self) -> None:
        # Imported lazily so the package imports even if scikit-learn is absent.
        from sklearn.feature_extraction.text import TfidfVectorizer

        self._chunks = _load_and_chunk(self.docs_dir)
        if not self._chunks:
            self._built = True
            return
        # TODO(upgrade): replace TfidfVectorizer with sentence-transformers
        # embeddings + FAISS for semantic retrieval; compare recall in eval.
        self._vectorizer = TfidfVectorizer(stop_words="english")
        self._matrix = self._vectorizer.fit_transform(c.text for c in self._chunks)
        self._built = True

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """Return up to top_k relevant chunks with source + similarity score."""
        if not self._built:
            self._build()
        if not self._chunks:
            return []

        from sklearn.metrics.pairwise import cosine_similarity

        q_vec = self._vectorizer.transform([query])
        scores = cosine_similarity(q_vec, self._matrix)[0]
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


# Module-level singleton so the index is built once per process.
_retriever: PolicyRetriever | None = None


def search_policy_docs(query: str, top_k: int = 3) -> dict:
    """Tool entry point: retrieve relevant federal policy passages for a query."""
    global _retriever
    if _retriever is None:
        _retriever = PolicyRetriever()
    hits = _retriever.search(query, top_k=top_k)
    if not hits:
        return {
            "found": False,
            "note": "No matching policy passages. The corpus may not cover this topic.",
        }
    return {"found": True, "passages": hits}


RETRIEVER_TOOL_SCHEMA = {
    "name": "search_policy_docs",
    "description": (
        "Search official federal student-aid policy documents (IDR, SAVE, PSLF, "
        "deferment, forgiveness) for passages relevant to a question about "
        "repayment plans or aid programs. Use this for any policy/eligibility "
        "question, then answer ONLY from the returned passages and cite the source "
        "filename. If nothing relevant is returned, say the information is not "
        "available in the corpus."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The policy question to search for",
            },
            "top_k": {
                "type": "integer",
                "description": "How many passages to retrieve (default 3)",
            },
        },
        "required": ["query"],
    },
}


if __name__ == "__main__":
    import json

    print(json.dumps(search_policy_docs("Who qualifies for PSLF?"), indent=2))
