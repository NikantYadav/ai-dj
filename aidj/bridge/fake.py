"""FakeMixxx: a deterministic, thread-free BridgeAPI simulator for the conductor's tests."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from ..contracts import DeckState
from . import protocol
from .common import Emitter, Logger

EPS = 1e-9
RAMP_STEP = 0.02         # the JS updates ramps every 20 ms


@dataclass
class FakeTrack:
    duration_s: float = 240.0
    bpm: float = 120.0              # file BPM (constant grid)
    first_beat_s: float = 0.0


@dataclass
class _Deck:
    group: str
    track: Optional[FakeTrack] = None
    path: str = ""
    pos: float = 0.0                # seconds
    play: bool = False
    rate: float = 0.0               # -1..1; speed = 1 + rate * rate_range
    loop: Optional[tuple[float, float]] = None
    loop_beats: float = 0.0
    loop_on: bool = False


@dataclass
class _Ramp:
    group: str
    key: str
    start: float
    end: float
    t0: float
    duration: float
    next_t: float


class FakeMixxx(Emitter):
    """Simulated Mixxx. Time only moves in advance(seconds); commands apply immediately
    (loads and their acks are delayed). Results do not depend on how advance() is split.

    Take tempo from bpm / file_bpm, never from the sign of "rate": the direction is a
    Mixxx preference and is inverted on the target profile (hence rate_dir = -1).

    Modelled: 4 decks; position advancing at speed = 1 + rate_dir * rate * rate_range;
    beat_distance
    (0..1 since the last beat) from a constant grid; quantize (starting or seeking while
    another deck plays aligns beat phase); sync_enabled (BPM follows the leader, half/double
    allowed) and beatsync; JS-style 20 ms ramps; beat loops and hotcues; load_path with
    delay and failures; VU = 0.8 * volume * pregain while playing; track end stops the deck.
    As in Mixxx: loading into an occupied deck (even a playing one) stops it at once, keeps
    track_loaded at 1 and swaps the track after the delay, so there is no track_loaded event
    (eject first if you want one); eject on an EMPTY deck reloads the last ejected track.
    Other whitelisted controls (EQ, filter, echo, AutoDJ, library) are stored only.

    Constructor:
      library        {absolute path: FakeTrack}; see also add_track()
      default_track  used for unknown paths; None -> unknown paths ack "err"
      load_delay_s   time from load_path to track_loaded
      ack_delay_s    time from load_path to the "load" notification
      load_track     capability; False -> load_path behaves like unpatched Mixxx
      underruns      initial overload counter, or None for "not available"

    Test hooks: fail_next_loads(n, mode), inject_underrun(n), set_connected(flag),
    set_cue(deck, seconds), value(group, key), deck_path(deck), commands (log of calls),
    now (simulated seconds).
    """

    def __init__(self, library: Optional[dict[str, FakeTrack]] = None,
                 default_track: Optional[FakeTrack] = None, load_delay_s: float = 0.3,
                 ack_delay_s: float = 0.02, load_track: bool = True,
                 underruns: Optional[float] = 0.0, rate_range: float = 0.10,
                 logger: Optional[Logger] = None, load_fallback=None,
                 rate_dir: int = -1) -> None:
        super().__init__(logger)
        self.now = 0.0
        self.library = dict(library or {})
        self.default_track = default_track
        self.load_delay_s = load_delay_s
        self.ack_delay_s = ack_delay_s
        self.rate_range = rate_range
        self.rate_dir = rate_dir
        self._last_ejected: Optional[tuple[FakeTrack, str]] = None
        self.commands: list[tuple] = []
        self._load_track = load_track
        self._load_fallback = load_fallback
        self._underruns = underruns
        self._connected = True
        self._decks = {g: _Deck(g) for g in protocol.DECKS}
        self._values: dict[tuple[str, str], float] = {}
        for deck in protocol.DECKS:
            self._values[(deck, "volume")] = 1.0
            self._values[(deck, "pregain")] = 1.0
            self._values[(deck, "quantize")] = 1.0
            for n in (1, 2, 3):
                self._values[(f"[EqualizerRack1_{deck}_Effect1]", f"parameter{n}")] = 1.0
            self._values[(f"[QuickEffectRack1_{deck}]", "super1")] = 0.5
        self._values[("[Master]", "gain")] = 1.0
        self._values[("[App]", "num_decks")] = 4.0
        self._cues: dict[str, float] = {}
        self._hotcues: dict[tuple[str, int], float] = {}
        self._ramps: dict[tuple[str, str], _Ramp] = {}
        self._pending: list[tuple[float, int, str, tuple]] = []   # (time, seq, kind, args)
        self._seq = 0
        self._failures: list[str] = []

    # ------------------------------------------------------------- test hooks

    def add_track(self, path: str, duration_s: float = 240.0, bpm: float = 120.0,
                  first_beat_s: float = 0.0) -> None:
        self.library[path] = FakeTrack(duration_s, bpm, first_beat_s)

    def fail_next_loads(self, n: int = 1, mode: str = "err") -> None:
        """mode "err": ack err; "silent": ack ok but nothing loads;
        "wrong": ack ok but a different track (duration 100 s, 100 BPM) loads."""
        if mode not in ("err", "silent", "wrong"):
            raise ValueError(mode)
        self._failures += [mode] * n

    def inject_underrun(self, n: int = 1) -> None:
        if self._underruns is not None:
            self._underruns += n

    def set_connected(self, connected: bool) -> None:
        self._connected = connected

    def set_cue(self, deck: str, seconds: float) -> None:
        self._cues[deck] = seconds

    def deck_path(self, deck: str) -> str:
        return self._decks[deck].path

    def value(self, group: str, key: str) -> float:
        """Current value of a whitelisted control (or deck alias)."""
        _, group, key, _, _ = protocol.resolve(group, key)
        return self._get(group, key)

    # ------------------------------------------------------------- BridgeAPI

    def connected(self) -> bool:
        return self._connected

    def state(self) -> dict[str, DeckState]:
        return {g: self._deck_state(d) for g, d in self._decks.items()}

    def main_vu(self) -> float:
        xfader = self._get("[Master]", "crossfader")
        total = 0.0
        for i, deck in enumerate(self._decks.values()):
            left = i % 2 == 0                      # decks 1 and 3 sit on the left
            gain = 1 - max(0.0, xfader) if left else 1 + min(0.0, xfader)
            total += self._vu(deck) * gain
        return min(1.0, total * min(1.0, self._get("[Master]", "gain")))

    def underruns(self) -> Optional[float]:
        return self._underruns

    def capabilities(self) -> dict[str, bool]:
        return {"load_track": self._load_track, "sysex_in": False}

    def set(self, group: str, key: str, value: float) -> None:
        _, group, key, lo, hi = protocol.resolve(group, key)
        value = protocol.clamp(value, lo, hi)
        self.commands.append((self.now, "set", group, key, value))
        if not self._connected:
            return
        self._ramps.pop((group, key), None)
        self._changes(lambda: self._apply(group, key, value))

    def trigger(self, group: str, key: str) -> None:
        self.set(group, key, 1)
        self.set(group, key, 0)

    def ramp(self, group: str, key: str, to: float, ms: float) -> None:
        _, group, key, lo, hi = protocol.resolve(group, key)
        to = protocol.clamp(to, lo, hi)
        self.commands.append((self.now, "ramp", group, key, to, ms))
        if not self._connected:
            return
        self._ramps.pop((group, key), None)
        duration = protocol.clamp(ms, 0, protocol.MAX_RAMP_MS) / 1000.0
        ramp = _Ramp(group, key, self._get(group, key), to, self.now, duration,
                     self.now + min(RAMP_STEP, duration))
        if duration <= 0:
            self._changes(lambda: self._finish_ramp(ramp))
        else:
            self._ramps[(group, key)] = ramp

    def load_path(self, deck: str, path: str) -> None:
        if deck not in protocol.DECKS:
            raise ValueError(f"unknown deck {deck!r}")
        path = str(path)
        if not path.startswith("/"):
            raise ValueError(f"path must be absolute: {path!r}")
        protocol.path_command(deck, path)         # same length limits as the real bridge
        self.commands.append((self.now, "load_path", deck, path))
        self._log("bridge_load", {"deck": deck, "path": path})
        if not self._load_track:
            if self._load_fallback is None:
                raise NotImplementedError("no engine.loadTrack and no load_fallback")
            self._load_fallback(self, deck, path)
            return
        if not self._connected:
            return
        mode = self._failures.pop(0) if self._failures else ""
        track = self.library.get(path, self.default_track)
        status = "err" if mode == "err" or track is None else "ok"
        self._schedule(self.ack_delay_s, "ack", (deck, status, path))
        if status == "ok" and mode != "silent":
            if mode == "wrong":
                track = FakeTrack(100.0, 100.0)
            self._changes(lambda: setattr(self._decks[deck], "play", False))
            self._schedule(self.load_delay_s, "load", (deck, path, track))

    def seek_seconds(self, deck: str, seconds: float) -> None:
        track = self._decks[deck].track
        if track is None:
            raise ValueError(f"cannot seek {deck}: no track duration known")
        self.set(deck, "playposition", seconds / track.duration_s)

    def close(self) -> None:
        self._connected = False

    # ------------------------------------------------------------- clock

    def advance(self, dt: float) -> None:
        """Move simulated time forward by dt seconds, processing everything due."""
        if dt < 0:
            raise ValueError("dt must be >= 0")
        target = self.now + dt
        self._process_due()
        while self.now < target - EPS:
            step = min([target] + [t for t in self._event_times() if t > self.now + EPS])
            self._changes(lambda: self._move(step - self.now))
            self.now = step
            self._process_due()
        self.now = target

    def _event_times(self):
        for when, *_ in self._pending:
            yield when
        for ramp in self._ramps.values():
            yield ramp.next_t
        for deck in self._decks.values():
            if not (deck.play and deck.track):
                continue
            speed = self._speed(deck)
            if speed <= EPS:
                continue
            beat = 60.0 / deck.track.bpm
            n = math.floor((deck.pos - deck.track.first_beat_s) / beat + 1e-7) + 1
            yield self.now + (deck.track.first_beat_s + n * beat - deck.pos) / speed
            if deck.loop_on and deck.loop and deck.pos < deck.loop[1]:
                yield self.now + (deck.loop[1] - deck.pos) / speed
            yield self.now + (deck.track.duration_s - deck.pos) / speed

    def _move(self, dt: float) -> None:
        for deck in self._decks.values():
            if not (deck.play and deck.track):
                continue
            before = deck.pos
            deck.pos += self._speed(deck) * dt
            beat = 60.0 / deck.track.bpm
            index = lambda p: math.floor((p - deck.track.first_beat_s) / beat + 1e-6)
            crossed = index(deck.pos) > index(before)
            if deck.loop_on and deck.loop and before < deck.loop[1] <= deck.pos + 1e-7:
                deck.pos = deck.loop[0] + max(0.0, deck.pos - deck.loop[1])
            if deck.pos >= deck.track.duration_s - 1e-7:
                deck.pos = deck.track.duration_s
                deck.play = False
            if crossed:
                for value in (1.0, 0.0):
                    self._emit("event", {"group": deck.group, "key": "beat_active",
                                         "value": value})

    def _process_due(self) -> None:
        while self._pending and self._pending[0][0] <= self.now + EPS:
            _, _, kind, args = self._pending.pop(0)
            if kind == "ack":
                deck, status, path = args
                detail = f"{deck}|{status}|{protocol.encode_path(path)}"
                self._emit("ack", {"command": "load_path", "detail": detail})
                data = {"deck": deck, "status": status, "path": path}
                self._log("bridge_load_ack", data)
                self._emit("load", data)
            else:
                self._changes(lambda: self._finish_load(*args))
        for key, ramp in list(self._ramps.items()):
            if ramp.next_t > self.now + EPS:
                continue
            frac = (self.now - ramp.t0) / ramp.duration
            if frac >= 1 - 1e-9:
                del self._ramps[key]
                self._changes(lambda: self._finish_ramp(ramp))
            else:
                self._changes(lambda: self._apply(
                    ramp.group, ramp.key, ramp.start + (ramp.end - ramp.start) * frac))
                ramp.next_t = min(ramp.next_t + RAMP_STEP, ramp.t0 + ramp.duration)

    def _schedule(self, delay: float, kind: str, args: tuple) -> None:
        self._seq += 1
        self._pending.append((self.now + delay, self._seq, kind, args))
        self._pending.sort(key=lambda p: p[:2])

    def _finish_load(self, deck: str, path: str, track: FakeTrack) -> None:
        d = self._decks[deck]
        d.track, d.path, d.pos, d.play = track, path, 0.0, False
        d.loop, d.loop_on = None, False
        for key in [k for k in self._hotcues if k[0] == deck]:
            del self._hotcues[key]
        self._cues.pop(deck, None)
        if self._values.get((deck, "sync_enabled")):
            self._match_tempo(d)

    def _finish_ramp(self, ramp: _Ramp) -> None:
        self._apply(ramp.group, ramp.key, ramp.end)
        self._emit("ack", {"command": "ramp_done",
                           "detail": f"{ramp.group}|{ramp.key}|{ramp.end:g}"})

    # ------------------------------------------------------------- model

    def _speed(self, deck: _Deck) -> float:
        return 1.0 + self.rate_dir * deck.rate * self.rate_range

    def _bpm(self, deck: _Deck) -> float:
        return deck.track.bpm * self._speed(deck) if deck.track else 0.0

    def _beat_distance(self, deck: _Deck) -> float:
        if not deck.track:
            return 0.0
        beats = (deck.pos - deck.track.first_beat_s) * deck.track.bpm / 60.0
        frac = beats - math.floor(beats)
        return 0.0 if frac > 1 - 1e-6 else frac

    def _vu(self, deck: _Deck) -> float:
        if not (deck.play and deck.track):
            return 0.0
        return min(1.0, 0.8 * self._get(deck.group, "volume")
                   * self._get(deck.group, "pregain"))

    def _leader(self, deck: _Deck) -> Optional[_Deck]:
        """Another playing deck: unsynced ones first (they set the tempo)."""
        others = [d for d in self._decks.values() if d is not deck and d.play and d.track]
        others.sort(key=lambda d: bool(self._values.get((d.group, "sync_enabled"))))
        return others[0] if others else None

    def _match_tempo(self, deck: _Deck, leader: Optional[_Deck] = None) -> None:
        leader = leader or self._leader(deck)
        if not (leader and deck.track):
            return
        bpm = self._bpm(leader)
        target = min((bpm / 2, bpm, bpm * 2),
                     key=lambda t: abs(math.log(t / deck.track.bpm)))
        rate = self.rate_dir * (target / deck.track.bpm - 1.0) / self.rate_range
        deck.rate = max(-1.0, min(1.0, rate))

    def _align_phase(self, deck: _Deck) -> None:
        leader = self._leader(deck)
        if not (leader and deck.track):
            return
        delta = self._beat_distance(leader) - self._beat_distance(deck)
        delta -= round(delta)                      # nearest: within half a beat
        beat = 60.0 / deck.track.bpm
        pos = deck.pos + delta * beat
        deck.pos = pos if pos >= -EPS else pos + beat

    def _seek(self, deck: _Deck, seconds: float) -> None:
        if not deck.track:
            return
        deck.pos = max(0.0, min(deck.track.duration_s, seconds))
        if deck.play and self._values.get((deck.group, "quantize")):
            self._align_phase(deck)

    def _set_play(self, deck: _Deck, on: bool) -> None:
        if on and not deck.play and deck.track and deck.pos < deck.track.duration_s:
            if self._values.get((deck.group, "sync_enabled")):
                self._match_tempo(deck)
            if self._values.get((deck.group, "quantize")):
                self._align_phase(deck)
            deck.play = True
        elif not on:
            deck.play = False

    def _loop(self, deck: _Deck, beats: float, toggle: bool) -> None:
        if not deck.track:
            return
        if toggle and deck.loop_on and deck.loop_beats == beats:
            deck.loop_on = False
            return
        beat = 60.0 / deck.track.bpm
        start = deck.pos
        if self._values.get((deck.group, "quantize")):
            first = deck.track.first_beat_s
            start = first + math.floor((deck.pos - first) / beat + 1e-6) * beat
        deck.loop, deck.loop_beats, deck.loop_on = (start, start + beats * beat), beats, True

    def _apply(self, group: str, key: str, value: float) -> None:
        deck = self._decks.get(group)
        previous = self._values.get((group, key), 0.0)
        self._values[(group, key)] = value
        if deck is None:              # non-deck controls are only stored
            return
        pressed = value > 0.5 and previous <= 0.5
        if key == "play":
            self._set_play(deck, value > 0.5)
        elif key == "playposition":
            if deck.track:
                self._seek(deck, value * deck.track.duration_s)
        elif key == "rate":
            deck.rate = value
            if self._values.get((group, "sync_enabled")) and deck.track:
                for other in self._decks.values():     # sync lock moves every synced deck
                    if other is not deck and self._values.get((other.group, "sync_enabled")):
                        self._match_tempo(other, deck)
        elif key == "sync_enabled":
            if value > 0.5:
                self._match_tempo(deck)
        elif key == "volume" or key == "pregain" or key == "quantize" or key == "keylock":
            return
        elif key == "eject" and pressed and deck.track is None:
            if self._last_ejected:
                self._finish_load(group, self._last_ejected[1], self._last_ejected[0])
        elif not pressed or deck.track is None:
            if key == "LoadSelectedTrack" and pressed:
                self._emit("event", {"group": group, "key": key, "value": 1.0})
            return
        elif key == "beatsync":
            self._match_tempo(deck)
            self._align_phase(deck)
        elif key == "eject":
            if not deck.play:
                self._last_ejected = (deck.track, deck.path)
                deck.track, deck.path, deck.pos = None, "", 0.0
                deck.loop, deck.loop_on = None, False
        elif key in ("cue_gotoandstop", "cue_gotoandplay"):
            deck.play = False
            deck.pos = self._cues.get(group, deck.track.first_beat_s)
            if key == "cue_gotoandplay":
                self._set_play(deck, True)
        elif key == "reloop_toggle":
            if deck.loop:
                deck.loop_on = not deck.loop_on
                if deck.loop_on and deck.pos >= deck.loop[1]:
                    deck.pos = deck.loop[0]
        elif key.startswith("beatloop_"):
            _, beats, action = key.split("_")
            self._loop(deck, float(beats), action == "toggle")
        elif key.startswith("hotcue_"):
            _, number, action = key.split("_")
            slot = (group, int(number))
            if slot in self._hotcues:
                self._seek(deck, self._hotcues[slot])
            elif action == "activate":
                self._hotcues[slot] = deck.pos

    def _get(self, group: str, key: str) -> float:
        deck = self._decks.get(group)
        if deck is not None:
            if key == "play":
                return float(deck.play)
            if key == "rate":
                return deck.rate
            if key == "playposition":
                return deck.pos / deck.track.duration_s if deck.track else 0.0
        return self._values.get((group, key), 0.0)

    def _deck_state(self, deck: _Deck) -> DeckState:
        t = deck.track
        return DeckState(
            group=deck.group, track_loaded=t is not None,
            duration=t.duration_s if t else 0.0,
            playposition=deck.pos / t.duration_s if t else 0.0, play=deck.play,
            bpm=self._bpm(deck), file_bpm=t.bpm if t else 0.0,
            beat_distance=self._beat_distance(deck),
            volume=self._get(deck.group, "volume"), vu=self._vu(deck),
            sync_enabled=self._get(deck.group, "sync_enabled") > 0.5,
            loop_enabled=deck.loop_on, t=self.now)

    def _observed(self) -> dict[tuple[str, str], float]:
        """The values of every control that produces change events."""
        out = {}
        for d in self._decks.values():
            out[(d.group, "track_loaded")] = float(d.track is not None)
            out[(d.group, "duration")] = d.track.duration_s if d.track else 0.0
            out[(d.group, "file_bpm")] = d.track.bpm if d.track else 0.0
            out[(d.group, "play")] = float(d.play)
            out[(d.group, "loop_enabled")] = float(d.loop_on)
        for group, key in protocol.GLOBAL_EVENTS:
            out[(group, key)] = self._values.get((group, key), 0.0)
        return out

    def _changes(self, action) -> None:
        """Run action, propagate sync, then emit an event for every observed change."""
        before = self._observed()
        action()
        for deck in self._decks.values():
            if deck.play and self._values.get((deck.group, "sync_enabled")):
                leader = self._leader(deck)
                # only follow an unsynced leader, so that two synced decks do not chase
                if leader and not self._values.get((leader.group, "sync_enabled")):
                    self._match_tempo(deck)
        for (group, key), value in self._observed().items():
            if before[(group, key)] != value:
                self._emit("event", {"group": group, "key": key, "value": value})
