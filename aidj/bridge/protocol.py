"""Wire protocol between aidj (Python) and the AIDJ-Bridge Mixxx mapping (JS).

Pure functions and tables only (no ports, no I/O). The JS tables in
aidj/mixxx/AIDJ-Bridge.js mirror the ones here (tests/aidj/test_bridge_mirror.py).

Telemetry, script -> Python: SysEx ``F0 7D <7-bit ASCII> F7``

    H|<mt>|<version>|<boot_id>|load_track=<0|1>     hello, at init and every 2000 ms
    S1|<mt>|1:v,...|2:v,...                         snapshot part 1: decks 1 and 2
    S2|<mt>|3:v,...|4:v,...|M:vu,gain|A:overloads   snapshot part 2: decks 3 and 4, main, app
    E|<mt>|<group>|<key>|<value>                    change event
    A|<mt>|<command>|<detail...>                    acknowledgement

Both snapshot parts of one sample carry the same ``mt`` (script Date.now(), ms) and are
published together. Deck values follow SNAP_KEYS order; "" means unavailable.

Commands, Python -> script: CC on status 0xBF (MIDI channel 16)

    0x02        dump state (re-send an E frame for every connected event control)
    0x10, 0x11  target index high/low 7 bits (0x10 resets all value registers)
    0x12, 0x13  value high/low 7 bits (v14, full scale VALUE_SCALE = 16380)
    0x14        optional fine bits: value = (v14*128 + fine) / (VALUE_SCALE*128)
    0x15        apply as set (cancels a running ramp on the target)
    0x16-0x18   ramp duration in ms, 3 x 7 bits, high first
    0x19        apply as ramp
    0x20        path transfer begin (resets the path buffer)
    0x21        one path byte (percent-encoded UTF-8, so always printable ASCII)
    0x22, 0x23  encoded length high/low 7 bits
    0x24, 0x25  checksum high/low 7 bits
    0x26        commit; value = deck index 0..3

The value on the wire is ``lo + (hi - lo) * v14 / 16380``; 16380 makes the neutral points
(crossfader 0, filter 0.5, rate 0, EQ 1, gain 1) exact.

A SysEx probe ``F0 7D "P" F7`` tests whether Python -> script SysEx reaches the script
(it needs the XML binding status 0xF0 / midino 0xFF). Commands never depend on it.
"""
from __future__ import annotations

from typing import Optional
from urllib.parse import quote, unquote

PORT_NAME = "AIDJ"              # virtual in and out port name. Must not start with
CONTROLLER_KEY = "AIDJ"         # "MIDI Through Port" (hidden by Mixxx 2.5).
MAPPING_VERSION = "1.0"
SYSEX_MANUFACTURER = 0x7D
CMD_STATUS = 0xBF

CC_DUMP_STATE = 0x02
CC_TARGET_HI = 0x10
CC_TARGET_LO = 0x11
CC_VALUE_MSB = 0x12
CC_VALUE_LSB = 0x13
CC_VALUE_FINE = 0x14
CC_APPLY_SET = 0x15
CC_DUR_HI = 0x16
CC_DUR_MID = 0x17
CC_DUR_LO = 0x18
CC_APPLY_RAMP = 0x19
CC_PATH_BEGIN = 0x20
CC_PATH_BYTE = 0x21
CC_PATH_LEN_HI = 0x22
CC_PATH_LEN_LO = 0x23
CC_PATH_SUM_HI = 0x24
CC_PATH_SUM_LO = 0x25
CC_PATH_COMMIT = 0x26

ALL_CCS = [
    CC_DUMP_STATE, CC_TARGET_HI, CC_TARGET_LO, CC_VALUE_MSB, CC_VALUE_LSB, CC_VALUE_FINE,
    CC_APPLY_SET, CC_DUR_HI, CC_DUR_MID, CC_DUR_LO, CC_APPLY_RAMP, CC_PATH_BEGIN,
    CC_PATH_BYTE, CC_PATH_LEN_HI, CC_PATH_LEN_LO, CC_PATH_SUM_HI, CC_PATH_SUM_LO,
    CC_PATH_COMMIT,
]

VALUE_SCALE = 16380
MAX_RAMP_MS = (1 << 21) - 1
MAX_PATH_BYTES = 4000           # encoded length limit (JS refuses more)

DECKS = ["[Channel1]", "[Channel2]", "[Channel3]", "[Channel4]"]

# ------------------------------------------------------------------ telemetry tables

