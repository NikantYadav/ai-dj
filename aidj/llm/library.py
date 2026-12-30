"""Library summary and candidate views: the only facts the model is ever shown."""
from __future__ import annotations

from collections import Counter
from types import SimpleNamespace
from typing import Any, Iterable, Optional

from ..contracts import TrackFeatures


SEMANTIC_PREFIXES = {"era", "decade", "mood", "genre", "lang", "theme"}   # not "hook:" (free text)


def semantic_tags(tags: Iterable[str]) -> list[str]:
    """User-meaningful tags only: the analysis also stores diagnostics ("mixxx_grid_drift_ms:54",
    "offset_method:...") that must never reach a prompt, a schema enum or the UI."""
    return list(dict.fromkeys(t for t in tags if ":" not in t or t.split(":", 1)[0] in SEMANTIC_PREFIXES))


def with_lyric_tags(tracks: list) -> list:
    """The planner's filters read `tags` only, so fold the lyric-derived tags (family_safe, theme:romance,
    explicit, ...) into it once at load. Idempotent; hook:* free-text tags stay out."""
    for t in tracks:
        extra = [x for x in semantic_tags(getattr(t, "lyric_tags", None) or []) if x not in t.tags]
        t.tags = [*t.tags, *extra]
    return tracks

def view(t: Any) -> dict[str, Any]:
    """A compact dict for a TrackFeatures (or a dict that already is one)."""
    if isinstance(t, dict):
        return {"hash": t.get("hash") or t.get("content_hash"), "title": t.get("title", ""),
                "artist": t.get("artist", ""), "category": t.get("category", ""),
                "language": t.get("language", ""),
                "energy": int(t.get("energy", t.get("energy_level", 5)) or 5),
                "bpm": round(float(t.get("bpm", 0) or 0), 1), "tags": semantic_tags([*t.get("tags", []), *t.get("lyric_tags", [])])}
    return {"hash": t.content_hash, "title": t.title, "artist": t.artist, "category": t.category,
            "language": t.language, "energy": t.energy_level, "bpm": round(t.bpm, 1),
            "tags": semantic_tags([*t.tags, *(getattr(t, "lyric_tags", None) or [])])}


def library_summary(tracks: Iterable[TrackFeatures]) -> dict[str, Any]:
    """Counts per category, language, energy and tag, plus the title/artist list."""
    tracks = list(tracks)
    rows = [view(t) for t in tracks]
    with_lyrics = sum(1 for t in tracks if getattr(t, "lyric_lines", None))
    return {
        "n_tracks": len(rows),
        "lyrics": {"with_lyrics": with_lyrics, "coverage": round(with_lyrics / len(rows), 2) if rows else 0.0},
        "categories": dict(Counter(r["category"] for r in rows)),
        "languages": dict(Counter(r["language"] for r in rows)),
        "energy": {str(k): v for k, v in sorted(Counter(r["energy"] for r in rows).items())},
        "tags": dict(Counter(tag for r in rows for tag in r["tags"])),
        "tracks": [{k: r[k] for k in ("hash", "title", "artist", "category", "language", "energy")}
                   for r in rows],
    }


def vocabulary(summary: dict[str, Any]) -> tuple[set[str], set[str], set[str]]:
    """(categories, languages, tags) that exist in the library."""
    return (set(summary.get("categories") or {}), set(summary.get("languages") or {}),
            set(summary.get("tags") or {}))


def as_track(v: dict[str, Any]) -> SimpleNamespace:
    """Lets the planner's own `matches()` filter a view."""
    return SimpleNamespace(content_hash=v["hash"], category=v["category"], language=v["language"],
                           tags=v["tags"], energy_level=v["energy"], title=v["title"],
                           artist=v["artist"])


def candidates_for(tracks: Iterable[TrackFeatures], played: Optional[Iterable[str]] = None,
                   current: Optional[str] = None, limit: int = 80) -> list[dict[str, Any]]:
    """Unplayed tracks only, as views, at most `limit` (closest in energy to the current track first
    when there are more)."""
    skip = set(played or ()) | ({current} if current else set())
    rows = [view(t) for t in tracks if t.content_hash not in skip]
    if len(rows) > limit:
        here = next((view(t)["energy"] for t in tracks if t.content_hash == current), 5)
        rows.sort(key=lambda r: (abs(r["energy"] - here), r["hash"]))
        rows = rows[:limit]
    return rows
