"""Wire protocol between the teacher (Python) and the DJ-Teacher-Telemetry Mixxx mapping (JS).

Verified on this machine (Mixxx 2.5.6, 2026-12-28):
  * python-rtmidi virtual ports named "DJTeacher" (one MidiIn + one MidiOut, identical
    names, created BEFORE Mixxx starts) are paired by Mixxx into one controller.
  * Script -> Python: midi.sendSysexMsg() frames arrive in Python (rtmidi needs
    ignore_types(sysex=False)).
  * Python -> script: SysEx is logged by Mixxx as incoming but the script's
    incomingData() is NOT called on 2.5.6. CC messages bound with <script-binding/> in
    the XML DO reach the script. So commands use CC on MIDI channel 16 (status 0xBF).

Telemetry (script -> Python): SysEx F0 7D <7-bit ASCII payload> F7
  H|<mt>|<version>                       hello, at init and every 2000 ms
  S|<mt>|<g>:<v,v,...>|<g>:<v,v,...>     snapshot every 50 ms; ALL snapshot groups in one
                                         frame so deck phases are sampled at one instant.
                                         Values follow SNAP_KEYS[g] order; "" = unavailable.
  E|<mt>|<group>|<key>|<value>           change event (engine.makeConnection), EVENT_KEYS
  A|<mt>|<command>|<detail>              acknowledgement of a command
<mt> = Date.now() in the script (ms). Numbers are written with up to 6 decimals.

Commands (Python -> script): CC on status 0xBF (channel 16)
  CC 0x01 val 0x7F   toggle recording        -> [Recording],toggle_recording
  CC 0x02 val 0x7F   dump state              -> re-send an E frame for every EVENT_KEYS control
  CC 0x60 val i      select SET_TARGETS[i]
  CC 0x61 val msb    value high 7 bits
  CC 0x62 val lsb    value low 7 bits; APPLY: v14 = msb<<7|lsb,
                     value = lo + (hi - lo) * v14 / 16383, engine.setValue(group, key, value)
"""
from __future__ import annotations

from typing import Optional

PORT_NAME = "DJTeacher"          # virtual port name (in and out identical). Must not start
                                 # with "MIDI Through Port" (hidden by Mixxx 2.5).
MAPPING_CONTROLLER_KEY = "DJTeacher"   # key in mixxx.cfg [Controller]/[ControllerPreset]
SYSEX_MANUFACTURER = 0x7D        # non-commercial / educational id
CMD_STATUS = 0xBF
CC_TOGGLE_RECORDING = 0x01
CC_DUMP_STATE = 0x02
CC_SET_TARGET = 0x60
CC_SET_MSB = 0x61
CC_SET_LSB = 0x62

DECKS = ["[Channel1]", "[Channel2]"]

# Snapshot keys. Synthetic names map to controls in other groups (see SYNTHETIC).
DECK_SNAP_KEYS = [
    "beat_distance", "bpm", "rate", "playposition", "play", "volume", "pregain",
    "vu_meter", "peak_indicator", "eq_low", "eq_mid", "eq_high", "filter",
]
MAIN_SNAP_KEYS = ["crossfader", "vu_meter", "peak_indicator"]
SNAP_KEYS: dict[str, list[str]] = {
    "[Channel1]": DECK_SNAP_KEYS,
    "[Channel2]": DECK_SNAP_KEYS,
    "[Main]": MAIN_SNAP_KEYS,
}

# synthetic key -> (group template, real key); "{g}" is the deck group, e.g. [Channel1]
SYNTHETIC = {
    "eq_low": ("[EqualizerRack1_{g}_Effect1]", "parameter1"),
    "eq_mid": ("[EqualizerRack1_{g}_Effect1]", "parameter2"),
    "eq_high": ("[EqualizerRack1_{g}_Effect1]", "parameter3"),
    "filter": ("[QuickEffectRack1_{g}]", "super1"),
    "crossfader": ("[Master]", "crossfader"),
}

# Discrete controls streamed as E frames on change (and on CC_DUMP_STATE).
DECK_EVENT_KEYS = [
    "play", "cue_default", "sync_enabled", "quantize", "keylock", "pfl", "track_loaded",
    "duration", "file_bpm", "track_samplerate", "rateRange", "visual_key", "beat_active",
    "loop_enabled", "loop_start_position", "loop_end_position", "beatloop_size",
    "hotcue_1_position", "hotcue_2_position", "hotcue_3_position", "hotcue_4_position",
    "hotcue_5_position", "hotcue_6_position", "hotcue_7_position", "hotcue_8_position",
    "beats_translate_curpos", "beats_translate_match_alignment", "LoadSelectedTrack",
]
EVENT_KEYS: dict[str, list[str]] = {
    "[Channel1]": DECK_EVENT_KEYS,
    "[Channel2]": DECK_EVENT_KEYS,
    "[Recording]": ["status"],
    "[EffectRack1_EffectUnit1]": ["enabled", "group_[Channel1]_enable", "group_[Channel2]_enable"],
    "[EffectRack1_EffectUnit2]": ["enabled", "group_[Channel1]_enable", "group_[Channel2]_enable"],
}

