"""Pair facts (tempo, key, energy, vocals, cluster) and compat scoring. Weights: weights.toml."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from ..contracts import TrackFeatures

POP = ("bollywood", "punjabi", "romantic_pop")


@lru_cache(maxsize=1)
def weights() -> dict:
    return tomllib.loads((Path(__file__).with_name("weights.toml")).read_text())


def th(name: str) -> float:
    return weights()["thresholds"][name]


def tempo_relation(a_bpm: float, b_bpm: float) -> tuple[float, float]:
    """(multiplier k in {1, 2, 0.5}, stretch %) so that b_bpm*k*(1+stretch/100) == a_bpm."""
    if a_bpm <= 0 or b_bpm <= 0:
        return 1.0, 100.0
    k = min((1.0, 2.0, 0.5), key=lambda m: (abs(a_bpm / (b_bpm * m) - 1.0), m != 1.0))
    return k, (a_bpm / (b_bpm * k) - 1.0) * 100.0


def is_halftime(a: TrackFeatures, b: TrackFeatures) -> bool:
    k, stretch = tempo_relation(a.bpm, b.bpm)
    return k != 1.0 and abs(stretch) <= th("halftime_tol_pct")


def _camelot(key: Optional[str]) -> Optional[tuple[int, str]]:
    m = re.fullmatch(r"\s*(1[0-2]|[1-9])([ABab])\s*", key or "")
    return (int(m.group(1)), m.group(2).upper()) if m else None


def key_relation(a: TrackFeatures, b: TrackFeatures) -> str:
    """'same' | 'adjacent' | 'relative' | 'clash' | 'unknown'."""
    ka, kb = _camelot(a.key_camelot), _camelot(b.key_camelot)
    low = th("key_min_confidence")
    if not ka or not kb or a.key_confidence < low or b.key_confidence < low:
        return "unknown"
    if ka == kb:
        return "same"
    dist = min((ka[0] - kb[0]) % 12, (kb[0] - ka[0]) % 12)
    if ka[1] == kb[1] and dist == 1:
        return "adjacent"
    if dist == 0:
        return "relative"
    return "clash"


def has_vocals(t: TrackFeatures) -> bool:
    if not t.bar_vocal:
        return t.first_vocal_s is not None
    active = sum(v > th("vocal_active") for v in t.bar_vocal)
    return active / len(t.bar_vocal) > th("vocal_track_fraction")


def primary_artists(t: TrackFeatures) -> set[str]:
    parts = re.split(r",|&|/|;|\bfeat\.?\b|\bft\.?\b|\bx\b", t.artist.lower())
    return {p.strip() for p in parts if p.strip() and p.strip() != "unknown"}


def _tempo_score(a: TrackFeatures, b: TrackFeatures) -> float:
    k, stretch = tempo_relation(a.bpm, b.bpm)
    score = max(0.0, 1.0 - abs(stretch) / 12.0)
    return score * (0.85 if k != 1.0 else 1.0)


def _cluster_score(a: TrackFeatures, b: TrackFeatures) -> float:
    category = 1.0 if a.category == b.category else (0.6 if a.category in POP and b.category in POP else 0.25)
    language = 1.0 if a.language == b.language else 0.5
    return 0.7 * category + 0.3 * language


def _vocal_score(a: TrackFeatures, b: TrackFeatures) -> float:
    """1 = little chance of two singers at once."""
    if not has_vocals(a) or not has_vocals(b):
        return 1.0
    return min(1.0, 0.2 + 0.8 * b.intro_beat_only_s / 30.0)


def components(a: TrackFeatures, b: TrackFeatures, target_delta: float = 0.0) -> dict[str, float]:
    key = {"same": 1.0, "adjacent": 0.85, "relative": 0.85, "unknown": 0.5, "clash": 0.1}[key_relation(a, b)]
    delta = b.energy_level - a.energy_level
    return {
        "tempo": _tempo_score(a, b),
        "key": key,
        "energy": max(0.0, 1.0 - abs(delta - target_delta) / 5.0),
        "vocal": _vocal_score(a, b),
        "cluster": _cluster_score(a, b),
    }


def weighted_score(a: TrackFeatures, b: TrackFeatures, technique: str) -> float:
    group = "blend" if technique in ("bass_swap_blend", "short_blend") else "jump"
    w = weights()[group]
    c = components(a, b)
    score = sum(w[n] * c[n] for n in w) / sum(w.values())
    score *= weights()["technique_prior"][technique]
    if primary_artists(a) & primary_artists(b):
        score *= 0.7
    if a.content_hash == b.content_hash:
        score *= 0.1
    return max(0.01, min(1.0, score))
