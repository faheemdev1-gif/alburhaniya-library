"""Language-level discovery rules, not assertions of quotation equivalence."""
from functools import lru_cache
import re
from app.core.arabic_utils import safe_tokens,normalize_search_text
# Ruling and stance words frame a question (Q-1); they are not its subject.
RULING_WORDS=set('حرام حلال يجوز تجوز جائز جايز مكروه مباح واجب يمكن ممكن ينبغي يجب'.split())
FUNCTION_WORDS=set('ما ماذا هل كيف لماذا متى أين اين من في على إلى الى عن مع و أو أم ثم هذا هذه ذلك تلك هو هي هم هن نحن أنا انا أنت انت الذي التي الذين إن أن كان كانت يكون وهل وما وهو وهي به بها لهم له لها عليه عليها عليهم لكي حتى عند بين كل أي اي ولا إلا لا لم لن بس لو لما عشان إزاي ازاي إيه ايه ليه عايز عاوز أعمل اعمل بماذا'.split())
FUNCTION_WORDS|=RULING_WORDS
FUNCTION_WORDS |= set('التي تدل حتى تكون مجرد وحدها وحده سيدنا انشغال الجوارح'.split())
KEYS={normalize_search_text(t,level='broad') for t in FUNCTION_WORDS}
FRAMES=sorted(['إيه رأي مولانا في','ما حقيقة','ما المراد بـ','ما المراد ب','ما المراد','ما المقصود بـ','ما المقصود ب','ما المقصود','ما ثواب','ما فضل','ما فائدة','ما أثر','ما هي','ما هو','ما حكم','ما معنى','ما الفرق بين','كيف يفرق الشيخ بين','كيف يفرق بين','كيف يجمع السالك بين','كيف يجمع بين','كيف يميز السالك بين','كيف يميز بين','كيف أميز بين','كيف يختلف','ما التوازن بين','لماذا تعد','لماذا يعتبر','إيه أعمل','ما','كيف','هل','لماذا','متى','ماذا','بماذا','إيه','ايه','عايز','عاوز','ليه','إزاي','ازاي'],key=len,reverse=True)
_PAIR = re.compile(r'(?:الفرق|التوازن|يفرق|يجمع|يميز|أميز)\s+(?:(?:الشيخ|السالك)\s+)?بين\s+([ء-ي]+)\s+و\s*([ء-ي]+)')
_VERSUS = re.compile(r'([ء-ي]+)\s+(?:عن|من)\s+([ء-ي]+)')
_MEANING_VERSUS = re.compile(r'معنى\s+([ء-ي]+)\s+وكيف\s+يختلف\s+عن\s+([ء-ي]+)')
# These are discovery-only families. Source text and literal counts are never
# rewritten to a synonym or a different spelling.
# Source-attested vocabulary for candidate discovery only. Literal search and
# occurrence counts continue to use the caller's original surface form.
DISCOVERY_VARIANTS = {
 'تدخين': ('سجاير','الدخان','الشيشة'),
 'سجاير': ('تدخين','الدخان','الشيشة'),
 'شيشة': ('تدخين','سجاير','الدخان'),
 'السجائر': ('سجاير','سيجارة','تدخين'),
 'سجائر': ('سجاير','سيجارة','تدخين'),
 'دخان': ('تدخين','سجاير','سيجارة','الشيشة'),
 # The Prophet is named both ways; dreams are spoken of as نوم and منام.
 'رسول': ('نبي',),
 'نبي': ('رسول',),
 'نوم': ('منام',),
 'منام': ('نوم',),
 'سيجارة': ('سجاير','السجائر','تدخين'),
 'مجالسة': ('صحبة','الصحبة','مصاحبة','ملازمة'),
 'صحبة': ('مجالسة','مصاحبة','ملازمة'),
 'مصاحبة': ('مجالسة','صحبة','ملازمة'),
 'ثواب': ('فضل','أفضل','أجر'),
 'فضل': ('ثواب','أفضل','أجر'),
 'أجر': ('ثواب','فضل'),
 'رؤية': ('رؤيا','يرى','رأى'),
 'رؤيا': ('رؤية','يرى','رأى'),
 'يرى': ('رؤية','رؤيا','رأى'),
 'خشية': ('خوف',), 'خوف': ('خشية',),
 'أمل': ('رجاء',), 'رجاء': ('أمل',),
 'درجات': ('مراتب',), 'مراتب': ('درجات',),
 'علاج': ('دواء','تخلص'), 'دواء': ('علاج',), 'تخلص': ('علاج',),
 'محمد': ('النبي','الرسول'), 'النبي': ('محمد','الرسول'),
 'الرسول': ('محمد','النبي'),
 'صادق': ('صدق',), 'صدق': ('صادق',),
 'محبة': ('حب',), 'حب': ('محبة',),
 'ثناء': ('مدح','رياء'), 'أخلص': ('إخلاص','الإخلاص'),
 'يحب': ('حب','محبة'), 'علامات': ('علامة',),
 'المشايخ': ('الشيخ','شيخ'), 'مشايخ': ('شيخ',),
 'الفواتح': ('الفاتحة','فاتحة'), 'فواتح': ('الفاتحة','فاتحة'),
 'بقلبي': ('القلب','بقلبه'), 'بقلبه': ('القلب','بقلبي'),
 'يخشى': ('خشية','الخوف'), 'يرجو': ('رجاء','الرجاء'),
}

