"""Regression tests for 2.10.23: Urdu question rendering, dual-embedding fusion, abstention."""
import math
from unittest.mock import patch

from app.core.query_terms import required_anchors
from app.services import library_db as db
from app.services import semantic_search
from app.services.urdu_questions import arabic_rendering


def _s(book, seq, score=0.8):
    return {"book_id": book, "seq": seq, "match_type": "semantic", "score": 0.5,
            "semantic_score": score, "source_tier": 1, "match_id": f"{book}-p{seq}-c0"}


def _q(book, seq):
    return {"book_id": book, "seq": seq, "match_type": "reformulated", "score": 0.9,
            "source_tier": 1, "match_id": f"{book}-p{seq}-c0"}


# --- Arabic rendering of free-form Urdu questions -------------------------

def test_rendering_only_for_urdu_questions_with_attested_content():
    assert arabic_rendering("ما معنى الذكر؟") is None            # Arabic
    assert arabic_rendering("what is dhikr?") is None             # English
    assert arabic_rendering("مرید اور شیخ کا رشتہ") is None        # Urdu statement
    assert arabic_rendering("نیلے ہاتھی کیوں ناچتے ہیں؟") is None  # nothing attested
    # One known word among unknown ones does not make the question answerable.
    assert arabic_rendering("چاند پر بلیاں کیوں ناچتی ہیں؟") is None


def test_rendering_maps_interrogatives_loanwords_and_vocabulary():
    why = arabic_rendering("مرید شیخ کی خدمت کیوں کرتا ہے؟")
    assert why.startswith("لماذا ") and "مريد" in why and "شيخ" in why and "خدمة" in why
    yes_no = arabic_rendering("کیا دل کی صفائی کے بغیر ذکر کافی ہے؟")
    assert yes_no.startswith("هل ") and "القلب" in yes_no and "الذكر" in yes_no
    how = arabic_rendering("رات کو نماز کیسے پڑھی جائے؟")
    assert how.startswith("كيف ") and "الليل" in how and "الصلاة" in how and "قراءة" in how
    assert arabic_rendering("سچی توبہ کی شرائط کیا ہیں؟").startswith("ما شروط")


def test_rendering_keeps_quoted_arabic_in_the_books_spelling():
    rendered = arabic_rendering("یوم الجمع سے کیا مراد ہے؟")
    assert "يوم الجمع" in rendered
    # Urdu ی/ہ/alif are resolved to the spelling the books use (على, الهدى).
    rendered = arabic_rendering("سلام علی نبع الہدی کا مطلب کیا ہے؟")
    assert "سلام على نبع الهدى" in rendered


def test_rendering_reads_names_as_names():
    assert arabic_rendering("حضرت علی کون تھے؟") == "من علي؟"
    assert "جبريل" in arabic_rendering("جبرائیل کس کے پاس آئے؟")
    assert "عبد العزيز" in arabic_rendering("عمر بن عبدالعزیز کون تھے؟")


# --- routing ----------------------------------------------------------------

def test_rendered_urdu_question_uses_the_arabic_question_pipeline():
    from app.mcp_server import search_library
    result = search_library(query="یوم الجمع سے کیا مراد ہے؟", limit=5, detail="full")
    assert result["effective_match_mode"] == "reformulated"
    assert result["discovery_query"].startswith("ما ")
    shared = result.get("result_defaults", {})
    rows = result["results"]
    assert rows
    for row in rows:
        assert {**shared, **row}["reformulation_method"] == "urdu_to_arabic_discovery"
        assert {**shared, **row}["original_queries"] == ["یوم الجمع سے کیا مراد ہے؟"]


def test_rendered_urdu_question_embeds_both_readings_and_fuses_them():
    from app.mcp_server import _supplement_question_rows
    calls = []

    def fake(**kwargs):
        calls.append(kwargs["queries"])
        if len(calls) == 1:
            return [_s("b01", 1), _s("b02", 2)]
        return [_s("b02", 2), _s("b03", 3)]

    with patch.object(semantic_search, "semantic_available", return_value=True), \
         patch.object(semantic_search, "auto_search", side_effect=fake):
        merged = _supplement_question_rows(
            [], ["ابدال جنت میں کس وجہ سے داخل ہوئے؟"], limit=5, offset=0,
            vector_alternative="لماذا الأبدال الجنة داخل؟")
    assert calls == [["ابدال جنت میں کس وجہ سے داخل ہوئے؟"], ["لماذا الأبدال الجنة داخل؟"]]
    # The page both readings reach comes first.
    assert (merged[0]["book_id"], merged[0]["seq"]) == ("b02", 2)
    assert {(r["book_id"], r["seq"]) for r in merged} == {("b01", 1), ("b02", 2), ("b03", 3)}


def test_vector_fusion_keeps_one_row_per_page():
    from app.mcp_server import _fuse_vector_lists
    fused = _fuse_vector_lists([[_s("b01", 1, 0.8), _s("b02", 2)], [_s("b01", 1, 0.9)]])
    assert [(r["book_id"], r["seq"]) for r in fused] == [("b01", 1), ("b02", 2)]
    assert fused[0]["semantic_score"] == 0.9


# --- abstention -------------------------------------------------------------

def test_descriptive_arabic_phrase_needs_more_than_one_shared_word():
    assert required_anchors("قطط ذهبية ترقص على سطح القمر") >= 2
    assert required_anchors("سيارات كهربائية تسبح في المحيط الهادئ") >= 2
    # A natural question is a paraphrase: one shared word still admits it.
    assert required_anchors("كيف يتعامل المريد مع أخيه الذي سبقه في الطريق؟") == 1


def test_off_topic_urdu_statement_abstains_but_urdu_questions_do_not():
    assert required_anchors("نیلے ہاتھی ٹرین میں اخبار پڑھتے ہیں") == math.inf
    assert required_anchors("ابدال جنت میں کس وجہ سے داخل ہوئے؟") == 1
    assert required_anchors("ذکر کے معنی کیا ہیں") == 1
    assert required_anchors("دل کی صفائی کے طریقے") == 1


def test_off_topic_urdu_is_not_rescued_by_any_word_fallback():
    from app.mcp_server import search_library
    hybrid_calls = []
    original = db.hybrid_search

    def spy(**kwargs):
        hybrid_calls.append(kwargs)
        return original(**kwargs)

    with patch.object(semantic_search, "semantic_available", return_value=True), \
         patch.object(semantic_search, "auto_search", return_value=[]), \
         patch.object(db, "hybrid_search", side_effect=spy):
        result = search_library(query="نیلے ہاتھی ٹرین میں اخبار پڑھتے ہیں", limit=5)
    assert result["returned_count"] == 0
    assert hybrid_calls == []
