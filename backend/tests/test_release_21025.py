"""Regression tests for 2.10.25: fast, spelling-aware empty exact searches; concurrent vectors."""
from concurrent.futures import Future
from unittest.mock import patch

from app.mcp_server import search_library
from app.services import library_db as db
from app.services import semantic_search


def _diagnostics(query, mode="exact"):
    result = search_library(query=query, match_mode=mode, limit=5, detail="full")
    assert result["returned_count"] == 0
    return result["diagnostics"]


def test_exact_miss_points_to_the_books_hamza_spelling():
    diag = _diagnostics("الا ان اولياء الله")
    assert diag["empty_stage"] == "spelling_variant"
    retry = diag["verified_retry"]
    assert retry["query"] == "ألا إن أولياء الله" and retry["match_mode"] == "exact"
    assert "do not infer corpus absence" in diag["message"]
    assert search_library(query=retry["query"], match_mode="exact", limit=3)["results"]


def test_exact_miss_points_to_the_books_hamza_seat_spelling():
    retry = _diagnostics("يكون مسؤولا عن شؤون الاطفال")["verified_retry"]
    assert "مسئولا" in retry["query"] and "شئون" in retry["query"]
    assert search_library(query=retry["query"], match_mode="exact", limit=3)["results"]


def test_common_words_skip_the_live_census():
    original = db.search_stats

    def guarded(queries, **kwargs):
        assert "الله" not in queries, "live census of a very common word"
        return original(queries, **kwargs)

    with patch.object(db, "search_stats", side_effect=guarded):
        diag = db.zero_result_diagnostics(["ززززز الله"], attempted_modes=["exact"])
    common = [item for item in diag["per_term"] if item["term"] == "الله"]
    assert common and common[0]["frequency_scope"] == "whole_corpus_precomputed_not_scoped_census"


def test_supplement_uses_the_precomputed_vector_neighbours():
    from app.mcp_server import _supplement_question_rows
    future = Future()
    future.set_result(([{"book_id": "b11", "seq": 36, "match_type": "semantic", "score": 0.5,
                         "source_tier": 1, "match_id": "b11-p36-c0"}], {"gate": "lexical_anchor"}))
    rows = [{"book_id": "b07", "seq": 1, "match_type": "reformulated", "score": 0.9,
             "source_tier": 1, "match_id": "b07-p1-c0"}]
    with patch.object(semantic_search, "semantic_available", return_value=True), \
         patch.object(semantic_search, "auto_search", side_effect=AssertionError("recomputed")):
        merged = _supplement_question_rows(rows, ["ما الذي أدخل الأبدال الجنة؟"], limit=5, offset=0,
                                           vector_future=future)
    assert [(r["book_id"], r["seq"]) for r in merged] == [("b07", 1), ("b11", 36)]
    assert semantic_search.LAST_SEMANTIC_FILTER.get() == {"gate": "lexical_anchor"}
