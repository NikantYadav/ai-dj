"""AttemptResult -> TransitionReport (all the coach is allowed to see), plus Camelot keys."""
from __future__ import annotations

import re
from typing import Optional

from ..contracts import AttemptResult, TrackMeta, TransitionReport

_PITCH = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "FB": 4, "E#": 5, "F": 5,
          "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11, "CB": 11}


def camelot(key: Optional[str]) -> Optional[str]:
    """Mixxx key text ("Cm", "Ebm", "Db", "F♯m", or already "8A") -> Camelot code."""
    if not key:
        return None
    k = key.strip().replace("♯", "#").replace("♭", "b")
    m = re.fullmatch(r"(1[0-2]|[1-9])\s*([ABab])", k)
    if m:
        return m.group(1) + m.group(2).upper()
    m = re.fullmatch(r"([A-Ga-g])([#b]?)\s*(m|min|minor|maj|major)?", k)
    if not m:
        return None
    pc = _PITCH.get((m.group(1) + m.group(2)).upper())
    if pc is None:
        return None
    minor = m.group(3) in ("m", "min", "minor")
    major_pc = (pc + 3) % 12 if minor else pc  # relative major shares the number
    number = (major_pc * 7 + 7) % 12 + 1       # C major = 8B, one step per fifth
    return f"{number}{'A' if minor else 'B'}"


def key_relation(a: Optional[str], b: Optional[str]) -> Optional[str]:
    ca, cb = camelot(a), camelot(b)
    if not ca or not cb:
        return None
    na, nb = int(ca[:-1]), int(cb[:-1])
    step = (nb - na) % 12
    if ca == cb:
        rel = "same key"
    elif ca[-1] == cb[-1] and step in (1, 11):
        rel = "adjacent"
    elif na == nb:
        rel = "relative major/minor"
    else:
        rel = "not a standard compatible move"
    return f"{ca}->{cb} ({rel})"


def collect_ids(obj) -> list[str]:
    """Every id stored under an "event_ids" key, recursively."""
    out: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += list(v) if k == "event_ids" else collect_ids(v)
    elif isinstance(obj, list):
        for v in obj:
            out += collect_ids(v)
    return out


def build_transition_report(result: AttemptResult, tracks: dict[str, TrackMeta]) -> TransitionReport:
    m = result.metrics
    ta, tb = tracks.get(m.get("deck_a", "[Channel1]")), tracks.get(m.get("deck_b", "[Channel2]"))
    used = [t for t in (ta, tb) if t]
    if any(t.grid_reliable is False or t.variable_tempo for t in used):
        grid = "unreliable"
    elif len(used) == 2 and all(t.grid_reliable and t.anchor_verified for t in used):
        grid = "verified"
    else:
        grid = "unaudited" if used else None
    key = key_relation(ta.key, tb.key) if ta and tb else None
    if key:
        key += " [file keys"
        key += "; pitch shift from tempo change not applied]" if m.get("keylock_off_or_unknown") else "]"
    br = m.get("bar_range")
    ids = [i for s in result.steps for i in s.event_ids] + collect_ids(m)
    return TransitionReport(
        attempt_id=result.attempt_id, drill_id=result.drill_id,
        bar_range=tuple(br) if br else None, steps=result.steps,
        phase_error_ms_p50=m.get("phase_error_ms_p50"),
        phase_error_ms_p95=m.get("phase_error_ms_p95"),
        tempo_error_pct=None if m.get("sync_used") is not False else m.get("tempo_error_pct"),
        drift_events=list(m.get("drift_events", [])),
        bass_clash_bars=m.get("bass_clash_bars"),
        clip_events=list(m.get("clip_events", [])),
        key_relation=key, sync_used=m.get("sync_used"), grid_confidence=grid,
        validity=list(result.validity), event_ids=list(dict.fromkeys(ids)))
