"""Bayesian Knowledge Tracing per skill, and the persisted learner profile.

The BKT parameters are DEFAULTS TO TUNE, not fitted values. Note that the update is
applied once per observed step, so a single attempt with several passing steps can
move a skill past the unlock threshold (with these defaults, about five passes).
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from . import catalog
from .contracts import AttemptResult

from .paths import PROFILE as DEFAULT_PATH  # noqa: E402

UNLOCK_THRESHOLD = 0.95    # report: threshold conventional in BKT tutors
CUE_FADE_THRESHOLD = 0.7   # report: a design choice to A/B test, not a rule

# Lower-is-better metrics kept as personal bests.
# Standing checks the scorers add to every attempt: evidence about levels only.
LEVEL_STEPS = frozenset({"no_clipping", "handoff_vu_jump", "loudness_lu"})
# Housekeeping steps that say nothing about a skill.
NON_SKILL_STEPS = frozenset({"recorded"})

BEST_METRICS = ("phase_error_ms_p50", "phase_error_ms_p95", "tempo_error_pct")

# A design choice, not from a source: a theory lesson unlocks once the best quiz score on
# every prerequisite lesson is at least 80%.
THEORY_PASS_SCORE = 0.8
QUIZ_HISTORY_LIMIT = 200

# Hold around load() -> change -> save() when threads of one process share the profile.
PROFILE_LOCK = threading.RLock()


@dataclass
class BKTParams:
    p_init: float = 0.1
    p_transit: float = 0.05
    p_slip: float = 0.1
    p_guess: float = 0.3


def bkt_step(p: float, correct: bool, params: BKTParams) -> float:
    """Bayes update on one observation, then the learning transition."""
    if correct:
        a, b = p * (1 - params.p_slip), (1 - p) * params.p_guess
    else:
        a, b = p * params.p_slip, (1 - p) * (1 - params.p_guess)
    posterior = a / (a + b) if a + b else p
    return posterior + (1 - posterior) * params.p_transit


@dataclass
class LearnerProfile:
    skills: dict[str, float] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)
    recurring_errors: dict[str, int] = field(default_factory=dict)   # step_id -> fail count
    personal_bests: dict[str, float] = field(default_factory=dict)
    current_exercise: Optional[str] = None
    unlocked: list[str] = field(default_factory=list)   # sticky: never re-locked
    params: BKTParams = field(default_factory=BKTParams)
    # theory: lesson id -> {best_score (0..1), attempts, last_date}
    theory_quiz_results: dict[str, dict[str, Any]] = field(default_factory=dict)
    theory_quiz_history: list[dict[str, Any]] = field(default_factory=list)
    lessons_read: list[str] = field(default_factory=list)
    path: Optional[str] = None   # not serialised

    # ----- persistence
    @classmethod
    def load(cls, path: Optional[os.PathLike | str] = None) -> "LearnerProfile":
        p = Path(path) if path else DEFAULT_PATH
        if not p.exists():
            return cls(path=str(p))
        d = json.loads(p.read_text(encoding="utf-8"))
        d["params"] = BKTParams(**d.get("params", {}))
        return cls(**d, path=str(p))

    def save(self, path: Optional[os.PathLike | str] = None) -> Path:
        p = Path(path or self.path or DEFAULT_PATH)
        p.parent.mkdir(parents=True, exist_ok=True)
        d = asdict(self)
        d.pop("path")
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(d, indent=2), encoding="utf-8")
        os.replace(tmp, p)
        return p

    # ----- BKT
    def p_known(self, skill: str) -> float:
        return self.skills.get(skill, self.params.p_init)

    def update(self, skill: str, correct: bool) -> float:
        self.skills[skill] = bkt_step(self.p_known(skill), correct, self.params)
        return self.skills[skill]

    def record(self, result: AttemptResult) -> None:
        """Fold one attempt into the profile. Re-recording an attempt_id is ignored.
        not_observed steps are not evidence either way."""
        if any(h["attempt_id"] == result.attempt_id for h in self.history):
            return
        self._remember_unlocks()   # before this attempt can lower a shared skill
        card = catalog.load_catalog().get(result.drill_id)
        for step in result.steps:
            if step.status == "not_observed":
                continue
            ok = step.status == "pass"
            if not ok:
                self.recurring_errors[step.step_id] = self.recurring_errors.get(step.step_id, 0) + 1
            if card is None or step.step_id in NON_SKILL_STEPS:
                continue
            for skill in ["levels"] if step.step_id in LEVEL_STEPS else card.skills:
                self.update(skill, ok)
        metrics = {k: result.metrics[k] for k in BEST_METRICS
                   if isinstance(result.metrics.get(k), (int, float))}
        if any(v in ("sync_enabled", "quantize_on") or v.startswith("grid_unreliable")
               for v in result.validity):
            metrics = {}   # not the learner's own timing
        for k, v in metrics.items():
            v = abs(v)
            self.personal_bests[k] = min(v, self.personal_bests.get(k, v))
        self.history.append({"drill_id": result.drill_id, "attempt_id": result.attempt_id,
                             "passed": result.passed, "metrics": metrics})
        self._remember_unlocks()

    # ----- theory
    def mark_read(self, lesson_id: str) -> None:
        if lesson_id not in self.lessons_read:
            self.lessons_read.append(lesson_id)

    def record_quiz(self, lesson_id: str, skills: list[str], correct: list[bool],
                    date: Optional[str] = None) -> None:
        """One BKT observation per question on each of the lesson's skills. Retakes count
        too, so a retake right after seeing the answers raises the estimate."""
        if not correct:
            return
        for ok in correct:
            for skill in skills:
                self.update(skill, ok)
        date = date or time.strftime("%Y-%m-%d")
        score = sum(correct) / len(correct)
        old = self.theory_quiz_results.get(lesson_id, {})
        self.theory_quiz_results[lesson_id] = {
            "best_score": max(score, old.get("best_score", 0.0)),
            "attempts": old.get("attempts", 0) + 1, "last_date": date}
        self.theory_quiz_history.append({"lesson_id": lesson_id, "score": sum(correct),
                                         "total": len(correct), "date": date})
        del self.theory_quiz_history[:-QUIZ_HISTORY_LIMIT]

    def best_score(self, lesson_id: str) -> Optional[float]:
        result = self.theory_quiz_results.get(lesson_id)
        return result["best_score"] if result else None

    def theory_passed(self, lesson_id: str) -> bool:
        return (self.best_score(lesson_id) or 0.0) >= THEORY_PASS_SCORE

    def theory_unlocked(self, lesson: dict[str, Any]) -> bool:
        return all(self.theory_passed(p) for p in lesson.get("prerequisites", []))

    def next_theory_lesson(self, tracks: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
        """The first unlocked, unpassed lesson: core first, then whichever parallel track
        has fewer passed lessons (ties go to the earlier track)."""
        open_ones, passed = {}, {}
        for track in tracks:
            passed[track["id"]] = sum(self.theory_passed(l["id"]) for l in track["lessons"])
            first = next((l for l in track["lessons"]
                          if self.theory_unlocked(l) and not self.theory_passed(l["id"])), None)
            if first:
                open_ones[track["id"]] = first
        if "core" in open_ones:
            return open_ones["core"]
        if not open_ones:
            return None
        return open_ones[min(open_ones, key=lambda t: passed[t])]

    def attempts(self, drill_id: str) -> int:
        return sum(1 for h in self.history if h["drill_id"] == drill_id)

    # ----- gating and scaffolding
    def lesson_skills(self, lesson: str) -> set[str]:
        """Skills that can actually be observed in a lesson (cards with a scorer)."""
        return {s for c in catalog.query(lesson=lesson) if c.scorer for s in c.skills}

    def lesson_mastered(self, lesson: str) -> bool:
        return all(self.p_known(s) >= UNLOCK_THRESHOLD for s in self.lesson_skills(lesson))

    def lesson_unlocked(self, lesson: str) -> bool:
        """All prerequisite lessons mastered, now or at an earlier attempt.
        Standing checks never gate."""
        if lesson in self.unlocked:
            return True
        prereqs = {p for c in catalog.query(lesson=lesson) for p in c.prerequisites}
        return all(self.lesson_mastered(p) for p in prereqs - catalog.STANDING_CHECK_LESSONS)

    def _remember_unlocks(self) -> None:
        for lesson in catalog.LESSON_ORDER:
            if lesson not in self.unlocked and self.lesson_unlocked(lesson):
                self.unlocked.append(lesson)

    def should_fade_cues(self, skill: str) -> bool:
        """Suggest fading live cues (design choice to A/B test)."""
        return self.p_known(skill) > CUE_FADE_THRESHOLD
