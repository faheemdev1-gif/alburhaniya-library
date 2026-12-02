"""Query-term helpers shared by lexical fallbacks and semantic gating.

Urdu questions are mostly Urdu function words around one to three Arabic
loanwords (ذکر, مرید, شیخ, ادب).  Lexical retrieval should search only the
words that actually occur in the Arabic corpus, and a semantic-only hit is
accepted only when it mentions enough of those attested words.
"""
from __future__ import annotations

import math
from functools import lru_cache

from app.core.arabic_utils import normalize_search_text, safe_tokens

# Letters that occur in Urdu but not in standard Arabic orthography.
URDU_SCRIPT = frozenset("ےیٹڈڑںھہپچگژۓ")

_URDU_FUNCTION_WORDS = """
کے کی کا کو میں سے نے ہے ہیں ہو ہوں تھا تھی تھے کیا کیوں کیسے کیسا کیسی کون کس کسی
اور یہ وہ ان اس اپنے اپنی اپنا ساتھ لیے لئے چاہیے چاہئے چاہیئے رکھنا رکھیں کرنا کریں
کرتے کرتی کرتا ہوتا ہوتی ہوتے بھی تو پر جو جس جب تک بہت کچھ کوئی ہم آپ مجھے ہمیں
بارے متعلق مطلب معنی کہ نہیں نا گیا گئی گئے رہا رہی رہے دیا دی دے
""".split()

# Arabic words that also act as Urdu function words in mixed questions.
_URDU_ARABIC_COLLISIONS = frozenset({"معنى", "معني"})

# Arabic question words and particles that the search stopword list keeps but
# that say nothing about a passage's topic (بأي, فكيف, حين, شيء ...).
_ARABIC_GATE_FUNCTION_WORDS = """
باي بأي بم فيم فكيف وكيف فهل فما فماذا حين حينما بعد قبل شيء اشياء أشياء منه منها
فيه فيها اذا إذا اذ إذ كذلك ايضا أيضا يمكن هناك هنا الان الآن دائما كثير قليل جدا
"""


@lru_cache(maxsize=1)
def arabic_gate_function_words() -> frozenset[str]:
    from app.services.query_language import KEYS
    extra = {normalize_search_text(word, level="broad") for word in _ARABIC_GATE_FUNCTION_WORDS.split()}
    return frozenset(KEYS) | frozenset(extra)


def is_urdu(text: str) -> bool:
    return any(char in URDU_SCRIPT for char in text or "")


def has_arabic_script(text: str) -> bool:
    """True when the query contains Arabic-script letters (Arabic or Urdu)."""
    return any("\u0600" <= char <= "\u06ff" or "\u0750" <= char <= "\u077f"
               for char in text or "")


# Urdu words that never occur in the Arabic books but name a concept that does.
# Used only to anchor semantic neighbours, never to claim a literal match.
_URDU_SINGLE_GLOSSES = {"دل": "القلب", "پاکیزگی": "التزكية", "صفائی": "التزكية"}


@lru_cache(maxsize=1)
def _urdu_glosses() -> tuple[tuple[str, str], ...]:
    from app.services.urdu_questions import _SUBJECTS
    pairs = dict(_SUBJECTS)
    pairs.update(_URDU_SINGLE_GLOSSES)
    # Longest phrase first so "دل کی صفائی" wins over "دل".
    return tuple(sorted(pairs.items(), key=lambda item: -len(item[0])))


def _urdu_gloss_terms(query: str) -> list[str]:
    padded = f" {' '.join(query.split())} "
    terms: list[str] = []
    for urdu, arabic in _urdu_glosses():
        if f" {urdu} " in padded:
            padded = padded.replace(f" {urdu} ", " ")
            for token in safe_tokens(arabic, drop_stopwords=True):
                form = _attested_form(normalize_search_text(token, level="broad"))
                if form:
                    terms.append(form)
    return terms


@lru_cache(maxsize=1)
def urdu_function_words() -> frozenset[str]:
    return frozenset(
        normalize_search_text(word, level="broad") for word in _URDU_FUNCTION_WORDS
    )


