"""Shared contracts for the AI DJ (aidj). Every module codes against THIS file.

Design (from reports/AI DJ with Mixxx plan.md):
  * Mixxx is the master clock and does all sample-accurate work (sync, quantize, loops).
  * Python plans in BEATS of the outgoing track and arms steps; the JS mapping runs ramps
    and beat-triggered steps itself.
  * The LLM (Claude via headless `claude -p`, never a local model) is never on the timing
    path. Without it, everything still works on the deterministic optimiser.

Layout (each sub-package owned by one worker):
  aidj/contracts.py          this file (lead only)
  aidj/bridge/               virtual-MIDI protocol, AIDJ mapping (XML+JS), MixxxBridge, FakeMixxx
  aidj/analysis/             offline feature extraction -> FeatureStore (own venv: .venv-analysis)
  aidj/planner/              compat(), technique choice, cue choice, checker/repair, set ordering
  aidj/conductor/            beat clock, deck state machine, executor, fallbacks, event log
  aidj/llm/                  Claude (claude -p) brief->skeleton, request->filter, rerank
  aidj/server/ + static/     web UI
  aidj/cli.py                `aidj` entry point

Data root: $AIDJ_DATA or <repo>/data/aidj. Tests must set AIDJ_DATA to a temp dir.
The conductor process must NEVER import torch/demucs/beat_this (they live in .venv-analysis);
it reads only the JSON feature store.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional, Protocol

REPO = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = 1


def data_root() -> Path:
    return Path(os.environ.get("AIDJ_DATA", REPO / "data" / "aidj"))


# --------------------------------------------------------------------------- features
# One JSON file per track: <data_root>/features/<content_hash>.json  (asdict(TrackFeatures))
# content_hash = sha1 of the decoded first 30 s of PCM is fine, or of the file bytes; it must
# be stable across renames. An index <data_root>/features/index.json maps path -> hash.
# All times are SECONDS from the start of the decoded audio, as Mixxx decodes it
# (measure the decoder offset vs Mixxx if any; store it in decoder_offset_s).

Category = Literal["bollywood", "punjabi", "romantic_pop", "electronic", "other"]


@dataclass
class Section:
    start_s: float
    end_s: float
    label: str            # intro | verse | chorus | bridge | breakdown | outro | instrumental | unknown
    energy: float         # 0..1 mean normalised energy in the section
    vocal: float          # 0..1 fraction of bars with vocals


@dataclass
class LyricLine:
    start_s: float
    end_s: float            # next line start, or start + estimated sung length, capped at a gap
    text: str
    repeat_group: int = -1  # lines with the same normalised text share a group id (chorus/hook)


@dataclass
class TrackFeatures:
    schema: int
    content_hash: str
    path: str                       # absolute path
    title: str
    artist: str
    category: Category              # from folder name first, metadata second
    language: str                   # hindi | punjabi | english | instrumental | unknown
    duration_s: float
    # tempo / grid
    bpm: float                      # analysis BPM (constant-tempo fit to beats)
    bpm_candidates: list[float]     # e.g. [bpm, bpm/2, bpm*2] ordered by plausibility
    beats_s: list[float]            # every beat time
    downbeats_s: list[float]        # bar starts (Beat This!, dbn=False)
    beats_per_bar: int              # usually 4; 3 for dadra/6-8 feels
    grid_drift_ms: float            # max |residual| of beats vs constant-tempo line
    grid_reliable: bool             # drift within +-20 ms over the whole song
    mixxx_bpm: Optional[float]      # from Mixxx DB beatgrid (read-only), if analysed
    mixxx_first_beat_s: Optional[float]
    decoder_offset_s: float         # analysis time + offset = Mixxx time (0 if unknown)
    # structure
    phrase_starts_s: list[float]    # phrase boundaries (bar-snapped), usually every 8 bars
    sections: list[Section]
    # tonal
    key_camelot: Optional[str]      # e.g. "8A"
    key_name: Optional[str]         # e.g. "A minor"
    key_confidence: float           # 0..1 (agreement of estimators)
    # loudness / energy
    lufs: float                     # integrated loudness
    bar_energy: list[float]         # per downbeat bar, 0..1 normalised within library
    bar_low_energy: list[float]     # <150 Hz energy per bar, 0..1
    bar_vocal: list[float]          # per bar vocal activity 0..1 (Demucs vocal stem > -40 dBFS, >=400 ms)
    energy_level: int               # 1..10 library-scaled overall energy
    # mix points (derived, bar-snapped)
    intro_beat_only_s: float        # length of beat-only (no vocal) intro from first downbeat; 0 if none
    outro_beat_only_s: float        # length of beat-only outro before the end; 0 if none
    first_vocal_s: Optional[float]
    last_vocal_s: Optional[float]
    tags: list[str] = field(default_factory=list)   # staple, romantic, remix, original, era:2010s, explicit...
    analysis_versions: dict[str, str] = field(default_factory=dict)
    # lyrics (aidj/lyrics; optional, from LRCLIB synced lyrics, cached locally). Times are in
    # ANALYSIS time like everything else (lyrics_offset_s already applied).
    lyric_lines: list[LyricLine] = field(default_factory=list)
    lyrics_source: Optional[str] = None      # e.g. "lrclib:<id>"
    lyrics_offset_s: float = 0.0             # applied shift LRC time -> analysis time
    lyrics_confidence: float = 0.0           # 0..1 alignment agreement with the Demucs vocal map
    lyric_choruses_s: list[list[float]] = field(default_factory=list)  # [[start,end],...] from repeated lines
    lyric_tags: list[str] = field(default_factory=list)  # theme:romance, mood:celebratory, explicit, wedding_safe, ...


# --------------------------------------------------------------------------- planning

Technique = Literal[
    "bass_swap_blend",   # 8-32 bar blend, lows swapped on a phrase line (beat-only intro/outro, grid ok)
    "short_blend",       # 2-4 bar overlap ending before B's vocal entry
    "cut",               # cut on A's phrase end into B's strong downbeat ("on the one")
    "echo_out",          # echo tail on A, B enters on a downbeat after N repeats
    "filter_out",        # HPF sweep out of A over 4-8 bars, B enters on downbeat
]


@dataclass
class CueChoice:
    a_out_s: float          # time in A where B's entry is anchored (a downbeat of A)
    b_in_s: float           # time in B that plays at a_out_s (a downbeat of B)
    reason: str             # e.g. "A phrase end after last chorus; B first downbeat"


@dataclass
class Step:
    """One executor action. `beat` counts beats of A relative to the anchor a_out_s
    (negative = before the anchor). The executor converts to A's playposition."""
    beat: float
    action: Literal[
        "load", "cue_b", "start_b", "ramp", "set", "echo_on", "echo_off",
        "stop_a", "eject_a", "loop_a",
    ]
    params: dict[str, Any] = field(default_factory=dict)
    # ramp params: {"deck": "A"|"B", "control": "volume"|"eq_low"|"eq_mid"|"eq_high"|"filter",
    #               "to": float, "beats": float}  (executed in JS, linear in the given control)
    # set params:  {"deck": "A"|"B", "control": str, "value": float}


