"""JSONL event log (contracts: <data_root>/logs/<session>.jsonl). Callable as logger(kind, data)."""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from ..contracts import data_root


def guess_src(kind: str) -> str:
    if kind == "llm_call":
        return "llm"
    if kind.startswith("bridge"):
        return "bridge"
    if kind.startswith("plan"):
        return "planner"
    return "conductor"


class EventLog:
    def __init__(self, session: Optional[str] = None, keep: int = 500) -> None:
        self.session = session or datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path = data_root() / "logs" / f"{self.session}.jsonl"
        self.recent: deque[dict[str, Any]] = deque(maxlen=keep)
        self._lock = threading.Lock()
        self._fh: Any = None

    def log(self, src: str, kind: str, data: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        rec = {"t": round(time.monotonic(), 3), "wall": datetime.now().isoformat(timespec="milliseconds"),
               "src": src, "kind": kind, **(data or {})}
        with self._lock:
            self.recent.append(rec)
            try:
                if self._fh is None:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    self._fh = self.path.open("a", encoding="utf-8")
                self._fh.write(json.dumps(rec, default=str) + "\n")
                self._fh.flush()
            except OSError:
                pass            # logging must never take the set down
        return rec

    def emit(self, kind: str, src: str = "conductor", **fields: Any) -> dict[str, Any]:
        return self.log(src, kind, fields)

    def __call__(self, kind: str, data: Optional[dict[str, Any]] = None) -> None:
        data = dict(data or {})
        self.log(data.pop("src", None) or guess_src(kind), kind, data)

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.close()
                self._fh = None


def latest_events(n: int = 200) -> list[dict[str, Any]]:
    """The last n records of the newest session file (so a standalone `aidj ui` shows the last set)."""
    folder = data_root() / "logs"
    files = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    out: list[dict[str, Any]] = []
    for path in reversed(files):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
        except OSError:
            continue
        for line in lines:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
        if out:
            break
    return out[-n:]


def new_event_log(session: Optional[str] = None) -> Any:
    """The conductor's own EventLog when it exists (one log format for the whole set), else ours."""
    try:
        from ..conductor.log import EventLog as ConductorLog
        return ConductorLog(session)
    except Exception:       # noqa: BLE001 - not written yet, or broken: ours is compatible
        return EventLog(session)
