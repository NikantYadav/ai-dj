"""Shared scorer context, step helpers, phase statistics and the Lesson 0 level check."""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..contracts import AttemptResult, Event, StepResult, TrackMeta, percentile
from ..protocol import DECKS
from .thresholds import Thresholds, load_thresholds
from .timeline import Timeline, deck_label, runs
from .validity import Validity

UNCAL = "(teacher threshold, uncalibrated)"


class Ctx:
    def __init__(self, name: str, events: list[Event], tracks: dict[str, TrackMeta],
                 params: Optional[dict], th: Optional[Thresholds]):
        self.params = dict(params or {})
        self.th = th or load_thresholds()
        self.a = self.params.get("deck_a", "[Channel1]")
        self.b = self.params.get("deck_b", "[Channel2]")
        self.tracks = tracks
        self.tl = Timeline(events, tracks, self.th, self.params.get("left_deck", "[Channel1]"))
        self.v = Validity(self.tl, [self.a, self.b])
        self.latency_s = float(self.params.get("latency_ms", 0.0)) / 1000.0
        self.name = name
        self.steps: list[StepResult] = []
        self.metrics: dict = {"deck_a": self.a, "deck_b": self.b}
        marks = [e for e in self.tl.events
                 if e.kind == "mark" and e.data.get("label") == "attempt_start"]
        self.mark = marks[-1].data if marks else {}

    def step(self, step_id, label, ok, target, measured=None, ids=None, note=""):
        """ok: True/False = pass/fail, None = not_observed."""
        status = "not_observed" if ok is None else ("pass" if ok else "fail")
        self.steps.append(StepResult(step_id, label, status, target, measured or {},
                                     list(dict.fromkeys(ids or [])), note))

    def skip(self, step_id, label, target, note, measured=None, ids=None):
        self.step(step_id, label, None, target, measured, ids, note)

    # beat of A at a raw-MIDI time (latency removed)
    def beat_a(self, t: float, raw: bool = True, **kw) -> Optional[float]:
        return self.tl.beat_at(self.a, t - (self.latency_s if raw else 0.0), **kw)

    def finish(self, levels: bool = True) -> AttemptResult:
        tl = self.tl
        if levels:
            core_observed = any(s.status != "not_observed" and s.step_id != "recorded"
                                for s in self.steps)
            n = len(self.steps)
            level_steps(self)
            if n and not core_observed:
                for s in self.steps:
                    if s.status == "pass":
                        s.status = "not_observed"
                        s.note = (s.note + " No drill step was observed, so this check alone "
                                  "does not pass the attempt.").strip()
        m = self.metrics
        m["sync_used"] = sync_used(self)
        rec = tl.state_in_window("[Recording]", "status")
        m["recording_on"] = rec[0]
        m["keylock_off_or_unknown"] = any(
            tl.state_in_window(g, "keylock")[0] is not True and tl.pitched(g)
            for g in (self.a, self.b))
        return AttemptResult(
            attempt_id=str(self.params.get("attempt_id") or self.mark.get("attempt_id") or "attempt"),
            drill_id=str(self.params.get("drill_id") or self.mark.get("drill_id") or self.name),
            t_start=tl.start, t_end=tl.end, steps=self.steps, metrics=m,
            validity=self.v.flags(),
            decks={k: (self.tracks[g].track_id if g in self.tracks else None)
                   for k, g in (("A", self.a), ("B", self.b))})


def sync_used(ctx: Ctx) -> Optional[bool]:
    states = [ctx.v.sync[g][0] for g in (ctx.a, ctx.b)]
    if any(states):
        return True
    return None if None in states else False


# --------------------------------------------------------------------------- phase

