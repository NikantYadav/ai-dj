"""Lessons 5-8: filter fade, echo out, loop blend, spinback (simpler versions)."""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from ..contracts import AttemptResult, beats_off_nearest_line
from .common import UNCAL, Ctx, phase_metrics
from .timeline import deck_label
from .transitions import close_of, on_phrase_step, open_of


def score_filter_fade(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("filter_fade", events, tracks, params, th)
    tl, cfg = ctx.tl, ctx.th.filter_fade
    a, b = tl.decks[ctx.a], tl.decks[ctx.b]
    on_phrase_step(ctx, tl.start_of(ctx.b), ctx.th.fade.on_phrase_beats)

    iv = tl.intervals(ctx.b)
    sid, label = "b_bass_reduced", "B came in with its bass reduced"
    target = f"B low below {cfg.bass_reduced_below} (centre = 1.0) when B becomes audible {UNCAL}"
    i = b.s.index_at(iv[0][0]) if iv else None
    if i is None or not np.isfinite(b.raw_eq_low[i]):
        ctx.skip(sid, label, target, "B never audible or eq_low not reported")
    else:
        ctx.step(sid, label, b.raw_eq_low[i] < cfg.bass_reduced_below, target,
                 {"b_low_param": float(b.raw_eq_low[i])}, [b.s.ids[i]])

    f = a.raw_filter
    dev = np.abs(np.nan_to_num(f, nan=0.5) - 0.5)
    off_centre = np.nonzero(dev > cfg.centre_tolerance)[0]
    t_sweep = f"sweep of {cfg.sweep_bars} +/-{cfg.sweep_tolerance_bars} bars {UNCAL}"
    t_down = f"A silent before the filter reaches its extreme {UNCAL}"
    t_re = f"A's filter at 0.5 +/-{cfg.centre_tolerance} at the next track load {UNCAL}"
    if not len(off_centre):
        for s, lab, t in (("sweep_length", "Filter sweep length", t_sweep),
                          ("fader_before_extreme", "A faded before the filter got harsh", t_down),
                          ("filter_recentred", "Filter re-centred before loading", t_re)):
            ctx.skip(s, lab, t, "no filter movement on the outgoing deck")
        return ctx.finish()
    i0 = int(off_centre[0])
    end = i0
    while end + 1 < len(dev) and dev[end + 1] > cfg.centre_tolerance:
        end += 1
    peak = dev[i0:end + 1].max()
    ip = i0 + int(np.argmax(dev[i0:end + 1] >= peak - 0.01))
    ids = [a.s.ids[i0], a.s.ids[ip]]
    ctx.metrics["filter_direction"] = "high-pass" if f[ip] > 0.5 else "low-pass"
    b0, b1 = ctx.beat_a(a.t[i0], raw=False), ctx.beat_a(a.t[ip], raw=False)
    why = ctx.v.bar_problem(ctx.a)
    m = {} if b0 is None or b1 is None else {"length_bars": (b1 - b0) / 4}
    if why or not m:
        ctx.skip("sweep_length", "Filter sweep length", t_sweep, why or "A position unavailable", m, ids)
    else:
        ctx.step("sweep_length", "Filter sweep length",
                 abs(m["length_bars"] - cfg.sweep_bars) <= cfg.sweep_tolerance_bars, t_sweep, m, ids)

    closed = close_of(ctx, ctx.a)
    ext = np.nonzero(dev >= 0.5 - cfg.extreme_margin)[0]
    if closed is None:
        ctx.step("fader_before_extreme", "A faded before the filter got harsh",
                 False if len(ext) else None, t_down, {}, [a.s.ids[ext[0]]] if len(ext) else [],
                 "A was never closed")
    else:
        m = {"a_closed_t_s": closed["t"]}
        ok = True
        eids = list(closed["ids"])
        if len(ext):
            m["extreme_t_s"] = float(a.t[ext[0]])
            ok = closed["t"] <= a.t[ext[0]]
            eids.append(a.s.ids[ext[0]])
        ctx.step("fader_before_extreme", "A faded before the filter got harsh", ok, t_down, m, eids)

    loads = sorted(e for g in (ctx.a, ctx.b) for e in tl.edges(g, "LoadSelectedTrack")
                   if e[1] and e[0] >= a.t[ip])
    if not loads:
        last = float(f[np.nonzero(np.isfinite(f))[0][-1]])
        ctx.skip("filter_recentred", "Filter re-centred before loading", t_re,
                 "no track was loaded after the sweep", {"filter_at_end": last})
    else:
        j = a.s.index_at(loads[0][0])
        val = float(f[j])
        ctx.step("filter_recentred", "Filter re-centred before loading",
                 abs(val - 0.5) <= cfg.centre_tolerance, t_re, {"filter_value": val},
                 [loads[0][2], a.s.ids[j]])
    phase_metrics(ctx)
    return ctx.finish()


def echo_intervals(ctx: Ctx) -> list[tuple[float, Optional[float], list[str]]]:
    """(on, off, ids) while an effect unit is enabled AND routed to deck A."""
    out = []
    for unit in ("[EffectRack1_EffectUnit1]", "[EffectRack1_EffectUnit2]"):
        route = f"group_{ctx.a}_enable"
        changes = sorted([(t, "u", v > 0.5, i) for t, v, i in ctx.tl.ctl.get((unit, "enabled"), [])]
                         + [(t, "r", v > 0.5, i) for t, v, i in ctx.tl.ctl.get((unit, route), [])])
        state, on = {"u": False, "r": False}, None
        for t, k, v, i in changes:
            state[k] = v
            active = state["u"] and state["r"]
            if active and on is None:
                on = (t, i)
            elif not active and on is not None:
                out.append((on[0], t, [on[1], i]))
                on = None
        if on is not None:
            out.append((on[0], None, [on[1]]))
    return sorted((o for o in out if o[1] is None or o[1] >= ctx.tl.start), key=lambda o: o[0])


def score_echo_out(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("echo_out", events, tracks, params, th)
    tl, cfg = ctx.tl, ctx.th.echo_out
    variant = ctx.params.get("variant", "ddjp")
    repeat = ctx.params.get("repeat", 5)
    tol = cfg.downbeat_tolerance_beats
    echoes = echo_intervals(ctx)
    closed = close_of(ctx, ctx.a)
    st = tl.start_of(ctx.b)
    echo = echoes[0] if echoes else None
    t1 = "echo enabled on A before A's fader closed"
    note = "Which effect is loaded (Echo, its beat length and feedback) is not reported."
    if echo is None:
        routed = any(tl.ctl.get((u, f"group_{ctx.a}_enable")) for u in
                     ("[EffectRack1_EffectUnit1]", "[EffectRack1_EffectUnit2]"))
        ctx.step("echo_before_close", "Echo triggered before closing A", False if routed else None,
                 t1, {}, [], note if routed else "effect unit state never reported")
    elif closed is None:
        ctx.step("echo_before_close", "Echo triggered before closing A", None, t1, {}, echo[2],
                 "A was never closed")
    else:
        ctx.step("echo_before_close", "Echo triggered before closing A", echo[0] <= closed["t"], t1,
                 {"echo_lead_s": closed["t"] - echo[0]}, echo[2] + closed["ids"], note)

    sid = "b_on_downbeat_after_close" if variant == "ddjp" else "b_on_repeat"
    label = "B started on the right beat"
    target = (f"next A downbeat after A closed, within {tol} beat {UNCAL}" if variant == "ddjp"
              else f"repeat {repeat} at 1 beat of B's tempo each, within {tol} beat {UNCAL}")
    why = None
    if st is None:
        why = "no Play onset of B observed"
    elif st["source"] != "midi":
        why = "no raw MIDI Play press; snapshot timing is too coarse for this tolerance"
    if variant == "ddjp":
        why = why or ctx.v.bar_problem(ctx.a) or (None if closed else "A was never closed")
        if not why:
            bc = ctx.beat_a(closed["t"], raw=closed["source"] == "midi")
            bp = ctx.beat_a(st["t"])
            if bc is None or bp is None:
                why = "A position unavailable"
            else:
                line = math.ceil((bc - tol) / 4) * 4
                ctx.step(sid, label, abs(bp - line) <= tol, target,
                         {"offset_beats": bp - line, "downbeat_bar_index": line / 4},
                         st["ids"] + closed["ids"])
    else:
        why = why or (None if echo else "echo trigger not observed")
        if not why:
            bpm = tl.bpm_at(ctx.b, st["t"] + 0.1)
            beats = (st["t"] - ctx.latency_s - echo[0]) * bpm / 60
            ctx.step(sid, label, abs(beats - repeat) <= tol, target,
                     {"beats_after_trigger": beats, "offset_beats": beats - repeat},
                     st["ids"] + echo[2][:1],
                     "Trigger time is Mixxx's report; whether Echo can run at B's tempo is unverified.")
    if why:
        ctx.skip(sid, label, target, why, ids=st["ids"] if st else [])

    target = f"echo off within {cfg.echo_off_max_beats} beats after B starts {UNCAL}"
    label = "Echo switched off before it crowded B"
    if echo is None or st is None:
        ctx.skip("echo_off", label, target, "echo or B start not observed")
    else:
        bpm = tl.bpm_at(ctx.b, st["t"] + 0.1)
        off_t = echo[1] if echo[1] is not None else tl.end
        beats = (off_t - st["t"]) * bpm / 60
        if echo[1] is None and beats <= cfg.echo_off_max_beats:
            ctx.skip("echo_off", label, target, "attempt ended before this could be judged", ids=echo[2])
        else:
            ctx.step("echo_off", label, echo[1] is not None and beats <= cfg.echo_off_max_beats, target,
                     {"beats_after_b_start": beats}, echo[2] + st["ids"],
                     "" if echo[1] is not None else "echo was never switched off")
    ctx.skip("final_word", "Echo on the final word or hit", "on A's last word or drum hit",
             "no vocal or hit signal is available")
    ctx.metrics["variant"] = variant
    phase_metrics(ctx)
    return ctx.finish()


def score_loop_blend(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("loop_blend", events, tracks, params, th)
    tl, cfg = ctx.tl, ctx.th.loop_blend
    deck = ctx.params.get("loop_deck", ctx.b)
    ref = ctx.a if deck == ctx.b else deck
    edges = tl.edges(deck, "loop_enabled")
    on = next((e for e in edges if e[1]), None)
    off = next((e for e in edges if not e[1] and on and e[0] > on[0]), None)
    on_t, on_ids = (on[0], [on[2]]) if on else (None, [])
    if on is None and (tl.value_at(deck, "loop_enabled", tl.start) or 0) > 0.5:
        hist = [h for h in tl.ctl[(deck, "loop_enabled")] if h[0] <= tl.start]
        on_t, on_ids = hist[-1][0], [hist[-1][2]]
        off = next((e for e in edges if not e[1]), None)
    ivb = tl.intervals(ctx.b)
    t_first = f"loop enabled on {deck_label(deck)} before B was audible {UNCAL}"
    t_len = "loop length is a power-of-two number of beats"
    t_exit = f"loop exit within {cfg.exit_tolerance_beats} beat of a phrase line {UNCAL}"
    t_intro = f"B's intro section (audible to loop exit) {cfg.intro_bars} +/-{cfg.intro_tolerance_bars} bars {UNCAL}"
    if on_t is None:
        for s, lab, t in (("loop_set_first", "Loop prepared before the mix", t_first),
                          ("loop_length", "Loop length is musical", t_len),
                          ("exit_on_phrase", "Loop exited on the phrase", t_exit),
                          ("intro_length", "Intro stretched to length", t_intro)):
            ctx.skip(s, lab, t, "no loop was observed on the looped deck")
        return ctx.finish()
    if not ivb:
        ctx.skip("loop_set_first", "Loop prepared before the mix", t_first, "B was never audible")
    else:
        ctx.step("loop_set_first", "Loop prepared before the mix", on_t <= ivb[0][0], t_first,
                 {"lead_s": ivb[0][0] - on_t}, on_ids + tl.snap_id(ctx.b, ivb[0][0]))

    probe = off[0] - 0.01 if off else tl.end
    length = tl.loop_seconds(deck, probe)
    m = tracks.get(deck)
    why = ctx.v.grid_problem(deck) or (None if length else "loop positions or samplerate not reported")
    if why:
        ctx.skip("loop_length", "Loop length is musical", t_len, why, ids=on_ids)
    else:
        beats = length * m.file_bpm / 60
        power = 2.0 ** round(math.log2(beats))
        ctx.step("loop_length", "Loop length is musical",
                 abs(beats - power) <= cfg.length_tolerance_beats * max(1.0, power), t_len,
                 {"length_beats": beats}, on_ids)

    exit_t, exit_ids = (off[0], [off[2]]) if off else (None, [])
    if exit_t is None:
        c = close_of(ctx, deck)
        if c:
            exit_t, exit_ids = c["t"], c["ids"]
    why = ctx.v.phrase_problem(ref) or (None if exit_t is not None else "loop never exited or faded out")
    beat = None if why else tl.beat_at(ref, exit_t)
    if why or beat is None:
        ctx.skip("exit_on_phrase", "Loop exited on the phrase", t_exit, why or "position unavailable",
                 ids=exit_ids)
    else:
        d = beats_off_nearest_line(beat, 4 * tracks[ref].phrase_bars)
        ctx.step("exit_on_phrase", "Loop exited on the phrase", abs(d) <= cfg.exit_tolerance_beats,
                 t_exit, {"offset_beats": d}, exit_ids)

    why = ctx.v.grid_problem(deck) or (None if ivb and exit_t is not None else "intro or loop exit not observed")
    if why:
        ctx.skip("intro_length", "Intro stretched to length", t_intro, why)
    else:
        bars = (exit_t - ivb[0][0]) * tl.bpm_at(deck, ivb[0][0] + 0.1) / 240
        ctx.step("intro_length", "Intro stretched to length",
                 abs(bars - cfg.intro_bars) <= cfg.intro_tolerance_bars, t_intro, {"length_bars": bars},
                 tl.snap_id(ctx.b, ivb[0][0]) + exit_ids)
    phase_metrics(ctx)
    return ctx.finish()


def score_spinback(events, tracks, params=None, th=None) -> AttemptResult:
    ctx = Ctx("spinback", events, tracks, params, th)
    tl, tol = ctx.tl, ctx.th.spinback.trigger_tolerance_beats
    lab = deck_label(ctx.a)
    trig = sorted(tl.midi_of(lab + ".stems_a", press=True) + tl.midi_of(lab + ".stems_b", press=True))
    t_tr = f"trigger on A's final beat of the phrase (1 beat before the line) +/-{tol} beat {UNCAL}"
    t_b = f"B starts on the next one, within {tol} beat {UNCAL}"
    st = tl.start_of(ctx.b)
    line = None
    why = ctx.v.phrase_problem(ctx.a) or (None if trig else "no spinback/brake (Stems button) press in raw MIDI")
    if why:
        ctx.skip("trigger_on_last_beat", "Effect triggered on the final beat", t_tr, why)
    else:
        t = trig[0][0] - ctx.latency_s
        beat = tl.beat_at(ctx.a, t, until=t)
        if beat is None:
            ctx.skip("trigger_on_last_beat", "Effect triggered on the final beat", t_tr,
                     "A position unavailable", ids=[trig[0][3]])
        else:
            every = 4 * tracks[ctx.a].phrase_bars
            line = round((beat + 1) / every) * every
            off = beat - (line - 1)
            ctx.step("trigger_on_last_beat", "Effect triggered on the final beat", abs(off) <= tol,
                     t_tr, {"offset_beats": off}, [trig[0][3]])
    if line is None or st is None or st["source"] != "midi":
        ctx.skip("b_on_next_one", "B started on the next one", t_b,
                 why or "trigger or raw MIDI Play press of B not observed")
    else:
        t = st["t"] - ctx.latency_s
        beat = tl.beat_at(ctx.a, t, until=trig[0][0] - ctx.latency_s)
        ctx.step("b_on_next_one", "B started on the next one", abs(beat - line) <= tol, t_b,
                 {"offset_beats": beat - line}, st["ids"] + [trig[0][3]])
    closed = close_of(ctx, ctx.a)
    target = (f"A closed no later than {ctx.th.spinback.a_close_grace_s} s after B starts "
              "(the source gives no timing for 'noise')")
    if closed is None or st is None:
        ctx.skip("a_closed", "A closed before the effect became noise", target, "A close or B start not observed")
    else:
        ctx.step("a_closed", "A closed before the effect became noise",
                 closed["t"] <= st["t"] + ctx.th.spinback.a_close_grace_s, target + " " + UNCAL,
                 {"a_close_minus_b_start_s": closed["t"] - st["t"]}, closed["ids"] + st["ids"])
    if trig and closed:
        ctx.metrics["effect_length_s"] = closed["t"] - trig[0][0]
    return ctx.finish()
