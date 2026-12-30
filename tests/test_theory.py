"""The theory curriculum: every shipped lesson file, and the logic on fixtures."""
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from djteacher import catalog, coach, theory
from djteacher.coach import claude_code
from djteacher.engine import Settings, TeacherEngine
from djteacher.mastery import LearnerProfile
from djteacher.server import app as server

FIXTURES = Path(__file__).parent / "fixtures" / "theory"
REAL = sorted(theory.LESSONS_DIR.glob("*.json"))


# --------------------------------------------------------------- the shipped lessons

@pytest.mark.parametrize("path", REAL, ids=[p.stem for p in REAL])
def test_shipped_lesson_is_valid(path):
    assert theory._check_file(json.loads(path.read_text(encoding="utf-8")), path.stem) == []


def test_shipped_curriculum_loads():
    theory.load_lessons(theory.LESSONS_DIR)   # prerequisites exist and have no cycle


# --------------------------------------------------------------- logic

@pytest.fixture
def lessons(tmp_path, monkeypatch):
    d = tmp_path / "theory"
    shutil.copytree(FIXTURES, d)
    monkeypatch.setenv("DJTEACHER_THEORY_DIR", str(d))
    return d


def change(d, lid, **patch):
    path = d / f"{lid}.json"
    data = json.loads(path.read_text())
    data.update(patch)
    path.write_text(json.dumps(data) + " " * len(patch))


def test_load_and_tracks(lessons):
    assert set(theory.load_lessons()) == {"T-CORE-01", "T-CORE-02", "T-EDM-01", "T-BW-01"}
    assert [(t["id"], [l["id"] for l in t["lessons"]]) for t in theory.tracks()] == [
        ("core", ["T-CORE-01", "T-CORE-02"]), ("edm", ["T-EDM-01"]), ("bollywood", ["T-BW-01"])]


def test_empty_and_missing_directories(tmp_path):
    for d in (tmp_path, tmp_path / "nope"):
        assert theory.load_lessons(d) == {}
    assert theory.available() == {} and theory.search("bars") == []
    assert all(t["lessons"] == [] for t in theory.tracks())


def test_validation_lists_every_problem(lessons):
    q = json.loads((lessons / "T-EDM-01.json").read_text())["quiz"]
    q[0]["answer"] = [9]
    q[1]["source"] = "s9"
    change(lessons, "T-EDM-01", quiz=q, skills=["juggling"], prerequisites=["T-CORE-99"])
    change(lessons, "T-BW-01", practice=[{"id": "p", "type": "listen", "instructions": "x",
                                          "drill_id": "L99.X"}])
    (lessons / "T-CORE-02.json").write_text("{ not json")
    with pytest.raises(theory.TheoryError) as err:
        theory.load_lessons()
    text = str(err.value)
    for expected in ("[9]", "unknown source 's9'", "juggling", "L99.X", "T-CORE-02.json"):
        assert expected in text
    assert set(theory.available()) == {"T-CORE-01"}
    change(lessons, "T-CORE-01", prerequisites=["T-CORE-01"])
    assert "cycle" in str(pytest.raises(theory.TheoryError, theory.load_lessons).value)


def test_missing_prerequisite_stays_visible_but_locked(lessons):
    (lessons / "T-CORE-01.json").unlink()
    assert "T-EDM-01" in theory.available()
    assert not LearnerProfile().theory_unlocked(theory.lesson("T-EDM-01"))
    with pytest.raises(theory.TheoryError, match="T-CORE-01 does not exist"):
        theory.load_lessons()


def test_quiz_hides_answers_and_grades(lessons):
    for q in theory.quiz_for("T-CORE-01"):
        assert set(q) == {"id", "type", "question", "options"}
    out = theory.grade("T-CORE-01", {"q1": [1], "q3": [0]})
    assert (out["score"], out["total"]) == (1, 3)
    first, second, third = out["per_question"]
    assert first["correct"] and first["source"]["url"].startswith("https://") and first["quote"]
    assert not second["correct"] and second["your_answer"] == []
    assert not third["correct"] and third["correct_answer"] == [0, 2]
    assert theory.grade("T-CORE-01", {"q3": [2, 0]})["per_question"][2]["correct"]
    for bad in ({"q9": [0]}, {"q1": [7]}, {"q1": [-1]}):
        with pytest.raises(ValueError):
            theory.grade("T-CORE-01", bad)
    with pytest.raises(KeyError):
        theory.grade("T-CORE-99", {})


def test_search(lessons):
    assert theory.search("What is the zorbital cycle in keherwa?")[0]["id"] == "T-BW-01"
    assert theory.search("zzz qqq") == []
    assert theory.search("zzz", include="T-EDM-01")[0]["id"] == "T-EDM-01"
    assert theory.plain("A **bar** has *four* beats [s1][s2, s3].") == "A bar has four beats."


