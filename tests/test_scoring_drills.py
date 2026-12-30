"""One good and one bad synthetic attempt per scorer."""
import pytest

from djteacher.scoring import score_attempt
from djteacher.scoring import simulate as S

A, B = S.A, S.B


def run(scorer, sim, **extra):
    events, tracks, params = sim
    r = score_attempt(scorer, events, tracks, {**params, **extra})
    ids = {e.id for e in events}
    assert all(set(s.event_ids) <= ids for s in r.steps)
    return {s.step_id: s for s in r.steps}, r


def check(steps, expected):
    for sid, want in expected.items():
        assert steps[sid].status == want, (sid, steps[sid])


def test_levels():
    st, r = run("levels", S.sim_fade())
    check(st, {"no_clipping": "pass", "handoff_vu_jump": "pass", "loudness_lu": "not_observed"})
    assert r.passed is True and r.metrics["pregain"]["deck2_median"] == 1.0
    s = S.Sim()
    s.set(B, "vu_meter", 0.95)
    s.set(B, "peak_indicator", 1, 20.0)
    s.set(B, "peak_indicator", 0, 20.5)
    st, r = run("L0.levels", S.sim_fade(sim=s))
    check(st, {"no_clipping": "fail", "handoff_vu_jump": "fail"})
    assert r.passed is False


def test_cue_play():
    st, r = run("L1.D3", S.sim_cue_play())
    check(st, {"cue_press_timing": "pass", "play_press_timing": "pass", "steady_count": "pass"})
    st, r = run("cue_play", S.sim_cue_play([10, -90, 0, 5, 100]))
    check(st, {"cue_press_timing": "fail", "play_press_timing": "fail", "steady_count": "pass"})
    assert st["cue_press_timing"].measured["offsets_ms"] == pytest.approx([10, -90, 0, 5], abs=0.5)
    assert st["play_press_timing"].measured["offset_ms"] == pytest.approx(100, abs=0.5)


def test_cue_play_latency_and_quantize():
    st, _ = run("cue_play", S.sim_cue_play([80] * 5))
    assert st["play_press_timing"].status == "fail"
    st, r = run("cue_play", S.sim_cue_play([80] * 5), latency_ms=80)
    check(st, {"cue_press_timing": "pass", "play_press_timing": "pass"})
    st, r = run("cue_play", S.sim_cue_play(quantize=True))
    assert r.metrics["quantize_on"] is True and "quantize run" in st["play_press_timing"].note
    events, tracks, params = S.sim_cue_play()
    st, r = run("cue_play", ([e for e in events if e.data.get("name") != "deck2.cue"], tracks, params))
    assert st["cue_press_timing"].status == "not_observed" and r.passed is None


def test_song_map():
    def sim(beats, **meta):
        s = S.Sim({A: S.track(1, **meta), B: S.track(2)})
        for n, beat in enumerate(beats, 1):
            s.ctl(-0.5, A, f"hotcue_{n}_position", (0.5 + beat * 0.5) * 2 * S.SR)
        s.ctl(-0.5, A, "hotcue_8_position", -1)  # unset
        return s.events(1.0), s.tracks, {}
    st, r = run("L1.D2", sim([0, 32]))
    check(st, {"cue_1_on_bar:deck1": "pass", "cue_2_on_bar:deck1": "pass"})
    assert "cue_8_on_bar:deck1" not in st and r.passed is True
    st, _ = run("song_map", sim([0, 30]))
    check(st, {"cue_2_on_bar:deck1": "fail"})
    assert st["cue_2_on_bar:deck1"].measured["offset_beats"] in (pytest.approx(2), pytest.approx(-2))
    st, r = run("song_map", sim([0, 30], anchor_s=None))
    check(st, {"cue_2_on_bar:deck1": "not_observed"})
    assert r.passed is None


def test_fade():
    for bars in (8, 16):
        st, r = run("L2.D6", S.sim_fade(fade_bars=bars))
        check(st, {"start_on_phrase": "pass", "b_rise_length": "pass", "a_fall_length": "pass",
                   "rise_before_fall": "pass", "beatmatch": "not_observed", "recorded": "pass"})
        assert r.passed is True
    st, r = run("fade", S.sim_fade(good=False))
    check(st, {"start_on_phrase": "fail", "b_rise_length": "fail", "a_fall_length": "fail"})
    st, r = run("fade", S.sim_fade(sync=True))
    check(st, {"start_on_phrase": "pass", "beatmatch": "not_observed"})
    assert "sync_enabled" in r.validity and "phase_error_ms_p50" not in r.metrics


@pytest.mark.parametrize("variant", ["d9", "b1", "b2", "end_to_end", "fade_out", "stop_start"])
def test_cut_good_and_bad(variant):
    st, r = run("cut", S.sim_cut(variant))
    assert r.passed is True, r.steps
    st, r = run("cut", S.sim_cut(variant, error_beats=0.5))
    assert r.passed is False


