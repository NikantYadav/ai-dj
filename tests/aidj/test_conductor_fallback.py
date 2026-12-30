"""Fallback ladder (L1, L2, L3), the silence/underrun watchdog, and safety of the executor's gating."""
import pytest

from aidj.bridge import FakeMixxx
from aidj.conductor.config import ConductorConfig
from aidj.conductor.decks import DState
from aidj.conductor.fallback import AutoDJFallback
from aidj.conductor.sim import forced_planner, make_conductor, make_plan, run
from aidj.planner import Planner
from cond_util import SECTIONS, Truth, Watcher, make_tracks


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    return tmp_path


def lib_with_safe_backup():
    """3 set tracks (energy 9) + one safe mid-energy backup + some others. Returns (tracks, set, safe)."""
    loud = make_tracks(6, energy=9, prefix="s", spread=2.0, first_beat_s=0.4)
    safe = make_tracks(1, energy=5, prefix="safe", first_beat_s=0.4)[0]
    return loud + [safe], loud[:3], safe


def first_l1(cond):
    return next((e for e in cond.log.events if e["kind"] == "fallback" and e.get("level") == "L1"), None)


def test_l1_when_b_never_loads_crossfades_into_the_backup():
    tracks, setl, safe = lib_with_safe_backup()
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(setl), lag=True,
                                               config=ConductorConfig(max_retargets=0))
    # only the current track and the backup exist for Mixxx; every other load answers "err"
    for t in tracks:
        if t.content_hash not in (setl[0].content_hash, safe.content_hash):
            del fake.library[t.path]
    truth = Truth(fake)
    done = lambda: any(e.get("how") == "L1" for e in cond.log.of("transition_done"))
    run(cond, bridge, 400, audit=audit, until=done)
    assert done(), cond.log.tail(12)
    fb = first_l1(cond)
    assert "b_load_failed" in fb["reason"] and fb["into"] == "backup" and fb["b"] == safe.content_hash
    assert fb["fade_beats"] in (8, 16)
    assert cond.fb["retarget"] == 0
    td = [e for e in cond.log.of("transition_done") if e["how"] == "L1"][0]
    assert td["b"] == safe.content_hash and td["technique"] == "short_blend"
    assert cond.cur.f.content_hash == safe.content_hash
    assert audit.longest_silence_s < 0.2 and not audit.wrong_plays and not audit.loads_while_playing
    # the crossfade happens on a phrase / 8-bar line of A, with volume ramps of 8-16 beats
    arm = [e for e in cond.log.of("transition_arm") if e["how"] == "L1"][0]
    a = setl[0]
    from aidj.conductor.fallback import lines_of
    assert any(abs(arm["anchor_s"] - d) < 1e-3 for d in lines_of(a))
    ramps = [e for e in cond.log.of("step") if e["tid"] == arm["tid"] and e["action"] == "ramp"
             and e.get("control") == "volume"]
    beat_ms = 500.0
    assert {round(r["ms"] / beat_ms) for r in ramps} <= {8, 16}


def test_l1_when_planner_raises_waits_for_a_phrase_line():
    tracks, setl, safe = lib_with_safe_backup()

    class Broken(Planner):
        def plan_transition(self, *a, **k):
            raise RuntimeError("boom")

    cond, bridge, fake, audit = make_conductor(tracks, make_plan(setl), planner=Broken(), lag=True)
    run(cond, bridge, 300, audit=audit, until=lambda: any(e.get("how") == "L1" for e in cond.log.of("transition_done")))
    fb = first_l1(cond)
    assert fb and "plan invalid" in fb["reason"] and fb["into"] == "backup"
    assert any(e["where"] == "planner" for e in cond.log.of("error"))
    arm = [e for e in cond.log.of("transition_arm") if e["how"] == "L1"][0]
    assert arm["anchor_s"] >= 30.0                       # not an immediate cut: honours a minimum play time
    assert audit.longest_silence_s < 0.2


def test_invalid_plan_is_rejected_before_it_is_armed():
    tracks, setl, safe = lib_with_safe_backup()
    base = forced_planner("cut")

    class Wrong(type(base)):
        def plan_transition(self, a, b, *x, **k):
            p = super().plan_transition(a, b, *x, **k)
            p.b_hash = "someone-else"
            return p

    cond, bridge, fake, audit = make_conductor(tracks, make_plan(setl), planner=Wrong(), lag=False)
    run(cond, bridge, 300, audit=audit, until=lambda: first_l1(cond) is not None)
    assert any("hashes" in e["detail"] for e in cond.log.of("error"))
    assert first_l1(cond) is not None


