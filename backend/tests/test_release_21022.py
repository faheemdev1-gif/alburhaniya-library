"""Regression tests for 2.10.22: question routing, hamza seats, bounded hybrid, semantic blend."""
from unittest.mock import patch

from app.services import library_db as db
from app.services import semantic_search
from app.services.question_intent import is_question
from app.services.spelling_search import variants


def test_interrogative_anywhere_or_question_mark_routes_to_question_pipeline():
    assert is_question("عند الدعاء في المسجد النبوي هل يستقبل الزائر القبلة أم قبر النبي؟")
    assert is_question("أخي أساء إلي فكيف أضبط لساني عند الرد عليه؟")
    assert is_question("انقطعت عن ورد الاسم، فمن أين أستأنف؟")
    for phrase in ("شراب الوصل", "الا ان اولياء الله", "روبوتات بنفسجية تطبخ في الفضاء",
                   "المريد الصادق", "هل"):
        assert not is_question(phrase), phrase
    # Urdu questions keep their own gloss route.
    assert not is_question("ذکر کے معنی کیا ہیں")


def test_hamza_seat_spellings_are_discovered():
    forms = variants("يكون مسؤولا عن شؤون الاطفال", db)
    assert any("مسئولا" in form and "شئون" in form for form in forms)
    assert variants("مسؤولية المريد", db) == ["مسؤولية المريد", "مسئولية المريد"]


def test_hybrid_bounds_its_discovery_candidates():
    caps = []
    original = db.search

    def spy(**kwargs):
        caps.append((kwargs.get("search_mode"), kwargs.get("_candidate_cap")))
        return original(**kwargs)

    with patch.object(db, "search", side_effect=spy):
        db.hybrid_search(queries=["عند الدعاء في المسجد النبوي يستقبل الزائر القبلة"],
                         limit=5, offset=0, ranking="primary_first", whole_word=True)
    assert ("exact_phrase", None) in caps
    assert all(cap for mode, cap in caps if mode != "exact_phrase")


def test_candidate_cap_limits_validated_pages():
    rows = db.search(queries=["الله"], search_mode="all_words", limit=10_000,
                     diversify_books=False, _candidate_cap=40)
    assert 0 < len(rows) <= 40


def _q(book, seq):
    return {"book_id": book, "seq": seq, "match_type": "reformulated", "score": 0.9,
            "source_tier": 1, "match_id": f"{book}-p{seq}-c0", "question_relevance": "relation_candidate"}


def _s(book, seq):
    return {"book_id": book, "seq": seq, "match_type": "semantic", "score": 0.5,
            "source_tier": 1, "match_id": f"{book}-p{seq}-c0"}


def _supplement(rows, extra, query, **kw):
    from app.mcp_server import _supplement_question_rows
    with patch.object(semantic_search, "semantic_available", return_value=True), \
         patch.object(semantic_search, "auto_search", return_value=extra):
        return _supplement_question_rows(rows, [query], limit=kw.pop("limit", 5), offset=0, **kw)


def test_question_answers_and_semantic_neighbours_alternate():
    rows = [_q("b07", 1), _q("b07", 2), _q("b07", 3)]
    extra = [_s("b11", 36), _s("b13", 9)]
    merged = _supplement(rows, extra, "ما الذي أدخل الأبدال الجنة؟")
    assert [(r["book_id"], r["seq"]) for r in merged] == [
        ("b07", 1), ("b11", 36), ("b07", 2), ("b13", 9), ("b07", 3)]
    assert [r["rank"] for r in merged] == [1, 2, 3, 4, 5]


def test_arabic_abstention_is_not_filled_but_urdu_gap_is():
    extra = [_s("b11", 36)]
    assert _supplement([], extra, "ما حكم استعمال الهاتف في الصلاة") == []
    assert _supplement([], extra, "ابدال جنت میں کس وجہ سے داخل ہوئے؟")[0]["seq"] == 36


def test_unglossed_urdu_question_lets_vectors_lead():
    merged = _supplement([_q("b07", 1)], [_s("b11", 36)], "ابدال جنت میں کس وجہ سے داخل ہوئے؟",
                         semantic_first=True)
    assert [r["match_type"] for r in merged] == ["semantic", "reformulated"]


def test_weak_negative_fixture_still_abstains_with_vectors_available():
    from app.mcp_server import search_library
    with patch.object(semantic_search, "semantic_available", return_value=True), \
         patch.object(semantic_search, "auto_search", return_value=[_s("b01", 104)]):
        result = search_library(query="ما حكم استعمال الهاتف في الصلاة", limit=5)
    assert result["returned_count"] == 0


def test_pages_found_by_both_methods_lead():
    rows = [_q("b07", 1), _q("b07", 2), _q("b39", 94)]
    extra = [_s("b39", 94), _s("b11", 36)]
    merged = _supplement(rows, extra, "هل يصدق اسم التائب على من يستغفر بلسانه فقط؟")
    assert [(r["book_id"], r["seq"]) for r in merged][:3] == [("b39", 94), ("b11", 36), ("b07", 1)]
