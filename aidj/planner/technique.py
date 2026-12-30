"""The decision table as intersecting constraints: every matching row narrows what is allowed.

Both compat() and plan_transition() use constraints(), so they cannot disagree.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..contracts import TrackFeatures
from . import rules
from .rules import POP, th
from .timeline import beat_s, bpb

ALL = ("bass_swap_blend", "short_blend", "cut", "echo_out", "filter_out")
BLENDS = ("bass_swap_blend", "short_blend")


@dataclass
class Constraints:
    allowed: set[str]
    max_overlap_bars: int
    sync: bool                                  # may B be tempo-synced to A?
    stretch_pct: float
    preference: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)


def intro_bars(t: TrackFeatures) -> int:
    """Beat-only bars at the start that are safe to blend over: they stop at the first chorus/drop
    (an instrumental track is "beat-only" throughout, but its drop is not an intro)."""
    seconds = t.intro_beat_only_s
    drops = [s.start_s for s in t.sections if s.label == "chorus"]
    if drops and t.downbeats_s:
        seconds = min(seconds, max(0.0, drops[0] - t.downbeats_s[0]))
    return int(round(seconds / (beat_s(t) * bpb(t))))


def outro_bars(t: TrackFeatures) -> int:
    seconds = t.outro_beat_only_s
    drops = [s.end_s for s in t.sections if s.label == "chorus"]
    if drops:
        seconds = min(seconds, max(0.0, t.duration_s - drops[-1]))
    return int(round(seconds / (beat_s(t) * bpb(t))))


def constraints(a: TrackFeatures, b: TrackFeatures) -> Constraints:
    allowed, cap, fired = set(ALL), 32, []
    _, stretch = rules.tempo_relation(a.bpm, b.bpm)
    s = abs(stretch)
    min_intro = th("beat_only_min_bars")
    vocal_b = rules.has_vocals(b)
    limit = th("stretch_vocal_pct") if vocal_b else th("stretch_ride_pct")
    sync = True

    def narrow(rule: str, keep=ALL, bars: int = 32) -> None:
        nonlocal allowed, cap
        allowed &= set(keep)
        cap = min(cap, bars)
        fired.append(rule)

    if not (a.grid_reliable and b.grid_reliable) or not (mixxx_grid_ok(a) and mixxx_grid_ok(b)):
        narrow("grid_unreliable", ("cut", "echo_out"), 0)
        sync = False
    if bpb(a) != bpb(b):
        narrow("meter_mismatch", ("cut", "echo_out"), 0)
        sync = False
    if rules.is_halftime(a, b):
        narrow("halftime", ("cut", "short_blend"), 2)
    if s > th("stretch_max_pct"):
        narrow("stretch_over_8", ("cut", "echo_out"), 0)
        sync = False
    elif s > limit:
        narrow("stretch_needs_ride", ("cut", "echo_out") if "grid_unreliable" in fired else ("cut",), 0)
        sync = False
    if rules.key_relation(a, b) == "clash":
        narrow("key_clash", ("short_blend", "cut", "echo_out", "filter_out"), 2)
    elif rules.key_relation(a, b) == "unknown":
        cap = min(cap, 8)
    pop_no_intro = b.category in POP and intro_bars(b) < min_intro
    if pop_no_intro:
        narrow("pop_no_beat_only_intro", ("cut", "short_blend", "echo_out", "filter_out"), 2)
    # A long blend needs a real beat-only intro on B (8-bar swap: B's vocal must stay out).
    if intro_bars(b) < 8 or cap < 8:
        allowed.discard("bass_swap_blend")
    # A short blend must end before B's vocal entry, so B needs at least 2 instrumental bars.
    # At 2:1 (B at half A's beat rate) the shortest bar-aligned short blend is 3 bars.
    halved = rules.tempo_relation(a.bpm, b.bpm)[0] == 2.0
    if intro_bars(b) < 2 or (halved and min(cap, intro_bars(b)) < 3):
        allowed.discard("short_blend")

    delta = b.energy_level - a.energy_level
    jump = ["cut", "echo_out"] if delta >= -1 else ["echo_out", "cut"]
    long_electronic = (a.category == b.category == "electronic"
                       and intro_bars(b) >= 16 and outro_bars(a) >= 16)
    if "stretch_over_8" in fired:
        order = ["echo_out", "cut"]
    elif long_electronic:
        order = ["bass_swap_blend", "short_blend", *jump, "filter_out"]
        fired.append("electronic_long_blend")
    elif pop_no_intro or rules.is_halftime(a, b):
        order = ["cut", "short_blend", "echo_out", "filter_out"] if delta >= -1 else [
            "short_blend", "echo_out", "cut", "filter_out"]
    elif "key_clash" in fired:
        order = (["short_blend", "cut", "filter_out", "echo_out"] if delta > -2
                 else ["filter_out", "echo_out", "short_blend", "cut"])
    else:
        order = ["bass_swap_blend", "short_blend", *jump, "filter_out"]
    preference = [t for t in order if t in allowed] or ["cut"]
    return Constraints(allowed or {"cut"}, cap, sync, stretch, preference, fired)


def overlap_options(technique: str, con: Constraints, a: TrackFeatures, b: TrackFeatures) -> list[tuple[int, int]]:
    """(lead, tail) in A beats, longest first. B starts `lead` beats before the anchor; A is gone
    `tail` beats after it. Non-blends have no overlap; filter_out uses lead=0, tail=sweep length."""
    bar = bpb(a)
    k, _ = rules.tempo_relation(a.bpm, b.bpm)
    if technique == "bass_swap_blend":
        room = min(intro_bars(b), outro_bars(a)) if a.category == b.category == "electronic" else 0
        totals = [n for n in (32, 24, 16) if n <= min(room, con.max_overlap_bars)] + [8]
        return [((n - 4) * bar, 4 * bar) for n in totals if n <= con.max_overlap_bars]
    if technique == "short_blend":
        opts = [(2, 2), (2, 1), (1, 1)]
        out = []
        for lead, tail in opts:
            if lead + tail > min(con.max_overlap_bars, max(2, intro_bars(b))):
                continue
            # keep B's entry bar-aligned when B runs at half A's beat rate
            if k == 2.0 and lead % 2:
                lead += 1
                if lead + tail > min(con.max_overlap_bars, intro_bars(b)):
                    continue
            out.append((lead * bar, tail * bar))
        return list(dict.fromkeys(out))
    if technique == "filter_out":
        return [(0, 8 * bar), (0, 4 * bar)]
    return [(0, 0)]


def mixxx_grid_ok(t) -> bool:
    """Mixxx sync/quantize use MIXXX's grid. If analysis found that grid off-phase
    (tag mixxx_grid_offbeat) or drifting (>20 ms), a synced blend would misalign:
    restrict to cut/echo. A track with no Mixxx grid yet counts as ok (analysed on load)."""
    if "mixxx_grid_offbeat" in t.tags:
        return False
    for tag in t.tags:
        if tag.startswith("mixxx_grid_drift_ms:"):
            try:
                return float(tag.split(":", 1)[1]) <= 20.0
            except ValueError:
                return True
    return True
