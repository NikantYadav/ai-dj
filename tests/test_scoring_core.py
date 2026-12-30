"""Beat math, timeline, validity rules, slicing, report and Camelot."""
import math

import pytest

from djteacher.contracts import Event, beat_index, phase_ms, wrap_phase
from djteacher.scoring import (SCORERS, build_transition_report, camelot, key_relation,
                               load_thresholds, resolve_scorer, score_attempt)
from djteacher.scoring import simulate as S
from djteacher.scoring.timeline import Timeline

A, B = S.A, S.B


SCORER_OF = {"d9": "cut", "ddjp_phrase": "bass_swap", "one_minute_hold": "beatmatch",
             "phrase_launch": "beatmatch"}


def run(sim, drill=None):
    events, tracks, params = sim
    return score_attempt(drill or SCORER_OF.get(params.get("variant"), "fade"), events, tracks, params)


def status(result):
    return {s.step_id: s.status for s in result.steps}


def step(result, step_id):
    return next(s for s in result.steps if s.step_id == step_id)


# ------------------------------------------------------------------ hand-computed beat math

def test_phase_wrap():
    assert wrap_phase(0.9) == pytest.approx(-0.1)
    assert wrap_phase(-0.9) == pytest.approx(0.1)
    assert wrap_phase(0.5) == -0.5


def test_rate_changes_phase_ms_not_beat_index():
    assert phase_ms(0.1, 120.0) == pytest.approx(50.0)
    assert phase_ms(0.1, 129.6) == pytest.approx(46.296, abs=1e-3)  # +8%
    assert beat_index(10.5, 0.5, 120.0) == pytest.approx(20.0)      # no rate argument at all


def test_timeline_beats_at_plus_8_percent():
    s = S.Sim()
    s.rate[B] = 0.08
    s.play(B, 0.0)
    ev = s.events(6.0)
    tl = Timeline(ev, s.tracks, load_thresholds())
    # 5 real s at 129.6 bpm = 10.8 beats = 5.4 s of track time
    assert tl.beat_at(B, 5.0) == pytest.approx(10.8, abs=1e-3)
    assert tl.pos_at(B, 5.0) == pytest.approx(0.5 + 5.4, abs=1e-3)


@pytest.mark.parametrize("offset", [30, -30])
def test_phase_sign_positive_means_b_behind(offset):
    r = run(S.sim_beatmatch(phase_offset_ms=offset))
    assert r.metrics["phase_signed_ms_median"] == pytest.approx(offset, abs=0.5)
    assert r.metrics["phase_error_ms_p50"] == pytest.approx(30, abs=0.5)


# ------------------------------------------------------------------ timeline

def test_seek_discarded_nudge_and_jitter_are_not_seeks():
    s = S.Sim(jitter_s=0.008)
    s.play(A, 0.0)
    s.play(B, 0.0)
    s.nudge(B, 3.0, 0.05)
    tl = Timeline(s.events(6.0), s.tracks, load_thresholds())
    assert tl.decks[A].clean.all() and tl.decks[B].clean.all()

    s.seek(B, 4.0, 30.0)
    tl = Timeline(s.events(6.0), s.tracks, load_thresholds())
    bad = tl.decks[B].t[~tl.decks[B].clean]
    assert len(bad) and bad.min() >= 3.9 and bad.max() <= 4.4
    assert tl.decks[A].clean.all()


def test_post_seek_flag():
    s = S.Sim()
    s.seek(A, 20.0, 100.0)
    r = run(S.sim_fade(sim=s))
    assert "post_seek_samples_discarded" in r.validity
    assert "post_seek_samples_discarded" not in run(S.sim_fade()).validity


def test_none_values_and_jitter_tolerated():
    events, tracks, params = S.sim_fade(sim=S.Sim(jitter_s=0.006))
    snaps = [e for e in events if e.kind == "snap" and e.data["group"] != "[Main]"]
    for i, e in enumerate(snaps[::23]):
        e.data["v"][list(e.data["v"])[i % 6]] = None
    r = score_attempt("fade", events, tracks, params)
    assert status(r)["start_on_phrase"] == "pass"
    assert status(r)["b_rise_length"] == "pass"


# ------------------------------------------------------------------ validity table

