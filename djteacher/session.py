"""Shared session clock and the JSONL event recorder both MIDI readers write into."""
from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .contracts import Event, Source

PROJECT_ROOT = Path(__file__).resolve().parents[1]
from .paths import SESSIONS_DIR as DEFAULT_SESSIONS_DIR  # noqa: E402


class Clock:
    """Monotonic seconds since the session started."""

    def __init__(self) -> None:
        self._zero = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self._zero


def new_session_dir(root: Path = DEFAULT_SESSIONS_DIR) -> Path:
    """Create a fresh <root>/<YYYY-mm-dd_HHMMSS>[_n] directory."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    path, n = root / stamp, 1
    while True:
        try:
            path.mkdir(parents=True)
            return path
        except FileExistsError:
            n += 1
            path = root / f"{stamp}_{n}"


class SessionRecorder:
    """Assigns ids "e1", "e2", ... and appends events to events.jsonl (thread-safe).

    Ids follow write order; `t` is stamped on MIDI receipt, so lines from the two
    streams may be very slightly out of time order.
    """

    def __init__(self, clock: Clock, session_dir: Optional[Path | str] = None) -> None:
        self.clock = clock
        if session_dir is None:
            self.session_dir = new_session_dir()
        else:
            self.session_dir = Path(session_dir)
            self.session_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.session_dir / "events.jsonl"
        self._lock = threading.Lock()
        self._seq = 0
        if self.path.exists():  # appending to an earlier session: keep ids unique
            with self.path.open() as f:
                self._seq = sum(1 for line in f if line.strip())
        self._file = self.path.open("a")

    def record(self, src: Source, kind: str, data: dict[str, Any],
               t: Optional[float] = None, mt: Optional[float] = None) -> Event:
        if t is None:
            t = self.clock.now()
        with self._lock:
            self._seq += 1
            event = Event(id=f"e{self._seq}", t=t, src=src, kind=kind, data=data, mt=mt)
            if not self._file.closed:  # late MIDI callbacks after close() are dropped
                self._file.write(event.to_json() + "\n")
                self._file.flush()
        return event

    def mark(self, label: str, **data: Any) -> Event:
        """Teacher mark, e.g. mark("attempt_start", drill_id="L2.D6", attempt_id="a1")."""
        return self.record("teacher", "mark", {"label": label, **data})

    def close(self) -> None:
        with self._lock:
            self._file.close()

    def __enter__(self) -> "SessionRecorder":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
