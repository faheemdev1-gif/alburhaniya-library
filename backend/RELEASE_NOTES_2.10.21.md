# Al Burhaniya 2.10.21 release candidate

Fixes the Dīwān divider bug and the default-search findings of the 2026-11-26 evaluation (8.4/10). Contract 15.1 is unchanged; clients need no schema refresh. **Rebuild `library.db`** (the Docker build does this automatically): the footnote rule, the repeated-page table and the FTS contents all change at index time.

## What changed

1. **Dīwān divider (P0).** The ornament `**---***---**` between bayts was matched as a footnote rule, so everything after it on 57 Dīwān pages was cut from search and counts. All footnote detection now goes through `app/core/footnotes.py`. A rule counts as a footnote only when a footnote marker or citation apparatus follows it. Real footnotes in b03, b05, b11–b13, b17 and b43 are unchanged. Phrase matching now also crosses the hemistich marker `***` and parenthetical dashes inside a bayt.
2. **Default (`auto`) ordering.** Verified exact hits come first, in the same order as `match_mode="exact"`, including `primary_first`. Terms hits follow, then lexeme hits. Semantic neighbours only fill the remaining slots. A lexical hit keeps its own score and `score_kind`, so semantic similarity cannot push it below commentary.
3. **Semantic abstention.** A semantic-only neighbour must mention words of the query that occur in the corpus:
   - **Short Arabic phrases:** two such words.
   - **Questions of four or more content words:** one word, with better-anchored neighbours ranked first.
   - **Urdu queries:** one word. This can be the Arabic gloss of a known Urdu concept, for example دل کی صفائی → تزكية القلب.
   - **Abstain outright:** queries with no corpus words, or Arabic queries where most content words are absent from the books, return no semantic results.
   - **English-only queries:** these cannot be checked this way. They keep `evidence_strength: weak` as before.

   The gate's decision is reported as `semantic_filter` (`detail="full"` only).
4. **Completeness in default mode.** `check_completeness` / `include_counts` now audits `semantic_auto` through its exact-phrase component, instead of returning `not_supported`.
5. **Hamza-free phrases.** Phrases such as الا ان اولياء الله had more than 128 spelling combinations, so expansion was skipped. Spellings are now pruned by adjacent word pairs that occur in the corpus, and the phrase finds ألا إن أولياء الله.
6. **b06 repeated pages.** Seq 519–659 repeat seq 378–518 word for word (659 is a truncated copy). These 141 pages remain in `pages` and `get_page`, which now returns `repeated_source_page`. They are excluded from FTS, discovery/evidence indexes and the semantic body scope, so each passage is found and counted once. Detection requires a run of at least 3 consecutive repeated pages. A single repeated page, b08 seq 6 = 7 (Salat Ibn Mashish), is left for human review.
7. **Lexeme false friends.** Two-letter stems no longer take a bare ك or ف proclitic: سر does not match كَسْرَه or فسر, while والسر, بسره, كالسر and others still match.
8. **Question frames.** «ما هي/ما هو + frame» (ما هي فائدة الذكر) parses exactly like «ما فائدة الذكر».
9. **Urdu fallback speed.** Hybrid search for an Urdu sentence searches only the words that occur in the corpus. It no longer runs every Urdu particle as an any-word query. When the sentence has no such word, it uses a recognised concept gloss or skips hybrid. These hits are labelled `reformulation_method: urdu_attested_terms | urdu_concept_gloss`.
10. **Cold start.** Question-intent regexes are compiled at startup instead of on the first multi-word query of each worker, which took about 2–4.5 s locally.
11. **Tests.** A plain (non-xdist) pytest run now uses a fresh result cache. Previously it could reuse results cached by an older build of the code at `/tmp/alburhaniya-result-cache.sqlite3`.

## Verification (local, against 2.10.20 as uploaded)

- **Tests:** 402 passed (377 existing + 25 new in `tests/test_release_21021.py`). The independent corpus audit passes. The packaged E5 vectors still verify (`build_semantic_index.py --verify-packaged`); no re-embedding is needed.
- **Dīwān:** bayts not findable by their opening words dropped from 331 to 0 (2,682 checked). The b14 census for الله rose from 245 occurrences on 122 pages to 284 on 133. Text excluded as "footnote" across the corpus fell from 540,071 to 421,811 characters; in b14 it fell from 38,118 to 0.
- **Default mode,** run with the packaged vectors and a proxy query embedding (see the limits below):
  - **Nonsense and absent topics:** the purple-robots query and کمپیوٹر went from 5 weak filler hits to no results.
  - **شراب الوصل:** vowelled and unvowelled forms went from 4 sharh terms hits plus 1 exact hit to 5 primary exact hits, identical to exact mode.
  - **Completeness:** went from `not_supported` to `ok`.
- **62 retrieval-check questions** from `verification/2.10.20/retrieval_checks.json`: top-5 hit counts are unchanged in both the lexical run and the vector run (original 18/18, paraphrase 17/18, fresh 12/18 lexical / 11/18 vector, Urdu 3/8). Median latency went from 408 to 331 ms (lexical) and from 347 to 282 ms (vector).
- **Lexical path:**
  - **الا ان اولياء الله:** was 2 b06 hits (one a duplicate); now 5 Qur'anic citations.
  - **Urdu adab sentence:** went from 14.3 s with 0 results to 4.2 s with 5 results.
  - **ما هي فائدة الذكر:** now returns the same results as ما فائدة الذكر.
- **Token-budget fixtures:** compact and ultra payload sizes are byte-identical to 2.10.20 for all five fixtures. `measure_workflow_2115.py` needs the tiktoken download and runs in the Docker build.

Raw data: `verification/2.10.21/local_before_after.json` and `verification/2.10.21/retrieval_checks_local.json`.

## Known limits

- The E5 query model could not be downloaded in the build environment. Semantic checks used the real packaged vectors but a proxy query embedding, so default-mode quality must be re-measured on the deployed server.
- The gate trades some semantic recall for precision. In the vector run, التوبة النصوح kept 1 exact hit plus 2 neighbours instead of 1 plus 4.
- English-only queries are not anchor-checked.
- Hybrid search for long Urdu sentences still takes about 4 s.
- Weighted grading by an independent evaluator and production deployment are pending.
