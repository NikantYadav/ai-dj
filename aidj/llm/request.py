"""Typed request -> planner request dict ({"track_hashes": [...]} or filter keys).

Grounding (the Melo lesson: never let the model invent catalogue items):
  * the schema gives `track_hashes` an enum of the candidate hashes handed to THIS call, and
    code re-checks every hash against the same list (any invented hash rejects the whole answer);
  * category / language / tag values must exist in the library;
  * the returned dict holds planner keys only, never explanations (the planner treats every
    non-empty key as a filter), and is empty-free.
Fallback: deterministic keyword matching with phonetic normalisation (Kala Chashma == KAALA_CHASMA).
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from ..planner.setplan import matches
from .client import GroundingError, LLMClient
from .library import as_track, view, vocabulary

PLANNER_KEYS = ("track_hashes", "category", "language", "tags_any", "exclude_tags",
                "energy_min", "energy_max")
MAX_NAMED = 3

SYSTEM = (
    "You translate one typed request from a DJ or guest into a structured request for a DJ "
    "program's own track optimiser. You never choose music from memory.\n"
    "Rules:\n"
    "- If the request names a specific song (or artist), or quotes a line of lyrics (the candidates "
    "carry a 'lyric match' note when they contain it), that appears in the candidate list, "
    "return its hash(es) in track_hashes and nothing else. Use ONLY hashes from the candidate list; "
    "if the song is not in the list, return an empty object.\n"
    "- Otherwise return filters: category (genre family), language (sung language), tags_any, "
    "exclude_tags, energy_min / energy_max (1..10). Use only the allowed values.\n"
    "- category and language are ANDed. For 'Punjabi' set category punjabi and leave language out.\n"
    "- 'More upbeat / faster / higher energy' means energy_min = current energy + 1. "
    "'Calmer / slower / chill' means energy_max = current energy - 1.\n"
    "- Never invent values. If you cannot map the request, return an empty object."
)

UP = {"upbeat", "faster", "hype", "hyper", "energetic", "louder", "banger", "bangers", "peak", "pump",
      "lit", "wild", "higher", "fire", "intense", "bounce", "bouncy", "party", "energy"}
DOWN = {"chill", "calm", "calmer", "slow", "slower", "mellow", "softer", "soft", "relax", "relaxing",
        "lower", "quiet", "quieter", "gentle", "easy", "cooler"}
STOP = set("""a an the and or of to for in on at by with from some something somethin more
play put plays next now after this that then please pls can could would you we us me my our
song songs track tracks tune tunes music one any another another's want like need give lets let
let's go drop throw queue add hear listen try something's a bit little very really much too
feat ft vs""".split())
ALIASES = {
    "category": {"bollywood": "bollywood", "filmi": "bollywood", "punjabi": "punjabi", "bhangra": "punjabi",
                 "romantic": "romantic_pop", "romance": "romantic_pop", "love": "romantic_pop",
                 "electronic": "electronic", "edm": "electronic", "techno": "electronic",
                 "house": "electronic", "other": "other"},
    "language": {"hindi": "hindi", "english": "english", "instrumental": "instrumental"},
}
HEADWORDS = {w for d in ALIASES.values() for w in d} | UP | DOWN
NEG = {"no", "not", "without", "except", "avoid", "dont", "don", "never", "nothing", "less", "skip"}


# --------------------------------------------------------------------------- lyric search (optional module)

LYRIC_MIN_SCORE = 0.5       # fallback only trusts a lyric hit at least this good (score assumed 0..1)
LYRIC_CUES = ("lyric", "goes", "line", "sings", "singing", "that says", "chorus", "hook", "\"", "\u2018", "\u201c")
MAX_LYRIC_HITS = 5


def lyric_hits(text: str, tracks: Optional[Iterable[Any]]) -> list[tuple[str, float, str]]:
    """aidj.lyrics.search_lyrics(text, tracks) -> [(hash, score, line)], best first. The module is
    imported lazily and everything about it is optional: missing module or any error means no hits."""
    pool = list(tracks or [])
    if not pool or not text.strip():
        return []
    try:
        from aidj.lyrics import search_lyrics
        raw = search_lyrics(text, pool)
        best: dict[str, tuple[str, float, str]] = {}
        for h, score, line in raw:
            if h not in best or float(score) > best[h][1]:
                best[h] = (str(h), float(score), str(line))
    except Exception:       # noqa: BLE001 - ImportError, or a lyrics bug: never break a request
        return []
    return sorted(best.values(), key=lambda x: -x[1])[:MAX_LYRIC_HITS]


def with_lyric_hits(cands: list[dict[str, Any]], hits: list[tuple[str, float, str]],
                    tracks: Optional[Iterable[Any]], exclude: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Candidates plus the lyric hits (unplayed only), each hit annotated with the matching line."""
    by = {c["hash"]: dict(c) for c in cands}
    pool = {t.content_hash: t for t in tracks or []}
    skip = set(exclude)
    for h, score, line in hits:
        if h in skip:
            continue
        if h not in by and h in pool:
            by[h] = view(pool[h])
        if h in by:
            by[h]["lyric_hit"] = line[:120]
    return list(by.values())