def phase_frames(ctx: Ctx) -> dict:
    """Per-frame phase/tempo from snapshots of both decks taken at the same instant.
    signed_ms > 0 means B is behind A."""
    a, b = ctx.tl.decks[ctx.a], ctx.tl.decks[ctx.b]
    empty = {k: np.array([]) for k in ("t", "ms", "ph", "tempo", "ia", "ib", "aud")}
    empty["octave"] = False
    if not len(a.s) or not len(b.s):
        return empty
    ib = np.arange(len(b.s))
    ia = np.clip(np.searchsorted(a.t, b.t + 0.002, side="right") - 1, 0, len(a.s) - 1)
    ok = (np.abs(a.t[ia] - b.t) <= 0.002) & a.playing[ia] & b.playing & a.clean[ia] & b.clean
    ok &= np.isfinite(a.raw_beat_distance[ia]) & np.isfinite(b.raw_beat_distance)
    ok &= np.isfinite(a.bpm[ia]) & np.isfinite(b.bpm) & (a.bpm[ia] > 0) & (b.bpm > 0)
    ia, ib = ia[ok], ib[ok]
    if not len(ib):
        return empty
    ratio = b.bpm[ib] / a.bpm[ia]
    hi, lo = ctx.th.timeline.octave_ratio_high, ctx.th.timeline.octave_ratio_low
    octave = bool(np.median(ratio) > hi or np.median(ratio) < lo)
    ratio = np.where(ratio > hi, ratio / 2, np.where(ratio < lo, ratio * 2, ratio))
    ph = ((a.raw_beat_distance[ia] - b.raw_beat_distance[ib] + 0.5) % 1.0) - 0.5
    return {"t": b.t[ib], "ph": ph, "ms": ph * 60000.0 / b.bpm[ib], "tempo": (ratio - 1) * 100,
            "ia": ia, "ib": ib, "octave": octave,
            "aud": ctx.tl.audible(ctx.a)[ia] & ctx.tl.audible(ctx.b)[ib]}


def drift_slopes(ctx: Ctx, f: dict, mask: np.ndarray) -> list[dict]:
    """Linear fit of unwrapped phase over fixed windows, never across a seek or jog touch."""
    if not mask.any():
        return []
    th, a, b = ctx.th.beatmatch, ctx.tl.decks[ctx.a], ctx.tl.decks[ctx.b]
    t = f["t"][mask]
    bpm = b.bpm[f["ib"][mask]]
    window = th.drift_window_bars * 4 * 60.0 / float(np.median(bpm))
    jog = []
    for g in (ctx.a, ctx.b):
        jog += [m[0] for m in ctx.tl.jog_of(g)]
    jog = np.sort(np.array(jog))
    keys = list(zip(a.seg[f["ia"][mask]], b.seg[f["ib"][mask]], np.searchsorted(jog, t),
                    np.round(bpm, 2), np.round(a.bpm[f["ia"][mask]], 2)))
    out, start = [], 0
    for i in range(1, len(t) + 1):
        broken = i == len(t) or keys[i] != keys[start] or t[i] - t[i - 1] > 0.5
        if not broken and t[i - 1] - t[start] < window:
            continue
        j = i
        if j - start > 2 and t[j - 1] - t[start] >= window * 0.95:
            ph = np.unwrap(f["ph"][mask][start:j], period=1.0)
            ms = ph * 60000.0 / bpm[start:j]
            slope = float(np.polyfit(t[start:j], ms, 1)[0])
            ids = [b.s.ids[f["ib"][mask][start]], b.s.ids[f["ib"][mask][j - 1]]]
            out.append({"t_start_s": float(t[start]), "t_end_s": float(t[j - 1]),
                        "slope_ms_per_s": slope, "event_ids": ids})
        start = i
    return out