@dataclass
class TransitionPlan:
    a_hash: str
    b_hash: str
    technique: Technique
    cue: CueChoice
    overlap_beats: int
    tempo_policy: Literal["sync", "no_sync"]   # sync: B syncs to A; no_sync: B plays native tempo (cut/echo)
    steps: list[Step]
    score: float
    checks: list[str] = field(default_factory=list)      # checker findings + repairs applied
    fallback_only: bool = False


@dataclass
class SetSlot:
    track_hash: str
    block: str                       # e.g. "warmup", "bollywood_peak", "romantic", "punjabi_peak"
    target_energy: int               # 1..10
    transition_in: Optional[TransitionPlan] = None


@dataclass
class BlockSpec:
    name: str
    minutes: float
    energy_start: int
    energy_end: int
    filters: dict[str, Any] = field(default_factory=dict)  # {"category": [...], "language": [...], "tags_any": [...]}


@dataclass
class SetPlan:
    blocks: list[BlockSpec]
    slots: list[SetSlot]
    allow_repeats: bool = False      # the library is small; soak tests may allow repeats explicitly
    notes: list[str] = field(default_factory=list)


class PlannerAPI(Protocol):
    def compat(self, a: TrackFeatures, b: TrackFeatures, technique: Technique) -> float: ...
    def plan_transition(self, a: TrackFeatures, b: TrackFeatures,
                        a_earliest_out_s: float = 0.0) -> TransitionPlan: ...
    def plan_set(self, tracks: list[TrackFeatures], blocks: list[BlockSpec],
                 start_hash: Optional[str] = None, allow_repeats: bool = False) -> SetPlan: ...
    def replan_next(self, played: list[str], current: TrackFeatures,
                    pool: list[TrackFeatures], plan: SetPlan,
                    nudge: int = 0, request: Optional[dict[str, Any]] = None) -> SetPlan: ...


