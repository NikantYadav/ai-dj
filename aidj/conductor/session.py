"""Conductor: runs a whole set. One tick-driven core; run() is a thin loop around tick().

tick(now) never sleeps and returns the number of seconds until it next needs to run, so a
simulation can step coarsely while idle and finely (10 ms) around steps.

Flow: start the first track on a deck -> plan A->B with planner.plan_transition -> load and cue B
(and a BACKUP deck) as early as possible -> run the plan in the executor -> after the transition
call planner.replan_next(...) and repeat. L1/L2/L3 and the watchdog are armed throughout.
"""
from __future__ import annotations

import inspect
import logging
import math
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Optional

from ..contracts import (CueChoice, SetPlan, Step, TrackFeatures, TransitionPlan, to_json)
from ..planner.templates import Draft, compile_steps
from ..planner.timeline import first_strong_downbeat, nearest_downbeat
from . import fallback as fb
from .clock import DeckClock
from .config import ConductorConfig
from .decks import (ALL_DECKS, BACKUP_DECKS, EFFECT1, MAIN_DECKS, UNIT, DeckManager, DState,
                    dump_state, read_control)
from .executor import ExecEnv, TransitionExecutor
from .log import EventLog

log = logging.getLogger("aidj.conductor")


@dataclass
class Cur:
    group: str
    f: TrackFeatures
    entry_s: float            # analysis time in the track at which it came on air
    started_t: float


class _Job:
    """A planner call. Inline (simulation) it is done on creation; live it runs on a worker thread."""

    def __init__(self, fn: Callable[[], Any], pool: Optional[ThreadPoolExecutor], token: int) -> None:
        self.token = token
        self.result: Any = None
        self.error: Optional[BaseException] = None
        self.ms = 0.0
        self._future = None
        if pool is None:
            self._run(fn)
        else:
            self._future = pool.submit(self._run, fn)

    def _run(self, fn: Callable[[], Any]) -> None:
        t0 = time.perf_counter()
        try:
            self.result = fn()
        except BaseException as e:             # noqa: BLE001 - reported, never raised into the loop
            self.error = e
        self.ms = (time.perf_counter() - t0) * 1000.0

    @property
    def done(self) -> bool:
        return self._future is None or self._future.done()


