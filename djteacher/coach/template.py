"""Deterministic, offline coach. Says only what the report says.

Step ids come from the scorers, so priority is decided by keywords with a default
bucket. Step labels read as successes, so a failed one is always phrased as a goal
that was not met.
"""
from __future__ import annotations

import re
from typing import Optional

from .. import catalog
from ..contracts import DrillCard, StepResult, TransitionReport
from ..mastery import UNLOCK_THRESHOLD, LearnerProfile
from .verifier import unit_for_key, verify

# Lower is more important: timing/phrase, then beatmatch, then bass/levels.
# Bass and level words are tested first: "b_low_cut_on_entry" is about bass, not timing.
_BASS_LEVELS = r"bass|low|boost|overlap|clip|vu|loudness|gain|meter"
_TIMING = (r"phrase|start|enter|entry|downbeat|boundary|timing|cut|bar|press|play|open|close|one|"
           r"launch|exit|cue|count|rise|fall|length|sweep|echo|loop|intro|trigger|finished|repeat|crossfader")
_BEATMATCH = r"beatmatch|tempo|phase|drift|nudge|lock|match|recover"
_UNIT_TEXT = {"ms": "ms", "pct": "%", "bars": "bars", "beats": "beats", "s": "s",
              "db": "dB", "bpm": "BPM", "lu": "LU", "count": "times"}


def _priority(step: StepResult) -> int:
    words = re.sub(r"[_:]", " ", step.step_id.lower())
    for rank, pattern in ((3, _BASS_LEVELS), (1, _TIMING), (2, _BEATMATCH)):
        if re.search(rf"\b(?:{pattern})", words):
            return rank
    return 4


def _cite(steps: list[StepResult], report: TransitionReport) -> str:
    ids = [e for s in steps for e in s.event_ids if e in report.event_ids]
    ids = list(dict.fromkeys(ids))[:3]
    return f" [{', '.join(ids)}]" if ids else ""


def _measured(step: StepResult) -> str:
    out: list[str] = []
    for key, value in step.measured.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if "index" in key:          # grid positions mean little to a learner
            continue
        unit = unit_for_key(key)
        words = key.split("_")
        # A singular "bar"/"beat" key is a position, so no unit is printed after it.
        if words[-1] in ("bar", "beat") or "in" in words[1:]:
            unit = None
        if unit:
            drop = next((i for i in range(len(words) - 1, -1, -1)
                         if unit_for_key(words[i]) == unit), None)
            if drop is not None:
                words = words[:drop] + words[drop + 1:]
        name = " ".join(words)
        if words and words[0] == "offset" and value != 0:   # contract: negative = early
            out.append(f"{abs(round(value, 2)):g} {_UNIT_TEXT[unit] if unit else ''} "
                       f"{'late' if value > 0 else 'early'}".replace("  ", " "))
            continue
        out.append(f"{name} {round(value, 2):g}" + (f" {_UNIT_TEXT[unit]}" if unit else ""))
    return ", ".join(out[:3])


def _grid_flag(report: TransitionReport) -> bool:
    return (report.grid_confidence == "unreliable"
            or any(v.startswith("grid_unreliable") for v in report.validity))


def _failure(step: StepResult, report: TransitionReport) -> str:
    """Most detailed wording of a failed step that still passes the verifier."""
    head = f'Work on this first: the goal "{step.label}" was not met{_cite([step], report)}'
    measured = _measured(step)
    options = []
    if measured:
        options.append(f"{head}; measured {measured}, target {step.target}.")
    options += [f"{head}; target {step.target}.", f"{head}.",
                f"Work on this first: one step was not met{_cite([step], report)}."]
    return next((o for o in options if verify(o, report)[0]), options[-1])


def _one_thing(report: TransitionReport, profile: LearnerProfile) -> str:
    repeat = sorted(((profile.recurring_errors.get(s.step_id, 0), s) for s in report.steps),
                    key=lambda x: -x[0])
    if repeat and repeat[0][0] > 0:
        return f'One thing to work on next: keep "{repeat[0][1].label}" consistent.'
    card = next_drill_suggestion(profile)
    if card is None:
        return "One thing to work on next: a recorded full run-through."
    return f"One thing to work on next: drill {card.id}."


def template_coach(report: TransitionReport, profile: LearnerProfile) -> str:
    failed = sorted((s for s in report.steps if s.status == "fail"), key=_priority)
    passed = [s for s in report.steps if s.status == "pass"]
    unseen = [s for s in report.steps if s.status == "not_observed"]
    grid = _grid_flag(report)
    # Only mention a missing anchor when it actually stopped a step from being scored.
    no_anchor = any(v.startswith("no_anchor") for v in report.validity) and any(
        "anchor" in (s.note or "").lower() for s in report.steps if s.status == "not_observed")
    sentences: list[str] = []

    if grid:
        sentences.append("The beatgrid is flagged unreliable, so check the grid "
                         "before blaming your timing.")
        failed = [s for s in failed if _priority(s) > 2]
    elif no_anchor:
        sentences.append("There is no verified downbeat anchor, so bar and phrase "
                         "scoring is not available for that track.")

    if failed:
        sentences.append(_failure(failed[0], report))
        if unseen:
            sentences.append(_unseen(unseen, report))
    elif passed and not any(s.status == "fail" for s in report.steps):
        names = "; ".join(f'"{s.label}"' for s in passed[:3])
        more = " and the other checked steps" if len(passed) > 3 else ""
        summary = f"Passed: {names}{more}{_cite(passed, report)}."
        if unseen and sentences:   # keep room for the one thing to work on
            note = _unseen(unseen, report)
            sentences.append(f"{summary[:-1]}; {note[0].lower()}{note[1:]}")
        else:
            sentences.append(summary)
            if unseen:
                sentences.append(_unseen(unseen, report))
        sentences.append(_one_thing(report, profile))
    elif not passed and not any(s.status == "fail" for s in report.steps):
        reason = next((s.note for s in unseen if s.note), "")
        text = "Nothing was scored on this attempt, so it counts as neither a pass nor a fail"
        full = f"{text}: {reason.rstrip('.')}." if reason else f"{text}."
        sentences.append(full if verify(full, report)[0] else f"{text}.")

    text = " ".join(sentences[:3])
    if not verify(text, report)[0]:
        text = "See the step results for this attempt; no summary could be checked against them."
    return text


def _unseen(unseen: list[StepResult], report: TransitionReport) -> str:
    s = unseen[0]
    why = f" ({s.note.rstrip('.')})" if s.note else " (no reason recorded)"
    text = f'Not observed: the check "{s.label}"{why}.'
    return text if verify(text, report)[0] else "Some checks were not observed."


def candidate_drills(profile: LearnerProfile, lesson: str) -> list[DrillCard]:
    return [c for c in catalog.query(lesson=lesson)
            if c.scorer and c.id not in catalog.HARDWARE_GATED]


def next_drill_suggestion(profile: LearnerProfile,
                          lessons: Optional[tuple[str, ...]] = None) -> Optional[DrillCard]:
    """First unlocked, unmastered lesson in order; in it, the least practised drill
    that exercises an unmastered skill. L0 is a standing check, never suggested."""
    for lesson in lessons or ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "SB"):
        if not profile.lesson_unlocked(lesson):
            continue
        open_cards = [c for c in candidate_drills(profile, lesson)
                      if any(profile.p_known(s) < UNLOCK_THRESHOLD for s in c.skills)]
        if open_cards:
            return min(open_cards, key=lambda c: profile.attempts(c.id))
    if lessons is None and profile.lesson_unlocked("L11"):
        return catalog.get("L11.D18")
    return None