@lru_cache(maxsize=8192)
def corpus_documents(term: str) -> int:
    """Pages containing the broad-normalised token; 0 if the index is absent."""
    from app.services.query_language import corpus_documents as lookup
    return lookup(term)


def _attested_form(term: str) -> str | None:
    """Return the corpus spelling of a token, or None if the corpus lacks it."""
    candidates = [term]
    # Urdu writes the Arabic feminine ending as ت (محبت, حقیقت, عبادت).
    if term.endswith("ت") and len(term) > 3:
        candidates.append(term[:-1] + "ه")
    for candidate in candidates:
        if corpus_documents(candidate) > 0:
            return candidate
        # A bare noun may only occur with the article, and vice versa.
        if candidate.startswith("ال") and len(candidate) > 4:
            if corpus_documents(candidate[2:]) > 0:
                return candidate
        elif corpus_documents("ال" + candidate) > 0:
            return candidate
    return None


@lru_cache(maxsize=4096)
def term_support(query: str) -> tuple[tuple[str, ...], int]:
    """Corpus-attested content tokens of the query and the content-token count.

    Urdu function words are dropped from queries written in Urdu script, and
    so are Arabic words that double as Urdu question words (معنی).
    """
    urdu = is_urdu(query)
    terms: list[str] = []
    content = 0
    for token in safe_tokens(query, drop_stopwords=True):
        broad = normalize_search_text(token, level="broad")
        # Two-letter Arabic content words matter (حق, سر, رب); in Urdu text
        # two-letter tokens are almost always particles.
        if len(broad) < (3 if urdu else 2):
            continue
        if urdu and (broad in urdu_function_words() or broad in _URDU_ARABIC_COLLISIONS):
            continue
        if broad in arabic_gate_function_words():
            continue
        content += 1
        form = _attested_form(broad)
        if form:
            terms.append(form)
    return tuple(dict.fromkeys(terms)), content


def attested_terms(query: str) -> tuple[str, ...]:
    return term_support(query)[0]


def anchor_hits(terms: tuple[str, ...], text: str) -> int:
    """How many query terms the text mentions, allowing clitics and patterns.

    Both sides are reduced to a light stem (article, conjunction/preposition
    proclitic and one pronoun or plural ending removed), so طريقه matches
    الطريق and السالك matches السالكين.  Three-letter stems also accept the
    common derived patterns (صدق: صادق, صديق, مصدوق).  Two-letter stems must
    stand as a whole word with ordinary clitics, never ك/ف + stem (كسره, فسر).
    """
    if not terms or not text:
        return 0
    tokens = set(normalize_search_text(text, level="broad").split())
    stems = {_light_stem(token) for token in tokens}
    hits = 0
    for term in terms:
        stem = _light_stem(term)
        if len(stem) <= 2:
            matched = bool(tokens & _short_forms(stem))
        elif len(stem) == 3:
            matched = bool(stems & _triliteral_forms(stem))
        else:
            matched = (any(stem in other and len(other) <= len(stem) + 2 for other in stems)
                       or any(stem in token and len(token) <= len(stem) + 4 for token in tokens))
        hits += matched
    return hits


_PROCLITICS = ("", "ال", "و", "ب", "ل", "وال", "فال", "بال", "لل", "ول", "وب")
_ENCLITICS = ("", "ه", "ها", "هم", "ي", "ك", "نا", "كم")
_STEM_PREFIXES = ("وال", "فال", "بال", "كال", "لل", "ال", "و", "ف", "ب", "ل")
_STEM_SUFFIXES = ("هما", "كما", "ها", "هم", "هن", "كم", "نا", "ات", "ين", "ون", "ه", "ي", "ك")


_PLURAL_SUFFIXES = ("ات", "ين", "ون")


@lru_cache(maxsize=65536)
def _light_stem(token: str) -> str:
    suffixes = _STEM_SUFFIXES
    for prefix in _STEM_PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            token = token[len(prefix):]
            # A noun with the article takes no pronoun suffix: in السالك the
            # final ك is a root letter, not "your".
            if prefix.endswith(("ال", "لل")):
                suffixes = _PLURAL_SUFFIXES
            break
    for suffix in suffixes:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[:-len(suffix)]
            break
    return token


