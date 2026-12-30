"""MixxxBridge: the real BridgeAPI, over the virtual MIDI port "AIDJ".

Create it BEFORE Mixxx starts (no MIDI hot-plug). Restarting it while Mixxx runs is fine.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import replace
from typing import Any, Callable, Optional

from ..contracts import DeckState
from . import protocol
from .common import Emitter, Logger, log

HELLO_GAP_S = 5.0        # a longer silence between hellos means Mixxx (re)started
STALE_S = 3.0            # no frame for this long -> not connected
PATH_CHUNK = 16          # path CCs are paced so ALSA/PortMidi queues do not overflow
PATH_PAUSE_S = 0.005

_BOOL_KEYS = ("track_loaded", "play", "sync_enabled", "loop_enabled")
_STATE_KEYS = ("track_loaded", "duration", "playposition", "play", "bpm", "file_bpm",
               "beat_distance", "volume", "sync_enabled", "loop_enabled")

LoadFallback = Callable[["MixxxBridge", str, str], None]


def _fresh_decks() -> dict[str, DeckState]:
    return {d: DeckState(group=d) for d in protocol.DECKS}


class _Sender:
    """One thread that writes MIDI: command groups first, then one path chunk at a time."""

    def __init__(self, write: Callable[[list[int]], Any]) -> None:
        self._write = write
        self._urgent: deque[list[list[int]]] = deque()
        self._bulk: deque[list[list[int]]] = deque()
        self._cond = threading.Condition()
        self._busy = False
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="aidj-midi-out", daemon=True)
        self._thread.start()

    def put(self, messages: list[list[int]]) -> None:
        with self._cond:
            self._urgent.append(messages)
            self._cond.notify_all()

    def put_bulk(self, messages: list[list[int]]) -> None:
        with self._cond:
            for i in range(0, len(messages), PATH_CHUNK):
                self._bulk.append(messages[i:i + PATH_CHUNK])
            self._cond.notify_all()

    def _run(self) -> None:
        while True:
            with self._cond:
                self._busy = False
                self._cond.notify_all()
                while not (self._urgent or self._bulk or self._stop):
                    self._cond.wait()
                if self._stop and not (self._urgent or self._bulk):
                    return
                batch = [m for group in self._urgent for m in group]
                self._urgent.clear()
                chunk = self._bulk.popleft() if self._bulk else []
                self._busy = True
            try:
                for message in batch + chunk:
                    self._write(message)
            except Exception:
                log.exception("MIDI send failed")
            if chunk:
                time.sleep(PATH_PAUSE_S)

    def flush(self, timeout: float = 2.0) -> bool:
        with self._cond:
            return self._cond.wait_for(
                lambda: not (self._urgent or self._bulk or self._busy), timeout)

    def close(self) -> None:
        with self._cond:
            self._stop = True
            self._cond.notify_all()
        self._thread.join(timeout=2.0)


class MixxxBridge(Emitter):
    """BridgeAPI over virtual MIDI. Thread-safe; no call blocks on Mixxx.

    Extras beyond the contract: add_listener (see common.Emitter), dump_state(),
    control(group, key) (last value seen in a change event), last_frame_age(), flush().

    send: replaces the MIDI output (tests). open_ports=False needs it to send anything.
    load_fallback(bridge, deck, path): used by load_path when the running Mixxx has no
    engine.loadTrack. Without one, load_path raises NotImplementedError there.
    """

    def __init__(self, open_ports: bool = True,
                 send: Optional[Callable[[list[int]], Any]] = None,
                 clock: Callable[[], float] = time.monotonic,
                 logger: Optional[Logger] = None,
                 load_fallback: Optional[LoadFallback] = None) -> None:
        super().__init__(logger)
        self._clock = clock
        self._load_fallback = load_fallback
        self._lock = threading.RLock()
        self._decks = _fresh_decks()
        self._values: dict[tuple[str, str], float] = {}
        self._main_vu = 0.0
        self._overloads: Optional[float] = None
        self._part1: Optional[tuple[float, dict]] = None
        self._caps = {"load_track": False, "sysex_in": False}
        self._boot: Optional[str] = None
        self._last_hello: Optional[float] = None
        self._last_frame: Optional[float] = None
        self.connections = 0
        self.bad_frames = 0
        self._in: Any = None
        self._out: Any = None
        self._sender: Optional[_Sender] = None
        if open_ports and send is None:
            send = self._open()
        if send is not None:
            self._sender = _Sender(send)
        if self._in is not None:      # only now can a hello queue the state dump
            self._in.set_callback(lambda message, _data=None: self.feed(message[0]))

    def _open(self) -> Callable[[list[int]], Any]:
        import rtmidi

        name = protocol.PORT_NAME
        self._in = rtmidi.MidiIn(name=name)
        self._in.ignore_types(sysex=False, timing=True, active_sense=True)
        self._in.open_virtual_port(name)
        self._out = rtmidi.MidiOut(name=name)
        self._out.open_virtual_port(name)
        return self._out.send_message

    # ------------------------------------------------------------- receive

    def feed(self, msg: list[int], t: Optional[float] = None) -> None:
        """Handle one incoming MIDI message (public so tests need no ports)."""
        t = self._clock() if t is None else t
        payload = protocol.decode_sysex(msg)
        frame = protocol.parse_frame(payload) if payload is not None else None
        if frame is None:
            if msg and msg[0] == 0xF0:
                self.bad_frames += 1
            return
        kind = frame["type"]
        if kind == "H":
            self._on_hello(frame, t)
            return
        with self._lock:
            self._last_frame = t
            if kind == "S":
                self._on_snapshot(frame, t)
                return
            if kind == "E":
                if frame["value"] is None:
                    return
                self._on_event(frame["group"], frame["key"], frame["value"])
        if kind == "E":
            self._emit("event", {k: frame[k] for k in ("group", "key", "value")})
        else:
            self._on_ack(frame["command"], frame["detail"])

    def _on_hello(self, frame: dict, t: float) -> None:
        with self._lock:
            new = (self._last_hello is None or t - self._last_hello > HELLO_GAP_S
                   or frame["boot"] != self._boot)
            self._last_hello = self._last_frame = t
            self._boot = frame["boot"]
            if new:
                self.connections += 1
                self._decks = _fresh_decks()
                self._values.clear()
                self._main_vu, self._overloads, self._part1 = 0.0, None, None
                self._caps["sysex_in"] = False
            self._caps["load_track"] = frame["caps"].get("load_track", False)
            info = {"boot": self._boot, "connections": self.connections}
        if new:
            if self._sender is not None:
                self._sender.put([protocol.SYSEX_PROBE])
                self.dump_state()
            self._log("bridge_connect", {**info, "version": frame["version"],
                                         "capabilities": self.capabilities()})
            self._emit("connect", info)

    def _on_snapshot(self, frame: dict, t: float) -> None:
        """Publish both parts of one sample together (deck phases from one instant)."""
        if frame["part"] == 1:
            self._part1 = (frame["mt"], frame["decks"])
            return
        if self._part1 is None or self._part1[0] != frame["mt"]:
            return
        decks = {**self._part1[1], **frame["decks"]}
        self._part1 = None
        for group, values in decks.items():
            state = self._decks[group]
            for key in _STATE_KEYS + ("vu_meter",):
                value = values.get(key)
                if value is None:
                    continue
                attr = "vu" if key == "vu_meter" else key
                setattr(state, attr, value > 0.5 if key in _BOOL_KEYS else value)
            state.t = t
            for key, value in values.items():
                if value is not None:
                    self._values[(group, key)] = value
        main = frame.get("main") or {}
        if main.get("vu") is not None:
            self._main_vu = main["vu"]
        if main.get("gain") is not None:
            self._values[("[Master]", "gain")] = main["gain"]
        if frame.get("overloads") is not None:
            self._overloads = frame["overloads"]

    def _on_event(self, group: str, key: str, value: float) -> None:
        self._values[(group, key)] = value
        state = self._decks.get(group)
        if state is not None and key in _STATE_KEYS:
            setattr(state, key, value > 0.5 if key in _BOOL_KEYS else value)

    def _on_ack(self, command: str, detail: str) -> None:
        self._emit("ack", {"command": command, "detail": detail})
        if command == "sysex_probe":
            with self._lock:
                self._caps["sysex_in"] = True
        elif command == "set_error":
            self._log("error", {"where": "mapping", "detail": detail})
        elif command == "load_path":
            parsed = protocol.parse_load_ack(detail)
            if parsed is not None:
                data = dict(zip(("deck", "status", "path"), parsed))
                self._log("bridge_load_ack", data)
                self._emit("load", data)

    # ------------------------------------------------------------- state

    def connected(self) -> bool:
        with self._lock:
            return (self._last_hello is not None
                    and self._clock() - self._last_frame <= STALE_S)

    def last_frame_age(self) -> Optional[float]:
        with self._lock:
            return None if self._last_frame is None else self._clock() - self._last_frame

    def state(self) -> dict[str, DeckState]:
        with self._lock:
            return {g: replace(s) for g, s in self._decks.items()}

    def main_vu(self) -> float:
        with self._lock:
            return self._main_vu

    def underruns(self) -> Optional[float]:
        with self._lock:
            return self._overloads

    def control(self, group: str, key: str) -> Optional[float]:
        with self._lock:
            return self._values.get((group, key))

    def capabilities(self) -> dict[str, bool]:
        with self._lock:
            return dict(self._caps)

    # ------------------------------------------------------------- commands

    def _require_sender(self) -> _Sender:
        if self._sender is None:
            raise RuntimeError("bridge has no open MIDI port")
        return self._sender

    def set(self, group: str, key: str, value: float) -> None:
        self._require_sender().put(protocol.set_command(group, key, value))

    def trigger(self, group: str, key: str) -> None:
        self._require_sender().put(protocol.set_command(group, key, 1)
                                   + protocol.set_command(group, key, 0))

    def ramp(self, group: str, key: str, to: float, ms: float) -> None:
        self._require_sender().put(protocol.ramp_command(group, key, to, ms))

    def dump_state(self) -> None:
        self._require_sender().put(protocol.dump_state_command())

    def load_path(self, deck: str, path: str) -> None:
        """Ask Mixxx to load an absolute file path. The outcome arrives as a "load"
        notification; "ok" only means queued, so also wait for track_loaded/duration.
        Never load the same deck twice within 0.5 s (Mixxx then clones a playing deck)."""
        if deck not in protocol.DECKS:
            raise ValueError(f"unknown deck {deck!r}")
        path = str(path)
        if not path.startswith("/"):
            raise ValueError(f"path must be absolute: {path!r}")
        with self._lock:
            unpatched = self._last_hello is not None and not self._caps["load_track"]
        self._log("bridge_load", {"deck": deck, "path": path})
        if unpatched:
            if self._load_fallback is None:
                raise NotImplementedError(
                    "this Mixxx has no engine.loadTrack and the library-navigation "
                    "fallback is not implemented yet (pass load_fallback=)")
            self._load_fallback(self, deck, path)
            return
        self._require_sender().put_bulk(protocol.path_command(deck, path))

    def seek_seconds(self, deck: str, seconds: float) -> None:
        with self._lock:
            duration = self._decks[deck].duration
        if duration <= 0:
            raise ValueError(f"cannot seek {deck}: no track duration known")
        self.set(deck, "playposition", seconds / duration)

    def flush(self, timeout: float = 2.0) -> bool:
        """Wait until every queued message has been written (not until Mixxx acted)."""
        return self._sender is None or self._sender.flush(timeout)

    def close(self) -> None:
        if self._in is not None:
            self._in.cancel_callback()
        if self._sender is not None:
            self._sender.close()
            self._sender = None
        for port in (self._in, self._out):
            if port is not None:
                port.close_port()
                port.delete()
        self._in = self._out = None
