"""Translate fully recognized Urdu question frames for Arabic source discovery."""
import re
import unicodedata
from functools import lru_cache

# Keep the noun phrase and the requested relation separate. Unknown modifiers
# stay on the multilingual search path, including negations and comparisons.
_SUBJECTS = {
    "توبہ": "التوبة", "سچی توبہ": "التوبة النصوح",
    "اخلاص": "الإخلاص", "ذکر": "الذكر", "ذکر قلبی": "ذكر القلب",
    "دل کا ذکر": "ذكر القلب", "خلوت": "الخلوة", "مراقبہ": "المراقبة",
    "مرید": "المريد", "سچے مرید": "المريد الصادق",
    "سچا مرید": "المريد الصادق", "سیدنا محمد سے محبت": "محبة النبي",
    "نبی کریم سے محبت": "محبة النبي", "رسول اللہ سے محبت": "محبة الرسول",
    "نماز": "الصلاة", "استغفار": "الاستغفار", "توکل": "التوكل",
    "دل کی صفائی": "تزكية القلب", "نفس": "النفس", "شکر": "الشكر",
    "حسد": "الحسد", "دعا": "الدعاء", "عبادت": "العبادة",
    "امید": "الرجاء", "خوف": "الخوف", "صبر": "الصبر",
}
_RELATIONS = {
    "شرائط": "شروط", "شرطیں": "شروط", "نشانیاں": "علامات",
    "علامات": "علامات", "پہچان": "علامات", "فضیلت": "فضل",
    "اجر": "ثواب", "اہمیت": "أهمية", "فائدہ": "فائدة", "مطلب": "معنى",
}
_FRAME = re.compile(
    r"(.+?) (?:کا|کے|کی) (?:(?:کیا|کون سی) (\S+) (?:ہے|ہیں)|"
    r"(\S+) (?:کیا|کون سی) (?:ہے|ہیں))"
)


def discovery_question(query):
    text = unicodedata.normalize("NFC", query).strip(" ؟?")
    text = " ".join(text.split())
    # An explicit spiritual-path context is implicit in the corpus. Keep
    # every other qualifier for the multilingual model.
    text = text.removeprefix("سلوک میں ")
    match = _FRAME.fullmatch(text)
    if not match:
        return None
    subject = _SUBJECTS.get(match[1])
    relation = _RELATIONS.get(match[2] or match[3])
    return f"ما {relation} {subject}" if relation and subject else None


# ---------------------------------------------------------------------------
# 2.10.23: Arabic rendering of free-form Urdu questions.
#
# Most Urdu questions are not one of the frames above.  Their content words
# are either Arabic loanwords and names written in Urdu letters (ابدال, جنت,
# فقراء, عمر بن عبدالعزیز) or native Urdu words.  The rendering maps Urdu
# letters to Arabic ones, keeps only words the Arabic corpus attests, replaces
# common native words through a general-purpose dictionary, and puts the
# matching Arabic interrogative in front.  The result is a discovery query:
# hits found through it are labelled urdu_to_arabic_discovery and are never
# literal matches of the user's wording.
# ---------------------------------------------------------------------------

_URDU_LETTER_MAP = str.maketrans({
    "ک": "ك", "ی": "ي", "ے": "ي", "ہ": "ه", "ۂ": "ه", "ۃ": "ة", "ۓ": "ئ",
    "ي": "ي",
})
# Letters that only occur in native Urdu words; such a word is never an
# Arabic loanword and is kept only through the dictionary below.
_URDU_ONLY_LETTERS = frozenset("ٹڈڑپچگژںھ")

# Question words, longest phrase first.  "کیا" is handled separately: at the
# start of a sentence it marks a yes/no question (هل), elsewhere it is "what".
_INTERROGATIVE_PHRASES = (
    ("کس وجہ سے", "لماذا"), ("کس لیے", "لماذا"), ("کس لئے", "لماذا"),
    ("کس طرح", "كيف"), ("کس نے", "من"), ("کس کو", "من"),
    ("کیوں", "لماذا"), ("کیسے", "كيف"), ("کیسی", "كيف"), ("کیسا", "كيف"),
    ("کب", "متى"), ("کہاں", "أين"), ("کتنا", "كم"), ("کتنی", "كم"),
    ("کتنے", "كم"), ("کون سا", "أي"), ("کون سی", "أي"), ("کون سے", "أي"),
    ("کون", "من"),
)

