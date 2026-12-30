"""Lesson 0 (levels) and Lesson 1 (cue-play D3, song map D2)."""
from __future__ import annotations

import numpy as np

from ..contracts import AttemptResult, beat_index, beats_off_nearest_line
from ..protocol import DECKS
from .common import UNCAL, Ctx, level_steps
from .timeline import deck_label


def score_levels(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("levels", events, tracks, params, th)
    level_steps(ctx)
    return ctx.finish(levels=False)


def score_cue_play(events, tracks, params=None, th=None) -> AttemptResult:
    """D3: CUE on counts 1-4 and PLAY on 5, on deck B, against playing deck A."""
    ctx = Ctx("cue_play", events, tracks, params, th)
    tl, tol = ctx.tl, ctx.th.cue_play.press_tolerance_beats
    lab = deck_label(ctx.b)
    q = ctx.v.quantize[ctx.b][0]
    ctx.metrics.update(quantize_on=q, latency_ms=ctx.latency_s * 1000)
    t_offs = f"each press within {tol} beat of a beat on {deck_label(ctx.a)} {UNCAL}"
    note = {True: "quantize run; timing is from raw MIDI, not from what Mixxx played.",
            False: "quantize-off run.", None: "quantize state unknown."}[q]
    if not ctx.latency_s:
        note += " No latency calibration applied (latency_ms=0)."
    labels = [("cue_press_timing", "CUE presses on the beat"),
              ("play_press_timing", "PLAY press on the beat"),
              ("steady_count", "Steady 1-2-3-4, PLAY on 5")]
    why = ctx.v.grid_problem(ctx.a)
    plays = tl.midi_of(lab + ".play", press=True)
    cues, play = [], None
    for p in reversed(plays):  # last PLAY that has four CUE presses before it
        c = tl.midi_of(lab + ".cue", t1=p[0], press=True)
        if len(c) >= 4:
            cues, play = c[-4:], p
            break
    if not why and play is None:
        why = "need four CUE presses followed by a PLAY press in the raw MIDI"
    if not why:
        presses = cues + [play]
        beats = [ctx.beat_a(p[0], extrapolate=False) for p in presses]
        if None in beats:
            why = f"{deck_label(ctx.a)} was not playing at every press"
    if why:
        for sid, label in labels:
            ctx.skip(sid, label, t_offs, why)
        return ctx.finish()
    ms_per_beat = [60000.0 / tl.bpm_at(ctx.a, p[0]) for p in presses]
    off = [b - round(b) for b in beats]
    off_ms = [o * m for o, m in zip(off, ms_per_beat)]
    ids = [p[3] for p in presses]
    ctx.step(labels[0][0], labels[0][1], all(abs(o) <= tol for o in off[:4]), t_offs,
             {"offsets_ms": off_ms[:4], "offsets_beats": off[:4]}, ids[:4], note)
    ctx.step(labels[1][0], labels[1][1], abs(off[4]) <= tol, t_offs,
             {"offset_ms": off_ms[4], "offset_beats": off[4]}, ids[4:], note)
    gaps = [round(beats[i + 1]) - round(beats[i]) for i in range(4)]
    ctx.step(labels[2][0], labels[2][1], all(g == 1 for g in gaps),
             "consecutive presses land on consecutive beats",
             {"gaps_beats": gaps, "offset_spread_ms": float(np.std(off_ms))}, ids, note)
    return ctx.finish()


def score_song_map(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("song_map", events, tracks, params, th)
    tl, tol = ctx.tl, ctx.th.song_map.bar_line_tolerance_beats
    target = f"cue within {tol} beat of a bar line counted from the anchor {UNCAL}"
    want = [ctx.params["deck"]] if ctx.params.get("deck") else DECKS
    ctx.metrics["cues"] = []
    found = False
    for g in want:
        lab = deck_label(g)
        for n in range(1, 9):
            hist = tl.ctl.get((g, f"hotcue_{n}_position"), [])
            if not hist or hist[-1][1] < 0:
                continue
            found = True
            _, raw, eid = hist[-1]
            sid, label = f"cue_{n}_on_bar:{lab}", f"Hot cue {n} on {lab} sits on a bar line"
            sec = tl.samples_to_s(g, raw, tl.end)
            why = ctx.v.bar_problem(g) or (None if sec is not None else "track_samplerate unknown")
            if why:
                ctx.skip(sid, label, target, why, {"position_s": sec} if sec else {}, [eid])
                continue
            m = tracks[g]
            beat = beat_index(sec, m.anchor_s, m.file_bpm)
            off = beats_off_nearest_line(beat, 4)
            near = round(beat / 4)
            info = {"position_s": sec, "bar_index_0based": beat / 4, "offset_beats": off,
                    "nearest_bar_index_0based": near,
                    "suggested_position_s": m.anchor_s + near * 4 * 60 / m.file_bpm}
            ctx.metrics["cues"].append({"deck": lab, "cue": n, **info, "event_ids": [eid]})
            ctx.step(sid, label, abs(off) <= tol, target, info, [eid],
                     "" if abs(off) <= tol else f"snap to bar index {near} (0 = anchor bar)")
    if not found:
        ctx.skip("cues_on_bar", "Hot cues sit on bar lines", target, "no hot cue positions reported")
    return ctx.finish()
