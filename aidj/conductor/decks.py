"""Deck state machine and the load -> verify -> cue pipeline.

States: EMPTY, LOADING, VERIFIED, CUED, BACKGROUND, LIVE, OUTGOING, STOPPED.
  * a track is VERIFIED only when the deck reports track_loaded and a duration within 0.5 s of the
    feature store (an "ok" ack only means "queued");
  * a deck becomes CUED only from VERIFIED, after a seek to position_s was observed with play=0 and
    volume 0 (and every stale control of the previous track was reset);
  * a deck is never loaded while playing, never twice within 0.5 s, and an occupied deck is ejected
    (and seen empty) first. Ejecting an empty deck reloads the last track in Mixxx, so ejects are
    only sent on a snapshot that is newer than the previous eject.
"""
from __future__ import annotations

import enum
import logging
from collections import deque
from typing import Any, Callable, Optional

from ..contracts import DeckState, TrackFeatures
from .clock import DeckClock
from .config import ConductorConfig
from .log import EventLog

log = logging.getLogger("aidj.conductor")

MAIN_DECKS = ["[Channel1]", "[Channel2]"]
BACKUP_DECKS = ["[Channel3]", "[Channel4]"]
ALL_DECKS = MAIN_DECKS + BACKUP_DECKS
UNIT = "[EffectRack1_EffectUnit1]"
EFFECT1 = "[EffectRack1_EffectUnit1_Effect1]"


class DState(str, enum.Enum):
    EMPTY = "EMPTY"
    LOADING = "LOADING"
    VERIFIED = "VERIFIED"
    CUED = "CUED"
    BACKGROUND = "BACKGROUND"
    LIVE = "LIVE"
    OUTGOING = "OUTGOING"
    STOPPED = "STOPPED"


S = DState
_ALLOWED: dict[DState, set[DState]] = {
    S.EMPTY: {S.LOADING},
    S.LOADING: {S.VERIFIED, S.EMPTY},
    S.VERIFIED: {S.CUED, S.LOADING},
    S.CUED: {S.BACKGROUND, S.LIVE, S.LOADING, S.VERIFIED},
    S.BACKGROUND: {S.LIVE, S.OUTGOING},
    S.LIVE: {S.OUTGOING},
    S.OUTGOING: {S.LIVE},
    S.STOPPED: {S.LOADING},
}
# reality wins: a deck can always end up stopped or empty (eject, track ended, operator)
_ALWAYS = {S.STOPPED, S.EMPTY}


def read_control(bridge: Any, group: str, key: str) -> Optional[float]:
    """control() (real bridge) or value() (FakeMixxx has no control())."""
    for name in ("control", "value"):
        fn = getattr(bridge, name, None)
        if callable(fn):
            try:
                return fn(group, key)
            except Exception:
                return None
    return None


def dump_state(bridge: Any) -> None:
    fn = getattr(bridge, "dump_state", None)
    if callable(fn):
        try:
            fn()
        except Exception:
            log.exception("dump_state failed")


class Job:
    """One load (+ cue) request for a deck."""

    def __init__(self, features: TrackFeatures, cue_s: float, priority: int, seq: int, tag: str):
        self.features = features
        self.cue_s = cue_s
        self.priority = priority
        self.seq = seq
        self.tag = tag
        self.status = "queued"          # queued | active | done | failed | cancelled
        self.phase = ""                 # eject | load | cue
        self.attempts = 0
        self.reason = ""
        self.t_phase = 0.0
        self.ack: Optional[str] = None
        self.cue_tries = 0
        self.cue_sent_t = 0.0
        self.eject_tries = 0
        self.cue_only = False

    @property
    def finished(self) -> bool:
        return self.status in ("done", "failed", "cancelled")


