"""Read-only access to the Mixxx library DB (never written)."""
from __future__ import annotations

import os
import sqlite3
import struct
from pathlib import Path


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = buf[i]
        value |= (byte & 0x7F) << shift
        i += 1
        shift += 7
        if not byte & 0x80:
            return value, i


def _fields(buf: bytes) -> dict:
    """Minimal protobuf reader (varint, 64-bit, length-delimited, 32-bit)."""
    out: dict[int, object] = {}
    i = 0
    while i < len(buf):
        tag, i = _varint(buf, i)
        number, wire = tag >> 3, tag & 7
        if wire == 0:
            out[number], i = _varint(buf, i)
        elif wire == 1:
            out[number], i = buf[i:i + 8], i + 8
        elif wire == 2:
            n, i = _varint(buf, i)
            out[number], i = buf[i:i + n], i + n
        elif wire == 5:
            out[number], i = buf[i:i + 4], i + 4
        else:
            raise ValueError(f"unsupported wire type {wire}")
    return out


def decode_beatgrid(blob: bytes) -> tuple[float, int]:
    """BeatGrid-2.0 -> (bpm, first beat frame position; may be negative)."""
    msg = _fields(blob)
    bpm = struct.unpack("<d", _fields(msg[1])[1])[0]
    frame = _fields(msg.get(2, b"")).get(1, 0)
    if frame >= 1 << 63:
        frame -= 1 << 64
    return bpm, frame


def read_library(db: Path | None = None) -> dict[str, dict]:
    """{absolute path: {bpm, first_beat_s, key, duration_s, samplerate}}; empty if no DB."""
    db = db or Path(os.environ.get("AIDJ_MIXXX_DB", Path.home() / ".mixxx" / "mixxxdb.sqlite"))
    if not db.exists():
        return {}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT t.location, l.duration, l.samplerate, l.bpm, l.beats_version, l.beats, l.key, "
            "l.title, l.artist "
            "FROM library l JOIN track_locations t ON t.id = l.location "
            "WHERE l.mixxx_deleted = 0").fetchall()
    finally:
        con.close()
    out = {}
    for path, duration, sr, bpm, version, blob, key, title, artist in rows:
        entry = {"duration_s": duration, "samplerate": sr, "key": key,
                 "bpm": bpm or None, "first_beat_s": None, "title": title, "artist": artist}
        if blob and sr and str(version).startswith("BeatGrid-2"):
            try:
                grid_bpm, frame = decode_beatgrid(blob)
                entry["bpm"], entry["first_beat_s"] = grid_bpm, frame / sr
            except Exception as exc:  # a malformed blob must not stop the run
                print(f"  mixxx beatgrid unreadable for {path}: {exc}")
        out[path] = entry
    return out