def synonym_variants(term):
 """Source-attested discovery aliases for a noun with or without ال."""
 word=normalize_search_text(term,level='broad')
 base=word[2:] if word.startswith('ال') and len(word)>4 else word
 variants=DISCOVERY_VARIANTS.get(word,()) or DISCOVERY_VARIANTS.get(base,())
 return tuple(dict.fromkeys(v for synonym in variants for v in
                            (synonym,'ال'+synonym if not synonym.startswith('ال') else synonym)))
DISCOVERY_VARIANTS = {
 normalize_search_text(key,level='broad'): tuple(normalize_search_text(value,level='broad') for value in values)
 for key,values in DISCOVERY_VARIANTS.items()
}
_ROLE = r'(?:الشيخ|مولانا|المريد|السالك|العبد|الإنسان|الناس)'
_TRAILING_CONTEXT = re.compile(r'\s+(?:عند\s+الصوفية|في\s+طريق\s+(?:السلوك|القوم)|في\s+رحمته|من\s+الله)$')


_PREPOSITIONS={'من','في','إلى','الى','على','عن','مع','عند','لدى'}
_PRONOUN_SUFFIXES=('هما','هم','ها','كم','نا','ه','ي','ك')


@lru_cache(maxsize=4096)
def corpus_documents(form):
 """Pages containing a broad-normalised token (0 when the index is absent)."""
 try:
  from app.services import library_db as db
  row=db._connection().execute('SELECT documents FROM term_document_frequency WHERE term=?',
                               (normalize_search_text(form,level='broad'),)).fetchone()
  return int(row[0]) if row else 0
 except Exception:
  return 0


@lru_cache(maxsize=2048)
def phrase_pages(phrase):
 try:
  from app.services import library_db as db
  return len(db.search(query=phrase,search_mode='exact_phrase',limit=20,diversify_books=False))
 except Exception:
  return 0


def reduce_construct(part):
 """خوف العقاب -> الخوف when the construct phrase itself is rare.

 Established compounds (علم اليقين, شيخ الطريقة) occur as phrases and are
 kept whole; a rare construct names its head concept with a qualifier.
 """
 words=part.split()
 if len(words)!=2 or words[0].startswith('ال') or not words[1].startswith('ال'):return part
 head='ال'+words[0]
 # Established compounds occur as phrases on many pages (محبة الله 13,
 # علم اليقين 57); a rare construct (خوف العقاب 2) is a qualified head.
 if phrase_pages(part)<8 and corpus_documents(head)>=10:return head
 return part


def canonical_subject(part):
 """Map a possessed noun to its attested definite form: خوفه -> الخوف.

 Comparison matching uses exact source forms, so a pronoun-suffixed subject
 would otherwise require that exact possessive in the source. The rewrite is
 accepted only when the definite form is attested and more frequent in the
 corpus; literal search and counts never see it.
 """
 if ' ' in part or part.startswith('ال') or len(part)<4:return part
 for suffix in _PRONOUN_SUFFIXES:
  if part.endswith(suffix) and len(part)-len(suffix)>=3:
   stem=part[:-len(suffix)]
   for base in dict.fromkeys((stem[:-1]+'ة' if stem.endswith('ت') else stem,
                              stem[:-1]+'ء' if stem.endswith('ئ') or stem.endswith('ؤ') else stem,stem)):
    candidate='ال'+base
    if corpus_documents(candidate)>max(2,corpus_documents(part)):return candidate
   break
 return part