@lru_cache(maxsize=4096)
def _short_forms(stem: str) -> frozenset[str]:
    return frozenset(p + stem + e for p in _PROCLITICS for e in _ENCLITICS)


@lru_cache(maxsize=4096)
def _triliteral_forms(stem: str) -> frozenset[str]:
    a, b, c = stem
    return frozenset({stem, a + "ا" + b + c, a + b + "ي" + c, "م" + a + b + "و" + c,
                      a + b + "و" + c, a + b + "ا" + c})


def required_anchors(query: str) -> float:
    """Minimum attested terms a semantic-only passage must contain.

    Returns infinity when the corpus cannot support the request: no content
    word is attested, or (for Arabic) fewer than half of them are, as with a
    nonsensical query that shares one ordinary word with the books.  Urdu
    questions need one Arabic anchor; Arabic multi-word queries need two of
    their attested words, so one shared common word (عبد, القدم) cannot admit
    an unrelated passage.
    """
    terms, content = term_support(query)
    if is_urdu(query):
        # Urdu concepts may be named only by an Urdu word (دل، صفائی); the
        # gloss supplies the Arabic anchor the books would use.
        glossed = bool(_urdu_gloss_terms(query))
        if not terms and not glossed:
            return math.inf
        # 2.10.23: an Urdu statement (not a question) of four or more content
        # words that shares at most a quarter of them with the books, through
        # one incidental loanword (اخبار in a sentence about blue elephants),
        # is not a topic the books discuss.
        if (not glossed and content >= 4 and len(terms) / content <= 0.25
                and not _urdu_question(query)):
            return math.inf
        return 1
    if not terms:
        return math.inf
    if content and len(terms) / content < 0.5:
        return math.inf
    # Short phrases need two shared words, so one common word (القدم in كرة
    # القدم) cannot admit an unrelated passage.  A natural question of four or
    # more content words is a paraphrase: its answer rarely repeats more than
    # one of them (صدق, not السالك/يظهر/طريقه), so one word suffices and the
    # better-anchored neighbours are ranked first.  That holds for questions
    # only (2.10.23).
    if len(terms) >= 4:
        if _is_question(query):
            return 1
        # 2.10.23: a descriptive phrase is not a paraphrase.  Its neighbours
        # must share about half of its attested words (at most three), so a
        # string of ordinary words (قطط ذهبية ترقص على سطح القمر) cannot admit
        # a passage that merely mentions the moon.
        return min(3, math.ceil(len(terms) / 2))
    return min(len(terms), 2)


_URDU_INTERROGATIVES = frozenset("کیا کیوں کیسے کیسی کیسا کب کہاں کون کتنا کتنی کتنے".split())


def _urdu_question(query: str) -> bool:
    text = (query or "").strip()
    return text.endswith(("؟", "?")) or any(word in _URDU_INTERROGATIVES for word in text.split())


def _is_question(query: str) -> bool:
    try:
        from app.services.question_intent import is_question
        return bool(is_question(query))
    except Exception:
        return True  # never tighten the gate on a classifier failure


def semantic_gate(query: str) -> tuple[tuple[str, ...], float, bool]:
    """(anchor terms, required hits, gate applies) for semantic-only rows.

    The gate needs Arabic-script words to check.  A query written only in
    Latin script (English) can reach the Arabic books through the multilingual
    model alone, so its semantic hits are kept and labelled weak instead.
    """
    if not has_arabic_script(query):
        return (), 0.0, False
    terms = attested_terms(query)
    if is_urdu(query):
        terms = tuple(dict.fromkeys(terms + tuple(_urdu_gloss_terms(query))))
    return terms, required_anchors(query), True


def urdu_search_terms(query: str) -> tuple[str, ...]:
    """Arabic words to search for an Urdu query.

    Corpus-attested words of the query itself; only when there are none, the
    Arabic glosses of recognised Urdu concept phrases (دل کی صفائی -> تزكية
    القلب).  Glosses are discovery terms: hits found through them are never
    literal matches of the user's wording.
    """
    terms = attested_terms(query)
    return terms if terms else tuple(dict.fromkeys(_urdu_gloss_terms(query)))
