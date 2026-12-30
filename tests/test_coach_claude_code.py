"""Claude Code backend, with subprocess mocked. No live calls."""
import json
import subprocess
from types import SimpleNamespace as NS

import pytest

from djteacher import catalog, coach
from djteacher.coach import claude_code, grounding
from djteacher.contracts import StepResult, TransitionReport
from djteacher.mastery import LearnerProfile

CARD = catalog.get("L2.D6")
QUOTE = "start B on the first beat of a new phrase"
OBS = "B started 1.92 beats late against the phrase line."


def report(offset=1.92, **kw):
    step = StepResult("start_on_phrase", "B started on a phrase line", "fail", "within 1 beat",
                      {"offset_beats": offset}, ["e1690"])
    kw.setdefault("event_ids", ["e1690"])
    return TransitionReport("a1", "L2.D6", (8.0, 24.0), [step], **kw)


def profile():
    p = LearnerProfile()
    p.skills.update(counting=0.99, cue_prep=0.99)
    return p


def attempt_out(**kw):
    return {"observation": OBS, "event_ids": ["e1690"], "advice_quote": QUOTE,
            "next_drill_id": "L2.D6"} | kw


class CLI:
    """Stands in for subprocess.run; each reply is a structured_output dict, an envelope or an exception."""

    def __init__(self, monkeypatch, *replies):
        self.replies, self.calls = list(replies), []
        monkeypatch.setattr(claude_code, "find_binary", lambda: "/x/claude")
        monkeypatch.setattr(claude_code.subprocess, "run", self)
        claude_code.clear_status_cache()

    def __call__(self, cmd, **kw):
        if "--version" in cmd:
            return NS(returncode=0, stdout="2.1.358 (Claude Code)", stderr="")
        self.calls.append((cmd, kw))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, str):
            return NS(returncode=1, stdout=r, stderr="")
        if "is_error" not in r:
            r = {"is_error": False, "subtype": "success", "structured_output": r, "total_cost_usd": 0.01}
        return NS(returncode=int(r["is_error"]), stdout=json.dumps(r), stderr="")

    def schema(self, i=0):
        cmd = self.calls[i][0]
        return json.loads(cmd[cmd.index("--json-schema") + 1])


def test_binary_highest_version(monkeypatch, tmp_path):
    for v in ("2.1.99", "2.1.358", "2.1.400"):
        f = tmp_path / f"anthropic.claude-code-{v}-linux-x64" / "claude"
        f.parent.mkdir()
        f.write_text("")
        f.chmod(0o644 if v == "2.1.400" else 0o755)   # not executable: skipped
    monkeypatch.delenv("DJTEACHER_CLAUDE", raising=False)
    monkeypatch.setattr(claude_code, "_EXTENSION_GLOBS", (str(tmp_path / "anthropic.claude-code-*/claude"),))
    assert "2.1.358" in claude_code.find_binary()
    other = tmp_path / "mine"
    other.write_text("")
    other.chmod(0o755)
    monkeypatch.setenv("DJTEACHER_CLAUDE", str(other))
    assert claude_code.find_binary() == str(other)
    monkeypatch.setenv("DJTEACHER_CLAUDE", str(tmp_path / "missing"))
    assert claude_code.find_binary() is None


