"""Block skeletons, greedy + simulated-annealing ordering, and receding-horizon replanning."""
from __future__ import annotations

import math
import random
from typing import Any, Optional

from ..contracts import BlockSpec, SetPlan, SetSlot, TrackFeatures
from . import rules
from .technique import constraints
from .timeline import last_hook_end, time_at
from .transition import plan_transition


def party_blocks(minutes: float = 120.0) -> list[BlockSpec]:
    shape = [("warmup", 0.20, 3, 5, {"category": ["bollywood", "romantic_pop"]}),
             ("bollywood_peak", 0.25, 6, 8, {"category": ["bollywood"]}),
             ("punjabi_peak", 0.25, 7, 9, {"category": ["punjabi"]}),
             ("romantic", 0.10, 5, 3, {"category": ["romantic_pop", "bollywood"]}),
             ("final_peak", 0.20, 7, 10, {"category": ["punjabi", "bollywood", "electronic"]})]
    return [BlockSpec(n, round(minutes * f, 1), a, b, dict(flt)) for n, f, a, b, flt in shape]


def wedding_blocks(minutes: float = 180.0) -> list[BlockSpec]:
    shape = [("welcome_dinner", 0.25, 2, 4, {"category": ["romantic_pop", "bollywood", "other"]}),
             ("bollywood_warmup", 0.20, 4, 7, {"category": ["bollywood"]}),
             ("punjabi_peak", 0.25, 7, 9, {"category": ["punjabi"]}),
             ("romantic", 0.10, 4, 3, {"category": ["romantic_pop", "bollywood"]}),
             ("final_peak", 0.20, 8, 10, {"category": ["punjabi", "bollywood", "electronic"]})]
    return [BlockSpec(n, round(minutes * f, 1), a, b, dict(flt)) for n, f, a, b, flt in shape]


def matches(t: TrackFeatures, filters: dict[str, Any]) -> bool:
    def values(key: str) -> list:
        v = filters.get(key)
        return [] if v is None else ([v] if isinstance(v, (str, int)) else list(v))

    for key, attr in (("category", t.category), ("language", t.language)):
        if values(key) and attr not in values(key):
            return False
    if values("tags_any") and not set(values("tags_any")) & set(t.tags):
        return False
    if set(values("exclude_tags")) & set(t.tags) or t.content_hash in values("exclude_hashes"):
        return False
    lo, hi = filters.get("energy_min"), filters.get("energy_max")
    return (lo is None or t.energy_level >= lo) and (hi is None or t.energy_level <= hi)


def play_seconds(t: TrackFeatures) -> float:
    """Expected time on air: up to the exit after the last chorus."""
    fraction = min(0.95, max(0.45, last_hook_end(t) / t.duration_s))
    if t.category == "electronic":
        fraction = rules.weights()["set"]["default_play_fraction"]
    return fraction * t.duration_s


class _Scorer:
    """Cached pair scores (the preferred technique's compat)."""

    def __init__(self) -> None:
        self.cache: dict[tuple[str, str], float] = {}

    def __call__(self, a: TrackFeatures, b: TrackFeatures) -> float:
        key = (a.content_hash, b.content_hash)
        if key not in self.cache:
            self.cache[key] = rules.weighted_score(a, b, constraints(a, b).preference[0])
        return self.cache[key]


def _targets(block: BlockSpec, n: int) -> list[int]:
    if n == 1:
        return [round((block.energy_start + block.energy_end) / 2)]
    return [round(block.energy_start + (block.energy_end - block.energy_start) * i / (n - 1)) for i in range(n)]


def sequence_cost(seq: list[TrackFeatures], targets: list[int], score: _Scorer, gap: int) -> float:
    """Total cost of a play order. gap: minimum slots between repeats of one track."""
    w = rules.weights()["set"]
    cost = 0.0
    for i, t in enumerate(seq):
        cost += w["energy_weight"] * abs(t.energy_level - targets[i]) / 3.0
        if i:
            cost += 1.0 - score(seq[i - 1], t)
        for j in range(max(0, i - max(gap, w["artist_spacing"])), i):
            if seq[j].content_hash == t.content_hash:
                if i - j <= gap:
                    cost += w["repeat_penalty"]
            elif i - j < w["artist_spacing"] and rules.primary_artists(seq[j]) & rules.primary_artists(t):
                cost += w["artist_penalty"]
    return cost


