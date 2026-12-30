"""Event brief -> block skeleton (list[BlockSpec]).

The model only chooses block names, minutes, energy arcs and filters made of categories,
languages and tags that exist in the library; validate_blocks() re-checks all of it in code
(it is also used for skeletons edited in the web UI). Fallback: the planner's party/wedding blocks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from ..contracts import BlockSpec
from ..planner import party_blocks, wedding_blocks
from .client import GroundingError, LLMClient
from .library import vocabulary

TOLERANCE = 0.10            # |sum(minutes) - requested| / requested
MAX_BLOCKS = 12
MAX_MINUTES = 600.0
FILTER_KEYS = ("category", "language", "tags_any", "exclude_tags")
WEDDING_WORDS = ("wedding", "sangeet", "shaadi", "shadi", "reception", "mehendi", "mehndi", "haldi",
                 "baraat", "engagement", "cocktail", "vidaai")
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "an": 1, "a": 1}

SYSTEM = (
    "You plan the block structure of a DJ set from an event brief. You are part of a DJ program "
    "that has its own optimiser: you never pick tracks, only the shape of the set. "
    "Answer with JSON that matches the schema, nothing else.\n"
    "Rules:\n"
    "- Blocks play in order. Their minutes must add up to the requested length.\n"
    "- Energy is 1 (background) to 10 (peak). energy_start and energy_end are the arc inside the block.\n"
    "- category / language / tags_any may only use the values listed for this library. "
    "category is the genre family (folder); language is the sung language. They are ANDed, so do "
    "not set both for one idea (for 'Punjabi' use category punjabi, not also language punjabi). "
    "Leave a filter out to allow everything.\n"
    "- Tags may include lyric-derived ones (family_safe, wedding_safe, explicit, theme:..., mood:...) "
    "when the library has them. Use them when the brief calls for it: tags_any [family_safe] for a family "
    "crowd, exclude_tags [explicit] when children are present, theme:romance for a romantic slot.\n"
    "- Names are short, unique snake_case words (for example welcome_dinner, punjabi_peak).\n"
    "- Shape the night like a working DJ: open easy, build, hold peaks, give a romantic or slow slot "
    "when the brief asks for one, and finish strong unless the brief says otherwise."
)


def parse_minutes(text: str) -> Optional[float]:
    """'2 hours', '90 min', '2h 30m', 'two hours', '1.5 hrs' -> minutes, or None."""
    t = text.lower()
    t = re.sub(r"\b(" + "|".join(k for k in _WORDS if len(k) > 2) + r")\b",
               lambda m: str(_WORDS[m.group(1)]), t)
    total, found = 0.0, False
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:and a half\s*)(hours?|hrs?)\b", t):
        total += (float(m.group(1)) + 0.5) * 60
        found = True
    t = re.sub(r"(\d+(?:\.\d+)?)\s*and a half\s*(hours?|hrs?)\b", " ", t)
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?|h)\b", t):
        total += float(m.group(1)) * 60
        found = True
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|m)\b", t):
        total += float(m.group(1))
        found = True
    if not found and re.search(r"\b(an?|one)\s+hour\b", t):
        total, found = 60.0, True
    if not found and re.search(r"\bhalf an? hour\b", t):
        total, found = 30.0, True
    return total if found and 5 <= total <= MAX_MINUTES else None


def default_blocks(brief: str, minutes: Optional[float],
                   vocab: Optional[tuple[set[str], set[str], set[str]]] = None) -> list[BlockSpec]:
    """The planner's wedding/party skeleton. With `vocab`, categories the library does not have are
    pruned from the filters (an emptied filter allows everything), so every block can be filled."""
    wedding = any(w in brief.lower() for w in WEDDING_WORDS)
    blocks = wedding_blocks(minutes or 180.0) if wedding else party_blocks(minutes or 120.0)
    if vocab is not None:
        cats = vocab[0]
        for b in blocks:
            kept = [c for c in b.filters.get("category", []) if c in cats]
            if kept:
                b.filters["category"] = kept
            else:
                b.filters.pop("category", None)
    return blocks


def _names(values: Any, allowed: Optional[set[str]], what: str) -> list[str]:
    if values is None:
        return []
    items = [values] if isinstance(values, str) else list(values)
    if not all(isinstance(v, str) for v in items):
        raise ValueError(f"{what} values must be text")
    bad = [v for v in items if allowed is not None and v not in allowed]
    if bad:
        raise GroundingError(f"{what} {bad} not in the library")
    return list(dict.fromkeys(items))


def _slug(name: Any) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    return s[:40] or "block"


def vocab_warnings(blocks: list[BlockSpec], vocab: tuple[set[str], set[str], set[str]]) -> list[str]:
    """Filter values that this library does not have (they match nothing)."""
    out = []
    for b in blocks:
        for key, allowed in (("category", vocab[0]), ("language", vocab[1]),
                             ("tags_any", vocab[2]), ("exclude_tags", vocab[2])):
            bad = [v for v in b.filters.get(key, []) if v not in allowed]
            if bad:
                out.append(f"block {b.name}: {key} {bad} not in the library")
    return out


def validate_blocks(raw: Any, vocab: tuple[set[str], set[str], set[str]],
                    requested: Optional[float] = None, strict: bool = True) -> list[BlockSpec]:
    """Raises ValueError/GroundingError. With `requested`, the minutes must add up to it
    (within TOLERANCE) and are then scaled to match it exactly. strict=False (hand-edited
    skeletons) keeps unknown filter values; use vocab_warnings() to report them."""
    cats, langs, tags = vocab
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_BLOCKS:
        raise ValueError(f"need 1..{MAX_BLOCKS} blocks")
    blocks: list[BlockSpec] = []
    seen: set[str] = set()
    for i, b in enumerate(raw):
        if not isinstance(b, dict):
            raise ValueError(f"block {i + 1} is not an object")
        name = _slug(b.get("name"))
        base, n = name, 2
        while name in seen:             # replan_next keys blocks by name: must be unique
            name, n = f"{base}_{n}", n + 1
        seen.add(name)
        try:
            minutes = float(b["minutes"])
            e0, e1 = b["energy_start"], b["energy_end"]
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"block {name}: minutes / energy_start / energy_end are required") from None
        if not 0 < minutes <= MAX_MINUTES:
            raise ValueError(f"block {name}: minutes must be 0..{MAX_MINUTES:.0f}")
        if isinstance(e0, bool) or isinstance(e1, bool) or e0 != int(e0) or e1 != int(e1) \
                or not (1 <= int(e0) <= 10 and 1 <= int(e1) <= 10):
            raise ValueError(f"block {name}: energies must be whole numbers 1..10")
        src = b.get("filters") if isinstance(b.get("filters"), dict) else b
        filters: dict[str, Any] = {}
        for key, allowed, what in (("category", cats, "category"), ("language", langs, "language"),
                                   ("tags_any", tags, "tag"), ("exclude_tags", tags, "tag")):
            values = _names(src.get(key), allowed if strict else None, what)
            if values:
                filters[key] = values
        blocks.append(BlockSpec(name, round(minutes, 1), int(e0), int(e1), filters))
    total = sum(b.minutes for b in blocks)
    if requested:
        if abs(total - requested) > TOLERANCE * requested:
            raise ValueError(f"blocks add up to {total:.0f} min, {requested:.0f} were requested")
        scale = requested / total
        for b in blocks:
            b.minutes = round(b.minutes * scale, 1)
    return blocks


def blocks_json(blocks: list[BlockSpec]) -> list[dict[str, Any]]:
    return [{"name": b.name, "minutes": b.minutes, "energy_start": b.energy_start,
             "energy_end": b.energy_end, "filters": dict(b.filters)} for b in blocks]


def schema_for(vocab: tuple[set[str], set[str], set[str]]) -> dict[str, Any]:
    """Enums are only emitted for non-empty vocabularies (an empty enum is invalid)."""
    cats, langs, tags = vocab
    props: dict[str, Any] = {
        "name": {"type": "string"},
        "minutes": {"type": "number"},
        "energy_start": {"type": "integer"},
        "energy_end": {"type": "integer"},
    }
    for key, values in (("category", cats), ("language", langs), ("tags_any", tags), ("exclude_tags", tags)):
        if values:
            props[key] = {"type": "array", "items": {"type": "string", "enum": sorted(values)}}
    return {"type": "object", "additionalProperties": False, "required": ["total_minutes", "blocks"],
            "properties": {
                "total_minutes": {"type": "number"},
                "blocks": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["name", "minutes", "energy_start", "energy_end"],
                    "properties": props}}}}


@dataclass
class SkeletonResult:
    blocks: list[BlockSpec]
    source: str                         # "llm" | "fallback"
    minutes: float
    error: Optional[str] = None
    notes: list[str] = field(default_factory=list)


def _prompt(brief: str, summary: dict[str, Any], requested: Optional[float]) -> str:
    energy = summary.get("energy") or {}
    return (
        f"Event brief: {brief.strip()}\n"
        f"Requested length: {f'{requested:.0f} minutes' if requested else 'not stated; choose a sensible length and give it as total_minutes'}\n\n"
        f"Library ({summary.get('n_tracks', 0)} tracks)\n"
        f"- categories (tracks): {summary.get('categories') or {}}\n"
        f"- languages (tracks): {summary.get('languages') or {}}\n"
        f"- tags (tracks): {summary.get('tags') or 'none'}\n"
        f"- energy level histogram: {energy}\n"
        f"- tracks with lyrics analysed: {(summary.get('lyrics') or {}).get('with_lyrics', 0)}\n"
        "Plan the blocks.")


def plan_skeleton(brief_text: str, library_summary: dict[str, Any], minutes: Optional[float] = None,
                  client: Optional[LLMClient] = None) -> SkeletonResult:
    requested = minutes or parse_minutes(brief_text)
    vocab = vocabulary(library_summary)
    notes: list[str] = []
    value, error = None, "no client"
    if client is not None:
        def validate(out: dict) -> tuple[list[BlockSpec], float]:
            want = requested
            if not want:
                total = float(out.get("total_minutes", 0))
                if not 20 <= total <= MAX_MINUTES:
                    raise ValueError("no usable total_minutes")
                want = total
            return validate_blocks(out.get("blocks"), vocab, want), want
        value, error = client.ask("brief_to_skeleton", _prompt(brief_text, library_summary, requested),
                                  SYSTEM, schema_for(vocab), validate, brief_chars=len(brief_text))
    if value is not None:
        blocks, want = value
        return SkeletonResult(blocks, "llm", want, None, notes)
    blocks = default_blocks(brief_text, requested, vocab)
    notes.append(f"default {'wedding' if blocks[0].name == 'welcome_dinner' else 'party'} skeleton "
                 f"({error})")
    return SkeletonResult(blocks, "fallback", sum(b.minutes for b in blocks), error, notes)


def brief_to_skeleton(brief_text: str, library_summary: dict[str, Any], minutes: Optional[float] = None,
                      client: Optional[LLMClient] = None) -> list[BlockSpec]:
    return plan_skeleton(brief_text, library_summary, minutes, client).blocks
