# Al Burhaniya 2.10.25 release candidate

Contract 15.1 is unchanged, the index is not rebuilt, and rankings are unchanged.

## Why

Two items from the 26 November evaluation were still open on 2.10.24:
- An exact search for a phrase typed without hamza («الا ان اولياء الله») found nothing and took about 2 s (2,131 ms in the evaluation, 1,965 ms on 2.10.24).
- That empty result did not point to the spelling the books use.

## What changed

1. **Spelling-aware empty results.**
   - When an exact or terms search finds nothing, the diagnostics now check the hamza and hamza-seat spellings of the query in the same scope.
   - If one of them occurs in the books, the diagnostics return it as a `verified_retry`, with `empty_stage: "spelling_variant"`.
   - Example: «الا ان اولياء الله» returns a retry with «ألا إن أولياء الله», and «يكون مسؤولا عن شؤون الاطفال» returns one with «يكون مسئولا عن شئون الاطفال».
   - Literal modes still keep the typed spelling.
2. **Fast empty searches.**
   - Before, the diagnostics counted every occurrence of every query word live, including words such as الله, which appears on more than 5,000 pages and about 33,000 times.
   - Words on more than 400 pages now use the precomputed page frequency, labelled `whole_corpus_precomputed_not_scoped_census`.
   - Locally, the evaluator's empty exact search dropped from 2,025 ms to under 100 ms.
3. **Concurrent vectors.** For questions, the vector neighbours (both readings for Urdu) are computed in a worker thread while the question pipeline runs. The embedding model and the vector product release Python's interpreter lock, so most of their time is hidden. Results are identical.

## Verification (local)

- **Tests:** 428 passed (424 + 4 new in `tests/test_release_21025.py`). The independent corpus audit passes.
- **Token budgets:** payload bytes and returned counts for the five token-budget fixtures are identical to 2.10.24.
