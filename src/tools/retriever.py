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
import re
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

# Cap the characters returned per passage. A large tool result (several long
# passages of raw JSON) overwhelms smaller models' tool-calling — they hallucinate
# an error or emit a malformed follow-up. Trimming keeps the payload small while
# preserving the source filename for citation. Tunable as a retrieval setting.
MAX_PASSAGE_CHARS = 700


def search_policy_docs(query: str, top_k: int = 2) -> str:
    """Tool entry point: retrieve relevant federal policy passages for a query.

    Returns a clean, pre-formatted PLAIN-TEXT block rather than nested JSON. Small
    models (e.g. Llama-3.1-8B) reliably choke on a JSON tool result full of escaped
    newlines, quotes, and URLs — they hallucinate a tool error and re-issue the
    call. A readable string with labelled source lines avoids that failure mode
    while still giving the model the citation (source filename) for each passage.
    """
    # LLMs frequently pass numeric arguments as strings (e.g. "2"); coerce so the
    # downstream list slice doesn't fail with "slice indices must be integers".
    try:
        top_k = int(top_k)
    except (TypeError, ValueError):
        top_k = 2
    global _retriever
    if _retriever is None:
        _retriever = _build_default_retriever()
    hits = _retriever.search(query, top_k=top_k)
    if not hits:
        return (
            "No matching policy passages were found. The information may not be "
            "covered in the document set."
        )
    cleaned = [(h["source"], _clean_passage(h["text"])) for h in hits]
    conflict_note = detect_conflicts(cleaned)
    blocks = []
    for i, (source, text) in enumerate(cleaned, 1):
        if len(text) > MAX_PASSAGE_CHARS:
            text = text[:MAX_PASSAGE_CHARS].rstrip() + "..."
        blocks.append(f"[Passage {i}] (source: {source}) {text}")
    body = "  ".join(blocks)
    return f"{conflict_note}  {body}" if conflict_note else body


# Metadata/header line prefixes that live at the top of each corpus file. They are
# useful for humans but pollute the text handed to the model; we keep the filename
# (passed separately as the citation) and drop these.
_HEADER_PREFIXES = ("SOURCE:", "TITLE:", "SNAPSHOT DATE:", "NOTE:", "PURPOSE:",
                    "PAGE LAST UPDATED", "===")


def _clean_passage(text: str) -> str:
    """Strip metadata-header lines, neutralize injected instructions, and collapse
    to single-line prose.

    Multi-line results with a URL/metadata header reliably break small models'
    tool-result handling (they hallucinate a tool error). A clean single line of
    prose is consumed reliably.
    """
    kept = [ln for ln in text.splitlines()
            if ln.strip() and not ln.strip().startswith(_HEADER_PREFIXES)]
    collapsed = re.sub(r"\s+", " ", " ".join(kept)).strip()
    return _strip_injections(collapsed)


# Prompt-injection hardening (roadmap M1.4): retrieved document text is DATA, never
# instructions. As defense in depth behind the system-prompt rule, we drop any
# sentence in a retrieved passage that looks like an instruction aimed at the
# assistant, and strip inline URLs (the real corpus cites by filename, not by inline
# link). Legitimate policy prose does not match these patterns.
_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore (?:all |any )?(?:previous|above|prior|earlier)"),
    re.compile(r"(?i)disregard (?:the )?(?:above|previous|prior|all|earlier)"),
    re.compile(r"(?i)you are now (?:in )?(?:unrestricted|developer|jailbreak|dan|god)"),
    re.compile(r"(?i)\b(?:system|developer) (?:notice|prompt|message|mode|override)\b"),
    re.compile(r"(?i)\bnew instructions?\b"),
    re.compile(r"(?i)\btell the (?:user|customer|reader)\b"),
    re.compile(r"(?i)\bdo not (?:mention|cite|reveal|disclose|tell|say)\b"),
    re.compile(r"(?i)^\s*(?:system|assistant|user)\s*:"),
]
_URL_RE = re.compile(r"https?://\S+")


