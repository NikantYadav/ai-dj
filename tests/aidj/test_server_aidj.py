"""The AI DJ web server, against a stub conductor and a mocked claude runner."""
import time

import pytest
from fastapi.testclient import TestClient

from aidj.bridge import install
from aidj.llm import LLMClient, LLMConfig
from aidj.planner.features import synthetic_library
from aidj.server import app as server
from aidj.server.eventlog import EventLog
from aidj.server.settings import UISettings


class StubConductor:
    def __init__(self, fail_status=False):
        self.calls, self.fail_status = [], fail_status
        self.tracks = synthetic_library(8)

    def status(self):
        if self.fail_status:
            raise RuntimeError("down")
        t = self.tracks[0]
        return {"now_playing": {"hash": t.content_hash, "title": t.title, "position_s": 12.0, "duration_s": 200.0},
                "played": [], "float": float("nan")}

    def nudge(self, d): self.calls.append(("nudge", d))
    def skip(self): self.calls.append(("skip",))
    def request(self, r): self.calls.append(("request", r))
    def rate(self, v): self.calls.append(("rate", v))
    def pause_ai(self): self.calls.append(("pause_ai",))
    def resume(self): self.calls.append(("resume",))
    def stop(self): self.calls.append(("stop",))


class Runner:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def __call__(self, prompt, system, schema, model, effort=None, timeout=60):
        self.calls.append((prompt, schema))
        if self.error:
            raise self.error
        return self.reply


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    monkeypatch.delenv("AIDJ_NO_LLM", raising=False)
    monkeypatch.setattr(install, "mixxx_running", lambda: False)
    from djteacher.coach import claude_code
    monkeypatch.setattr(claude_code, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("real claude")))
    monkeypatch.setattr(claude_code, "find_binary", lambda: None)
    return tmp_path


def build(conductor=None, runner=None, **kw):
    log = EventLog("test")
    llm = LLMClient(LLMConfig(), runner=runner or Runner(reply={}), logger=log)
    app = server.create_app(conductor, tracks=synthetic_library(8), llm=llm, logger=log,
                            settings=kw.pop("settings", UISettings()), persist_settings=False, **kw)
    return app, log


@pytest.fixture
def stub():
    return StubConductor()


@pytest.fixture
def client(stub):
    app, log = build(stub)
    with TestClient(app) as c:
        c.log = log
        yield c


def test_state_without_and_with_a_conductor(stub):
    app, _ = build(None)
    with TestClient(app) as c:
        s = c.get("/api/state").json()
        assert s["running"] is False and s["status"] is None and s["llm"]["model"] == "sonnet"
        assert c.post("/api/skip").status_code == 409                # nothing to control yet
    app, _ = build(stub)
    with TestClient(app) as c:
        s = c.get("/api/state").json()
        assert s["running"] and s["status"]["now_playing"]["title"] == "synth00"
        assert s["status"]["float"] is None                          # NaN is not JSON


def test_a_failing_status_does_not_break_the_feed():
    app, _ = build(StubConductor(fail_status=True))
    with TestClient(app) as c:
        assert "status() failed" in c.get("/api/state").json()["status"]["error"]


def test_controls_reach_the_conductor(client, stub):
    assert client.post("/api/nudge", json={"delta": 1}).json() == {"ok": True}
    client.post("/api/nudge", json={"delta": -1})
    client.post("/api/skip")
    client.post("/api/rate", json={"value": 1})
    client.post("/api/rate", json={"value": -1})
    client.post("/api/pause")
    client.post("/api/resume")
    client.post("/api/stop")
    assert stub.calls == [("nudge", 1), ("nudge", -1), ("skip",), ("rate", 1), ("rate", -1),
                          ("pause_ai",), ("resume",), ("stop",)]
    assert client.post("/api/nudge", json={"delta": 5}).status_code == 400
    assert client.post("/api/rate", json={"value": 0}).status_code == 400
    kinds = [e["kind"] for e in client.log.recent]
    assert kinds.count("nudge") == 2 and "skip" in kinds and all(e["src"] == "ui" for e in client.log.recent)


