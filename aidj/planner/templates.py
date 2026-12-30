"""Draft -> executor Steps. Step.beat counts beats of A relative to the anchor (cue.a_out_s).

Extra params the conductor relies on:
  load    {"deck": "B", "hash", "path"}
  cue_b   {"deck": "B", "position_s"}      B time to park the deck at (analysis seconds)
  start_b {"deck": "B", "position_s", "sync"}
CueChoice.b_in_s is B's time at the anchor for blends; for cut/echo/filter it is B's entry downbeat
(echo_out enters ECHO_ENTRY beats after the anchor). Always cue from position_s.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from ..contracts import Step, TrackFeatures
from . import rules
from .technique import BLENDS
from .timeline import time_at

LOAD_AHEAD = 64      # beats before start_b
CUE_AHEAD = 40
ECHO_ENTRY = 4       # B enters on the 5th echo repeat
ECHO_END = 12
FILTER_HPF = 0.9
CUT_BEATS = 0.25


@dataclass(frozen=True)
class Draft:
    technique: str
    lead: int            # beats B plays before the anchor
    tail: int            # blends: A fade after the anchor; filter_out: sweep length before it
    a_out_s: float
    b_in_s: float
    sync: bool
    reason: str = ""

    def with_(self, **kw) -> "Draft":
        return replace(self, **kw)


def b_beats_per_a_beat(a: TrackFeatures, b: TrackFeatures, sync: bool) -> float:
    if sync:
        return 1.0 / rules.tempo_relation(a.bpm, b.bpm)[0]
    return b.bpm / a.bpm


def b_position(d: Draft, a: TrackFeatures, b: TrackFeatures) -> float:
    """Where B is parked and starts from."""
    if d.technique in BLENDS:
        return time_at(b, d.b_in_s, -d.lead * b_beats_per_a_beat(a, b, d.sync))
    return d.b_in_s


def start_beat(d: Draft) -> float:
    if d.technique in BLENDS:
        return -d.lead
    return ECHO_ENTRY if d.technique == "echo_out" else 0


def lead_beats(d: Draft) -> float:
    """Beats of A needed before the anchor (up to the load step)."""
    if d.technique in BLENDS:
        return d.lead + LOAD_AHEAD
    if d.technique == "filter_out":
        return max(LOAD_AHEAD, d.tail + 32)
    return LOAD_AHEAD - start_beat(d)


def room_beats(technique: str, tail: int) -> float:
    """Beats of A needed after the anchor."""
    return {"echo_out": ECHO_END, "cut": CUT_BEATS, "filter_out": 1}.get(technique, tail)


def compile_steps(d: Draft, a: TrackFeatures, b: TrackFeatures) -> list[Step]:
    start = start_beat(d)
    first = -lead_beats(d)
    position = b_position(d, a, b)
    blend = d.technique in BLENDS
    steps: list[Step] = []

    def add(beat: float, action: str, **params) -> None:
        steps.append(Step(float(beat), action, params))

    def set_(beat: float, deck: str, control: str, value: float) -> None:
        add(beat, "set", deck=deck, control=control, value=value)

    def ramp(beat: float, deck: str, control: str, to: float, beats: float) -> None:
        add(beat, "ramp", deck=deck, control=control, to=to, beats=beats)

    add(first, "load", deck="B", hash=b.content_hash, path=b.path)
    add(start - CUE_AHEAD if d.technique != "filter_out" else first + 16, "cue_b", deck="B", position_s=position)
    # decks are reused: put every B control in a known state before it can be heard
    pre = start - (CUE_AHEAD - 8)
    if d.technique == "filter_out":
        pre = first + 24
    set_(pre, "B", "volume", 0.0 if blend else 1.0)
    set_(pre, "B", "eq_low", 0.0 if blend else 1.0)
    for control, value in (("eq_mid", 1.0), ("eq_high", 1.0), ("filter", 0.5)):
        set_(pre, "B", control, value)

    if d.technique == "echo_out":
        add(-4, "echo_on", deck="A")
        ramp(0, "A", "volume", 0.0, CUT_BEATS)
    elif d.technique == "filter_out":
        ramp(-d.tail, "A", "filter", FILTER_HPF, d.tail)

    add(start, "start_b", deck="B", position_s=position, sync=d.sync)

    if blend:
        ramp(start, "B", "volume", 1.0, min(8, d.lead))
        ramp(0, "A", "eq_low", 0.0, 1)
        ramp(0, "B", "eq_low", 1.0, 1)
        ramp(0, "A", "volume", 0.0, d.tail)
        end = d.tail
    elif d.technique == "cut":
        ramp(0, "A", "volume", 0.0, CUT_BEATS)
        end = CUT_BEATS
    elif d.technique == "filter_out":
        ramp(0, "A", "volume", 0.0, 1)
        end = 1
    else:
        add(ECHO_END, "echo_off", deck="A")
        end = ECHO_END
    add(end, "stop_a", deck="A")
    add(end, "eject_a", deck="A")
    return sorted(steps, key=lambda s: s.beat)  # stable: eject stays after stop
