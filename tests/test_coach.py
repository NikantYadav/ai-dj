import copy

import pytest

from djteacher import catalog, coach
from djteacher.coach import claude_code, verifier
from djteacher.coach.template import next_drill_suggestion, template_coach
from djteacher.contracts import StepResult, TransitionReport
from djteacher.mastery import LearnerProfile


@pytest.fixture(autouse=True)
def no_claude(monkeypatch):
    """No test here may reach the real CLI."""
    monkeypatch.setattr(claude_code, "find_binary", lambda: None)
    monkeypatch.setattr(claude_code.subprocess, "run", lambda *a, **k: pytest.fail("live call"))
    claude_code.clear_status_cache()


def step(sid, status, label, target="within 1 beat", measured=None, events=(), note=""):
    return StepResult(sid, label, status, target, measured or {}, list(events), note)


START = step("start_on_phrase", "fail", "B started on a phrase line",
             measured={"offset_beats": -2.0, "ok": False}, events=["e3"])
FADE = step("fade_length", "pass", "B rose over the intended length", "8 bars ±1 bar",
            {"rise_bars": 8.25}, ["e5"])
LEVEL = step("levels_clip", "fail", "Main stayed out of the red", "no clip events",
             {"clips_count": 3}, ["e9"])
UNSEEN = step("phase_locked", "not_observed", "Phase stayed locked", "under 20 ms",
              note="sync was enabled")


def report(steps, **kw):
    kw.setdefault("bar_range", (8.0, 24.0))
    kw.setdefault("event_ids", ["e3", "e5", "e9"])
    return TransitionReport("a7", "L2.D6", kw.pop("bar_range"), steps, **kw)


REPORTS = [
    report([FADE, LEVEL, START]),
    report([copy.copy(FADE)]),
    report([FADE, UNSEEN], sync_used=True),
    report([UNSEEN]),
    report([]),
    report([START], grid_confidence="unreliable", validity=["grid_unreliable:deck1"]),
    report([LEVEL, START], grid_confidence="unreliable"),
    report([LEVEL, step("song_map", "not_observed", "Hot cues sit on bar lines",
                        note="no verified downbeat anchor for deck 2")],
           bar_range=None, validity=["no_anchor:deck2", "quantize_on"]),
    report([step("cut_at_bar", "fail", "Cut landed at bar 40", "bar 40", events=["e3"])],
           bar_range=None),
]


@pytest.mark.parametrize("r", REPORTS)
def test_template_always_verifies(r):
    out = coach.coach_attempt(r, LearnerProfile())
    assert out["source"] == "template" and out["verified"], out
    assert out["text"]


def test_template_priority_and_failed_goal_wording():
    text = template_coach(REPORTS[0], LearnerProfile())
    assert 'the goal "B started on a phrase line" was not met [e3]' in text
    assert "2 beats early" in text and "Main" not in text


def test_template_other_cases():
    p = LearnerProfile()
    assert "Passed:" in template_coach(REPORTS[1], p)
    assert "next" in template_coach(REPORTS[1], p)
    assert "sync was enabled" in template_coach(REPORTS[2], p)
    nothing = template_coach(REPORTS[3], p)
    assert "neither a pass nor a fail" in nothing and "Passed" not in nothing
    grid = template_coach(REPORTS[5], p)
    assert "grid" in grid and "was not met" not in grid
    assert "Main stayed out of the red" in template_coach(REPORTS[6], p)
    assert "anchor" in template_coach(REPORTS[7], p)
    # a missing anchor that blocked nothing is not mentioned (fade scored on deck A's anchor)
    assert "anchor" not in template_coach(report([START], validity=["no_anchor:deck2"]), p)


R = report([FADE, LEVEL, START], phase_error_ms_p50=18.4, tempo_error_pct=0.42,
           key_relation="8A->9A (adjacent)", clip_events=[{"bar": 9, "duration_ms": 120}])


@pytest.mark.parametrize("text", [
    "B was 2 beats early [e3].", "Two beats early at bar 9 [e9], try D9 or L2.D7.",
    "Median phase error was 18 ms and tempo was 0.4% out.", "Keys went 8A to 9A.",
    "Main clipped 3 times. Count on the one, one thing at a time.",
    "Bars 8–24 were scored.", "The rise took 8.25 bars.",
])
def test_verifier_accepts(text):
    assert verifier.verify(text, R) == (True, [])


@pytest.mark.parametrize("text", [
    "B was 3 beats early.", "Phase error was 40 ms.", "Phase error was 2 ms.",
    "Tempo was 0.6% out.", "See bar 40.", "See bar 12.", "Keys went 8A to 3B.",
    "Look at [e77].", "Try L4.D99.", "Try D99.", "Main clipped five times.",
    "Hold it for thirty-two bars.", "You clipped twice.",
])
def test_verifier_rejects(text):
    assert not verifier.verify(text, R)[0], text


def test_verifier_rejects_bar_without_anchor():
    assert not verifier.verify("At bar 9.", REPORTS[7])[0]


def test_planner_honours_prerequisites():
    p = LearnerProfile()
    assert next_drill_suggestion(p).lesson == "L1"
    assert coach.plan_next_session(p)["strand_b"] is None
    p.skills.update(counting=0.99, cue_prep=0.99)
    plan = coach.plan_next_session(p)
    assert plan["lesson"] == "L2" and plan["strand_b"].startswith("SB.")
    p.skills.update({s: 0.99 for s in catalog.SKILLS})
    assert coach.plan_next_session(p)["drill_id"] == "L11.D18"


def test_units_from_contract_style_keys():
    r = report([step("s", "pass", "ok", "t", {"phase_error_ms_p50": 18.4, "start_bar": 9})],
               clip_events=[{"bar": 11}])
    for bad in ("It was 18 beats.", "It took 9 ms.", "It took 11 ms."):
        assert not verifier.verify(bad, r)[0], bad
    assert verifier.verify("Error was 18 ms at bar 9.", r)[0]


def test_not_observed_mentioned_after_failure_and_one_thing_survives():
    p = LearnerProfile()
    text = template_coach(report([START, UNSEEN]), p)
    assert "was not met" in text and "sync was enabled" in text
    for kw in ({"validity": ["no_anchor:deck2"]}, {"grid_confidence": "unreliable"}):
        r = report([FADE, UNSEEN], **kw)
        text = template_coach(r, p)
        assert "work on next" in text and "sync was enabled" in text, text
        assert verifier.verify(text, r)[0]
