"""Simulation helpers: FakeMixxx built from TrackFeatures, a stale-snapshot wrapper, an audit,
and the loop that drives a Conductor against simulated time (tests and `python -m aidj.conductor simulate`)."""
from __future__ import annotations

import math
import random
import time
from collections import deque
from typing import Any, Callable, Optional

from ..bridge import FakeMixxx, FakeTrack
from ..contracts import DeckState, SetPlan, TrackFeatures
from .config import ConductorConfig
from .decks import EFFECT1, UNIT
from .log import EventLog
from .session import Conductor


def fake_track_for(f: TrackFeatures) -> FakeTrack:
    """The FakeTrack whose Mixxx grid matches this analysis (analysis time + decoder offset)."""
    first = (f.beats_s[0] if f.beats_s else 0.0) + f.decoder_offset_s
    return FakeTrack(duration_s=f.duration_s, bpm=f.bpm, first_beat_s=first)


class EchoFake(FakeMixxx):
    """FakeMixxx that models an Echo effect tail: while an effect-unit group is enabled the main
    output keeps a little level (a real echo rings on after the channel fader is closed)."""

    def main_vu(self) -> float:
        vu = super().main_vu()
        for g in ("[Channel1]", "[Channel2]", "[Channel3]", "[Channel4]"):
            if self._values.get((UNIT, f"group_{g}_enable"), 0.0) > 0.5 and \
                    self._values.get((UNIT, "enabled"), 0.0) > 0.5:
                return max(vu, 0.3)
        return vu


def build_fake(features: list[TrackFeatures], cls: type = FakeMixxx, **kw: Any) -> FakeMixxx:
    fake = cls(**kw)
    for f in features:
        fake.library[f.path] = fake_track_for(f)
    return fake


class LaggedBridge:
    """Serves snapshots like the real mapping: sampled every 40 ms, 10 ms old when read, stamped with
    the sample time. Everything else passes straight through to the FakeMixxx."""

    def __init__(self, fake: FakeMixxx, period_s: float = 0.04, delay_s: float = 0.01) -> None:
        self.fake, self.period, self.delay = fake, period_s, delay_s
        self._snaps: deque = deque(maxlen=8)
        self._next = 0.0
        self._sample()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.fake, name)

    def _sample(self) -> None:
        self._snaps.append((self.fake.now, self.fake.state()))
        self._next = (math.floor(self.fake.now / self.period + 1e-9) + 1) * self.period

    def advance(self, dt: float) -> None:
        target = self.fake.now + dt
        while self.fake.now < target - 1e-9:
            step = min(target, self._next)
            self.fake.advance(step - self.fake.now)
            if self.fake.now >= self._next - 1e-9:
                self._sample()
        self.fake.now = target

    def state(self) -> dict[str, DeckState]:
        limit = self.fake.now - self.delay
        best = self._snaps[0]
        for t, snap in self._snaps:
            if t <= limit:
                best = (t, snap)
        return {g: DeckState(**{**s.__dict__, "t": best[0]}) for g, s in best[1].items()}

    @property
    def now(self) -> float:
        return self.fake.now


class Audit:
    """Checks that hold for a whole run: no load while playing, no wrong track playing, silence length."""

    def __init__(self, fake: FakeMixxx, conductor: Optional[Conductor] = None, silence_vu: float = 0.01) -> None:
        self.fake = fake
        self.conductor: Optional[Conductor] = conductor
        self.silence_vu = silence_vu
        self.loads_while_playing: list[tuple] = []
        self.wrong_plays: list[tuple] = []
        self.silent_s = 0.0
        self.longest_silence_s = 0.0
        self.silences: list[tuple[float, float]] = []
        self._silent_since: Optional[float] = None
        self.expect_audio_from = 1.0
        self.paths_played: list[str] = []
        self._orig = fake.load_path
        fake.load_path = self._load_path                       # type: ignore[method-assign]

    def _load_path(self, deck: str, path: str) -> None:
        if self.fake._decks[deck].play:
            self.loads_while_playing.append((self.fake.now, deck, path))
        self._orig(deck, path)

    def step(self) -> None:
        fake, c = self.fake, self.conductor
        now = fake.now
        playing = [g for g, d in fake._decks.items() if d.play]
        for g in playing:
            path = fake.deck_path(g)
            if not self.paths_played or self.paths_played[-1] != path:
                if path not in self.paths_played[-3:]:
                    self.paths_played.append(path)
            if c is not None:
                f = c.deck_features(g)
                believed = f.path if f else None
                if believed != path:
                    self.wrong_plays.append((now, g, path, believed))
        if now < self.expect_audio_from or (c is not None and c.phase in ("done", "stopped", "init", "starting")):
            self._silent_since = None
            return
        if fake.main_vu() < self.silence_vu:
            if self._silent_since is None:
                self._silent_since = now
            self.longest_silence_s = max(self.longest_silence_s, now - self._silent_since)
        elif self._silent_since is not None:
            self.silences.append((self._silent_since, now - self._silent_since))
            self._silent_since = None


