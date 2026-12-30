"""SetLauncher: the order of things, with a fake bridge, popen and conductor (no real Mixxx)."""
import pytest

from aidj.planner.features import synthetic_library
from aidj.server.launcher import LaunchError, SetLauncher, port_free
from aidj.server.settings import UISettings


class FakeBridge:
    def __init__(self, events, hello=True, load_track=True, **kw):
        self.events, self.hello, self.load_track, self.closed, self.n = events, hello, load_track, False, 0
        events.append("bridge")

    def connected(self):
        self.n += 1
        return self.hello and self.n > 1

    def capabilities(self):
        return {"load_track": self.load_track, "sysex_in": True}

    def close(self):
        self.closed = True


class FakeProc:
    pid = 4242

    def poll(self):
        return None


class FakeConductor:
    def __init__(self, bridge, planner, features, plan, logger):
        self.args = (bridge, planner, features, plan, logger)
        self.started, self.stopped = False, False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "mixxx.cfg").write_text("")
    return tmp_path / "p"


def make(profile, events, running=False, **kw):
    settings = UISettings(settings_path=str(profile), mixxx_binary="/opt/mixxx")
    popen_calls = []

    def popen(cmd, **k):
        events.append("mixxx")
        popen_calls.append((cmd, k))
        return FakeProc()

    launcher = SetLauncher(synthetic_library(8), settings, lambda k, d: events.append(k),
                           bridge_factory=kw.pop("bridge_factory", lambda **k: FakeBridge(events, **k)),
                           popen=popen, conductor_factory=kw.pop("conductor_factory", FakeConductor),
                           mixxx_running_fn=lambda: running, hello_timeout_s=kw.pop("timeout", 5),
                           sleep=lambda s: None, **kw)
    return launcher, popen_calls


def blocks():
    from aidj.contracts import BlockSpec
    return [BlockSpec("a", 20, 3, 6, {})]


def test_bridge_is_created_before_mixxx_and_settings_path_is_passed(profile):
    events = []
    launcher, popen_calls = make(profile, events)
    cond = launcher.start(blocks=blocks())
    order = [e for e in events if e in ("bridge", "mixxx")]
    assert order == ["bridge", "mixxx"] and launcher.order == ["bridge", "mixxx", "hello", "conductor"]
    cmd, kw = popen_calls[0]
    assert cmd == ["/opt/mixxx", "--settings-path", f"{profile.resolve()}/"] and kw["start_new_session"]
    assert cond.started and cond.args[0] is launcher.bridge and cond.args[3].slots
    assert launcher.status()["phase"] == "running" and launcher.status()["mixxx_pid"] == 4242


def test_running_mixxx_is_not_launched_again(profile):
    events = []
    launcher, popen_calls = make(profile, events, running=True)
    launcher.start(blocks=blocks())
    assert popen_calls == [] and "mixxx_already_running" in launcher.order


def test_no_settings_path_means_no_bridge_and_no_mixxx():
    events = []
    settings = UISettings()                       # settings_path == "" : there is no default profile
    launcher = SetLauncher(synthetic_library(8), settings, lambda k, d: None,
                           bridge_factory=lambda **k: FakeBridge(events), conductor_factory=FakeConductor,
                           popen=lambda *a, **k: events.append("mixxx"), mixxx_running_fn=lambda: False)
    with pytest.raises(LaunchError, match="settings folder"):
        launcher.start(blocks=blocks())
    assert events == []


def test_missing_conductor_fails_before_any_port_or_process(profile, monkeypatch):
    events = []
    launcher, popen_calls = make(profile, events, conductor_factory=None)
    import importlib
    real = importlib.import_module
    monkeypatch.setattr(importlib, "import_module", lambda n, *a: (_ for _ in ()).throw(ImportError("no module")) if n == "aidj.conductor.session" else real(n, *a))
    with pytest.raises(LaunchError, match="conductor"):
        launcher.start(blocks=blocks())
    assert events.count("bridge") == 0 and popen_calls == [] and launcher.phase == "error"


def test_unpatched_mixxx_is_refused(profile):
    events = []
    launcher, _ = make(profile, events, bridge_factory=lambda **k: FakeBridge(events, load_track=False, **k))
    with pytest.raises(LaunchError, match="engine.loadTrack"):
        launcher.start(blocks=blocks())
    assert launcher.phase == "error"


def test_no_hello_times_out_with_advice(profile):
    events = []
    launcher, _ = make(profile, events, bridge_factory=lambda **k: FakeBridge(events, hello=False, **k), timeout=0.05)
    with pytest.raises(LaunchError, match="install the mapping"):
        launcher.start(blocks=blocks())


def test_stop_stops_conductor_and_closes_bridge(profile):
    events = []
    launcher, _ = make(profile, events)
    cond = launcher.start(blocks=blocks())
    bridge = launcher.bridge
    launcher.stop()
    assert cond.stopped and bridge.closed and launcher.phase == "idle"


def test_port_free_detects_a_busy_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    assert port_free(s.getsockname()[1]) is False
    s.close()


def test_failed_start_closes_the_bridge_and_stops_our_mixxx(profile):
    events = []
    procs = []

    class Proc(FakeProc):
        terminated = False

        def terminate(self):
            self.terminated = True

    def popen(cmd, **k):
        procs.append(Proc())
        return procs[-1]
    launcher, _ = make(profile, events, bridge_factory=lambda **k: FakeBridge(events, hello=False, **k), timeout=0.05)
    launcher._popen = popen
    bridge_holder = []
    real = launcher._bridge_factory
    launcher._bridge_factory = lambda **k: bridge_holder.append(real(**k)) or bridge_holder[-1]
    with pytest.raises(LaunchError):
        launcher.start(blocks=blocks())
    assert bridge_holder[0].closed and launcher.bridge is None and procs[0].terminated