# --------------------------------------------------------------------------- text helpers

def phon(word: str) -> str:
    """Phonetic key: Kala == kaala, Chashma == chasma."""
    w = unicodedata.normalize("NFKD", word.lower())
    w = "".join(c for c in w if c.isalnum())
    for a, b in (("sh", "s"), ("ph", "f"), ("ck", "k"), ("w", "v"), ("z", "j"), ("q", "k")):
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", w)


def tokens(text: str, drop_stop: bool = True) -> list[str]:
    raw = re.findall(r"[^\W_]+", unicodedata.normalize("NFKD", text.lower()))
    return [phon(w) for w in raw if len(w) > 1 and not (drop_stop and w in STOP) and phon(w)]


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    return len(a) >= 3 and len(b) >= 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def _cover(have: list[str], want: list[str]) -> list[str]:
    """Which of `want` appear (fuzzily) in `have`."""
    return [w for w in want if any(_same(w, h) for h in have)]


# --------------------------------------------------------------------------- request helpers

def clean_request(req: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k in PLANNER_KEYS:
        v = req.get(k)
        if v is None or v == [] or v == "":
            continue
        out[k] = v
    return out


def matching(req: dict[str, Any], cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flt = {k: v for k, v in req.items() if k != "track_hashes"}
    if not flt:
        return []
    return [c for c in cands if matches(as_track(c), flt)]


def relax(req: dict[str, Any], cands: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    """Deterministically drop the least important constraints until something matches.
    category is never dropped. Returns (request, notes); an unmatched request comes back as is."""
    if "track_hashes" in req or matching(req, cands):
        return req, []
    cur, notes = dict(req), []
    # exclude_tags is never relaxed: "not explicit" must hold even when that leaves nothing
    for what, keys in (("energy window", ("energy_min", "energy_max")), ("tag filter", ("tags_any",)),
                       ("language", ("language",))):
        if any(k in cur for k in keys):
            for k in keys:
                cur.pop(k, None)
            notes.append(f"dropped {what}: nothing matched")
            if matching(cur, cands):
                return cur, notes
    return req, []


def describe(req: dict[str, Any], cands: list[dict[str, Any]]) -> str:
    by_hash = {c["hash"]: c for c in cands}
    if req.get("track_hashes"):
        names = [f"{by_hash[h]['title']}" + (f" - {by_hash[h]['artist']}" if by_hash[h]["artist"] else "")
                 for h in req["track_hashes"] if h in by_hash]
        return "Play next: " + "; ".join(names)
    bits = []
    for key, label in (("category", "category"), ("language", "language"), ("tags_any", "tags"),
                       ("exclude_tags", "not tags")):
        if req.get(key):
            bits.append(f"{label} {'/'.join(req[key])}")
    lo, hi = req.get("energy_min"), req.get("energy_max")
    if lo is not None and hi is not None:
        bits.append(f"energy {lo}-{hi}")
    elif lo is not None:
        bits.append(f"energy >= {lo}")
    elif hi is not None:
        bits.append(f"energy <= {hi}")
    hits = matching(req, cands)
    tail = f" ({len(hits)} track{'s' if len(hits) != 1 else ''}" + (
        ": " + ", ".join(h["title"] for h in hits[:3]) + ("..." if len(hits) > 3 else "") if hits else "") + ")"
    return "Steer next tracks: " + ", ".join(bits) + tail


@dataclass
class RequestResult:
    request: dict[str, Any]             # planner request ({} = not understood)
    summary: str                        # what it was interpreted as, built from the validated dict
    source: str                         # "llm" | "fallback"
    understood: bool
    error: Optional[str] = None         # why the LLM path was not used
    notes: list[str] = field(default_factory=list)

    def public(self) -> dict[str, Any]:
        return {"request": self.request, "summary": self.summary, "source": self.source,
                "understood": self.understood, "error": self.error, "notes": self.notes}


# --------------------------------------------------------------------------- LLM path

def schema_for(vocab: tuple[set[str], set[str], set[str]], hashes: list[str]) -> dict[str, Any]:
    cats, langs, tags = vocab
    props: dict[str, Any] = {"energy_min": {"type": "integer"}, "energy_max": {"type": "integer"}}
    if hashes:      # an empty enum is invalid: no candidates, no track_hashes property
        props["track_hashes"] = {"type": "array", "items": {"type": "string", "enum": hashes}}
    for key, values in (("category", cats), ("language", langs), ("tags_any", tags), ("exclude_tags", tags)):
        if values:
            props[key] = {"type": "array", "items": {"type": "string", "enum": sorted(values)}}
    return {"type": "object", "additionalProperties": False, "properties": props}


def validate(out: dict[str, Any], vocab: tuple[set[str], set[str], set[str]],
             hashes: list[str]) -> dict[str, Any]:
    """Grounding re-check in code. Raises GroundingError/ValueError; returns a clean planner dict."""
    unknown_keys = set(out) - set(PLANNER_KEYS)
    if unknown_keys:
        raise ValueError(f"unexpected keys {sorted(unknown_keys)}")
    cats, langs, tags = vocab
    req: dict[str, Any] = {}
    named = out.get("track_hashes") or []
    if not isinstance(named, list) or not all(isinstance(h, str) for h in named):
        raise ValueError("track_hashes must be a list of strings")
    invented = [h for h in named if h not in set(hashes)]
    if invented:
        raise GroundingError(f"track hashes not in the candidate list: {invented}")
    if named:                                   # a named track is the whole request
        return {"track_hashes": list(dict.fromkeys(named))[:MAX_NAMED]}
    for key, allowed in (("category", cats), ("language", langs), ("tags_any", tags), ("exclude_tags", tags)):
        vals = out.get(key) or []
        if not isinstance(vals, list):
            raise ValueError(f"{key} must be a list")
        bad = [v for v in vals if v not in allowed]
        if bad:
            raise GroundingError(f"{key} values not in the library: {bad}")
        if vals:
            req[key] = list(dict.fromkeys(vals))
    for key in ("energy_min", "energy_max"):
        v = out.get(key)
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v):
            raise ValueError(f"{key} must be a whole number")
        req[key] = max(1, min(10, int(v)))
    if "energy_min" in req and "energy_max" in req and req["energy_min"] > req["energy_max"]:
        raise ValueError("energy_min above energy_max")
    return req


def _prompt(text: str, cands: list[dict[str, Any]], current_energy: Optional[int],
            vocab: tuple[set[str], set[str], set[str]]) -> str:
    cats, langs, tags = vocab
    lines = [f"{c['hash']} | {c['title']} | {c['artist'] or '-'} | {c['category']} | {c['language']} "
             f"| E{c['energy']}" + (f" | {','.join(c['tags'])}" if c["tags"] else "")
             + (f" | lyric match: \"{c['lyric_hit']}\"" if c.get("lyric_hit") else "") for c in cands]
    return (f"Request: {text.strip()}\n"
            f"Current energy: {current_energy if current_energy is not None else 'unknown'}\n"
            f"Allowed category: {sorted(cats)}\nAllowed language: {sorted(langs)}\n"
            f"Allowed tags: {sorted(tags) or 'none'}\n\n"
            "Candidates (hash | title | artist | category | language | energy | tags). "
            "A 'lyric match' means the request's words appear in that track's lyrics. "
            "track_hashes may ONLY contain hashes from this list:\n" + "\n".join(lines))


# --------------------------------------------------------------------------- fallback path

def keyword_request(text: str, vocab: tuple[set[str], set[str], set[str]], cands: list[dict[str, Any]],
                    current_energy: Optional[int] = None,
                    hits: Optional[list[tuple[str, float, str]]] = None) -> dict[str, Any]:
    """Keyword/phonetic matching on title, artist, category, language, tags and energy words."""
    cats, langs, tags = vocab
    raw = re.findall(r"[^\W_]+", unicodedata.normalize("NFKD", text.lower()))
    words = [w for w in raw if w not in STOP]
    headwords = {w for w in words if w in HEADWORDS or w in tags}
    # titles and artists are matched on ALL words first: "play I Love You So" is a song, not "love" = romantic
    query = [phon(w) for w in words if len(w) > 1 and phon(w)]

    best: Optional[tuple[float, int, dict[str, Any]]] = None
    artists: list[dict[str, Any]] = []
    for c in cands:
        title = tokens(c["title"])
        if query and title:
            hit = _cover(query, title)
            score = len(hit) / len(title)
            qcov = len(_cover(title, query)) / len(query)
            if hit and any(len(h) >= 3 for h in hit) and ((score >= 0.6 and qcov >= 0.5)
                                                         or (qcov == 1.0 and len(query) >= 2)):   # a partial title
                key = (score + qcov, len(hit))
                if best is None or key > best[:2]:
                    best = (*key, c)
        if query and c["artist"]:
            a = tokens(re.sub(r"\b(feat|ft|featuring)\b.*", "", c["artist"], flags=re.I))
            hit = _cover(query, a)
            if a and any(len(h) >= 4 for h in hit) and len(hit) / len(a) >= 0.5:
                artists.append(c)
    if best:
        return {"track_hashes": [best[2]["hash"]]}
    if artists:
        here = current_energy or 5
        artists.sort(key=lambda c: (abs(c["energy"] - here), c["hash"]))
        return {"track_hashes": [c["hash"] for c in artists[:MAX_NAMED]]}

    req: dict[str, Any] = {}
    in_cands = {c["hash"] for c in cands}
    good = [h for h in (hits or []) if h[0] in in_cands and h[1] >= LYRIC_MIN_SCORE]
    cue = any(c in text.lower() for c in LYRIC_CUES)
    if good and (cue or not headwords):         # plain words with no genre/energy word, or an explicit lyric cue
        return {"track_hashes": [good[0][0]]}
    skip_cats: list[str] = []
    up = down = False
    for i, w in enumerate(words):
        neg = any(x in NEG for x in words[max(0, i - 2):i])
        if w in ALIASES["category"] and ALIASES["category"][w] in cats:
            cat = ALIASES["category"][w]
            if neg:
                skip_cats.append(cat)
            elif cat not in req.setdefault("category", []):
                req["category"].append(cat)
        elif w in ALIASES["language"] and ALIASES["language"][w] in langs:
            if not neg:
                req.setdefault("language", []).append(ALIASES["language"][w])
        elif w in tags:
            req.setdefault("exclude_tags" if neg else "tags_any", []).append(w)
        elif w in UP:
            up, down = up or not neg, down or neg
        elif w in DOWN:
            down, up = down or not neg, up or neg
    if skip_cats and not req.get("category"):
        req["category"] = [c for c in sorted(cats) if c not in skip_cats]    # "no more punjabi": everything else
    base = current_energy if current_energy is not None else 5
    if up and not down:
        req["energy_min"] = min(10, base + 1)
    elif down and not up:
        req["energy_max"] = max(1, base - 1)
    return clean_request(req)


# --------------------------------------------------------------------------- public API

def interpret_request(text: str, library_summary: dict[str, Any], candidates: Iterable[Any],
                      current_energy: Optional[int] = None,
                      client: Optional[LLMClient] = None, tracks: Optional[Iterable[Any]] = None,
                      exclude: Iterable[str] = ()) -> RequestResult:
    """`tracks` (the whole library) switches on lyric search; `exclude` are hashes that may not be
    requested (played, current)."""
    tracks = list(tracks) if tracks is not None else None
    hits = lyric_hits(text, tracks)
    cands = with_lyric_hits([view(c) for c in candidates], hits, tracks, exclude)
    vocab = vocabulary(library_summary)
    hashes = [c["hash"] for c in cands]
    notes: list[str] = []
    error: Optional[str] = "no client"
    req: Optional[dict[str, Any]] = None
    source = "llm"
    if client is not None and text.strip():
        req, error = client.ask(
            "request_to_filter", _prompt(text, cands, current_energy, vocab), SYSTEM,
            schema_for(vocab, hashes), lambda out: validate(out, vocab, hashes), text_chars=len(text))
    if not req:                                 # error, or the model understood nothing
        source = "fallback"
        req = keyword_request(text, vocab, cands, current_energy, hits)
        if client is not None and error is None:
            error = "model returned no usable request"
    req, relaxed = relax(clean_request(req), cands)
    notes += relaxed
    if req and "track_hashes" not in req and not matching(req, cands):
        notes.append("no unplayed track matches")
        return RequestResult({}, "No unplayed track matches that request.", source, False, error, notes)
    if not req:
        return RequestResult({}, "Not understood: nothing was changed.", source, False, error, notes)
    return RequestResult(req, describe(req, cands), source, True, error, notes)


def request_to_filter(text: str, library_summary: dict[str, Any], candidates: Iterable[Any],
                      current_energy: Optional[int] = None, client: Optional[LLMClient] = None,
                      tracks: Optional[Iterable[Any]] = None, exclude: Iterable[str] = ()) -> dict[str, Any]:
    """The request dict for Conductor.request / Planner.replan_next ({} = not understood)."""
    return interpret_request(text, library_summary, candidates, current_energy, client, tracks, exclude).request
