"""Lesson 2 (fade), Lesson 3 (cuts), Lesson 4 (bass swap)."""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..contracts import AttemptResult, beats_off_nearest_line
from .common import UNCAL, Ctx, phase_metrics
from .timeline import deck_label


def bar_range(ctx: Ctx, t0: float, t1: float) -> None:
    if ctx.v.bar_problem(ctx.a):
        return
    b0, b1 = ctx.beat_a(t0, raw=False), ctx.beat_a(t1, raw=False)
    if b0 is not None and b1 is not None:
        ctx.metrics["bar_range"] = [b0 / 4, b1 / 4]


def on_phrase_step(ctx: Ctx, start: Optional[dict], tol: float, step_id="start_on_phrase",
                   label="B started on a phrase line") -> Optional[float]:
    """Returns A's beat at B's start (None if unavailable)."""
    target = f"B's start within +/-{tol} beat of a phrase line of {deck_label(ctx.a)} {UNCAL}"
    if start is None:
        ctx.skip(step_id, label, target, "no Play onset of the incoming deck was observed")
        return None
    beat = ctx.beat_a(start["t"], raw=start["source"] == "midi")
    why = ctx.v.phrase_problem(ctx.a)
    if why or beat is None:
        ctx.skip(step_id, label, target, why or "outgoing deck position unavailable", ids=start["ids"])
        return beat
    off = beats_off_nearest_line(beat, 4 * ctx.tracks[ctx.a].phrase_bars)
    ctx.step(step_id, label, abs(off) <= tol, target, {"offset_beats": off, "a_bar_index": beat / 4},
             start["ids"], f"timed from {start['source']}")
    return beat


# --------------------------------------------------------------------------- fade

def ramp(ctx: Ctx, group: str, rising: bool) -> Optional[tuple]:
    """(t_start, t_end, ids) of the deck's fade: silent<->(near) full level. Plateaus are
    part of the segment."""
    tl, th = ctx.tl, ctx.th
    d, lv = tl.decks[group], tl.level(group)
    thr = th.timeline.audible_level
    if not len(lv) or lv.max() <= thr:
        return None
    full = lv >= th.fade.full_fraction * lv.max()
    # ramp ends sit near true 0 and full: the audibility threshold would shorten every fade
    silent = lv <= th.fade.ramp_end_fraction * lv.max()
    if not silent.any():
        silent = lv <= thr
    if rising:
        i1 = int(np.argmax(full))
        low = np.nonzero(silent[:i1])[0]
        if not len(low):
            return None
        i0 = int(low[-1])
    else:
        last_full = int(np.nonzero(full)[0][-1])
        after = np.nonzero(silent[last_full:])[0]
        if not len(after):
            return None
        i0, i1 = last_full, last_full + int(after[0])
    return float(d.t[i0]), float(d.t[i1]), [d.s.ids[i0], d.s.ids[i1]]


