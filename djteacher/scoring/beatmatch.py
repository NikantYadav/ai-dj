"""Strand B (D4/D5): beatmatching by ear."""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..contracts import AttemptResult, beats_off_nearest_line
from .common import UNCAL, Ctx, drift_slopes, phase_frames, phase_metrics
from .timeline import bursts, deck_label

VARIANTS = ("covered_screen", "one_minute_hold", "phrase_launch", "recovery", "align", "ear_id")


def first_held_window(t, good, window, dt, cfg) -> tuple[Optional[tuple], Optional[tuple]]:
    """(first window meeting the held rule, best window seen); each is (i0, i1, fraction)."""
    cum = np.r_[0, np.cumsum(good)]
    first = best = None
    for i in range(len(t)):
        if t[i] + window > t[-1] + dt:
            break
        j = int(np.searchsorted(t, t[i] + window - 1e-9))
        n = j - i
        if n < cfg.min_coverage * window / dt:
            continue
        frac = float((cum[j] - cum[i]) / n)
        if best is None or frac > best[2]:
            best = (i, j - 1, frac)
        if first is None and frac >= cfg.held_fraction:
            first = (i, j - 1, frac)
            break
    return first, best


def gesture_metrics(ctx: Ctx) -> None:
    tl, cfg, lab = ctx.tl, ctx.th.beatmatch, deck_label(ctx.b)
    pitch = bursts(tl.midi_of(lab + ".pitch"), cfg.pitch_burst_gap_s)
    nudges = []
    near = ctx.th.timeline.jog_pitch_overlap_s
    for j in bursts(tl.jog_of(ctx.b), cfg.jog_burst_gap_s):
        if not (any(j[0][0] <= p[-1][0] + near and j[-1][0] >= p[0][0] - near for p in pitch)
                or tl.bpm_changed(ctx.b, j[0][0] - 0.1, j[-1][0] + 0.1)):
            nudges.append(j)
    ctx.metrics["nudges"] = {"count": len(nudges), "event_ids": [n[0][3] for n in nudges]}
    ctx.metrics["pitch_fader_moves"] = {"count": len(pitch), "event_ids": [p[0][3] for p in pitch]}


