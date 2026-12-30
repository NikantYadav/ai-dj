"""Conductor controls and bookkeeping: skip, nudge, request, rate, pause/resume, status, tempo, end of set."""
import json
import threading
import time

import pytest

from aidj.conductor.config import ConductorConfig
from aidj.conductor.fallback import lines_of
from aidj.conductor.sim import forced_planner, make_conductor, make_plan, run
from aidj.planner import Planner
from aidj.planner.features import make_track
from cond_util import SECTIONS, Truth, Watcher, make_tracks


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    return tmp_path


class SpyPlanner(Planner):
    def __init__(self):
        self.replans = []

    def replan_next(self, played, current, pool, plan, nudge=0, request=None, now_s=0.0):
        self.replans.append(dict(played=list(played), current=current.content_hash, nudge=nudge,
                                 request=request, now_s=now_s))
        return super().replan_next(played, current, pool, plan, nudge, request, now_s=now_s)


def varied(n=10):
    out = []
    for i in range(n):
        cat = ["bollywood", "punjabi", "romantic_pop"][i % 3]
        out.append(make_track(f"v{i:02d}", bpm=100 + (i * 3) % 12, sections=list(SECTIONS), first_beat_s=0.4,
                              category=cat, language="punjabi" if cat == "punjabi" else "hindi",
                              energy_level=3 + (i % 6), key=["8A", "9A", "8B", "7A"][i % 4],
                              artist=f"singer{i}"))
    return out


def test_skip_transitions_on_the_next_8_bar_line_with_a_cut():
    tracks = varied(8)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:4]), lag=True)
    run(cond, bridge, 20, audit=audit)
    planned_anchor = cond.exec.plan.cue.a_out_s
    t_skip = bridge.now
    cond.skip()
    run(cond, bridge, 60, audit=audit, until=lambda: any(e.get("how") == "skip" for e in cond.log.of("transition_done")))
    td = [e for e in cond.log.of("transition_done") if e["how"] == "skip"]
    assert td and td[0]["technique"] == "cut"
    assert bridge.now - t_skip < 25                      # next 8-bar line, not the planned anchor
    arm = [e for e in cond.log.of("transition_arm") if e["how"] == "skip"][0]
    assert arm["anchor_s"] < planned_anchor - 5
    assert any(abs(arm["anchor_s"] - x) < 1e-3 for x in lines_of(tracks[0]) + tracks[0].downbeats_s)
    assert audit.longest_silence_s < 0.2 and not audit.wrong_plays
    assert cond.cur.f.content_hash == tracks[1].content_hash


def test_skip_uses_echo_when_available_and_ignored_mid_transition():
    tracks = varied(8)
    from aidj.conductor.sim import EchoFake
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:4]), lag=False,
                                               config=ConductorConfig(echo="on"), fake_cls=EchoFake)
    run(cond, bridge, 20, audit=audit)
    cond.skip()
    run(cond, bridge, 40, audit=audit, until=lambda: cond.exec is not None and cond.exec.kind == "skip" and cond.exec.b_started)
    assert cond.exec.plan.technique == "echo_out"
    cond.skip()                                          # a second skip while B is on air is ignored
    run(cond, bridge, 30, audit=audit)
    assert any(e.get("ignored") for e in cond.log.of("skip"))
    assert cond.transitions >= 1 and not audit.wrong_plays


def test_nudge_is_passed_to_replan_next_exactly_once_and_changes_the_next_track():
    tracks = varied(10)
    spy = SpyPlanner()
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:6]), planner=spy, lag=True)
    run(cond, bridge, 15, audit=audit)
    before = cond.next_f.content_hash
    cond.nudge(+1)
    run(cond, bridge, 3, audit=audit)
    assert [r["nudge"] for r in spy.replans] == [1]
    run(cond, bridge, 260, audit=audit, until=lambda: cond.transitions >= 2)
    assert [r["nudge"] for r in spy.replans][:2] == [1, 0]        # the second replan carries no nudge
    assert spy.replans[0]["now_s"] > 10                         # live replans pass the playhead
    assert cond.log.of("nudge") and not audit.wrong_plays and not audit.loads_while_playing
    # the track prepared on deck B was swapped if the nudge changed the choice, never started wrongly
    assert audit.longest_silence_s < 0.2


