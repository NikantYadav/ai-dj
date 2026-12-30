import copy
import json
import random
from collections import Counter

import pytest

from aidj.contracts import BlockSpec, to_json
from aidj.planner import Planner, checker, cues, load_features, party_blocks, rules, timeline
from aidj.planner.features import electronic, make_track, synthetic_library
from aidj.planner.setplan import airtime_s, matches
from aidj.planner.technique import constraints
from aidj.planner.templates import Draft, b_position
from aidj.planner.transition import plan_transition

P = Planner()
NON_BLEND = {"cut", "echo_out", "filter_out"}


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    return tmp_path


def beat_intro(name, **kw):
    """Pop song with an 8-bar beat-only intro."""
    kw.setdefault("sections", [("intro", 8, .5, 0), ("verse", 16, .5, 1), ("chorus", 8, .8, 1),
                               ("verse", 16, .5, 1), ("chorus", 16, .9, 1), ("outro", 8, .5, 0)])
    return make_track(name, **kw)


def step(plan, action, **match):
    return next(s for s in plan.steps
                if s.action == action and all(s.params.get(k) == v for k, v in match.items()))


def check_steps(plan):
    beats = [s.beat for s in plan.steps]
    assert beats == sorted(beats)
    actions = [s.action for s in plan.steps]
    assert actions[actions.index("stop_a") + 1:] == ["eject_a"]
    start = step(plan, "start_b").beat
    assert step(plan, "load").beat <= start - 32
    assert step(plan, "cue_b").beat <= start - 32
    assert step(plan, "load").beat < step(plan, "cue_b").beat
    for s in plan.steps:
        if s.action in ("set", "ramp") and s.params["control"].startswith("eq"):
            assert 0 <= s.params.get("value", s.params.get("to")) <= 1
    for control in ("volume", "eq_low", "eq_mid", "eq_high", "filter"):
        assert step(plan, "set", deck="B", control=control).beat < start


def check_invariants(plan, a, b):
    check_steps(plan)
    position = step(plan, "cue_b").params["position_s"]
    assert position >= -1e-6 and position == step(plan, "start_b").params["position_s"]
    assert timeline.near(plan.cue.a_out_s, a.downbeats_s)
    assert timeline.near(plan.cue.b_in_s, b.downbeats_s)
    assert timeline.time_at(a, plan.cue.a_out_s, plan.steps[0].beat) >= -0.1


# ------------------------------------------------------------------ decision table rows

def test_row_grid_unreliable():
    for a, b in [(make_track("a", grid_reliable=False), beat_intro("b")),
                 (make_track("a"), beat_intro("b", grid_reliable=False))]:
        assert constraints(a, b).allowed <= {"cut", "echo_out"}
        plan = P.plan_transition(a, b)
        assert plan.technique in ("cut", "echo_out") and plan.tempo_policy == "no_sync"
        assert P.compat(a, b, "bass_swap_blend") == 0


def test_row_halftime():
    a, b = make_track("a", bpm=64), beat_intro("b", bpm=128)
    c = constraints(a, b)
    assert "halftime" in c.rules and c.allowed <= {"cut", "short_blend"} and c.max_overlap_bars <= 2
    assert abs(c.stretch_pct) < 0.01 and c.sync


@pytest.mark.parametrize("a_bpm,b_bpm,lead,expect_beats", [(64, 128, 4, 8), (128, 64, 8, 4)])
def test_halftime_cue_position(a_bpm, b_bpm, lead, expect_beats):
    a, b = make_track("a", bpm=a_bpm), beat_intro("b", bpm=b_bpm)
    b_in = b.downbeats_s[4]
    d = Draft("short_blend", lead, 4, a.downbeats_s[40], b_in, True)
    assert b_in - b_position(d, a, b) == pytest.approx(expect_beats * 60 / b_bpm)


def test_row_stretch_over_8():
    a, b = make_track("a", bpm=100, energy_level=6), beat_intro("b", bpm=115)
    plan = P.plan_transition(a, b)
    assert constraints(a, b).allowed <= {"cut", "echo_out"}
    assert plan.technique in ("cut", "echo_out") and plan.tempo_policy == "no_sync"