# --------------------------------------------------------------------------- bridge

Deck = Literal["[Channel1]", "[Channel2]", "[Channel3]", "[Channel4]"]
DECKS: list[str] = ["[Channel1]", "[Channel2]", "[Channel3]", "[Channel4]"]


@dataclass
class DeckState:
    group: str
    track_loaded: bool = False
    duration: float = 0.0           # seconds
    playposition: float = 0.0       # 0..1
    play: bool = False
    bpm: float = 0.0                # current (rate-adjusted) BPM
    file_bpm: float = 0.0
    beat_distance: float = 0.0      # 0..1 fraction of the beat ELAPSED since the last beat (Mixxx grid)
    volume: float = 1.0
    vu: float = 0.0
    sync_enabled: bool = False
    loop_enabled: bool = False
    t: float = 0.0                  # monotonic time of the snapshot that set these values


class BridgeAPI(Protocol):
    """Implemented by aidj.bridge.MixxxBridge (real) and aidj.bridge.FakeMixxx (simulated).
    All calls are non-blocking; results are observed via state()/events."""
    def connected(self) -> bool: ...
    def state(self) -> dict[str, DeckState]: ...            # keyed by deck group
    def main_vu(self) -> float: ...
    def underruns(self) -> Optional[float]: ...             # [App] audio_latency_overload_count
    def set(self, group: str, key: str, value: float) -> None: ...      # any whitelisted control;
    # deck aliases eq_low/eq_mid/eq_high/filter are valid keys on a deck group for set/ramp.
    def trigger(self, group: str, key: str) -> None: ...                 # set 1 then 0 (buttons)
    def ramp(self, group: str, key: str, to: float, ms: float) -> None: ...  # JS-side linear ramp
    def load_path(self, deck: str, path: str) -> None: ...  # engine.loadTrack if patched, else ladder.
    # An "ok" ack only means QUEUED: confirm by the deck's duration matching the feature store.
    # Loading onto an occupied deck keeps track_loaded=1 (no event): eject first. Never target a
    # playing deck. Never load the same deck twice within 0.5 s. Tempo = bpm/file_bpm (rate sign
    # is inverted on this profile).
    def seek_seconds(self, deck: str, seconds: float) -> None: ...      # sets playposition;
    # raises ValueError when the deck's duration is unknown.
    def control(self, group: str, key: str) -> Optional[float]: ...     # latest value seen (snap or event)
    def dump_state(self) -> None: ...                                    # ask the mapping to resend events
    def add_listener(self, fn: Any) -> None: ...   # fn(kind, data); kinds: "event", "ack", "load"
    def capabilities(self) -> dict[str, bool]: ...          # {"load_track": bool, "sysex_in": bool}
    def close(self) -> None: ...


# --------------------------------------------------------------------------- events / log
# JSONL at <data_root>/logs/<session>.jsonl, one object per line:
#   {"t": monotonic_s, "wall": iso8601, "src": "conductor|bridge|planner|llm|ui",
#    "kind": str, ...}
# Required kinds: session_start, load_req, load_ok, load_fail, cue_ok, transition_arm,
#   step, transition_done, fallback (with "level": "L1"|"L2"|"L3"), silence, underrun,
#   rating (thumbs +1/-1), skip, request, nudge, llm_call, error.

def to_json(obj: Any) -> Any:
    return asdict(obj) if hasattr(obj, "__dataclass_fields__") else obj
