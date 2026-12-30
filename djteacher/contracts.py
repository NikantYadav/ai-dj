"""Shared contracts for the DJ teacher. Every module codes against these types.

DO NOT change field names without updating every module and test that uses them.

Clock
-----
All event times `t` are float seconds on ONE clock: `time.monotonic()` of the teacher
process, minus the session's start time. Both MIDI streams are stamped on receipt in the
teacher process. Mixxx's own script-side milliseconds travel along as `mt` for jitter
analysis only; never mix `mt` with `t`.

Beat math (easy to get silently wrong)
--------------------------------------
* Track position in BEATS uses the FILE tempo: the beatgrid is in track time, so
  `beat_index = (pos_seconds - anchor_s) * file_bpm / 60`, where
  `pos_seconds = playposition * duration`. Rate changes do not alter beat_index for a
  given track position.
* Converting a PHASE difference (in beats) to real-time ms uses the CURRENT,
  rate-adjusted `bpm`: `ms = phase_beats * 60000 / bpm`.
* Phase difference between two decks = wrap(beat_distance_A - beat_distance_B) into
  [-0.5, 0.5). Compute it from values sampled at the same instant (the telemetry
  mapping sends both decks in one frame for this reason).
* Bars are 4 beats. A phrase is `phrase_bars` bars (stored per track; learner decides
  4/8/16 by ear in Lesson 1). Bar/phrase numbering starts at 0 at the anchor.
* No verified anchor (anchor_s is None) => no bar/phrase scores for that track
  (StepResult.status = "not_observed").
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Optional
import json
import math

# --------------------------------------------------------------------------- events

Source = Literal["hands", "mixxx", "teacher"]


@dataclass
class Event:
    """One line of a session JSONL log.

    kinds by source:
      hands:   kind="midi"  data={"bytes":[...], "name": "deck1.play"|None,
                                  "deck": 1|2|None, "value": int|None}
               `name` comes from djteacher.hands.MK3_CODES (decoded raw MIDI).
      mixxx:   kind="snap"  data={"group": "[Channel1]", "v": {key: float, ...}}
                 periodic (~20 Hz) snapshot of continuous controls for one group.
                 Deck 1 and deck 2 snapshots sent in the same frame share the same t.
               kind="ctl"   data={"group": str, "key": str, "value": float}
                 a change event from engine.makeConnection.
               kind="hello" data={"version": str}
      teacher: kind="mark"  data={"label": "attempt_start"|"attempt_end"|..., ...}
               kind="cmd"   data={"command": str, "args": {...}}
    """

    id: str            # "e<seq>", unique within a session; the coach cites these
    t: float           # seconds since session start, teacher monotonic clock
    src: Source
    kind: str
    data: dict[str, Any] = field(default_factory=dict)
    mt: Optional[float] = None  # Mixxx script ms (mixxx events only)

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @staticmethod
    def from_json(line: str) -> "Event":
        d = json.loads(line)
        return Event(**d)


def load_events(path: str) -> list[Event]:
    with open(path) as f:
        return [Event.from_json(l) for l in f if l.strip()]


# --------------------------------------------------------------------------- tracks

@dataclass
class TrackMeta:
    track_id: int                 # Mixxx library.id
    path: str
    file_bpm: float               # library.bpm (Mixxx's analysed file tempo)
    duration: float               # seconds
    key: Optional[str] = None     # Mixxx key text, e.g. "Cm"
    folder: Optional[str] = None  # "bollywood", "punjabi", "electronic", ...
    anchor_s: Optional[float] = None    # verified first dependable downbeat (s), from hotcue 1
    anchor_verified: bool = False       # learner confirmed it by ear
    phrase_bars: Optional[int] = None   # 4, 8 or 16; decided by the learner per track
    grid_reliable: Optional[bool] = None  # None = not audited (Lesson 9)
    variable_tempo: bool = False


# --------------------------------------------------------------------------- scoring

StepStatus = Literal["pass", "fail", "not_observed"]


@dataclass
class StepResult:
    step_id: str               # stable id, e.g. "start_on_phrase"
    label: str                 # human text, e.g. "B started on a phrase line"
    status: StepStatus
    target: str                # what was expected, incl. the threshold used
    measured: dict[str, Any] = field(default_factory=dict)  # numbers with units in key names
    event_ids: list[str] = field(default_factory=list)       # evidence
    note: str = ""             # e.g. why not_observed


@dataclass
class AttemptResult:
    attempt_id: str
    drill_id: str              # catalogue id, e.g. "L2.D6"
    t_start: float
    t_end: float
    steps: list[StepResult]
    metrics: dict[str, Any] = field(default_factory=dict)
    validity: list[str] = field(default_factory=list)   # flags such as "sync_enabled", "quantize_on",
                                                         # "post_seek_samples_discarded", "no_anchor:deck2",
                                                         # "grid_unreliable:deck1"
    decks: dict[str, Optional[int]] = field(default_factory=dict)  # {"A": track_id, "B": track_id}

    @property
    def passed(self) -> Optional[bool]:
        """Pass iff every observed step passed; None if nothing was observed."""
        obs = [s for s in self.steps if s.status != "not_observed"]
        if not obs:
            return None
        return all(s.status == "pass" for s in obs)


@dataclass
class TransitionReport:
    """What the coach is allowed to see and talk about. Built from an AttemptResult."""

    attempt_id: str
    drill_id: str
    bar_range: Optional[tuple[float, float]]   # on deck A's bar grid, None if no anchor
    steps: list[StepResult]
    phase_error_ms_p50: Optional[float] = None
    phase_error_ms_p95: Optional[float] = None
    tempo_error_pct: Optional[float] = None
    drift_events: list[dict[str, Any]] = field(default_factory=list)
    bass_clash_bars: Optional[float] = None
    clip_events: list[dict[str, Any]] = field(default_factory=list)
    key_relation: Optional[str] = None         # e.g. "8A->9A (adjacent)"
    sync_used: Optional[bool] = None
    grid_confidence: Optional[str] = None      # "verified" | "unaudited" | "unreliable"
    validity: list[str] = field(default_factory=list)
    event_ids: list[str] = field(default_factory=list)  # every event id the coach may cite

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- catalogue

EvidenceLabel = Literal[
    "published exercise", "published technique", "published practice method",
    "reference", "practitioner guidance", "teacher design",
]


@dataclass
class DrillCard:
    id: str                         # "L2.D6", "L3.B1", "SB.D5.hold", ...
    lesson: str                     # "L0".."L11", "SB" (strand B), "OPT"
    title: str
    evidence_label: EvidenceLabel
    source_urls: list[str]
    source_steps: str               # close paraphrase from the report
    verbatim_drill: Optional[str]   # exact quote from the report, or None
    source_success_criterion: str   # only what the source states ("None stated." allowed)
    teacher_design_choice: str      # thresholds etc., always flagged as uncalibrated
    scorer: Optional[str] = None    # name registered in djteacher.scoring.SCORERS, or None
    reps: dict[str, str] = field(default_factory=dict)   # {"edm": "...", "bollywood": "..."}
    required_settings: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)       # BKT skill ids this drill exercises
    prerequisites: list[str] = field(default_factory=list)  # lesson ids


# --------------------------------------------------------------------------- beat math

def wrap_phase(x: float) -> float:
    """Wrap a beat-fraction difference into [-0.5, 0.5)."""
    return ((x + 0.5) % 1.0) - 0.5


def phase_ms(phase_beats: float, bpm_now: float) -> float:
    """Phase difference in beats -> milliseconds at the current (rate-adjusted) bpm."""
    return phase_beats * 60000.0 / bpm_now


def beat_index(pos_seconds: float, anchor_s: float, file_bpm: float) -> float:
    """Beats since the anchor downbeat, in track time (file tempo)."""
    return (pos_seconds - anchor_s) * file_bpm / 60.0


def bar_index(beat: float) -> float:
    return beat / 4.0


def phrase_position(beat: float, phrase_bars: int) -> float:
    """Phrase index as a float; fractional part 0.0 means exactly on a phrase line."""
    return beat / (4.0 * phrase_bars)


def beats_off_nearest_line(beat: float, line_every_beats: float) -> float:
    """Signed distance in beats to the nearest grid line (bar: 4, phrase: 4*phrase_bars).
    Negative = early (before the line)."""
    r = beat / line_every_beats
    return (r - round(r)) * line_every_beats


def percentile(values: list[float], p: float) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (k - lo)
