"""Deterministic AI DJ planner (no LLM, no network, numpy only)."""
from __future__ import annotations

from typing import Any, Optional

from ..contracts import BlockSpec, SetPlan, TrackFeatures, TransitionPlan
from . import setplan, transition
from .features import load_features
from .setplan import party_blocks, wedding_blocks

__all__ = ["Planner", "load_features", "party_blocks", "wedding_blocks"]


class Planner:
    """Implements contracts.PlannerAPI."""

    def compat(self, a: TrackFeatures, b: TrackFeatures, technique: str) -> float:
        return transition.compat(a, b, technique)

    def plan_transition(self, a: TrackFeatures, b: TrackFeatures,
                        a_earliest_out_s: float = 0.0, entry_s: float = 0.0) -> TransitionPlan:
        """entry_s (extra to PlannerAPI): no step, load included, is scheduled before this time in A."""
        return transition.plan_transition(a, b, a_earliest_out_s, entry_s)

    def plan_set(self, tracks: list[TrackFeatures], blocks: list[BlockSpec],
                 start_hash: Optional[str] = None, allow_repeats: bool = False) -> SetPlan:
        return setplan.plan_set(tracks, blocks, start_hash, allow_repeats)

    def replan_next(self, played: list[str], current: TrackFeatures, pool: list[TrackFeatures],
                    plan: SetPlan, nudge: int = 0, request: Optional[dict[str, Any]] = None,
                    now_s: float = 0.0) -> SetPlan:
        """now_s (extra to PlannerAPI): playhead in `current`; pass it for live requests and nudges."""
        return setplan.replan_next(played, current, pool, plan, nudge, request, now_s=now_s)