def test_sync_set_before_the_attempt_is_still_seen():
    events, tracks, params = S.sim_beatmatch(sync=True)
    assert any(e.data.get("key") == "sync_enabled" and e.data["value"] == 1 and e.t < 0 for e in events)
    r = score_attempt("SB.D5.hold", events, tracks, params)
    assert status(r)["phase_held"] == status(r)["tempo_matched"] == "not_observed"
    assert "sync_enabled" in r.validity and r.passed is None
    rep = build_transition_report(r, tracks)
    assert rep.sync_used is True
    assert rep.phase_error_ms_p50 is rep.phase_error_ms_p95 is rep.tempo_error_pct is None
    assert rep.drift_events == []


def test_unknown_sync_is_not_treated_as_off():
    events, tracks, params = S.sim_beatmatch()
    events = [e for e in events if e.data.get("key") != "sync_enabled"]
    r = score_attempt("beatmatch", events, tracks, params)
    assert status(r)["phase_held"] == "not_observed"
    assert "state_unknown:sync_enabled:deck2" in r.validity
    assert build_transition_report(r, tracks).sync_used is None


def test_quantize_hides_phase_but_not_raw_press_timing():
    r = run(S.sim_beatmatch(quantize=True))
    assert status(r)["phase_held"] == "not_observed" and "quantize_on" in r.validity
    assert status(r)["tempo_matched"] == "pass"
    assert r.metrics.get("phase_error_ms_p50") is None
    r = run(S.sim_beatmatch(quantize=True, variant="phrase_launch", seconds=10))
    assert status(r)["launch_on_phrase"] == "pass"


@pytest.mark.parametrize("meta", [{"anchor_s": None}, {"anchor_verified": False}])
def test_no_verified_anchor_no_bar_or_phrase_scores(meta):
    tracks = {A: S.track(1, **meta), B: S.track(2)}
    r = run(S.sim_fade(sim=S.Sim(tracks)))
    for sid in ("start_on_phrase", "b_rise_length", "a_fall_length"):
        assert status(r)[sid] == "not_observed"
    assert step(r, "b_rise_length").measured["length_s"] > 0
    assert "no_anchor:deck1" in r.validity and r.metrics.get("bar_range") is None
    assert status(run(S.sim_cut("d9", sim=S.Sim(tracks))))["a_close_on_one"] == "not_observed"


def test_no_phrase_length_keeps_bar_scores():
    r = run(S.sim_fade(sim=S.Sim({A: S.track(1, phrase_bars=None), B: S.track(2)})))
    assert status(r)["start_on_phrase"] == "not_observed"
    assert status(r)["b_rise_length"] == "pass"


def test_unreliable_grid_blames_grid():
    r = run(S.sim_beatmatch(tempo_err_pct=0.5, sim=S.Sim({A: S.track(1), B: S.track(2, grid_reliable=False)})))
    assert status(r)["phase_held"] == status(r)["tempo_matched"] == "not_observed"
    assert "grid_unreliable:deck2" in r.validity
    assert build_transition_report(r, {A: S.track(1), B: S.track(2, grid_reliable=False)}
                                   ).grid_confidence == "unreliable"


def test_variable_tempo_cut_uses_hotcue():
    tracks = {A: S.track(1, variable_tempo=True), B: S.track(2)}
    r = run(S.sim_cut("d9", sim=S.Sim(tracks)))
    assert status(r)["a_close_on_one"] == "not_observed"  # no hand-set cue
    s = S.Sim(tracks)
    s.ctl(-0.5, A, "hotcue_2_position", (0.5 + 16.0) * 2 * S.SR)  # the cut point, 32 beats in
    r = run(S.sim_cut("d9", sim=s))
    assert status(r)["a_close_on_one"] == status(r)["b_open_on_one"] == "pass"
    assert step(r, "b_open_on_one").measured["reference"] == "hot cue"
    s = S.Sim(tracks)
    s.ctl(-0.5, A, "hotcue_2_position", (0.5 + 16.0) * 2 * S.SR)
    assert status(run(S.sim_cut("d9", 0.5, sim=s)))["b_open_on_one"] == "fail"


def test_level_pass_alone_never_passes_an_attempt():
    r = run(S.sim_beatmatch(sync=True))
    assert r.passed is None and status(r)["no_clipping"] == "not_observed"


# ------------------------------------------------------------------ slicing, ids, API

