"""Local, filter-aware semantic retrieval over memory-mapped E5 vectors."""
from __future__ import annotations

import json
import hashlib
import os
from functools import lru_cache
from html import escape as _esc
from typing import Iterable

import numpy as np

from app.core.arabic_utils import normalize_arabic, normalized_tokens
from app.core.config import get_settings


def _setting(name: str, default):
    return getattr(get_settings(), name, default)


@lru_cache(maxsize=1)
def _load_index() -> tuple[np.ndarray, dict]:
    vectors_path = _setting("semantic_embeddings_path", "semantic_embeddings.npy")
    manifest_path = _setting("semantic_manifest_path", "semantic_manifest.json")
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    vectors = np.load(vectors_path, mmap_mode="r")
    if vectors.ndim != 2:
        raise RuntimeError("semantic embedding matrix must be two-dimensional")
    if int(manifest.get("chunk_count", -1)) != vectors.shape[0]:
        raise RuntimeError("semantic manifest chunk_count does not match vectors")
    if int(manifest.get("dimensions", -1)) != vectors.shape[1]:
        raise RuntimeError("semantic manifest dimensions do not match vectors")
    return vectors, manifest


def semantic_available() -> bool:
    if not _setting("enable_local_semantic_search", False):
        return False
    vectors_path = _setting("semantic_embeddings_path", "semantic_embeddings.npy")
    manifest_path = _setting("semantic_manifest_path", "semantic_manifest.json")
    if not (os.path.exists(vectors_path) and os.path.exists(manifest_path)):
        return False
    try:
        from app.services import library_db as db
        row = db._connection().execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='semantic_chunks'"
        ).fetchone()
        if not row or not any(column[1] == "evidence_scope" for column in db._connection().execute("PRAGMA table_info(semantic_chunks)")):
            return False
        vectors, manifest = _load_index()
        path = os.path.abspath(_setting("library_db_path", "library.db"))
        stat = os.stat(path)
        corpus_hash, chunk_count = _semantic_corpus_identity(path, stat.st_mtime_ns, stat.st_size)
        if manifest.get("corpus_sha256") != corpus_hash or chunk_count != vectors.shape[0]:
            return False
        from app.services.embeddings import get_embedding_service
        service = get_embedding_service(manifest["model"], manifest.get("model_revision"))
        service._load()
        return True
    except Exception:
        return False


@lru_cache(maxsize=2)
def _semantic_corpus_identity(path, mtime_ns, size):
    """Reject vectors from a different corpus before loading a query model."""
    from app.services import library_db as db
    digest = hashlib.sha256()
    for book, seq, text in db._connection().execute(
            "SELECT book_id,seq,text FROM pages ORDER BY book_id,seq"):
        digest.update(book.encode("utf-8"))
        digest.update(str(seq).encode("ascii"))
        digest.update(text.encode("utf-8"))
    count = db._connection().execute("SELECT COUNT(*) FROM semantic_chunks").fetchone()[0]
    return digest.hexdigest(), count


def _top_indices(scores: np.ndarray, limit: int) -> np.ndarray:
    """Descending top-k indices, including safe handling for small filters."""
    count = int(scores.shape[0])
    k = min(max(0, int(limit)), count)
    if k == 0:
        return np.empty(0, dtype=np.int64)
    if k == count:
        return np.argsort(scores)[::-1]
    selected = np.argpartition(scores, count - k)[count - k:]
    return selected[np.argsort(scores[selected])[::-1]]


def _optional_field(row, key: str):
    """Read optional metadata from sqlite rows or test dictionaries."""
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


