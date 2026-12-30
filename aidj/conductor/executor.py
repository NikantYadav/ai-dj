"""TransitionExecutor: runs ONE TransitionPlan against the live playhead of deck A.

Every path (planned, skip, L1 crossfade, L3 exit) produces a TransitionPlan and goes through here,
with an explicit A/B -> deck-group mapping. Timing:
  * Step.beat counts analysis beats of A relative to cue.a_out_s; the target is
    time_at(A, a_out_s, beat) + decoder_offset_s (Mixxx time);
  * the live position is playposition * duration, extrapolated between snapshots with
    bpm/file_bpm; a step fires when the wall time to its target drops below its lookahead
    (start_b: 1/8 beat so Mixxx's quantize snaps forward onto the beat; ramps/sets: 0) plus half a tick;
  * ramps run in the JS mapping: ms = beats * (60/A.bpm) / speed * 1000;
  * steps are strictly sequential, so a step that is held (B not CUED, B not started) holds
    everything after it; load/cue_b are preparation and run as soon as the plan is armed.
Gating (never silence A for nothing): before start_b any step that changes A or B waits until B is
CUED; after it, until start_b has been issued; stop_a/eject_a additionally wait until B is seen playing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Optional

from ..contracts import DeckState, Step, TrackFeatures, TransitionPlan
from .config import ConductorConfig
from .decks import EFFECT1, UNIT, DeckManager, DState
from .log import EventLog

PREP = ("load", "cue_b")
_ORDER = {"start_b": 0, "stop_a": 2, "eject_a": 3, "echo_off": 2}


@dataclass
class ExecEnv:
    bridge: Any
    decks: DeckManager
    log: EventLog
    cfg: ConductorConfig
    clock: Callable[[], float]
    echo_ok: Callable[[], bool]


class _S:
    __slots__ = ("step", "idx", "target", "done", "due_t", "due_err_ms", "wait_logged", "fired_t", "la", "speed")

    def __init__(self, step: Step, idx: int) -> None:
        self.step, self.idx = step, idx
        self.target = 0.0
        self.done = False
        self.due_t: Optional[float] = None
        self.due_err_ms = 0.0
        self.wait_logged = False
        self.fired_t = 0.0
        self.la = 0.0
        self.speed = 1.0


def degrade_echo(steps: list[Step]) -> list[Step]:
    """No Echo effect: recompile echo_out as a cut (start_b moves to beat 0, no dead air)."""
    out: list[Step] = []
    for s in steps:
        if s.action in ("echo_on", "echo_off"):
            continue
        if s.action == "start_b":
            s = Step(min(0.0, s.beat), s.action, dict(s.params))
        elif s.action in ("stop_a", "eject_a"):
            s = Step(min(s.beat, 0.25), s.action, dict(s.params))
        out.append(s)
    return out


def sort_steps(steps: list[Step]) -> list[Step]:
    return [s for _, s in sorted(enumerate(steps), key=lambda p: (p[1].beat, _ORDER.get(p[1].action, 1), p[0]))]


class TransitionExecutor:
    def __init__(self, env: ExecEnv, plan: TransitionPlan, a_feat: TrackFeatures, b_feat: TrackFeatures,
                 a_group: str, b_group: str, tid: str, kind: str = "planned") -> None:
        self.env, self.plan = env, plan
        self.a, self.b = a_feat, b_feat
        self.ag, self.bg = a_group, b_group
        self.tid, self.kind = tid, kind
        self.state = "armed"                 # armed | running | done | aborted
        self.abort_reason = ""
        self.degraded = False
        self.armed_t = 0.0
        self.late_armed = False
        self.b_started = False
        self.b_start_t = 0.0
        self.b_confirmed = False
        self.sync_armed = False
        self.start_step_logged: Optional[dict] = None
        self.check_done = False
        self.stopped_a = False
        self.errors: list[float] = []
        self.steps: list[_S] = []
        self.start_idx = -1
        self.anchor_s = plan.cue.a_out_s
        self.cue_s = self._position()
        self.echo_window_until = 0.0
        self.expect_quiet_until = 0.0        # watchdog allowance (echo tail gap)
        self.snapshots_at_arm: dict = {}

    # ------------------------------------------------------------------ helpers
    def _position(self) -> float:
        for s in self.plan.steps:
            if s.action in ("cue_b", "start_b") and "position_s" in s.params:
                return float(s.params["position_s"])
        return self.plan.cue.b_in_s

    def group(self, deck: str) -> str:
        return self.ag if deck == "A" else self.bg

    @property
    def clk(self):
        return self.env.decks.clock_of(self.ag)

    # ------------------------------------------------------------------ arming
    def arm(self, now: float, states: dict[str, DeckState]) -> None:
        env, cfg = self.env, self.env.cfg
        steps = list(self.plan.steps)
        if (any(s.action == "echo_on" for s in steps) or self.plan.technique == "echo_out") \
                and not env.echo_ok():
            steps = degrade_echo(steps)
            self.degraded = True
            env.log.emit("degrade", tid=self.tid, technique=self.plan.technique, to="cut",
                         reason="no Echo effect available")
        steps = sort_steps(steps)
        clk = self.clk
        self.steps = [_S(s, i) for i, s in enumerate(steps)]
        for s in self.steps:
            s.target = clk.target_mixxx_s(self.anchor_s, s.step.beat)
            if s.step.action == "start_b":
                self.start_idx = s.idx
        self.armed_t = now
        pos = clk.pos(now)
        speed = clk.speed() or 1.0
        P = clk.period_s / speed
        start = self.steps[self.start_idx] if self.start_idx >= 0 else None
        self.late_armed = bool(start) and (start.target - pos) / speed / clk.period_s <= cfg.cue_deadline_beats
        first = min((s.target for s in self.steps), default=pos)
        last = max((s.target for s in self.steps), default=pos)
        env.log.emit("transition_arm", tid=self.tid, how=self.kind, a=self.a.content_hash,
                     b=self.b.content_hash, a_deck=self.ag, b_deck=self.bg, technique=self.plan.technique,
                     tempo_policy=self.plan.tempo_policy, anchor_s=round(self.anchor_s, 3),
                     b_in_s=round(self.plan.cue.b_in_s, 3), position_s=round(self.cue_s, 3),
                     score=round(self.plan.score, 3), fallback_only=self.plan.fallback_only,
                     checks=self.plan.checks[-4:], steps=len(self.steps), degraded=self.degraded,
                     late_armed=self.late_armed,
                     first_in_s=round((first - pos) / speed, 2), start_b_in_s=None if not start
                     else round((start.target - pos) / speed, 2), last_in_s=round((last - pos) / speed, 2),
                     beat_s=round(P, 4))
        self.state = "running"

    # ------------------------------------------------------------------ the loop
    def tick(self, now: float, states: dict[str, DeckState]) -> str:
        if self.state != "running":
            return self.state
        env, cfg = self.env, self.env.cfg
        clk = self.clk
        if clk is None or not clk.valid:
            return self.abort("a_deck_gone")
        sta = states[self.ag]
        self._prep(now)
        a_alive = sta.play and clk.speed() > 0
        if not self.b_started:
            reason = self._b_ready_check(now, clk, a_alive)
            if reason:
                return self.abort(reason)
            self._maybe_arm_sync(now, clk)
        else:
            reason = self._confirm(now, states)
            if reason:
                return self.abort(reason, restore=True)
        self._fire(now, states, clk, sta, a_alive)
        self._post_checks(now, states, clk)
        if self.state == "running" and all(s.done for s in self.steps) \
                and (self.check_done or not self.b_started or now - self.b_start_t > 0.5):
            self.state = "done"
            self._finish(now)
        return self.state

    def _prep(self, now: float) -> None:
        """load/cue_b: run immediately (early_prep) or when due; no-ops if already done."""
        cfg, env = self.env.cfg, self.env
        for s in self.steps:
            if s.done or s.step.action not in PREP:
                continue
            clk = self.clk
            due = clk.remaining_s(s.target, now) <= cfg.half_tick_s if clk.speed() > 0 else True
            if not (cfg.early_prep or due):
                continue
            slot = env.decks.slot(self.bg)
            already = (slot.state == DState.CUED and slot.features is not None
                       and slot.features.content_hash == self.b.content_hash
                       and slot.cue_s is not None and abs(slot.cue_s - self.cue_s) < 1e-6)
            job = None
            if not already:
                job = env.decks.request_load(self.bg, self.b, self.cue_s, priority=0, tag=self.tid)
            self._log_step(s, now, extra={"early": not due, "noop": already, "hash": self.b.content_hash,
                                          "position_s": self.cue_s}, error=False)
            s.done = True

    # ---- readiness / deadlines
    def _b_ready(self) -> bool:
        slot = self.env.decks.slot(self.bg)
        return (slot.state == DState.CUED and slot.features is not None
                and slot.features.content_hash == self.b.content_hash)

    def _b_ready_check(self, now: float, clk, a_alive: bool) -> str:
        cfg = self.env.cfg
        slot = self.env.decks.slot(self.bg)
        job = slot.job
        if job is not None and job.status == "failed" and job.features.content_hash == self.b.content_hash:
            return f"b_load_failed:{job.reason}"
        if self.start_idx < 0 or self._b_ready():
            return ""
        if slot.state in (DState.BACKGROUND, DState.LIVE, DState.OUTGOING):
            return "b_deck_busy"
        start = self.steps[self.start_idx]
        beats = (start.target - clk.pos(now)) / max(clk.speed(), 1e-6) / clk.period_s if a_alive else 0.0
        if beats <= cfg.cue_deadline_beats:
            if not self.late_armed or now - self.armed_t >= cfg.late_arm_grace_s:
                return "b_not_cued"
        return ""

    def _maybe_arm_sync(self, now: float, clk) -> None:
        """Enable sync on B shortly before a synced start (stale sync must not live on a parked deck)."""
        if self.sync_armed or self.start_idx < 0:
            return
        start = self.steps[self.start_idx]
        if not start.step.params.get("sync") or not self._b_ready():
            return
        beats = (start.target - clk.pos(now)) / max(clk.speed(), 1e-6) / clk.period_s
        if beats <= 8.0:
            self.env.bridge.set(self.bg, "sync_enabled", 1)
            self.sync_armed = True

    def _confirm(self, now: float, states: dict[str, DeckState]) -> str:
        if self.b_confirmed:
            return ""
        stb = states[self.bg]
        if stb.play and stb.t >= self.b_start_t:
            self.b_confirmed = True
            return ""
        if now - self.b_start_t > self.env.cfg.start_confirm_s and stb.t >= self.b_start_t + self.env.cfg.state_settle_s:
            return "b_not_playing"
        return ""

    # ---- firing
    def _lookahead(self, s: _S, clk) -> float:
        cfg = self.env.cfg
        if s.step.action != "start_b":
            return 0.0
        P = clk.mixxx_beat_wall_s()
        if not math.isfinite(P):
            P = clk.beat_wall_s()
        pre_roll = (self.cue_s + self.b.decoder_offset_s) - cfg.play_lookahead_beats * 60.0 / max(self.b.bpm, 1.0)
        if pre_roll < 0.01:                  # B starts at the very top of the file: fire just AFTER the beat
            return -cfg.late_play_after_s
        return cfg.play_lookahead_beats * P

    def _grid_delta(self, now: float, clk, remaining: float) -> float:
        """Wall seconds by which Mixxx's own beat grid differs from the analysis grid near this target."""
        if not self.env.cfg.snap_to_mixxx_grid:
            return 0.0
        Pm, Pa = clk.mixxx_beat_wall_s(), clk.beat_wall_s()
        if not (math.isfinite(Pm) and math.isfinite(Pa)) or abs(Pm / Pa - 1.0) > 0.05:
            return 0.0
        to_next = (1.0 - clk.beat_distance(now)) * Pm
        delta = ((remaining - to_next + Pm / 2) % Pm) - Pm / 2
        return delta if abs(delta) < 0.35 * Pm else 0.0

    def _fire(self, now: float, states: dict[str, DeckState], clk, sta: DeckState, a_alive: bool) -> None:
        cfg = self.env.cfg
        for s in self.steps:
            if s.done or s.step.action in PREP:
                continue
            la = self._lookahead(s, clk)
            delta = 0.0
            if a_alive:
                rem = clk.remaining_s(s.target, now)
                if s.step.action == "start_b":
                    delta = self._grid_delta(now, clk, rem)
                if rem - delta > la + cfg.half_tick_s:
                    break
                if s.due_t is None:
                    s.due_t = now
                    s.due_err_ms = (-(rem - delta - la)) * 1000.0
            elif s.due_t is None:
                s.due_t, s.due_err_ms = now, 0.0          # A stopped/ended: everything is due, in order
            why = self._gate(s, now, states)
            if why:
                if not s.wait_logged:
                    s.wait_logged = True
                    self.env.log.emit("step_wait", tid=self.tid, action=s.step.action, why=why,
                                      beat=s.step.beat)
                break
            self._execute(s, now, states, clk, la, delta)
            if self.state != "running":
                break

    def _gate(self, s: _S, now: float, states: dict[str, DeckState]) -> str:
        act, p = s.step.action, s.step.params
        deck = p.get("deck", "A")
        before = s.idx < self.start_idx or self.start_idx < 0
        if act == "start_b":
            if not self._b_ready():
                return "B not CUED"
            return ""
        if act in ("set", "ramp") and deck == "B" or act == "cue_b":
            if before:
                return "" if self._b_ready() or self.b_started else "B not CUED"
            return "" if self.b_started else "start_b not issued"
        if act == "echo_off":
            return ""
        # everything else changes A: never before B is ready, never after start_b without it issued
        if before and self.start_idx >= 0:
            if not (self._b_ready() or self.b_started):
                return "B not CUED"
            return ""
        if not self.b_started and self.start_idx >= 0:
            return "start_b not issued"
        if act in ("stop_a", "eject_a") and self.start_idx >= 0 and not self.b_confirmed:
            return "B not confirmed playing"
        return ""

    # ---- actions
    def _execute(self, s: _S, now: float, states: dict[str, DeckState], clk, la: float, delta: float) -> None:
        env, step = self.env, s.step
        act, p, b = step.action, step.params, self.env.bridge
        deck = p.get("deck", "A")
        g = self.group(deck)
        extra: dict = {}
        if act == "set":
            b.set(g, p["control"], float(p["value"]))
            extra.update(deck=deck, control=p["control"], value=p["value"])
        elif act == "ramp":
            ms = max(0.0, float(p["beats"])) * (clk.period_s / max(clk.speed(), 1e-6)) * 1000.0
            b.ramp(g, p["control"], float(p["to"]), ms)
            extra.update(deck=deck, control=p["control"], to=p["to"], ms=round(ms, 1))
            if deck == "A" and p["control"] == "volume" and float(p["to"]) <= 0.05 and self.plan.technique == "echo_out" \
                    and not self.degraded:
                self.expect_quiet_until = math.inf       # echo tail carries the gap until start_b
        elif act == "echo_on":
            b.set(UNIT, "mix", env.cfg.echo_mix)
            b.set(EFFECT1, "enabled", 1)
            b.set(UNIT, "enabled", 1)
            b.set(UNIT, f"group_{g}_enable", 1)
            extra.update(deck=deck)
        elif act == "echo_off":
            b.set(UNIT, f"group_{g}_enable", 0)
            extra.update(deck=deck)
        elif act == "start_b":
            self._start_b(s, now, clk, states)
            extra.update(deck="B", sync=bool(p.get("sync")), grid_delta_ms=round(delta * 1000, 2),
                         position_s=self.cue_s)
        elif act == "stop_a":
            b.set(g, "play", 0)
            self.stopped_a = True
            env.decks.to(self.bg, DState.LIVE, "A stopped")
            b.set(self.bg, "sync_enabled", 0)
        elif act == "eject_a":
            for control in ("eq_low", "eq_mid", "eq_high"):
                b.set(g, control, 1.0)
            b.set(g, "filter", 0.5)
            b.set(UNIT, f"group_{g}_enable", 0)
            env.decks.release(g, "transition done")
        elif act == "loop_a":
            beats = int(p.get("beats", 8))
            if p.get("off"):
                if states[g].loop_enabled:
                    b.trigger(g, "reloop_toggle")
            else:
                b.trigger(g, f"beatloop_{beats}_activate")
            extra.update(beats=beats, off=bool(p.get("off")))
        else:
            env.log.emit("error", where="executor", detail=f"unknown action {act}")
        s.done = True
        s.fired_t, s.la, s.speed = now, la, clk.speed() or 1.0
        self._log_step(s, now, extra=extra, lookahead=la)

    def _start_b(self, s: _S, now: float, clk, states: dict[str, DeckState]) -> None:
        env, b = self.env, self.env.bridge
        if s.step.params.get("sync") and not self.sync_armed:
            b.set(self.bg, "sync_enabled", 1)
            self.sync_armed = True
        b.set(self.bg, "play", 1)
        env.decks.to(self.bg, DState.BACKGROUND, "start_b")
        env.decks.to(self.ag, DState.OUTGOING, "start_b")
        self.b_started, self.b_start_t = True, now
        self.expect_quiet_until = 0.0

    # ---- logging
    def _log_step(self, s: _S, now: float, extra: dict, lookahead: float = 0.0, error: bool = True) -> None:
        clk = self.clk
        rec = {"tid": self.tid, "action": s.step.action, "beat_planned": s.step.beat}
        if clk is not None and clk.valid:
            actual = clk.beat_of(self.anchor_s, clk.pos(now))
            P_ms = clk.period_s / max(clk.speed(), 1e-6) * 1000.0
            rec["beat_actual"] = round(actual, 4)
            rec["lookahead_ms"] = round(lookahead * 1000.0, 2)
            rec["error_ms"] = round((actual - s.step.beat) * P_ms + lookahead * 1000.0, 2)
            if error and s.due_t is not None:
                rec["due_error_ms"] = round(s.due_err_ms, 2)
                rec["gate_wait_ms"] = round((now - s.due_t) * 1000.0, 1)
                self.errors.append(s.due_err_ms)
        rec.update(extra)
        self.env.log.emit("step", **rec)

    def _post_checks(self, now: float, states: dict[str, DeckState], clk) -> None:
        """0.12 s after start_b: is B on the right beat, in phase with A?"""
        if not self.b_started or self.check_done or now - self.b_start_t < 0.12:
            return
        self.check_done = True
        stb, sta = states[self.bg], states[self.ag]
        bclk = self.env.decks.clock_of(self.bg)
        if bclk is None or not bclk.valid or not clk.valid:
            return
        s = self.steps[self.start_idx]
        info: dict = {"tid": self.tid, "sync": bool(s.step.params.get("sync"))}
        Pm = clk.mixxx_beat_wall_s()
        d = ((clk.beat_distance(now) - bclk.beat_distance(now) + 0.5) % 1.0) - 0.5
        info["phase_error_ms"] = round(d * Pm * 1000.0, 2) if math.isfinite(Pm) else None
        if info["sync"]:
            from ..planner.timeline import beat_index as bi
            since_anchor = clk.beat_of(self.anchor_s, clk.pos(now))
            b_beats = bi(self.b, bclk.pos_analysis(now)) - bi(self.b, self.cue_s)
            info["a_beats_since_anchor"] = round(since_anchor, 3)
            info["b_beats_since_cue"] = round(b_beats, 3)
            # B must be as many beats into its track as A is past start_b (0 = right beat index)
            info["beat_offset"] = round(b_beats - (since_anchor - s.step.beat), 3)
        self.env.log.emit("start_check", **info)

    def _finish(self, now: float) -> None:
        errs = [abs(e) for e in self.errors]
        self.env.log.emit("transition_done", tid=self.tid, how=self.kind, a=self.a.content_hash,
                          b=self.b.content_hash, technique=self.plan.technique,
                          max_error_ms=round(max(errs), 2) if errs else 0.0,
                          mean_error_ms=round(sum(errs) / len(errs), 2) if errs else 0.0,
                          steps=len(self.steps), duration_s=round(now - self.armed_t, 2))

    # ------------------------------------------------------------------ abort
    def abort(self, reason: str, restore: bool = False) -> str:
        if self.state in ("done", "aborted"):
            return self.state
        self.state, self.abort_reason = "aborted", reason
        b = self.env.bridge
        self.env.log.emit("transition_abort", tid=self.tid, reason=reason, b_started=self.b_started,
                          restore=restore)
        if restore and not self.stopped_a:      # put A back exactly as it was before the fade
            b.set(self.ag, "volume", 1.0)
            for control in ("eq_low", "eq_mid", "eq_high"):
                b.set(self.ag, control, 1.0)
            b.set(self.ag, "filter", 0.5)
            b.set(UNIT, f"group_{self.ag}_enable", 0)
        elif not self.b_started and any(s.done and s.step.action in ("echo_on", "ramp", "set")
                                        and s.step.params.get("deck") == "A" for s in self.steps):
            b.set(self.ag, "volume", 1.0)
            for control in ("eq_low", "eq_mid", "eq_high"):
                b.set(self.ag, control, 1.0)
            b.set(self.ag, "filter", 0.5)
            b.set(UNIT, f"group_{self.ag}_enable", 0)
        if self.b_started and not self.stopped_a:
            self.env.decks.to(self.ag, DState.LIVE, "abort")
        return self.state

    # ------------------------------------------------------------------ hints
    def next_due_in(self, now: float) -> float:
        """Seconds until something here needs attention (for coarse stepping when idle)."""
        if self.state != "running":
            return math.inf
        clk = self.clk
        if clk is None or not clk.valid:
            return 0.0
        speed = clk.speed()
        if speed <= 0:
            return 0.05
        best = math.inf
        for s in self.steps:
            if not s.done and s.step.action not in PREP:
                best = min(best, clk.remaining_s(s.target, now) - abs(self._lookahead(s, clk)))
                break
        return best