def score_fade(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("fade", events, tracks, params, th)
    tl, cfg = ctx.tl, ctx.th.fade
    fade_bars = ctx.params.get("fade_bars", cfg.default_fade_bars)
    ctx.metrics["fade_bars_intended"] = fade_bars
    start = tl.start_of(ctx.b)
    on_phrase_step(ctx, start, cfg.on_phrase_beats)
    segs = {}
    for sid, label, g, rising in (("b_rise_length", "B raised over the intended length", ctx.b, True),
                                  ("a_fall_length", "A lowered over the intended length", ctx.a, False)):
        target = f"{fade_bars} bars +/-{cfg.segment_tolerance_bars} bar {UNCAL}"
        r = ramp(ctx, g, rising)
        if r is None:
            ctx.skip(sid, label, target, f"no complete {'rise' if rising else 'fall'} of "
                     f"{deck_label(g)} was observed")
            continue
        segs[sid] = r
        b0, b1 = ctx.beat_a(r[0], raw=False), ctx.beat_a(r[1], raw=False)
        why = ctx.v.bar_problem(ctx.a)
        length = None if b0 is None or b1 is None else (b1 - b0) / 4
        measured = {} if length is None else {"length_bars": length}
        measured["length_s"] = r[1] - r[0]
        if why or length is None:
            ctx.skip(sid, label, target, why or "outgoing deck position unavailable", measured, r[2])
        else:
            ctx.step(sid, label, abs(length - fade_bars) <= cfg.segment_tolerance_bars, target,
                     measured, r[2])
    if len(segs) == 2:
        bar_range(ctx, segs["b_rise_length"][0], segs["a_fall_length"][1])
        gap = segs["a_fall_length"][0] - segs["b_rise_length"][1]
        ctx.metrics["gap_s"] = gap
        drill = str(ctx.params.get("drill_id") or ctx.mark.get("drill_id") or "")
        if "D7" not in drill.split("."):  # the raise-then-lower order is D6's, not D7's
            ctx.step("rise_before_fall", "A was lowered after B was brought up",
                     gap >= -cfg.order_slack_s,
                     f"A's fall starts no earlier than {cfg.order_slack_s} s before B is fully up {UNCAL}",
                     {"gap_s": gap}, segs["b_rise_length"][2] + segs["a_fall_length"][2])
    why = phase_metrics(ctx)
    ctx.skip("beatmatch", "Beatmatching", "not scored in the fade drill (Sync is allowed)",
             why or "tempo and phase are recorded in metrics; scored by the beatmatch drill")
    rec, ids = tl.state_in_window("[Recording]", "status")
    ctx.step("recorded", "Fade was recorded", True if rec else None,
             "[Recording] status on", {}, ids,
             "" if rec else "recording was not reported on (needed to listen back)")
    return ctx.finish()


# --------------------------------------------------------------------------- cuts

def close_of(ctx: Ctx, group: str, silence: Optional[float] = None) -> Optional[dict]:
    """When the deck was cut: its last level drop, or its last stop, whichever came first
    after it was last heard."""
    tl = ctx.tl
    iv = tl.intervals(group)
    if not iv:
        return None
    d = tl.decks[group]
    if silence is not None:  # a fade-out ends at (near) zero, not at the audibility threshold
        lv = tl.level(group)
        last = int(np.nonzero((lv > silence) & d.playing)[0][-1])
        if last + 1 < len(lv) and lv[last + 1] <= silence:
            return {"t": float(d.t[last + 1]), "ids": [d.s.ids[last + 1]], "source": "snap", "how": "fader"}
    after = [float(t) for t in d.t if t > iv[-1][1]]
    if not after:
        return None
    t = after[0]
    i = d.s.index_at(t)
    if tl.level(group)[i] <= ctx.th.timeline.audible_level:
        return dict(tl.refine_move(group, t, opening=False), how="fader")
    press = tl.press_before(deck_label(group) + ".play", t)
    if press:
        return {"t": press[0], "ids": [press[3]] + tl.snap_id(group, t), "source": "midi", "how": "stop"}
    return {"t": t, "ids": tl.snap_id(group, t), "source": "snap", "how": "stop"}


def open_of(ctx: Ctx, group: str) -> Optional[dict]:
    """When the deck first became audible: by its fader/crossfader or by Play."""
    tl = ctx.tl
    iv = tl.intervals(group)
    if not iv:
        return None
    t = iv[0][0]
    if any(abs(t - x) < 1e-6 for x in tl.level_changes(group, opening=True)) \
            and t not in tl.play_onsets(group):
        return tl.refine_move(group, t, opening=True)
    return tl.start_of(group, before=t)


class CutGrid:
    """Where a move falls relative to A's phrase lines, or A's hot cues when A's grid
    cannot be trusted (variable tempo / unreliable grid)."""

    def __init__(self, ctx: Ctx):
        self.ctx = ctx
        m = ctx.tracks.get(ctx.a)
        self.cues: list[tuple[float, str]] = []
        self.why = None
        self.mode = "grid"
        if m is not None and (m.variable_tempo or m.grid_reliable is False):
            self.mode = "hotcue"
            for n in range(1, 9):
                hist = ctx.tl.ctl.get((ctx.a, f"hotcue_{n}_position"), [])
                if hist:
                    sec = ctx.tl.samples_to_s(ctx.a, hist[-1][1], ctx.tl.end)
                    want = ctx.params.get("cut_hotcue")
                    if sec is not None and (want is None or want == n):
                        self.cues.append((sec, hist[-1][2]))
            if not self.cues:
                self.why = "A's grid cannot be used and no hand-set hot cue marks the cut point"
        else:
            self.why = ctx.v.phrase_problem(ctx.a)

    def locate(self, mv: dict, shift_beats: float = 0.0) -> Optional[dict]:
        """offset_beats = move position - target (target = line + shift_beats)."""
        ctx = self.ctx
        t = mv["t"] - (ctx.latency_s if mv["source"] == "midi" else 0.0)
        if self.why:
            return None
        bpm = ctx.tl.bpm_at(ctx.a, t)
        if self.mode == "grid":
            beat = ctx.tl.beat_at(ctx.a, t)
            if beat is None:
                return None
            every = 4 * ctx.tracks[ctx.a].phrase_bars
            line = round((beat - shift_beats) / every) * every
            off = beat - line - shift_beats
            extra = {"a_bar_index": beat / 4, "beat_of_bar": int(np.floor(beat + 0.5)) % 4 + 1,
                     "line_beat": line}
            ids: list[str] = []
        else:
            m = ctx.tracks[ctx.a]
            d = ctx.tl.decks[ctx.a]
            i = d.s.index_at(t)
            pos = d.pos[i] + (t - d.t[i]) * bpm / m.file_bpm if d.playing[i] else d.pos[i]
            sec, eid = min(self.cues, key=lambda c: abs(pos - c[0] - shift_beats * 60 / m.file_bpm))
            off = (pos - sec) * m.file_bpm / 60 - shift_beats
            extra = {"cue_position_s": sec, "reference": "hot cue"}
            ids = [eid]
        return {"offset_beats": float(off), "offset_ms": float(off * 60000 / bpm), **extra, "_ids": ids}


def _a_finished(ctx: Ctx, grid: CutGrid, a_close, b_play, tol: float, random_pts: bool) -> None:
    """A may end anywhere before B's line; it only has to be silent by then."""
    sid, label = "a_finished", "A had finished when B started"
    target = f"A silent no later than {tol} beat after B's phrase line {UNCAL}"
    loc = grid.locate(b_play) if b_play else None
    if a_close is None or loc is None:
        ctx.skip(sid, label, target, grid.why or "A's end or B's start line was not observed",
                 ids=a_close["ids"] if a_close else [])
        return
    t_a = a_close["t"] - (ctx.latency_s if a_close["source"] == "midi" else 0.0)
    if grid.mode == "grid":
        beat = ctx.tl.beat_at(ctx.a, t_a)
        if beat is None:
            ctx.skip(sid, label, target, "outgoing deck position unavailable", ids=a_close["ids"])
            return
        after = beat - loc["line_beat"]
    else:  # no trustworthy grid: compare with B's own start time
        after = (a_close["t"] - b_play["t"]) * ctx.tl.bpm_at(ctx.a, t_a) / 60
    measured = {"a_end_after_line_beats": float(after)}
    ids = a_close["ids"] + b_play["ids"]
    if random_pts:
        ctx.skip(sid, label, target, "random cut point: recorded, not scored", measured, ids)
    else:
        ctx.step(sid, label, after <= tol, target, measured, ids)


def score_cut(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("cut", events, tracks, params, th)
    tl = ctx.tl
    variant = ctx.params.get("variant", "d9")
    tol = ctx.th.cut.move_tolerance_beats
    random_pts = bool(ctx.params.get("random"))
    ctx.metrics.update(variant=variant, random_points=random_pts)
    grid = CutGrid(ctx)
    a_close = close_of(ctx, ctx.a, ctx.th.cut.fade_silence_level if variant == "fade_out" else None)
    b_play = tl.start_of(ctx.b)
    b_open = open_of(ctx, ctx.b)
    lines: list[float] = []

    def move(step_id, label, mv, shift, target, ok_fn):
        target = f"{target} {UNCAL}"
        if mv is None:
            ctx.skip(step_id, label, target, "this move was not observed")
            return
        loc = grid.locate(mv, shift)
        note = f"timed from {mv['source']}" + (" (~50 ms resolution)" if mv["source"] == "snap" else "")
        if loc is None:
            ctx.skip(step_id, label, target, grid.why or "outgoing deck position unavailable",
                     ids=mv["ids"])
            return
        ids = mv["ids"] + loc.pop("_ids")
        if "line_beat" in loc:
            lines.append(loc["line_beat"])
        if random_pts:
            ctx.skip(step_id, label, target, "random cut point: recorded, not scored", loc, ids)
        else:
            ctx.step(step_id, label, ok_fn(loc["offset_beats"]), target, loc, ids, note)

    def within(o):
        return abs(o) <= tol

    on_line = f"within {tol} beat of A's phrase downbeat"
    if variant in ("d9", "b1"):
        move("a_close_on_one", "A closed on the next one", a_close, 0.0, on_line, within)
        move("b_open_on_one", "B opened on the next one", b_open, 0.0, on_line, within)
        if variant == "b1":
            move("b_play_on_one", "B's Play landed on the one", b_play, 0.0, on_line, within)
    elif variant == "b2":
        move("b_play_on_four", "B's Play landed on beat 4 of A's last bar", b_play, -1.0,
             f"within {tol} beat of one beat before A's phrase line", within)
        move("crossfader_by_one", "Crossfader reached B by the next one", a_close, 0.0,
             f"A closed after B's Play and no later than {tol} beat after the line",
             lambda o: o <= tol and b_play is not None and a_close["t"] >= b_play["t"])
    elif variant in ("end_to_end", "fade_out", "stop_start"):
        move("b_start_on_one", "B started on the one of a phrase", b_play, 0.0, on_line, within)
        if variant == "end_to_end":
            _a_finished(ctx, grid, a_close, b_play, tol, random_pts)
        else:
            what = "A faded to silence as B started" if variant == "fade_out" else "A stopped dead on the change"
            move("a_out_on_one", what, a_close, 0.0, on_line, within)
    else:
        raise ValueError(f"unknown cut variant {variant!r}")
    if len(set(lines)) > 1:
        ctx.step("same_boundary", "All moves aimed at the same phrase line",
                 None if random_pts else False, "one phrase line for every move",
                 {"line_beats": sorted(set(lines))},
                 note="random points" if random_pts else "")
    hist = tl.ctl.get((ctx.b, "hotcue_1_position"), [])
    if b_play and hist:
        cue = tl.samples_to_s(ctx.b, hist[-1][1], tl.end)
        pos = tl.pos_at(ctx.b, b_play["t"])
        if cue is not None and pos is not None:
            ctx.metrics["b_start_minus_hotcue1_s"] = pos - cue
    moves = [m["t"] for m in (a_close, b_play, b_open) if m]
    if moves:
        bar_range(ctx, min(moves), max(moves))
    phase_metrics(ctx)
    return ctx.finish()


# --------------------------------------------------------------------------- bass swap

def crossing(d, values: np.ndarray, mid: float, rising: bool, t_from: float, t_to: float):
    """Interpolated (t, ids) of the LAST crossing of `mid` in the window."""
    out = None
    for i in range(1, len(values)):
        p, c = values[i - 1], values[i]
        if not (np.isfinite(p) and np.isfinite(c)) or not (t_from <= d.t[i] <= t_to):
            continue
        if (p <= mid < c) if rising else (p > mid >= c):
            t = d.t[i - 1] + (mid - p) / (c - p) * (d.t[i] - d.t[i - 1])
            out = (float(t), [d.s.ids[i - 1], d.s.ids[i]])
    return out


def score_bass_swap(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("bass_swap", events, tracks, params, th)
    tl, cfg = ctx.tl, ctx.th.bass_swap
    variant = ctx.params.get("variant", "ddjp_phrase")
    mid = cfg.low_midpoint
    ctx.metrics["variant"] = variant
    a, b = tl.decks[ctx.a], tl.decks[ctx.b]
    iva, ivb = tl.intervals(ctx.a), tl.intervals(ctx.b)
    labels = {"b_low_cut_on_entry": "B's bass was turned down before B was heard",
              "swap_on_boundary": "Both basses swapped on the chosen line",
              "low_overlap": "No prolonged double bass",
              "no_boost": "No bass boost while both decks were audible",
              "meters_stable": "Main meter stayed stable through the swap"}
    targets = {"b_low_cut_on_entry": f"B low <= {mid} when B becomes audible",
               "swap_on_boundary": f"both lows cross {mid} within {cfg.boundary_beats} beat of the line",
               "low_overlap": f"both lows > {mid} for <= {cfg.max_overlap_bars} bar",
               "no_boost": f"neither low above {cfg.boost_above} (1.0 = centre)",
               "meters_stable": f"main VU variance <= {cfg.meter_variance_ratio}x the "
                                f"{cfg.meter_baseline_bars} bars before + {cfg.meter_variance_floor}"}
    targets = {k: f"{v} {UNCAL}" for k, v in targets.items()}
    overlap = None
    if iva and ivb:
        t0, t1 = ivb[0][0], min(iva[-1][1], ivb[-1][1])
        if t1 > t0:
            overlap = (t0, t1)
    if overlap is None:
        for k in labels:
            ctx.skip(k, labels[k], targets[k], "the two decks were never audible together")
        return ctx.finish()
    t0, t1 = overlap
    bar_why = ctx.v.bar_problem(ctx.a)

    i = b.s.index_at(t0)
    low_b = b.raw_eq_low[i]
    ctx.step("b_low_cut_on_entry", labels["b_low_cut_on_entry"],
             bool(low_b <= mid) if np.isfinite(low_b) else None, targets["b_low_cut_on_entry"],
             {"b_low_param": float(low_b)} if np.isfinite(low_b) else {}, [b.s.ids[i]])

    # aligned A values on B's frames
    ia = np.clip(np.searchsorted(a.t, b.t + 0.002, side="right") - 1, 0, len(a.s) - 1)
    both = tl.audible(ctx.b) & tl.audible(ctx.a)[ia]
    la, lb = a.raw_eq_low[ia], b.raw_eq_low
    dt = float(np.median(np.diff(b.t))) if len(b.s) > 1 else 0.05
    clash = both & (np.nan_to_num(la) > mid) & (np.nan_to_num(lb) > mid)
    have_eq = bool(np.isfinite(la[both]).any() and np.isfinite(lb[both]).any())

    # swap: A's low falling and B's low rising while both are up
    down = crossing(a, a.raw_eq_low, mid, False, t0, t1 + 0.5)
    up = crossing(b, b.raw_eq_low, mid, True, t0, t1 + 0.5)
    sid = "swap_on_boundary"
    bpm = tl.bpm_at(ctx.a, t0)
    why = bar_why
    line = None
    b0 = ctx.beat_a(t0, raw=False)
    if why is None and b0 is None:
        why = "outgoing deck position unavailable"
    if why is None:
        if ctx.params.get("swap_bar") is not None:
            line = 4 * ctx.params["swap_bar"]
        elif variant == "ddjt_4_into_8":
            st = tl.start_of(ctx.b)
            sb = ctx.beat_a(st["t"], raw=st["source"] == "midi") if st else b0
            line = round(sb / 4) * 4 + 16
        else:
            why = ctx.v.phrase_problem(ctx.a)
            if why is None:
                every = 4 * tracks[ctx.a].phrase_bars
                moves = [ctx.beat_a(x[0], raw=False) for x in (down, up) if x]
                ref = float(np.mean(moves)) if moves else (b0 + ctx.beat_a(t1, raw=False)) / 2
                line = round(ref / every) * every
    measured, ids = {}, []
    for name, x in (("a_down", down), ("b_up", up)):
        if x:
            ids += x[1]
            beat = ctx.beat_a(x[0], raw=False)
            if line is not None and beat is not None:
                measured[name + "_offset_beats"] = beat - line
    if line is not None:
        measured["line_bar_index"] = line / 4
    if why or not have_eq:
        ctx.skip(sid, labels[sid], targets[sid], why or "eq_low not reported", measured, ids)
    elif not (down and up):
        ctx.step(sid, labels[sid], False, targets[sid], measured, ids,
                 "no complete swap: " + ("A's bass never came down" if not down else "B's bass never came up"))
    else:
        ctx.step(sid, labels[sid], all(abs(measured[k]) <= cfg.boundary_beats
                                       for k in ("a_down_offset_beats", "b_up_offset_beats")),
                 targets[sid], measured, ids)

    idx = np.nonzero(clash)[0]
    clash_s = float(clash.sum() * dt)
    bars = clash_s * bpm / 240.0
    cids = [b.s.ids[idx[0]], b.s.ids[idx[-1]]] if len(idx) else []
    m = {"overlap_bars": bars, "overlap_s": clash_s}
    note = "not weighted by each track's low-band energy, so bassless breakdowns also count"
    if bar_why or not have_eq:
        ctx.skip("low_overlap", labels["low_overlap"], targets["low_overlap"],
                 bar_why or "eq_low not reported", m if have_eq else {}, cids)
    else:
        ctx.metrics["bass_clash_bars"] = bars
        ctx.step("low_overlap", labels["low_overlap"], bars <= cfg.max_overlap_bars,
                 targets["low_overlap"], m, cids, note)

    boost = both & ((np.nan_to_num(la) > cfg.boost_above) | (np.nan_to_num(lb) > cfg.boost_above))
    bi = np.nonzero(boost)[0]
    ctx.step("no_boost", labels["no_boost"], (not len(bi)) if have_eq else None, targets["no_boost"],
             {"max_low_param": float(np.nanmax(np.r_[la[both], lb[both]]))} if have_eq else {},
             [b.s.ids[bi[0]], b.s.ids[bi[-1]]] if len(bi) else [])

    sid, note = "meters_stable", "uses [Main] vu_meter, the post-mix signal"
    vu = tl.main.col("vu_meter") if len(tl.main) else np.array([])
    ok, m, ids = None, {}, []
    swap_times = [x[0] for x in (down, up) if x]
    if len(vu) and swap_times:
        bar_s = 240.0 / bpm
        s0 = min(swap_times) - cfg.meter_window_bars * bar_s
        s1 = max(swap_times) + cfg.meter_window_bars * bar_s
        tm = tl.main.t
        win = (tm >= s0) & (tm <= s1) & np.isfinite(vu)
        base = (tm >= s0 - cfg.meter_baseline_bars * bar_s) & (tm < s0) & np.isfinite(vu)
        if win.sum() > 10 and base.sum() > 10 and base.sum() * 0.05 >= 2 * bar_s:
            vw, vb = float(np.var(vu[win])), float(np.var(vu[base]))
            ok = vw <= cfg.meter_variance_ratio * vb + cfg.meter_variance_floor
            m = {"swap_variance_vu2": vw, "before_variance_vu2": vb}
            wi = np.nonzero(win)[0]
            ids = [tl.main.ids[wi[0]], tl.main.ids[wi[-1]]]
    if ok is None:
        note += "; no swap or not enough main meter data"
    ctx.step(sid, labels[sid], ok, targets[sid], m, ids, note)
    bar_range(ctx, t0, t1)
    phase_metrics(ctx)
    return ctx.finish()
