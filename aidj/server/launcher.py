"""Start a set: bridge FIRST (virtual MIDI has no hot-plug), then Mixxx, then plan, then the
conductor. Shared by `aidj play` and the UI's Start set. Everything external is injectable.

Safety: the Mixxx settings path is mandatory (no ~/.mixxx default: the patched build upgrades
whatever profile it opens) and is always passed as --settings-path.
"""
from __future__ import annotations

import importlib
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from ..contracts import BlockSpec, SetPlan, TrackFeatures
from ..llm.client import emit_event
from ..planner import Planner
from .settings import UISettings

HOST, PORT = "127.0.0.1", 8766
HELLO_TIMEOUT_S = 60.0


class LaunchError(RuntimeError):
    pass


def port_free(port: int = PORT, host: str = HOST) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def default_conductor_factory() -> Callable[..., Any]:
    try:
        return importlib.import_module("aidj.conductor.session").Conductor
    except (ImportError, AttributeError) as exc:
        raise LaunchError("the conductor (aidj.conductor.session.Conductor) is not available yet "
                          f"({exc}); the UI, planning and the LLM layer work without it") from None


def default_bridge_factory(**kw: Any) -> Any:
    from ..bridge import MixxxBridge
    return MixxxBridge(**kw)


def mixxx_running() -> bool:
    from ..bridge.install import mixxx_running as running
    return running()


def validate_settings_path(path: str) -> Path:
    if not path:
        raise LaunchError("choose the Mixxx settings folder first (Settings); it has no default "
                          "because the patched Mixxx upgrades whichever profile it opens")
    p = Path(path).expanduser()
    if not (p / "mixxx.cfg").is_file():
        raise LaunchError(f"{p} is not a Mixxx settings folder (no mixxx.cfg); start Mixxx once with it first")
    return p.resolve()


def start_conductor(conductor: Any) -> None:
    """The conductor API given to this layer has no start(); accept start() or run()."""
    if hasattr(conductor, "start"):
        conductor.start()
    elif hasattr(conductor, "run"):
        threading.Thread(target=conductor.run, name="aidj-conductor", daemon=True).start()


class SetLauncher:
    def __init__(self, tracks: list[TrackFeatures], settings: UISettings, logger: Callable[[str, dict], None],
                 planner: Optional[Planner] = None, *, bridge: Any = None,
                 bridge_factory: Optional[Callable[..., Any]] = None,
                 popen: Callable[..., Any] = subprocess.Popen,
                 conductor_factory: Optional[Callable[..., Any]] = None,
                 mixxx_running_fn: Callable[[], bool] = mixxx_running,
                 hello_timeout_s: float = HELLO_TIMEOUT_S, sleep: Callable[[float], None] = time.sleep) -> None:
        self.tracks, self.settings, self.logger = tracks, settings, logger
        self.planner = planner or Planner()
        self.bridge = bridge
        self._bridge_factory = bridge_factory or default_bridge_factory
        self._popen = popen
        self._conductor_factory = conductor_factory
        self._mixxx_running = mixxx_running_fn
        self._hello_timeout = hello_timeout_s
        self._sleep = sleep
        self.proc: Any = None
        self._we_started_mixxx = False
        self.conductor: Any = None
        self.phase = "idle"             # idle | bridge | mixxx | hello | planning | running | error
        self.message = ""
        self.order: list[str] = []      # what happened, in order (tests assert bridge before mixxx)

    def _set(self, phase: str, message: str = "") -> None:
        self.phase, self.message = phase, message
        emit_event(self.logger, "launch", "ui", {"phase": phase, "message": message})

    def status(self) -> dict[str, Any]:
        return {"phase": self.phase, "message": self.message,
                "mixxx_pid": getattr(self.proc, "pid", None)}

    # ------------------------------------------------------------------ steps

    def ensure_bridge(self) -> Any:
        if self.bridge is None:
            self._set("bridge", "opening the AIDJ MIDI port")
            self.bridge = self._bridge_factory(logger=self.logger)
            self.order.append("bridge")
        return self.bridge

    def launch_mixxx(self, profile: Path) -> None:
        if self._mixxx_running():
            self.order.append("mixxx_already_running")
            self._set("mixxx", "Mixxx already running; waiting for it to connect")
            return
        self._set("mixxx", "starting Mixxx")
        try:
            self.proc = self._popen([self.settings.binary(), "--settings-path", f"{profile}/"],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            raise LaunchError(f"could not start Mixxx ({self.settings.binary()}): {exc}") from None
        self.order.append("mixxx")

    def wait_for_hello(self) -> None:
        self._set("hello", "waiting for Mixxx to say hello (is the AIDJ mapping installed and enabled?)")
        deadline = time.monotonic() + self._hello_timeout
        while not self.bridge.connected():
            if self.proc is not None and self.proc.poll() is not None:
                raise LaunchError(f"Mixxx exited early (code {self.proc.poll()})")
            if time.monotonic() > deadline:
                raise LaunchError("Mixxx did not connect within "
                                  f"{self._hello_timeout:.0f} s: install the mapping (Settings) with Mixxx closed, "
                                  "and dismiss any sound-device dialog")
            self._sleep(0.25)
        if not self.bridge.capabilities().get("load_track"):
            raise LaunchError("this Mixxx cannot load a track by path (no engine.loadTrack): "
                              "use the patched 2.6.1 build (aidj/mixxx/mixxx-2.6.1-aidj.sh)")
        self.order.append("hello")

    def build_plan(self, blocks: list[BlockSpec]) -> SetPlan:
        self._set("planning", "planning the set")
        plan = self.planner.plan_set(self.tracks, blocks, allow_repeats=self.settings.allow_repeats)
        if not plan.slots:
            raise LaunchError("the plan has no tracks: " + "; ".join(plan.notes))
        return plan

    # ------------------------------------------------------------------ whole sequence

    def start(self, plan: Optional[SetPlan] = None, blocks: Optional[list[BlockSpec]] = None) -> Any:
        """Blocking (up to the hello timeout); call it from a worker thread in the UI."""
        try:
            if plan is None and not blocks:
                raise LaunchError("no plan or skeleton to play")
            profile = validate_settings_path(self.settings.settings_path)
            factory = self._conductor_factory or default_conductor_factory()
            self.ensure_bridge()
            self.launch_mixxx(profile)
            self.wait_for_hello()
            plan = plan or self.build_plan(blocks or [])
            self.conductor = factory(self.bridge, self.planner, self.tracks, plan, self.logger)
            start_conductor(self.conductor)
            self.order.append("conductor")
            self._set("running", f"{len(plan.slots)} tracks planned")
            return self.conductor
        except LaunchError as exc:
            self._abort(str(exc))
            raise
        except Exception as exc:    # noqa: BLE001
            self._abort(f"{type(exc).__name__}: {exc}")
            raise LaunchError(str(exc)) from exc

    def _abort(self, message: str) -> None:
        """A failed start leaves nothing behind: no open AIDJ port (a retry would open a second one) and
        no half-started Mixxx that this launcher spawned (it could never connect to a new port)."""
        if self.bridge is not None:
            try:
                self.bridge.close()
            except Exception:       # noqa: BLE001
                pass
            self.bridge = None
        if self._we_started_mixxx and self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except Exception:       # noqa: BLE001
                pass
        self._set("error", message)

    def stop(self) -> None:
        if self.conductor is not None:
            try:
                self.conductor.stop()
            except Exception:       # noqa: BLE001
                pass
        if self.bridge is not None:
            try:
                self.bridge.close()
            except Exception:       # noqa: BLE001
                pass
            self.bridge = None
        self.phase, self.message = "idle", ""