def test_cut_details():
    st, _ = run("L3.D9", S.sim_cut("d9", error_beats=-2))
    assert st["b_open_on_one"].measured["beat_of_bar"] == 3
    assert st["b_open_on_one"].measured["offset_ms"] == pytest.approx(-1000, abs=60)
    st, r = run("L3.D9", S.sim_cut("d9", error_beats=1.3, random_points=True))
    assert st["a_close_on_one"].status == "not_observed" and st["a_close_on_one"].measured
    assert r.passed is None


def test_cut_needs_mixxx_to_move():
    """Knob pickup: raw MIDI moved but Mixxx did not -> no close is claimed."""
    events, tracks, params = S.sim_cut("d9")
    for e in events:
        if e.kind == "snap" and e.data["group"] == "[Main]":
            e.data["v"]["crossfader"] = -1.0
    st, _ = run("cut", (events, tracks, params))
    assert st["a_close_on_one"].status == "not_observed"


def test_decks_swapped():
    s = S.Sim()
    s.set(A, "volume", 0.0)
    s.play(B, 0.0)
    s.play(A, 16.0)
    s.ramp(A, "volume", 16.05, 32.0, 1.0)
    s.ramp(B, "volume", 32.2, 48.2, 0.0)
    st, r = run("fade", (s.events(52.0), s.tracks, {"deck_a": B, "deck_b": A}))
    check(st, {"start_on_phrase": "pass", "b_rise_length": "pass", "a_fall_length": "pass"})
    assert r.decks == {"A": 2, "B": 1}


def test_bass_swap():
    for drill in ("L4.D8.DDJP", "L4.D8.DDJT"):
        variant = "ddjt_4_into_8" if drill.endswith("T") else "ddjp_phrase"
        st, r = run(drill, S.sim_bass_swap(variant=variant))
        assert r.passed is True, r.steps
    st, r = run("bass_swap", S.sim_bass_swap(error_beats=2, double_bass_bars=2, boost=True,
                                             meter_jump=True))
    check(st, {"swap_on_boundary": "fail", "low_overlap": "fail", "no_boost": "fail",
               "meters_stable": "fail", "b_low_cut_on_entry": "pass"})


def test_beatmatch_hold():
    for drill in ("SB.D5.hold", "SB.D5.covered"):
        st, r = run(drill, S.sim_beatmatch())
        check(st, {"phase_held": "pass", "tempo_matched": "pass"})
    st, r = run("SB.D5.hold", S.sim_beatmatch(tempo_err_pct=0.4, phase_offset_ms=30))
    check(st, {"phase_held": "fail", "tempo_matched": "fail"})
    st, r = run("SB.D5.hold", S.sim_beatmatch(seconds=20))
    check(st, {"phase_held": "not_observed"})


def test_beatmatch_half_time():
    s = S.Sim({A: S.track(1, file_bpm=128), B: S.track(2, file_bpm=64)})
    st, r = run("SB.D5.hold", S.sim_beatmatch(sim=s))
    check(st, {"phase_held": "not_observed", "tempo_matched": "pass"})
    assert "phase_error_ms_p50" not in r.metrics


def test_beatmatch_nudges_and_pitch_moves():
    s = S.Sim()
    for t in (20.0, 25.0, 30.0):
        s.nudge(B, t, 0.002)
    for i in range(10):
        s.midi(40 + i * 0.05, "deck2.pitch", 8000 + i)
    st, r = run("SB.D5.hold", S.sim_beatmatch(sim=s))
    assert r.metrics["nudges"]["count"] == 3 and r.metrics["pitch_fader_moves"]["count"] == 1


def test_beatmatch_launch_and_recovery():
    st, _ = run("SB.D5.launch", S.sim_beatmatch(variant="phrase_launch", seconds=10))
    check(st, {"launch_on_phrase": "pass"})
    st, _ = run("SB.D5.launch", S.sim_beatmatch(variant="phrase_launch", seconds=10,
                                                launch_error_beats=0.4))
    check(st, {"launch_on_phrase": "fail"})
    st, _ = run("SB.D5.recovery", S.sim_beatmatch(variant="recovery", seconds=30, knockout=8,
                                                  recover_after=5))
    check(st, {"recovered": "pass"})
    assert st["recovered"].measured["recovery_s"] == pytest.approx(5.2, abs=0.5)
    st, _ = run("SB.D5.recovery", S.sim_beatmatch(variant="recovery", seconds=30, knockout=8))
    check(st, {"recovered": "fail"})
    st, _ = run("SB.D5.recovery", S.sim_beatmatch(variant="recovery", seconds=30))
    check(st, {"recovered": "not_observed"})
    events, tracks, _ = S.sim_beatmatch(tempo_err_pct=3)  # no explicit variant: the id decides
    st, r = run("SB.D5.home", (events, tracks, {}))
    check(st, {"named_faster_deck": "not_observed"})
    assert r.passed is None
    st, _ = run("SB.D4", (*S.sim_beatmatch()[:2], {}))
    check(st, {"tempo_matched": "pass"})


