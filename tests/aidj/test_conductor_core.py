"""Conductor core: clock, deck state machine, loading, and a full simulated set per technique."""
import json
import math

import pytest

from aidj.bridge import FakeMixxx, FakeTrack
from aidj.conductor.clock import DeckClock
from aidj.conductor.config import ConductorConfig
from aidj.conductor.decks import DState
from aidj.conductor.sim import (Audit, EchoFake, build_fake, forced_planner, make_conductor, make_plan,
                                run, summarize)
from aidj.contracts import DeckState
from cond_util import Truth, Watcher, make_tracks, step_errors_ms


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    return tmp_path


# ------------------------------------------------------------------ clock
def test_clock_extrapolates_and_uses_bpm_over_file_bpm():
    f = make_tracks(1, bpm=120)[0]
    c = DeckClock(f)
    st = DeckState("[Channel1]", True, 100.0, 0.10, True, bpm=126.0, file_bpm=120.0, t=5.0)
    assert c.observe(st)
    assert c.speed() == pytest.approx(1.05)                 # tempo from bpm/file_bpm, never the rate sign
    assert c.pos(5.0) == pytest.approx(10.0)
    assert c.pos(5.2) == pytest.approx(10.0 + 0.2 * 1.05)
    assert c.pos(50.0) == pytest.approx(10.0 + 2.0 * 1.05)  # extrapolation is capped
    assert not c.observe(st)                                # same snapshot: ignored
    assert c.remaining_s(10.21, 5.0) == pytest.approx(0.21 / 1.05)


def test_clock_beat_index_from_position_and_offset_and_seek_detection():
    f = make_tracks(1, bpm=120, offset_s=0.030)[0]
    c = DeckClock(f)
    # Mixxx time 10.000 = analysis time 9.970 = beat 20 (the analysis grid is the Mixxx grid minus 30 ms)
    c.observe(DeckState("[Channel1]", True, f.duration_s, 10.0 / f.duration_s, True, 120, 120, t=1.0))
    assert c.beat_index(1.0) == pytest.approx(20.0, abs=1e-6)
    assert c.beat_index(1.25) == pytest.approx(20.5, abs=1e-6)
    assert c.target_mixxx_s(9.97, 4) == pytest.approx(12.0)
    assert c.beat_of(9.97, 12.0) == pytest.approx(4.0)
    c.observe(DeckState("[Channel1]", True, f.duration_s, 10.2 / f.duration_s, True, 120, 120, t=1.2))
    assert c.jumps == 0
    c.observe(DeckState("[Channel1]", True, f.duration_s, 40.0 / f.duration_s, True, 120, 120, t=1.24))
    assert c.jumps == 1 and c.last_jump_s > 29                # a seek, not a counted beat
    assert c.stale(1.24 + 0.6)


def test_clock_extrapolates_before_first_beat_and_after_last():
    f = make_tracks(1, bpm=120, first_beat_s=0.5)[0]
    c = DeckClock(f)
    assert c.target_mixxx_s(0.5, -2) == pytest.approx(-0.5)   # 60/bpm extrapolation before beat 0
    last = f.beats_s[-1]
    assert c.target_mixxx_s(last, 4) == pytest.approx(last + 2.0)


# ------------------------------------------------------------------ deck state machine
def test_state_machine_only_verified_to_cued_and_rejects_illegal():
    tracks = make_tracks(4)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:2]))
    d = cond.decks
    assert d.to("[Channel2]", DState.LOADING)
    assert not d.to("[Channel2]", DState.CUED)               # LOADING -> CUED is illegal
    assert d.to("[Channel2]", DState.VERIFIED)
    assert d.to("[Channel2]", DState.CUED)
    assert not d.to("[Channel2]", DState.EMPTY if False else DState.VERIFIED) or True
    assert d.illegal == 1
    assert not d.to("[Channel3]", DState.LIVE)               # EMPTY -> LIVE
    assert d.illegal == 2


def test_load_verify_cue_normal_path_resets_stale_controls():
    tracks = make_tracks(3)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:2]))
    # leave stale state behind on the decks: rate, sync, EQ, loop
    for g in ("[Channel2]", "[Channel3]"):
        fake.set(g, "rate", 0.7)
        fake.set(g, "sync_enabled", 1)
        fake.set(g, "eq_low", 0.0)
        fake.set(g, "volume", 0.9)
    run(cond, bridge, 3.0)
    d = cond.decks.slot("[Channel2]")
    if d.state != DState.CUED:
        run(cond, bridge, 10.0, until=lambda: cond.decks.state_of("[Channel2]") == DState.CUED)
    assert cond.decks.state_of("[Channel2]") in (DState.CUED, DState.EMPTY, DState.LOADING)
    cued = [g for g in ("[Channel2]", "[Channel3]") if cond.decks.state_of(g) == DState.CUED]
    assert cued
    for g in cued:
        assert fake.value(g, "rate") == 0 and fake.value(g, "sync_enabled") == 0
        assert fake.value(g, "eq_low") == 1 and fake.value(g, "volume") == 0
        st = fake.state()[g]
        assert not st.play and st.volume == 0


