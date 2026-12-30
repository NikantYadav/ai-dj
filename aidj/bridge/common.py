"""Listener and JSONL-logger plumbing shared by MixxxBridge and FakeMixxx."""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

Listener = Callable[[str, dict], None]
Logger = Callable[[str, dict], None]

log = logging.getLogger("aidj.bridge")


class Emitter:
    """Listeners get (kind, data):
      "event"   {"group", "key", "value"}            a discrete control changed
      "ack"     {"command", "detail"}                raw acknowledgement from the script
      "load"    {"deck", "status", "path"}           status "ok" (queued) | "err" | "unsupported"
      "connect" {"boot", "connections"}              Mixxx (re)connected

    The optional logger is called as logger(kind, data) with the bridge's JSONL records:
    bridge_connect, bridge_load (request), bridge_load_ack, error.
    """

    def __init__(self, logger: Optional[Logger] = None) -> None:
        self._logger = logger
        self._listeners: list[Listener] = []

    def add_listener(self, listener: Listener) -> None:
        self._listeners.append(listener)

    def remove_listener(self, listener: Listener) -> None:
        self._listeners.remove(listener)

    def _emit(self, kind: str, data: dict[str, Any]) -> None:
        for listener in list(self._listeners):
            try:
                listener(kind, data)
            except Exception:  # a listener must not kill the MIDI thread
                log.exception("bridge listener failed on %s", kind)

    def _log(self, kind: str, data: dict[str, Any]) -> None:
        if self._logger is not None:
            try:
                self._logger(kind, data)
            except Exception:
                log.exception("bridge logger failed on %s", kind)