def score_beatmatch(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("beatmatch", events, tracks, params, th)
    variant = ctx.params.get("variant", "one_minute_hold")
    if variant not in VARIANTS:
        raise ValueError(f"unknown beatmatch variant {variant!r}")
    ctx.metrics["variant"] = variant
    gesture_metrics(ctx)
    if variant == "phrase_launch":
        _phrase_launch(ctx)
    why = phase_metrics(ctx, overlap_only=False)
    f = phase_frames(ctx)
    if variant in ("covered_screen", "one_minute_hold"):
        _held(ctx, f, why, variant)
    elif variant == "recovery":
        _recovery(ctx, f, why)
    elif variant == "align":  # D4: the source states no hold window
        _tempo(ctx, f, why, ctx.th.beatmatch.covered_screen_s)
    elif variant == "ear_id":
        ctx.skip("named_faster_deck", "Named the deck pulling ahead", "say it before looking",
                 "a spoken answer cannot be observed")
    return ctx.finish()


def _held(ctx: Ctx, f: dict, why: Optional[str], variant: str) -> None:
    ph, cfg = ctx.th.phase, ctx.th.beatmatch
    window = cfg.covered_screen_s if variant == "covered_screen" else cfg.one_minute_hold_s
    t_held = (f"phase < {ph.held_ms} ms for {ph.held_fraction:.0%} of a {window:.0f} s window {UNCAL}")
    screen = ("Whether the screen was covered and guides were off cannot be observed."
              if variant == "covered_screen" else "")
    B = ctx.tl.decks[ctx.b]
    n = len(f["t"])
    dt = float(np.median(np.diff(B.t))) if len(B.s) > 1 else 0.05
    long_enough = n > 1 and f["t"][-1] - f["t"][0] + dt >= window - 1e-6
    if why or f["octave"] or not long_enough:
        reason = why or ("half/double tempo pair" if f["octave"]
                         else f"both decks played together for less than {window:.0f} s")
        ctx.skip("phase_held", "Tracks stayed aligned", t_held, reason)
    else:
        first, best = first_held_window(f["t"], np.abs(f["ms"]) < ph.held_ms, window, dt, ph)
        w = first or best
        if w is None:
            ctx.skip("phase_held", "Tracks stayed aligned", t_held,
                     "not enough valid frames in any window")
        else:
            i0, i1, frac = w
            ids = [B.s.ids[f["ib"][i0]], B.s.ids[f["ib"][i1]]]
            m = {"held_fraction": frac, "window_s": window}
            if first:
                m["time_to_lock_s"] = float(f["t"][i0] - f["t"][0])
                ctx.metrics["time_to_lock_s"] = m["time_to_lock_s"]
            ctx.step("phase_held", "Tracks stayed aligned", first is not None, t_held, m, ids, screen)
    _tempo(ctx, f, why, window)
    if not why and n:
        slopes = drift_slopes(ctx, f, np.ones(n, dtype=bool))
        if slopes:
            ctx.metrics["drift_slope_ms_per_s"] = float(np.median([s["slope_ms_per_s"] for s in slopes]))


def _tempo(ctx: Ctx, f: dict, why: Optional[str], window: float) -> None:
    """Tempo is independent of quantize, but not of sync or a bad grid."""
    cfg, B = ctx.th.beatmatch, ctx.tl.decks[ctx.b]
    target = f"tempo error <= {cfg.tempo_match_pct}% {UNCAL}"
    bad = None
    for g in (ctx.a, ctx.b):
        if ctx.v.sync[g][0] is not False:
            bad = bad or f"sync on or unknown on {deck_label(g)}: tempo matching not observed"
        bad = bad or ctx.v.grid_problem(g)
    if bad or not len(f["t"]):
        ctx.skip("tempo_matched", "Tempo matched", target, bad or why or "decks never played together")
        return
    idx = np.nonzero(f["t"] >= f["t"][-1] - window / 2)[0]
    err = float(np.median(f["tempo"][idx]))
    ctx.metrics.setdefault("tempo_error_pct", err)
    ctx.step("tempo_matched", "Tempo matched", abs(err) <= cfg.tempo_match_pct, target,
             {"tempo_error_pct": err}, [B.s.ids[f["ib"][idx[0]]], B.s.ids[f["ib"][idx[-1]]]])


def _recovery(ctx: Ctx, f: dict, why: Optional[str]) -> None:
    ph, cfg = ctx.th.phase, ctx.th.beatmatch
    target = (f"after a knock-out (> {ph.correct_now_ms} ms), back under {ph.held_ms} ms and stable "
              f"for {cfg.recovery_stable_s} s without stopping B {UNCAL}")
    sid, label = "recovered", "Recovered without stopping"
    B = ctx.tl.decks[ctx.b]
    if why or f["octave"] or not len(f["t"]):
        ctx.skip(sid, label, target, why or "no comparable frames")
        return
    err, t = np.abs(f["ms"]), f["t"]
    dt = float(np.median(np.diff(B.t)))

    def stable_from(i: int) -> bool:
        """In phase for recovery_stable_s starting at frame i (one lucky frame is not a lock)."""
        if t[i] + cfg.recovery_stable_s > t[-1] + dt:
            return False
        j = int(np.searchsorted(t, t[i] + cfg.recovery_stable_s))
        return bool((err[i:j] < ph.held_ms).all()
                    and j - i >= ph.min_coverage * cfg.recovery_stable_s / dt)

    start = next((i for i in range(len(t)) if stable_from(i)), None)
    if start is None:
        ctx.skip(sid, label, target, "never aligned before a knock-out")
        return
    out = np.nonzero(err[start:] > ph.correct_now_ms)[0]
    if not len(out):
        ctx.skip(sid, label, target, "no knock-out was observed")
        return
    k = start + int(out[0])
    back = next((i for i in range(k, len(t)) if stable_from(i)), None)
    t_end = t[back] if back is not None else ctx.tl.end
    stopped = [B.s.ids[i] for i in range(len(B.s)) if t[k] <= B.t[i] <= t_end and not B.playing[i]]
    stopped += [e[2] for e in ctx.tl.edges(ctx.b, "play") if t[k] <= e[0] <= t_end and not e[1]]
    ids = [B.s.ids[f["ib"][k]]] + ([B.s.ids[f["ib"][back]]] if back is not None else []) + stopped[:1]
    m = {"knockout_t_s": float(t[k])}
    if back is not None:
        m["recovery_s"] = float(t[back] - t[k])
    ctx.step(sid, label, back is not None and not stopped, target, m, ids,
             "B was stopped" if stopped else ("" if back is not None else "did not get back into phase"))


def _phrase_launch(ctx: Ctx) -> None:
    cfg = ctx.th.beatmatch
    every = ctx.params.get("phrase_beats", cfg.phrase_launch_beats)
    tol = cfg.phrase_launch_tolerance_beats
    target = f"B's Play within +/-{tol} beat of a {every}-beat phrase line of A {UNCAL}"
    sid, label = "launch_on_phrase", "B launched on the phrase"
    st = ctx.tl.start_of(ctx.b)
    why = ctx.v.bar_problem(ctx.a)
    if st is None:
        why = why or "no launch of B observed"
    elif st["source"] != "midi":
        why = why or "no raw MIDI Play press; snapshot timing is too coarse for this tolerance"
    beat = None if why else ctx.beat_a(st["t"])
    if why or beat is None:
        ctx.skip(sid, label, target, why or "A position unavailable", ids=st["ids"] if st else [])
        return
    off = beats_off_nearest_line(beat, every)
    ms = off * 60000 / ctx.tl.bpm_at(ctx.a, st["t"])
    ctx.step(sid, label, abs(off) <= tol, target, {"offset_beats": off, "offset_ms": ms}, st["ids"],
             "timed from raw MIDI")
