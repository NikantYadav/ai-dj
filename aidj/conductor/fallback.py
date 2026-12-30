"""The always-armed fallback ladder.

  L1  plan invalid, or B not CUED 32 beats before start_b: crossfade (volume ramps over 8-16 beats)
      on the next phrase / 8-bar line into the preloaded BACKUP deck.
  L2  no backup loaded: [AutoDJ] enabled + fade_now. Implemented, DISABLED by default
      (config.enable_l2), because it has not been tried live.
  L3  A is within ~16-24 beats of its end and nothing is ready: beatloop_8_activate at the next
      bar line, held until a deck is ready; then a quick fade (or cut) and the loop is turned off.
  Watchdog: silence (main VU < threshold for > 1.5 s while the conductor thinks it is playing) ->
      the BACKUP deck starts at full volume at once; and a rising underrun counter is logged.

All plans built here are ordinary TransitionPlans (technique "short_blend", fallback_only=True), run
by the same executor as everything else.
"""
from __future__ import annotations

import math
from typing import Any, Optional

from ..contracts import CueChoice, Step, TrackFeatures, TransitionPlan
from ..planner.timeline import nearest_downbeat
from .clock import DeckClock
from .config import ConductorConfig
from .log import EventLog


# ---------------------------------------------------------------------------------- plans
def lines_of(a: TrackFeatures) -> list[float]:
    """Phrase / 8-bar lines of A (analysis seconds, all downbeats)."""
    out = {round(nearest_downbeat(a, x), 3) for x in a.phrase_starts_s}
    out |= {round(x, 3) for x in a.downbeats_s[::8]}
    return sorted(out)


def _fade_for(room_beats: float, want: int) -> int:
    for fade in (16, 8, 4, 2):
        if fade <= want and room_beats >= fade + 2:
            return fade
    return 0


def pick_anchor(a: TrackFeatures, clk: DeckClock, now: float, earliest_s: float, cfg: ConductorConfig,
                min_fade: int = 4) -> Optional[tuple[float, int, str]]:
    """(anchor analysis s, fade beats, where) for a crossfade out of A, or None if A has no room."""
    speed = max(clk.speed(), 0.25)
    t_min = max(earliest_s, clk.pos_analysis(now) + cfg.l1_min_lead_s * speed)
    period = clk.period_s
    want = cfg.l1_fade_beats
    for where, candidates in (("phrase", lines_of(a)), ("bar", list(a.downbeats_s)),
                              ("beat", list(a.beats_s))):
        for t in candidates:
            if t < t_min:
                continue
            fade = _fade_for((a.duration_s - t) / period, want)
            if fade >= min_fade or (where == "beat" and fade > 0):
                return t, fade, where
    return None


def tempo_sync_ok(a: TrackFeatures, b: TrackFeatures, speed: float) -> bool:
    r = b.bpm / (a.bpm * max(speed, 1e-6))
    return 0.92 <= r <= 1.08


def crossfade_plan(a: TrackFeatures, b: TrackFeatures, anchor_s: float, fade: int, b_cue_s: float,
                   sync: bool, reason: str, loop_off: bool = False) -> TransitionPlan:
    """A crossfade into an already CUED B: start, volume ramps, bass swap in the middle, stop, eject."""
    steps = [
        Step(-2.0, "set", {"deck": "B", "control": "eq_low", "value": 0.0 if fade >= 8 else 1.0}),
        Step(0.0, "start_b", {"deck": "B", "position_s": b_cue_s, "sync": sync}),
        Step(0.0, "ramp", {"deck": "B", "control": "volume", "to": 1.0, "beats": float(fade)}),
        Step(0.0, "ramp", {"deck": "A", "control": "volume", "to": 0.0, "beats": float(fade)}),
    ]
    if fade >= 8:
        steps += [Step(fade / 2.0, "ramp", {"deck": "A", "control": "eq_low", "to": 0.0, "beats": 1.0}),
                  Step(fade / 2.0, "ramp", {"deck": "B", "control": "eq_low", "to": 1.0, "beats": 1.0})]
    if loop_off:
        steps.append(Step(float(fade), "loop_a", {"deck": "A", "off": True}))
    steps += [Step(float(fade), "stop_a", {"deck": "A"}), Step(float(fade), "eject_a", {"deck": "A"})]
    return TransitionPlan(
        a_hash=a.content_hash, b_hash=b.content_hash, technique="short_blend",
        cue=CueChoice(a_out_s=anchor_s, b_in_s=b_cue_s, reason=reason), overlap_beats=fade,
        tempo_policy="sync" if sync else "no_sync", steps=steps, score=0.0,
        checks=[f"fallback crossfade: {reason}"], fallback_only=True)


def l1_plan(a: TrackFeatures, clk: DeckClock, now: float, b: TrackFeatures, b_cue_s: float,
            earliest_s: float, cfg: ConductorConfig, reason: str) -> Optional[TransitionPlan]:
    pick = pick_anchor(a, clk, now, earliest_s, cfg)
    if pick is None:
        return None
    anchor, fade, where = pick
    sync = tempo_sync_ok(a, b, clk.speed())
    if not sync:
        fade = min(fade, 8)
    return crossfade_plan(a, b, anchor, fade, b_cue_s, sync, f"L1 {reason}; next {where} line")