def _candidate_rows(
    *, book_ids: list[str] | None, source_code: str | None,
    page_from: int | None, page_to: int | None, qasida_number: int | None,
    min_tier: int | None = None,
    indices_only: bool = False, vector_indices: list[int] | None = None,
) -> list:
    from app.services import library_db as db

    from app.core.evidence_blocks import INCLUDE_TOC
    where = ["c.evidence_scope IN ('body','navigation')" if INCLUDE_TOC.get()
             else "c.evidence_scope = 'body'"]
    params = []
    if book_ids:
        where.append("c.book_id IN (" + ",".join("?" for _ in book_ids) + ")")
        params.extend(book_ids)
    else:
        where.append("b.searchable_by_default = 1")
    if source_code:
        where.append("b.source_code = ?")
        params.append(source_code)
    if min_tier is not None:
        where.append("b.source_tier <= ?")
        params.append(int(min_tier))
    if page_from is not None:
        where.append("c.seq >= ?")
        params.append(page_from)
    if page_to is not None:
        where.append("c.seq <= ?")
        params.append(page_to)
    if qasida_number is not None:
        where.append("c.qasida_number = ?")
        params.append(qasida_number)
    if vector_indices is not None:
        if not vector_indices:
            return []
        where.append("c.vector_index IN (" + ",".join("?" for _ in vector_indices) + ")")
        params.extend(vector_indices)
    clause = " WHERE " + " AND ".join(where) if where else ""
    projection = "c.vector_index" if indices_only else """c.*, b.title AS book_title, b.source_grade, b.source_code,
                    b.source_author, b.compiler, b.authorship_mode,
                    b.attribution_confidence, b.provenance_status,
                    b.canonical_book_id, b.edition_relation,
                    b.searchable_by_default"""
    return db._connection().execute(
        "SELECT " + projection + """ FROM semantic_chunks c
             JOIN books b ON b.book_id = c.book_id""" + clause +
        " ORDER BY c.vector_index",
        params,
    ).fetchall()