def comparison_subjects(query):
 """Extract the two requested concepts, without question-frame vocabulary."""
 q=normalize_search_text(query,level='safe')
 # Explicit contrast between doing a deed for God and for people's praise is
 # the sincerity/showing-off pair in the source vocabulary. This is a topic
 # expansion for discovery, not a claim that either source passage answers it.
 if re.search(r'عمل[هي]?\s+لله',q) and re.search(r'(?:مدح|ثناء)\s+الناس',q):
  return ['الإخلاص','الرياء']
 meaning=_MEANING_VERSUS.search(q)
 if meaning:parts=list(meaning.groups())
 else:
  # Combining two practices is a practical-relation question; keep its
  # intent concepts so an attested paraphrase of either practice can match.
  between=None if re.search(r'\b(?:(?:نجمع|يجمع)\s+(?:السالك\s+)?|(?:الخصام|النزاع|الخلاف|الصلح)\s+)بين\b',q) else re.search(r'\bبين\s+(.+)$',q)
  if between:
   payload=between.group(1)
   pair=re.search(r'\s+و(?=[ء-ي])',payload)
   parts=[payload[:pair.start()],payload[pair.start()+1:]] if pair else []
  else:
   arrival=re.search(r'(?:يصل|يبلغ)\s+(?:'+_ROLE+r'\s+)?إلى\s+(.+?)\s+بعد\s+(.+)$',q)
   direct=(re.search(r'(?:أميز|نميز|يميز)\s+(.+?)\s+(?:من|عن)\s+(.+)$',q)
           or re.search(r'يختلف\s+(.+?)\s+عن\s+(.+)$',q)
           # Preference verbs: "يغلّب/يرجح/يقدم/يفضل X على Y" or "X أم Y".
           or re.search(r'(?:يغل[ّ]?ب|يغلب|يرجح|يرجّح|يقدم|يقدّم|يفضل|يفضّل)\s+(?:'+_ROLE+r'\s+)?(.+?)\s+(?:أم|أو|على)\s+(.+)$',q)
           # "ما علاقة X بـY": the relation between two named concepts.
           or re.search(r'علاق[ةه]\s+(\S+(?:\s+\S+)?)\s+ب((?:ال)?[ء-ي]{3,})$',q)
           # "X أم Y" / "X أو Y" closing a question names two alternatives.
           or re.search(r'(?:^|\s)((?:ال)?[ء-ي]{3,})\s+(?:أم|أو)\s+((?:ال)?[ء-ي]{3,})$',q))
   parts=list(reversed(arrival.groups())) if arrival else list(direct.groups()) if direct else []
 if len(parts)!=2:return []
 cleaned=[]
 for part in parts:
  part=re.sub(r'^و(?=[ء-ي])','',part.strip())
  part=re.sub(r'^(?:مجرد|محض)\s+','',part)
  part=_TRAILING_CONTEXT.sub('',part).strip()
  part=re.sub(r'\s+(?:الحقيقي|الحقيقية)$','',part).strip()
  # A prepositional modifier ("خوفه من ربه", "الرجاء في رحمته") qualifies
  # the subject; the subject itself is the head noun before it.
  words=part.split()
  for i,w in enumerate(words[1:],1):
   if w in _PREPOSITIONS:part=' '.join(words[:i]);break
  cleaned.append(canonical_subject(part))
 if all(part.startswith('مقام ') for part in cleaned):cleaned=[part[5:] for part in cleaned]
 # Rare construct subjects reduce to their head noun, unless that would
 # merge the two sides into one concept.
 reduced=[reduce_construct(part) for part in cleaned]
 if normalize_search_text(reduced[0],level='broad')!=normalize_search_text(reduced[1],level='broad'):cleaned=reduced
 if any(not part or len(safe_tokens(part))>3 for part in cleaned):return []
 if normalize_search_text(cleaned[0],level='broad')==normalize_search_text(cleaned[1],level='broad'):return []
 return cleaned

def strip_attached_preposition(token):
 """بعين -> عين, بالسعي -> السعي, when the bare form is the attested word.

 A word that genuinely begins with ب/ل/ك (بركة, كلام) is kept because its
 own corpus frequency is not dwarfed by the stripped form's.
 """
 if len(token)<4 or token[0] not in 'بلك':return token
 rest=token[1:]
 if corpus_documents(rest)>=5 and corpus_documents(token)*5<corpus_documents(rest):return rest
 return token