def phase_metrics(ctx: Ctx, overlap_only: bool = True) -> Optional[str]:
    """Fill phase/tempo/drift metrics for the report, only when they are valid.
    Returns the reason they were not observed, or None."""
    why = ctx.v.phase_problem(ctx.a, ctx.b)
    if why:
        return why
    f = phase_frames(ctx)
    mask = f["aud"] if overlap_only and len(f["t"]) else np.ones(len(f["t"]), dtype=bool)
    if not mask.any():
        return "no frames with both decks playing" + (" and audible" if overlap_only else "")
    ctx.metrics["tempo_error_pct"] = float(np.median(f["tempo"][mask]))
    if f["octave"]:
        return "half/double tempo pair: phase not observed"
    err = np.abs(f["ms"][mask])
    ids = ctx.tl.decks[ctx.b].s.ids
    worst = f["ib"][mask][int(np.argmax(err))]
    ctx.metrics.update(
        phase_error_ms_p50=percentile(err.tolist(), 50),
        phase_error_ms_p95=percentile(err.tolist(), 95),
        phase_signed_ms_median=float(np.median(f["ms"][mask])),
        phase={"worst_ms": float(err.max()), "event_ids": [ids[worst]]},
        drift_events=[d for d in drift_slopes(ctx, f, mask)
                      if abs(d["slope_ms_per_s"]) > ctx.th.beatmatch.drift_flag_ms_per_s])
    return None


# --------------------------------------------------------------------------- Lesson 0

def level_steps(ctx: Ctx) -> None:
    tl, th = ctx.tl, ctx.th
    clips, seen = [], False
    sources = [(deck_label(g), tl.decks[g].s) for g in DECKS] + [("main", tl.main)]
    for name, s in sources:
        if not len(s):
            continue
        peak = s.col("peak_indicator")
        if not np.isfinite(peak).any():
            continue
        seen = True
        dt = float(np.median(np.diff(s.t))) if len(s) > 1 else 0.05
        for i, j in runs(np.nan_to_num(peak) > 0.5):
            clips.append({"source": name, "t_s": float(s.t[i]),
                          "duration_s": float(s.t[j] - s.t[i] + dt),
                          "event_ids": [s.ids[i], s.ids[j]]})
    ctx.metrics["clip_events"] = clips
    ctx.step("no_clipping", "No clipping on deck or main meters",
             (not clips) if seen else None, "0 peak_indicator events on decks and [Main]",
             {"clip_count": len(clips), "clip_total_s": sum(c["duration_s"] for c in clips)},
             [i for c in clips for i in c["event_ids"]],
             "Durations are limited by 20 Hz sampling and the indicator's hold time."
             if seen else "no peak_indicator data")
    ctx.metrics["pregain"] = {}
    for g in DECKS:
        p = tl.decks[g].raw_pregain
        if len(p) and np.isfinite(p).any():
            ctx.metrics["pregain"][deck_label(g) + "_median"] = float(np.nanmedian(p))

    # VU jump: outgoing deck alone before B entered vs incoming deck alone after A left
    target = f"VU change at handoff <= {th.levels.vu_jump} vu_meter units {UNCAL}"
    iva, ivb = tl.intervals(ctx.a), tl.intervals(ctx.b)
    jump, ids, measured = None, [], {}
    note = "no complete A-to-B handoff with vu_meter data"
    if iva and ivb and iva[-1][1] >= iva[0][0]:
        w = th.levels.vu_window_s
        vals = []
        for g, t0, t1 in ((ctx.a, ivb[0][0] - w, ivb[0][0]), (ctx.b, iva[-1][1], iva[-1][1] + w)):
            d = tl.decks[g]
            m = (d.t >= t0) & (d.t < t1 if g == ctx.a else d.t > t0) & (d.t <= t1) \
                & tl.audible(g) & np.isfinite(d.raw_vu_meter)
            if m.sum() >= 5:
                vals.append(float(d.raw_vu_meter[m].mean()))
                idx = np.nonzero(m)[0]
                ids += [d.s.ids[idx[0]], d.s.ids[idx[-1]]]
        if len(vals) == 2:
            jump = abs(vals[1] - vals[0]) <= th.levels.vu_jump
            measured = {"out_vu": vals[0], "in_vu": vals[1], "jump_vu": vals[1] - vals[0]}
            note = ("Compares deck vu_meter, which is pre-fader: it reflects gain staging, not where "
                    "the faders were.")
    ctx.step("handoff_vu_jump", "No level jump at the handoff", jump, target, measured, ids, note)
    ctx.skip("loudness_lu", "Loudness matched in LU", f"<= {th.levels.loudness_flag_lu} LU {UNCAL}",
             "vu_meter is not a loudness (LU) measurement; no LUFS signal is available")
