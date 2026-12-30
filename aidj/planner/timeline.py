"""Beat/bar/time helpers. All times are analysis seconds (decoder_offset_s is NOT applied here)."""
from __future__ import annotations

import numpy as np

from ..contracts import TrackFeatures
from .rules import th

EPS = 0.06  # seconds: tolerance for matching boundaries to beats


def beat_s(t: TrackFeatures) -> float:
    if t.bpm > 0:
        return 60.0 / t.bpm
    return float(np.median(np.diff(t.beats_s))) if len(t.beats_s) > 1 else 0.5


def bpb(t: TrackFeatures) -> int:
    return t.beats_per_bar or 4


def beat_index(t: TrackFeatures, time_s: float) -> float:
    """Fractional beat index of a time (extrapolated with the constant period outside the beats)."""
    beats, p = t.beats_s, beat_s(t)
    if not beats:
        return time_s / p
    if time_s <= beats[0]:
        return (time_s - beats[0]) / p
    if time_s >= beats[-1]:
        return len(beats) - 1 + (time_s - beats[-1]) / p
    return float(np.interp(time_s, beats, np.arange(len(beats))))


def time_at(t: TrackFeatures, time_s: float, delta_beats: float) -> float:
    """The time delta_beats beats after (or before) time_s."""
    beats, p = t.beats_s, beat_s(t)
    i = beat_index(t, time_s) + delta_beats
    if not beats:
        return i * p
    if i <= 0:
        return beats[0] + i * p
    if i >= len(beats) - 1:
        return beats[-1] + (i - (len(beats) - 1)) * p
    return float(np.interp(i, np.arange(len(beats)), beats))


def bar_index(t: TrackFeatures, time_s: float) -> int:
    """Index of the bar containing time_s; -1 before the first downbeat."""
    return int(np.searchsorted(t.downbeats_s, time_s + EPS, side="right")) - 1


def nearest_downbeat(t: TrackFeatures, time_s: float) -> float:
    if not t.downbeats_s:
        return time_s
    return min(t.downbeats_s, key=lambda d: abs(d - time_s))


def near(time_s: float, times: list[float], tol: float = EPS) -> bool:
    return any(abs(time_s - x) <= tol for x in times)


def bar_value(values: list[float], i: int, default: float = 0.0) -> float:
    return values[i] if 0 <= i < len(values) else default


def mean_energy(t: TrackFeatures, first_bar: int, n_bars: int) -> float:
    vals = [t.bar_energy[i] for i in range(first_bar, first_bar + n_bars) if 0 <= i < len(t.bar_energy)]
    return float(np.mean(vals)) if vals else 0.0


def vocal_at(t: TrackFeatures, time_s: float) -> bool:
    if time_s < 0 or time_s >= t.duration_s:
        return False
    return bar_value(t.bar_vocal, bar_index(t, time_s)) > th("vocal_active")


def phrase_starts(t: TrackFeatures) -> list[float]:
    return list(t.phrase_starts_s) or list(t.downbeats_s[::8])


def phrase_points(t: TrackFeatures) -> list[float]:
    """Downbeats that are phrase starts or section boundaries."""
    raw = phrase_starts(t) + [s.start_s for s in t.sections] + [s.end_s for s in t.sections]
    out: list[float] = []
    for x in sorted(raw):
        d = nearest_downbeat(t, x)
        if abs(d - x) <= beat_s(t) * bpb(t) / 2 and (not out or d > out[-1] + EPS):
            out.append(d)
    return out


def is_phrase_point(t: TrackFeatures, time_s: float) -> bool:
    return near(time_s, phrase_points(t))


def mid_vocal(t: TrackFeatures, time_s: float) -> bool:
    """A vocal line carries across this point and no section boundary justifies cutting there."""
    i = bar_index(t, time_s)
    carried = bar_value(t.bar_vocal, i - 1) > th("vocal_active") and bar_value(t.bar_vocal, i) > th("vocal_active")
    bounds = [s.start_s for s in t.sections] + [s.end_s for s in t.sections]
    return carried and not near(time_s, bounds, beat_s(t))


def first_strong_downbeat(t: TrackFeatures) -> float:
    for i, d in enumerate(t.downbeats_s):
        if bar_value(t.bar_energy, i, 1.0) >= 0.15:
            return d
    return t.downbeats_s[0] if t.downbeats_s else 0.0


def chorus_starts(t: TrackFeatures) -> list[float]:
    return [nearest_downbeat(t, s.start_s) for s in t.sections if s.label == "chorus"]


def last_hook_end(t: TrackFeatures) -> float:
    """Time A must have passed before we leave it: last chorus end, else last vocal, else half way."""
    ends = [s.end_s for s in t.sections if s.label == "chorus"]
    if ends:
        return ends[-1]
    if t.last_vocal_s is not None:
        return t.last_vocal_s
    return 0.5 * t.duration_s


def hook_start_after(t: TrackFeatures, time_s: float) -> float | None:
    """First moment at/after time_s where the song 'starts': a chorus or first vocal (else loud bar)."""
    found = [max(s.start_s, time_s) for s in t.sections if s.label == "chorus" and s.end_s > time_s + EPS]
    for i, d in enumerate(t.downbeats_s):
        if d >= time_s - EPS and bar_value(t.bar_vocal, i) > th("vocal_active"):
            found.append(d)
            break
    if not found:
        for i, d in enumerate(t.downbeats_s):
            if d >= time_s - EPS and bar_value(t.bar_energy, i) >= th("energy_high"):
                found.append(d)
                break
    return min(found) if found else None