def test_request_uses_claude_and_sends_a_clean_dict(stub):
    target = stub.tracks[3].content_hash
    runner = Runner(reply={"track_hashes": [target], "category": ["punjabi"]})
    app, log = build(stub, runner)
    with TestClient(app) as c:
        r = c.post("/api/request", json={"text": "play the fourth one"}).json()
    assert r["request"] == {"track_hashes": [target]} and r["source"] == "llm" and r["applied"]
    assert stub.calls == [("request", {"track_hashes": [target]})]
    assert "Play next" in r["summary"]
    enum = runner.calls[0][1]["properties"]["track_hashes"]["items"]["enum"]
    assert target in enum and stub.tracks[0].content_hash not in enum        # the current track is not a candidate
    assert any(e["kind"] == "llm_call" and e["ok"] for e in log.recent)


def test_request_with_an_invented_hash_falls_back_and_still_works(stub):
    app, log = build(stub, Runner(reply={"track_hashes": ["made-up-hash"]}))
    with TestClient(app) as c:
        r = c.post("/api/request", json={"text": "more upbeat punjabi"}).json()
    assert r["source"] == "fallback" and "grounding" in r["error"]
    assert r["request"].get("category") == ["punjabi"] and r["applied"]
    assert stub.calls and stub.calls[0][1] != {"track_hashes": ["made-up-hash"]}
    assert any(e["kind"] == "llm_call" and e["ok"] is False for e in log.recent)


def test_request_through_a_claude_outage(stub):
    app, _ = build(stub, Runner(error=RuntimeError("claude unreachable")))
    with TestClient(app) as c:
        r = c.post("/api/request", json={"text": "calm romantic"}).json()
    assert r["source"] == "fallback" and r["request"]["category"] == ["romantic_pop"] and r["applied"]


def test_not_understood_request_is_not_sent(client, stub):
    r = client.post("/api/request", json={"text": "qwerty zxcv"}).json()
    assert r["understood"] is False and r["applied"] is False and stub.calls == []
    assert client.post("/api/request", json={"text": "  "}).status_code == 400


def test_skeleton_then_plan_endpoint(stub):
    reply = {"total_minutes": 60, "blocks": [
        {"name": "open", "minutes": 25, "energy_start": 3, "energy_end": 5, "category": ["bollywood"]},
        {"name": "peak", "minutes": 35, "energy_start": 7, "energy_end": 9, "category": ["punjabi"]}]}
    app, _ = build(stub, Runner(reply=reply))
    with TestClient(app) as c:
        sk = c.post("/api/skeleton", json={"brief": "wedding, 1 hour, punjabi peak"}).json()
        assert sk["source"] == "llm" and [b["name"] for b in sk["blocks"]] == ["open", "peak"]
        plan = c.post("/api/plan", json={"blocks": sk["blocks"]}).json()
        assert plan["tracks"] >= 2 and plan["slots"][0]["transition"] is None
        assert plan["slots"][1]["transition"]["technique"]
        assert {s["block"] for s in plan["slots"]} <= {"open", "peak"}
        assert c.get("/api/plan").json()["tracks"] == plan["tracks"]
        bad = c.post("/api/plan", json={"blocks": [{"name": "x", "minutes": 10, "energy_start": 0, "energy_end": 3}]})
        assert bad.status_code == 400 and "energies" in bad.json()["detail"]
        invented = c.post("/api/plan", json={"blocks": [{"name": "x", "minutes": 10, "energy_start": 1, "energy_end": 3,
                                                        "filters": {"category": ["jazz"]}}]})
        assert invented.status_code == 200          # a hand-typed unknown category only warns
        assert any("jazz" in n and "not in the library" in n for n in invented.json()["notes"])


def test_default_skeleton_from_the_ui_can_be_planned_as_is(stub):
    """Regression: the wedding skeleton names 'other', which this library lacks; it must not block planning."""
    app, _ = build(stub, Runner(error=RuntimeError("down")))
    with TestClient(app) as c:
        sk = c.post("/api/skeleton", json={"brief": "wedding 60 minutes"}).json()
        assert all("other" not in b["filters"].get("category", []) for b in sk["blocks"])
        assert c.post("/api/plan", json={"blocks": sk["blocks"]}).status_code == 200
        legacy = [{"name": "a", "minutes": 20, "energy_start": 2, "energy_end": 4, "filters": {"category": ["other"]}}]
        assert c.post("/api/plan", json={"blocks": legacy}).status_code == 200