def test_multiple_attempts_selected_by_id():
    ev1, tracks, params = S.sim_fade(good=False)
    ev2 = S.sim_fade(good=True)[0]
    shift = max(e.t for e in ev1) + 5
    ev2 = [Event(id="x" + e.id, t=e.t + shift, src=e.src, kind=e.kind,
                 data={**e.data, "attempt_id": "att2"} if e.kind == "mark" else e.data)
           for e in ev2 if not (e.kind == "ctl" and e.t < 0)]
    log = ev1 + ev2
    last = score_attempt("L2.D6", log, tracks, params)
    first = score_attempt("L2.D6", log, tracks, {**params, "attempt_id": "att1"})
    assert last.attempt_id == "att2" and last.passed is True
    assert first.attempt_id == "att1" and first.passed is False
    assert last.drill_id == "L2.D6"


def test_catalogue_ids_resolve():
    from djteacher.catalog import load_catalog
    for card in load_catalog().values():
        if card.scorer:
            name, _ = resolve_scorer(card.id)
            assert name == card.scorer, card.id
    assert resolve_scorer("SB.D5.launch")[1]["variant"] == "phrase_launch"
    assert resolve_scorer("L4.D8.DDJT")[1]["variant"] == "ddjt_4_into_8"
    assert resolve_scorer("L3.D14")[1]["variant"] == "end_to_end"
    assert set(SCORERS) >= {c.scorer for c in load_catalog().values() if c.scorer}
    with pytest.raises(ValueError):
        resolve_scorer("L9.GRID")


def test_transition_report_fields_and_event_ids():
    events, tracks, params = S.sim_bass_swap(double_bass_bars=2)
    r = score_attempt("L4.D8.DDJP", events, tracks, params)
    rep = build_transition_report(r, tracks)
    assert rep.bass_clash_bars == pytest.approx(2.0, abs=0.1)
    assert rep.phase_error_ms_p50 == pytest.approx(0, abs=1) and rep.phase_error_ms_p95 is not None
    assert rep.tempo_error_pct == pytest.approx(0, abs=1e-6)
    assert rep.sync_used is False and rep.grid_confidence == "verified"
    assert rep.key_relation.startswith("8A->9A (adjacent)")
    assert rep.bar_range[0] < rep.bar_range[1]
    ids = {e.id for e in events}
    assert rep.event_ids and set(rep.event_ids) <= ids
    for s in rep.steps:
        assert set(s.event_ids) <= set(rep.event_ids)


def test_clip_events_and_drift_reported():
    s = S.Sim()
    s.set("[Main]", "peak_indicator", 1, 10.0)
    s.set("[Main]", "peak_indicator", 0, 11.0)
    events, tracks, params = S.sim_beatmatch(tempo_err_pct=0.4, sim=s)
    r = score_attempt("beatmatch", events, tracks, params)
    rep = build_transition_report(r, tracks)
    assert status(r)["no_clipping"] == "fail"
    assert rep.clip_events[0]["duration_s"] == pytest.approx(1.0, abs=0.1)
    assert rep.drift_events[0]["slope_ms_per_s"] == pytest.approx(-4.0, abs=0.2)  # B fast
    assert set(rep.event_ids) <= {e.id for e in events}


def test_camelot():
    expected = {"Am": "8A", "C": "8B", "Cm": "5A", "Ebm": "2A", "Db": "3B", "F♯m": "11A",
                "B": "1B", "Abm": "1A", "E": "12B", "G": "9B", "8a": "8A"}
    for text, code in expected.items():
        assert camelot(text) == code, text
    assert camelot(None) is None and camelot("H") is None
    assert "relative" in key_relation("Am", "C")
    assert "adjacent" in key_relation("E", "B")       # 12B -> 1B wraps
    assert "not a standard" in key_relation("Am", "Ebm")


def test_every_target_present_and_measured_keys_carry_units():
    cases = (("fade", S.sim_fade()), ("cut", S.sim_cut("d9")), ("bass_swap", S.sim_bass_swap()),
             ("beatmatch", S.sim_beatmatch()))
    units = ("_ms", "_s", "beat", "bar", "vu", "param", "fraction", "pct", "value", "count")
    for drill, sim in cases:
        for st in run(sim, drill).steps:
            assert st.target
            for k, v in st.measured.items():
                if isinstance(v, float):
                    assert any(u in k for u in units), k