# General Urdu -> Arabic vocabulary (high-frequency native words of everyday
# and religious speech).  Language-level entries only: no page or book ids.
_DICTIONARY = {
    # relations asked about
    "مطلب": "معنى", "معنی": "معنى", "مراد": "المراد", "نشانی": "علامة",
    "نشانیاں": "علامات", "شرائط": "شروط", "شرطیں": "شروط", "فضیلت": "فضل",
    "فائدہ": "فائدة", "فائدے": "فائدة", "اہمیت": "أهمية", "وجہ": "سبب",
    "حکم": "حكم", "فرق": "الفرق", "تعریف": "تعريف", "ذمہ داری": "المسؤولية",
    # people
    "لوگ": "الناس", "لوگوں": "الناس", "آدمی": "الإنسان", "انسان": "الإنسان",
    "عورت": "المرأة", "عورتیں": "النساء", "عورتوں": "النساء", "مرد": "الرجل",
    "بچہ": "الطفل", "بچے": "الأطفال", "بچوں": "الأطفال", "بیٹا": "الابن",
    "بیٹے": "الابن", "بیٹی": "البنت", "باپ": "الأب", "والد": "الوالد",
    "ماں": "الأم", "والدہ": "الوالدة", "بھائی": "الأخ", "بہن": "الأخت",
    "بیوی": "الزوجة", "شوہر": "الزوج", "دوست": "الصديق", "بادشاہ": "الملك",
    "فرشتہ": "الملك", "فرشتے": "الملائكة", "خدا": "الله",
    # body and world
    "دل": "القلب", "آنکھ": "العين", "آنکھیں": "العين", "ہاتھ": "اليد",
    "پاؤں": "القدم", "چہرہ": "الوجه", "خون": "الدم", "زبان": "اللسان",
    "آسمان": "السماء", "زمین": "الأرض", "سورج": "الشمس", "چاند": "القمر",
    "ستارہ": "النجم", "ستارے": "النجوم", "درخت": "الشجرة", "پہاڑ": "الجبل",
    "دریا": "النهر", "سمندر": "البحر", "پانی": "الماء", "آگ": "النار",
    "ہوا": None, "جانور": "الحيوان", "گھر": "البيت", "دروازہ": "الباب",
    "راستہ": "الطريق", "راستے": "الطريق",
    # time
    "دن": "يوم", "رات": "الليل", "صبح": "الصبح", "شام": "المساء",
    "سال": "سنة", "مہینہ": "شهر", "مہینے": "شهر", "پہلے": "قبل",
    # deeds, states and qualities
    "نام": "اسم", "بات": "الكلام", "باتیں": "الكلام", "آواز": "الصوت",
    "کام": "العمل", "کھانا": "الطعام", "پیسہ": "المال", "پیسے": "المال",
    "خواب": "المنام", "نیند": "النوم", "موت": "الموت", "جان": None,
    "دوزخ": "جهنم", "جہنم": "جهنم", "روزہ": "الصيام", "روزے": "الصيام",
    "زکوۃ": "الزكاة", "زکات": "الزكاة", "نماز": "الصلاة", "گناہ": "الذنب",
    "گناہوں": "الذنوب", "نیکی": "الخير", "نیکیاں": "الخيرات", "بھلائی": "الخير",
    "برائی": "الشر", "سچ": "الصدق", "سچا": "الصادق", "سچی": "الصادقة",
    "سچے": "الصادق", "جھوٹ": "الكذب", "پیار": "المحبة", "ڈر": "الخوف",
    "خوشی": "الفرح", "زندہ": "حي", "زندگی": "الحياة", "بڑا": "كبير",
    "بڑی": "كبيرة", "بڑے": "كبار", "چھوٹا": "صغير", "چھوٹی": "صغيرة",
    "پہلا": "أول", "پہلی": "أول", "آخری": "آخر", "اچھا": "حسن", "اچھی": "حسنة",
    "اچھے": "حسن", "برا": "سوء", "بری": "سوء", "برے": "سوء", "زیادہ": "أكثر",
    "ہر": "كل", "صرف": "فقط", "یاد": "تذكر", "رنگ": "لون", "رنگوں": "ألوان",
    "مرضی": "رأي", "بغیر": "بغير", "نبی کریم": "النبي",
    "آیت": "آية", "آیات": "الآيات", "آیتوں": "الآيات", "حج": "الحج", "حق": "الحق",
    # numbers
    "ایک": "واحد", "تین": "ثلاثة", "چار": "أربعة", "پانچ": "خمسة",
    "سات": "سبعة", "دس": "عشرة", "سو": None, "ہزار": "ألف",
}
_RELATION_WORDS = frozenset({"مطلب", "معنی", "مراد", "نشانی", "نشانیاں", "شرائط", "شرطیں",
                             "فضیلت", "فائدہ", "فائدے", "اہمیت", "وجہ", "حکم", "فرق", "تعریف"})
