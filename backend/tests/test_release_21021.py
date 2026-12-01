"""Regression tests for 2.10.21 (evaluation of 2026-11-26 and the Dīwān divider report)."""
import math
import re
from unittest.mock import patch

import pytest

from app.core.duplicates import detect_duplicate_pages
from app.core.footnotes import footnote_boundary, has_footnotes, without_footnotes
from app.core.query_terms import (
    anchor_hits, attested_terms, required_anchors, semantic_gate, urdu_search_terms,
)
from app.services import library_db as db
from app.services import semantic_search
from app.services.compact_response import slim_response


# ---------------------------------------------------------------- footnotes

ORNAMENT = "**---***---**"


def test_diwan_ornament_is_not_a_footnote_separator():
    text = "١٦ - بيت أول\n\n" + ORNAMENT + "\n\n١٧ - بيت بعد الزخرفة"
    assert footnote_boundary(text) is None
    assert without_footnotes(text) == text


def test_real_footnote_rules_are_still_detected():
    underscore = "متن الكتاب\n" + "_" * 12 + "\n(1) حاشية"
    dashes = "متن الكتاب\n" + "-" * 12 + "\n(1) حاشية"
    assert footnote_boundary(underscore) == underscore.index("_")
    assert footnote_boundary(dashes) == dashes.index("-")
    assert has_footnotes(underscore) and has_footnotes(dashes)
    assert without_footnotes(dashes) == "متن الكتاب"


def test_dash_rule_before_qasida_reference_is_not_a_footnote():
    text = "شرح البيت\n" + "-" * 12 + "\n12 ق شرح متصل"
    assert footnote_boundary(text) is None


def _plain(text):
    return re.sub(r"[ً-ْٰـ]", "", text)


def test_every_bayt_after_a_diwan_ornament_is_searchable():
    pages = db._connection().execute(
        "SELECT id, seq FROM pages WHERE book_id='b14' AND text LIKE '%**---%'").fetchall()
    assert pages, "fixture expects Dīwān pages with the ornament"
    checked = 0
    for page_id, seq in pages:
        last = db._connection().execute(
            "SELECT text FROM bayts WHERE page_id=? ORDER BY start_char DESC LIMIT 1",
            (page_id,)).fetchone()
        if not last:
            continue
        first = re.sub(r"^\s*\d{1,3}\s*-\s*", "", last[0])
        words = re.findall(r"[ء-ي]+", _plain(first))
        phrase = " ".join(words[:4])
        found = db._matching_page_ids([phrase], book_ids=["b14"])
        assert ("b14", seq) in found, (seq, phrase)
        checked += 1
    assert checked >= 50


def test_true_footnote_page_keeps_footnote_content_type():
    page = db.get_page("b13", 97)
    assert "footnote" in page["content_types"]


# --------------------------------------------------------- repeated pages

def test_duplicate_detection_needs_a_run_and_extends_to_truncated_copy():
    body = [f"صفحة رقم {i} " + "نص " * 120 for i in range(6)]
    pages = [(1, body[0]), (2, body[1]), (3, body[2]), (4, body[3]),
             (5, body[0]), (6, body[1]), (7, body[2]), (8, body[3][:260]),
             (9, "صلاة " * 60), (10, "صلاة " * 60)]
    found = detect_duplicate_pages(pages)
    assert (5, 1, "identical") in found and (7, 3, "identical") in found
    assert (8, 4, "contained") in found
    # A single repeated page (a prayer printed twice) is left for human review.
    assert all(seq != 10 for seq, _, _ in found)


def test_b06_repeated_block_is_searched_once_but_still_citable():
    repeated = db.repeated_pages()
    assert repeated.get(("b06", 644)) == (503, "identical")
    assert repeated.get(("b06", 659)) == (518, "contained")
    assert not any(book != "b06" for book, _ in repeated)
    found = db._matching_page_ids(["يكون مسئولا عن شئون الاطفال"], book_ids=["b06"])
    assert ("b06", 503) in found and ("b06", 644) not in found
    page = db.get_page("b06", 644)
    assert page["repeated_source_page"]["duplicate_of"] == "b06-p503"


# ---------------------------------------------------------------- lexeme