def test_row_stretch_5_to_8_and_vocal_over_4():
    a = make_track("a", bpm=100)
    instrumental = electronic("e", bpm=106.5)
    assert constraints(a, instrumental).allowed == {"cut"}
    vocal = beat_intro("v", bpm=104.6)           # 4.4 %
    assert constraints(a, vocal).allowed == {"cut"}
    plan = P.plan_transition(a, vocal)
    assert plan.technique == "cut" and plan.tempo_policy == "no_sync"
    assert "stretch_needs_ride" not in constraints(a, electronic("e2", bpm=104.6)).rules


def test_row_vocals_in_both():
    a = make_track("a", sections=[("verse", 16, .6, 1), ("chorus", 16, .8, 1), ("verse", 16, .6, 1)])
    b = beat_intro("b")
    plan = P.plan_transition(a, b)
    d = Draft(plan.technique, plan.overlap_beats // 2, plan.overlap_beats - plan.overlap_beats // 2,
              plan.cue.a_out_s, plan.cue.b_in_s, True)
    assert cues.vocal_overlap_s(d, a, b) <= 2.0 or plan.technique in NON_BLEND


def test_row_key_clash():
    a, b = make_track("a", key="8A"), beat_intro("b", key="2A")
    c = constraints(a, b)
    assert "key_clash" in c.rules and "bass_swap_blend" not in c.allowed and c.max_overlap_bars <= 2
    assert P.plan_transition(a, b).overlap_beats <= 8
    for ok in ("8A", "9A", "7A", "8B"):
        assert "key_clash" not in constraints(a, beat_intro("o", key=ok)).rules


def test_row_pop_without_beat_only_intro():
    a, b = make_track("a"), make_track("b")      # 2-bar intro
    plan = P.plan_transition(a, b)
    assert "pop_no_beat_only_intro" in constraints(a, b).rules
    assert plan.technique == "cut"
    last_chorus_end = [s for s in a.sections if s.label == "chorus"][-1].end_s
    assert plan.cue.a_out_s >= last_chorus_end - 0.1
    assert plan.cue.b_in_s == b.downbeats_s[0]
    assert P.compat(a, b, "bass_swap_blend") == 0


def test_row_electronic_long_blend():
    a, b = electronic("a"), electronic("b")
    plan = P.plan_transition(a, b)
    assert plan.technique == "bass_swap_blend" and plan.tempo_policy == "sync"
    assert 64 <= plan.overlap_beats <= 128
    assert plan.cue.a_out_s in timeline.phrase_points(a)
    assert plan.cue.a_out_s >= [s for s in a.sections if s.label == "outro"][0].start_s - 0.1
    assert step(plan, "ramp", deck="A", control="eq_low").beat == 0
    assert step(plan, "ramp", deck="B", control="eq_low").params["beats"] == 1
    assert step(plan, "set", deck="B", control="eq_low").params["value"] == 0
    assert step(plan, "start_b").beat < -30
    check_invariants(plan, a, b)


def test_rows_combine():
    a = make_track("a", bpm=64, key="8A", grid_reliable=False)
    b = beat_intro("b", bpm=128, key="2A")
    c = constraints(a, b)
    assert {"grid_unreliable", "halftime", "key_clash"} <= set(c.rules)
    assert c.allowed == {"cut"} and c.max_overlap_bars == 0


def test_beat_intro_gets_eight_bar_swap():
    a, b = make_track("a"), beat_intro("b")
    plan = P.plan_transition(a, b)
    assert plan.technique == "bass_swap_blend" and plan.overlap_beats == 32
    check_invariants(plan, a, b)


# ------------------------------------------------------------------ scoring

def test_compat_does_not_veto_genre_jumps():
    a = make_track("a", bpm=90, key="1A")
    b = electronic("b", bpm=128, key="7B")
    assert P.compat(a, b, "echo_out") > 0.2 and P.compat(a, b, "cut") > 0.2
    good = beat_intro("g", bpm=91, key="1A")
    assert P.compat(a, good, "short_blend") > P.compat(a, beat_intro("h", bpm=91, key="6A"), "short_blend")


# ------------------------------------------------------------------ cues and templates

def test_respects_earliest_and_phrase_starts():
    a, b = make_track("a"), make_track("b")
    plan = P.plan_transition(a, b, a_earliest_out_s=130.0)
    assert plan.cue.a_out_s >= 130.0 and plan.cue.a_out_s in timeline.phrase_points(a)


def test_too_late_is_fallback_with_safe_cut():
    a, b = make_track("a"), beat_intro("b")
    plan = P.plan_transition(a, b, a_earliest_out_s=a.duration_s + 10)
    assert plan.fallback_only and plan.technique == "cut"
    assert any("safe cut" in c for c in plan.checks)