def semantic_search(
    query: str,
    *,
    book_ids: list[str] | None = None,
    source_code: str | None = None,
    page_from: int | None = None,
    page_to: int | None = None,
    qasida_number: int | None = None,
    limit: int = 40,
    context_chars: int = 60,
    min_score: float | None = None,
    min_tier: int | None = None,
) -> list[dict]:
    """Return filtered semantic candidates as normal library search rows."""
    if not semantic_available():
        return []
    vectors, manifest = _load_index()
    model_name = str(manifest["model"])
    from app.services.embeddings import get_embedding_service

    # Arabic normalization folds Urdu bari ye and Farsi ye. Preserve their
    # spelling for the multilingual encoder while retaining Arabic behavior.
    model_query = (query.strip() if any(c in query for c in "ےیٹڈڑںھہپچگژ")
                   else normalize_arabic(query, aggressive=False).strip())
    query_vector = np.asarray(
        get_embedding_service(model_name, manifest.get("model_revision")).embed_query(model_query),
        dtype=np.float32,
    )
    if query_vector.shape != (vectors.shape[1],):
        raise RuntimeError("query embedding dimensions do not match semantic index")

    scope = dict(
        book_ids=book_ids, source_code=source_code,
        page_from=page_from, page_to=page_to, qasida_number=qasida_number,
        min_tier=min_tier,
    )
    rows = _candidate_rows(**scope, indices_only=True)
    if not rows:
        return []
    vector_indices = np.fromiter(
        (int(row["vector_index"]) for row in rows), dtype=np.int64
    )
    # A broad scope otherwise copies nearly the entire memory-mapped matrix.
    if len(vector_indices) > vectors.shape[0] // 2:
        scores = (vectors @ query_vector)[vector_indices]
    else:
        scores = vectors[vector_indices] @ query_vector
    threshold = (
        float(min_score) if min_score is not None
        else float(_setting("semantic_min_score", 0.0))
    )
    selected = [int(i) for i in _top_indices(scores, limit) if scores[i] >= threshold]
    selected_indices = [int(vector_indices[i]) for i in selected]
    metadata = {row["vector_index"]: row for row in
                _candidate_rows(**scope, vector_indices=selected_indices)}
    results = []
    excerpt_chars = max(40, min(int(context_chars), 300)) * 2
    for rank, local_index in enumerate(selected, start=1):
        raw_score = float(scores[local_index])
        row = metadata[int(vector_indices[local_index])]
        text = row["text"]
        snippet = _esc(text[:excerpt_chars])
        if len(text) > excerpt_chars:
            snippet += "…"
        bounded_score = max(0.0, min(1.0, raw_score))
        result = {
            "book_id": row["book_id"], "book_title": row["book_title"],
            "source_grade": row["source_grade"], "source_code": row["source_code"],
            "source_tier": row["source_tier"], "seq": row["seq"],
            "source_author": _optional_field(row, "source_author"),
            "compiler": _optional_field(row, "compiler"),
            "authorship_mode": _optional_field(row, "authorship_mode") or "unresolved",
            "attribution_confidence": _optional_field(row, "attribution_confidence") or "unverified",
            "provenance_status": _optional_field(row, "provenance_status") or "needs_review",
            "canonical_book_id": _optional_field(row, "canonical_book_id") or row["book_id"],
            "edition_relation": _optional_field(row, "edition_relation") or "canonical",
            "searchable_by_default": (
                True if _optional_field(row, "searchable_by_default") is None
                else bool(_optional_field(row, "searchable_by_default"))
            ),
            "page_number": row["seq"],
            "page_label": (f"الصفحة {row['printed_page']}" if row["printed_page"]
                           else f"المقطع {row['seq']}"),
            "printed_page": row["printed_page"],
            "citation_label": row["citation_label"],
            "qasida_number": row["qasida_number"],
            "qasida_title": row["qasida_title"],
            "qasida_bayt_count": _optional_field(row, "qasida_bayt_count"),
            "bayt_from": row["bayt_from"], "bayt_to": row["bayt_to"],
            "page_bayt_from": row["bayt_from"],
            "page_bayt_to": row["bayt_to"],
            "bayt_range_scope": "page" if row["bayt_from"] is not None else None,
            "snippet": snippet, "match_id": row["chunk_id"],
            "match_type": "semantic", "score": round(bounded_score, 6),
            "score_kind": "semantic_cosine", "rank": rank,
            "semantic_score": round(raw_score, 6),
            "citation_verified": False, "verification_required": True,
            # Internal: full chunk text for the lexical-anchor gate in
            # auto_search.  Removed before any response is built.
            "_anchor_text": text,
        }
        start, end = _optional_field(row, "start_char"), _optional_field(row, "end_char")
        if start is not None and end is not None:
            result["evidence_span"] = {"start": start, "end": end}
        if row["book_id"] == "b14" and row["qasida_number"] is not None:
            result["container_id"] = f"b14-q{int(row['qasida_number']):03d}"
        results.append(result)
    return results


def _coverage(query: str, text: str) -> float:
    terms = normalized_tokens(query, drop_stopwords=True)
    if not terms:
        return 0.0
    normalized = normalize_arabic(text, aggressive=True)
    return sum(1 for term in terms if term in normalized) / len(terms)


# Verified literal evidence first, then word-form discovery, then semantic
# neighbours.  Semantic hits only fill slots that lexical evidence leaves open.
_FUSION_TIER = {"exact": 0, "terms": 1, "lexeme": 2, "hybrid": 2}