# --------------------------------------------------------------- mastery

def test_quiz_updates_mastery_and_unlocks(lessons, tmp_path):
    p = LearnerProfile()
    edm = theory.lesson("T-EDM-01")
    assert not p.theory_unlocked(edm)
    p.record_quiz("T-CORE-01", ["theory_rhythm"], [True, True, False], "2026-12-28")
    assert not p.theory_unlocked(edm) and 0.1 < p.p_known("theory_rhythm") < 1
    p.record_quiz("T-CORE-01", ["theory_rhythm"], [True, True, True], "2026-12-29")
    p.record_quiz("T-CORE-01", ["theory_rhythm"], [False, False, False], "2026-12-30")
    assert p.theory_unlocked(edm)
    assert p.theory_quiz_results["T-CORE-01"] == {"best_score": 1.0, "attempts": 3,
                                                  "last_date": "2026-12-30"}
    p.mark_read("T-CORE-01")
    p.mark_read("T-CORE-01")
    again = LearnerProfile.load(p.save(tmp_path / "p.json"))
    assert again.lessons_read == ["T-CORE-01"] and len(again.theory_quiz_history) == 3
    assert again.theory_quiz_results == p.theory_quiz_results


def test_old_profile_json_loads(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"skills": {"fade": 0.5}, "history": [], "unlocked": ["L1"]}))
    p = LearnerProfile.load(path)
    assert p.p_known("fade") == 0.5 and p.theory_quiz_results == {} and p.lessons_read == []


def test_next_interleaves_tracks(lessons):
    p = LearnerProfile()

    def nxt():
        found = p.next_theory_lesson(theory.tracks())
        return found and found["id"]

    order = []
    while (lid := nxt()):
        order.append(lid)
        p.record_quiz(lid, [], [True])
    assert order == ["T-CORE-01", "T-CORE-02", "T-EDM-01", "T-BW-01"]
    shutil.copy(lessons / "T-EDM-01.json", lessons / "T-EDM-02.json")
    change(lessons, "T-EDM-02", id="T-EDM-02")
    shutil.copy(lessons / "T-BW-01.json", lessons / "T-BW-02.json")
    change(lessons, "T-BW-02", id="T-BW-02")
    assert nxt() == "T-EDM-02"
    p.record_quiz("T-EDM-02", [], [True])
    assert nxt() == "T-BW-02"


# --------------------------------------------------------------- server

@pytest.fixture
def client(monkeypatch):
    from djteacher import engine as engine_mod
    monkeypatch.setattr(engine_mod, "mixxx_running", lambda: False)
    e = TeacherEngine(open_ports=False)
    e.settings = Settings(coach_backend="template")
    e.bridge.dump_state = lambda: None
    from djteacher import paths
    paths.PROFILE.unlink(missing_ok=True)
    with TestClient(server.create_app(engine=e)) as c:
        yield c
    paths.PROFILE.unlink(missing_ok=True)


def test_api_with_no_lessons(client):
    body = client.get("/api/theory").json()
    assert [t["lessons"] for t in body["tracks"]] == [[], [], []]
    nxt = client.get("/api/theory/next")
    assert nxt.status_code == 200 and nxt.json()["lesson"] is None and nxt.json()["reason"]
    assert client.get("/api/theory/T-CORE-01").status_code == 404


def test_api_lesson_flow(lessons, client):
    (lessons / "T-CORE-02.json").write_text("{")
    body = client.get("/api/theory").json()
    assert body["skipped"] and [len(t["lessons"]) for t in body["tracks"]] == [1, 1, 1]
    row = body["tracks"][1]["lessons"][0]
    assert row["unlocked"] is False and row["best_score"] is None and row["read"] is False
    assert client.get("/api/theory/next").json()["lesson"]["id"] == "T-CORE-01"

    got = client.get("/api/theory/T-CORE-01")
    assert got.status_code == 200
    for q in got.json()["quiz"]:
        assert set(q) == {"id", "type", "question", "options"}
    assert "a fixture phrase groups several bars" in got.text   # claims are shown

    assert client.post("/api/theory/T-CORE-01/read", json={}).json() == {"ok": True}
    r = client.post("/api/theory/T-CORE-01/quiz",
                    json={"answers": {"q1": [1], "q2": [0], "q3": [0, 2]}}).json()
    assert r["score"] == 3 and r["passed"] and r["best_score"] == 1.0
    assert client.post("/api/theory/T-CORE-01/quiz", json={"answers": {"q1": [9]}}).status_code == 400
    assert client.post("/api/theory/T-CORE-01/quiz", json={}).status_code == 400
    assert client.post("/api/theory/T-NOPE/read", json={}).status_code == 404

    row = client.get("/api/theory").json()["tracks"][1]["lessons"][0]
    assert row["unlocked"] is True
    prof = client.get("/api/profile").json()
    assert prof["theory"]["read"] == ["T-CORE-01"] and prof["theory"]["history"][0]["score"] == 3
    assert prof["theory"]["skills"]["theory_rhythm"] > 0.5
    assert not any(k.startswith("theory_") for k in prof["skills"])


