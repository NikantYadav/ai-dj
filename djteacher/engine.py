"""TeacherEngine: one long-lived practice session, shared by the CLI and the web UI.

Owns the two observation streams (telemetry bridge + controller reader) and the session
log. Exposes plain, thread-safe methods; nothing here blocks on user input.

Rules enforced here (not in the UI):
  * SB.D5 ear drills: live() never contains BPM, phase or waveform-derived numbers.
  * Listen-back drills: results() withholds steps and coach until confirm_listened().
  * Recording: an attempt only stops a recording it started itself.
  * Re-scoring never changes mastery; only live attempts are recorded in the profile.
"""
from __future__ import annotations

import fcntl
import inspect
import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Optional

from . import catalog, library, paths
from .contracts import (AttemptResult, DrillCard, Event, TrackMeta, TransitionReport,
                        beat_index, load_events, phase_ms, wrap_phase)
from .mixxx_setup import DEFAULT_PROFILE, mixxx_running, read_cfg

DECKS = {"1": "[Channel1]", "2": "[Channel2]"}
NO_LIVE_HELP = ("SB.D5",)
# live() and status() run ~10 Hz: don't spawn pgrep or scan the library every time.
PGREP_TTL_S = 1.5
TRACK_TTL_S = 2.0


# --------------------------------------------------------------------------- settings

@dataclass
class Settings:
    coach_backend: str = "claude_code"     # "claude_code" | "template"
    attempt_model: str = "haiku"           # Claude Code --model for per-attempt comments
    plan_model: str = "sonnet"             # for session planning and "ask the coach"
    effort: str = ""                       # Claude Code --effort ("" = CLI default)
    record: bool = True                    # toggle Mixxx recording per attempt
    latency_ms: float = 0.0                # from tap-along calibration
    mixxx_profile: str = DEFAULT_PROFILE   # Mixxx settings dir (for recordings/launch)
    live_display: bool = True              # learner may turn live numbers off

    @classmethod
    def load(cls) -> "Settings":
        try:
            raw = json.loads(paths.SETTINGS.read_text())
            known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
            return cls(**known)
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self) -> None:
        paths.SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        paths.SETTINGS.write_text(json.dumps(asdict(self), indent=2))


# --------------------------------------------------------------------------- attempts

@dataclass
class Attempt:
    attempt_id: str
    drill_id: str
    params: dict
    t_start: float
    wall_start: float
    t_end: Optional[float] = None
    started_recording: bool = False
    listen_first: bool = False
    listened: bool = False
    result: Optional[AttemptResult] = None
    report: Optional[TransitionReport] = None
    tracks: dict[str, TrackMeta] = field(default_factory=dict)
    coach: Optional[dict] = None           # template text, replaced by Claude's when ready
    recording_file: Optional[str] = None
    error: Optional[str] = None


def listen_first(card: DrillCard) -> bool:
    text = f"{card.verbatim_drill or ''} {card.source_steps}".lower()
    return "listen back" in text or "without looking" in text


def live_help_allowed(card: Optional[DrillCard]) -> bool:
    return card is None or not card.id.startswith(NO_LIVE_HELP)


def tracks_from_events(events: list[Event], attempt_id: Optional[str] = None) -> dict[str, TrackMeta]:
    """Track on each deck from duration/file_bpm in force when the attempt started."""
    start_t = None
    for e in events:
        if e.kind == "mark" and e.data.get("label") == "attempt_start" and (
                attempt_id is None or e.data.get("attempt_id") == attempt_id):
            start_t = e.t
    seen: dict[str, dict[str, float]] = {}
    for e in events:
        if start_t is not None and e.t > start_t + 1.0:   # +1 s: the dump_state reply
            break
        if e.kind == "ctl" and e.data.get("group") in DECKS.values():
            if e.data.get("key") in ("duration", "file_bpm") and e.data.get("value") is not None:
                seen.setdefault(e.data["group"], {})[e.data["key"]] = e.data["value"]
    out: dict[str, TrackMeta] = {}
    for group, v in seen.items():
        meta = library.match_loaded_track(v.get("duration"), v.get("file_bpm"))
        if meta:
            out[group] = meta
    return out


class EngineBusy(RuntimeError):
    pass


# --------------------------------------------------------------------------- engine

