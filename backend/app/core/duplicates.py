"""Detect source pages that the digitised edition repeats verbatim.

The HTML of b06 (النظام الإداري واللائحة) repeats a 141-page block: seq 519-659
re-print seq 378-518 word for word under a restarted printed numbering.  Each
repeated page doubled every hit, count and census figure in that range.

A repeat is recorded only for a *run* of at least ``MIN_RUN`` consecutive pages
that recur at one fixed seq offset.  A single repeated page is left alone: a
litany or prayer may legitimately be printed twice in a devotional book, and
that is for a human reviewer to decide.  The page that closes a run may be a
truncated copy of its counterpart; it joins the run when its whole text is
contained in that counterpart.

Repeated pages stay in ``pages`` (citations and ``get_page`` keep working) but
are left out of the full-text index, the discovery/evidence indexes and the
semantic body scope, so every search and census counts the text once.
"""
from __future__ import annotations

import hashlib
import re

MIN_RUN = 3
MIN_CHARS = 200

_SPACE = re.compile(r"\s+")


def _normal(text: str) -> str:
    return _SPACE.sub(" ", text or "").strip()


def detect_duplicate_pages(pages: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
    """Return (seq, duplicate_of_seq, relation) for one book's pages.

    ``pages`` is [(seq, text), ...] in seq order.  relation is "identical" or
    "contained" (a truncated repeat at the end of a run).
    """
    first_seen: dict[str, int] = {}
    offsets: dict[int, int] = {}
    texts = {seq: _normal(text) for seq, text in pages}
    for seq, _ in pages:
        text = texts[seq]
        if len(text) < MIN_CHARS:
            continue
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
        if digest in first_seen:
            offsets[seq] = seq - first_seen[digest]
        else:
            first_seen[digest] = seq

    results: list[tuple[int, int, str]] = []
    seqs = sorted(offsets)
    i = 0
    while i < len(seqs):
        start = seqs[i]
        offset = offsets[start]
        j = i
        while j + 1 < len(seqs) and seqs[j + 1] == seqs[j] + 1 and offsets[seqs[j + 1]] == offset:
            j += 1
        run = seqs[i:j + 1]
        if len(run) >= MIN_RUN:
            results.extend((seq, seq - offset, "identical") for seq in run)
            # Extend across truncated copies at either end of the run.
            for step in (1, -1):
                edge = run[-1] if step == 1 else run[0]
                seq = edge + step
                while seq in texts and seq not in offsets:
                    copy, original = texts[seq], texts.get(seq - offset, "")
                    if len(copy) < MIN_CHARS or copy not in original:
                        break
                    results.append((seq, seq - offset, "contained"))
                    seq += step
        i = j + 1
    return sorted(results)
