"""Virtual-MIDI link to the DJ-Teacher-Telemetry mapping.

Create the bridge BEFORE Mixxx starts: Mixxx has no MIDI hot-plug.
"""
from __future__ import annotations

import threading
from typing import Any, Optional

from . import protocol
from .session import SessionRecorder

Record = tuple[str, dict[str, Any]]  # (event kind, event data)
State = dict[str, dict[str, float]]

# A silence longer than this means Mixxx (re)started, so the state must be re-dumped.
HELLO_GAP_S = 5.0


def frame_to_records(frame: dict) -> list[Record]:
    """Pure conversion of a parsed telemetry frame into event records."""
    typ = frame["type"]
    if typ == "S":
        return [("snap", {"group": g, "v": {k: v for k, v in vals.items() if v is not None}})
                for g, vals in frame["groups"].items()]
    if typ == "E":
        if frame["value"] is None:
            return []
        return [("ctl", {"group": frame["group"], "key": frame["key"], "value": frame["value"]})]
    if typ == "H":
        return [("hello", {"version": frame["version"]})]
    if typ == "A":
        return [("ack", {"command": frame["command"], "detail": frame["detail"]})]
    return []


class TelemetryBridge:
    def __init__(self, recorder: SessionRecorder, open_ports: bool = True) -> None:
        self.recorder = recorder
        self.clock = recorder.clock
        self.connections = 0      # incremented on first hello and on hello after a gap
        self.bad_frames = 0
        self.snap_frames = 0
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._latest: State = {}
        self._last_hello: Optional[float] = None
        self._in: Any = None
        self._out: Any = None
        if open_ports:
            self._open()

    def _open(self) -> None:
        import rtmidi

        name = protocol.PORT_NAME
        self._in = rtmidi.MidiIn(name=name)
        self._in.ignore_types(sysex=False, timing=True, active_sense=True)
        self._in.set_callback(self._on_midi)
        self._in.open_virtual_port(name)
        self._out = rtmidi.MidiOut(name=name)
        self._out.open_virtual_port(name)

    # ------------------------------------------------------------- receive

    def _on_midi(self, message: tuple[list[int], float], _user: object = None) -> None:
        t = self.clock.now()
        self.feed(message[0], t)

    def feed(self, msg: list[int], t: Optional[float] = None) -> None:
        """Handle one incoming MIDI message (public so tests need no ports)."""
        if t is None:
            t = self.clock.now()
        payload = protocol.decode_sysex(msg)
        frame = protocol.parse_frame(payload) if payload is not None else None
        if frame is None:
            if msg and msg[0] == 0xF0:
                self.bad_frames += 1
            return
        records = frame_to_records(frame)
        with self._lock:
            if frame["type"] == "H":
                if self._last_hello is None or t - self._last_hello > HELLO_GAP_S:
                    self.connections += 1
                self._last_hello = t
            elif frame["type"] == "S":
                self.snap_frames += 1
            for kind, data in records:
                if kind == "snap":
                    self._latest.setdefault(data["group"], {}).update(data["v"])
                elif kind == "ctl":
                    self._latest.setdefault(data["group"], {})[data["key"]] = data["value"]
        for kind, data in records:
            self.recorder.record("mixxx", kind, data, t=t, mt=frame["mt"])

    # ------------------------------------------------------------- state

    @property
    def latest(self) -> State:
        """Copy of the most recent {group: {key: value}} seen."""
        with self._lock:
            return {g: dict(v) for g, v in self._latest.items()}

    def last_hello_age(self) -> Optional[float]:
        with self._lock:
            return None if self._last_hello is None else self.clock.now() - self._last_hello

    # ------------------------------------------------------------- commands

    def _send(self, command: str, args: dict[str, Any], messages: list[list[int]]) -> None:
        if self._out is None:
            raise RuntimeError("bridge has no open MIDI port")
        with self._send_lock:  # the three CCs of a set must not interleave
            self.recorder.record("teacher", "cmd", {"command": command, "args": args})
            for m in messages:
                self._out.send_message(m)

    def toggle_recording(self) -> None:
        self._send("toggle_recording", {},
                   [[protocol.CMD_STATUS, protocol.CC_TOGGLE_RECORDING, 0x7F]])

    def dump_state(self) -> None:
        self._send("dump_state", {}, [[protocol.CMD_STATUS, protocol.CC_DUMP_STATE, 0x7F]])

    def set(self, group: str, key: str, value: float) -> None:
        self._send("set", {"group": group, "key": key, "value": value},
                   protocol.set_command(group, key, value))

    def close(self) -> None:
        for port in (self._in, self._out):
            if port is not None:
                port.close_port()
                port.delete()
        self._in = self._out = None