class Conductor:
    def __init__(self, bridge: Any, planner: Any, features: Any, set_plan: SetPlan,
                 logger: Optional[EventLog] = None, config: Optional[ConductorConfig] = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, strict: bool = False) -> None:
        self.cfg = config or ConductorConfig()
        self.bridge, self.planner = bridge, planner
        feats = list(features.values()) if isinstance(features, dict) else list(features)
        self.by_hash = {f.content_hash: f for f in feats}
        self.pool = feats
        self.plan = set_plan
        self.total = len(set_plan.slots)
        self.clock, self.sleep, self.strict = clock, sleep, strict
        self.log = logger if isinstance(logger, EventLog) else EventLog(clock=clock)
        self.log.clock = clock
        self.decks = DeckManager(bridge, self.log, self.cfg, clock)
        self.env = ExecEnv(bridge, self.decks, self.log, self.cfg, clock, self._echo_ok)
        self.watchdog = fb.Watchdog(self.cfg, self.log)
        self.l2 = fb.AutoDJFallback(bridge, self.log)
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="aidj-plan") if self.cfg.planner_threaded else None
        self._thread: Optional[threading.Thread] = None
        # session
        self.phase = "init"                  # init | starting | running | ending | done | stopped | failed
        self.paused = False
        self._stop = False
        self.cur: Optional[Cur] = None
        self.played: list[str] = []
        self.exec: Optional[TransitionExecutor] = None
        self.next_f: Optional[TrackFeatures] = None
        self.next_plan: Optional[TransitionPlan] = None
        self.b_group: Optional[str] = None
        self.backup_g: Optional[str] = None
        self.backup_cue_s = 0.0
        self.backup_bad: dict[str, float] = {}
        self.backup_retry_t = 0.0
        self.hold: Optional[fb.LoopHold] = None
        self.l1_wait: Optional[tuple[str, float]] = None
        self.excluded: dict[str, float] = {}
        self.effective_bpm: dict[str, float] = {}
        self.fb: Counter = Counter()
        self.ratings: list[dict] = []
        self.last_transition: dict = {}
        self.transitions = 0
        self._tid = 0
        self._token = 0
        self._plan_job: Optional[_Job] = None
        self._plan_ctx: dict = {}
        self._arm_wait: Optional[tuple] = None
        self._pending_nudge = 0
        self._pending_request: Optional[dict] = None
        self._skip = False
        self._first_try = 0
        self._connect_logged = 0.0
        self._start_t = 0.0
        self._ended_t: Optional[float] = None
        self._retargets = 0
        self._recover = False
        self._first: tuple = ()
        self._plan_sig = inspect.signature(getattr(planner, "plan_transition")).parameters
        self.errors = 0

    # ================================================================== lifecycle
    def start(self) -> None:
        """Run the loop on a daemon thread."""
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop = False
            self._thread = threading.Thread(target=self.run, name="aidj-conductor", daemon=True)
            self._thread.start()

    def run(self) -> None:
        while not self._stop and self.phase not in ("done", "stopped", "failed"):
            self.tick()
            self.sleep(self.cfg.tick_s)

    def stop(self, fade_beats: float = 0.0) -> None:
        """End the session. Mixxx is left playing unless fade_beats > 0 (then every live deck fades out)."""
        with self._lock:
            if fade_beats > 0 and self.cur:
                clk = self.decks.clock_of(self.cur.group)
                ms = fade_beats * (clk.beat_wall_s() if clk and math.isfinite(clk.beat_wall_s()) else 0.5) * 1000
                for g, s in self.decks.slots.items():
                    if s.state in (DState.LIVE, DState.BACKGROUND, DState.OUTGOING):
                        self.bridge.ramp(g, "volume", 0.0, ms)
            if self.exec and self.exec.state == "running":
                self.exec.abort("stop")
            self.phase = "stopped"
            self._stop = True
            self.log.emit("session_stop", played=len(self.played))
        t = self._thread
        if t and t is not threading.current_thread():
            t.join(timeout=2.0)
        if self._pool:
            self._pool.shutdown(wait=False)

    def pause_ai(self) -> None:
        """Stop issuing commands. Mixxx keeps playing whatever it is playing."""
        with self._lock:
            if not self.paused:
                self.paused = True
                self.log.emit("pause")

    def resume(self) -> None:
        with self._lock:
            if self.paused:
                self.paused = False
                self._recover = True
                self.log.emit("resume")

    # ================================================================== controls (thread-safe)
    def nudge(self, direction: int) -> None:
        with self._lock:
            d = 1 if direction > 0 else -1
            self._pending_nudge = max(-3, min(3, self._pending_nudge + d))
            self.log.emit("nudge", direction=d, pending=self._pending_nudge)

    def skip(self) -> None:
        with self._lock:
            self._skip = True
            self.log.emit("skip", requested=True)

    def request(self, req: dict) -> None:
        with self._lock:
            merged = dict(self._pending_request or {})
            merged.update(dict(req or {}))
            self._pending_request = merged
            self.log.emit("request", request=req)

    def rate(self, value: int) -> None:
        with self._lock:
            v = 1 if value > 0 else -1
            meta = dict(self.last_transition)
            rec = {"value": v, **meta}
            self.ratings.append(rec)
            self.log.emit("rating", **rec)

    # ================================================================== tick
    def tick(self, now: Optional[float] = None) -> float:
        now = self.clock() if now is None else now
        with self._lock:
            try:
                self._tick(now)
            except Exception as e:          # the DJ must keep playing: log, count, carry on
                self.errors += 1
                self.log.emit("error", where="tick", detail=repr(e))
                log.exception("conductor tick failed")
                if self.strict:
                    raise
            return self._hint(now)

    def _tick(self, now: float) -> None:
        if self.phase in ("done", "stopped", "failed"):
            return
        states = self.bridge.state()
        if self.paused:
            for s in self.decks.slots.values():
                if s.clock is not None and s.group in states:
                    s.clock.observe(states[s.group])
            return
        if self.phase == "init":
            self._init(now, states)
            return
        self.decks.tick(now, states)
        self.watchdog.underruns_tick(now, self.bridge.underruns())
        self.l2.tick(now)
        if self.phase == "starting":
            self._starting(now, states)
            return
        self._running(now, states)

    # ================================================================== start of the set
    def _init(self, now: float, states: dict) -> None:
        if not self.bridge.connected():
            if now - self._connect_logged > 5.0:
                self._connect_logged = now
                self.log.emit("waiting", detail="bridge not connected")
            return
        self._start_t = now
        self.log.emit("session_start", session=self.log.session, tracks=self.total,
                      pool=len(self.pool), config=self.cfg.__dict__, capabilities=self.bridge.capabilities())
        for g in ALL_DECKS:
            self.bridge.set(g, "quantize", 1)
        self.bridge.set("[Master]", "crossfader", 0)
        dump_state(self.bridge)
        self.phase = "starting"
        self._begin_first(now, states)

    def _begin_first(self, now: float, states: dict) -> None:
        while self._first_try < min(3, self.total):
            slot = self.plan.slots[self._first_try]
            f = self.by_hash.get(slot.track_hash)
            self._first_try += 1
            if f is None:
                self.log.emit("error", where="start", detail=f"unknown track {slot.track_hash}")
                continue
            group = next((g for g in ALL_DECKS if not states[g].play and self.decks.is_free(g)), None)
            if group is None:
                self.log.emit("error", where="start", detail="no idle deck")
                self.phase = "failed"
                return
            self._first = (group, f)
            self.decks.request_load(group, f, self.cfg.start_s, priority=0, tag="first")
            return
        self.phase = "failed"
        self.log.emit("error", where="start", detail="no first track could be started")

    def _starting(self, now: float, states: dict) -> None:
        group, f = self._first
        slot = self.decks.slot(group)
        job = slot.job
        if self.decks.ready(group) and slot.features is f:
            self.bridge.set(group, "volume", 1.0)
            self.bridge.set(group, "play", 1)
            self.decks.to(group, DState.LIVE, "first track")
            self.cur = Cur(group, f, self.cfg.start_s, now)
            self.played = []
            self.watchdog.arm(now)
            self.phase = "running"
            self.log.emit("track_start", deck=group, hash=f.content_hash, title=f.title, first=True)
            return
        if job is not None and job.status == "failed":
            self.log.emit("fallback", level="L1", reason=f"first track failed: {job.reason}")
            self._begin_first(now, states)

    # ================================================================== running
    def _running(self, now: float, states: dict) -> None:
        cur = self.cur
        assert cur is not None
        clk = self.decks.clock_of(cur.group)
        if clk is None or not clk.valid:
            return
        sta = states[cur.group]
        if clk.stale(now):
            clk.stale_count += 1
        # --- end of the set: nothing left to play after the current track
        if self.phase == "ending":
            self._ending(now, states, clk, sta)
            return
        self._silence_watch(now, states)
        self._poll_plan_job(now, states)
        self._controls(now, states, clk)
        if self.phase != "running":
            return
        if self._recover:
            self._recover = False
            self._after_resume(now, states, clk)
        if self.exec is not None:
            res = self.exec.tick(now, states)
            if res == "done":
                self._on_exec_done(now, states)
                return                                   # `clk` is the old A's: start the next tick afresh
            if res == "aborted":
                self._on_exec_aborted(now, states, clk)
                return
        elif self._plan_job is None and self._arm_wait is None and self.next_f is None and self.hold is None \
                and self.l1_wait is None and self._has_next():
            self._begin_planning(now, states, clk, replan=False)
        if self._arm_wait is not None:
            self._try_arm(now, states)
        if self.l1_wait is not None and self.exec is None and self.hold is None:
            self._do_l1(now, states, *self.l1_wait)
        if self.phase == "running":
            self._end_guard(now, states, clk)
            self._loop_hold(now, states, clk)
            self._manage_backup(now, states, clk)

    def _has_next(self) -> bool:
        return len(self.played) + 1 < self.total

    # ------------------------------------------------------------------ helpers
    def _echo_ok(self) -> bool:
        mode = self.cfg.echo
        if mode == "on":
            return True
        if mode == "off":
            return False
        return read_control(self.bridge, EFFECT1, "enabled") is not None

    def _min_play(self) -> float:
        if self.cfg.min_play_s > 0:
            return self.cfg.min_play_s
        try:
            from ..planner import rules
            return float(rules.weights()["set"]["min_play_s"])
        except Exception:
            return 60.0

    def _excl(self, now: float, ttl: float = 90.0) -> list:
        """Tracks that failed recently (load error, never started); forgotten after ttl so a flaky\n        track or a recovered Mixxx does not exclude the whole library for the rest of the night."""
        return sorted(h for h, t0 in self.excluded.items() if now - t0 < ttl)

    def _next_tid(self, kind: str) -> str:
        self._tid += 1
        return f"T{self._tid}-{kind}"

    def deck_features(self, group: str) -> Optional[TrackFeatures]:
        return self.decks.slot(group).features

    def _pick_b_group(self) -> Optional[str]:
        cur = self.cur.group if self.cur else None
        taken = {cur, self.backup_g}
        for g in MAIN_DECKS + BACKUP_DECKS:
            if g not in taken and self.decks.is_free(g):
                return g
        return None

    # ================================================================== planning
    def _slot_index(self, plan: SetPlan, cur_hash: str) -> int:
        hint = len(self.played)
        at = [i for i, s in enumerate(plan.slots) if s.track_hash == cur_hash]
        return min(at, key=lambda i: abs(i - hint)) if at else -1

    def _begin_planning(self, now: float, states: dict, clk: DeckClock, replan: bool,
                        nudge: int = 0, request: Optional[dict] = None) -> None:
        cur = self.cur
        assert cur is not None
        pos = clk.pos_analysis(now)
        earliest = max(pos, cur.entry_s + self._min_play())
        ctx = dict(a=cur.f, pos=pos, earliest=earliest, replan=replan, nudge=nudge, request=request,
                   played=list(self.played), plan=self.plan, pool=self.pool, by_hash=self.by_hash,
                   total=self.total, hint=len(self.played), planner=self.planner)
        planner, sig = self.planner, self._plan_sig
        excluded = self._excl(now)

        def work() -> dict:
            plan = ctx["plan"]
            err = None
            if replan:
                req = dict(request or {})
                if excluded:
                    req.setdefault("exclude_hashes", excluded)
                try:
                    kwargs: dict = dict(nudge=nudge, request=req or None)
                    if "now_s" in inspect.signature(planner.replan_next).parameters:
                        kwargs["now_s"] = pos
                    plan = planner.replan_next(ctx["played"], ctx["a"], ctx["pool"], plan, **kwargs)
                except Exception as e:
                    err = f"replan failed: {e!r}"
            at = [i for i, s in enumerate(plan.slots) if s.track_hash == ctx["a"].content_hash]
            idx = min(at, key=lambda i: abs(i - ctx["hint"])) if at else -1
            out = {"plan": plan, "idx": idx, "replan_error": err, "b": None, "tp": None, "error": None}
            if idx < 0 or ctx["hint"] + 1 >= ctx["total"] or idx + 1 >= len(plan.slots):
                return out
            b = ctx["by_hash"].get(plan.slots[idx + 1].track_hash)
            out["b"] = b
            if b is None:
                out["error"] = f"unknown next track {plan.slots[idx + 1].track_hash!r}"
                return out
            try:
                kw: dict = {"a_earliest_out_s": ctx["earliest"]}
                if "entry_s" in sig:
                    kw["entry_s"] = ctx["pos"]
                out["tp"] = ctx["planner"].plan_transition(ctx["a"], b, **kw)
            except Exception as e:
                out["error"] = f"plan_transition failed: {e!r}"
            return out

        self._token += 1
        self._plan_ctx = ctx
        self._plan_job = _Job(work, self._pool, self._token)
        self._poll_plan_job(now, states)

    def _poll_plan_job(self, now: float, states: dict) -> None:
        job = self._plan_job
        if job is None or not job.done:
            return
        self._plan_job = None
        if job.token != self._token or self.cur is None or self.cur.f.content_hash != self._plan_ctx["a"].content_hash:
            return                                         # stale (the world moved on)
        if job.error is not None:
            self.log.emit("error", where="planner", detail=repr(job.error))
            self._plan_failed(now, states, f"planner raised {job.error!r}")
            return
        out = job.result
        if job.ms > self.cfg.planner_warn_ms:
            self.log.emit("planner_slow", ms=round(job.ms, 1), replan=self._plan_ctx["replan"])
        if out["replan_error"]:
            self.log.emit("error", where="replan", detail=out["replan_error"])
        if out["plan"] is not self.plan:
            self.plan = out["plan"]
            self.log.emit("replan", ms=round(job.ms, 1), slots=len(self.plan.slots),
                          nudge=self._plan_ctx["nudge"], request=self._plan_ctx["request"],
                          notes=list(self.plan.notes)[-3:])
        if out["b"] is None and out["error"] is None:
            self._no_next(now)
            return
        if out["error"]:
            self.log.emit("error", where="planner", detail=out["error"])
            self._plan_failed(now, states, out["error"])
            return
        clk = self.decks.clock_of(self.cur.group)
        why = self._invalid(out["tp"], self.cur.f, out["b"], clk, now)
        if why:
            self.log.emit("error", where="plan", detail=why)
            self._plan_failed(now, states, why)
            return
        # a different next track than the one being prepared: forget the old preparation
        if self.next_f is not None and self.next_f.content_hash != out["b"].content_hash:
            self._drop_next()
        self.next_f, self.next_plan = out["b"], out["tp"]
        self.log.emit("plan", tid=None, a=self.cur.f.content_hash, b=out["b"].content_hash,
                      technique=out["tp"].technique, ms=round(job.ms, 2),
                      anchor_s=round(out["tp"].cue.a_out_s, 3), score=round(out["tp"].score, 3))
        self._arm_wait = (out["tp"], out["b"], "planned")
        self._try_arm(now, states)

    def _invalid(self, tp: Optional[TransitionPlan], a: TrackFeatures, b: TrackFeatures,
                 clk: Optional[DeckClock], now: float) -> str:
        if tp is None:
            return "no plan"
        if tp.a_hash != a.content_hash or tp.b_hash != b.content_hash:
            return "plan hashes do not match the decks"
        if not tp.steps or sum(1 for s in tp.steps if s.action == "start_b") != 1:
            return "plan has no single start_b"
        if clk is None:
            return "no clock"
        for s in tp.steps:
            if not math.isfinite(s.beat):
                return "non-finite step beat"
        last = max(clk.target_mixxx_s(tp.cue.a_out_s, s.beat) for s in tp.steps)
        if last - clk.offset > a.duration_s + 0.5:
            return "plan steps run past the end of A"
        return ""

    def _plan_failed(self, now: float, states: dict, why: str) -> None:
        """Plan invalid or planner failed -> L1 (crossfade into the BACKUP / next deck on a phrase line)."""
        cur = self.cur
        clk = self.decks.clock_of(cur.group)
        earliest = max(clk.pos_analysis(now), cur.entry_s + self.cfg.l1_on_plan_error_min_play_s)
        self.l1_wait = (f"plan invalid: {why}", earliest)

    def _no_next(self, now: float) -> None:
        self.next_f = self.next_plan = None
        self.phase = "ending"
        self.log.emit("set_end", played=len(self.played) + 1)

    def _drop_next(self) -> None:
        if self.exec is not None and self.exec.state == "running" and not self.exec.b_started:
            self.exec.abort("replanned")
        self.exec = None
        if self.b_group:
            self.decks.cancel(self.b_group)
        self.next_f = self.next_plan = None
        self._arm_wait = None
        self.b_group = None

    def _try_arm(self, now: float, states: dict) -> None:
        tp, b, kind = self._arm_wait
        g = self._pick_b_group()
        if g is None:
            return                                           # a deck is still being ejected: next tick
        self._arm_wait = None
        self._arm_exec(now, states, tp, b, g, kind)

    def _arm_exec(self, now: float, states: dict, tp: TransitionPlan, b: TrackFeatures, g: str,
                  kind: str) -> TransitionExecutor:
        cur = self.cur
        self.b_group = g
        ex = TransitionExecutor(self.env, tp, cur.f, b, cur.group, g, self._next_tid(kind), kind)
        ex.arm(now, states)
        self.exec = ex
        return ex

    # ================================================================== transitions end
    def _on_exec_done(self, now: float, states: dict) -> None:
        ex, cur = self.exec, self.cur
        self.exec = None
        b_group, b_f = ex.bg, ex.b
        st = states[b_group]
        old = cur
        self.played.append(old.f.content_hash)
        self.cur = Cur(b_group, b_f, ex.plan.cue.b_in_s, now)
        self.transitions += 1
        self.last_transition = {"tid": ex.tid, "how": ex.kind, "a": old.f.content_hash,
                                "b": b_f.content_hash, "technique": ex.plan.technique}
        self.log.emit("track_start", deck=b_group, hash=b_f.content_hash, title=b_f.title, first=False,
                      tid=ex.tid)
        self._tempo_after(now, st, ex)
        if b_group == self.backup_g:
            self.backup_g = None
        self.b_group = None
        self.next_f = self.next_plan = None
        self.hold = None
        self.l1_wait = None
        self._retargets = 0
        self.watchdog.arm(now)
        self._skip = False if ex.kind == "skip" else self._skip
        self._replan_now(now, states, after_transition=True)

    def _tempo_after(self, now: float, st, ex: TransitionExecutor) -> None:
        """Native-tempo restore: B was synced to A; once A is gone, return it to its native tempo
        over 64 beats when the gap is <= 4%, else keep the tempo and record the effective bpm."""
        f = ex.b
        if st.file_bpm <= 0 or st.bpm <= 0:
            return
        ratio = st.bpm / st.file_bpm
        gap = abs(ratio - 1.0)
        eff = f.bpm * ratio
        self.effective_bpm[f.content_hash] = eff
        if gap < 1e-3:
            return
        if gap <= self.cfg.restore_gap:
            ms = self.cfg.restore_beats * 60000.0 / st.bpm
            self.bridge.ramp(ex.bg, "rate", 0.0, ms)         # rate 0 = native tempo, whatever the sign
            self.log.emit("tempo_restore", deck=ex.bg, hash=f.content_hash, from_bpm=round(st.bpm, 3),
                          to_bpm=round(st.file_bpm, 3), beats=self.cfg.restore_beats, ms=round(ms))
        else:
            self.log.emit("tempo_keep", deck=ex.bg, hash=f.content_hash, effective_bpm=round(eff, 3),
                          native_bpm=round(f.bpm, 3), gap=round(gap, 4))

    def _replan_now(self, now: float, states: dict, after_transition: bool = False) -> None:
        clk = self.decks.clock_of(self.cur.group)
        nudge, req = self._pending_nudge, self._pending_request
        self._pending_nudge, self._pending_request = 0, None
        if not self._has_next():
            self._no_next(now)
            return
        self._begin_planning(now, states, clk, replan=True, nudge=nudge, request=req)

    def _on_exec_aborted(self, now: float, states: dict, clk: DeckClock) -> None:
        ex = self.exec
        self.exec = None
        reason = ex.abort_reason
        if reason in ("replanned", "skip", "stop", "l3_exit", "paused"):
            return
        if reason == "b_not_playing":
            self._rescue_failed_start(now, states, ex)
            return
        if reason.startswith("b_load_failed") and self._retargets < self.cfg.max_retargets and ex.kind == "planned":
            start = ex.steps[ex.start_idx] if ex.start_idx >= 0 else None
            beats = (start.target - clk.pos(now)) / max(clk.speed(), 1e-6) / clk.period_s if start else 0
            if beats > 48:
                self._retargets += 1
                self.excluded[ex.b.content_hash] = now
                self.fb["retarget"] += 1
                self.log.emit("fallback", level="retarget", reason=reason, failed=ex.b.content_hash)
                self.decks.cancel(ex.bg)
                self.b_group = None
                self.next_f = self.next_plan = None
                self._begin_planning(now, states, clk, replan=True, request={})
                return
        self.excluded[ex.b.content_hash] = now
        start = ex.steps[ex.start_idx] if ex.start_idx >= 0 else None
        earliest = (start.target - clk.offset) if start else clk.pos_analysis(now)
        self.b_group, self.next_f, self.next_plan = None, None, None
        self.l1_wait = (reason, earliest)

    def _rescue_failed_start(self, now: float, states: dict, ex: TransitionExecutor) -> None:
        """B was told to play but did not: stop it, keep A, and go to L1 on the backup."""
        self.bridge.set(ex.bg, "play", 0)
        self.decks.release(ex.bg, "failed start")
        self.excluded[ex.b.content_hash] = now
        self.b_group, self.next_f, self.next_plan = None, None, None
        self.l1_wait = ("b_not_playing", self.decks.clock_of(self.cur.group).pos_analysis(now))

    # ================================================================== L1 / L2 / L3
    def _ready_target(self) -> Optional[tuple[str, TrackFeatures, float, str]]:
        g = self.b_group
        if g and self.decks.ready(g) and self.next_f is not None \
                and self.decks.slot(g).features.content_hash == self.next_f.content_hash:
            return g, self.next_f, self.decks.slot(g).cue_s or 0.0, "next"
        bg = self.backup_g
        if bg and self.decks.ready(bg):
            s = self.decks.slot(bg)
            return bg, s.features, s.cue_s or 0.0, "backup"
        return None

    def _do_l1(self, now: float, states: dict, reason: str, earliest: float) -> None:
        cur = self.cur
        clk = self.decks.clock_of(cur.group)
        target = self._ready_target()
        if target is None:
            if self.cfg.enable_l2 and self.backup_g is None and self.l2.armed_at is None:
                self.fb["L2"] += 1
                self.l2.engage(now, reason)
                self.l1_wait = None
            elif self.l1_wait is None:
                self.l1_wait = (reason, earliest)
            return
        g, f, cue_s, label = target
        tp = fb.l1_plan(cur.f, clk, now, f, cue_s, earliest, self.cfg, reason)
        if tp is None:
            self.l1_wait = None
            self._start_loop_hold(now, "no room for a crossfade")
            return
        self.l1_wait = None
        if self.exec is not None:
            self.exec.abort("replanned")
            self.exec = None
        self.fb["L1"] += 1
        self.log.emit("fallback", level="L1", reason=reason, into=label, b=f.content_hash,
                      anchor_s=round(tp.cue.a_out_s, 3), fade_beats=tp.overlap_beats)
        self.b_group = g
        self.next_f = f
        self.decks.slot(g)            # (exists)
        self._arm_exec(now, states, tp, f, g, "L1")

    def _end_guard(self, now: float, states: dict, clk: DeckClock) -> None:
        """A is about to run out and the transition has not started."""
        ex = self.exec
        if (ex is not None and ex.b_started) or self.hold is not None or not self._has_next_or_backup():
            return
        left = clk.beats_to_end(now)
        if left > self.cfg.l3_beats:
            return
        if ex is not None and ex.kind in ("L1", "L3") and ex.state == "running":
            return                                           # a rescue is already on its way
        target = self._ready_target()
        if target is not None:
            if ex is not None and ex.state == "running":
                start = ex.steps[ex.start_idx] if ex.start_idx >= 0 else None
                if start is not None and (start.target - clk.pos(now)) / max(clk.speed(), 1e-6) / clk.period_s < left - 4:
                    return                                   # it will start in time
            self.l1_wait = ("end of track", clk.pos_analysis(now))
            return
        self._start_loop_hold(now, "A near its end, nothing ready")

    def _has_next_or_backup(self) -> bool:
        return self._has_next() or self.phase == "running"

    def _start_loop_hold(self, now: float, reason: str) -> None:
        if self.hold is not None:
            return
        self.fb["L3"] += 1
        self.hold = fb.LoopHold(self.bridge, self.log, self.cfg, self.cur.group, self.cur.f)
        self.log.emit("fallback", level="L3", reason=reason, action="hold armed")

    def _loop_hold(self, now: float, states: dict, clk: DeckClock) -> None:
        hold = self.hold
        if hold is None:
            return
        st = states[self.cur.group]
        hold.tick(now, clk, st.loop_enabled)
        if hold.state == "failed":
            self.hold = None
            self.l1_wait = ("L3 no room", clk.pos_analysis(now))
            return
        if self.exec is not None and self.exec.kind == "L3" and self.exec.state == "running":
            return
        target = self._ready_target()
        if target is None:
            return
        g, f, cue_s, label = target
        tp = hold.exit_plan(clk, now, f, cue_s)
        if tp is None:
            return
        if self.exec is not None:
            self.exec.abort("l3_exit")
            self.exec = None
        self.log.emit("fallback", level="L3", action="exit", into=label, b=f.content_hash)
        self.b_group, self.next_f = g, f
        self._arm_exec(now, states, tp, f, g, "L3")

    # ------------------------------------------------------------------ silence watchdog
    def _silence_watch(self, now: float, states: dict) -> None:
        if self.phase != "running":
            return
        live = [g for g, s in self.decks.slots.items()
                if s.state in (DState.LIVE, DState.BACKGROUND, DState.OUTGOING)]
        expect = bool(live)
        quiet = self.exec is not None and self.exec.expect_quiet_until > now
        if self.watchdog.tick(now, self.bridge.main_vu(), expect, quiet):
            self._emergency(now, states, "silence")

    def _emergency(self, now: float, states: dict, reason: str) -> None:
        """Start the BACKUP deck at full volume at once."""
        target = None
        bg = self.backup_g
        if bg and self.decks.ready(bg):
            target = (bg, self.decks.slot(bg).features, self.decks.slot(bg).cue_s or 0.0, "backup")
        else:
            target = self._ready_target()
        self.fb["silence"] += 1
        if target is None:
            self.log.emit("fallback", level="L1", reason=reason, action="no deck ready for emergency")
            if self.cfg.enable_l2 and self.l2.armed_at is None:
                self.fb["L2"] += 1
                self.l2.engage(now, reason)
            return
        g, f, cue_s, label = target
        b = self.bridge
        if self.exec is not None:
            self.exec.abort("replanned")
            self.exec = None
        b.set(g, "sync_enabled", 0)
        b.set(g, "volume", 1.0)
        for c in ("eq_low", "eq_mid", "eq_high"):
            b.set(g, c, 1.0)
        b.set(g, "filter", 0.5)
        b.set(g, "play", 1)
        self.decks.to(g, DState.LIVE, f"emergency {reason}")
        self.log.emit("fallback", level="L1", reason=reason, action="emergency start", deck=g,
                      hash=f.content_hash, into=label)
        for og, s in list(self.decks.slots.items()):
            if og != g and s.state in (DState.LIVE, DState.BACKGROUND, DState.OUTGOING):
                b.set(og, "play", 0)
                self.decks.release(og, "emergency")
        if self.next_f is not None and self.b_group and self.b_group != g:
            self.decks.cancel(self.b_group)
        self.played.append(self.cur.f.content_hash)
        self.cur = Cur(g, f, cue_s, now)
        if g == self.backup_g:
            self.backup_g = None
        self.b_group = self.next_f = self.next_plan = None
        self.hold = None
        self.l1_wait = None
        self.watchdog.arm(now)
        self.last_transition = {"tid": "emergency", "how": "emergency", "b": f.content_hash}
        self._replan_now(now, states, after_transition=True)

    # ------------------------------------------------------------------ backup deck
    def _manage_backup(self, now: float, states: dict, clk: DeckClock) -> None:
        if self.phase != "running" or self.cur is None:
            return
        cur = self.cur
        upcoming = {s.track_hash for s in self.plan.slots[len(self.played) + 1:len(self.played) + 3]}
        if self.next_f is not None:
            upcoming.add(self.next_f.content_hash)
        g = self.backup_g
        if g is not None:
            if self.exec is not None and self.exec.bg == g:
                return                                       # it is being used right now
            slot = self.decks.slot(g)
            f = slot.features or (slot.job.features if slot.job else None)
            job = slot.job
            if job is not None and job.status == "failed":
                self.backup_bad[job.features.content_hash] = now
                self.decks.release(g, "backup failed")
                self.backup_g = None
                self.backup_retry_t = now + 2.0
                return
            if f is not None and f.content_hash in upcoming and slot.state in (DState.CUED, DState.VERIFIED, DState.LOADING):
                self.log.emit("backup_swap", old=f.content_hash, reason="now in the next slots")
                self.decks.cancel(g)
                if slot.state != DState.LOADING:
                    self.decks.release(g, "backup swap")
                self.backup_g = None
            return
        if now < self.backup_retry_t or self.exec is not None and self.exec.b_started:
            return
        cand = self._pick_backup(cur, upcoming, now)
        if cand is None:
            return
        g = next((x for x in BACKUP_DECKS + MAIN_DECKS
                  if x != cur.group and x != self.b_group and self.decks.is_free(x)), None)
        if g is None:
            return
        cue = first_strong_downbeat(cand)
        self.backup_g, self.backup_cue_s = g, cue
        self.decks.request_load(g, cand, cue, priority=2, tag="backup")
        self.log.emit("backup_pick", deck=g, hash=cand.content_hash, title=cand.title,
                      energy=cand.energy_level)

    def _pick_backup(self, cur: Cur, upcoming: set, now: float) -> Optional[TrackFeatures]:
        bad = {h for h, t0 in self.backup_bad.items() if now - t0 < 20.0}     # a failed track is retried later
        banned = {cur.f.content_hash} | upcoming | bad | set(self._excl(now))
        cands = [f for f in self.pool if f.content_hash not in banned]
        if not cands:
            return None
        unplayed = [f for f in cands if f.content_hash not in self.played]
        cands = unplayed or cands
        want = self.cfg.backup_energy

        def key(f: TrackFeatures):
            return (not f.grid_reliable, abs(f.energy_level - want), abs(f.bpm - cur.f.bpm) / max(cur.f.bpm, 1),
                    f.content_hash)
        return min(cands, key=key)

    # ------------------------------------------------------------------ the end
    def _ending(self, now: float, states: dict, clk: DeckClock, sta) -> None:
        if not sta.play and clk.pos(now) >= sta.duration - 1.0 > 0:
            self.phase = "done"
            self.log.emit("session_done", played=len(self.played) + 1)
        elif self._ended_t is None and clk.beats_to_end(now) < 1:
            self._ended_t = now

    # ================================================================== controls
    def _controls(self, now: float, states: dict, clk: DeckClock) -> None:
        if self.phase != "running":
            return
        started = self.exec is not None and self.exec.b_started
        if self._skip:
            if started or self.exec is not None and self.exec.kind in ("L1", "L3", "skip"):
                self._skip = False
                self.log.emit("skip", ignored=True, reason="transition already running")
            elif self.next_f is not None or self.exec is not None:
                self._skip = False
                self._do_skip(now, states, clk)
            elif not self._has_next():
                self._skip = False
                self.log.emit("skip", ignored=True, reason="no next track")
        if (self._pending_nudge or self._pending_request) and not started and self._plan_job is None \
                and (self.exec is None or self.exec.kind == "planned"):
            self._apply_replan_request(now, states, clk)

    def _apply_replan_request(self, now: float, states: dict, clk: DeckClock) -> None:
        if not self._has_next():
            self._pending_nudge, self._pending_request = 0, None
            return
        nudge, req = self._pending_nudge, self._pending_request
        self._pending_nudge, self._pending_request = 0, None
        self._begin_planning(now, states, clk, replan=True, nudge=nudge, request=req)

    def _do_skip(self, now: float, states: dict, clk: DeckClock) -> None:
        cur = self.cur
        b = self.next_f
        if b is None:
            return
        g = self.b_group
        if self.exec is not None:
            self.exec.abort("skip")
            self.exec = None
        if g is None:
            g = self._pick_b_group()
            if g is None:
                self._skip = True
                return
        echo = self._echo_ok()
        lead_beats = 6.0 if echo else 2.0
        lead_s = max(2.0, lead_beats * clk.period_s / max(clk.speed(), 0.25))
        earliest = clk.pos_analysis(now) + lead_s
        anchor = None
        room = 13 if echo else 2
        for t in fb.lines_of(cur.f) + list(cur.f.downbeats_s):
            if t >= earliest and (cur.f.duration_s - t) / clk.period_s >= room:
                anchor = t
                break
        technique = "echo_out" if echo else "cut"
        if anchor is None and echo:
            technique, room = "cut", 2
            anchor = next((t for t in cur.f.downbeats_s if t >= earliest
                           and (cur.f.duration_s - t) / clk.period_s >= room), None)
        if anchor is None:
            self.log.emit("skip", ignored=True, reason="no room left in A; L1")
            self.next_f = b
            self.b_group = g
            self.l1_wait = ("skip: no room", clk.pos_analysis(now))
            return
        b_in = first_strong_downbeat(b)
        d = Draft(technique, 0, 0, anchor, b_in, False, "skip: next 8-bar line")
        steps = compile_steps(d, cur.f, b)
        tp = TransitionPlan(cur.f.content_hash, b.content_hash, technique,
                            CueChoice(anchor, b_in, d.reason), 0, "no_sync", steps, 0.0,
                            checks=["skip"], fallback_only=False)
        self.fb["skip"] += 1
        self.log.emit("skip", technique=technique, anchor_s=round(anchor, 3), b=b.content_hash)
        self.next_plan = tp
        self.b_group = g
        self._arm_exec(now, states, tp, b, g, "skip")

    def _after_resume(self, now: float, states: dict, clk: DeckClock) -> None:
        ex = self.exec
        if ex is None or ex.state != "running":
            return
        if not ex.b_started:
            ex.abort("replanned", restore=True)
            self.exec = None
            self.next_f = self.next_plan = None
            self.b_group = None
            self._begin_planning(now, states, clk, replan=False)
            return
        # B is already on air: finish the hand-over quickly instead of replaying overdue steps
        pos = clk.pos_analysis(now)
        anchor = nearest_downbeat(self.cur.f, pos)
        steps = [Step(0.0, "ramp", {"deck": "B", "control": "volume", "to": 1.0, "beats": 2.0}),
                 Step(0.0, "ramp", {"deck": "A", "control": "volume", "to": 0.0, "beats": 2.0}),
                 Step(2.0, "stop_a", {"deck": "A"}), Step(2.0, "eject_a", {"deck": "A"})]
        tp = TransitionPlan(ex.plan.a_hash, ex.plan.b_hash, "short_blend",
                            CueChoice(pos, ex.plan.cue.b_in_s, "finish after resume"), 2, ex.plan.tempo_policy,
                            steps, 0.0, checks=["resume"], fallback_only=True)
        new = TransitionExecutor(self.env, tp, ex.a, ex.b, ex.ag, ex.bg, self._next_tid("resume"), "resume")
        new.arm(now, states)
        new.start_idx = -1
        new.b_started, new.b_start_t, new.b_confirmed = True, now, states[ex.bg].play
        new.sync_armed = True
        self.exec = new

    # ================================================================== status
    def status(self) -> dict:
        """JSON-able snapshot for the UI / LLM."""
        with self._lock:
            now = self.clock()
            states = self.bridge.state()
            cur = self.cur
            out: dict = {"session": self.log.session, "phase": self.phase, "paused": self.paused,
                         "played": len(self.played), "total": self.total, "transitions": self.transitions}
            if cur is not None:
                clk = self.decks.clock_of(cur.group)
                st = states[cur.group]
                pos = clk.pos_analysis(now) if clk and clk.valid else 0.0
                out["now_playing"] = {
                    "deck": cur.group, "hash": cur.f.content_hash, "title": cur.f.title,
                    "artist": cur.f.artist, "position_s": round(pos, 2), "duration_s": round(cur.f.duration_s, 2),
                    "bpm": round(st.bpm, 2), "native_bpm": round(cur.f.bpm, 2),
                    "beat": round(clk.beat_index(now), 2) if clk and clk.valid else None,
                    "remaining_s": round(max(0.0, cur.f.duration_s - pos), 1), "playing": st.play}
            nxt = None
            if self.next_f is not None:
                ex = self.exec
                plan = (ex.plan if ex else self.next_plan)
                nxt = {"deck": self.b_group, "hash": self.next_f.content_hash, "title": self.next_f.title,
                       "deck_state": self.decks.state_of(self.b_group).value if self.b_group else None,
                       "technique": plan.technique if plan else None,
                       "anchor_s": round(plan.cue.a_out_s, 2) if plan else None, "how": ex.kind if ex else None}
                if plan and cur is not None:
                    clk = self.decks.clock_of(cur.group)
                    if clk and clk.valid:
                        nxt["eta_s"] = round(max(0.0, (plan.cue.a_out_s - clk.pos_analysis(now))
                                                 / max(clk.speed(), 1e-6)), 1)
            out["next"] = nxt
            out["decks"] = self.decks.summary()
            out["backup"] = None if not self.backup_g else {"deck": self.backup_g,
                                                           "state": self.decks.state_of(self.backup_g).value}
            counts = self.log.counts
            out["fallbacks"] = {"L1": self.fb["L1"], "L2": self.fb["L2"], "L3": self.fb["L3"],
                                "retarget": self.fb["retarget"], "skip": self.fb["skip"],
                                "silence": self.fb["silence"], "underrun": self.watchdog.underruns,
                                "load_fail": counts.get("load_fail", 0), "errors": self.errors}
            out["effective_bpm"] = {k: round(v, 2) for k, v in self.effective_bpm.items()}
            out["ratings"] = len(self.ratings)
            out["pending"] = {"nudge": self._pending_nudge, "request": self._pending_request, "skip": self._skip}
            out["last_events"] = [{k: v for k, v in r.items() if k not in ("wall", "src")}
                                  for r in self.log.tail(15)]
            return out

    # ================================================================== scheduling hint
    def _hint(self, now: float) -> float:
        """Seconds until the next tick is needed: 10 ms near work, up to 0.25 s when idle."""
        cfg = self.cfg
        if self.phase in ("init", "starting"):
            return cfg.tick_s
        if self.phase != "running" and self.phase != "ending":
            return 0.5
        h = 0.25
        if self._plan_job is not None or self._arm_wait is not None or self.l1_wait is not None \
                or self._skip or self._pending_nudge or self._pending_request:
            return cfg.tick_s
        for s in self.decks.slots.values():
            if s.job is not None and s.job.status in ("queued", "active") or s.eject_pending:
                return cfg.tick_s
        if self.watchdog.silence_since is not None or self.hold is not None:
            return cfg.tick_s
        if self.exec is not None:
            h = min(h, max(cfg.tick_s, self.exec.next_due_in(now) - 0.1))
            if self.exec.b_started:
                h = min(h, 0.05)
        return max(cfg.tick_s, h)