def run(conductor: Conductor, bridge: Any, seconds: float, tick: float = 0.01, coarse: bool = True,
        audit: Optional[Audit] = None, until: Optional[Callable[[], bool]] = None,
        on_step: Optional[Callable[[], None]] = None, speed: float = 0.0) -> float:
    """Drive the conductor against simulated time. coarse: step by the tick() hint when idle."""
    end = bridge.now + seconds
    while bridge.now < end - 1e-9:
        hint = conductor.tick(bridge.now)
        dt = min(max(hint, tick) if coarse else tick, end - bridge.now)
        bridge.advance(dt)
        if audit is not None:
            audit.step()
        if on_step is not None:
            on_step()
        if speed > 0:
            time.sleep(dt / speed)
        if until is not None and until():
            break
        if conductor.phase in ("done", "stopped", "failed"):
            break
    return bridge.now


def make_conductor(features: list[TrackFeatures], set_plan: SetPlan, *, lag: bool = False,
                   config: Optional[ConductorConfig] = None, fake_cls: type = FakeMixxx,
                   planner: Any = None, strict: bool = True, root: Any = None,
                   fake_kw: Optional[dict] = None, session: str = "sim", write: bool = False,
                   retain: bool = True) -> tuple[Conductor, Any, FakeMixxx, Audit]:
    """(conductor, bridge, fake, audit): bridge is the lagged wrapper when lag=True."""
    from ..planner import Planner
    fake = build_fake(features, fake_cls, **(fake_kw or {}))
    bridge: Any = LaggedBridge(fake) if lag else fake
    elog = EventLog(session=session, root=root, clock=lambda: fake.now, write=write, retain=retain)
    cond = Conductor(bridge, planner or Planner(), features, set_plan, elog, config,
                     clock=lambda: fake.now, strict=strict)
    audit = Audit(fake, cond, (config or ConductorConfig()).silence_vu)
    return cond, bridge, fake, audit


def summarize(elog: EventLog) -> dict:
    """Numbers for the CLI / reports out of a retained log."""
    ev = elog.events or []
    steps = [e for e in ev if e["kind"] == "step" and "due_error_ms" in e]
    errs = [abs(e["due_error_ms"]) for e in steps]
    return {
        "transitions": [(e.get("how"), e.get("technique"), e.get("a"), e.get("b"), e.get("max_error_ms"))
                        for e in ev if e["kind"] == "transition_done"],
        "steps": len(steps), "max_step_error_ms": max(errs) if errs else 0.0,
        "mean_step_error_ms": (sum(errs) / len(errs)) if errs else 0.0,
        "counts": dict(elog.counts),
        "fallbacks": [(e.get("level"), e.get("reason") or e.get("action")) for e in ev if e["kind"] == "fallback"],
    }


# ---------------------------------------------------------------------------------- test builders
def make_plan(features: list[TrackFeatures], hashes: Optional[list[str]] = None) -> SetPlan:
    """A SetPlan that plays `hashes` (default: the features in order)."""
    from ..contracts import SetSlot
    order = hashes or [f.content_hash for f in features]
    return SetPlan([], [SetSlot(h, "sim", 5) for h in order])


def forced_planner(technique: str, sync: bool = True, lead: int = 0, tail: int = 0) -> Any:
    """A Planner whose plan_transition always uses `technique` (ignores the decision table)."""
    from ..contracts import CueChoice, TransitionPlan
    from ..planner import Planner, rules
    from ..planner import cues as pcues
    from ..planner.technique import BLENDS
    from ..planner.templates import compile_steps

    class Forced(Planner):
        def plan_transition(self, a, b, a_earliest_out_s=0.0, entry_s=0.0):
            ld, tl = lead, tail
            if technique in BLENDS and not (ld or tl):
                ld, tl = 8, 8
            if technique == "filter_out" and not tl:
                tl = 16
            d = pcues.choose(technique, ld, tl, sync, a, b, a_earliest_out_s, entry_s)
            if d is None:
                return super().plan_transition(a, b, a_earliest_out_s, entry_s)
            return TransitionPlan(
                a_hash=a.content_hash, b_hash=b.content_hash, technique=technique,
                cue=CueChoice(d.a_out_s, d.b_in_s, d.reason), overlap_beats=ld + tl if technique in BLENDS else 0,
                tempo_policy="sync" if sync else "no_sync", steps=compile_steps(d, a, b), score=0.5,
                checks=["forced"], fallback_only=False)
    return Forced()
