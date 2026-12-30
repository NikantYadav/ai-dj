"""Cue selection: where to leave A and where to enter B."""
from __future__ import annotations

from typing import Optional

from ..contracts import TrackFeatures
from .rules import th
from .technique import BLENDS, outro_bars
from .templates import Draft, b_beats_per_a_beat, b_position, lead_beats, room_beats
from .timeline import (EPS, beat_s, bpb, first_strong_downbeat, last_hook_end, mid_vocal,
                       nearest_downbeat, phrase_points, time_at, vocal_at)


def vocal_overlap_s(d: Draft, a: TrackFeatures, b: TrackFeatures) -> float:
    """Seconds during which both singers are audible (sampled per beat)."""
    if d.technique not in BLENDS:
        return 0.0
    ratio = b_beats_per_a_beat(a, b, d.sync)
    position = b_position(d, a, b)
    total = 0.0
    for i in range(-d.lead, d.tail):
        ta = time_at(a, d.a_out_s, i + 0.5)
        tb = time_at(b, position, (i + d.lead + 0.5) * ratio)
        if vocal_at(a, ta) and vocal_at(b, tb):
            total += beat_s(a)
    return total


def fits(d: Draft, a: TrackFeatures, a_earliest: float, entry_s: float = 0.0) -> bool:
    """Is there audio in A for every step, and is the anchor late enough?"""
    if d.a_out_s < a_earliest - EPS:
        return False
    if time_at(a, d.a_out_s, -lead_beats(d)) < entry_s - EPS:
        return False
    return time_at(a, d.a_out_s, room_beats(d.technique, d.tail)) <= a.duration_s + EPS


def b_entry(d: Draft, a: TrackFeatures, b: TrackFeatures) -> Optional[float]:
    """b_in_s for this technique: B's first strong downbeat, plus the lead for blends.
    (Cutting into a chorus happens in the checker's intro-stuck repair.)"""
    start = first_strong_downbeat(b)
    if d.technique not in BLENDS:
        return start
    b_in = nearest_downbeat(b, time_at(b, start, d.lead * b_beats_per_a_beat(a, b, d.sync)))
    return b_in if b_position(d.with_(b_in_s=b_in), a, b) >= -EPS and b_in < b.duration_s else None


def anchor_candidates(d: Draft, a: TrackFeatures, a_earliest: float, entry_s: float) -> list[tuple[float, str]]:
    """Legal anchors, best first. Falls back to weaker rules, saying so in the reason."""
    points = [p for p in phrase_points(a) if fits(d.with_(a_out_s=p), a, a_earliest, entry_s)]
    hook = last_hook_end(a)
    ideal = max(hook, a_earliest)
    if d.technique == "bass_swap_blend" and outro_bars(a) > 0:
        # put the lead on the beat-only outro as far as it fits before the file ends
        outros = [s.start_s for s in a.sections if s.label == "outro"]
        outro = outros[-1] if outros else a.duration_s - outro_bars(a) * beat_s(a) * bpb(a)
        ideal = max(ideal, min(outro + d.lead * beat_s(a), a.duration_s - d.tail * beat_s(a)))
    clean = [p for p in points if not mid_vocal(a, p)]
    after = [p for p in clean if p >= hook - beat_s(a) / 2]
    if after:
        return [(p, "A phrase point after last chorus") for p in sorted(after, key=lambda p: (abs(p - ideal), p))]
    if clean:
        return [(p, "forced: before A's last chorus ends (no later room)")
                for p in sorted(clean, key=lambda p: -p)]
    if points:
        return [(p, "forced: phrase point inside a vocal line") for p in sorted(points, key=lambda p: abs(p - ideal))]
    downs = [x for x in a.downbeats_s if fits(d.with_(a_out_s=x), a, a_earliest, 0.0)]
    if downs:
        return [(downs[0], "forced: no phrase point left, first usable downbeat")]
    return []


def choose(technique: str, lead: int, tail: int, sync: bool, a: TrackFeatures, b: TrackFeatures,
           a_earliest: float = 0.0, entry_s: float = 0.0) -> Optional[Draft]:
    """Best Draft for one technique/overlap, or None if the tracks cannot fit it."""
    d = Draft(technique, lead, tail, 0.0, 0.0, sync)
    b_in = b_entry(d, a, b)
    if b_in is None:
        return None
    d = d.with_(b_in_s=b_in)
    cands = anchor_candidates(d, a, a_earliest, entry_s)
    if not cands:
        return None
    limit = th("vocal_collision_s")
    a_out, why = next(((p, w) for p, w in cands if vocal_overlap_s(d.with_(a_out_s=p), a, b) <= limit), cands[0])
    return d.with_(a_out_s=a_out, reason=f"{why}; B first downbeat" + (f" (+{lead} beats lead)" if technique in BLENDS else ""))


def emergency(a: TrackFeatures, b: TrackFeatures, sync: bool, a_earliest: float, entry_s: float = 0.0) -> Draft:
    """Last resort cut that always exists: the latest safe downbeat (end of A if need be)."""
    d = Draft("cut", 0, 0, 0.0, first_strong_downbeat(b), sync)
    # honour the step floor if at all possible; otherwise load/cue_b will be overdue
    cands = anchor_candidates(d, a, a_earliest, entry_s) or anchor_candidates(d, a, a_earliest, 0.0)
    if cands:
        return d.with_(a_out_s=cands[0][0], reason=f"safe cut: {cands[0][1]}")
    last = [x for x in a.downbeats_s if x <= a.duration_s - beat_s(a)]
    return d.with_(a_out_s=last[-1] if last else 0.0, reason="safe cut: last downbeat of A (too late otherwise)")