SNAP_KEYS = [
    "beat_distance", "bpm", "rate", "playposition", "play", "volume", "vu_meter",
    "track_loaded", "duration", "file_bpm", "sync_enabled", "loop_enabled",
    "eq_low", "eq_mid", "eq_high", "filter",
]

# alias -> [group template ("{g}" = deck group), real key]
SYNTHETIC = {
    "eq_low": ["[EqualizerRack1_{g}_Effect1]", "parameter1"],
    "eq_mid": ["[EqualizerRack1_{g}_Effect1]", "parameter2"],
    "eq_high": ["[EqualizerRack1_{g}_Effect1]", "parameter3"],
    "filter": ["[QuickEffectRack1_{g}]", "super1"],
}

DECK_EVENT_KEYS = [
    "track_loaded", "duration", "file_bpm", "play", "beat_active", "loop_enabled",
    "LoadSelectedTrack",
]

GLOBAL_EVENTS = [
    ["[EffectRack1_EffectUnit1]", "enabled"],
    ["[EffectRack1_EffectUnit1]", "mix"],
    ["[EffectRack1_EffectUnit1]", "super1"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel1]_enable"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel2]_enable"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel3]_enable"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel4]_enable"],
    ["[EffectRack1_EffectUnit1_Effect1]", "enabled"],
    ["[AutoDJ]", "enabled"],
    ["[App]", "num_decks"],
]

# ------------------------------------------------------------------ set/ramp whitelist
# [group template, key, lo, hi]. Index = position in DECK_TARGETS expanded for decks 1..4
# (all entries of deck 1, then deck 2, ...), followed by GLOBAL_TARGETS.

DECK_TARGETS = [
    ["{g}", "play", 0, 1],
    ["{g}", "cue_gotoandstop", 0, 1],
    ["{g}", "cue_gotoandplay", 0, 1],
    ["{g}", "playposition", 0, 1],
    ["{g}", "sync_enabled", 0, 1],
    ["{g}", "quantize", 0, 1],
    ["{g}", "keylock", 0, 1],
    ["{g}", "volume", 0, 1],
    ["{g}", "pregain", 0, 4],
    ["{g}", "rate", -1, 1],
    ["{g}", "beatsync", 0, 1],
    ["{g}", "eject", 0, 1],
    ["{g}", "reloop_toggle", 0, 1],
    ["{g}", "beatloop_4_toggle", 0, 1],
    ["{g}", "beatloop_8_toggle", 0, 1],
    ["{g}", "beatloop_16_toggle", 0, 1],
    ["{g}", "beatloop_4_activate", 0, 1],
    ["{g}", "beatloop_8_activate", 0, 1],
    ["{g}", "beatloop_16_activate", 0, 1],
    ["{g}", "hotcue_1_activate", 0, 1],
    ["{g}", "hotcue_2_activate", 0, 1],
    ["{g}", "hotcue_3_activate", 0, 1],
    ["{g}", "hotcue_4_activate", 0, 1],
    ["{g}", "hotcue_5_activate", 0, 1],
    ["{g}", "hotcue_6_activate", 0, 1],
    ["{g}", "hotcue_7_activate", 0, 1],
    ["{g}", "hotcue_8_activate", 0, 1],
    ["{g}", "hotcue_1_goto", 0, 1],
    ["{g}", "hotcue_2_goto", 0, 1],
    ["{g}", "hotcue_3_goto", 0, 1],
    ["{g}", "hotcue_4_goto", 0, 1],
    ["{g}", "hotcue_5_goto", 0, 1],
    ["{g}", "hotcue_6_goto", 0, 1],
    ["{g}", "hotcue_7_goto", 0, 1],
    ["{g}", "hotcue_8_goto", 0, 1],
    ["{g}", "LoadSelectedTrack", 0, 1],
    ["[EqualizerRack1_{g}_Effect1]", "parameter1", 0, 4],
    ["[EqualizerRack1_{g}_Effect1]", "parameter2", 0, 4],
    ["[EqualizerRack1_{g}_Effect1]", "parameter3", 0, 4],
    ["[EqualizerRack1_{g}_Effect1]", "button_parameter1", 0, 1],
    ["[EqualizerRack1_{g}_Effect1]", "button_parameter2", 0, 1],
    ["[EqualizerRack1_{g}_Effect1]", "button_parameter3", 0, 1],
    ["[QuickEffectRack1_{g}]", "super1", 0, 1],
    ["[EffectRack1_EffectUnit1]", "group_{g}_enable", 0, 1],
]