def combine_candidates(
    query: str,
    lexical_groups: Iterable[tuple[str, list[dict]]],
    semantic_rows: list[dict],
) -> list[dict]:
    """Fuse page-level candidates while keeping semantic-only hits unverified."""
    candidates: dict[tuple[str, int], dict] = {}
    lexical_priority = {"exact": 3, "terms": 2, "lexeme": 1, "hybrid": 1}

    for match_type, rows in lexical_groups:
        for row in rows:
            key = (row["book_id"], row["seq"])
            item = candidates.setdefault(key, {
                "row": row, "lexical_score": 0.0, "semantic_score": 0.0,
                "exact": False, "lexical": False,
            })
            if not item["lexical"] or lexical_priority.get(match_type, 0) > lexical_priority.get(
                item["row"].get("match_type"), 0
            ):
                item["row"] = row
                # Score of the strongest evidence kind, not a max across kinds:
                # BM25 and proximity scores are not on one scale.  A common
                # exact hit may legitimately score 0.0 and is still lexical.
                item["lexical_score"] = float(row["score"])
                item["lexical"] = True
            item["exact"] = item["exact"] or match_type == "exact"

    for row in semantic_rows:
        key = (row["book_id"], row["seq"])
        item = candidates.setdefault(key, {
            "row": row, "lexical_score": 0.0, "semantic_score": 0.0,
            "exact": False, "lexical": False,
        })
        if float(row["semantic_score"]) > item["semantic_score"]:
            item["semantic_score"] = float(row["semantic_score"])
            if not item["lexical"]:
                item["row"] = row

    ranked = []
    for item in candidates.values():
        row = dict(item["row"])
        quality = _coverage(query, row.get("snippet", ""))
        semantic = item["semantic_score"]
        lexical = item["lexical_score"]
        if item["lexical"]:
            # A lexical hit keeps its own evidence score and score_kind, so
            # default mode orders exact hits exactly as match_mode="exact"
            # does (including primary_first).  Semantic similarity is reported
            # alongside but cannot demote a literal page below commentary
            # that merely sits closer in embedding space.
            final = lexical
        else:
            final = 0.55 * semantic + 0.10 * quality
        row["_combined_score"] = max(0.0, final)
        row["_fusion_tier"] = _FUSION_TIER.get(row.get("match_type"), 3)
        if semantic:
            row["semantic_score"] = round(semantic, 6)
        if row.get("match_type") != "semantic":
            literal_support = row.get("match_type") in {"exact", "terms"}
            row["citation_verified"] = literal_support
            row["verification_required"] = not literal_support
        ranked.append(row)

    ranked.sort(key=lambda row: (
        row["_fusion_tier"], -row["_combined_score"], row["source_tier"],
        row["book_id"], row["seq"],
    ))
    for row in ranked:
        row["score"] = round(min(1.0, row.pop("_combined_score")), 6)
        if row["_fusion_tier"] == 3:
            row["score_kind"] = "auto_fusion"
    return ranked


# Per-request record of the semantic gate, reported with detail=full.
from contextvars import ContextVar
LAST_SEMANTIC_FILTER: ContextVar[dict | None] = ContextVar("last_semantic_filter", default=None)


def _anchored_semantic_rows(
    query: str, rows: list[dict], *, phrase_attested: bool = False,
) -> tuple[list[dict], dict]:
    """Keep semantic-only rows that mention enough corpus-attested query words.

    A semantic neighbour that shares none (or, for Arabic multi-word queries,
    too few) of the query's attested words is unrelated text that merely sits
    close in embedding space: an absent topic must abstain, not return filler.
    When the whole phrase occurs verbatim in the books (التوبة النصوح), the
    topic is attested and one shared word is enough for a neighbour.
    """
    from app.core.query_terms import anchor_hits, semantic_gate
    terms, need, applies = semantic_gate(query)
    if applies and phrase_attested and need != float("inf"):
        need = min(need, 1)
    if not applies:
        return rows, {"gate": "not_applicable_non_arabic_script",
                      "semantic_candidates": len(rows), "semantic_rejected": 0}
    kept = []
    for row in rows:
        row["_anchor_hits"] = anchor_hits(terms, row.get("_anchor_text") or row.get("snippet", ""))
        if row["_anchor_hits"] >= need:
            kept.append(row)
    report = {
        "gate": "lexical_anchor",
        "anchor_terms": list(terms),
        "required_anchors": None if need == float("inf") else int(need),
        "semantic_candidates": len(rows),
        "semantic_rejected": len(rows) - len(kept),
    }
    return kept, report


