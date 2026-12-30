"""compat() and plan_transition()."""
from __future__ import annotations

from ..contracts import CueChoice, TrackFeatures, TransitionPlan
from . import checker, cues, rules
from .technique import BLENDS, constraints, overlap_options
from .templates import compile_steps


def compat(a: TrackFeatures, b: TrackFeatures, technique: str) -> float:
    """[0, 1]; 0 = the decision table rules the technique out for this pair."""
    if technique not in constraints(a, b).allowed:
        return 0.0
    return rules.weighted_score(a, b, technique)


def plan_transition(a: TrackFeatures, b: TrackFeatures, a_earliest_out_s: float = 0.0,
                    entry_s: float = 0.0) -> TransitionPlan:
    """entry_s: time in A before which no step (load included) may be scheduled."""
    con = constraints(a, b)
    ctx = checker.Context(a, b, con, a_earliest_out_s, entry_s)
    draft = None
    weak = None
    for technique in con.preference:
        for lead, tail in overlap_options(technique, con, a, b):
            d = cues.choose(technique, lead, tail, con.sync, a, b, a_earliest_out_s, entry_s)
            if d is None:
                continue
            if "forced" not in d.reason and cues.vocal_overlap_s(d, a, b) <= rules.th("vocal_collision_s"):
                draft = d
                break
            weak = weak or d
        if draft:
            break
    draft = draft or weak
    checks = [f"rule: {r}" for r in con.rules]
    valid = False
    if draft:
        draft, log, valid = checker.check_and_repair(draft, ctx)
        checks += log
    else:
        checks.append("no technique fits the remaining audio")
    if not valid:
        draft = cues.emergency(a, b, con.sync, a_earliest_out_s, entry_s)
        checks.append("fallback: safe cut")
    if "forced" in draft.reason:
        checks.append(draft.reason.split(";")[0])
    overlap = draft.lead + draft.tail if draft.technique in BLENDS else 0
    return TransitionPlan(
        a_hash=a.content_hash, b_hash=b.content_hash, technique=draft.technique,
        cue=CueChoice(a_out_s=draft.a_out_s, b_in_s=draft.b_in_s, reason=draft.reason),
        overlap_beats=overlap, tempo_policy="sync" if draft.sync else "no_sync",
        steps=compile_steps(draft, a, b),
        score=compat(a, b, draft.technique) or rules.weighted_score(a, b, "cut"),
        checks=checks, fallback_only=not valid,
    )