def question_frame(query):
 """Separate the asked relation from source subjects before term extraction.

 These are grammatical frames, not query-to-page shortcuts. Unknown questions
 retain the older parser. Source-attested aliases remain discovery-only.
 """
 q=query.strip(' ؟?')
 # "ما هي فائدة الذكر" asks the same thing as "ما فائدة الذكر": the copula
 # هي/هو only links the interrogative to its predicate.  Parse the question
 # without it when that yields a recognised frame.
 copula=re.match(r'^ما\s+(?:هي|هو|هى)\s+(\S+\s+\S.*)$',q)
 if copula:
  frame=question_frame('ما '+copula.group(1))
  if frame:
   return dict(frame,frame_words=['ما',q.split()[1]]+[w for w in frame.get('frame_words',[]) if w!='ما'])
 patterns=(
  ('importance',r'^ما\s+أهمية\s+(.+?)(?:\s+ل(?:لسالك|لمريد))?$'),
  ('stance',r'^ما\s+(?:موقف|رأي)\s+(?:الشيخ|مولانا)\s+من\s+(.+)$'),
  ('signs',r'^ما\s+(?:علامات|صفات|دلائل)\s+(.+)$'),
 )
 for intent,regex in patterns:
  match=re.match(regex,q)
  if match:
   subject=match.group(1)
   return {'intent':intent,'slots':[subject], 'subject_phrase':subject,
           'frame_words':safe_tokens(q[:match.start(1)]),'cues':[],
           'presupposition':intent=='importance'}
 preference=re.match(r'^هل\s+(?:الأفضل|أولى)\s+(?:للمريد|للسالك|للإنسان)\s+أن\s+(.+?)\s+أو\s+(.+)$',q)
 if preference:
  slots=list(preference.groups())
  # These verb-to-noun bridges are attested discovery readings; they do not
  # claim that fear and hope are interchangeable or that a passage prefers one.
  predicates={'يخشى':'الخشية','يخاف':'الخوف','يطمع':'الرجاء','يرجو':'الرجاء'}
  concepts=[predicates.get(s.split()[0]) for s in slots]
  return {'intent':'preference','slots':slots,'subject_phrase':' و'.join(slots),
          'concept_subjects':concepts if all(concepts) and concepts[0]!=concepts[1] else [],
          'frame_words':['هل','الأفضل'],'cues':['أو'],'presupposition':False}
 coexist=re.match(r'^كيف\s+يكون\s+(.+?)\s+مع\s+(.+)$',q)
 if coexist:
  slots=list(coexist.groups())
  return {'intent':'coexistence','slots':slots,'subject_phrase':slots[0],
          'frame_words':['كيف','يكون'],'cues':['مع'],'presupposition':False}
 permission=re.match(r'^هل\s+يجوز\s+.+?\s+أن\s+(.+)$',q)
 if permission:
  return {'intent':'permission','slots':[permission.group(1)],'subject_phrase':permission.group(1),
          'frame_words':['هل','يجوز'],'cues':[],'presupposition':False}
 from app.services.intent_frames import parse_frame
 return parse_frame(query)


def without_copula(query):
 """Drop هي/هو in "ما هي فائدة ..." when the rest is a known question frame."""
 q=query.strip(' ؟?')
 match=re.match(r'^ما\s+(?:هي|هو|هى)\s+(\S+\s+\S.*)$',q)
 if not match:return query
 rewritten='ما '+match.group(1)
 if any(len(frame.split())>=2 and rewritten.startswith(frame+' ') for frame in FRAMES if frame not in {'ما هي','ما هو'}):
  return rewritten
 return query


