"""The web server, against an engine without MIDI ports and fake telemetry."""
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from djteacher import engine as engine_mod
from djteacher import paths, protocol
from djteacher.contracts import AttemptResult, StepResult, TrackMeta, TransitionReport
from djteacher.engine import Attempt, TeacherEngine
from djteacher.server import app as server

TRACK = TrackMeta(track_id=7, path="/songs/practice/Fake.mp3", file_bpm=128.0, duration=200.0,
                  anchor_s=1.0, anchor_verified=True, phrase_bars=8)


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setattr(engine_mod, "mixxx_running", lambda: False)
    e = TeacherEngine(open_ports=False)
    e.settings = engine_mod.Settings(coach_backend="template")
    e.bridge.dump_state = lambda: None   # no MIDI out without ports
    yield e
    if not e._lockf.closed:   # not already closed by the app's shutdown
        e.close()


@pytest.fixture
def client(engine):
    with TestClient(server.create_app(engine=engine)) as c:
        yield c


def feed(engine, *payloads):
    for p in payloads:
        engine.bridge.feed(protocol.encode_sysex(p))


def both_decks_playing(engine):
    deck = {"beat_distance": 0.25, "bpm": 128.0, "play": 1, "volume": 1, "playposition": 0.3}
    feed(engine, "H|1|1.0",
         protocol.encode_snapshot(2, {"[Channel1]": deck, "[Channel2]": dict(deck, beat_distance=0.3),
                                      "[Main]": {"crossfader": 0.5}}),
         *[f"E|3|{g}|{k}|{v}" for g in ("[Channel1]", "[Channel2]")
           for k, v in (("track_loaded", 1), ("duration", 200), ("file_bpm", 128),
                        ("hotcue_1_position", 0))])


def test_isolated_data_dir():
    assert paths.DATA_DIR.resolve() != paths.PROJECT_ROOT / "data"


def test_catalog_order_and_cards(client):
    body = client.get("/api/catalog").json()
    order = ["L0", "L1", "L2", "L3", "L4", "SB", "L5", "L6", "L7", "L8", "L9", "L10", "L11", "OPT"]
    assert body["order"] == order == [l["id"] for l in body["lessons"]]
    assert all(l["title"] and l["cards"] for l in body["lessons"])
    card = client.get("/api/card/L2.D6").json()
    assert card["id"] == "L2.D6" and card["scored"] and card["listen_first"] and card["live_help"]
    assert client.get("/api/card/SB.D5.hold").json()["live_help"] is False
    missing = client.get("/api/card/nope")
    assert missing.status_code == 404 and "nope" in missing.json()["detail"]


def test_settings_validation(client, engine):
    body = client.get("/api/settings").json()
    assert body["models"] and "claude_code" in body and "efforts" in body
    for bad in ({"attempt_model": "gpt"}, {"coach_backend": "openai"}, {"effort": "extreme"},
                {"nonsense": 1}, {"record": "yes"}, {"latency_ms": "a"}, {"mixxx_profile": ""},
                {"mixxx_profile": "/tmp"}):
        r = client.post("/api/settings", json=bad)
        assert r.status_code == 400 and isinstance(r.json()["detail"], str), bad
    model = body["models"][-1]["id"]
    saved = client.post("/api/settings", json={"plan_model": model, "effort": "low",
                                               "models": []}).json()
    assert saved["plan_model"] == model and saved["effort"] == "low"
    assert json.loads(paths.SETTINGS.read_text())["plan_model"] == model


def test_drill_preflight_and_start_without_mixxx(client):
    assert client.post("/api/attempt/start").status_code == 409
    r = client.post("/api/drill", json={"drill_id": "L2.D6", "fade_bars": 8}).json()
    assert r["params"]["fade_bars"] == 8 and r["params"]["deck_b"] == "[Channel2]"
    checks = {c["id"]: c for c in client.get("/api/preflight").json()}
    assert not checks["mixxx"]["ok"] and not checks["track_1"]["ok"]
    r = client.post("/api/attempt/start")
    assert r.status_code == 409 and "not connected" in r.json()["detail"]
    assert client.post("/api/drill", json={"drill_id": "L2.D6", "deck_a": "3"}).status_code == 400
    assert client.post("/api/attempt/stop").status_code == 409
    assert client.post("/api/fix", json={"action": "set", "group": "[Master]", "key": "gain",
                                         "value": 5}).status_code == 400


def test_live_redaction_for_ear_drills(client, engine):
    engine.deck_track = lambda d: TRACK
    both_decks_playing(engine)
    client.post("/api/drill", json={"drill_id": "L2.D6"})
    live = engine.live()
    assert {"bpm", "file_bpm", "count"} <= live["decks"]["1"].keys()
    assert "phase_ms" in live and live["crossfader"] == 0.5
    assert live["decks"]["1"]["has_hotcue1"]   # a cue at position 0 is still a cue

    client.post("/api/drill", json={"drill_id": "SB.D5.hold"})
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "live" and msg["status"]["live_help_allowed"] is False
    data = msg["data"]
    assert "phase_ms" not in data and "crossfader" not in data
    for deck in data["decks"].values():
        assert not {"bpm", "file_bpm", "count"} & deck.keys()