def test_api_ask_lists_lessons(lessons, client):
    r = client.post("/api/ask", json={"question": "zorbital?", "lesson_id": "T-BW-01"}).json()
    assert r["cited_lessons"][0] == "T-BW-01" and r["lesson_titles"]["T-BW-01"]
    assert client.post("/api/ask", json={"question": "x", "lesson_id": "T-NOPE"}).status_code == 404


# --------------------------------------------------------------- coach, mocked Claude Code

def mock_claude(monkeypatch, *replies):
    calls, queue = [], list(replies)

    def run_full(prompt, system, schema, model, effort, timeout):
        calls.append((prompt, schema))
        return {"structured_output": queue.pop(0), "total_cost_usd": 0.0}

    monkeypatch.setattr(claude_code, "run_full", run_full)
    return calls


def reply(**kw):
    return {"answer": "The zorbital cycle in keherwa has 8 beats and begins on sam (T-BW-01) [s1].",
            "covered": True, "cited_cards": [], "cited_lessons": ["T-BW-01"],
            "quotes": ["the zorbital cycle of keherwa has 8 beats"]} | kw


def ask(question="What is the zorbital cycle?", **kw):
    return coach.ask_coach(question, LearnerProfile(), backend="claude_code", **kw)


def test_ask_cites_a_lesson(lessons, monkeypatch):
    calls = mock_claude(monkeypatch, reply())
    out = ask()
    assert out["source"] == "claude_code", out["problems"]
    assert out["cited_lessons"] == ["T-BW-01"] and out["cited_cards"] == []
    assert 'T-BW-01 (Keherwa, the zorbital cycle): "the zorbital' in out["text"]
    assert "From the theory lessons:" in out["text"] and "[s1]" not in out["text"]
    prompt, schema = calls[0]
    assert schema["properties"]["cited_lessons"]["items"]["enum"][0] == "T-BW-01"
    assert "how many beats are in a fixture bar" not in prompt   # no quiz content


@pytest.mark.parametrize("quote", ["the zorbital cycle of keherwa has eight beats",   # claim quote
                                   "of keherwa has 8 beats and starts on sam."])
def test_ask_quote_from_claim_or_body(lessons, monkeypatch, quote):
    mock_claude(monkeypatch, reply(quotes=[quote]))
    assert ask()["source"] == "claude_code"


@pytest.mark.parametrize("bad", [
    {"quotes": ["keherwa is a very nice cycle indeed"]},
    {"cited_lessons": []},
    {"cited_lessons": ["T-EDM-77"]},
    {"answer": "It has 27 beats."},
])
def test_ask_rejects_bad_lesson_answers(lessons, monkeypatch, bad):
    mock_claude(monkeypatch, reply(**bad), reply(**bad))
    out = ask()
    assert out["source"] == "template" and out["problems"] and "T-BW-01" in out["cited_lessons"]


def test_ask_without_lessons_keeps_the_old_schema(monkeypatch):
    calls = mock_claude(monkeypatch, {"answer": "No idea.", "covered": False, "cited_cards": [],
                                      "quotes": []})
    out = ask()
    assert out["cited_lessons"] == [] and out["text"].startswith(coach.NOT_COVERED)
    assert "cited_lessons" not in calls[0][1]["properties"]


def test_ask_survives_a_broken_theory_module(monkeypatch):
    monkeypatch.setattr(theory, "search", lambda *a, **k: 1 / 0)
    assert coach.ask_coach("ten fades", LearnerProfile(), backend="template")["cited_cards"]


def test_card_quote_is_checked_and_printed_unaltered(monkeypatch):
    """Lesson text is stripped of Markdown before comparing; card text must not be."""
    cards = dict(catalog.load_catalog())
    quote = "1. Press play_cue on *deck B* when ready ."
    cards["L2.D6"] = replace(cards["L2.D6"], source_steps=quote)
    monkeypatch.setattr(catalog, "load_catalog", lambda: cards)
    assert theory.plain(quote) != quote
    mock_claude(monkeypatch, {"answer": "Press play on deck B when ready.", "covered": True,
                              "cited_cards": ["L2.D6"], "quotes": [quote]})
    out = ask()
    assert out["source"] == "claude_code", out["problems"]
    assert f'"{quote}"' in out["text"]
