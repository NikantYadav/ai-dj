"""Read-only view of the Mixxx library plus the teacher's own per-track metadata.

The Mixxx database is only ever opened with mode=ro. Nothing here writes to it.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from typing import Iterable, Optional

from .contracts import TrackMeta
from .session import PROJECT_ROOT

DEFAULT_DB = Path("~/.mixxx/mixxxdb.sqlite").expanduser()
from .paths import TRACKS_META as DEFAULT_META  # noqa: E402

DURATION_TOLERANCE_S = 0.05
BPM_TOLERANCE = 0.05
_HOTCUE_TYPE = 1
_OVERRIDES = ("anchor_s", "anchor_verified", "phrase_bars", "grid_reliable", "variable_tempo")

_TRACK_SQL = """
SELECT l.id, t.location, l.bpm, l.duration, l.key
FROM library l JOIN track_locations t ON t.id = l.location
WHERE COALESCE(l.mixxx_deleted, 0) = 0 AND COALESCE(t.fs_deleted, 0) = 0
"""


def connect(db_path: Path | str = DEFAULT_DB) -> sqlite3.Connection:
    uri = Path(db_path).expanduser().resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5.0)


def _load_overrides(meta_path: Path | str) -> dict[str, dict]:
    path = Path(meta_path)
    return json.loads(path.read_text()) if path.exists() else {}


def _folder(path: str) -> Optional[str]:
    """Name of the directory under songs/ (for other files, the parent directory)."""
    parts = Path(path).parts
    if "songs" in parts[:-1]:
        i = len(parts) - 2 - parts[-2::-1].index("songs")
        if i + 2 < len(parts):
            return parts[i + 1]
    return Path(path).parent.name or None


def _to_meta(row: tuple, overrides: dict[str, dict]) -> TrackMeta:
    track_id, path, bpm, duration, key = row
    meta = TrackMeta(track_id=track_id, path=path, file_bpm=float(bpm or 0.0),
                     duration=float(duration or 0.0), key=key or None, folder=_folder(path))
    for name, value in overrides.get(str(track_id), {}).items():
        if name in _OVERRIDES:
            setattr(meta, name, value)
    return meta


def list_tracks(db_path: Path | str = DEFAULT_DB,
                meta_path: Path | str = DEFAULT_META) -> list[TrackMeta]:
    overrides = _load_overrides(meta_path)
    with closing(connect(db_path)) as db:
        return [_to_meta(r, overrides) for r in db.execute(_TRACK_SQL + " ORDER BY l.id")]


def load_track_meta(track_id: int, db_path: Path | str = DEFAULT_DB,
                    meta_path: Path | str = DEFAULT_META) -> Optional[TrackMeta]:
    with closing(connect(db_path)) as db:
        row = db.execute(_TRACK_SQL + " AND l.id = ?", (track_id,)).fetchone()
    return None if row is None else _to_meta(row, _load_overrides(meta_path))


def save_track_meta(meta: TrackMeta, meta_path: Path | str = DEFAULT_META) -> None:
    """Persist the teacher-owned fields of one track (atomic replace)."""
    path = Path(meta_path)
    data = _load_overrides(path)
    fields = asdict(meta)
    data[str(meta.track_id)] = {k: fields[k] for k in _OVERRIDES}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    os.replace(tmp, path)


def hotcues(track_id: int, db_path: Path | str = DEFAULT_DB) -> dict[int, float]:
    """{hotcue number as shown in Mixxx (1-based): position in seconds}."""
    with closing(connect(db_path)) as db:
        rate = db.execute("SELECT samplerate FROM library WHERE id = ?", (track_id,)).fetchone()
        if rate is None or not rate[0]:
            return {}
        rows = db.execute(
            "SELECT hotcue, position FROM cues WHERE track_id = ? AND type = ? "
            "AND hotcue >= 0 AND position >= 0", (track_id, _HOTCUE_TYPE)).fetchall()
    # positions are interleaved stereo samples; the DB numbers hotcues from 0
    return {number + 1: position / (2.0 * rate[0]) for number, position in rows}


def set_anchor_from_hotcue1(track_id: int, db_path: Path | str = DEFAULT_DB,
                            meta_path: Path | str = DEFAULT_META) -> Optional[TrackMeta]:
    """Use hotcue 1 as the verified downbeat anchor. None if the track or cue is missing.

    Mixxx writes cues to the DB when it saves the track (on eject or exit), so a cue
    set just now may not be visible yet.
    """
    position = hotcues(track_id, db_path).get(1)
    meta = load_track_meta(track_id, db_path, meta_path)
    if position is None or meta is None:
        return None
    meta.anchor_s, meta.anchor_verified = position, True
    save_track_meta(meta, meta_path)
    return meta


def match_loaded_track(duration: Optional[float], file_bpm: Optional[float],
                       db_path: Path | str = DEFAULT_DB,
                       meta_path: Path | str = DEFAULT_META) -> Optional[TrackMeta]:
    """The track on a deck, from its `duration` and `file_bpm`.

    None if nothing matches or if several different tracks match (ambiguous).
    """
    if not duration or duration <= 0 or file_bpm is None:
        return None
    matches = [t for t in list_tracks(db_path, meta_path)
               if abs(t.duration - duration) <= DURATION_TOLERANCE_S
               and abs(t.file_bpm - file_bpm) <= BPM_TOLERANCE]
    return matches[0] if len(matches) == 1 else None


def export_m3u(track_ids: Iterable[int], path: Path | str,
               db_path: Path | str = DEFAULT_DB) -> Path:
    """Write a practice playlist for the user to import in Mixxx."""
    by_id = {t.track_id: t for t in list_tracks(db_path)}
    lines = ["#EXTM3U"]
    for track_id in track_ids:
        track = by_id[track_id]  # KeyError for unknown ids
        lines += [f"#EXTINF:{round(track.duration)},{Path(track.path).stem}", track.path]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
