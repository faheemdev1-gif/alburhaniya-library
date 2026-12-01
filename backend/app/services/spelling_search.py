"""Hamza-only discovery with original source evidence and separate literal counts."""
from itertools import product
from pathlib import Path
from app.core.arabic_utils import normalize_alef, normalize_search_text


# Hamza seats: مسؤول/مسئول, شؤون/شئون, سؤال/سءال are one word written on a
# different seat.  Discovery folds the seats; literal counts never do.
_SEATS = "ؤئء"
_SEAT_FOLD = str.maketrans({"ؤ": "ء", "ئ": "ء"})


def _fold(token):
    return normalize_alef(token).translate(_SEAT_FOLD)


def _seat_variants(token):
    if not any(char in _SEATS for char in token) or sum(char in _SEATS for char in token) > 3:
        return {token}
    options = [(_SEATS if char in _SEATS else char) for char in token]
    return {"".join(parts) for parts in product(*options)}


def variants(query, db):
    tokens = normalize_search_text(query).split()
    if not tokens or len(tokens) > 8:
        return [query]
    path = Path(db.get_settings().library_db_path).resolve()
    stamp = path.stat()
    spellings = {token: _seat_variants(token) for token in tokens}
    keys = {normalize_search_text(variant, level="broad")
            for token in tokens for variant in spellings[token]}
    vocabulary = db._spelling_subset(str(path), stamp.st_mtime_ns, stamp.st_size, tuple(sorted(keys)))
    groups = []
    for token in tokens:
        forms = {token}
        for variant in spellings[token]:
            broad = normalize_search_text(variant, level='broad')
            forms.update(form for form in vocabulary.get(broad, ())
                         if _fold(form) == _fold(token))
        groups.append(sorted(forms))
    size = 1
    for group in groups:
        size *= len(group)
    if size <= 128:
        return [' '.join(parts) for parts in product(*groups)]
    # Common particles (الا, ان, الله) each have several hamza spellings, so a
    # four-word Qur'anic phrase easily exceeds the bound.  Keep only spellings
    # whose adjacent word pairs actually occur in the corpus.  Nothing that
    # can match is lost: every occurrence of a full phrase contains all of its
    # adjacent pairs.  The expansion stays bounded; past the bound we fall back
    # to the original spelling rather than return an incomplete set, and the
    # exact search that follows still validates every phrase on the page.
    chained = _chain_variants(groups, db)
    return chained if chained else [query]


def _bigram_exists(db, left, right, cache):
    key = (left, right)
    if key not in cache:
        expression = db._fts_expression([f"{left} {right}"], "OR", "exact_phrase")
        cache[key] = bool(expression) and db._connection().execute(
            "SELECT 1 FROM pages_fts WHERE pages_fts MATCH ? LIMIT 1", [expression],
        ).fetchone() is not None
    return cache[key]


def _chain_variants(groups, db, bound=128):
    partials = [[form] for form in groups[0]]
    cache = {}
    for group in groups[1:]:
        partials = [p + [form] for p in partials for form in group
                    if _bigram_exists(db, p[-1], form, cache)]
        if not partials or len(partials) > bound:
            return None
    return [' '.join(parts) for parts in partials]


def search(raw_queries, *, db, **kwargs):
    expanded = [variants(query, db) for query in raw_queries]
    if all(len(forms) == 1 for forms in expanded):
        return None
    offset = kwargs.pop('offset', 0)
    limit = kwargs.pop('limit', 8)
    diversify = kwargs.pop('diversify_books', True)
    max_per_book = kwargs.pop('max_per_book', 2)
    operator = kwargs.pop('operator', 'OR')
    groups = []
    for original, forms in zip(raw_queries, expanded):
        rows = db.search(queries=forms, operator='OR', search_mode='exact_phrase',
                         limit=10000, offset=0, diversify_books=False, **kwargs)
        grouped = {}
        for row in rows:
            start, end = row['evidence_span']['start'], row['evidence_span']['end']
            text = db.get_page(row['book_id'], row['seq'])['text'][start:end]
            row.update(match_type='spelling_discovery', original_queries=raw_queries,
                       normalization_level='hamza_discovery',
                       reformulation_warning='Hamza spelling discovery; literal counts retain the original spelling.',
                       matched_terms={original: {'corpus_form': text, 'relation': 'hamza_variant' if normalize_search_text(text) != normalize_search_text(original) else 'exact'}},
                       answer_verified=False)
            grouped[(row['book_id'], row['seq'])] = row
        groups.append(grouped)
    keys = set(groups[0])
    for group in groups[1:]:
        keys = keys & set(group) if operator == 'AND' else keys | set(group)
    rows = [next(group[key] for group in groups if key in group) for key in keys]
    ranking = kwargs.get('ranking', 'primary_first')
    if ranking in {'book_order', 'chronological'}:
        rows.sort(key=lambda row: (row['book_id'], row['seq']))
    elif ranking == 'primary_first':
        rows.sort(key=db.primary_first_sort_key)
    else:
        rows.sort(key=lambda row: (-row['score'], row['book_id'], row['seq']))
    if diversify and len(kwargs.get('book_ids') or []) != 1:
        counts, selected = {}, []
        for row in rows:
            book = row['book_id']
            if counts.get(book, 0) < max_per_book:
                counts[book] = counts.get(book, 0) + 1
                selected.append(row)
        rows = selected
    rows = rows[offset:offset + limit]
    for rank, row in enumerate(rows, offset + 1):
        row['rank'] = rank
    return rows
