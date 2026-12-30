"""Run both observation streams into one session and print a live status line."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Optional

from . import library
from .bridge import State, TelemetryBridge
from .contracts import TrackMeta, phase_ms, wrap_phase
from .hands import HandsReader
from .session import Clock, SessionRecorder

_DECK_GROUPS = {1: "[Channel1]", 2: "[Channel2]", "A": "[Channel1]", "B": "[Channel2]"}


def track_on_deck(bridge: TelemetryBridge, deck: int | str,
                  db_path: Path | str = library.DEFAULT_DB) -> Optional[TrackMeta]:
    """Which library track is on deck 1/2 (or "A"/"B"). Needs a dump_state() reply."""
    state = bridge.latest.get(_DECK_GROUPS[deck], {})
    if not state.get("track_loaded"):
        return None
    return library.match_loaded_track(state.get("duration"), state.get("file_bpm"), db_path)


def phase_diff_ms(latest: State) -> Optional[float]:
    """Deck 1 minus deck 2 beat phase, in ms at deck 1's current tempo."""
    a, b = latest.get("[Channel1]", {}), latest.get("[Channel2]", {})
    bpm = a.get("bpm")
    da, db = a.get("beat_distance"), b.get("beat_distance")
    if not bpm or not b.get("bpm") or da is None or db is None:
        return None
    return phase_ms(wrap_phase(da - db), bpm)


def status_line(latest: State, hello_age: Optional[float]) -> str:
    bpms = [latest.get(g, {}).get("bpm") for g in ("[Channel1]", "[Channel2]")]
    decks = "  ".join(f"D{i + 1} {'-' if not v else f'{v:.2f}'} BPM" for i, v in enumerate(bpms))
    diff = phase_diff_ms(latest)
    phase = "-" if diff is None else f"{diff:+.0f} ms"
    hello = "no Mixxx" if hello_age is None else f"hello {hello_age:.1f} s ago"
    return f"{decks} | phase {phase} | {hello}"


def run_observer(duration: Optional[float] = None,
                 session_dir: Optional[Path | str] = None) -> Path:
    """Record until `duration` seconds pass or Ctrl-C. Start this BEFORE Mixxx."""
    clock = Clock()
    recorder = SessionRecorder(clock, session_dir)
    bridge = TelemetryBridge(recorder)
    hands = HandsReader(recorder)
    seen_connections, next_status = 0, 0.0
    try:
        if not hands.open():
            print("warning: controller not found; recording Mixxx only", file=sys.stderr)
        while duration is None or clock.now() < duration:
            if bridge.connections != seen_connections:  # Mixxx (re)connected
                seen_connections = bridge.connections
                bridge.dump_state()
            if clock.now() >= next_status:
                next_status = clock.now() + 0.25
                line = status_line(bridge.latest, bridge.last_hello_age())
                print(f"\r{line:<78}", end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        print()
        hands.close()
        bridge.close()
        recorder.close()
    return recorder.session_dir
