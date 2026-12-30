"""Shared helpers for the conductor tests (simulated Mixxx; no sleeping, no I/O except tmp logs)."""
from __future__ import annotations

import random
from typing import Any, Optional

from aidj.conductor.config import ConductorConfig
from aidj.conductor.sim import (Audit, EchoFake, forced_planner, make_conductor, make_plan, run,
                                summarize)
from aidj.planner.features import make_track

SECTIONS = [("intro", 2, 0.4, 0.0), ("verse", 12, 0.5, 1.0), ("chorus", 8, 0.8, 1.0),
            ("instrumental", 4, 0.6, 0.0), ("verse", 8, 0.5, 1.0), ("chorus", 12, 0.9, 1.0),
            ("outro", 8, 0.4, 0.0)]            # 54 bars: ~100 s at 130 bpm, 108 s at 120


def make_tracks(n: int, bpm: float = 120.0, spread: float = 0.0, first_beat_s: float = 0.0,
                offset_s: float = 0.0, energy: int = 6, seed: int = 1, prefix: str = "t", **kw) -> list:
    """n synthetic tracks. bpm +- spread% . first_beat_s/offset_s exercise lead-in and decoder offset
    (analysis times are Mixxx times minus offset_s)."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        b = bpm * (1 + rng.uniform(-spread, spread) / 100.0)
        t = make_track(f"{prefix}{i:02d}", bpm=b, sections=list(SECTIONS), first_beat_s=first_beat_s,
                       energy_level=energy, key=["8A", "9A", "8B", "7A"][i % 4], **kw)
        if offset_s:
            shift_features(t, -offset_s)
            t.decoder_offset_s = offset_s
        out.append(t)
    return out


def shift_features(t, delta: float) -> None:
    """Shift every analysis time by delta (so that analysis + decoder_offset = Mixxx time)."""
    t.beats_s = [x + delta for x in t.beats_s]
    t.downbeats_s = [x + delta for x in t.downbeats_s]
    t.phrase_starts_s = [x + delta for x in t.phrase_starts_s]
    for s in t.sections:
        s.start_s += delta
        s.end_s += delta
    if t.first_vocal_s is not None:
        t.first_vocal_s += delta
    if t.last_vocal_s is not None:
        t.last_vocal_s += delta


class Truth:
    """Records the true (simulated) deck positions at the instant of every command."""

    def __init__(self, fake) -> None:
        self.fake = fake
        self.records: list[tuple] = []
        for name in ("set", "ramp", "trigger"):
            self._wrap(name)

    def _wrap(self, name: str) -> None:
        orig = getattr(self.fake, name)

        def wrapped(*a, **k):
            self.records.append((self.fake.now, name, a, {g: d.pos for g, d in self.fake._decks.items()}))
            return orig(*a, **k)
        setattr(self.fake, name, wrapped)

    def pos_at(self, t: float) -> Optional[dict]:
        for now, _, _, pos in self.records:
            if abs(now - t) < 1e-9:
                return pos
        return None

    def sets(self, group: str, key: str) -> list[tuple]:
        return [(now, a[2]) for now, name, a, _ in self.records
                if name == "set" and a[0] == group and a[1] == key]


class Watcher:
    """Collects every executor the conductor creates (to audit their steps afterwards)."""

    def __init__(self, cond) -> None:
        self.cond = cond
        self.execs: list = []

    def __call__(self) -> None:
        ex = self.cond.exec
        if ex is not None and ex not in self.execs:
            self.execs.append(ex)


def step_errors_ms(execs, truth: Truth) -> list[tuple]:
    """True timing error of every fired non-prep step: (tid, action, error_ms). Positive = late.
    error = (true A position - step target) / speed + lookahead; 0 means it fired when intended."""
    out = []
    for ex in execs:
        for s in ex.steps:
            if not s.done or s.step.action in ("load", "cue_b") or s.fired_t <= 0:
                continue
            pos = truth.pos_at(s.fired_t)
            if pos is None:
                continue
            out.append((ex.tid, s.step.action, ((pos[ex.ag] - s.target) / s.speed + s.la) * 1000.0))
    return out
