"""JSONL event log: <data_root>/logs/<session>.jsonl, one object per line (contracts.py kinds)."""
from __future__ import annotations

import json
import threading
import time
from collections import Counter, deque
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from ..contracts import data_root


class EventLog:
    """Thread-safe. Call as log.emit(kind, **fields); the instance itself is also a bridge
    logger (`logger(kind, data)`), whose records are tagged src="bridge"."""

    def __init__(self, session: Optional[str] = None, root: Optional[Path] = None,
                 clock: Callable[[], float] = time.monotonic, keep: int = 500,
                 write: bool = True, retain: bool = False) -> None:
        self.session = session or datetime.now().strftime("%Y%m%d-%H%M%S")
        self.clock = clock
        self.path: Optional[Path] = None
        if write:
            folder = Path(root) if root else data_root() / "logs"
            try:
                folder.mkdir(parents=True, exist_ok=True)
                self.path = folder / f"{self.session}.jsonl"
            except OSError:
                self.path = None
        self._lock = threading.Lock()
        self._fh = None
        self.recent: deque = deque(maxlen=keep)
        self.counts: Counter = Counter()
        self.events: list[dict] = [] if retain else None  # type: ignore[assignment]

    def emit(self, kind: str, /, src: str = "conductor", **fields: Any) -> dict:
        rec = {"t": round(self.clock(), 4), "wall": datetime.now().isoformat(timespec="milliseconds"),
               "src": src, "kind": kind}
        rec.update(fields)
        with self._lock:
            self.recent.append(rec)
            self.counts[kind] += 1
            if self.events is not None:
                self.events.append(rec)
            if self.path is not None:
                try:
                    if self._fh is None:
                        self._fh = open(self.path, "a", encoding="utf-8")
                    self._fh.write(json.dumps(rec, default=_default) + "\n")
                    self._fh.flush()
                except (OSError, ValueError):
                    pass
        return rec

    def __call__(self, kind: str, data: Optional[dict] = None, src: str = "bridge") -> None:
        self.emit(kind, src=src, **(data or {}))

    def tail(self, n: int = 20, kinds: Optional[set] = None) -> list[dict]:
        with self._lock:
            items = [r for r in self.recent if kinds is None or r["kind"] in kinds]
        return items[-n:]

    def of(self, kind: str) -> list[dict]:
        """All retained events of a kind (needs retain=True)."""
        with self._lock:
            return [r for r in (self.events or []) if r["kind"] == kind]

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                try:
                    self._fh.close()
                finally:
                    self._fh = None


def _default(obj: Any) -> Any:
    if hasattr(obj, "__dataclass_fields__"):
        from dataclasses import asdict
        return asdict(obj)
    if hasattr(obj, "value"):
        return obj.value
    return str(obj)