@pytest.mark.parametrize("technique", ["cut", "echo_out", "filter_out", "short_blend"])
def test_every_template(technique):
    a, b = make_track("a"), beat_intro("b")
    d = cues.choose(technique, 8 if technique == "short_blend" else 0,
                    8 if technique == "short_blend" else (16 if technique == "filter_out" else 0), True, a, b)
    from aidj.planner.templates import compile_steps
    steps = compile_steps(d, a, b)
    start = next(s.beat for s in steps if s.action == "start_b")
    assert all(s.beat <= start - 32 for s in steps if s.action in ("load", "cue_b"))
    assert [s.action for s in steps if s.beat >= steps[-1].beat][-2:] == ["stop_a", "eject_a"]
    if technique == "echo_out":
        assert start == 4 and next(s.beat for s in steps if s.action == "echo_on") == -4
    if technique == "cut":
        assert start == 0


def test_random_pairs_hold_invariants():
    rng = random.Random(3)

    def rand_track(name, bpm=None):
        sections = [("intro", rng.choice([0, 1, 2, 4, 8, 16, 32]), rng.random(), 0)]
        for _ in range(rng.randint(3, 7)):
            sections.append((rng.choice(["verse", "chorus", "instrumental", "unknown"]),
                             rng.choice([3, 4, 8, 12, 16]), rng.random(), rng.choice([0, 1])))
        sections.append(("outro", rng.choice([0, 2, 8, 16, 32]), rng.random(), 0))
        return make_track(name, sections=[s for s in sections if s[1]], bpm=bpm or rng.uniform(64, 140),
                          key=rng.choice(["8A", "9A", "2B", None]), grid_reliable=rng.random() > 0.2,
                          category=rng.choice(["bollywood", "punjabi", "electronic"]),
                          energy_level=rng.randint(1, 10), beats_per_bar=rng.choice([4, 4, 4, 3]))

    reasons, fallbacks = Counter(), 0
    for i in range(600):
        a, b = rand_track(f"a{i}"), rand_track(f"b{i}")
        if i % 3 == 0:                               # force 2:1 and 1:2 pairs
            b = rand_track(f"b{i}", bpm=a.bpm * (2 if i % 2 else 0.5))
        plan = plan_transition(a, b)
        check_steps(plan)
        con = constraints(a, b)
        assert plan.overlap_beats <= con.max_overlap_bars * a.beats_per_bar
        if plan.fallback_only:
            fallbacks += 1
            reasons.update(c.split(": ", 1)[-1][:40] for c in plan.checks if "unresolved" in c or "no tech" in c)
            continue
        check_invariants(plan, a, b)
        end = step(plan, "stop_a").beat
        assert timeline.time_at(a, plan.cue.a_out_s, end) <= a.duration_s + 0.1
        assert P.compat(a, b, plan.technique) > 0
        assert plan.cue.a_out_s in timeline.phrase_points(a)


    print(f"fallback rate {fallbacks}/600: {reasons.most_common(5)}")
    assert fallbacks <= 30, reasons.most_common(5)


# ------------------------------------------------------------------ checker

def ctx_for(a, b):
    return checker.Context(a, b, constraints(a, b))


def test_checker_repairs_vocal_collision():
    a = make_track("a", sections=[("verse", 24, .6, 1), ("chorus", 16, .8, 1), ("outro", 8, .5, 0)])
    b = beat_intro("b")
    ctx = ctx_for(a, b)
    # anchor in the middle of A's singing with B's vocals already in
    d = Draft("bass_swap_blend", 16, 16, a.downbeats_s[24], b.downbeats_s[8], True)
    d = d.with_(b_in_s=b.downbeats_s[12])
    assert "vocal_collision" in checker.find_issues(d, ctx)
    fixed, log, valid = checker.check_and_repair(d, ctx)
    assert valid and cues.vocal_overlap_s(fixed, a, b) <= 2.0
    assert any("collide" in entry for entry in log)


def test_checker_repairs_mid_phrase_cut():
    a, b = make_track("a"), make_track("b")
    d = Draft("cut", 0, 0, a.downbeats_s[53], b.downbeats_s[0], True)
    fixed, log, valid = checker.check_and_repair(d, ctx_for(a, b))
    assert valid and fixed.a_out_s in timeline.phrase_points(a) and any("mid-phrase" in e for e in log)