def test_nudge_mid_transition_is_deferred_until_it_is_done():
    tracks = varied(10)
    base = forced_planner("short_blend")

    class Spy(type(base)):
        replans = []

        def replan_next(self, played, current, pool, plan, nudge=0, request=None, now_s=0.0):
            self.replans.append(dict(nudge=nudge))
            return super().replan_next(played, current, pool, plan, nudge, request, now_s=now_s)

    spy = Spy()
    spy.replans = []
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:6]), planner=spy,
                                               lag=False)
    run(cond, bridge, 400, audit=audit, until=lambda: cond.exec is not None and cond.exec.b_started)
    n0 = len(spy.replans)
    cond.nudge(-1)
    run(cond, bridge, 0.5, audit=audit)
    assert len(spy.replans) == n0                       # not while B is already playing
    run(cond, bridge, 30, audit=audit, until=lambda: cond.transitions >= 1)
    run(cond, bridge, 1, audit=audit)
    assert [r["nudge"] for r in spy.replans][n0:n0 + 1] == [-1]


def test_request_filters_the_next_track():
    tracks = varied(12)
    spy = SpyPlanner()
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:6]), planner=spy, lag=True)
    run(cond, bridge, 12, audit=audit)
    cond.request({"category": ["punjabi"]})
    run(cond, bridge, 3, audit=audit)
    assert spy.replans and spy.replans[0]["request"] == {"category": ["punjabi"]}
    assert cond.next_f is not None and cond.next_f.category == "punjabi"
    assert cond.log.of("request")
    run(cond, bridge, 200, audit=audit, until=lambda: cond.transitions >= 1)
    assert cond.cur.f.category == "punjabi" and not audit.wrong_plays


def test_rate_is_logged_against_the_last_transition():
    tracks = varied(8)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]))
    run(cond, bridge, 400, audit=audit, until=lambda: cond.transitions >= 1)
    cond.rate(+1)
    cond.rate(-1)
    r = cond.log.of("rating")
    assert [x["value"] for x in r] == [1, -1] and r[0]["a"] == tracks[0].content_hash and r[0]["b"]
    assert r[0]["technique"]


def test_pause_issues_no_commands_and_resume_recovers():
    tracks = varied(8)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:4]), lag=True)
    run(cond, bridge, 30, audit=audit)
    n = len(fake.commands)
    cond.pause_ai()
    run(cond, bridge, 40, audit=audit)
    assert len(fake.commands) == n                       # Mixxx keeps playing, the conductor says nothing
    assert fake.state()[cond.cur.group].play
    assert cond.status()["paused"] is True
    cond.resume()
    run(cond, bridge, 400, audit=audit, until=lambda: cond.transitions >= 1)
    assert cond.transitions >= 1 and not audit.wrong_plays and audit.longest_silence_s < 0.2


def test_pause_through_a_whole_transition_resumes_cleanly():
    tracks = varied(8)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:4]), planner=forced_planner("short_blend"),
                                               lag=False)
    run(cond, bridge, 400, audit=audit, until=lambda: cond.exec is not None and cond.exec.b_started)
    cond.pause_ai()
    run(cond, bridge, 6, audit=audit)
    cond.resume()
    run(cond, bridge, 60, audit=audit, until=lambda: cond.transitions >= 1)
    assert cond.transitions >= 1
    assert not fake.state()["[Channel1]"].play or cond.cur.group == "[Channel1]"
    assert fake.state()[cond.cur.group].volume == 1.0 and not audit.wrong_plays