def test_short_lexeme_does_not_match_kasra_or_fassara():
    pattern = db._pattern_for_query("سر", "lexeme")
    for false_friend in ("كَسْرَه", "كسره", "فسر"):
        assert not pattern.search(false_friend), false_friend
    for form in ("سره", "والسر", "بسره", "لسر", "كالسر", "السِّرِّ"):
        assert pattern.search(form), form


# ----------------------------------------------------- hamza and frames

def test_hamza_free_quranic_phrase_expands_past_the_variant_bound():
    from app.services.spelling_search import variants
    forms = variants("الا ان اولياء الله", db)
    assert "ألا إن أولياء الله" in forms
    assert len(forms) <= 128


def test_copula_question_parses_like_the_plain_frame():
    from app.services.query_language import language_plan
    assert language_plan("ما هي فائدة الذكر")["subject_phrase"] == "الذكر"
    assert language_plan("ما هو معنى المحبة")["subject_phrase"] == "المحبة"


# ----------------------------------------------------- query terms / Urdu

def test_urdu_terms_keep_only_corpus_words():
    assert attested_terms("مرید کو اپنے شیخ کے ساتھ کیسا ادب رکھنا چاہیے") == ("مريد", "شيخ", "ادب")
    assert attested_terms("کمپیوٹر") == ()
    assert urdu_search_terms("دل کی صفائی کیسے ہو") == ("تزكيه", "القلب")


def test_gate_requirements():
    assert required_anchors("روبوتات بنفسجية تطبخ في الفضاء") == math.inf
    assert required_anchors("شراب الوصل") == 2
    assert required_anchors("ذکر کے معنی کیا ہیں") == 1
    assert semantic_gate("heart purification by remembrance")[2] is False
    assert anchor_hits(("سر",), "كسره الله") == 0
    assert anchor_hits(("سر",), "وسره عظيم") == 1


def test_urdu_hybrid_searches_only_attested_words():
    seen = []
    original = db.search

    def spy(**kwargs):
        seen.append(tuple(kwargs.get("queries") or ()))
        return original(**kwargs)

    with patch.object(db, "search", side_effect=spy):
        db.hybrid_search(queries=["مرید کو اپنے شیخ کے ساتھ کیسا ادب رکھنا چاہیے"],
                         operator="OR", limit=3, offset=0, ranking="primary_first",
                         whole_word=True, context_chars=40)
    flattened = " ".join(" ".join(q) for q in seen)
    assert "اپنے" not in flattened and "چاہیے" not in flattened
    assert "شيخ" in flattened


def test_urdu_without_corpus_words_skips_hybrid():
    assert db.hybrid_search(queries=["کمپیوٹر کے بارے میں بتائیں"], limit=3) == []


# ------------------------------------------------------- semantic fusion

def _row(book, seq, match_type, score, text="", tier=2, source="secondary"):
    return {
        "book_id": book, "seq": seq, "match_type": match_type, "score": score,
        "source_tier": tier, "source_code": source, "snippet": text,
        "match_id": f"{book}-p{seq}-c0", "score_kind": "bm25_bounded",
    }


def _semantic(book, seq, text, score=0.9):
    row = _row(book, seq, "semantic", 0.0, text)
    row.update(semantic_score=score, citation_verified=False,
               verification_required=True, _anchor_text=text)
    return row


def _auto(query, lexical, semantic_rows, **kw):
    def fake_search(**kwargs):
        return [dict(r) for r in lexical.get(kwargs["search_mode"], [])]

    with patch.object(db, "search", side_effect=fake_search), \
         patch.object(semantic_search, "semantic_search", return_value=[dict(r) for r in semantic_rows]):
        return semantic_search.auto_search(query=query, queries=[query], limit=kw.pop("limit", 5),
                                           offset=0, ranking=kw.pop("ranking", "relevance"),
                                           diversify_books=False, **kw)


def test_exact_hits_come_before_any_semantic_neighbour():
    lexical = {"exact_phrase": [_row("b14", 3, "exact", 0.2, "شراب الوصل", tier=1, source="primary"),
                                _row("b23", 9, "exact", 0.1, "شراب الوصل")]}
    neighbours = [_semantic("b25", s, "شراب الوصل في الشرح", 0.99) for s in range(1, 6)]
    rows = _auto("شراب الوصل", lexical, neighbours)
    assert [r["match_type"] for r in rows[:2]] == ["exact", "exact"]
    assert rows[0]["book_id"] == "b14"
    assert all(r["match_type"] == "semantic" for r in rows[2:])


