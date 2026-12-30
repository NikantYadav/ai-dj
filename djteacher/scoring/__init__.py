"""Rule-based scoring engine: one pure scorer per drill.

SCORERS[name](events, tracks, params, th) -> AttemptResult, tracks keyed by deck group.
params: deck_a (outgoing), deck_b (incoming), left_deck, variant, fade_bars, latency_ms, ...
"""
from __future__ import annotations

from typing import Callable, Optional

from ..contracts import AttemptResult, Event, TrackMeta
from .basics import score_cue_play, score_levels, score_song_map
from .beatmatch import score_beatmatch
from .fx import score_echo_out, score_filter_fade, score_loop_blend, score_spinback
from .report import build_transition_report, camelot, key_relation
from .thresholds import Thresholds, load_thresholds
from .transitions import score_bass_swap, score_cut, score_fade

SCORERS: dict[str, Callable] = {
    "levels": score_levels,
    "cue_play": score_cue_play,
    "song_map": score_song_map,
    "fade": score_fade,
    "cut": score_cut,
    "bass_swap": score_bass_swap,
    "beatmatch": score_beatmatch,
    "filter_fade": score_filter_fade,
    "echo_out": score_echo_out,
    "loop_blend": score_loop_blend,
    "spinback": score_spinback,
}

_LESSONS = {"L0": "levels", "L2": "fade", "L3": "cut", "L4": "bass_swap", "SB": "beatmatch",
            "L5": "filter_fade", "L6": "echo_out", "L7": "loop_blend", "L8": "spinback"}
# drill-id suffix -> variant
_VARIANTS = {
    "cut": {"d9": "d9", "b1": "b1", "b2": "b2", "end_to_end": "end_to_end",
            "fade_out": "fade_out", "stop_start": "stop_start", "d14": "end_to_end"},
    "bass_swap": {"ddjt": "ddjt_4_into_8", "ddjp": "ddjp_phrase"},
    "echo_out": {"ddjp": "ddjp", "ddjt": "ddjt"},
    "beatmatch": {"covered": "covered_screen", "covered_screen": "covered_screen",
                  "hold": "one_minute_hold", "one_minute_hold": "one_minute_hold",
                  "launch": "phrase_launch", "phrase_launch": "phrase_launch",
                  "recovery": "recovery", "d4": "align", "home": "ear_id"},
}


def resolve_scorer(drill_id: str, params: Optional[dict] = None) -> tuple[str, dict]:
    """Accept a scorer name, params["scorer"], or a catalogue id like "SB.D5.hold"."""
    p = dict(params or {})
    parts = drill_id.split(".")
    name = p.get("scorer") or (drill_id if drill_id in SCORERS else None)
    if name is None:
        if parts[0] == "L1":
            name = "cue_play" if "D3" in parts else "song_map"
        else:
            name = _LESSONS.get(parts[0])
    if name not in SCORERS:
        raise ValueError(f"no scorer for drill {drill_id!r}; pass params['scorer'] "
                         f"(one of {sorted(SCORERS)})")
    for part in reversed(parts[1:]):
        v = _VARIANTS.get(name, {}).get(part.lower())
        if v:
            p.setdefault("variant", v)
    return name, p


def slice_attempt(events: list[Event], attempt_id: Optional[str] = None) -> list[Event]:
    """Events between one attempt's marks, plus the latest earlier value of every control
    (change events only fire on change). Without marks the whole log is returned."""
    events = sorted(events, key=lambda e: e.t)
    pairs, open_i = [], None
    for i, e in enumerate(events):
        if e.kind != "mark":
            continue
        if e.data.get("label") == "attempt_start":
            open_i = i
        elif e.data.get("label") == "attempt_end" and open_i is not None:
            pairs.append((open_i, i))
            open_i = None
    if open_i is not None:  # still running / truncated log
        pairs.append((open_i, len(events) - 1))
    if attempt_id is not None:
        pairs = [p for p in pairs if events[p[0]].data.get("attempt_id") == attempt_id]
        if not pairs:
            raise ValueError(f"attempt {attempt_id!r} not found in the log")
    if not pairs:
        return events
    i0, i1 = pairs[-1]
    state = {}
    for e in events[:i0]:
        if e.kind == "ctl":
            state[(e.data.get("group"), e.data.get("key"))] = e
    return sorted(state.values(), key=lambda e: e.t) + events[i0:i1 + 1]


def score_attempt(drill_id: str, events: list[Event], tracks: dict[str, TrackMeta],
                  params: Optional[dict] = None, th: Optional[Thresholds] = None) -> AttemptResult:
    name, p = resolve_scorer(drill_id, params)
    p["drill_id"] = drill_id
    return SCORERS[name](slice_attempt(events, p.get("attempt_id")), tracks, p, th)


__all__ = ["SCORERS", "score_attempt", "build_transition_report", "resolve_scorer",
           "slice_attempt", "camelot", "key_relation", "load_thresholds", "Thresholds"]