# Native verb stems (Urdu letters make a prefix match safe):
# دیکھنا/دیکھا/دیکھتے -> رؤية.
_VERB_STEMS = (
    ("دیکھ", "رؤية"), ("سمجھ", "فهم"), ("پڑھ", "قراءة"), ("لکھ", "كتب"),
    ("مانگ", "طلب"), ("پکار", "نداء"), ("چھوڑ", "ترك"), ("جاگ", "اليقظة"),
    ("پوچھ", "سؤال"), ("سیکھ", "تعلم"), ("سکھا", "تعليم"), ("ہنس", "ضحك"),
    ("کھا", "أكل"), ("بیٹھ", "جلوس"), ("اٹھ", "قيام"), ("بھیج", "إرسال"),
    ("ڈھونڈ", "بحث"), ("بھول", "نسيان"), ("چڑھ", "صعود"),
)
# Context words that carry no searchable content in a question.
_DROP = frozenset("""
ہوئے ہوا ہوئی ہوں سکتا سکتی سکتے جا جاتا جاتی جاتے جائے جائیں لے لیا لی لیتے
کر کرکے کرنے کرتے کرتی کرتا کیے کی کیا والے والا والی آپس دور زمانے زمانہ
واقعی کوئی کچھ بہت یا اور نہیں نہ تو ہی بھی پر تک سے میں کو نے کا کے ہے ہیں
تھا تھی تھے یہ وہ ان اس اپنی اپنا اپنے جو جس جب کہ بارے متعلق ساتھ لیے لئے
چاہیے چاہئے دیا دی دیے دیں رہا رہی رہے گیا گئی گئے ہوتا ہوتی ہوتے ہو
حضرت جناب اسے انہیں انہوں اسی یہی وہی جنہوں جسے جنہیں انہی
آئے آیا آئی آتے آتی آتا آئیں گا گی گے
""".split())


# Urdu spellings of Arabic proper names that the letter map cannot reach.
_NAMES = {
    "جبرائیل": "جبريل", "جبریل": "جبريل", "میکائیل": "ميكائيل",
    "عزرائیل": "عزرائيل", "اسرافیل": "إسرافيل", "حوا": "حواء",
    # Standalone علی is the name (the Urdu preposition is پر).
    "علی": "علي",
}


def _clean(query):
    text = unicodedata.normalize("NFC", query).replace("\u0670", "")
    text = re.sub(r"[؟?!،,.;:«»\"'()]", " ", text)
    return " ".join(text.split())


def _arabic_form(token):
    """(corpus spelling, strong) for an Urdu-written loanword, or (None, False).

    ``strong`` is False when the spelling was reached only through an ending
    substitution (ے -> ه, nisba ی -> ية or bare stem): such a word alone is
    too weak to make a question answerable (نیلے is not نيله).
    """
    from app.core.arabic_utils import normalize_search_text
    from app.core.query_terms import _attested_form, corpus_documents
    if any(ch in _URDU_ONLY_LETTERS for ch in token):
        return None, False
    mapped = token.translate(_URDU_LETTER_MAP)
    broad = normalize_search_text(mapped, level="broad")
    if len(broad) < 3:
        return None, False
    # Urdu writes the Arabic feminine ending as ت (جنت, حکومت).
    strong = [broad[:-1] + "ه", broad] if broad.endswith("ت") else [broad]
    weak = []
    # Final ے is never Arabic ي (تالے is not التالي): only the oblique
    # reading below is tried.
    if token.endswith("ے"):
        strong = []
    # The oblique ending ے stands for ہ (مسئلہ -> مسئلے); the nisba ی is
    # Arabic ي, ية, or marks an adjective of a noun (اختلافی -> اختلاف).
    if token.endswith("ے"):
        weak.append(broad[:-1] + "ه")
    if token.endswith("ی"):
        weak.append(broad + "ه")
        if len(broad) >= 6:
            weak.append(broad[:-1])
    # Urdu writes عبدالعزیز as one word; the books mostly write عبد العزيز.
    if broad.startswith("عبدال") and len(broad) > 6:
        rest = _attested_form(broad[3:])
        if rest and corpus_documents(rest) >= corpus_documents(broad):
            return "عبد " + rest, True
    for group, is_strong in ((strong, True), (weak, False)):
        best, best_count = None, 0
        for candidate in group:
            form = _attested_form(candidate)
            if not form:
                continue
            # Prefer the spelling the books use most, with or without the
            # article (Urdu drops it: اصحاب کہف = أصحاب الكهف), unless the
            # user wrote it.
            variants = ((form,) if broad.startswith("ال")
                        else (form, form[2:] if form.startswith("ال") else "ال" + form))
            for variant in variants:
                count = corpus_documents(variant)
                if count > best_count:
                    best, best_count = variant, count
        if best:
            return best, is_strong
    return None, False


