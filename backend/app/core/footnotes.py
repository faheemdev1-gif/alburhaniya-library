"""Locate explicit end-of-page footnote sections.

A horizontal rule is only a footnote separator when it actually introduces
footnotes.  The corpus also uses rules for other purposes, and treating those
as footnotes silently removed real text from search, counts and semantic
scopes:

* the Dīwān (b14) closes sections with an ornament ``**------***------**``;
  every bayt after it was tagged as a footnote and became unsearchable;
* the sharḥ volumes (b20–b25) separate commentary entries with a dash rule
  followed by the next qaṣīda heading or bayt reference (``119 ق 1:``);
* dialogue books (b37, b38, b40, b41, b26, b31) and b01/b07/b16 use dash or
  tatweel runs as prose punctuation.

Underscore rules (``__________``) are always followed by numbered footnotes
in this corpus and stay authoritative.  Dash and tatweel rules qualify only
when a footnote marker such as ``(1)`` or ``1 `` follows immediately; a
tatweel rule also qualifies when citation apparatus follows (unnumbered
footnote continuations in the b10 critical edition).
"""
from __future__ import annotations

import re
from functools import lru_cache

_RULE = re.compile(r"_{5,}|ـ{5,}|-{8,}")
# ``(1)``, ``1 ``, ``... 1 ``, ``3 - `` ; one or two digits only.
_FOOTNOTE_MARKER = re.compile(
    r"[\s.…]*\(?\s*[0-9٠-٩۰-۹]{1,2}\s*\)?(?=[\s\-–:.)،]|$)"
)
# Unnumbered footnote continuations in the critical edition (b10) start with
# citation apparatus: ``(2/ 673)``, ``ج 4 ص 215``, ``أخرجه``, ``انظر (``.
_APPARATUS_CUE = re.compile(
    r"\(\s*[0-9٠-٩]+\s*/\s*[0-9٠-٩]+\s*\)|ج\s*[0-9٠-٩]+\s*ص\s*[0-9٠-٩]+|أخرجه|انظر\s*\("
)
# Commentary cross-references such as ``119 ق 1:`` or ``119 - 120 ق 1``.
_QASIDA_REFERENCE = re.compile(
    r"[\s.…]*[0-9٠-٩۰-۹]{1,3}\s*(?:[-–]\s*[0-9٠-٩۰-۹]{1,3}\s*)?ق\s"
)


def _is_ornament(text: str, start: int, end: int) -> bool:
    """Dash runs bracketed by asterisks are decorative section ornaments."""
    return "*" in text[max(0, start - 3):start] or "*" in text[end:end + 3]


@lru_cache(maxsize=16384)
def footnote_boundary(text: str) -> int | None:
    """Return the offset where an explicit footnote section starts, if any."""
    if not text:
        return None
    for match in _RULE.finditer(text):
        if match.group()[0] == "_":
            return match.start()
        if _is_ornament(text, match.start(), match.end()):
            continue
        rest = text[match.end():]
        if _QASIDA_REFERENCE.match(rest):
            continue
        if _FOOTNOTE_MARKER.match(rest):
            return match.start()
        if match.group()[0] == "ـ" and _APPARATUS_CUE.search(rest[:400]):
            return match.start()
    return None


def has_footnotes(text: str) -> bool:
    return footnote_boundary(text or "") is not None


def without_footnotes(text: str) -> str:
    """Body text before an explicit footnote section."""
    boundary = footnote_boundary(text or "")
    return (text or "")[:boundary].rstrip() if boundary is not None else (text or "")