def _anneal(seq: list[TrackFeatures], lo: int, hi: int, pool: list[TrackFeatures], targets: list[int],
            score: _Scorer, gap: int, repeats: bool, rng: random.Random) -> None:
    """Anneal seq[lo:hi] in place with swap, relocate, 2-opt, block move and replace."""
    w = rules.weights()["set"]
    if hi <= lo:
        return
    cost = sequence_cost(seq, targets, score, gap)
    best_cost, best = cost, seq[lo:hi]
    iterations = int(w["anneal_iterations"])
    for step in range(iterations):
        temp = w["anneal_t_start"] * (w["anneal_t_end"] / w["anneal_t_start"]) ** (step / iterations)
        part = seq[lo:hi]
        n = len(part)
        move = rng.randrange(5)
        if move < 4 and n < 2:
            move = 4
        if move == 4:
            used = {t.content_hash for t in seq}
            spare = [t for t in pool if repeats or t.content_hash not in used]
            if not spare:
                continue
            part[rng.randrange(n)] = rng.choice(spare)
        else:
            i, j = sorted(rng.sample(range(n), 2))
            if move == 0:
                part[i], part[j] = part[j], part[i]
            elif move == 1:
                part.insert(j, part.pop(i))
            elif move == 2:
                part[i:j + 1] = part[i:j + 1][::-1]
            else:
                size = rng.randint(1, max(1, j - i))
                chunk = part[i:i + size]
                del part[i:i + size]
                at = rng.randrange(len(part) + 1)
                part[at:at] = chunk
        old = seq[lo:hi]
        seq[lo:hi] = part
        new = sequence_cost(seq, targets, score, gap)
        if new < cost or rng.random() < math.exp((cost - new) / temp):
            cost = new
            if new < best_cost:
                best_cost, best = new, part[:]
        else:
            seq[lo:hi] = old
    seq[lo:hi] = best


def _slot_counts(blocks: list[BlockSpec], total: int) -> list[int]:
    """Split `total` slots over the blocks by their minutes (largest remainder)."""
    minutes = sum(b.minutes for b in blocks) or 1.0
    share = [total * b.minutes / minutes for b in blocks]
    counts = [int(x) for x in share]
    for i in sorted(range(len(share)), key=lambda i: counts[i] - share[i])[:total - sum(counts)]:
        counts[i] += 1
    return counts


def airtime_s(slots: list[SetSlot], by_hash: dict[str, TrackFeatures]) -> float:
    """Planned seconds of music: each track from its entry to the anchor where the next takes over."""
    total = 0.0
    for i, slot in enumerate(slots):
        t = by_hash[slot.track_hash]
        entry = slot.transition_in.cue.b_in_s if slot.transition_in else 0.0
        nxt = slots[i + 1].transition_in if i + 1 < len(slots) else None
        leave = nxt.cue.a_out_s if nxt else play_seconds(t)
        total += max(0.0, leave - entry)
    return total


def plan_set(tracks: list[TrackFeatures], blocks: list[BlockSpec], start_hash: Optional[str] = None,
             allow_repeats: bool = False) -> SetPlan:
    """Plans, measures the real airtime, and adds or removes tracks until it is within one track."""
    score = _Scorer()
    tracks = list({t.content_hash: t for t in tracks}.values())
    if not tracks or not blocks:
        return SetPlan(blocks, [], allow_repeats, ["nothing to plan"])
    by_hash = {t.content_hash: t for t in tracks}
    requested = sum(b.minutes for b in blocks) * 60.0
    most = len(tracks) if not allow_repeats else 10_000
    total = max(1, round(requested / (sum(play_seconds(t) for t in tracks) / len(tracks))))
    total = min(total, most)
    best, tried = None, set()
    for _ in range(5):
        tried.add(total)
        plan = _build_set(tracks, blocks, _slot_counts(blocks, total), start_hash, allow_repeats, score)
        air = airtime_s(plan.slots, by_hash)
        if best is None or abs(air - requested) < abs(best[1] - requested):
            best = (plan, air)
        per_track = air / max(1, len(plan.slots))
        total = min(most, max(1, total + round((requested - air) / per_track)))
        if abs(air - requested) <= per_track / 2 or total in tried:
            break
    plan, air = best
    plan.notes.append(f"planned {air / 60:.0f} of {requested / 60:.0f} requested minutes")
    if not allow_repeats and len(plan.slots) == len(tracks) and air < requested - air / len(plan.slots):
        plan.notes.append(f"library too small: all {len(tracks)} tracks used; set truncated "
                          "(use allow_repeats for longer sets)")
    return plan