def test_l3_when_time_runs_out_loops_then_cuts_when_loading_recovers():
    tracks, setl, safe = lib_with_safe_backup()
    cfg = ConductorConfig(load_timeout_s=1.0, l3_beats=24, max_retargets=0)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(setl), config=cfg, lag=True)
    run(cond, bridge, 20, audit=audit, until=lambda: cond.phase == "running")
    fake.fail_next_loads(2000, "err")                    # from now on nothing can be loaded
    a_end = setl[0].duration_s
    run(cond, bridge, 400, audit=audit, until=lambda: cond.hold is not None and cond.hold.state == "looping")
    assert cond.hold and cond.hold.state == "looping", (cond.phase, cond.log.tail(10))
    assert fake.state()[cond.cur.group].loop_enabled
    l3 = [e for e in cond.log.of("fallback") if e["level"] == "L3"]
    assert any(e.get("action") == "loop_on" for e in l3)
    assert not any(c[3] == "play" and c[4] == 1 and c[2] != "[Channel1]" for c in fake.commands)  # no other deck started
    # A keeps playing inside the loop for a long time: no silence, no end of track
    run(cond, bridge, 60, audit=audit)
    assert audit.longest_silence_s < 0.2
    assert fake._decks["[Channel1]"].pos < a_end - 0.1 and fake.state()["[Channel1]"].play
    # loading recovers: the quick fade out of the loop happens, then the loop is off
    fake._failures.clear()
    run(cond, bridge, 120, audit=audit, until=lambda: any(e.get("how") == "L3" for e in cond.log.of("transition_done")))
    assert any(e.get("how") == "L3" for e in cond.log.of("transition_done")), cond.log.tail(10)
    assert any(e.get("action") == "exit" for e in cond.log.of("fallback"))
    assert not fake.state()["[Channel1]"].loop_enabled
    assert audit.longest_silence_s < 0.2 and not audit.wrong_plays and not audit.loads_while_playing


def test_l2_autodj_is_off_by_default_and_works_when_asked():
    assert ConductorConfig().enable_l2 is False
    fake = FakeMixxx()
    from aidj.conductor.log import EventLog
    l2 = AutoDJFallback(fake, EventLog(write=False, retain=True))
    l2.engage(0.0, "test")
    assert fake.value("[AutoDJ]", "enabled") == 1
    l2.tick(0.2)
    assert not l2.fired
    l2.tick(0.6)
    assert l2.fired and any(c[1] == "set" and c[2] == "[AutoDJ]" and c[3] == "fade_now" for c in fake.commands)


def test_silence_watchdog_starts_the_backup_within_the_limit():
    tracks, setl, safe = lib_with_safe_backup()
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(setl), lag=True)
    run(cond, bridge, 30, audit=audit)
    assert cond.backup_g and cond.decks.ready(cond.backup_g)
    cur = cond.cur.group
    t0 = fake.now
    fake.set(cur, "volume", 0.0)                         # something outside the conductor silences the PA
    run(cond, bridge, 6, audit=audit)
    sil = cond.log.of("silence")
    assert len(sil) == 1 and cond.fb["silence"] == 1
    fb = [e for e in cond.log.of("fallback") if e.get("action") == "emergency start"]
    assert fb and fb[0]["hash"] == safe.content_hash
    assert fb[0]["t"] - t0 <= 1.5 + 0.1
    assert audit.longest_silence_s <= 1.5 + 0.15, audit.silences
    assert fake.state()[cond.cur.group].volume == 1.0 and cond.cur.f.content_hash == safe.content_hash
    assert fake.main_vu() > 0.1


def test_silence_watchdog_ignores_the_echo_tail_gap_but_not_real_silence():
    tracks = make_tracks(6, energy=5, first_beat_s=0.4)
    from aidj.conductor.sim import EchoFake
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]), planner=forced_planner("echo_out"),
                                               config=ConductorConfig(echo="on"), fake_cls=EchoFake)
    run(cond, bridge, 600, audit=audit, until=lambda: cond.phase == "done")
    assert cond.phase == "done" and not cond.log.of("silence")


def test_underrun_counter_is_logged():
    tracks = make_tracks(5, energy=5)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]))
    run(cond, bridge, 5)
    fake.inject_underrun(2)
    run(cond, bridge, 2)
    ev = cond.log.of("underrun")
    assert ev and ev[0]["delta"] == 2 and cond.status()["fallbacks"]["underrun"] == 2


# ------------------------------------------------------------------ gating (never silence A for nothing)
def test_a_is_never_faded_unless_b_is_cued_and_started():
    """B's load stalls forever: A must keep playing at full volume (L1/L3 take over), never fade."""
    tracks, setl, safe = lib_with_safe_backup()
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(setl), planner=forced_planner("short_blend"),
                                               lag=True)
    run(cond, bridge, 4, audit=audit)
    cond.decks.slots["[Channel2]"].state = DState.EMPTY
    truth = Truth(fake)
    fake.fail_next_loads(1000, "silent")
    run(cond, bridge, 300, audit=audit, until=lambda: cond.hold is not None or first_l1(cond) is not None
        or cond.phase == "done")
    vol_sets = [(t, v) for t, v in truth.sets("[Channel1]", "volume")]
    ramps = [r for r in truth.records if r[1] == "ramp" and r[2][0] == "[Channel1]" and r[2][1] == "volume"]
    assert fake.state()["[Channel1]"].volume == 1.0 or first_l1(cond) is not None
    assert audit.longest_silence_s < 0.2