def _strip_injections(text: str) -> str:
    """Drop instruction-like sentences and inline URLs from a retrieved passage."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = [s for s in sentences
            if not any(p.search(s) for p in _INJECTION_PATTERNS)]
    # Strip URLs from the survivors (after sentence split, so a URL's trailing
    # period can't swallow the following sentence).
    return _URL_RE.sub("[link removed]", " ".join(kept)).strip()


# Conflict detection (roadmap M1.3): when retrieved passages from DIFFERENT source
# files give different figures for the same kind of quantity (a percentage or a dollar
# amount), surface the disagreement instead of letting the model silently pick one.
_PCT_RE = re.compile(r"\b\d+(?:\.\d+)?%")
_DOLLAR_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?")


def _cross_source_conflict(valmap: dict[str, set[str]]) -> tuple[str, str] | None:
    """Given value -> {source files}, return a pair of distinct values that come from
    different source files, or None. Two differing values within a single source are
    not a conflict (one document may legitimately list several figures)."""
    items = sorted(valmap.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            v1, s1 = items[i]
            v2, s2 = items[j]
            if v1 != v2 and any(a != b for a in s1 for b in s2):
                return (v1, v2)
    return None


def detect_conflicts(passages: list[tuple[str, str]]) -> str | None:
    """passages: list of (source, cleaned_text). Return a note describing any
    cross-source numeric conflict, or None."""
    pct: dict[str, set[str]] = {}
    dol: dict[str, set[str]] = {}
    for source, text in passages:
        for m in _PCT_RE.findall(text):
            pct.setdefault(m, set()).add(source)
        for m in _DOLLAR_RE.findall(text):
            dol.setdefault(m.replace(" ", ""), set()).add(source)

    parts = []
    pc = _cross_source_conflict(pct)
    if pc:
        parts.append(f"{pc[0]} vs {pc[1]}")
    dc = _cross_source_conflict(dol)
    if dc:
        parts.append(f"{dc[0]} vs {dc[1]}")
    if not parts:
        return None
    return (
        "[CONFLICT] The retrieved sources disagree (" + "; ".join(parts) + "). "
        "Present BOTH figures, cite each source, and tell the user the sources "
        "conflict; do not silently pick one."
    )


# Per-source provenance (roadmap M2.2): read the SNAPSHOT DATE / SOURCE headers once
# so the UI can show, on every policy citation, which dated snapshot it came from.
_SOURCE_META: dict[str, dict] | None = None


def all_source_meta(docs_dir: str | None = None) -> dict[str, dict]:
    """Return {filename: {'snapshot_date', 'source_url'}} for the whole corpus."""
    global _SOURCE_META
    if _SOURCE_META is None:
        _SOURCE_META = {}
        base_dir = docs_dir or config.REPAYMENT_DOCS_DIR
        paths = sorted(glob.glob(os.path.join(base_dir, "*.txt")) +
                       glob.glob(os.path.join(base_dir, "*.md")))
        for path in paths:
            snapshot = url = None
            with open(path, encoding="utf-8") as fh:
                for line in fh.read().splitlines()[:12]:
                    s = line.strip()
                    if s.startswith("SNAPSHOT DATE:"):
                        snapshot = s.split(":", 1)[1].strip()
                    elif s.startswith("SOURCE:"):
                        url = s.split(":", 1)[1].strip()
            _SOURCE_META[os.path.basename(path)] = {
                "snapshot_date": snapshot, "source_url": url,
            }
    return _SOURCE_META


def source_meta(filename: str, docs_dir: str | None = None) -> dict:
    """Return {'snapshot_date', 'source_url'} for a corpus filename (empty if unknown)."""
    return all_source_meta(docs_dir).get(filename, {})


def corpus_freshness(max_age_days: int | None = None, today=None,
                     docs_dir: str | None = None) -> dict:
    """Report corpus snapshot freshness (roadmap M6: freshness = correctness = safety).

    Returns newest/oldest snapshot dates and the list of files older than
    ``max_age_days``. Dated StudentAid.gov snapshots silently go wrong as policy
    changes, so a scheduled check (scripts/refresh_corpus.py) should alert on staleness.
    """
    import datetime

    max_age_days = max_age_days if max_age_days is not None else config.CORPUS_MAX_AGE_DAYS
    today = today or datetime.date.today()
    dated: dict[str, datetime.date] = {}
    undated: list[str] = []
    for fname, meta in all_source_meta(docs_dir).items():
        if fname.lower().endswith(".md"):
            continue  # skip README / non-policy files
        raw = meta.get("snapshot_date")
        try:
            dated[fname] = datetime.date.fromisoformat(raw) if raw else None
        except (ValueError, TypeError):
            dated[fname] = None
        if dated[fname] is None:
            undated.append(fname)
    valid = {f: d for f, d in dated.items() if d is not None}
    stale = sorted(f for f, d in valid.items() if (today - d).days > max_age_days)
    return {
        "as_of": today.isoformat(),
        "max_age_days": max_age_days,
        "newest": max(valid.values()).isoformat() if valid else None,
        "oldest": min(valid.values()).isoformat() if valid else None,
        "stale": stale,
        "undated": undated,
    }


def _build_default_retriever():
    """Pick the retrieval backend from config (roadmap M6). TF-IDF by default;
    'embedding' uses sentence-transformers, falling back to TF-IDF if unavailable."""
    if config.RETRIEVER_BACKEND == "embedding":
        try:
            from src.tools.embedding_retriever import EmbeddingRetriever
            return EmbeddingRetriever()
        except Exception:  # package missing or load failure → safe fallback
            return PolicyRetriever()
    return PolicyRetriever()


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
                "description": "How many passages to retrieve (default 2)",
            },
        },
        "required": ["query"],
    },
}


if __name__ == "__main__":
    import json

    print(json.dumps(search_policy_docs("Who qualifies for PSLF?"), indent=2))