GLOBAL_TARGETS = [
    ["[EffectRack1_EffectUnit1]", "mix", 0, 1],
    ["[EffectRack1_EffectUnit1]", "super1", 0, 1],
    ["[EffectRack1_EffectUnit1]", "enabled", 0, 1],
    ["[EffectRack1_EffectUnit1_Effect1]", "enabled", 0, 1],
    ["[EffectRack1_EffectUnit1_Effect1]", "meta", 0, 1],
    ["[Master]", "crossfader", -1, 1],
    ["[Master]", "gain", 0, 5],
    ["[App]", "num_decks", 0, 4],
    ["[AutoDJ]", "enabled", 0, 1],
    ["[AutoDJ]", "fade_now", 0, 1],
    ["[AutoDJ]", "skip_next", 0, 1],
    ["[Library]", "MoveDown", 0, 1],
    ["[Library]", "MoveUp", 0, 1],
    ["[Library]", "MoveVertical", -63, 63],
    ["[Library]", "GoToItem", 0, 1],
    ["[Library]", "ScrollVertical", -63, 63],
    ["[Playlist]", "SelectNextTrack", 0, 1],
    ["[Playlist]", "SelectPrevTrack", 0, 1],
]


def expand_targets() -> list[tuple[str, str, float, float]]:
    out = []
    for deck in DECKS:
        for g, k, lo, hi in DECK_TARGETS:
            out.append((g.replace("{g}", deck), k.replace("{g}", deck), float(lo), float(hi)))
    out.extend((g, k, float(lo), float(hi)) for g, k, lo, hi in GLOBAL_TARGETS)
    return out


TARGETS = expand_targets()
TARGET_INDEX = {(g, k): i for i, (g, k, _, _) in enumerate(TARGETS)}


def resolve(group: str, key: str) -> tuple[int, str, str, float, float]:
    """Return (index, group, key, lo, hi) for a whitelisted control. On a deck group the
    aliases eq_low/eq_mid/eq_high/filter are accepted. KeyError if not whitelisted."""
    if group in DECKS and key in SYNTHETIC:
        template, key = SYNTHETIC[key]
        group = template.replace("{g}", group)
    index = TARGET_INDEX.get((group, key))
    if index is None:
        raise KeyError(f"{group},{key} is not a whitelisted control")
    _, _, lo, hi = TARGETS[index]
    return index, group, key, lo, hi


def clamp(value: float, lo: float, hi: float) -> float:
    if value != value:  # NaN
        raise ValueError("value is NaN")
    return min(max(float(value), lo), hi)


# ------------------------------------------------------------------ command encoding

def cc(number: int, value: int) -> list[int]:
    return [CMD_STATUS, number, value]


def _value_messages(group: str, key: str, value: float) -> list[list[int]]:
    index, _, real_key, lo, hi = resolve(group, key)
    scaled = (clamp(value, lo, hi) - lo) / (hi - lo)
    msgs = [cc(CC_TARGET_HI, index >> 7), cc(CC_TARGET_LO, index & 0x7F)]
    if real_key == "playposition":  # 21 bits: 14 are too coarse to cue on a downbeat
        v = round(scaled * VALUE_SCALE * 128)
        v14, fine = v >> 7, v & 0x7F
    else:
        v14, fine = round(scaled * VALUE_SCALE), None
    msgs += [cc(CC_VALUE_MSB, v14 >> 7), cc(CC_VALUE_LSB, v14 & 0x7F)]
    if fine is not None:
        msgs.append(cc(CC_VALUE_FINE, fine))
    return msgs


def set_command(group: str, key: str, value: float) -> list[list[int]]:
    return _value_messages(group, key, value) + [cc(CC_APPLY_SET, 0x7F)]


def ramp_command(group: str, key: str, to: float, ms: float) -> list[list[int]]:
    d = int(round(clamp(ms, 0, MAX_RAMP_MS)))
    return _value_messages(group, key, to) + [
        cc(CC_DUR_HI, (d >> 14) & 0x7F), cc(CC_DUR_MID, (d >> 7) & 0x7F),
        cc(CC_DUR_LO, d & 0x7F), cc(CC_APPLY_RAMP, 0x7F)]


def dump_state_command() -> list[list[int]]:
    return [cc(CC_DUMP_STATE, 0x7F)]


# Left unescaped. Everything else (including % and |) is %XX-encoded UTF-8.
PATH_SAFE = "/ !#$&'()*+,;=:@[]{}-_.~"