class DeckSlot:
    def __init__(self, group: str) -> None:
        self.group = group
        self.state = S.EMPTY
        self.features: Optional[TrackFeatures] = None     # what is verified in the deck
        self.cue_s: Optional[float] = None                # analysis seconds the deck is parked at
        self.clock: Optional[DeckClock] = None
        self.job: Optional[Job] = None
        self.last_load_t = -1e9
        self.last_eject_t = -1e9
        self.eject_pending = False
        self.eject_tries = 0
        self.since = 0.0
        self.failed_hash: Optional[str] = None            # last load that failed twice
        self.history: list[tuple[float, str]] = []


class DeckManager:
    def __init__(self, bridge: Any, elog: EventLog, cfg: ConductorConfig,
                 clock: Callable[[], float]) -> None:
        self.bridge = bridge
        self.log = elog
        self.cfg = cfg
        self.clock = clock
        self.slots = {g: DeckSlot(g) for g in ALL_DECKS}
        self._queue: list[Job] = []
        self._seq = 0
        self._acks: deque = deque()
        self.illegal = 0
        self.loads_sent: list[tuple[float, str, str]] = []   # (t, deck, path) for audits
        bridge.add_listener(self._listener)

    # ------------------------------------------------------------------ plumbing
    def _listener(self, kind: str, data: dict) -> None:       # may run on the MIDI thread
        if kind == "load":
            self._acks.append(dict(data))

    def slot(self, group: str) -> DeckSlot:
        return self.slots[group]

    def state_of(self, group: str) -> DState:
        return self.slots[group].state

    def clock_of(self, group: str) -> Optional[DeckClock]:
        return self.slots[group].clock

    def to(self, group: str, new: DState, why: str = "") -> bool:
        s = self.slots[group]
        if new == s.state:
            return True
        if new not in _ALWAYS and new not in _ALLOWED.get(s.state, set()):
            self.illegal += 1
            self.log.emit("error", where="deck_state", deck=group, detail=f"{s.state.value}->{new.value}",
                          why=why)
            return False
        s.history.append((self.clock(), new.value))
        s.state, s.since = new, self.clock()
        if new in (S.EMPTY, S.STOPPED):
            if new == S.EMPTY:
                s.features, s.cue_s, s.clock = None, None, None
        self.log.emit("deck_state", deck=group, state=new.value, why=why,
                      hash=s.features.content_hash if s.features else None)
        return True

    # ------------------------------------------------------------------ requests
    def request_load(self, group: str, features: TrackFeatures, cue_s: float, priority: int = 1,
                     tag: str = "") -> Job:
        """Load+verify+cue `features` on the deck. No-op (returns a done job) if the same track
        is already CUED at cue_s."""
        s = self.slots[group]
        if s.job and not s.job.finished:
            j = s.job
            if j.features.content_hash == features.content_hash:
                if abs(j.cue_s - cue_s) > 1e-6:
                    j.cue_s = cue_s
                    if j.phase == "cue":
                        j.cue_tries, j.cue_sent_t = 0, 0.0
                return j
            self.cancel(group)
        job = Job(features, cue_s, priority, self._seq, tag)
        self._seq += 1
        if (s.state == S.CUED and s.features and s.features.content_hash == features.content_hash
                and s.cue_s is not None and abs(s.cue_s - cue_s) < 1e-6):
            job.status = "done"
            return job
        s.job = job
        s.failed_hash = None
        self._queue.append(job)
        return job

    def cancel(self, group: str) -> None:
        s = self.slots[group]
        j = s.job
        if j and not j.finished:
            j.status = "cancelled"
            if j in self._queue:
                self._queue.remove(j)
            if s.state == S.LOADING and j.phase in ("eject", "load", "cue") and not s.features:
                pass
        s.job = None

    def release(self, group: str, why: str = "") -> None:
        """A finished deck: the caller already sent play=0. Reset it and eject (confirmed in tick)."""
        s = self.slots[group]
        self.cancel(group)
        self.to(group, S.STOPPED, why or "release")
        s.eject_pending, s.eject_tries = True, 0
        self._eject(s)

    def set_features_cued(self, group: str, features: TrackFeatures, cue_s: float) -> None:
        """Used by the conductor when it adopts an already playing deck (never for loading)."""
        s = self.slots[group]
        s.features, s.cue_s = features, cue_s
        s.clock = DeckClock(features, self.cfg.jump_tol_s, self.cfg.max_extrapolate_s,
                            self.cfg.stale_s, self.cfg.latency_s)

    def busy(self, group: str) -> bool:
        s = self.slots[group]
        return s.state in (S.LOADING, S.BACKGROUND, S.LIVE, S.OUTGOING) or bool(s.job and not s.job.finished)

    def is_free(self, group: str) -> bool:
        s = self.slots[group]
        return s.state in (S.EMPTY, S.STOPPED) and not s.eject_pending and not (s.job and not s.job.finished)

    def ready(self, group: str) -> bool:
        s = self.slots[group]
        return s.state == S.CUED and s.features is not None

    # ------------------------------------------------------------------ eject/load primitives
    def _eject(self, s: DeckSlot) -> None:
        self.bridge.trigger(s.group, "eject")
        s.last_eject_t = self.clock()

    def _eject_ok(self, s: DeckSlot, st: DeckState, now: float) -> bool:
        """May we send an eject? Only if the deck is seen loaded on a snapshot taken after the
        previous eject had time to act (ejecting an empty deck brings the last track back)."""
        if not st.track_loaded:
            return False
        if st.play:
            return False
        return st.t >= s.last_eject_t + self.cfg.eject_margin_s and now - s.last_eject_t >= self.cfg.eject_margin_s

    # ------------------------------------------------------------------ the loop
    def tick(self, now: float, states: dict[str, DeckState]) -> None:
        cfg = self.cfg
        acks, self._acks = self._acks, deque()
        for a in acks:
            s = self.slots.get(a.get("deck", ""))
            if s and s.job and s.job.phase == "load":
                s.job.ack = a.get("status")
        for g, s in self.slots.items():
            st = states.get(g)
            if st is None:
                continue
            if s.clock is not None:
                s.clock.observe(st)
            self._watch(s, st, now)
        for s in self.slots.values():
            j = s.job
            if j and j.status == "active":
                self._step(s, j, states[s.group], now)
        if not any(s.job and s.job.status == "active" and s.job.phase in ("eject", "load")
                   for s in self.slots.values()):
            self._start_next(now, states)

    def _watch(self, s: DeckSlot, st: DeckState, now: float) -> None:
        if s.state == S.STOPPED and s.eject_pending:
            if not st.track_loaded and st.t >= s.last_eject_t:
                s.eject_pending = False
                self.to(s.group, S.EMPTY, "ejected")
            elif now - s.last_eject_t > self.cfg.eject_timeout_s:
                if s.eject_tries >= 3:
                    s.eject_pending = False                   # leave it STOPPED; a load will eject
                    self.log.emit("error", where="eject", deck=s.group, detail="eject not confirmed")
                elif self._eject_ok(s, st, now):
                    s.eject_tries += 1
                    self._eject(s)
        elif s.state in (S.VERIFIED, S.CUED) and not st.track_loaded and not (s.job and s.job.status == "active"):
            if now - s.since > 0.5:
                self.log.emit("error", where="deck", deck=s.group, detail="track vanished")
                self.to(s.group, S.EMPTY, "vanished")

    def _start_next(self, now: float, states: dict[str, DeckState]) -> None:
        queued = [j for s in self.slots.values() for j in [s.job] if j and j.status == "queued"]
        if not queued:
            return
        job = min(queued, key=lambda j: (j.priority, j.seq))
        s = next(s for s in self.slots.values() if s.job is job)
        st = states[s.group]
        if st.play or s.state in (S.BACKGROUND, S.LIVE, S.OUTGOING):
            self._fail(s, job, "deck_busy", final=True)
            return
        job.status = "active"
        job.t_phase = now
        if job in self._queue:
            self._queue.remove(job)
        same = (s.features is not None and s.features.content_hash == job.features.content_hash
                and st.track_loaded and abs(st.duration - job.features.duration_s) <= self.cfg.duration_tol_s)
        if same and s.state in (S.VERIFIED, S.CUED, S.STOPPED):
            job.cue_only = True
            self._enter_cue(s, job, now)
            return
        if s.state != S.LOADING:
            self.to(s.group, S.LOADING, "load")
        s.features, s.cue_s, s.clock = None, None, None
        job.eject_tries = 0
        if st.track_loaded or s.eject_pending:
            job.phase = "eject"
        else:
            job.phase = "load"
            self._maybe_send_load(s, job, st, now)

    def _step(self, s: DeckSlot, job: Job, st: DeckState, now: float) -> None:
        cfg = self.cfg
        if job.phase == "eject":
            if st.play:
                return self._fail(s, job, "deck_busy", final=True)
            if not st.track_loaded and st.t >= s.last_eject_t:
                job.phase, job.t_phase = "load", now
                s.eject_pending = False
            else:
                if now - s.last_eject_t >= cfg.eject_timeout_s or job.eject_tries == 0:
                    if job.eject_tries >= 3:
                        return self._fail(s, job, "eject_failed", final=True)
                    if self._eject_ok(s, st, now):
                        job.eject_tries += 1
                        self._eject(s)
                return
        if job.phase == "load":
            if s.last_load_t < job.t_phase:                      # not sent yet in this phase
                self._maybe_send_load(s, job, st, now)
                return
            if st.track_loaded and st.duration > 0 and st.t >= s.last_load_t + cfg.state_settle_s:
                if abs(st.duration - job.features.duration_s) <= cfg.duration_tol_s:
                    s.features = job.features
                    s.clock = DeckClock(job.features, cfg.jump_tol_s, cfg.max_extrapolate_s,
                                        cfg.stale_s, cfg.latency_s)
                    s.clock.observe(st)
                    self.to(s.group, S.VERIFIED, "duration ok")
                    self.log.emit("load_ok", deck=s.group, hash=job.features.content_hash,
                                  duration=st.duration, attempt=job.attempts + 1)
                    self._enter_cue(s, job, now)
                    return
                return self._fail(s, job, f"wrong_track(duration {st.duration:.1f} != "
                                  f"{job.features.duration_s:.1f})", st=st)
            if job.ack in ("err", "unsupported"):
                return self._fail(s, job, f"ack_{job.ack}", st=st)
            if now - s.last_load_t > cfg.load_timeout_s:
                return self._fail(s, job, "timeout", st=st)
            return
        if job.phase == "cue":
            self._step_cue(s, job, st, now)

    def _maybe_send_load(self, s: DeckSlot, job: Job, st: DeckState, now: float) -> None:
        if now - s.last_load_t < self.cfg.load_gap_s:
            return
        if st.play:
            self._fail(s, job, "deck_busy", final=True, st=st)
            return
        if st.track_loaded:                      # never load onto an occupied deck: eject first
            job.phase, job.eject_tries = "eject", 0
            return
        job.ack = None
        s.last_load_t = now
        try:
            self.bridge.load_path(s.group, job.features.path)
        except Exception as e:        # NotImplementedError (unpatched Mixxx), ValueError, RuntimeError
            self.log.emit("error", where="load_path", deck=s.group, detail=repr(e))
            return self._fail(s, job, f"exception:{type(e).__name__}", final=True, st=st)
        self.loads_sent.append((now, s.group, job.features.path))
        self.log.emit("load_req", deck=s.group, hash=job.features.content_hash, path=job.features.path,
                      attempt=job.attempts + 1)

    def _fail(self, s: DeckSlot, job: Job, reason: str, final: bool = False,
              st: Optional[DeckState] = None) -> None:
        job.attempts += 1
        self.log.emit("load_fail", deck=s.group, hash=job.features.content_hash, reason=reason,
                      attempt=job.attempts)
        now = self.clock()
        if not final and job.attempts < self.cfg.max_load_attempts:
            job.phase, job.t_phase, job.eject_tries = "eject", now, 0       # retry once
            s.eject_pending = False
            return
        job.status, job.reason = "failed", reason
        s.failed_hash = job.features.content_hash
        if s.state in (S.LOADING, S.VERIFIED, S.CUED):
            if st is None:
                st = self.bridge.state()[s.group]
            if st.track_loaded and not st.play:
                self.to(s.group, S.STOPPED, "failed load: eject")
                s.eject_pending, s.eject_tries = True, 0
                self._eject(s)
            elif s.state == S.LOADING:
                self.to(s.group, S.EMPTY, "failed load")

    # ------------------------------------------------------------------ cue
    def _enter_cue(self, s: DeckSlot, job: Job, now: float) -> None:
        job.phase, job.t_phase, job.cue_tries = "cue", now, 0
        if s.state == S.CUED:
            self.to(s.group, S.VERIFIED, "re-cue")
        elif s.state == S.STOPPED:
            self.to(s.group, S.LOADING, "reuse")
            self.to(s.group, S.VERIFIED, "reuse")
        self._reset_controls(s.group)
        self._send_seek(s, job, now)

    def _reset_controls(self, group: str) -> None:
        """Nothing of the previous track may leak into the next one (rate, sync, EQ, loops ...)."""
        b = self.bridge
        b.set(group, "play", 0)
        b.set(group, "sync_enabled", 0)
        b.set(group, "rate", 0)
        b.set(group, "volume", 0)
        b.set(group, "quantize", 1)
        b.set(group, "pregain", 1)
        for control in ("eq_low", "eq_mid", "eq_high"):
            b.set(group, control, 1.0)
        b.set(group, "filter", 0.5)
        b.set(UNIT, f"group_{group}_enable", 0)

    def _send_seek(self, s: DeckSlot, job: Job, now: float) -> None:
        f = job.features
        try:
            self.bridge.seek_seconds(s.group, job.cue_s + f.decoder_offset_s)
        except ValueError:
            pass                                       # duration not known yet: retry next tick
        job.cue_tries += 1
        job.cue_sent_t = now

    def _step_cue(self, s: DeckSlot, job: Job, st: DeckState, now: float) -> None:
        cfg = self.cfg
        f = job.features
        if not st.track_loaded:
            return self._fail(s, job, "track_vanished", final=True)
        if now - job.cue_sent_t < 0.0:
            return
        want = job.cue_s + f.decoder_offset_s
        pos = st.playposition * st.duration
        fresh = st.t >= job.cue_sent_t + cfg.state_settle_s
        if fresh and not st.play and st.volume <= 0.02 and abs(pos - want) <= cfg.cue_tolerance_s:
            self.to(s.group, S.CUED, "seek confirmed")
            s.cue_s = job.cue_s
            job.status = "done"
            self.log.emit("cue_ok", deck=s.group, hash=f.content_hash, position_s=job.cue_s,
                          error_ms=round((pos - want) * 1000, 2))
            return
        if now - job.cue_sent_t > 0.5:
            if job.cue_tries >= 4 or now - job.t_phase > cfg.cue_timeout_s:
                self.log.emit("error", where="cue", deck=s.group, detail=f"pos {pos:.3f} want {want:.3f}")
                job.status, job.reason = "failed", "cue_fail"
                self.log.emit("load_fail", deck=s.group, hash=f.content_hash, reason="cue_fail",
                              attempt=job.attempts + 1)
                s.failed_hash = f.content_hash
                return
            if st.play:
                self.bridge.set(s.group, "play", 0)
            if st.volume > 0.02:
                self.bridge.set(s.group, "volume", 0)
            self._send_seek(s, job, now)

    # ------------------------------------------------------------------ summaries
    def summary(self) -> dict[str, dict]:
        out = {}
        for g, s in self.slots.items():
            j = s.job
            out[g] = {"state": s.state.value,
                      "hash": s.features.content_hash if s.features else None,
                      "title": s.features.title if s.features else None,
                      "job": None if not j else {"status": j.status, "phase": j.phase,
                                                 "reason": j.reason, "hash": j.features.content_hash}}
        return out