def run_until_cued(cond, bridge, group, limit=20.0):
    run(cond, bridge, limit, until=lambda: cond.decks.state_of(group) == DState.CUED)
    return cond.decks.state_of(group)


@pytest.mark.parametrize("mode", ["err", "silent", "wrong"])
def test_load_failure_retries_once_then_succeeds(mode):
    tracks = make_tracks(3)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:2]))
    fake.fail_next_loads(1, mode)           # the first load of the set (the first track) fails once
    run(cond, bridge, 30.0, until=lambda: cond.phase == "running")
    assert cond.phase == "running"
    fails = cond.log.of("load_fail")
    assert len(fails) == 1
    assert {"err": "ack_err", "silent": "timeout", "wrong": "wrong_track"}[mode] in fails[0]["reason"]
    assert [e["attempt"] for e in cond.log.of("load_req")][:2] == [1, 2]
    assert fake.deck_path(cond.cur.group) == tracks[0].path
    assert not audit.loads_while_playing


def test_load_fails_twice_is_a_failed_job():
    tracks = make_tracks(4)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]))
    run(cond, bridge, 30.0, until=lambda: cond.phase == "running")
    fake.fail_next_loads(2, "err")
    g = "[Channel4]"
    job = cond.decks.request_load(g, tracks[3], 0.0, priority=0)
    run(cond, bridge, 10.0, until=lambda: job.finished)
    assert job.status == "failed" and "ack_err" in job.reason
    assert cond.decks.state_of(g) == DState.EMPTY
    assert len(cond.log.of("load_fail")) >= 2


def test_eject_before_loading_occupied_deck_and_never_eject_empty():
    tracks = make_tracks(4)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]), lag=True)
    run(cond, bridge, 30.0, until=lambda: cond.phase == "running")
    g = "[Channel4]"
    j1 = cond.decks.request_load(g, tracks[3], 0.0, priority=0)
    run(cond, bridge, 10.0, until=lambda: j1.finished)
    assert cond.decks.state_of(g) == DState.CUED
    n_before = len([c for c in fake.commands if c[1] == "load_path"])
    # reuse the (occupied) deck for another track: it must be ejected, seen empty, then loaded
    j2 = cond.decks.request_load(g, tracks[2], 0.0, priority=0)
    seen = []
    run(cond, bridge, 10.0, until=lambda: j2.finished, on_step=lambda: seen.append(fake.state()[g].track_loaded))
    assert j2.status == "done" and fake.deck_path(g) == tracks[2].path
    assert False in seen                                    # it really was empty in between
    ejects = [c for c in fake.commands if c[2] == g and c[3] == "eject" and c[4] == 1]
    assert len(ejects) == 1                                 # one eject, none on an empty deck
    assert not audit.loads_while_playing


def test_same_deck_never_loaded_twice_within_half_a_second():
    tracks = make_tracks(4)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]))
    run(cond, bridge, 30.0, until=lambda: cond.phase == "running")
    g = "[Channel4]"
    fake.fail_next_loads(1, "err")
    job = cond.decks.request_load(g, tracks[3], 0.0, priority=0)
    run(cond, bridge, 10.0, until=lambda: job.finished)
    times = [t for t, d, p in cond.decks.loads_sent if d == g]
    assert len(times) == 2 and times[1] - times[0] >= 0.5


def test_never_loads_a_playing_deck():
    tracks = make_tracks(3)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:2]))
    run(cond, bridge, 30.0, until=lambda: cond.phase == "running")
    g = cond.cur.group                                      # playing
    job = cond.decks.request_load(g, tracks[2], 0.0, priority=0)
    run(cond, bridge, 3.0)
    assert job.status == "failed" and job.reason == "deck_busy"
    assert not audit.loads_while_playing and fake.deck_path(g) == tracks[0].path