def _build_set(tracks: list[TrackFeatures], blocks: list[BlockSpec], counts: list[int],
               start_hash: Optional[str], allow_repeats: bool, score: _Scorer) -> SetPlan:
    w = rules.weights()["set"]
    rng = random.Random(w["seed"])
    notes: list[str] = []
    gap = repeat_gap(len(tracks)) if allow_repeats else len(tracks) * 10
    start = next((t for t in tracks if t.content_hash == start_hash), None)
    if start_hash and not start:
        notes.append(f"start track {start_hash} not found")

    pools = [[t for t in tracks if matches(t, b.filters)] for b in blocks]
    picks: list[list[TrackFeatures]] = [[] for _ in blocks]
    used: set[str] = set()
    if start and counts:
        picks[0].append(start)
        used.add(start.content_hash)
    if not allow_repeats:
        # scarcest blocks choose first so early blocks do not eat their only matches
        for i in sorted(range(len(blocks)), key=lambda i: len(pools[i]) / max(1, counts[i])):
            for target in _targets(blocks[i], counts[i])[len(picks[i]):]:
                free = [t for t in pools[i] if t.content_hash not in used]
                if not free:
                    break
                t = min(free, key=lambda t: (abs(t.energy_level - target), t.content_hash))
                picks[i].append(t)
                used.add(t.content_hash)
    for i, block in enumerate(blocks):
        targets = _targets(block, counts[i])
        if not pools[i]:
            notes.append(f"block {block.name}: no track matches {block.filters}; filters relaxed")
            pools[i] = tracks
        short = 0
        while len(picks[i]) < counts[i]:
            target = targets[len(picks[i])]
            free = [t for t in pools[i] if allow_repeats or t.content_hash not in used]
            if not free:
                free = [t for t in tracks if allow_repeats or t.content_hash not in used]
                short += 1
            if not free:
                break
            recent = [t.content_hash for p in picks[:i + 1] for t in p][-gap:] if allow_repeats and gap else []
            free = [t for t in free if t.content_hash not in recent] or free
            prev = next((p[-1] for p in reversed(picks[:i + 1]) if p), None)
            t = min(free, key=lambda t: (abs(t.energy_level - target) / 3.0
                                         + (1.0 - score(prev, t) if prev else 0.0), t.content_hash))
            picks[i].append(t)
            used.add(t.content_hash)
        if short:
            notes.append(f"block {block.name}: {short} slot(s) filled outside its filters")

    seq = [t for p in picks for t in p]
    targets = [x for i, b in enumerate(blocks) if picks[i] for x in _targets(b, len(picks[i]))]
    names = [b.name for i, b in enumerate(blocks) for _ in picks[i]]
    lo = 0
    for i in range(len(blocks)):
        hi = lo + len(picks[i])
        _anneal(seq, lo + (1 if start and lo == 0 else 0), hi, pools[i], targets, score, gap, allow_repeats, rng)
        lo = hi
    slots = [SetSlot(t.content_hash, names[i], targets[i]) for i, t in enumerate(seq)]
    attach_transitions(slots, {t.content_hash: t for t in tracks}, 0)
    if allow_repeats and len({s.track_hash for s in slots}) < len(slots):
        notes.append(f"repeats allowed, at least {gap} other tracks between repeats where possible")
    return SetPlan(blocks, slots, allow_repeats, notes)


