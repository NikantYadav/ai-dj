"""Mixxx bridge: MixxxBridge (real, virtual MIDI) and FakeMixxx (simulator).

Importing this package never imports rtmidi; MixxxBridge does so only when it opens ports.
"""
from .bridge import MixxxBridge
from .fake import FakeMixxx, FakeTrack

__all__ = ["MixxxBridge", "FakeMixxx", "FakeTrack"]
