"""Text normalisation shared by fetch, align, tagging and search.

Normalisation removes Unicode punctuation/symbol categories (P*, S*) and keeps letters, digits and
combining marks, so Devanagari and Gurmukhi vowel signs survive (a `[^\\w\\s]` regex would strip them).
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_ASPIRATES = (("chh", "c"), ("ch", "c"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("th", "t"),
              ("dh", "d"), ("bh", "b"), ("ph", "f"), ("jh", "j"))
_LETTERS = (("ck", "k"), ("w", "v"), ("z", "j"), ("q", "k"), ("y", "i"), ("x", "ks"))
_VOWELS = (("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("ei", "i"), ("ai", "e"), ("au", "o"))


def norm(text: str) -> str:
    """Lowercase, drop punctuation/symbols, collapse whitespace."""
    s = unicodedata.normalize("NFKC", text or "").casefold()
    s = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in s)
    return " ".join(s.split())


def phon_word(word: str) -> str:
    """Rough phonetic key for romanised Hindi/Punjabi: kala == kaala, chasma == chashma."""
    w = norm(word).replace(" ", "")
    if not w.isascii():
        return w
    for table in (_ASPIRATES, _LETTERS, _VOWELS):
        for a, b in table:
            w = w.replace(a, b)
    w = re.sub(r"(.)\1+", r"\1", w)
    return re.sub(r"h$", "", w) or w


def phon(text: str) -> str:
    return " ".join(phon_word(w) for w in norm(text).split())


def ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def similar(a: str, b: str) -> float:
    """Title-like similarity: the better of the plain and the phonetic comparison."""
    return max(ratio(norm(a), norm(b)), ratio(phon(a), phon(b)))


def latin_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 1.0
    return sum(1 for c in letters if c.isascii() or "LATIN" in unicodedata.name(c, "")) / len(letters)
