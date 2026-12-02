# Al Burhaniya 2.10.23 release candidate

Builds on 2.10.22. Contract 15.1 is unchanged, the index is not rebuilt, and only the code changed. The Docker build still runs the full gate: tests, corpus audit and token budgets.

## Why

On the live 2.10.22 server, Arabic questions improved a lot, but Urdu questions were weak. On a new frozen set of 20 Urdu questions, written from random pages before any 2.10.23 code, the right page was in the top 5 for 4 of 20. The same questions asked in Arabic usually succeed.

Nonsense built from ordinary words, such as «قطط ذهبية ترقص على سطح القمر», still returned weak neighbours.

## What changed

1. **Urdu questions are rendered into Arabic** (`app/services/urdu_questions.py`, `arabic_rendering`).
   - **When it applies:** a free-form Urdu question, meaning one that ends in ؟ or contains کیا/کیوں/کیسے/کب/کہاں/کون/کتنا.
   - **How it is built:**
     - Urdu letters are mapped to Arabic ones.
     - Loanwords are kept only if the books attest them.
     - Arabic quoted inside the question is kept as one phrase, in the books' own spelling. For example, «یوم الجمع», «سلام علی نبع الہدی» becomes «سلام على نبع الهدى», and «توحدت من الشرک».
     - A general dictionary of common Urdu words is applied (رات → الليل, دیکھنا → رؤية, نام → اسم, …).
     - The matching Arabic interrogative goes in front (کیوں → لماذا, کیا … → هل/ما, کب → متى, …).
   - **Where it goes:** the rendering runs through the Arabic question pipeline. Hits are labelled `reformulation_method: urdu_to_arabic_discovery`, with the user's `original_queries` and the payload's `discovery_query`. They are never literal matches of the user's wording.
   - **When no rendering is made:** if no word the books know anchors the question, or fewer than 2 in 5 of its content words could be rendered. A question about dancing cats on the moon is not a question about the moon. The Urdu question then keeps the 2.10.22 vector route.
2. **Two embeddings for Urdu questions.** The semantic supplement embeds the Urdu wording and the Arabic rendering separately. It then fuses the two neighbour lists by reciprocal rank, so a page that both readings reach comes first.
3. **Descriptive phrases need more shared words.**
   - An Arabic phrase that is not a question, with four or more attested words, now needs a semantic neighbour to share about half of them (at most three).
   - Questions keep the one-word rule. A paraphrased answer rarely repeats the question's words.
   - Literal phrase hits are unaffected.
4. **Off-topic Urdu statements abstain.**
   - The case: an Urdu sentence that is not a question, has four or more content words, and shares at most a quarter of them with the books through one incidental loanword (اخبار in a sentence about blue elephants).
   - What changed: it no longer falls back to an any-word lexical match on that loanword.

## Verification (local)

- **Tests:** 421 passed (411 from 2.10.22 + 10 new in `tests/test_release_21023.py`). The independent corpus audit passes.
- **Token budgets:** payload bytes and returned counts for the five token-budget fixtures are identical to 2.10.22, including weak_negative = 0.
- **Arabic held-out questions (H01–H24):** lexical results are identical to 2.10.22. Nothing changed on the Arabic question path.
- **Nonsense (local, stand-in vectors):**
  - 5 of 6 Arabic nonsense phrases now return nothing.
  - The sixth (… سطح القمر) returns two literal "moon landing" pages, because «سطح القمر» really occurs in the books.
  - Both Urdu nonsense sentences return nothing.
- **Urdu, lexical part only:** 6 of 20 on the frozen V set. Live 2.10.22 scored 4 of 20 with vectors only. The vector part needs the live model and must be measured after deployment.

The post-freeze W set (10 Urdu questions) was written after the main code freeze. Afterwards, four generic rendering bugs were fixed, all general rules and not question-specific vocabulary:
- missing Urdu pronouns and future markers;
- آیت → آية;
- final ے is never Arabic ي;
- حج.

W is therefore not perfectly clean.

## Known limits

- The real effect on Urdu can only be measured on the deployed server.
- Urdu questions now run one extra embedding (about +0.1–0.3 s).
- English-only queries remain unanchored and weak.
- Native Urdu words outside the dictionary (for example جادوگر, سولی) are not translated. Such questions fall back to the vector route.
