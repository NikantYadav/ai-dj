"""Closed drill catalogue. Every card traces to reports/AI DJ teacher with Mixxx.md."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from ..contracts import DrillCard

_PATH = Path(__file__).with_name("drills.json")

# Skill ids used by BKT.
SKILLS = (
    "levels", "counting", "cue_prep", "phrase_entry", "fade", "cut", "bass_swap",
    "tempo_match", "phase_lock", "filter", "echo", "loop", "fx_spinback",
    "harmonic", "selection",
)
# Lesson order. SB is the parallel beatmatching strand, not a gate.
LESSON_ORDER = ("L0", "L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10", "L11", "SB", "OPT")
# The report: a standing check inside every later lesson, not a separate exercise.
STANDING_CHECK_LESSONS = frozenset({"L0"})
# Variants the report says cannot be taught until something is verified on hardware.
HARDWARE_GATED = frozenset({"L6.D11.DDJT"})

_GENRES = {
    "edm": "edm", "electronic": "edm",
    "bollywood": "bollywood", "punjabi": "bollywood", "romantic pop": "bollywood",
}


@lru_cache(maxsize=1)
def _cards() -> tuple[DrillCard, ...]:
    data = json.loads(_PATH.read_text(encoding="utf-8"))
    return tuple(DrillCard(**c) for c in data["cards"])


def load_catalog() -> dict[str, DrillCard]:
    return {c.id: c for c in _cards()}


def get(drill_id: str) -> DrillCard:
    """Raises KeyError for an id that is not catalogued."""
    return load_catalog()[drill_id]


def query(lesson: Optional[str] = None, genre: Optional[str] = None,
          skill: Optional[str] = None) -> list[DrillCard]:
    """Filter cards. `genre` selects cards that have a rep for that genre."""
    out = list(_cards())
    if lesson is not None:
        out = [c for c in out if c.lesson == lesson]
    if genre is not None:
        key = _GENRES.get(genre.lower())
        out = [c for c in out if key in c.reps]
    if skill is not None:
        out = [c for c in out if skill in c.skills]
    return out