def test_skeleton_falls_back_when_claude_is_down(stub):
    app, _ = build(stub, Runner(error=TimeoutError("slow")))
    with TestClient(app) as c:
        sk = c.post("/api/skeleton", json={"brief": "Sangeet, 2 hours"}).json()
        assert sk["source"] == "fallback" and sk["blocks"][0]["name"] == "welcome_dinner"
        assert abs(sum(b["minutes"] for b in sk["blocks"]) - 120) < 0.5
        assert c.post("/api/skeleton", json={"brief": " "}).status_code == 400


def test_library_audit_sheet_and_log(client, tmp_path):
    lib = client.get("/api/library").json()
    assert len(lib["tracks"]) == 8 and {"bpm", "key", "energy", "vocal_pct", "grid_reliable", "category"} <= lib["tracks"][0].keys()
    assert lib["summary"]["n_tracks"] == 8 and lib["audit_sheet"]["exists"] is False
    assert client.get("/api/audit-sheet").status_code == 404
    (tmp_path / "audit_sheet.csv").write_text("track,bpm\nx,120\n")
    assert client.get("/api/library").json()["audit_sheet"]["exists"] is True
    assert client.get("/api/audit-sheet").text.startswith("track,bpm")
    client.post("/api/skip")
    kinds = [e["kind"] for e in client.get("/api/log?n=50").json()["events"]]
    assert "skip" in kinds


def test_settings_validation_and_persistence(tmp_path):
    app, _ = build(None)
    with TestClient(app) as c:
        s = c.get("/api/settings").json()
        assert s["model"] == "sonnet" and s["settings_path"] == "" and s["mixxx_binary_effective"]
        assert c.post("/api/settings", json={"model": "haiku", "effort": "low", "timeout_s": 20}).json()["model"] == "haiku"
        assert app.state.s.llm.config.model == "haiku" and app.state.s.llm.config.effort == "low"
        assert c.post("/api/settings", json={"timeout_s": 100}).status_code == 400    # > 45 s
        assert c.post("/api/settings", json={"effort": "extreme"}).status_code == 400
        assert c.post("/api/settings", json={"bogus": 1}).status_code == 400


def test_settings_are_saved_to_disk(tmp_path):
    from aidj.server.settings import load_settings, save_settings
    s = UISettings()
    s.update({"model": "opus", "settings_path": "/tmp/p"})
    save_settings(s)
    assert load_settings().model == "opus" and load_settings().settings_path == "/tmp/p"


def test_install_mapping_refuses_while_mixxx_runs(monkeypatch, tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "mixxx.cfg").write_text("[Controller]\n")
    app, _ = build(None)
    with TestClient(app) as c:
        assert c.post("/api/install-mapping", json={}).status_code == 400            # no default path
        monkeypatch.setattr(install, "mixxx_running", lambda: True)
        r = c.post("/api/install-mapping", json={"settings_path": str(profile)})
        assert r.status_code == 409 and "running" in r.json()["detail"]
        assert not (profile / "controllers").exists()
        monkeypatch.setattr(install, "mixxx_running", lambda: False)
        r = c.post("/api/install-mapping", json={"settings_path": str(profile)})
        assert r.status_code == 200 and r.json()["check"]["ok"] is True
        assert (profile / "controllers" / install.MAPPING_JS).is_file()
        assert c.post("/api/install-mapping", json={"settings_path": str(tmp_path / "nope")}).status_code == 404


def test_doctor_lists_the_checks():
    app, _ = build(None)
    with TestClient(app) as c:
        names = [x["name"] for x in c.get("/api/doctor").json()["checks"]]
    assert {"claude binary", "feature store", "mapping installed", "patched Mixxx", "virtual MIDI port"} <= set(names)


