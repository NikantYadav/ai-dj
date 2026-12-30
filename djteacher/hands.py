"""Stream A: raw MIDI from the Inpulse 200 MK3, read alongside Mixxx.

WARNING: every code below comes from the header of the community MK3 mapping
(dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3), as quoted in the report.
They are UNVERIFIED on this hardware: check each control with `aseqdump` first.

Names: "deck1.play", "deck2.pitch", "deck1.pad.hotcue.1", "deck1.pad.loop.2.shift",
"crossfader", "browser.0x04". `value` is the velocity / CC value (0 = release for
buttons); "deckN.pitch" is the combined 14-bit value 0..16383; jog values are the raw
relative CC byte (1 = one step forward, 127 = one step back).
"""
from __future__ import annotations

from typing import Any, Optional

from .session import SessionRecorder

PORT_SUBSTRING = "DJControl Inpulse 200"

_DECK_NOTES = {  # note number on 0x91 (deck 1) / 0x92 (deck 2)
    0x03: "loop", 0x05: "sync", 0x06: "cue", 0x07: "play", 0x08: "jog_touch",
    0x09: "stems_a", 0x0A: "stems_b", 0x0C: "pfl",
}
_DECK_CCS = {  # controller number on 0xB1 (deck 1) / 0xB2 (deck 2)
    0x00: "volume", 0x01: "filter", 0x02: "low", 0x04: "mid", 0x05: "high",  # 0x05: high/gain
    0x09: "jog_bend", 0x0A: "jog_scratch",
}
_PAD_MODES = {0x00: "hotcue", 0x10: "fx", 0x20: "loop", 0x30: "sampler"}
_PAD_SHIFT = 0x08
_PITCH_MSB, _PITCH_LSB = 0x08, 0x28

# (status, data1) -> (name, deck)
MK3_CODES: dict[tuple[int, int], tuple[str, Optional[int]]] = {
    (0xB0, 0x00): ("crossfader", None),
    **{(0x90, n): (f"browser.0x{n:02x}", None) for n in (0x03, 0x04, 0x05)},
}
for _deck in (1, 2):
    for _n, _name in _DECK_NOTES.items():
        MK3_CODES[(0x90 + _deck, _n)] = (f"deck{_deck}.{_name}", _deck)
    for _n, _name in _DECK_CCS.items():
        MK3_CODES[(0xB0 + _deck, _n)] = (f"deck{_deck}.{_name}", _deck)
    for _n in (_PITCH_MSB, _PITCH_LSB):
        MK3_CODES[(0xB0 + _deck, _n)] = (f"deck{_deck}.pitch", _deck)
    for _base, _mode in _PAD_MODES.items():
        for _pad in range(4):
            MK3_CODES[(0x95 + _deck, _base + _pad)] = (f"deck{_deck}.pad.{_mode}.{_pad + 1}", _deck)
            MK3_CODES[(0x95 + _deck, _base + _PAD_SHIFT + _pad)] = (
                f"deck{_deck}.pad.{_mode}.{_pad + 1}.shift", _deck)


class Decoder:
    """Stateful only for the 14-bit pitch fader (MSB then LSB)."""

    def __init__(self) -> None:
        self._pitch: dict[int, list[int]] = {}  # deck -> [msb, lsb]

    def decode(self, msg: list[int] | bytes) -> dict[str, Any]:
        none: dict[str, Any] = {"name": None, "deck": None, "value": None}
        if len(msg) != 3:
            return none
        status, data1, value = msg
        if status & 0xF0 == 0x80:  # note-off is a release of the note-on code
            status, value = 0x90 | (status & 0x0F), 0
        entry = MK3_CODES.get((status, data1))
        if entry is None:
            return none
        name, deck = entry
        if deck is not None and name.endswith(".pitch"):
            state = self._pitch.setdefault(deck, [0, 0])
            state[0 if data1 == _PITCH_MSB else 1] = value
            value = (state[0] << 7) | state[1]
        return {"name": name, "deck": deck, "value": value}


_default_decoder = Decoder()


def decode(msg: list[int] | bytes) -> dict[str, Any]:
    return _default_decoder.decode(msg)


def find_port(ports: list[str], substring: str = PORT_SUBSTRING) -> Optional[int]:
    return next((i for i, p in enumerate(ports) if substring in p), None)


class HandsReader:
    """Records every controller message as Event(src="hands", kind="midi")."""

    def __init__(self, recorder: SessionRecorder, substring: str = PORT_SUBSTRING) -> None:
        self.recorder = recorder
        self.decoder = Decoder()
        self.substring = substring
        self.port_name: Optional[str] = None
        self._in: Any = None

    def open(self) -> bool:
        """Open the controller port. False if the controller is not connected."""
        import rtmidi

        midi_in = rtmidi.MidiIn(name="DJTeacherHands")
        ports = midi_in.get_ports()
        index = find_port(ports, self.substring)
        if index is None:
            midi_in.delete()
            return False
        self.port_name = ports[index]
        midi_in.set_callback(self._on_midi)
        midi_in.open_port(index)
        self._in = midi_in
        return True

    def _on_midi(self, message: tuple[list[int], float], _user: object = None) -> None:
        t = self.recorder.clock.now()
        self.feed(message[0], t)

    def feed(self, msg: list[int], t: Optional[float] = None) -> None:
        decoded = self.decoder.decode(msg)
        self.recorder.record("hands", "midi", {"bytes": list(msg), **decoded}, t=t)

    def close(self) -> None:
        if self._in is not None:
            self._in.close_port()
            self._in.delete()
            self._in = None