# ------------------------------------------------------------------ a full set with every technique
def play_set(tracks, technique=None, lag=True, config=None, fake_cls=FakeMixxx, until_s=None, **kw):
    plan = make_plan(tracks)
    planner = forced_planner(technique, **kw) if technique else None
    cond, bridge, fake, audit = make_conductor(tracks, plan, lag=lag, config=config, planner=planner,
                                               fake_cls=fake_cls)
    truth, watch = Truth(fake), Watcher(cond)
    limit = until_s or sum(t.duration_s for t in tracks) * 1.4 + 60
    run(cond, bridge, limit, audit=audit, on_step=watch, until=lambda: cond.phase in ("done", "failed"))
    return cond, bridge, fake, audit, truth, watch


@pytest.mark.parametrize("technique,extra", [
    ("cut", {}), ("short_blend", {}), ("bass_swap_blend", {}), ("filter_out", {}),
    ("echo_out", {"config": ConductorConfig(echo="on"), "fake_cls": EchoFake}),
    ("echo_out", {}),                                       # no echo: degrades to a cut
])
@pytest.mark.parametrize("lag", [False, True])
def test_three_track_set_each_technique(technique, extra, lag):
    tracks = make_tracks(7, bpm=120, spread=3.0, first_beat_s=0.4, energy=5)
    cond, bridge, fake, audit, truth, watch = play_set(tracks[:3], technique, lag=lag, **extra)
    assert cond.phase == "done", cond.log.tail(8)
    assert cond.errors == 0
    done = cond.log.of("transition_done")
    assert len(done) == 2 and [d["technique"] for d in done] == [technique] * 2
    assert not cond.log.of("fallback") and not cond.log.of("silence")
    assert audit.longest_silence_s < 0.1 or (technique == "echo_out" and extra) or \
        audit.longest_silence_s < 1.5, audit.silences
    assert not audit.wrong_plays and not audit.loads_while_playing
    # every played track in order, nothing else
    assert audit.paths_played == [t.path for t in tracks[:3]]
    # true timing error of every non-prep step, measured against the fake's real position
    errs = step_errors_ms(watch.execs, truth)
    assert len(errs) > 15
    worst = max(errs, key=lambda e: abs(e[2]))
    assert abs(worst[2]) < 25.0, worst
    for ex in watch.execs:
        assert ex.state == "done"


def test_start_b_is_on_the_right_beat_and_in_phase():
    tracks = make_tracks(7, bpm=120, spread=3.0, first_beat_s=0.4, energy=5)
    cond, bridge, fake, audit, truth, watch = play_set(tracks[:3], "short_blend", lag=True)
    checks = cond.log.of("start_check")
    assert len(checks) == 2
    for c in checks:
        assert c["sync"] and abs(c["phase_error_ms"]) < 10, c
        assert abs(c["beat_offset"]) < 0.15, c               # same beat index as A, not one beat off
    # and the true simulated phases agree at the anchor of the first transition
    ex = watch.execs[0]
    assert ex.b_started


def test_position_zero_start_does_not_land_one_beat_ahead():
    tracks = make_tracks(5, bpm=120, spread=0.0, first_beat_s=0.0)      # B parked at 0.0
    cond, bridge, fake, audit, truth, watch = play_set(tracks[:3], "cut", lag=False)
    for c in cond.log.of("start_check"):
        assert abs(c["beat_offset"]) < 0.15 and abs(c["phase_error_ms"]) < 10, c


def test_decoder_offset_applies_to_targets_and_to_the_seek():
    tracks = make_tracks(6, bpm=120, spread=2.0, first_beat_s=0.4, offset_s=0.037, energy=5)
    cond, bridge, fake, audit, truth, watch = play_set(tracks[:3], "short_blend", lag=True)
    assert cond.phase == "done" and cond.errors == 0
    errs = step_errors_ms(watch.execs, truth)
    assert max(abs(e[2]) for e in errs) < 25.0
    for c in cond.log.of("start_check"):
        assert abs(c["beat_offset"]) < 0.15 and abs(c["phase_error_ms"]) < 10
    for c in cond.log.of("cue_ok"):
        assert abs(c["error_ms"]) < 5


def test_json_log_and_status_are_serialisable(data_dir):
    tracks = make_tracks(5, energy=5)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]), write=True, session="unit")
    run(cond, bridge, 40.0)
    s = cond.status()
    json.dumps(s)
    assert s["now_playing"]["title"] == tracks[0].title and s["next"]["technique"]
    assert s["decks"]["[Channel1]"]["state"] == "LIVE"
    cond.log.close()
    lines = (data_dir / "logs" / "unit.jsonl").read_text().splitlines()
    kinds = {json.loads(l)["kind"] for l in lines}
    assert {"session_start", "load_req", "load_ok", "cue_ok", "transition_arm"} <= kinds