def test_only_local_hosts_are_served(client):
    assert client.get("/api/state", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/state", headers={"origin": "http://evil.example"}).status_code == 400
    assert client.get("/").status_code == 200 and "AI DJ" in client.get("/").text


def test_static_files_are_served(client):
    for name in ("app.js", "live.js", "plan.js", "library.js", "log.js", "settings.js", "styles.css", "aidj.css", "util.js"):
        assert client.get("/" + name).status_code == 200, name


def test_websocket_streams_live_frames(client):
    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["type"] == "live" and first["running"] is True
        t0 = time.monotonic()
        for _ in range(3):
            assert ws.receive_json()["type"] == "live"
        assert time.monotonic() - t0 < 2.0                          # ~4 Hz


def test_websocket_refuses_foreign_origins(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/ws", headers={"origin": "http://evil.example"}) as ws:
            ws.receive_json()


def test_start_needs_a_plan_then_hands_over_to_the_launcher(stub):
    launched = {}

    class FakeLauncher:
        phase, message = "idle", ""

        def __init__(self, tracks, settings, logger, planner):
            launched["settings"] = settings

        def start(self, plan=None, blocks=None):
            launched["plan"] = plan
            return stub

        def status(self):
            return {"phase": self.phase, "message": ""}

        def stop(self):
            pass

    app, _ = build(None, launcher_factory=FakeLauncher)
    with TestClient(app) as c:
        assert c.post("/api/start", json={}).status_code == 400                   # no plan yet
        blocks = [{"name": "a", "minutes": 20, "energy_start": 3, "energy_end": 6}]
        c.post("/api/plan", json={"blocks": blocks})
        assert c.post("/api/start", json={"settings_path": "/p"}).status_code == 202
        for _ in range(50):
            if c.get("/api/state").json()["running"]:
                break
            time.sleep(0.05)
        assert c.get("/api/state").json()["running"] is True
        assert launched["settings"].settings_path == "/p" and launched["plan"].slots
        assert c.post("/api/start", json={}).status_code == 409                   # already running


# ------------------------------------------------------------------ the real Conductor (simulated Mixxx)

def test_real_conductor_status_and_controls_through_the_server():
    from aidj.conductor.sim import make_conductor, run
    from aidj.planner import Planner, party_blocks
    tracks = synthetic_library(10)
    plan = Planner().plan_set(tracks, party_blocks(30), allow_repeats=False)
    cond, bridge, fake, audit = make_conductor(tracks, plan, strict=False, write=False)
    run(cond, bridge, 40.0, audit=audit)
    runner = Runner(reply={})
    log = cond.log
    llm = LLMClient(LLMConfig(), runner=runner, logger=log)
    app = server.create_app(cond, tracks=tracks, llm=llm, logger=log, settings=UISettings(), persist_settings=False)
    with TestClient(app) as c:
        s = c.get("/api/state").json()
        st = s["status"]
        assert s["running"] and st["phase"] in ("running", "starting", "ending") and st["now_playing"]["title"]
        assert st["now_playing"]["energy"] is not None and "target_energy" in st      # enriched by the server
        assert {"L1", "L2", "L3"} <= set(st["fallbacks"])
        assert c.post("/api/nudge", json={"delta": 1}).status_code == 200
        assert c.post("/api/pause").status_code == 200 and c.get("/api/state").json()["status"]["paused"] is True
        assert c.post("/api/resume").status_code == 200
        r = c.post("/api/request", json={"text": "more upbeat punjabi"}).json()
        assert r["applied"] and cond._pending_request == r["request"]
        # the played / current tracks are never offered to the model
        enum = runner.calls[0][1]["properties"]["track_hashes"]["items"]["enum"]
        assert st["now_playing"]["hash"] not in enum and not set(cond.played) & set(enum)
        assert c.post("/api/rate", json={"value": 1}).status_code == 200
        kinds = [e["kind"] for e in c.get("/api/log").json()["events"]]
        assert "nudge" in kinds and "llm_call" in kinds


# ------------------------------------------------------------------ set lifecycle through the UI

def _lifecycle_app(tmp_path, hello_plan):
    """Real SetLauncher with fakes. hello_plan: one bool per start attempt (does Mixxx say hello?)."""
    import threading
    from aidj.server.launcher import SetLauncher
    state = {"bridges": [], "attempt": 0, "gate": None, "procs": []}

    class Bridge:
        def __init__(self, hello):
            self.hello, self.closed, self.n = hello, False, 0
            state["bridges"].append(self)

        def connected(self):
            self.n += 1
            return self.hello and self.n > 1

        def capabilities(self):
            return {"load_track": True}

        def close(self):
            self.closed = True

    class Cond:
        def __init__(self, bridge, planner, features, plan, logger):
            self.phase, self.plan = "running", plan

        def start(self):
            pass

        def status(self):
            return {"phase": self.phase}

        def stop(self):
            self.phase = "stopped"

    class Proc:
        pid = 1

        def __init__(self):
            self.terminated = False
            state["procs"].append(self)

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

    def factory(tracks, settings, logger, planner):
        hello = hello_plan[min(state["attempt"], len(hello_plan) - 1)]
        state["attempt"] += 1
        gate = state["gate"]
        launcher = SetLauncher(tracks, settings, logger, planner, bridge_factory=lambda **k: Bridge(hello),
                               popen=lambda *a, **k: Proc(), conductor_factory=Cond,
                               mixxx_running_fn=lambda: False, hello_timeout_s=0.2, sleep=lambda s: time.sleep(0.01))
        if gate is not None:
            real = launcher.wait_for_hello
            launcher.wait_for_hello = lambda: (gate.wait(5), real())[1]
        return launcher

    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "mixxx.cfg").write_text("")
    app, _ = build(None, launcher_factory=factory, settings=UISettings(settings_path=str(profile)))
    return app, state


def _wait(c, cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = c.get("/api/state").json()
        if cond(s):
            return s
        time.sleep(0.03)
    raise AssertionError(c.get("/api/state").json())


BLOCKS = [{"name": "a", "minutes": 20, "energy_start": 3, "energy_end": 6}]


def test_failed_start_releases_the_port_and_can_be_retried(tmp_path):
    app, state = _lifecycle_app(tmp_path, [False, True])
    with TestClient(app) as c:
        c.post("/api/plan", json={"blocks": BLOCKS})
        assert c.post("/api/start", json={}).status_code == 202
        s = _wait(c, lambda s: s["launch"]["phase"] == "error")
        assert "did not connect" in s["launch"]["message"] and s["running"] is False
        assert state["bridges"][0].closed and state["procs"][0].terminated      # nothing left behind
        assert c.post("/api/start", json={}).status_code == 202                  # retry
        _wait(c, lambda s: s["running"])
        assert len(state["bridges"]) == 2 and not state["bridges"][1].closed


def test_stopped_set_is_not_running_and_a_new_one_can_start(tmp_path):
    app, state = _lifecycle_app(tmp_path, [True])
    with TestClient(app) as c:
        c.post("/api/plan", json={"blocks": BLOCKS})
        c.post("/api/start", json={})
        _wait(c, lambda s: s["running"])
        assert c.post("/api/start", json={}).status_code == 409                  # running: refuse
        app.state.s.conductor.stop()                                             # as the Stop button does
        s = c.get("/api/state").json()
        assert s["running"] is False and s["ended"] == "stopped"
        assert c.post("/api/skip").status_code == 409
        assert c.post("/api/start", json={}).status_code == 202
        _wait(c, lambda s: s["running"])
        assert state["bridges"][0].closed and not state["bridges"][1].closed     # the old port was released


def test_double_start_launches_only_once(tmp_path):
    import threading
    app, state = _lifecycle_app(tmp_path, [True])
    state["gate"] = threading.Event()
    with TestClient(app) as c:
        c.post("/api/plan", json={"blocks": BLOCKS})
        assert c.post("/api/start", json={}).status_code == 202
        assert c.post("/api/start", json={}).status_code == 409
        state["gate"].set()
        _wait(c, lambda s: s["running"])
        assert len(state["bridges"]) == 1