def _phrase_in_corpus(phrase):
    return _phrase_pages(phrase) > 0


@lru_cache(maxsize=4096)
def _fts_pages(token):
    from app.services import library_db as db
    try:
        return db._connection().execute(
            "SELECT count(*) FROM pages_fts WHERE pages_fts MATCH ?", [f'"{token}"']
        ).fetchone()[0]
    except Exception:
        return 0


def _surface_spelling(word):
    """Urdu ی and ہ each stand for two Arabic letters (ي/ى, ه/ة), and Urdu
    alif carries no hamza; the literal index keeps these apart, so use the
    spelling the books use most."""
    mapped = word.translate(_URDU_LETTER_MAP)
    alternatives = {mapped}
    if mapped.endswith("ي"):
        alternatives.add(mapped[:-1] + "ى")
    if mapped.endswith("ه"):
        alternatives.add(mapped[:-1] + "ة")
    # Urdu rarely writes hamza on alif (ان for أن, اسلام for إسلام).
    if mapped.startswith("ا"):
        alternatives |= {"أ" + a[1:] for a in alternatives} | {"إ" + a[1:] for a in alternatives}
    best = max(sorted(alternatives), key=_fts_pages)
    # Urdu joins عبد to the divine name (عبدالعزیز); use the books' usual form.
    if best.startswith("عبدال") and len(best) > 6:
        split = "عبد " + best[3:]
        if _phrase_pages(split) > _fts_pages(best):
            return split
    return best


@lru_cache(maxsize=1024)
def _phrase_pages(phrase):
    from app.services import library_db as db
    expression = db._fts_expression([phrase], "OR", "exact_phrase")
    try:
        return db._connection().execute(
            "SELECT count(*) FROM pages_fts WHERE pages_fts MATCH ?", [expression]
        ).fetchone()[0] if expression else 0
    except Exception:
        return 0


_ARABIC_INNER = frozenset({"ان", "من", "فی", "علی", "الی", "عن", "و", "لا", "ما"})


def _literal_spelling(form):
    """The books' own spelling of a broad-normalised word (الهدي -> الهدى,
    وفاه -> وفاة, اسلام -> إسلام), so literal routes can match it."""
    alternatives = {form}
    if form.endswith("ي"):
        alternatives.add(form[:-1] + "ى")
    if form.endswith("ه"):
        alternatives.add(form[:-1] + "ة")
    head = 2 if form.startswith("ال") else 0
    if form[head:head + 1] == "ا":
        alternatives |= {a[:head] + h + a[head + 1:] for a in alternatives for h in "أإ"}
    def weight(word):
        bare = word[2:] if word.startswith("ال") else word
        score = _fts_pages(bare) + _fts_pages("ال" + bare)
        # ي is the default reading of Urdu ی (nisba adjectives: فقهي);
        # ى must be clearly the books' usual spelling to replace it.
        return score / 2 if word.endswith("ى") else score
    return max(sorted(alternatives), key=weight)


