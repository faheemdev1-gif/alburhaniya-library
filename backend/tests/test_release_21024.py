"""Regression tests for 2.10.24: bounded proximity excerpts, vector-only second reading."""
from unittest.mock import patch

from app.services import library_db as db
from app.services import semantic_search


def test_long_proximity_span_shows_term_windows_not_the_whole_span():
    rows = db.search(queries=["فضل الصلاة على النبي في يوم الجمعة"], search_mode="all_words",
                     limit=10, context_chars=40)
    long_rows = [r for r in rows
                 if r["evidence_span"]["end"] - r["evidence_span"]["start"] > 1000]
    assert long_rows, "fixture needs a page whose terms are scattered"
    for row in long_rows:
        assert len(row["snippet"]) < 1200
        assert " … " in row["snippet"]
        assert "<mark>" in row["snippet"]


def test_short_spans_keep_the_contiguous_excerpt():
    text = "قال الشيخ إن التوبة النصوح هي الرجوع إلى الله بالكلية"
    start = text.index("التوبة")
    excerpt = db._evidence_excerpt(text, start, start + len("التوبة النصوح"), 20)
    assert " … " not in excerpt and "التوبة النصوح" in excerpt


def test_vector_only_reading_skips_lexical_routes():
    calls = []
    with patch.object(db, "search", side_effect=lambda **kw: calls.append(kw) or []), \
         patch.object(semantic_search, "semantic_search", return_value=[]):
        rows = semantic_search.auto_search(query="لماذا الأبدال الجنة داخل؟",
                                           queries=["لماذا الأبدال الجنة داخل؟"],
                                           limit=5, offset=0, _vector_only=True)
    assert rows == [] and calls == []
