"""Thin layer over djteacher.coach: model lists, status, plan and ask."""
from __future__ import annotations

import inspect
from typing import Any, Optional

from .. import coach
from ..contracts import TransitionReport
from ..engine import Settings
from ..mastery import LearnerProfile

_FALLBACK_MODELS = [{"id": "haiku", "label": "Haiku (fast)"},
                    {"id": "sonnet", "label": "Sonnet"},
                    {"id": "opus", "label": "Opus"}]
_FALLBACK_EFFORTS = ["", "low", "medium", "high", "xhigh", "max"]


def _claude_code() -> Any:
    try:
        from ..coach import claude_code
    except ImportError:
        return None
    return claude_code


def models() -> list[dict[str, str]]:
    cc = _claude_code()
    return list(cc.MODELS) if cc else list(_FALLBACK_MODELS)


def model_ids() -> list[str]:
    return [m["id"] if isinstance(m, dict) else m for m in models()]


def efforts() -> list[str]:
    cc = _claude_code()
    out = list(cc.EFFORTS) if cc else list(_FALLBACK_EFFORTS)
    return out if "" in out else ["", *out]   # "" = Claude Code's default


def status() -> dict[str, Any]:
    cc = _claude_code()
    if cc is None:
        return {"available": False, "binary": None, "version": None,
                "error": "the Claude Code coach is not installed"}
    try:
        return dict(cc.status())
    except Exception as exc:
        return {"available": False, "binary": None, "version": None, "error": str(exc)}


def plan(profile: LearnerProfile, settings: Settings) -> dict[str, Any]:
    fn = coach.plan_next_session
    if "backend" in inspect.signature(fn).parameters:
        return fn(profile, backend=settings.coach_backend, model=settings.plan_model,
                  effort=settings.effort or None)
    return fn(profile, use_llm=settings.coach_backend == "claude_code")


def ask(question: str, profile: LearnerProfile, settings: Settings,
        report: Optional[TransitionReport], drill_id: Optional[str],
        lesson_id: Optional[str] = None) -> dict[str, Any]:
    fn = getattr(coach, "ask_coach", None)
    if fn is None:
        return {"text": "Asking the coach needs the Claude Code backend, which is not installed.",
                "cited_cards": [], "cited_lessons": [], "source": "template", "verified": False,
                "problems": ["ask_coach is not available"]}
    return fn(question, profile, report=report, drill_id=drill_id, lesson_id=lesson_id,
              backend=settings.coach_backend, model=settings.plan_model,
              effort=settings.effort or None)