def test_unanchored_semantic_neighbours_abstain():
    neighbours = [_semantic("b07", s, "كلام عن الذكر والمحبة", 0.8) for s in range(1, 6)]
    assert _auto("روبوتات بنفسجية تطبخ في الفضاء", {}, neighbours) == []
    report = semantic_search.LAST_SEMANTIC_FILTER.get()
    assert report["semantic_rejected"] == 5 and report["required_anchors"] is None


def test_partially_anchored_arabic_neighbours_are_rejected():
    # One shared common word must not admit an unrelated passage.
    neighbours = [_semantic("b07", 1, "قدم المريد على الطريق", 0.9)]
    assert _auto("كرة القدم", {}, neighbours) == []


def test_attested_phrase_admits_neighbours_sharing_one_word():
    lexical = {"exact_phrase": [_row("b16", 55, "exact", 0.3, "التوبة النصوح")]}
    neighbours = [_semantic("b24", 1, "في التوبة وشروطها", 0.8),
                  _semantic("b24", 2, "كلام آخر لا صلة له", 0.85)]
    rows = _auto("التوبة النصوح", lexical, neighbours)
    assert [(r["book_id"], r["seq"]) for r in rows] == [("b16", 55), ("b24", 1)]


def test_english_query_keeps_weak_semantic_neighbours():
    neighbours = [_semantic("b14", 236, "تزكية القلب بالذكر", 0.8)]
    rows = _auto("heart purification by remembrance", {}, neighbours)
    assert len(rows) == 1 and rows[0]["match_type"] == "semantic"
    assert "_anchor_text" not in rows[0] and "_fusion_tier" not in rows[0]


def test_semantic_filter_report_is_full_detail_only():
    payload = {"results": [], "semantic_filter": {"gate": "lexical_anchor"}}
    assert "semantic_filter" not in slim_response(dict(payload), detail="summary")
    assert "semantic_filter" in slim_response(dict(payload), detail="full")


def test_semantic_auto_reports_literal_completeness():
    from app.mcp_server import search_library
    with patch.object(semantic_search, "semantic_available", return_value=True), \
         patch.object(semantic_search, "semantic_search", return_value=[]):
        result = search_library(query="شراب الوصل", check_completeness=True, limit=5)
    assert result["effective_match_mode"] == "semantic_auto"
    completeness = result["retrieval_completeness"]
    assert completeness["status"] == "ok"
    assert completeness["audited_component"] == "exact_phrase"


def test_phrase_search_crosses_the_hemistich_marker():
    # "فيهتدي *** إلى": a bayt quoted continuously must still match.
    found = db._matching_page_ids(["صوتي للمريد فيهتدي إلى"], book_ids=["b14"])
    assert ("b14", 8) in found


def test_anchor_stems_cover_paraphrase_forms():
    assert anchor_hits(("صدق",), "المريد الصادق") == 1
    assert anchor_hits(("طريقه",), "في الطريق") == 1
    assert anchor_hits(("السالك",), "السالكين الى الله") == 1
    assert anchor_hits(("التوبه",), "توبة نصوحا") == 1
    assert anchor_hits(("سر",), "فسر الآية") == 0


def test_long_questions_need_one_anchor_short_phrases_two():
    assert required_anchors("بأي شيء يظهر صدق السالك في طريقه؟") == 1
    assert required_anchors("كرة القدم") == 2
    assert attested_terms("الا ان اولياء الله") == ("اولياء", "الله")


def test_zero_score_exact_hit_stays_exact():
    # Exact presence is independent of BM25 magnitude: a 0.0 exact hit must
    # not be replaced by the same page's terms row or a semantic row.
    from app.services.semantic_search import combine_candidates
    exact = _row("b07", 4, "exact", 0.0, "التوبة")
    terms = _row("b07", 4, "terms", 0.7, "التوبة")
    row, = combine_candidates("التوبة", [("exact", [exact]), ("terms", [terms])],
                              [_semantic("b07", 4, "التوبة", 0.9)])
    assert row["match_type"] == "exact" and row["score"] == 0.0