def _quoted_arabic_phrases(words):
    """Arabic phrases quoted inside an Urdu question (titles, verses, names).

    A run of words written without Urdu-only letters and outside the Urdu
    function words, two to six words long, that occurs verbatim in the books
    (سلام علی نبع الہدی, توحدت من الشرک, یوم الجمع).
    """
    from app.core.arabic_utils import normalize_search_text
    runs, run = [], []
    for word in words + [None]:
        # Arabic particles inside a quotation (ان، من، علی) are also Urdu
        # words; they may join a run but never start or end a phrase.
        mappable = (word is not None
                    and (word not in _DROP or word in _ARABIC_INNER)
                    and word not in _DICTIONARY
                    and not any(ch in _URDU_ONLY_LETTERS for ch in word))
        if mappable:
            run.append(word)
            continue
        if len(run) >= 2:
            runs.append(run)
        run = []
    found = []
    checks = 0
    for run in runs:
        start = 0
        while start < len(run) - 1:
            hit = None
            for end in range(min(len(run), start + 6), start + 1, -1):
                checks += 1
                if checks > 20:
                    return found
                window = run[start:end]
                if window[0] in _ARABIC_INNER or window[-1] in _ARABIC_INNER:
                    continue
                phrase = " ".join(_surface_spelling(w) for w in window)
                if _phrase_in_corpus(phrase):
                    hit = (window, phrase)
                    break
            if hit:
                found.append(hit)
                start += len(hit[0])
            else:
                start += 1
    return found


def arabic_rendering(query):
    """Arabic discovery query for a free-form Urdu question, or None.

    Returns None for text that is not Urdu, is not a question, or has no
    content word the Arabic corpus attests (so nonsense stays nonsense).
    """
    from app.core.query_terms import is_urdu, urdu_function_words
    from app.core.arabic_utils import normalize_search_text
    if not query or not is_urdu(query):
        return None
    raw = unicodedata.normalize("NFC", query).strip()
    text = _clean(raw).removeprefix("سلوک میں ")
    words = text.split()
    question = raw.endswith(("؟", "?")) or any(w in {"کیا", "کیوں", "کیسے", "کب", "کہاں", "کون", "کتنا", "کتنی", "کتنے"} for w in words)
    if not question or not words:
        return None
    interrogative = None
    padded = f" {text} "
    for phrase, arabic in _INTERROGATIVE_PHRASES:
        if f" {phrase} " in padded:
            interrogative = interrogative or arabic
            padded = padded.replace(f" {phrase} ", " ")
    if interrogative is None and "کیا" in words:
        interrogative = "هل" if words[0] == "کیا" else "ما"
    # Multi-word glosses first (existing concept subjects, ذمہ داری ...).
    relations, content = [], []
    covered = total = 0
    anchored = False
    phrases = sorted(((u, a) for u, a in _SUBJECTS.items() if " " in u), key=lambda p: -len(p[0]))
    phrases += [(u, a) for u, a in _DICTIONARY.items() if " " in u and a]
    for urdu, arabic in phrases:
        if f" {urdu} " in padded:
            content.append(arabic)
            padded = padded.replace(f" {urdu} ", " ")
            covered += len(urdu.split())
            total += len(urdu.split())
            anchored = True
    function_words = urdu_function_words()
    tokens = padded.split()
    quoted = _quoted_arabic_phrases(tokens)
    quoted_words = set()
    for window, phrase in quoted:
        content.append(phrase)
        quoted_words.update(window)
        covered += len(window)
        total += len(window)
        anchored = True
    for token in tokens:
        if token in quoted_words or token in _DROP:
            continue
        if token in _RELATIONS or token in _RELATION_WORDS:
            relations.append(_RELATIONS.get(token) or _DICTIONARY[token])
            continue
        if (token not in _NAMES and token not in _SUBJECTS and token not in _DICTIONARY
                and normalize_search_text(token, level="broad") in function_words):
            continue
        total += 1
        arabic, strong = None, True
        if token in _NAMES:
            arabic = _NAMES[token]
        elif token in _SUBJECTS:
            arabic = _SUBJECTS[token]
        elif token in _DICTIONARY:
            arabic = _DICTIONARY[token]
            if arabic is None:
                total -= 1  # deliberately ignored word
                continue
        else:
            arabic = next((a for u, a in _VERB_STEMS if token.startswith(u)), None)
            if arabic is None:
                form, strong = _arabic_form(token)
                arabic = _literal_spelling(form) if form else None
        if arabic:
            content.append(arabic)
            covered += 1
            anchored = anchored or strong
    content = list(dict.fromkeys(content))
    relations = [r for r in dict.fromkeys(relations) if r not in content]
    # The rendering must stand for the question: an anchor the books know
    # and at least two in five of its content words (a question about dancing
    # cats on the moon is not a question about the moon).
    if not content or not anchored or (total and covered / total < 0.4):
        return None
    head = [interrogative or "ما"] + relations
    return " ".join(head + content) + "؟"