def test_filter_fade():
    st, r = run("L5.D10", S.sim_filter_fade())
    check(st, {"start_on_phrase": "pass", "b_bass_reduced": "pass", "sweep_length": "pass",
               "fader_before_extreme": "pass", "filter_recentred": "pass"})
    st, r = run("filter_fade", S.sim_filter_fade(good=False))
    check(st, {"b_bass_reduced": "fail", "sweep_length": "fail", "fader_before_extreme": "fail",
               "filter_recentred": "fail"})


@pytest.mark.parametrize("drill,variant", [("L6.D11.DDJP", "ddjp"), ("L6.D11.DDJT", "ddjt")])
def test_echo_out(drill, variant):
    sid = "b_on_downbeat_after_close" if variant == "ddjp" else "b_on_repeat"
    st, r = run(drill, S.sim_echo_out(variant=variant))
    check(st, {"echo_before_close": "pass", sid: "pass", "echo_off": "pass",
               "final_word": "not_observed"})
    st, r = run(drill, S.sim_echo_out(good=False, variant=variant))
    check(st, {sid: "fail", "echo_off": "fail"})


def test_loop_blend():
    st, r = run("L7.D12", S.sim_loop_blend())
    check(st, {"loop_set_first": "pass", "loop_length": "pass", "exit_on_phrase": "pass",
               "intro_length": "pass"})
    st, r = run("loop_blend", S.sim_loop_blend(good=False))
    check(st, {"loop_set_first": "fail", "loop_length": "fail", "exit_on_phrase": "fail",
               "intro_length": "fail"})


def test_spinback():
    st, r = run("L8.D13", S.sim_spinback())
    check(st, {"trigger_on_last_beat": "pass", "b_on_next_one": "pass", "a_closed": "pass"})
    st, r = run("spinback", S.sim_spinback(error_beats=0.5))
    check(st, {"trigger_on_last_beat": "fail", "b_on_next_one": "fail"})
    events, tracks, params = S.sim_spinback()
    st, _ = run("spinback", ([e for e in events if e.data.get("name") != "deck1.stems_a"],
                             tracks, params))
    check(st, {"trigger_on_last_beat": "not_observed"})


def test_empty_log_observes_nothing():
    tracks = {A: S.track(1), B: S.track(2)}
    from djteacher.scoring import SCORERS
    for name, fn in SCORERS.items():
        r = fn([], tracks, {})
        assert r.passed is None, (name, [s for s in r.steps if s.status != "not_observed"])


def test_tempo_never_comes_from_rate_and_pitch_moves_are_not_nudges():
    events, tracks, params = S.sim_beatmatch(tempo_err_pct=0.4)
    for e in events:
        if e.kind == "snap" and e.data["group"] == B:
            assert e.data["v"]["rate"] < 0          # RateDir 1: faster deck, negative rate
            e.data["v"]["rate"] = 1.7               # sync can push it past +/-1
    st, _ = run("beatmatch", (events, tracks, params))
    assert st["tempo_matched"].measured["tempo_error_pct"] == pytest.approx(0.4, abs=1e-3)
    s = S.Sim()
    s.nudge(B, 20.0, 0.002)
    for i in range(5):
        s.midi(20.0 + i * 0.05, "deck2.pitch", 8000 + i)
    _, r = run("beatmatch", S.sim_beatmatch(sim=s))
    assert r.metrics["nudges"]["count"] == 0 and r.metrics["pitch_fader_moves"]["count"] == 1


def _end_to_end(a_stop_beat, b_beat=64):
    s = S.Sim({A: S.track(1, phrase_bars=8), B: S.track(2)})
    s.set(B, "volume", 1.0)
    s.play(A, 0.0)
    s.stop(A, s.beats_s(A, a_stop_beat), press=False)
    s.play(B, s.beats_s(A, b_beat))
    return (s.events(s.beats_s(A, b_beat + 20)), s.tracks, {"variant": "end_to_end"})


def test_end_to_end_a_may_end_anywhere_before_bs_line():
    st, r = run("L3.D14", _end_to_end(36))
    check(st, {"b_start_on_one": "pass", "a_finished": "pass"})
    assert r.passed is True and "same_boundary" not in st
    st, _ = run("L3.D14", _end_to_end(70))
    check(st, {"b_start_on_one": "pass", "a_finished": "fail"})


def test_quantize_only_matters_on_deck_b():
    s = S.Sim()
    s.ctl(-0.5, A, "quantize", 1)
    st, r = run("SB.D5.hold", S.sim_beatmatch(sim=s))
    check(st, {"phase_held": "pass"})
    assert "quantize_on" not in r.validity and "quantize_on:deck1" in r.validity
    st, r = run("SB.D5.hold", S.sim_beatmatch(quantize=True))
    check(st, {"phase_held": "not_observed"})
    assert "quantize_on" in r.validity


def test_recovery_without_prior_lock_is_not_observed():
    st, _ = run("SB.D5.recovery", S.sim_beatmatch(variant="recovery", seconds=30, phase_offset_ms=100))
    check(st, {"recovered": "not_observed"})


def test_rise_before_fall_is_d6_only():
    st, r = run("L2.D7", S.sim_fade())
    assert "rise_before_fall" not in st and r.metrics["gap_s"] > 0
    assert "rise_before_fall" in run("L2.D6", S.sim_fade())[0]