def encode_path(path: str) -> str:
    return quote(path, safe=PATH_SAFE, errors="strict")


def decode_path(encoded: str) -> str:
    return unquote(encoded, errors="strict")


def checksum(data: bytes) -> int:
    """Position-weighted 14-bit sum (catches drops, changes and most reorderings)."""
    return sum((i % 127 + 1) * b for i, b in enumerate(data)) % 16384


def path_command(deck: str, path: str) -> list[list[int]]:
    """All CCs of one path transfer, in order (begin, bytes, length, checksum, commit)."""
    index = DECKS.index(deck)
    data = encode_path(path).encode("ascii")
    if not 0 < len(data) <= MAX_PATH_BYTES:
        raise ValueError(f"encoded path length {len(data)} outside 1..{MAX_PATH_BYTES}")
    s = checksum(data)
    return ([cc(CC_PATH_BEGIN, 0x7F)]
            + [cc(CC_PATH_BYTE, b) for b in data]
            + [cc(CC_PATH_LEN_HI, len(data) >> 7), cc(CC_PATH_LEN_LO, len(data) & 0x7F),
               cc(CC_PATH_SUM_HI, s >> 7), cc(CC_PATH_SUM_LO, s & 0x7F),
               cc(CC_PATH_COMMIT, index)])


# ------------------------------------------------------------------ SysEx

def encode_sysex(payload: str) -> list[int]:
    return [0xF0, SYSEX_MANUFACTURER] + [ord(c) & 0x7F for c in payload] + [0xF7]


SYSEX_PROBE = encode_sysex("P")


def decode_sysex(msg: list[int]) -> Optional[str]:
    if len(msg) < 3 or msg[0] != 0xF0 or msg[1] != SYSEX_MANUFACTURER or msg[-1] != 0xF7:
        return None
    return bytes(msg[2:-1]).decode("ascii", errors="replace")


# ------------------------------------------------------------------ telemetry parsing

def _num(s: str) -> Optional[float]:
    try:
        return float(s) if s != "" else None
    except ValueError:
        return None


def parse_frame(payload: str) -> Optional[dict]:
    """Parse one telemetry payload. Returns None if malformed.

      H: {type, mt, version, boot, caps: {name: bool}}
      S: {type, mt, part: 1|2, decks: {group: {key: float|None}},
          main: {"vu", "gain"} (part 2 only), overloads: float|None (part 2 only)}
      E: {type, mt, group, key, value: float|None}
      A: {type, mt, command, detail}
    """
    parts = payload.split("|")
    if len(parts) < 2:
        return None
    typ, mt = parts[0], _num(parts[1])
    if mt is None:
        return None
    if typ == "H":
        if len(parts) < 4:
            return None
        caps = {}
        for item in parts[4:]:
            name, _, value = item.partition("=")
            caps[name] = value == "1"
        return {"type": "H", "mt": mt, "version": parts[2], "boot": parts[3], "caps": caps}
    if typ in ("S1", "S2"):
        frame: dict = {"type": "S", "mt": mt, "part": int(typ[1]), "decks": {}}
        for chunk in parts[2:]:
            tag, sep, body = chunk.partition(":")
            if not sep:
                return None
            values = body.split(",")
            if tag in ("1", "2", "3", "4"):
                if len(values) != len(SNAP_KEYS):
                    return None
                frame["decks"][DECKS[int(tag) - 1]] = dict(zip(SNAP_KEYS, map(_num, values)))
            elif tag == "M" and len(values) == 2:
                frame["main"] = {"vu": _num(values[0]), "gain": _num(values[1])}
            elif tag == "A":
                frame["overloads"] = _num(values[0])
        return frame
    if typ == "E" and len(parts) == 5:
        return {"type": "E", "mt": mt, "group": parts[2], "key": parts[3], "value": _num(parts[4])}
    if typ == "A" and len(parts) >= 3:
        return {"type": "A", "mt": mt, "command": parts[2], "detail": "|".join(parts[3:])}
    return None


def parse_load_ack(detail: str) -> Optional[tuple[str, str, str]]:
    """Detail of a load_path ack, "<deck>|ok|err|unsupported|<encoded path>"."""
    parts = detail.split("|", 2)
    if len(parts) != 3:
        return None
    try:
        path = decode_path(parts[2])
    except UnicodeDecodeError:
        path = parts[2]
    return parts[0], parts[1], path
