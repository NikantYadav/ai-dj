from djteacher.contracts import AttemptResult, StepResult
from djteacher.mastery import BKTParams, LearnerProfile, bkt_step


def attempt(aid, drill, *statuses, metrics=None):
    steps = [StepResult(f"s{i}", "x", st, "t") for i, st in enumerate(statuses)]
    return AttemptResult(aid, drill, 0.0, 1.0, steps, metrics=metrics or {})


def test_bkt_direction_and_bounds():
    p = BKTParams()
    assert bkt_step(0.5, True, p) > 0.5 > bkt_step(0.5, False, p)
    x = 0.1
    for _ in range(50):
        x = bkt_step(x, True, p)
    assert 0.95 < x <= 1.0


def test_record_updates_skills_errors_and_bests(tmp_path):
    prof = LearnerProfile()
    prof.record(attempt("a1", "L2.D6", "pass", "fail", "not_observed",
                        metrics={"phase_error_ms_p50": 30.0}))
    expected = bkt_step(bkt_step(0.1, True, prof.params), False, prof.params)
    assert prof.p_known("fade") == expected == prof.p_known("phrase_entry")
    assert prof.recurring_errors == {"s1": 1}
    prof.record(attempt("a2", "SB.D4", "pass", metrics={"phase_error_ms_p50": 12.0}))
    prof.record(attempt("a2", "SB.D4", "pass"))  # duplicate ignored
    assert prof.personal_bests["phase_error_ms_p50"] == 12.0
    assert len(prof.history) == 2 and prof.history[0]["passed"] is False
    path = prof.save(tmp_path / "data" / "profile.json")
    again = LearnerProfile.load(path)
    assert (again.skills, again.history, again.params) == (prof.skills, prof.history, prof.params)


def test_not_observed_is_not_evidence():
    prof = LearnerProfile()
    prof.record(attempt("a", "L2.D6", "not_observed"))
    assert prof.skills == {} and prof.history[0]["passed"] is None


def test_unlock_and_cue_fade():
    prof = LearnerProfile()
    assert prof.lesson_unlocked("L1")          # L0 is a standing check
    assert not prof.lesson_unlocked("L2")
    prof.skills.update(counting=0.96, cue_prep=0.95)
    assert prof.lesson_unlocked("L2") and prof.lesson_unlocked("SB")
    assert not prof.lesson_unlocked("L3")
    # beatmatching never gates the main path
    prof.skills.update({s: 0.99 for s in
                        ("fade", "phrase_entry", "cut", "bass_swap", "filter", "echo", "loop", "fx_spinback")})
    for lesson in ("L3", "L4", "L5", "L6", "L7", "L8", "L9", "L11"):
        assert prof.lesson_unlocked(lesson), lesson
    prof.skills["fade"] = 0.7
    assert not prof.should_fade_cues("fade")
    prof.skills["fade"] = 0.71
    assert prof.should_fade_cues("fade")


def test_unlocks_are_sticky():
    prof = LearnerProfile()
    prof.skills.update(counting=0.99, cue_prep=0.99, fade=0.96, phrase_entry=0.96)
    prof.record(attempt("a", "L3.D9", "fail"))
    assert prof.p_known("phrase_entry") < 0.95
    assert prof.lesson_unlocked("L3")


def test_no_personal_best_from_invalid_attempt():
    prof = LearnerProfile()
    for i, flag in enumerate(("sync_enabled", "quantize_on", "grid_unreliable:deck1")):
        r = attempt(str(i), "SB.D4", "pass", metrics={"phase_error_ms_p50": 0.1})
        r.validity = [flag]
        prof.record(r)
    assert prof.personal_bests == {}


def test_standing_level_checks_only_update_levels():
    prof = LearnerProfile()
    r = attempt("a", "L2.D6", "fail", "pass")
    r.steps[0].step_id, r.steps[1].step_id = "no_clipping", "recorded"
    prof.record(r)
    assert set(prof.skills) == {"levels"}
