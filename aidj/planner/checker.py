"""DJustify-style checker: mid-phrase cuts, vocal collisions, energy holes, intro-stuck entries.

Repairs are monotone (shorter overlap, banned technique, later entry), so they cannot oscillate.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..contracts import TrackFeatures
from . import cues
from .rules import th
from .technique import BLENDS, Constraints, overlap_options
from .templates import Draft, b_position
from .timeline import (EPS, bar_index, beat_index, beat_s, bpb, chorus_starts, hook_start_after, is_phrase_point,
                       last_hook_end, mean_energy, mid_vocal, phrase_points)


@dataclass
class Context:
    a: TrackFeatures
    b: TrackFeatures
    con: Constraints
    a_earliest: float = 0.0
    entry_s: float = 0.0
    banned: set = field(default_factory=set)


def _intro_gap_bars(d: Draft, ctx: Context) -> float:
    """Bars B still spends in its intro after the entry (blends: after the anchor)."""
    b = ctx.b
    hook = hook_start_after(b, d.b_in_s)
    if hook is None:
        return 0.0
    return (beat_index(b, hook) - beat_index(b, d.b_in_s)) / bpb(b)


def _energy_hole(d: Draft, ctx: Context) -> bool:
    a, b = ctx.a, ctx.b
    a_bar, b_bar = bar_index(a, d.a_out_s), bar_index(b, d.b_in_s)
    if d.technique in BLENDS:
        n = max(2, d.lead // bpb(a))
        low = th("low_energy_blend")
        return mean_energy(a, a_bar - n, n) < low and mean_energy(b, b_bar, 8) < low
    low = th("low_energy")
    return mean_energy(a, a_bar - 4, 4) < low and mean_energy(b, b_bar, 4) < low


def find_issues(d: Draft, ctx: Context) -> dict[str, str]:
    a, b = ctx.a, ctx.b
    issues = {}
    if not is_phrase_point(a, d.a_out_s) or mid_vocal(a, d.a_out_s):
        issues["mid_phrase"] = f"mid-phrase cut at {d.a_out_s:.1f}s"
    overlap = cues.vocal_overlap_s(d, a, b)
    if overlap > th("vocal_collision_s"):
        issues["vocal_collision"] = f"vocals collide for {overlap:.1f}s"
    if _energy_hole(d, ctx):
        issues["energy_hole"] = "both tracks low-energy across the transition"
    limit = th("intro_stuck_blend_bars") if d.technique in BLENDS else th("intro_stuck_bars")
    gap = _intro_gap_bars(d, ctx)
    if gap > limit:
        issues["intro_stuck"] = f"B stays in its intro for {gap:.0f} bars"
    return issues


def _rechoose(d: Draft, ctx: Context, technique: str, lead: int, tail: int) -> Draft | None:
    return cues.choose(technique, lead, tail, ctx.con.sync, ctx.a, ctx.b, ctx.a_earliest, ctx.entry_s)


def _jump(d: Draft, ctx: Context) -> Draft | None:
    """Switch to a no-overlap technique."""
    for technique in [t for t in ctx.con.preference if t not in BLENDS and t not in ctx.banned] + ["cut"]:
        for lead, tail in overlap_options(technique, ctx.con, ctx.a, ctx.b) or [(0, 0)]:
            new = _rechoose(d, ctx, technique, lead, tail)
            if new:
                return new
    return None


def _move_anchor(d: Draft, ctx: Context, ok) -> Draft | None:
    pts = [p for p in phrase_points(ctx.a)
           if cues.fits(d.with_(a_out_s=p), ctx.a, ctx.a_earliest, ctx.entry_s)
           and not mid_vocal(ctx.a, p) and ok(d.with_(a_out_s=p))]
    if not pts:
        return None
    hook = last_hook_end(ctx.a) - beat_s(ctx.a) / 2
    pts = [p for p in pts if p >= hook] or pts     # leave A before its last chorus only if forced
    return d.with_(a_out_s=min(pts, key=lambda p: abs(p - d.a_out_s)))


def repair(issue: str, d: Draft, ctx: Context) -> tuple[Draft, str]:
    a, b = ctx.a, ctx.b
    if issue == "mid_phrase":
        new = _move_anchor(d, ctx, lambda x: True)
        if new:
            early = " (forced: before A's last chorus ends)" if new.a_out_s < last_hook_end(a) - beat_s(a) / 2 else ""
            return new, f"moved anchor to phrase start {new.a_out_s:.1f}s{early}"
    elif issue == "vocal_collision":
        total = d.lead + d.tail
        for lead, tail in overlap_options(d.technique, ctx.con, a, b):
            if lead + tail < total:
                new = _rechoose(d, ctx, d.technique, lead, tail)
                if new:
                    return new, f"shortened overlap to {lead + tail} beats"
        ctx.banned.add(d.technique)
        if d.technique == "bass_swap_blend" and "short_blend" in ctx.con.allowed - ctx.banned:
            for lead, tail in overlap_options("short_blend", ctx.con, a, b):
                new = _rechoose(d, ctx, "short_blend", lead, tail)
                if new:
                    return new, "switched to short_blend"
        new = _jump(d, ctx)
        if new:
            return new, f"switched to {new.technique}"
    elif issue == "energy_hole":
        new = _move_anchor(d, ctx, lambda x: not _energy_hole(x, ctx))
        if new:
            return new, f"moved anchor to {new.a_out_s:.1f}s (more energy)"
        ctx.banned.add(d.technique)
        new = _jump(d, ctx)
        if new:
            hook = hook_start_after(b, new.b_in_s)
            if hook is not None and hook > new.b_in_s + EPS:
                new = new.with_(b_in_s=min(phrase_points(b), key=lambda p: abs(p - hook)))
            return new, f"switched to {new.technique} into B's hook"
    elif issue == "intro_stuck":
        limit = th("intro_stuck_blend_bars") if d.technique in BLENDS else th("intro_stuck_bars")
        hook = hook_start_after(b, d.b_in_s)
        # cut straight into the chorus if there is one, else the earliest later phrase start
        # that leaves at most `limit` bars of intro
        into = [c for c in chorus_starts(b) if c > d.b_in_s + EPS] if d.technique not in BLENDS else []
        for p in into[:1] + phrase_points(b):
            if p > d.b_in_s + EPS and (beat_index(b, hook) - beat_index(b, p)) / bpb(b) <= limit:
                new = d.with_(b_in_s=p)
                if b_position(new, a, b) >= -EPS:
                    return new, f"moved B entry later to {p:.1f}s"
    return d, f"no repair for {issue}"


def check_and_repair(d: Draft, ctx: Context) -> tuple[Draft, list[str], bool]:
    """Returns (draft, findings and repairs, valid)."""
    log: list[str] = []
    for rnd in range(1, int(th("repair_rounds")) + 1):
        issues = find_issues(d, ctx)
        if not issues:
            return d, log, True
        for name in list(issues):
            current = find_issues(d, ctx)     # an earlier repair may have fixed or changed it
            if name not in current:
                continue
            old = d
            d, action = repair(name, d, ctx)
            if d != old and d.reason == old.reason:
                d = d.with_(reason=f"{d.reason}; checker: {action}")
            log.append(f"round {rnd}: {current[name]} -> {action}")
    left = find_issues(d, ctx)
    log += [f"unresolved: {v}" for v in left.values()]
    return d, log, not left