# (group, key, lo, hi). Index in this list is the CC_SET_TARGET value. Mirrored in the JS.
SET_TARGETS: list[tuple[str, str, float, float]] = [
    ("[Channel1]", "volume", 0.0, 1.0),
    ("[Channel2]", "volume", 0.0, 1.0),
    ("[Master]", "crossfader", -1.0, 1.0),
    ("[EqualizerRack1_[Channel1]_Effect1]", "parameter1", 0.0, 4.0),
    ("[EqualizerRack1_[Channel2]_Effect1]", "parameter1", 0.0, 4.0),
    ("[QuickEffectRack1_[Channel1]]", "super1", 0.0, 1.0),
    ("[QuickEffectRack1_[Channel2]]", "super1", 0.0, 1.0),
    ("[Channel1]", "quantize", 0.0, 1.0),
    ("[Channel2]", "quantize", 0.0, 1.0),
    ("[Channel1]", "sync_enabled", 0.0, 1.0),
    ("[Channel2]", "sync_enabled", 0.0, 1.0),
    ("[Channel1]", "rate", -1.0, 1.0),
    ("[Channel2]", "rate", -1.0, 1.0),
    ("[Channel1]", "play", 0.0, 1.0),
    ("[Channel2]", "play", 0.0, 1.0),
    ("[Channel1]", "pfl", 0.0, 1.0),
    ("[Channel2]", "pfl", 0.0, 1.0),
    ("[Auxiliary1]", "pfl", 0.0, 1.0),
    ("[Auxiliary1]", "main_mix", 0.0, 1.0),
    ("[Master]", "gain", 0.0, 5.0),
]


def encode_sysex(payload: str) -> list[int]:
    return [0xF0, SYSEX_MANUFACTURER] + [ord(c) & 0x7F for c in payload] + [0xF7]


def decode_sysex(msg: list[int]) -> Optional[str]:
    if len(msg) < 3 or msg[0] != 0xF0 or msg[1] != SYSEX_MANUFACTURER or msg[-1] != 0xF7:
        return None
    return bytes(msg[2:-1]).decode("ascii", errors="replace")


def _num(s: str) -> Optional[float]:
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_frame(payload: str) -> Optional[dict]:
    """Parse a telemetry payload into
    {"type": "H"|"S"|"E"|"A", "mt": float, ...}.
      H: {"version": str}
      S: {"groups": {group: {key: float|None}}}
      E: {"group": str, "key": str, "value": float|None, "raw": str}
      A: {"command": str, "detail": str}
    """
    parts = payload.split("|")
    if len(parts) < 2:
        return None
    typ, mt = parts[0], _num(parts[1])
    if typ == "H":
        return {"type": "H", "mt": mt, "version": parts[2] if len(parts) > 2 else ""}
    if typ == "S":
        groups: dict[str, dict[str, Optional[float]]] = {}
        for chunk in parts[2:]:
            g, _, vals = chunk.partition(":")
            keys = SNAP_KEYS.get(g)
            if keys is None:
                continue
            vs = vals.split(",")
            groups[g] = {k: _num(vs[i]) if i < len(vs) else None for i, k in enumerate(keys)}
        return {"type": "S", "mt": mt, "groups": groups}
    if typ == "E" and len(parts) >= 5:
        raw = "|".join(parts[4:])
        return {"type": "E", "mt": mt, "group": parts[2], "key": parts[3], "value": _num(raw), "raw": raw}
    if typ == "A":
        return {"type": "A", "mt": mt, "command": parts[2] if len(parts) > 2 else "",
                "detail": "|".join(parts[3:])}
    return None


def encode_snapshot(mt: float, groups: dict[str, dict[str, Optional[float]]]) -> str:
    """Reference encoder (the JS must produce the same format). Used by tests/simulator."""
    chunks = []
    for g, keys in SNAP_KEYS.items():
        if g in groups:
            vals = ["" if groups[g].get(k) is None else f"{groups[g][k]:.6g}" for k in keys]
            chunks.append(f"{g}:{','.join(vals)}")
    return "S|%d|%s" % (mt, "|".join(chunks))


def set_command(group: str, key: str, value: float) -> list[list[int]]:
    """Three CC messages that set a SET_TARGETS control to `value`."""
    for i, (g, k, lo, hi) in enumerate(SET_TARGETS):
        if g == group and k == key:
            v = min(max(value, lo), hi)
            v14 = round((v - lo) / (hi - lo) * 16383)
            return [[CMD_STATUS, CC_SET_TARGET, i],
                    [CMD_STATUS, CC_SET_MSB, v14 >> 7],
                    [CMD_STATUS, CC_SET_LSB, v14 & 0x7F]]
    raise KeyError(f"{group},{key} is not in SET_TARGETS")