def test_checker_moves_entry_out_of_long_intro():
    a = make_track("a")
    b = make_track("b", sections=[("intro", 40, .5, 0), ("chorus", 8, .9, 1), ("verse", 16, .5, 1)])
    d = Draft("cut", 0, 0, timeline.phrase_points(a)[-2], b.downbeats_s[0], True)
    assert "intro_stuck" in checker.find_issues(d, ctx_for(a, b))
    fixed, log, valid = checker.check_and_repair(d, ctx_for(a, b))
    assert valid and fixed.b_in_s == b.downbeats_s[40]


def test_checker_energy_hole():
    a = make_track("a", sections=[("verse", 16, .7, 1), ("chorus", 8, .8, 1), ("outro", 16, .05, 0)])
    b = make_track("b", sections=[("intro", 8, .05, 0), ("chorus", 16, .9, 1)])
    d = Draft("cut", 0, 0, a.downbeats_s[32], b.downbeats_s[0], True)
    assert "energy_hole" in checker.find_issues(d, ctx_for(a, b))
    fixed, log, valid = checker.check_and_repair(d, ctx_for(a, b))
    assert valid and (fixed.a_out_s < d.a_out_s or fixed.b_in_s > d.b_in_s)


def test_checker_gives_up_after_four_rounds():
    a = make_track("a", sections=[("verse", 64, .6, 1)], phrase_bars=64)
    a.sections = []
    a.phrase_starts_s = []
    a.bar_vocal = [1.0] * 64
    b = make_track("b")
    plan = P.plan_transition(a, b)
    assert plan.fallback_only and plan.technique == "cut"
    assert any(c.startswith("round 4") for c in plan.checks)


# ------------------------------------------------------------------ set planning

def lib():
    return synthetic_library(26)


def hashes(plan):
    return [s.track_hash for s in plan.slots]


def test_set_no_repeats_and_truncates():
    plan = P.plan_set(lib(), party_blocks(180))
    assert len(plan.slots) == 26 == len(set(hashes(plan)))
    assert any(n.startswith("planned ") for n in plan.notes)
    assert any("truncated" in n for n in plan.notes)
    assert plan.slots[0].transition_in is None
    for prev, slot in zip(plan.slots, plan.slots[1:]):
        assert slot.transition_in.a_hash == prev.track_hash and slot.transition_in.b_hash == slot.track_hash


def test_chained_exits_follow_entries():
    plan = P.plan_set(lib(), party_blocks(60))
    for prev, slot in zip(plan.slots[1:], plan.slots[2:]):
        t = slot.transition_in
        if not t.fallback_only:
            assert t.cue.a_out_s >= prev.transition_in.cue.b_in_s + 60 - 0.1


def test_set_repeats_keep_gap():
    plan = P.plan_set(lib()[:12], [BlockSpec("x", 60, 4, 8)], allow_repeats=True)
    h = hashes(plan)
    assert len(h) > 12
    for i, x in enumerate(h):
        assert x not in h[max(0, i - 6):i]


def test_energy_curve_followed_and_artists_spaced():
    tracks = [make_track(f"t{i}", energy_level=1 + i % 10) for i in range(30)]
    plan = P.plan_set(tracks, [BlockSpec("up", 40, 2, 9)])
    by = {t.content_hash: t for t in tracks}
    energies = [by[h].energy_level for h in hashes(plan)]
    assert sum(abs(e - s.target_energy) for e, s in zip(energies, plan.slots)) / len(energies) <= 1.0
    assert sum(energies[-4:]) > sum(energies[:4])
    spaced = P.plan_set(lib(), party_blocks(60))
    artists = [next(t.artist for t in lib() if t.content_hash == h) for h in hashes(spaced)]
    assert all(a != b for a, b in zip(artists, artists[1:]))


def test_filters_and_start_track():
    plan = P.plan_set(lib(), [BlockSpec("p", 12, 7, 8, {"category": "punjabi"})], start_hash="synth05")
    assert hashes(plan)[0] == "synth05"
    assert all(matches(t, {"category": "punjabi"}) for t in lib() if t.content_hash in hashes(plan))
    impossible = P.plan_set(lib(), [BlockSpec("p", 6, 5, 5, {"language": ["klingon"]})])
    assert impossible.slots and any("relaxed" in n for n in impossible.notes)