def auto_search(**kwargs) -> list[dict]:
    """Exact + terms + lexeme + semantic candidate union and reranking.

    Ordering contract (2.10.21):
    1. verified exact hits, then terms hits, then lexeme/word-form hits, each
       group ordered by the requested ranking (primary_first by default);
    2. semantic-only neighbours only after every lexical hit, and only when
       they pass the lexical-anchor gate.  If nothing passes and no lexical
       evidence exists the function returns [] so the caller can report
       "no relevant evidence" instead of plausible-looking filler.
    """
    from app.services import library_db as db

    raw_queries = kwargs.get("queries") or ([kwargs.get("query")] if kwargs.get("query") else [])
    combined_query = " ".join(q for q in raw_queries if q)
    limit = int(kwargs.get("limit", 10))
    offset = int(kwargs.get("offset", 0))
    audit = bool(kwargs.pop("_audit_exact", False))
    # 2.10.24: a second reading of the same question (the Arabic rendering of
    # an Urdu question) only needs its vector neighbours; the question
    # pipeline has already run the lexical routes for it.
    vector_only = bool(kwargs.pop("_vector_only", False))
    pool = min(max((offset + limit) * 6, 40), 200)
    base = dict(kwargs)
    base.update(limit=pool, offset=0, diversify_books=False)
    base.pop("min_score", None)

    groups = []
    for match_type, mode in (() if vector_only else (("exact", "exact_phrase"), ("terms", "all_words"))):
        call = dict(base, search_mode=mode)
        if audit and match_type == "exact":
            # Record the exact component's candidates for retrieval_completeness.
            call["_audit_candidates"] = True
        groups.append((match_type, db.search(**call)))
    if not vector_only and len(normalized_tokens(combined_query)) == 1:
        groups.append(("lexeme", db.search(**dict(base, search_mode="lexeme"))))

    semantic_rows = semantic_search(
        combined_query,
        book_ids=kwargs.get("book_ids"), source_code=kwargs.get("source_code"),
        page_from=kwargs.get("page_from"), page_to=kwargs.get("page_to"),
        qasida_number=kwargs.get("qasida_number"), limit=pool,
        min_tier=kwargs.get("min_tier"),
        context_chars=kwargs.get("context_chars", 60),
        min_score=None,
    )
    rows = combine_candidates(combined_query, groups, semantic_rows)
    lexical = [row for row in rows if row["_fusion_tier"] < 3]
    semantic_only, report = _anchored_semantic_rows(
        combined_query, [row for row in rows if row["_fusion_tier"] == 3],
        phrase_attested=bool(groups and groups[0][1]))
    LAST_SEMANTIC_FILTER.set(report)

    ranking = kwargs.get("ranking")
    if ranking in {"book_order", "chronological"}:
        rows = sorted(lexical + semantic_only, key=lambda row: (row["book_id"], row["seq"]))
    else:
        key = db.primary_first_sort_key if ranking == "primary_first" else (
            lambda row: (-row["score"], row["source_tier"], row["book_id"], row["seq"]))
        lexical.sort(key=lambda row: (row["_fusion_tier"], key(row)))
        # Neighbours sharing more of the query's words come first.
        semantic_only.sort(key=lambda row: (-row.get("_anchor_hits", 0), key(row)))
        rows = lexical + semantic_only

    if kwargs.get("diversify_books", True) and not (
        kwargs.get("book_ids") and len(kwargs["book_ids"]) == 1
    ):
        max_per_book = max(1, int(kwargs.get("max_per_book", 2)))
        counts, diversified = {}, []
        for row in rows:
            count = counts.get(row["book_id"], 0)
            if count < max_per_book:
                diversified.append(row)
                counts[row["book_id"]] = count + 1
        rows = diversified
    requested_min = max(0.0, min(float(kwargs.get("min_score") or 0.0), 1.0))
    if requested_min > 0.0:
        rows = [row for row in rows if row["score"] >= requested_min]
    for row in rows:
        row.pop("_fusion_tier", None)
        row.pop("_anchor_text", None)
        row.pop("_anchor_hits", None)
    page = rows[offset: offset + limit]
    for rank, row in enumerate(page, start=offset + 1):
        row["rank"] = rank
    return page
