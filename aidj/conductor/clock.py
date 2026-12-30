"""DeckClock: where a deck is, in seconds and in analysis beats, between 40 ms snapshots.

Times: Mixxx time = analysis time + TrackFeatures.decoder_offset_s. The position of a deck is
playposition * duration (Mixxx seconds). Between snapshots it is extrapolated with the playback
speed bpm / file_bpm (the rate sign is inverted on this profile, so it is never read).
The beat index is derived from the position and the analysis beat list, never counted from
beat_active edges (seeks, loops and dropped frames would break a counter).
"""
from __future__ import annotations

import math
from typing import Optional

from ..contracts import DeckState, TrackFeatures
from ..planner.timeline import beat_index as _beat_index
from ..planner.timeline import time_at as _time_at


class DeckClock:
    def __init__(self, features: TrackFeatures, jump_tol_s: float = 0.10,
                 max_extrapolate_s: float = 2.0, stale_s: float = 0.5,
                 latency_s: float = 0.0) -> None:
        self.f = features
        self.offset = features.decoder_offset_s
        self.jump_tol_s = jump_tol_s
        self.max_extrapolate_s = max_extrapolate_s
        self.stale_s = stale_s
        self.latency_s = latency_s
        self.period_s = 60.0 / features.bpm if features.bpm > 0 else 0.5   # analysis beat, media s
        self.jumps = 0                       # seeks / loop wraps / quantize snaps seen
        self.last_jump_s = 0.0               # size of the last one (observed - expected)
        self.stale_count = 0
        self._snap_t: Optional[float] = None
        self._pos = 0.0
        self._speed = 0.0
        self._play = False
        self._bd = 0.0
        self._file_bpm = 0.0
        self._duration = 0.0

    # ------------------------------------------------------------------ input
    def observe(self, st: DeckState) -> bool:
        """Feed a deck state. Returns True when it was a new snapshot."""
        if not st.track_loaded or st.duration <= 0:
            self._snap_t = None
            return False
        if self._snap_t is not None and st.t <= self._snap_t:
            return False
        pos = st.playposition * st.duration
        if self._snap_t is not None and self._play:
            expected = self._pos + (st.t - self._snap_t) * self._speed
            diff = pos - expected
            if abs(diff) > self.jump_tol_s:
                self.jumps += 1
                self.last_jump_s = diff
        self._snap_t, self._pos = st.t, pos
        self._play = st.play
        self._file_bpm = st.file_bpm
        self._duration = st.duration
        self._speed = self._speed_of(st)
        self._bd = st.beat_distance
        return True

    @staticmethod
    def _speed_of(st: DeckState) -> float:
        if not st.play or st.file_bpm <= 0 or st.bpm <= 0:
            return 0.0
        return min(4.0, max(0.25, st.bpm / st.file_bpm))

    # ------------------------------------------------------------------ queries
    @property
    def valid(self) -> bool:
        return self._snap_t is not None

    @property
    def playing(self) -> bool:
        return self._play

    def speed(self) -> float:
        return self._speed

    def age(self, now: float) -> float:
        return float("inf") if self._snap_t is None else now - self._snap_t

    def stale(self, now: float) -> bool:
        return self.age(now) > self.stale_s

    def pos(self, now: float) -> float:
        """Position in Mixxx seconds at `now`."""
        if self._snap_t is None:
            return 0.0
        dt = min(max(now - self._snap_t + self.latency_s, 0.0), self.max_extrapolate_s)
        return self._pos + dt * self._speed

    def pos_analysis(self, now: float) -> float:
        return self.pos(now) - self.offset

    def beat_index(self, now: float) -> float:
        """Fractional beat index in the analysis beat list."""
        return _beat_index(self.f, self.pos_analysis(now))

    def beat_wall_s(self) -> float:
        """Seconds of wall time per analysis beat at the current speed (inf when stopped)."""
        return self.period_s / self._speed if self._speed > 0 else math.inf

    def beat_distance(self, now: float) -> float:
        """Mixxx's own beat phase (0..1 since the last beat), extrapolated."""
        if self._snap_t is None or self._file_bpm <= 0:
            return 0.0
        dt = min(max(now - self._snap_t + self.latency_s, 0.0), self.max_extrapolate_s)
        return (self._bd + dt * self._speed * self._file_bpm / 60.0) % 1.0

    def mixxx_beat_wall_s(self) -> float:
        """Wall seconds per beat of MIXXX's grid (file_bpm based)."""
        if self._speed <= 0 or self._file_bpm <= 0:
            return math.inf
        return 60.0 / self._file_bpm / self._speed

    def remaining_s(self, target_mixxx_s: float, now: float) -> float:
        """Wall seconds until the playhead reaches target (negative: already passed)."""
        if self._speed <= 0:
            return math.inf if target_mixxx_s >= self.pos(now) else -math.inf
        return (target_mixxx_s - self.pos(now)) / self._speed

    def beats_to_end(self, now: float) -> float:
        if self._snap_t is None:
            return math.inf
        return (self._duration - self.pos(now)) / self.period_s

    # ------------------------------------------------------------------ plan conversions
    def target_mixxx_s(self, anchor_s: float, beat: float) -> float:
        """Mixxx time of `beat` beats after the analysis anchor (negative = before)."""
        return _time_at(self.f, anchor_s, beat) + self.offset

    def beat_of(self, anchor_s: float, mixxx_s: float) -> float:
        """Plan beat (relative to the anchor) of a Mixxx time."""
        return _beat_index(self.f, mixxx_s - self.offset) - _beat_index(self.f, anchor_s)