class TeacherEngine:
    def __init__(self, open_ports: bool = True) -> None:
        from .bridge import TelemetryBridge
        from .hands import HandsReader
        from .session import Clock, SessionRecorder

        paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._lockf = open(paths.DATA_DIR / "teacher.lock", "w")
        try:   # one engine per machine: a second one would create duplicate DJTeacher ports
            fcntl.flock(self._lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise EngineBusy("another djteacher session is already running")
        self.settings = Settings.load()
        self.clock = Clock()
        self.rec = SessionRecorder(self.clock)
        self.bridge = TelemetryBridge(self.rec, open_ports=open_ports)
        self.hands = HandsReader(self.rec)
        self.controller_open = self.hands.open() if open_ports else False
        self._lock = threading.RLock()
        self.card: Optional[DrillCard] = None
        self.params: dict[str, Any] = {"deck_a": "[Channel1]", "deck_b": "[Channel2]"}
        self.attempts: list[Attempt] = []
        self.current: Optional[Attempt] = None
        self._dumped_for = 0
        self._running_cache: tuple[float, bool] = (float("-inf"), False)
        self._track_cache: dict[tuple, tuple[float, Optional[TrackMeta]]] = {}

    # ----------------------------------------------------------- lifecycle

    def close(self) -> None:
        with self._lock:
            if self.current:
                self.stop_attempt()
            self.hands.close()
            self.bridge.close()
            self.rec.close()
            fcntl.flock(self._lockf, fcntl.LOCK_UN)
            self._lockf.close()

    def tick(self) -> None:
        """Call a few times a second: re-dumps state whenever Mixxx (re)connects."""
        if self.bridge.connections != self._dumped_for:
            self._dumped_for = self.bridge.connections
            self.bridge.dump_state()

    # ----------------------------------------------------------- status

    @property
    def connected(self) -> bool:
        age = self.bridge.last_hello_age()
        return age is not None and age < 5.0

    def status(self) -> dict[str, Any]:
        cur = self.current
        return {
            "mixxx_connected": self.connected,
            "hello_age_s": self.bridge.last_hello_age(),
            "mixxx_running": self._mixxx_running(),
            "controller_open": self.controller_open,
            "session_dir": str(self.rec.session_dir),
            "drill_id": self.card.id if self.card else None,
            "params": self.params,
            "attempt": None if cur is None else {"attempt_id": cur.attempt_id,
                                                 "drill_id": cur.drill_id,
                                                 "elapsed_s": self.clock.now() - cur.t_start},
            "recording": bool(self._state("[Recording]").get("status")),
            "settings": asdict(self.settings),
            "live_help_allowed": live_help_allowed(self.card) and self.settings.live_display,
        }

    def _state(self, group: str) -> dict[str, Any]:
        # once Mixxx goes quiet its last values are history, not the state of the decks
        return self.bridge.latest.get(group, {}) if self.connected else {}

    def _mixxx_running(self) -> bool:
        at, value = self._running_cache
        if time.monotonic() - at > PGREP_TTL_S:
            value = mixxx_running()
            self._running_cache = (time.monotonic(), value)
        return value

    def deck_track(self, deck: str) -> Optional[TrackMeta]:
        st = self._state(DECKS[deck])
        if not st.get("track_loaded"):
            return None
        key = (st.get("duration"), st.get("file_bpm"))
        hit = self._track_cache.get(key)
        if hit is None or time.monotonic() - hit[0] > TRACK_TTL_S:
            hit = (time.monotonic(), library.match_loaded_track(*key))
            self._track_cache[key] = hit
        return hit[1]

    def invalidate_tracks(self) -> None:
        """Call after changing a track's anchor, phrase length or grid flags."""
        self._track_cache.clear()

    def live(self) -> dict[str, Any]:
        """Live view for the UI (~10 Hz). Redacted for drills that forbid live help."""
        allowed = live_help_allowed(self.card) and self.settings.live_display
        decks: dict[str, Any] = {}
        for d, g in DECKS.items():
            st = self._state(g)
            meta = self.deck_track(d)
            info: dict[str, Any] = {
                "loaded": bool(st.get("track_loaded")),
                "playing": bool(st.get("play")),
                "volume": st.get("volume"),
                "track": None if meta is None else {
                    "track_id": meta.track_id, "title": Path(meta.path).stem,
                    "folder": meta.folder, "key": meta.key,
                    "anchor_s": meta.anchor_s, "anchor_verified": meta.anchor_verified,
                    "phrase_bars": meta.phrase_bars},
                "sync": st.get("sync_enabled"), "quantize": st.get("quantize"),
                "has_hotcue1": st.get("hotcue_1_position") is not None and st["hotcue_1_position"] >= 0,
            }
            if allowed:
                info["bpm"] = st.get("bpm")
                info["file_bpm"] = st.get("file_bpm")
                pos = (st.get("playposition") or 0) * (st.get("duration") or 0)
                if meta and meta.anchor_s is not None and meta.anchor_verified and st.get("file_bpm"):
                    b = beat_index(pos, meta.anchor_s, st["file_bpm"])
                    pb = meta.phrase_bars or 8
                    info["count"] = {"beat_in_bar": int(b % 4) + 1, "bar": int(b // 4) + 1,
                                     "bar_in_phrase": int((b // 4) % pb) + 1,
                                     "phrase": int(b // (4 * pb)) + 1, "phrase_bars": pb,
                                     "before_anchor": b < 0}
            decks[d] = info
        out: dict[str, Any] = {"connected": self.connected, "decks": decks,
                               "recording": bool(self._state("[Recording]").get("status")),
                               "attempt_running": self.current is not None,
                               "live_help_allowed": allowed}
        if allowed:
            a, b = self._state("[Channel1]"), self._state("[Channel2]")
            if a.get("play") and b.get("play") and a.get("bpm") and b.get("bpm") \
                    and a.get("beat_distance") is not None and b.get("beat_distance") is not None:
                out["phase_ms"] = phase_ms(wrap_phase(a["beat_distance"] - b["beat_distance"]),
                                           b["bpm"])
            out["crossfader"] = self._state("[Main]").get("crossfader")
        return out

    # ----------------------------------------------------------- drill + preflight

    def set_drill(self, drill_id: str, variant: Optional[str] = None, deck_a: str = "1",
                  fade_bars: Optional[int] = None, random: bool = False) -> DrillCard:
        card = catalog.get(drill_id)
        if not card.scorer:
            raise ValueError(f"{card.id} has no scorer ({card.evidence_label}); read it instead")
        with self._lock:
            if self.current:
                raise RuntimeError("stop the running attempt first")
            self.card = card
            p: dict[str, Any] = {"deck_a": DECKS[deck_a], "deck_b": DECKS["2" if deck_a == "1" else "1"]}
            if variant:
                p["variant"] = variant
            if fade_bars:
                p["fade_bars"] = fade_bars
            if random:
                p["random"] = True
            if self.settings.latency_ms:
                p["latency_ms"] = self.settings.latency_ms
            self.params = p
        return card

    def preflight(self) -> list[dict[str, Any]]:
        """Checks before an attempt, each with an optional one-click fix id."""
        checks: list[dict[str, Any]] = []

        def add(cid, ok, msg, fix=None):
            checks.append({"id": cid, "ok": ok, "message": msg, "fix": None if ok else fix})

        add("mixxx", self.connected, "Mixxx is connected" if self.connected else
            "Mixxx isn't connected: start Mixxx (dismiss any sound-device dialog)")
        add("controller", self.controller_open, "Inpulse controller found" if self.controller_open
            else "Inpulse not found: hand timing (button presses) will be missing")
        if self.card is None:
            add("drill", False, "Choose a drill first")
            return checks
        da = "1" if self.params["deck_a"] == "[Channel1]" else "2"
        db = "2" if da == "1" else "1"
        for role, d in (("A (outgoing)", da), ("B (incoming)", db)):
            meta = self.deck_track(d)
            st = self._state(DECKS[d])
            if not st.get("track_loaded"):
                add(f"track_{d}", False, f"Deck {d} ({role}) has no track loaded")
                continue
            if meta is None:
                add(f"track_{d}", False, f"Deck {d}: track not found in the Mixxx library")
                continue
            add(f"track_{d}", True, f"Deck {d} ({role}): {Path(meta.path).stem}")
            if self.card.scorer not in ("levels", "beatmatch"):
                ok = meta.anchor_s is not None and meta.anchor_verified and bool(meta.phrase_bars)
                add(f"anchor_{d}", ok,
                    f"Deck {d} has a verified downbeat anchor" if ok else
                    f"Deck {d} has no verified downbeat anchor: bar/phrase steps can't be scored. "
                    f"Set hot cue 1 on the first dependable downbeat, then save it as the anchor",
                    fix={"action": "anchor", "deck": d} if st.get("hotcue_1_position", -1) >= 0 else None)
        db_group = DECKS[db]
        need_off = self.card.scorer in ("beatmatch", "cut", "cue_play") or self.card.id.startswith("SB")
        if need_off:
            for key, label in (("sync_enabled", "Sync"), ("quantize", "Quantize")):
                on = bool(self._state(db_group).get(key))
                add(f"{key}_{db}", not on,
                    f"{label} is off on deck {db}" if not on else
                    f"{label} is on for deck {db}: your own timing can't be observed",
                    fix={"action": "set", "group": db_group, "key": key, "value": 0})
        if self.card.id.startswith("SB"):
            rr = self._state(DECKS[da]).get("rateRange")
            if rr is not None:
                add("rate_range", rr >= 0.1, f"Pitch range ±{rr * 100:.0f}%" + (
                    "" if rr >= 0.1 else ": set ≥10% in Preferences > Decks (DDJT's 10% test move)"))
        return checks

    def apply_fix(self, fix: dict[str, Any]) -> None:
        if fix.get("action") == "set":
            self.bridge.set(fix["group"], fix["key"], float(fix["value"]))
        else:
            raise ValueError(f"fix {fix!r} needs the learner (e.g. confirming an anchor by ear)")

    # ----------------------------------------------------------- anchors

    def save_anchor(self, deck: str, phrase_bars: int, confirmed_by_ear: bool) -> TrackMeta:
        if not confirmed_by_ear:
            raise ValueError("confirm the anchor by ear first (count bars from it)")
        if phrase_bars not in (4, 8, 16):
            raise ValueError("phrase length must be 4, 8 or 16 bars")
        self.bridge.dump_state()
        time.sleep(0.4)
        st = self._state(DECKS[deck])
        meta = self.deck_track(deck)
        pos, sr = st.get("hotcue_1_position"), st.get("track_samplerate")
        if meta is None:
            raise ValueError(f"could not identify the track on deck {deck}")
        if pos is None or pos < 0 or not sr:
            raise ValueError(f"deck {deck} has no hot cue 1")
        meta.anchor_s, meta.anchor_verified, meta.phrase_bars = pos / (2 * sr), True, phrase_bars
        library.save_track_meta(meta)
        self.invalidate_tracks()
        return meta

    # ----------------------------------------------------------- attempts

    def start_attempt(self) -> Attempt:
        with self._lock:
            if self.card is None:
                raise RuntimeError("choose a drill first")
            if self.current is not None:
                raise RuntimeError("an attempt is already running")
            if not self.connected:
                raise RuntimeError("Mixxx is not connected")
            self.bridge.dump_state()
            time.sleep(0.3)
            if self.settings.latency_ms:   # may have changed since the drill was chosen
                self.params["latency_ms"] = self.settings.latency_ms
            else:
                self.params.pop("latency_ms", None)
            aid = f"a{len(self.attempts) + 1}"
            att = Attempt(aid, self.card.id, dict(self.params, attempt_id=aid),
                          self.clock.now(), time.time(), listen_first=listen_first(self.card))
            self.rec.mark("attempt_start", drill_id=self.card.id, attempt_id=aid, params=self.params)
            if self.settings.record and not self._state("[Recording]").get("status"):
                self.bridge.toggle_recording()
                att.started_recording = True
            self.current = att
            self.attempts.append(att)
            return att

    def stop_attempt(self) -> Attempt:
        """End the attempt and score it (fast). Coaching is separate: coach()."""
        from .coach.template import template_coach
        from .mastery import LearnerProfile
        from .scoring import build_transition_report, score_attempt

        with self._lock:
            att = self.current
            if att is None:
                raise RuntimeError("no attempt is running")
            # last known value on purpose: a stalled Mixxx must not leave us recording
            if att.started_recording and self.bridge.latest.get("[Recording]", {}).get("status"):
                self.bridge.toggle_recording()
            self.rec.mark("attempt_end", drill_id=att.drill_id, attempt_id=att.attempt_id)
            att.t_end = self.clock.now()
            self.current = None
        time.sleep(0.25)
        try:
            events = load_events(str(self.rec.path))
            att.tracks = tracks_from_events(events, att.attempt_id)
            att.result = score_attempt(att.drill_id, events, att.tracks, att.params)
            att.report = build_transition_report(att.result, att.tracks)
            profile = LearnerProfile.load()
            att.coach = {"text": template_coach(att.report, profile), "source": "template",
                         "verified": True, "problems": [], "pending": False}
            if not att.listen_first:      # listen-back drills update mastery after listening
                self._record_mastery(att)
            self._save_report(att)
        except Exception as exc:  # the session survives; the log is kept
            att.error = repr(exc)
        if att.started_recording:
            att.recording_file = self._find_recording(att)
        return att

    def profile_attempt_id(self, attempt_id: str) -> str:
        return f"{Path(self.rec.session_dir).name}:{attempt_id}"

    def _record_mastery(self, att: Attempt) -> None:
        from .mastery import PROFILE_LOCK, LearnerProfile
        if att.result is None:
            return
        with PROFILE_LOCK:   # the UI's theory quizzes write the profile too
            profile = LearnerProfile.load()
            # "a1" restarts every session and record() ignores ids it has seen
            profile.record(replace(att.result, attempt_id=self.profile_attempt_id(att.attempt_id)))
            profile.save()

    def confirm_listened(self, attempt_id: str) -> None:
        att = self.attempt(attempt_id)
        if not att.listened:
            att.listened = True
            if att.listen_first:
                self._record_mastery(att)

    def attempt(self, attempt_id: str) -> Attempt:
        for a in self.attempts:
            if a.attempt_id == attempt_id:
                return a
        raise KeyError(attempt_id)

    def results(self, attempt_id: str) -> dict[str, Any]:
        """Attempt results for the UI. Withheld until listened for listen-back drills."""
        a = self.attempt(attempt_id)
        out: dict[str, Any] = {
            "attempt_id": a.attempt_id, "drill_id": a.drill_id,
            "duration_s": None if a.t_end is None else a.t_end - a.t_start,
            "listen_first": a.listen_first, "listened": a.listened,
            "has_recording": bool(a.recording_file), "error": a.error,
            "tracks": {g: {"track_id": m.track_id, "title": Path(m.path).stem,
                           "anchor": m.anchor_s is not None and m.anchor_verified}
                       for g, m in a.tracks.items()},
        }
        if a.listen_first and not a.listened:
            out["withheld"] = True
            return out
        out["withheld"] = False
        if a.result is not None:
            r = asdict(a.result)
            r["passed"] = a.result.passed
            out["result"] = r
        out["report"] = a.report.to_dict() if a.report else None
        out["coach"] = a.coach
        return out

    def coach(self, attempt_id: str, backend: Optional[str] = None) -> dict[str, Any]:
        """Blocking (Claude Code takes seconds): run from a worker thread."""
        from .coach import coach_attempt
        from .mastery import LearnerProfile

        a = self.attempt(attempt_id)
        if a.report is None:
            raise RuntimeError("attempt has no report")
        backend = backend or self.settings.coach_backend
        if "backend" in inspect.signature(coach_attempt).parameters:
            out = coach_attempt(a.report, LearnerProfile.load(), backend=backend,
                                model=self.settings.attempt_model,
                                effort=self.settings.effort or None)
        else:   # older coach package
            out = coach_attempt(a.report, LearnerProfile.load(), use_llm=backend == "claude_code")
        out["pending"] = False
        a.coach = out
        self._save_report(a)
        return out

    def _save_report(self, a: Attempt) -> None:
        with open(Path(self.rec.session_dir) / "reports.jsonl", "a") as f:
            f.write(json.dumps({"attempt_id": a.attempt_id,
                                "result": asdict(a.result) if a.result else None,
                                "report": a.report.to_dict() if a.report else None,
                                "coach": a.coach}, default=str) + "\n")

    # ----------------------------------------------------------- recordings + Mixxx

    def recording_dir(self) -> Optional[Path]:
        cfg = read_cfg(Path(self.settings.mixxx_profile).expanduser() / "mixxx.cfg")
        d = cfg.get("Recording", {}).get("Directory")
        return Path(d) if d else None

    def _find_recording(self, a: Attempt) -> Optional[str]:
        d = self.recording_dir()
        if d is None or not d.is_dir():
            return None
        cands = [p for p in d.iterdir() if p.suffix.lower() in (".wav", ".flac", ".mp3", ".ogg",
                                                                ".aiff", ".opus")
                 and p.stat().st_mtime >= a.wall_start - 1]
        return str(max(cands, key=lambda p: p.stat().st_mtime)) if cands else None

    def launch_mixxx(self, track_ids: list[int]) -> None:
        """Start Mixxx with these tracks on decks 1, 2 (only when Mixxx is closed). Detached,
        so stopping the teacher never kills Mixxx."""
        if mixxx_running():
            raise RuntimeError("Mixxx is already running: load the tracks from its library")
        by_id = {t.track_id: t for t in library.list_tracks()}
        files = [by_id[i].path for i in track_ids[:2]]
        exe = shutil.which("mixxx") or "mixxx"
        subprocess.Popen([exe, "--settings-path", str(Path(self.settings.mixxx_profile).expanduser()) + "/",
                          *files], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        self._running_cache = (float("-inf"), False)