def test_replan_request_nudge_and_filter():
    tracks = lib()
    by = {t.content_hash: t for t in tracks}
    plan = P.plan_set(tracks, party_blocks(45))
    before = copy.deepcopy(plan)
    played, cur = hashes(plan)[:2], by[hashes(plan)[2]]
    unused = [h for h in by if h not in hashes(plan)]
    new = P.replan_next(played, cur, tracks, plan, request={"track_hashes": [unused[0], "nope", played[0]]})
    assert plan == before
    assert hashes(new)[:3] == hashes(plan)[:3] and hashes(new)[3] == unused[0]
    assert len(set(hashes(new))) == len(new.slots)
    assert new.slots[3].transition_in.a_hash == cur.content_hash
    assert sum("ignored" in n for n in new.notes) == 2

    punjabi = P.replan_next(played, cur, tracks, plan, request={"category": "punjabi"})
    assert all(by[h].category == "punjabi" for h in hashes(punjabi)[3:5])
    up = P.replan_next(played, cur, tracks, plan, nudge=1)
    assert up.slots[3].target_energy >= min(10, cur.energy_level + 1)
    assert len(set(hashes(up))) == len(up.slots)
    for s_prev, s in zip(up.slots, up.slots[1:]):
        assert s.transition_in.a_hash == s_prev.track_hash
    none = P.replan_next(played, cur, tracks, plan, request={"language": "klingon"})
    assert hashes(none) == hashes(plan) and any("matched no" in n for n in none.notes)


def test_feature_store_roundtrip(data_dir):
    folder = data_dir / "features"
    folder.mkdir()
    good = make_track("good")
    (folder / "good.json").write_text(json.dumps(to_json(good)))
    (folder / "old.json").write_text(json.dumps({**to_json(good), "schema": 0}))
    (folder / "half.json").write_text('{"schema": 1,')
    (folder / "index.json").write_text("{}")
    assert load_features() == [good]


def test_scores_in_range():
    for a in lib()[:8]:
        for b in lib()[:8]:
            for t in ("bass_swap_blend", "short_blend", "cut", "echo_out", "filter_out"):
                assert 0 <= P.compat(a, b, t) <= 1
    assert rules.tempo_relation(100, 100) == (1.0, 0.0)


def test_over_8_percent_leads_with_echo_out():
    a, b = electronic("a", bpm=130), beat_intro("b", bpm=99)
    assert constraints(a, b).preference[0] == "echo_out"
    plan = P.plan_transition(a, b)
    assert plan.technique == "echo_out" and plan.tempo_policy == "no_sync"


def test_earliest_after_last_phrase_start_is_fallback():
    a, b = make_track("a"), beat_intro("b")
    plan = P.plan_transition(a, b, a_earliest_out_s=140.0)      # last phrase start is 132 s
    assert plan.fallback_only and plan.technique == "cut" and plan.cue.a_out_s >= 140.0


def test_airtime_close_to_request():
    tracks = lib()
    by = {t.content_hash: t for t in tracks}
    for minutes, repeats in [(30, False), (45, False), (90, True)]:
        plan = P.plan_set(tracks, party_blocks(minutes), allow_repeats=repeats)
        assert abs(airtime_s(plan.slots, by) / 60 - minutes) <= 3.5, plan.notes


def test_replan_keeps_repeat_sets_long():
    tracks = lib()[:12]
    by = {t.content_hash: t for t in tracks}
    plan = P.plan_set(tracks, [BlockSpec("x", 70, 4, 8)], allow_repeats=True)
    assert len(plan.slots) > 20
    cur = by[hashes(plan)[2]]
    same = P.replan_next(hashes(plan)[:2], cur, tracks, plan)
    assert hashes(same) == hashes(plan)
    up = P.replan_next(hashes(plan)[:2], cur, tracks, plan, nudge=1)
    h = hashes(up)
    assert len(h) == len(plan.slots)
    for i in range(3, len(h)):
        assert h[i] not in h[max(0, i - 6):i]


def test_replan_respects_playhead():
    tracks = lib()
    by = {t.content_hash: t for t in tracks}
    plan = P.plan_set(tracks, party_blocks(45))
    cur = by[hashes(plan)[1]]
    now = 100.0
    new = P.replan_next(hashes(plan)[:1], cur, tracks, plan, request={"category": "punjabi"}, now_s=now)
    t = new.slots[2].transition_in
    assert t.cue.a_out_s > now
    assert t.fallback_only or timeline.time_at(cur, t.cue.a_out_s, t.steps[0].beat) >= now - 0.1
