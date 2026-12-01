# Al Burhaniya 2.10.22 release candidate

Builds on 2.10.21. Contract 15.1 is unchanged and the index is not rebuilt; only the code changed. The Docker build still runs the full gate (tests, corpus audit, token budgets).

## What changed

1. **Question routing.** An Arabic sentence is treated as a question when it contains an interrogative anywhere or ends in a question mark. Examples: «عند الدعاء … هل يستقبل …», «أخي أساء إلي فكيف …», «… فمن أين أستأنف؟».
   - Before, these sentences fell through to default search and slow fallbacks of up to 18 s.
   - The question pipeline answers them in under 1 s.
   - Urdu questions keep their own gloss route.
2. **Question answers + vectors.** In question mode, the pipeline's hits now alternate with semantic neighbours that pass the lexical-anchor gate.
   - Pages that both methods found go first.
   - The pipeline's first hit keeps rank 1.
   - Semantic rows stay labelled `semantic` and unverified.
   - An Arabic question that the pipeline rejects outright still abstains. This is the weak-negative control: «ما حكم استعمال الهاتف في الصلاة» still returns 0 results.
   - An Urdu question with no Arabic gloss lets the vectors lead, because the Arabic pipeline cannot read most Urdu wording.
   - Measured on the live 2.10.21 server, the vectors alone answered held-out questions the pipeline missed (the abdāl question; the qibla-or-Prophet question).
3. **Hamza seats.** Spelling discovery folds ؤ/ئ/ء, so مسؤولا عن شؤون finds the source's مسئولا عن شئون. Literal counts still keep the user's spelling.
4. **Bounded hybrid discovery.** The any-word and all-words passes validate the best-BM25 candidate pages, at least 750, instead of every page sharing a common word. Census and literal modes are unchanged.
5. **Startup warm-up.** The semantic query model is loaded and run once at startup. The first search after a restart took 12.9 s on the live server.

## Verification (local)

- **Tests:** 411 passed (402 from 2.10.21 + 9 new) in `tests/test_release_21022.py`. The independent corpus audit passes.
- **Token budgets:** payload sizes for the five token-budget fixtures are byte-identical to 2.10.21.
- **Speed:** across the 62 retrieval-check questions plus a frozen 30-question held-out set, the slowest query fell from 18.0 s to 2.1 s, and no query took more than 3 s. Median time fell from 330 to 280 ms. Both measurements are lexical path only.
- **Lexical top-5:**
  - Fresh questions: 12 → 13 of 18.
  - Held-out set: unchanged at 6/30, because the lexical pipeline is the same.
- **Vector blend:** this needs the live model to measure. With the local stand-in vectors:
  - Fresh questions: 11 → 14 of 18.
  - Paraphrase questions: 17 → 15. Two answers the pipeline ranked 4th moved to 7th by alternation.
  - It must be re-measured on the server.

## Known limits

- The real effect of the vector blend can only be measured on the deployed server. Paraphrase answers ranked 4th by the pipeline can drop out of a top-5 list.
- English-only queries remain unanchored and weak.
- Nonsense built from common words, such as «قطط ذهبية ترقص على سطح القمر», can still return weak, unverified neighbours.