# ---------------------------------------------------------------------------------- L2
class AutoDJFallback:
    """[AutoDJ] enabled, then fade_now half a second later. UNTESTED live: off unless enabled."""

    def __init__(self, bridge: Any, log: EventLog) -> None:
        self.bridge, self.log = bridge, log
        self.armed_at: Optional[float] = None
        self.fired = False

    def engage(self, now: float, reason: str) -> None:
        self.bridge.set("[AutoDJ]", "enabled", 1)
        self.armed_at = now
        self.log.emit("fallback", level="L2", reason=reason, action="autodj_enabled")

    def tick(self, now: float) -> None:
        if self.armed_at is not None and not self.fired and now - self.armed_at >= 0.5:
            self.bridge.trigger("[AutoDJ]", "fade_now")
            self.fired = True
            self.log.emit("fallback", level="L2", action="fade_now")


# ---------------------------------------------------------------------------------- L3
class LoopHold:
    """Hold the last beats of A in a beatloop until some deck is ready."""

    def __init__(self, bridge: Any, log: EventLog, cfg: ConductorConfig, a_group: str,
                 a: TrackFeatures) -> None:
        self.bridge, self.log, self.cfg = bridge, log, cfg
        self.group, self.a = a_group, a
        self.state = "waiting"             # waiting -> looping | failed
        self.loop_start_s: Optional[float] = None
        self.loop_beats = cfg.l3_loop_beats
        self.activated_t = 0.0

    def _choose(self, clk: DeckClock, now: float) -> bool:
        a, period = self.a, clk.period_s
        pos = clk.pos_analysis(now)
        for beats in (self.loop_beats, 4):
            for t in a.downbeats_s:
                if t >= pos + 0.05 and t + (beats + 1) * period <= a.duration_s:
                    self.loop_start_s, self.loop_beats = t, beats
                    return True
        return False

    def tick(self, now: float, clk: DeckClock, loop_enabled: bool) -> None:
        if self.state == "failed" or not clk.valid:
            return
        if self.state == "waiting":
            if self.loop_start_s is None or clk.pos_analysis(now) > self.loop_start_s + 0.5:
                if not self._choose(clk, now):
                    self.state = "failed"
                    self.log.emit("fallback", level="L3", action="no_room_for_loop")
                    return
            if clk.remaining_s(self.loop_start_s + self.a.decoder_offset_s, now) <= self.cfg.half_tick_s:
                self.bridge.trigger(self.group, f"beatloop_{self.loop_beats}_activate")
                self.state, self.activated_t = "looping", now
                self.log.emit("fallback", level="L3", action="loop_on", deck=self.group,
                              loop_start_s=round(self.loop_start_s, 3), beats=self.loop_beats)
        elif self.state == "looping" and not loop_enabled and now - self.activated_t > 0.5:
            self.state = "waiting"                          # the loop did not engage (or was lost): retry
            self.loop_start_s = None
            self.log.emit("error", where="L3", detail="loop not enabled; retrying")

    def exit_plan(self, clk: DeckClock, now: float, b: TrackFeatures, b_cue_s: float) -> Optional[TransitionPlan]:
        """Quick fade out of the loop, at the loop's second bar line; None if now is a bad moment."""
        if self.state != "looping" or self.loop_start_s is None:
            return None
        bpb = self.a.beats_per_bar or 4
        anchor = nearest_downbeat(self.a, self.loop_start_s + bpb * clk.period_s) \
            if self.loop_beats > bpb else self.loop_start_s
        pos = clk.pos_analysis(now)
        if not (self.loop_start_s - 1e-3 <= pos <= anchor - 0.9):       # wait for a clean pass
            return None
        sync = tempo_sync_ok(self.a, b, clk.speed())
        return crossfade_plan(self.a, b, anchor, 2, b_cue_s, sync, "L3 loop exit", loop_off=True)


# ---------------------------------------------------------------------------------- watchdog
class Watchdog:
    def __init__(self, cfg: ConductorConfig, log: EventLog) -> None:
        self.cfg, self.log = cfg, log
        self.silence_since: Optional[float] = None
        self.silences = 0
        self.longest_s = 0.0
        self.armed_from = 0.0
        self._last_underrun: Optional[float] = None
        self._underrun_log_t = -1e9
        self.underruns = 0                 # increments seen

    def arm(self, now: float) -> None:
        self.armed_from = now
        self.silence_since = None

    def tick(self, now: float, vu: float, expect_audible: bool, quiet_ok: bool) -> bool:
        """True exactly when a silence has just been declared."""
        cfg = self.cfg
        if not expect_audible or quiet_ok or now - self.armed_from < cfg.silence_warmup_s:
            self.silence_since = None
            return False
        if vu >= cfg.silence_vu:
            self.silence_since = None
            return False
        if self.silence_since is None:
            self.silence_since = now
            return False
        dur = now - self.silence_since
        self.longest_s = max(self.longest_s, dur)
        if dur >= cfg.silence_s:
            self.silences += 1
            self.log.emit("silence", vu=round(vu, 4), duration_s=round(dur, 2))
            self.silence_since = None
            return True
        return False

    def underruns_tick(self, now: float, count: Optional[float]) -> None:
        if count is None:
            return
        if self._last_underrun is not None and count > self._last_underrun:
            delta = count - self._last_underrun
            self.underruns += int(delta)
            if now - self._underrun_log_t >= self.cfg.underrun_log_interval_s:
                self._underrun_log_t = now
                self.log.emit("underrun", count=count, delta=delta, total_seen=self.underruns)
        self._last_underrun = count