def test_env_scrubbed_and_isolated(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_EFFORT"):
        monkeypatch.setenv(k, "x")
    cli = CLI(monkeypatch, {"a": 1})
    assert claude_code.run("p", "s", {}, "haiku", effort="low") == {"a": 1}
    cmd, kw = cli.calls[0]
    assert set(kw["env"]) <= {"HOME", "PATH", "USER", "LANG"} and kw["input"] == "p"
    assert cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--effort") + 1] == "low"


def test_status_cached(monkeypatch):
    CLI(monkeypatch)
    assert claude_code.status() == {"available": True, "binary": "/x/claude", "version": "2.1.358"}
    monkeypatch.setattr(claude_code.subprocess, "run", lambda *a, **k: pytest.fail("not cached"))
    assert claude_code.status()["version"] == "2.1.358"


@pytest.mark.parametrize("reply, message", [
    ({"is_error": True, "subtype": "success", "result": "Not logged in - Please run /login"},
     "Open Claude Code in VS Code and sign in"),
    (subprocess.TimeoutExpired("claude", 60), "did not answer within"),
    ("garbage", "no JSON"),
    ({"is_error": False, "subtype": "success", "result": "hi"}, "no structured output"),
])
def test_run_errors(monkeypatch, reply, message):
    CLI(monkeypatch, reply)
    with pytest.raises(claude_code.ClaudeCodeError, match=message):
        claude_code.run("p", "s", {}, "haiku")


def test_not_found():
    with pytest.MonkeyPatch.context() as m:
        m.setattr(claude_code, "find_binary", lambda: None)
        with pytest.raises(claude_code.ClaudeCodeError, match="not found"):
            claude_code.run("p", "s", {}, "haiku")


def test_good_reply_composed(monkeypatch):
    cli = CLI(monkeypatch, attempt_out())
    out = coach.coach_attempt(report(), profile())
    assert out["source"] == "claude_code", out
    assert out["text"] == f'{OBS} Source advice: "{QUOTE}" Next: L2.D6 (Ten fades).'
    assert out["cost_usd"] == 0.01 and out["model"] == "haiku" and out["verified"]
    enum = cli.schema()["properties"]["next_drill_id"]["anyOf"][0]["enum"]
    assert "L2.D6" in enum and "L4.D8.DDJP" not in enum
    assert CARD.teacher_design_choice.split()[0] in cli.calls[0][1]["input"]


def test_quote_with_numbers_is_fine(monkeypatch):
    CLI(monkeypatch, attempt_out(advice_quote="raise B over 8 or 16 bars", next_drill_id=None))
    out = coach.coach_attempt(report(), profile())
    assert out["source"] == "claude_code" and out["text"].endswith('"raise B over 8 or 16 bars"')


@pytest.mark.parametrize("bad, problem", [
    ({"advice_quote": "anchor your entry to the beat before the phrase begins"}, "advice_quote"),
    ({"advice_quote": "phrase"}, "advice_quote"),
    ({"observation": "B started 1.92 beats early."}, "contradicts"),
    ({"observation": "B started 1.92 beats before the phrase line."}, "contradicts"),
    ({"observation": "B started 1.92 beats ahead."}, "contradicts"),
    ({"observation": OBS + " Try anchoring your entry to the beat."}, "advice"),
    ({"observation": OBS + " Your entry needs a firmer anchor."}, "states no measured fact"),
    ({"observation": "B started 1.92 beats late; entering on the pickup beat keeps the blend tight."},
     "words not allowed"),
    ({"observation": "B started 3 beats late."}, "number 3"),
    ({"observation": "B was 1.92 beats late and slow."}, "slow"),
    ({"observation": "B started on the phrase line, 1.92 beats late."}, "went right"),
    ({"event_ids": ["e1"]}, "event_ids"),
    ({"next_drill_id": "L4.D8.DDJP"}, "next_drill_id"),
])
def test_bad_replies_retry_then_template(monkeypatch, bad, problem):
    cli = CLI(monkeypatch, attempt_out(**bad), attempt_out(**bad))
    out = coach.coach_attempt(report(), profile())
    assert out["source"] == "template" and out["verified"], out
    assert problem in out["problems"][0], out["problems"]
    assert len(cli.calls) == 2 and "failed these checks" in cli.calls[1][1]["input"]


def test_retry_succeeds_and_costs_add(monkeypatch):
    CLI(monkeypatch, attempt_out(observation="B started 1.92 beats early."), attempt_out())
    out = coach.coach_attempt(report(), profile())
    assert out["source"] == "claude_code" and out["cost_usd"] == pytest.approx(0.02)


@pytest.mark.parametrize("label", ["Loop exited on the phrase", "B launched on the phrase"])
def test_failed_on_the_phrase_label_is_not_praise(label):
    step = StepResult("s", label, "fail", "within 1 beat", {"offset_beats": 1.92}, ["e1690"])
    r = TransitionReport("a1", "L2.D6", None, [step], event_ids=["e1690"])
    text = f'The check "{label}" failed: it was 1.92 beats late.'
    assert not grounding.observation_problems(text, ["e1690"], r)


def test_early_and_tempo_signs():
    r = report(offset=-1.92)
    assert not grounding.direction_problems("B was 1.92 beats early.", r.steps, r)
    assert grounding.direction_problems("B was 1.92 beats late.", r.steps, r)
    r = report(tempo_error_pct=0.8)
    assert not grounding.direction_problems("B was faster by 0.8%.", r.steps, r)
    assert not grounding.direction_problems("Deck A was slower by 0.8%.", r.steps, r)
    assert grounding.direction_problems("B was slower by 0.8%.", r.steps, r)


def test_not_logged_in_reaches_problems(monkeypatch):
    CLI(monkeypatch, {"is_error": True, "subtype": "success", "result": "Not logged in"})
    out = coach.coach_attempt(report(), profile(), backend="claude_code")
    assert out["source"] == "template" and "sign in" in out["problems"][0]


def test_plan_enum_enforced(monkeypatch):
    cli = CLI(monkeypatch, {"drill_id": "L2.D7"})
    plan = coach.plan_next_session(profile())
    assert plan["drill_id"] == "L2.D7" and plan["source"] == "claude_code" and plan["reason"]
    enum = cli.schema()["properties"]["drill_id"]["enum"]
    assert "L2.D6" in enum and not any(i.startswith(("SB", "L0", "L4")) for i in enum)
    assert cli.calls[0][0][cli.calls[0][0].index("--model") + 1] == "sonnet"
    CLI(monkeypatch, {"drill_id": "L4.D8.DDJP"}, {"drill_id": "L9.MADEUP"})
    plan = coach.plan_next_session(profile())
    assert plan["source"] == "template" and plan["drill_id"] in enum and "without Claude" in plan["reason"]


def ask_out(**kw):
    return {"answer": "Start B as a new phrase begins, then raise it over 8 or 16 bars.",
            "covered": True, "cited_cards": ["L2.D6"], "quotes": [QUOTE]} | kw


def test_ask_covered(monkeypatch):
    CLI(monkeypatch, ask_out())
    out = coach.ask_coach("How do I do a fade?", profile())
    assert out["source"] == "claude_code" and out["cited_cards"] == ["L2.D6"], out
    assert f'L2.D6 (Ten fades): "{QUOTE}"' in out["text"]


def test_ask_not_covered(monkeypatch):
    CLI(monkeypatch, ask_out(answer="Scratching is a separate hand skill.", covered=False,
                             cited_cards=[], quotes=[]))
    out = coach.ask_coach("How do I scratch?", profile())
    assert out["text"].startswith(coach.NOT_COVERED) and out["cited_cards"] == []


@pytest.mark.parametrize("bad", [
    {"quotes": ["anchor your entry to the beat before"]},
    {"quotes": []},
    {"cited_cards": []},
    {"answer": "Raise B over 27 bars."},
    {"answer": "You started 1.92 beats early."},
    {"answer": "Look at e99."},
])
def test_ask_rejects_then_searches(monkeypatch, bad):
    CLI(monkeypatch, ask_out(**bad), ask_out(**bad))
    out = coach.ask_coach("How do I do a fade?", profile(), report=report())
    assert out["source"] == "template" and out["problems"] and "L2.D6" in out["cited_cards"], out


def test_ask_template():
    out = coach.ask_coach("ten fades", profile(), backend="template")
    assert out["cited_cards"][0] == "L2.D6" and "Ten fades" in out["text"]
    assert coach.ask_coach("zzz qqq", profile(), backend="template")["cited_cards"] == []