def test_native_tempo_restored_when_gap_small_and_kept_when_large():
    a = make_track("a", bpm=120.0, sections=list(SECTIONS), first_beat_s=0.4, energy_level=5)
    b = make_track("b", bpm=121.5, sections=list(SECTIONS), first_beat_s=0.4, energy_level=5)
    c = make_track("c", bpm=129.0, sections=list(SECTIONS), first_beat_s=0.4, energy_level=5)
    pool = [a, b, c] + make_tracks(4, energy=9, prefix="z")
    cond, bridge, fake, audit = make_conductor(pool, make_plan([a, b, c]), planner=forced_planner("cut", sync=True))
    run(cond, bridge, 400, audit=audit, until=lambda: cond.transitions >= 1)
    gb = cond.cur.group
    assert cond.log.of("tempo_restore") and not fake.state()[gb].sync_enabled
    assert fake.state()[gb].bpm == pytest.approx(120.0, abs=0.05)         # synced to A first
    run(cond, bridge, 45, audit=audit)
    assert fake.state()[gb].bpm == pytest.approx(121.5, abs=0.05)         # native again after 64 beats
    run(cond, bridge, 400, audit=audit, until=lambda: cond.transitions >= 2)
    gc = cond.cur.group
    assert cond.log.of("tempo_keep") and not fake.state()[gc].sync_enabled
    st = cond.status()
    assert st["effective_bpm"]["c"] == pytest.approx(121.5 * 129.0 / 129.0, abs=2.0)   # recorded for the planner
    run(cond, bridge, 60, audit=audit)
    assert fake.state()[gc].bpm < 125                     # stays at the matched tempo


def test_end_of_set_is_explicit_and_disarms_the_fallbacks():
    tracks = varied(10)                                  # a pool larger than the set: replan pads, we must not
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:3]), lag=True)
    run(cond, bridge, 900, audit=audit, until=lambda: cond.phase == "done")
    assert cond.phase == "done" and cond.transitions == 2
    assert len(audit.paths_played) == 3
    assert not cond.log.of("silence") and not cond.log.of("fallback")
    assert cond.hold is None and cond.log.of("set_end")


def test_status_is_json_and_describes_now_and_next():
    tracks = varied(8)
    cond, bridge, fake, audit = make_conductor(tracks, make_plan(tracks[:4]), lag=True)
    run(cond, bridge, 25, audit=audit)
    s = cond.status()
    json.dumps(s)
    assert s["phase"] == "running" and s["now_playing"]["hash"] == tracks[0].content_hash
    assert 20 < s["now_playing"]["position_s"] < 30 and s["now_playing"]["bpm"] == pytest.approx(tracks[0].bpm, abs=0.1)
    assert s["next"]["hash"] == tracks[1].content_hash and s["next"]["technique"] and s["next"]["eta_s"] > 0
    assert s["next"]["deck_state"] == "CUED"
    assert s["decks"]["[Channel1]"]["state"] == "LIVE"
    assert set(s["fallbacks"]) >= {"L1", "L2", "L3", "silence", "underrun", "load_fail"}
    assert s["last_events"]


def test_thread_run_and_thread_safe_controls():
    tracks = varied(8)
    from aidj.bridge import FakeMixxx
    from aidj.conductor.sim import build_fake
    from aidj.conductor.log import EventLog
    from aidj.conductor.session import Conductor
    fake = build_fake(tracks)
    lock = threading.Lock()

    def sleep(dt):                                       # the conductor thread is the only one moving time
        with lock:
            fake.advance(dt)
        time.sleep(0)

    cond = Conductor(fake, Planner(), tracks, make_plan(tracks[:4]),
                     EventLog(write=False, retain=True, clock=lambda: fake.now), clock=lambda: fake.now, sleep=sleep)
    cond.start()
    t0 = time.time()
    while cond.phase != "running" and time.time() - t0 < 20:
        time.sleep(0.01)
    assert cond.phase == "running"
    cond.nudge(1)
    cond.request({"category": ["bollywood"]})
    cond.rate(1)
    s = cond.status()
    json.dumps(s)
    cond.stop()
    assert not cond._thread.is_alive() and cond.phase == "stopped"