def subject_phrase(query):
 query=without_copula(query).strip(' ؟?')
 subjects=comparison_subjects(query)
 if subjects:return ' و'.join(subjects)
 frame=question_frame(query)
 if frame and frame.get('concept_subjects'):return ' و'.join(frame['concept_subjects'])
 if frame and (not frame.get('policy_version') or frame['intent'] in {'condition','signs','identity'}):return frame['subject_phrase']
 # صفات asks for the relation; the following attested noun phrase is the
 # subject. Retaining صفات in the literal phrase loses المريد الصادق.
 query=re.sub(r'^ما\s+صفات\s+(?=\S+\s+\S+)', '', query)
 # In questions about observing a named night, the inflected verb is the
 # requested action, not a word that the source passage must contain.
 observance=re.match(r'^كيف\s+(?:أحيي|نحيي|يحيي|تحيي)\s+(ليلة\s+القدر)$',query)
 if observance:return observance.group(1)
 # In "what should X do so that Y is valid", Y is the subject. The
 # surrounding duty question is a frame, not a phrase to search verbatim.
 action=re.match(r'^ما\s+الذي\s+يجب\s+على\s+.+?\s+فعله\s+حتى\s+تصح\s+([ء-ي]+)$',query)
 if action:return 'شروط '+canonical_subject(action.group(1))
 query=re.sub(r'^(?:كيف\s+)?يتخلص\s+(?:'+_ROLE+r'\s+)?من\s+','',query)
 query=re.sub(r'^هل\s+يرى\s+(?:'+_ROLE+r'\s+)?','رؤية ',query)
 query=re.sub(r'^ما\s+(?:رأي|موقف)\s+(?:'+_ROLE+r')\s+في\s+','',query)
 for frame in FRAMES:
  if query.startswith(frame+' '):
   query=query[len(frame):].strip();break
 # Keep the noun phrase; a trailing request is a separate clause.
 query=re.split(r'\s+(?:وكيف|وهل|ولماذا|في طريق القوم)\b',query,maxsplit=1)[0]
 query=re.sub(r'\s+(?:عند الشيخ|مهمة للمريد|على قلب المريد)$','',query)
 if query.startswith('مجالسة '):query=re.sub(r'\s+في\s+تزكية\b.*$','',query)
 query=re.sub(r'\s+في\s+عبادته$','',query)
 query=re.sub(r'\s+صلى\s+الله\s+عليه\s+وسلم\b','',query)
 query=re.sub(r'^ب(?=الأعيان|المعنى|المقصود)', '', query)
 return ' '.join(strip_attached_preposition(t) for t in query.split())
def language_plan(query,keep_terms=()):
 query=without_copula(query)
 keep={normalize_search_text(t,level='broad') for t in keep_terms}
 frame=question_frame(query)
 source=(' '.join(frame['slots']) if frame and (not frame.get('policy_version') or frame['intent'] in {'condition','signs','identity'}) else subject_phrase(query))
 tokens=list(dict.fromkeys(safe_tokens(source)+[t for t in safe_tokens(query) if normalize_search_text(t,level='broad') in keep]))
 terms=[t for t in tokens if normalize_search_text(t,level='broad') not in KEYS or normalize_search_text(t,level='broad') in keep]
 if frame and frame['intent']=='merit':terms=[t for t in terms if t not in {'ينال'}]
 focus=re.match(r'^ما\s+(ثواب|فضل|أجر)\b',query)
 focus_word=focus.group(1) if focus else None
 if focus_word and focus_word not in terms:terms.append(focus_word)
 negation=any(t in safe_tokens(query) for t in ('لا','لم','لن','ولا','ليس')) or any(t.endswith('ش') and len(t)>4 for t in tokens)
 # Initial ما is an interrogative in these frames. Only a later ما can negate.
 negation=negation or bool(re.search(r'\S+\s+ما\s+',query))
 subjects=comparison_subjects(query)
 if frame and frame.get('concept_subjects'):
  subjects=frame['concept_subjects'];terms=subjects
 subject=subject_phrase(query)
 if subjects:terms=subjects
 observance=bool(re.search(r'(?:أحيي|نحيي|يحيي|تحيي)(?:ها)?\b',query) and re.search(r'ليلة\s+القدر',query))
 preference=bool(subjects and re.search(r'\b(?:يغلب|يرجح|يقدم|يفضل)\b',normalize_search_text(query,level='safe')))
 facets=(['merit'] if re.match(r'^ما\s+(?:فضل|ثواب|أجر)\b',query) else [])+(['observance'] if observance else [])+(['preference'] if preference else [])
 if not frame:
  conditional=re.match(r'^إذا\s+(.+?)\s+ف(هل|كيف)\s+(.+)$',query)
  if conditional:
   frame={'intent':'condition','slots':[conditional[1],conditional[3]],'subject_phrase':subject,
          'frame_words':['إذا'],'cues':['ف'+conditional[2]],'qualifiers':conditional[1],
          'presupposition':False,'policy_version':'frames-1.0'}
  else:
   from app.services.concept_links import query_groups
   if query_groups(query)==['heart_dhikr','commerce']:
    frame={'intent':'coexistence','slots':['heart_dhikr','commerce'],'subject_phrase':subject,
           'frame_words':[],'cues':[t for t in safe_tokens(query) if t in {'مع','وهو','وأنا','يمنعان'}],
           'presupposition':False,'policy_version':'frames-1.0'}
 if frame and frame['intent'] not in facets:facets.append(frame['intent'])
 return {'subject_phrase':subject,'terms':terms,'focus_word':focus_word,'dropped_function_words':[t for t in safe_tokens(query) if normalize_search_text(t,level='broad') in KEYS and normalize_search_text(t,level='broad') not in keep and t not in (frame or {}).get('cues',[])],'negation_present':negation,'comparison_subjects':subjects,'requested_facets':facets,'question_frame':frame}
