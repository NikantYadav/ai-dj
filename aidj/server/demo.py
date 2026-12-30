"""A pretend conductor for `aidj ui --demo`, screenshots and tests of the UI. It plays nothing."""
from __future__ import annotations

import time
from typing import Any, Optional

from ..contracts import TrackFeatures


class DemoConductor:
    def __init__(self, tracks: list[TrackFeatures], slot_s: float = 90.0) -> None:
        self.tracks = tracks[:12] or []
        self.slot_s = slot_s
        self.t0 = time.monotonic()
        self.paused = False
        self.stopped = False
        self.calls: list[tuple] = []
        self.energy_nudge = 0
        self.requests: list[dict[str, Any]] = []

    def _clock(self) -> tuple[int, float]:
        el = time.monotonic() - self.t0
        return int(el // self.slot_s), el % self.slot_s

    def status(self) -> dict[str, Any]:
        i, pos = self._clock()
        if not self.tracks:
            return {"state": "idle"}
        cur, nxt = self.tracks[i % len(self.tracks)], self.tracks[(i + 1) % len(self.tracks)]
        return {
            "state": "stopped" if self.stopped else "playing", "ai_paused": self.paused,
            "target_energy": max(1, min(10, cur.energy_level + self.energy_nudge)), "block": "bollywood_peak",
            "index": i % len(self.tracks) + 1, "total": len(self.tracks),
            "now_playing": {"hash": cur.content_hash, "title": cur.title, "artist": cur.artist, "deck": 1,
                            "position_s": pos, "duration_s": self.slot_s, "bpm": cur.bpm,
                            "key": cur.key_camelot, "energy": cur.energy_level},
            "next": {"hash": nxt.content_hash, "title": nxt.title, "artist": nxt.artist, "energy": nxt.energy_level,
                     "technique": "bass_swap_blend", "in_s": max(0.0, self.slot_s - 20 - pos)},
            "decks": [{"name": "[Channel1]", "track_loaded": True, "play": True, "bpm": cur.bpm, "volume": 1.0, "title": cur.title},
                      {"name": "[Channel2]", "track_loaded": True, "play": False, "bpm": nxt.bpm, "volume": 0.0, "title": nxt.title},
                      {"name": "[Channel3]", "track_loaded": False, "play": False},
                      {"name": "[Channel4]", "track_loaded": False, "play": False}],
            "fallbacks": {"L1": 0, "L2": 0, "L3": 0}, "underruns": 0, "silences": 0,
        }

    def nudge(self, delta: int) -> None:
        self.energy_nudge += delta
        self.calls.append(("nudge", delta))

    def skip(self) -> None:
        self.t0 -= self.slot_s - self._clock()[1]
        self.calls.append(("skip",))

    def request(self, req: dict[str, Any]) -> None:
        self.requests.append(req)
        self.calls.append(("request", req))

    def rate(self, value: int) -> None:
        self.calls.append(("rate", value))

    def pause_ai(self) -> None:
        self.paused = True
        self.calls.append(("pause_ai",))

    def resume(self) -> None:
        self.paused = False
        self.calls.append(("resume",))

    def stop(self) -> None:
        self.stopped = True
        self.calls.append(("stop",))