def test_decks_empty_once_mixxx_goes_quiet(engine):
    engine.deck_track = lambda d: TRACK if engine._state("[Channel1]") else None
    both_decks_playing(engine)
    assert engine.live()["decks"]["1"]["loaded"]
    engine.bridge._last_hello -= 10
    live = engine.live()
    assert not live["connected"] and not live["decks"]["1"]["loaded"]
    assert live["decks"]["1"]["track"] is None and "phase_ms" not in live


def test_stop_ends_recording_even_if_mixxx_stalls(engine):
    toggles = []
    engine.bridge.toggle_recording = lambda: toggles.append(1)
    feed(engine, "H|1|1.0", "E|2|[Recording]|status|2")
    engine.attempts.append(Attempt("a1", "L2.D6", {}, 0.0, time.time(), started_recording=True))
    engine.current = engine.attempts[0]
    engine.bridge._last_hello -= 10
    engine.stop_attempt()
    assert toggles == [1]


def fake_attempt(engine, recording=None, listen_first=True):
    steps = [StepResult("s", "step", "pass", "target")]
    att = Attempt("a1", "L2.D6", {}, 0.0, time.time(), t_end=10.0, listen_first=listen_first,
                  recording_file=recording)
    att.result = AttemptResult("a1", "L2.D6", 0.0, 10.0, steps)
    att.report = TransitionReport("a1", "L2.D6", None, steps)
    att.coach = {"text": "built-in", "source": "template", "verified": True, "problems": [],
                 "pending": False}
    engine.attempts.append(att)
    engine._save_report(att)
    return att


def test_listen_first_withholding_and_coach_push(client, engine):
    engine.settings.coach_backend = "claude_code"
    calls = []

    def slow_coach(attempt_id):
        calls.append(attempt_id)
        time.sleep(0.2)
        a = engine.attempt(attempt_id)
        a.coach = {"text": "from claude", "source": "claude_code", "pending": False}
        return a.coach

    engine.coach = slow_coach
    fake_attempt(engine)
    r = client.get("/api/attempt/a1").json()
    assert r["withheld"] and "result" not in r and "coach" not in r
    assert client.get("/api/attempts").json()[0]["passed"] is None
    mine = Path(engine.rec.session_dir).name
    assert mine not in [h["session"] for h in client.get("/api/history").json()]
    ask = client.post("/api/ask", json={"question": "how did I do?", "attempt_id": "a1"})
    assert ask.status_code == 409

    with client.websocket_connect("/ws") as ws:
        r = client.post("/api/attempt/a1/listened").json()
        assert not r["withheld"] and r["coach"]["pending"] and r["coach"]["text"] == "built-in"
        client.post("/api/attempt/a1/listened")   # a double click must not ask twice
        while (msg := ws.receive_json())["type"] != "coach":
            pass
    assert msg["attempt_id"] == "a1" and msg["coach"]["source"] == "claude_code"
    assert calls == ["a1"]
    assert client.get("/api/attempts").json()[0]["passed"] is True
    assert mine in [h["session"] for h in client.get("/api/history").json()]


def test_coach_failure_keeps_template(client, engine):
    engine.settings.coach_backend = "claude_code"

    def broken(_):
        raise RuntimeError("boom")

    engine.coach = broken
    fake_attempt(engine)
    seen = {}
    with client.websocket_connect("/ws") as ws:
        client.post("/api/attempt/a1/listened")
        while not {"coach", "toast"} <= seen.keys():
            msg = ws.receive_json()
            seen[msg["type"]] = msg
    assert "boom" in seen["toast"]["message"]
    assert seen["coach"]["coach"] == {"text": "built-in", "source": "template", "verified": True,
                                      "problems": [], "pending": False}


def test_recording(client, engine, tmp_path):
    assert client.get("/api/attempt/a1/recording").status_code == 404   # no such attempt
    att = fake_attempt(engine)
    r = client.get("/api/attempt/a1/recording")
    assert r.status_code == 404 and "no recording" in r.json()["detail"]
    f = tmp_path / "take.mp3"
    f.write_bytes(b"ID3fake")
    att.recording_file = str(f)
    r = client.get("/api/attempt/a1/recording")
    assert r.content == b"ID3fake" and r.headers["content-type"] == "audio/mpeg"


def test_local_only_placeholder_and_dev_endpoint(client, monkeypatch, tmp_path):
    assert client.post("/api/attempt/start", headers={"origin": "http://evil.example"}).status_code == 400
    assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 400
    monkeypatch.setattr(server, "STATIC_DIR", tmp_path)
    assert "server is running" in client.get("/").text
    assert client.get("/%2e%2e/app.py").status_code == 404
    assert client.post("/api/dev/set", json={"group": "[Master]", "key": "gain",
                                             "value": 0}).status_code in (404, 405)
