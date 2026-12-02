# Al Burhaniya 2.10.24 release candidate

A small follow-up to 2.10.23. Contract 15.1 is unchanged, the index is not rebuilt, and retrieval results are unchanged. Only how much text is returned, and how much work Urdu questions do, has changed.

## Why

Measured on the live 2.10.23 server:
- Some all-words results returned an excerpt covering the whole span between scattered query words. «فضل الصلاة على النبي في يوم الجمعة» returned an excerpt of about 6,000 characters, even with `context_chars=40`.
- Urdu questions took about 1.0 s, compared with 0.4 s on 2.10.22, because the Arabic rendering repeated lexical searches the question pipeline had already done.

## What changed

1. **Bounded excerpts.**
   - When a validated proximity span is longer than about 600 characters, the excerpt shows a window around the first occurrence of each matched term, joined with « … ».
   - `evidence_span` still records the full validated span, and citations are unchanged.
   - Example: that 6,000-character excerpt becomes about 340 characters.
2. **Lighter Urdu questions.** The Arabic rendering of an Urdu question is now searched by vectors only (`_vector_only`). The Urdu wording is still searched as in 2.10.23, and the two neighbour lists are still fused.
3. **Build robustness.** The startup test's health deadline is raised from 20 to 60 s. Under full-suite load, the startup warm-up occasionally took longer than 20 s and failed the test even though the server was healthy.

## Verification (local)

- **Tests:** 424 passed (421 + 3 new in `tests/test_release_21024.py`). The independent corpus audit passes.
- **Token budgets:** payload bytes and returned counts for the five token-budget fixtures are identical to 2.10.22 and 2.10.23. Their spans are short, so the bound does not apply.
- **Ranking:** rankings are unchanged; only excerpt text and the duplicate lexical work are affected.