def repeat_gap(n_tracks: int) -> int:
    return min(int(rules.weights()["set"]["min_repeat_gap"]), n_tracks // 2)


def attach_transitions(slots: list[SetSlot], by_hash: dict[str, TrackFeatures], first: int,
                       now_s: float = 0.0) -> None:
    """(Re)plan transition_in for slots[first+1:], chaining each entry into the next exit."""
    min_play = rules.weights()["set"]["min_play_s"]
    for i in range(max(1, first + 1), len(slots)):
        a = by_hash.get(slots[i - 1].track_hash)
        b = by_hash.get(slots[i].track_hash)
        if a is None or b is None:
            slots[i].transition_in = None
            continue
        prev = slots[i - 1].transition_in
        entry = prev.cue.b_in_s if prev else 0.0
        # the next load may not be scheduled before the previous outgoing deck has been ejected
        free = time_at(a, entry, max(s.beat for s in prev.steps)) if prev else 0.0
        earliest = entry + min_play
        if i == first + 1 and now_s > 0:          # live replan: nothing may be scheduled in the past
            earliest, free = max(earliest, now_s), max(free, now_s)
        slots[i].transition_in = plan_transition(a, b, a_earliest_out_s=earliest, entry_s=free)


def replan_next(played: list[str], current: TrackFeatures, pool: list[TrackFeatures], plan: SetPlan,
                nudge: int = 0, request: Optional[dict[str, Any]] = None, horizon: int = 2,
                now_s: float = 0.0) -> SetPlan:
    """New SetPlan (input untouched). Slots up to and including `current` are kept as history.

    The next `horizon` slots are (re)chosen; a nudge is a one-off event that shifts all remaining
    targets, so do not pass the same nudge twice.
    """
    score = _Scorer()
    notes = list(plan.notes)
    by_hash = {t.content_hash: t for t in [*pool, current]}
    cur = current.content_hash
    done = [h for h in played if h != cur]
    at = [i for i, s in enumerate(plan.slots) if s.track_hash == cur]
    if at:
        idx = min(at, key=lambda i: abs(i - len(done)))
        history = [SetSlot(s.track_hash, s.block, s.target_energy, s.transition_in) for s in plan.slots[:idx + 1]]
        future = [SetSlot(s.track_hash, s.block, s.target_energy, s.transition_in) for s in plan.slots[idx + 1:]]
    else:
        template = plan.slots[min(len(done), len(plan.slots) - 1)] if plan.slots else None
        block = template.block if template else "open"
        target = template.target_energy if template else current.energy_level
        history = [SetSlot(h, block, target) for h in done] + [SetSlot(cur, block, target)]
        future = [SetSlot(s.track_hash, s.block, s.target_energy, s.transition_in)
                  for s in plan.slots[len(history):]]
        notes.append(f"current track {cur} was not in the plan")
    if not future:
        future = [SetSlot("", history[-1].block, history[-1].target_energy) for _ in range(horizon)]

    gap = max(1, repeat_gap(len(by_hash)))
    everything = set(done) | {cur} | {s.track_hash for s in history}

    def blocked(result: list[SetSlot]) -> set[str]:
        """Tracks that may not be next: all played, or with repeats only the last `gap` slots."""
        if plan.allow_repeats:
            return {s.track_hash for s in (history + result)[-gap:]}
        return everything | {s.track_hash for s in result}

    used = blocked([])
    if nudge:
        for n, s in enumerate(future):
            floor = current.energy_level + nudge if n < horizon else s.target_energy + nudge
            shifted = max(s.target_energy + nudge, floor) if nudge > 0 else min(s.target_energy + nudge, floor)
            s.target_energy = max(1, min(10, shifted))

    request = dict(request or {})
    request.update(request.pop("filters", {}) or {})
    forced: list[str] = []
    for h in request.pop("track_hashes", []) or []:
        if h not in by_hash:
            notes.append(f"request ignored: unknown track {h}")
        elif h in used or h in forced:  # used = what is blocked for the very next slot
            notes.append(f"request ignored: {by_hash[h].title} already played")
        else:
            forced.append(h)
    wanted = [t for t in by_hash.values() if request and matches(t, request) and t.content_hash not in used]
    if request and not wanted:
        notes.append(f"request matched no unplayed track: {request}")
    while len(future) < max(len(forced), horizon) and len(future) < len(by_hash):
        future.append(SetSlot("", future[-1].block, future[-1].target_energy))

    blocks = {b.name: b for b in plan.blocks}
    later = [s.track_hash for s in future]
    prev = current
    keep = not (nudge or wanted)
    commit = max(horizon, len(forced))
    result: list[SetSlot] = []
    for n, slot in enumerate(future):
        planned = slot.track_hash if slot.track_hash in by_hash else None
        used = blocked(result)
        if planned in used:
            planned = None
        pick = None
        if n < len(forced):
            pick = forced[n]
        elif planned and (n >= commit or keep) and planned not in forced:
            pick = planned
        if pick is None:
            free = [t for h, t in by_hash.items() if h not in used and h not in forced]
            if wanted and n < commit:
                free = [t for t in free if t in wanted] or free
            elif slot.block in blocks:
                free = [t for t in free if matches(t, blocks[slot.block].filters)] or free
            if not free:
                continue
            best = min(free, key=lambda t: (abs(t.energy_level - slot.target_energy) / 3.0 + 1.0 - score(prev, t)
                                            + (rules.weights()["set"]["artist_penalty"]
                                               if rules.primary_artists(t) & rules.primary_artists(prev) else 0.0)
                                            + (0.2 if n < commit and t.content_hash in later[commit:] else 0.0),
                                            t.content_hash))
            pick = best.content_hash
        prev = by_hash[pick]
        result.append(SetSlot(pick, slot.block, slot.target_energy))
    if len(result) < len(future):
        notes.append("not enough unplayed tracks left; set shortened")
    slots = history + result
    # keep the already-armed history, replan everything after the current track
    attach_transitions(slots, by_hash, len(history) - 1, now_s)
    return SetPlan(plan.blocks, slots, plan.allow_repeats, notes)
