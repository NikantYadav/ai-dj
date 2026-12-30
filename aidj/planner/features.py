"""Feature-store loader and a synthetic-track factory (for tests and the demo)."""
from __future__ import annotations

import dataclasses
import json
import logging
from pathlib import Path
from typing import Optional

from ..contracts import SCHEMA_VERSION, Section, TrackFeatures, data_root

log = logging.getLogger(__name__)
_FIELDS = {f.name for f in dataclasses.fields(TrackFeatures)}


def parse_features(data: dict) -> TrackFeatures:
    """Raises ValueError on a schema mismatch or missing fields; extra keys are ignored."""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
        raise ValueError(f"schema mismatch (want {SCHEMA_VERSION})")
    try:
        kwargs = {k: v for k, v in data.items() if k in _FIELDS}
        kwargs["sections"] = [Section(**s) for s in data["sections"]]
        return TrackFeatures(**kwargs)
    except (KeyError, TypeError) as e:
        raise ValueError(f"bad fields: {e}") from e


def load_features(root: Optional[Path] = None) -> list[TrackFeatures]:
    folder = Path(root or data_root()) / "features"
    tracks = []
    for path in sorted(folder.glob("*.json")):
        if path.name == "index.json":
            continue
        try:
            t = parse_features(json.loads(path.read_text()))
            if not t.downbeats_s or not t.beats_s:
                raise ValueError("no beats/downbeats")
        except (OSError, ValueError) as e:  # JSONDecodeError is a ValueError (half-written file)
            log.warning("skipping %s: %s", path.name, e)
            continue
        tracks.append(t)
    return tracks


def make_track(
    name: str,
    bpm: float = 120.0,
    sections: Optional[list[tuple]] = None,   # (label, bars, energy, vocal 0..1)
    key: Optional[str] = "8A",
    category: str = "bollywood",
    language: str = "hindi",
    artist: Optional[str] = None,
    energy_level: int = 6,
    grid_reliable: bool = True,
    beats_per_bar: int = 4,
    first_beat_s: float = 0.0,
    bar_vocal: Optional[list[float]] = None,
    bar_energy: Optional[list[float]] = None,
    phrase_bars: int = 8,
    key_confidence: float = 0.9,
    tags: Optional[list[str]] = None,
) -> TrackFeatures:
    """A constant-tempo track described bar by bar. Default: a pop song with a sung intro."""
    sections = sections or [
        ("intro", 2, 0.4, 0.0), ("verse", 16, 0.5, 1.0), ("chorus", 8, 0.8, 1.0),
        ("instrumental", 8, 0.6, 0.0), ("verse", 16, 0.5, 1.0), ("chorus", 16, 0.9, 1.0),
        ("outro", 8, 0.4, 0.0),
    ]
    period = 60.0 / bpm
    bar_s = period * beats_per_bar
    secs, energy, vocal, phrases, bar = [], [], [], [], 0
    for label, n, e, v in sections:
        start = first_beat_s + bar * bar_s
        secs.append(Section(start, start + n * bar_s, label, e, v))
        energy += [e] * n
        vocal += [v] * n
        phrases += [first_beat_s + (bar + i) * bar_s for i in range(0, n, phrase_bars)]
        bar += n
    energy = bar_energy or energy
    vocal = bar_vocal or vocal
    downbeats = [first_beat_s + i * bar_s for i in range(bar)]
    beats = [first_beat_s + i * period for i in range(bar * beats_per_bar)]
    sung = [i for i, v in enumerate(vocal) if v > 0.35]
    lead = sung[0] if sung else bar
    tail = bar - 1 - sung[-1] if sung else bar
    if not sung:  # instrumental: beat-only intro/outro are the labelled sections
        lead = sections[0][1] if sections[0][0] == "intro" else bar
        tail = sections[-1][1] if sections[-1][0] == "outro" else bar
    return TrackFeatures(
        schema=SCHEMA_VERSION, content_hash=name, path=f"/synthetic/{name}.mp3", title=name,
        artist=artist or f"artist-{name}", category=category, language=language,
        duration_s=first_beat_s + bar * bar_s, bpm=bpm, bpm_candidates=[bpm, bpm / 2, bpm * 2],
        beats_s=beats, downbeats_s=downbeats, beats_per_bar=beats_per_bar, grid_drift_ms=5.0,
        grid_reliable=grid_reliable, mixxx_bpm=None, mixxx_first_beat_s=None, decoder_offset_s=0.0,
        phrase_starts_s=phrases, sections=secs, key_camelot=key, key_name=None,
        key_confidence=key_confidence, lufs=-10.0, bar_energy=list(energy),
        bar_low_energy=list(energy), bar_vocal=list(vocal), energy_level=energy_level,
        intro_beat_only_s=lead * bar_s, outro_beat_only_s=tail * bar_s,
        first_vocal_s=first_beat_s + sung[0] * bar_s if sung else None,
        last_vocal_s=first_beat_s + (sung[-1] + 1) * bar_s if sung else None,
        tags=tags or [],
    )


def electronic(name: str, bpm: float = 126.0, key: Optional[str] = "8A", **kw) -> TrackFeatures:
    kw.setdefault("sections", [
        ("intro", 32, 0.6, 0.0), ("breakdown", 16, 0.4, 0.0), ("chorus", 32, 0.9, 0.0),
        ("instrumental", 16, 0.6, 0.0), ("outro", 32, 0.55, 0.0),
    ])
    kw.setdefault("category", "electronic")
    kw.setdefault("language", "instrumental")
    return make_track(name, bpm=bpm, key=key, **kw)


def synthetic_library(n: int = 26) -> list[TrackFeatures]:
    """A deterministic mixed library for the demo and set tests."""
    cats = [("bollywood", "hindi"), ("punjabi", "punjabi"), ("romantic_pop", "hindi"), ("electronic", "instrumental")]
    keys = ["8A", "9A", "8B", "7A", "3A", "10B"]
    out = []
    for i in range(n):
        cat, lang = cats[i % 4]
        energy = {"bollywood": 4, "punjabi": 7, "romantic_pop": 3, "electronic": 6}[cat] + (i // 4) % 4
        bpm = {"bollywood": 100, "punjabi": 96, "romantic_pop": 92, "electronic": 124}[cat] + (i * 3) % 9
        common = dict(energy_level=min(10, energy), artist=f"singer{i % 11}")
        if cat == "electronic":
            out.append(electronic(f"synth{i:02d}", bpm=bpm, key=keys[i % 6], **common))
        else:
            out.append(make_track(f"synth{i:02d}", bpm=bpm, key=keys[i % 6], category=cat, language=lang, **common))
    return out