def derived_nouns(word):
 """Verbal nouns of common derived verb patterns, kept only when attested.

 يجالس -> مجالسة/المجالسة, يتوكل -> التوكل, يستغفر -> الاستغفار,
 يستعد -> الاستعداد. These are discovery forms; the source text is untouched.
 """
 out=[]
 w=word
 if len(w)==5 and w[0] in 'يتن' and w[2]=='ا':            # يفاعل (form III)
  c1,c2,c3=w[1],w[3],w[4];out+=[f'م{c1}ا{c2}{c3}ة',f'{c1}{c2}{c3}ة']
 if len(w)==5 and w[:2] in ('يت','تت','نت'):              # يتفعّل (form V)
  out+=['ت'+w[2:],'ال'+w[2:]]                              # تأدب, الأدب
  # Only the definite root noun: a bare root can be a clitic homograph
  # (يتوكل -> وكل reads as و + كل "and every").
 if len(w)==6 and w[:3] in ('يست','تست','نست'):           # يستفعل (form X)
  out+=['است'+w[3:5]+'ا'+w[5]]
 if len(w)==5 and w[:3] in ('يست','تست','نست'):           # doubled form X
  out+=['است'+w[3:5]+'ا'+w[4]]
 # Reduplicated quadriliteral nouns have two verbal nouns, فعللة and فعلال:
 # الوسوسة / الوسواس, الزلزلة / الزلزال.
 core=w[2:] if w.startswith('ال') else w
 if len(core)==5 and core.endswith('ه') and core[0]==core[2] and core[1]==core[3]:   # وسوسه -> وسواس
  out+=[core[:3]+'ا'+core[3]]
 if len(core)==5 and core[3]=='ا' and core[0]==core[2] and core[1]==core[4]:         # وسواس -> وسوسة
  out+=[core[:3]+core[4]+'ة']
 kept=[]
 for noun in out:
  for form in ((noun,) if noun.startswith('ال') else (noun,'ال'+noun)):
   if corpus_documents(form)>=3:kept.append(form)
 return kept


@lru_cache(maxsize=4096)
def morphological_forms(term):
 word=normalize_search_text(term,level='broad');bases={word}
 # A word written with the article is a noun: التوكل must not become وكل
 # ("and every") nor التسليم become سليم by stripping a verb prefix.
 nominal=word.startswith(('ال','وال','بال','فال','لل'))
 # Broad normalisation writes ta marbuta as ه. That ه is part of the noun,
 # not a pronoun: الصدقة must not become صدق (truthfulness).
 marbuta=normalize_search_text(term,level='safe').endswith('ة')
 if word.startswith('ما') and word.endswith('ش') and len(word)>6:bases.add(word[2:-1])
 elif word.endswith('ش') and len(word)>4:bases.add(word[:-1])
 for value in tuple(bases):
  for prefix in ('وال','بال','فال','لل','ال','و','ف','ب','ل'):
   if value.startswith(prefix) and len(value)-len(prefix)>=3:bases.add(value[len(prefix):])
 for value in tuple(bases):
  for suffix in ('هما','هم','ها','نا','كم','ه','ي'):
   if suffix=='ه' and marbuta:continue
   if value.endswith(suffix) and len(value)-len(suffix)>=3:bases.add(value[:-len(suffix)])
 for value in tuple(bases):
  # Imperfect-verb prefixes. A leading ا is not stripped from verbal nouns
  # of the إفعال/افتعال/انفعال/استفعال patterns: الإنفاق is not النفاق.
  verbal_noun=value[:1]=='ا' and ((len(value)==5 and value[3]=='ا') or (len(value)==6 and value[4]=='ا') or value.startswith('است'))
  if value[:1] in ('ا','ت','ي','ن') and len(value)>=4 and not verbal_noun and not nominal:bases.add(value[1:])
 forms=set(bases)
 for value in tuple(bases):forms.update(synonym_variants(value))
 forms.update(derived_nouns(word))
 for value in bases:forms.update((value,'ال'+value,'ي'+value,'ت'+value))
 return tuple(sorted(forms,key=lambda x:(-len(x),x)))
