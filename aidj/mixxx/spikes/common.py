"""Shared harness for the live M0 risk tests (run with /home/nikant/Desktop/dj/.venv/bin/python).

Creates the AIDJ virtual MIDI ports FIRST, then launches the patched Mixxx 2.6.1 on a
throw-away profile (never ~/.mixxx), waits for the hello and mutes [Master] gain.

Debug probe: DEBUG_JS is appended to the profile copy of AIDJ-Bridge.js so the spikes
can read/write ANY control over SysEx (this also exercises Python -> script SysEx):
    F0 7D 'G' group|key F7        -> ack dbg_get  group|key|value
    F0 7D 'T' group|key|value F7  -> ack dbg_set  group|key|value
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from aidj.bridge import install, protocol          # noqa: E402
from aidj.bridge.bridge import MixxxBridge        # noqa: E402

LAUNCHER = ROOT / "aidj/mixxx/mixxx-2.6.1-aidj.sh"
SCRATCH = Path("/tmp/claude-1000/s/223777665337/scratchpad")
PROFILE = SCRATCH / "profile-aidj"
SONGS = ROOT / "songs"

DEBUG_JS = r"""
(function() {
    var orig = AIDJ.incomingData;
    AIDJ.incomingData = function(data) {
        var d = data.length === undefined ? new Uint8Array(data) : data;
        if (d[0] === 0xF0 && d[1] === 0x7D && (d[2] === 0x47 || d[2] === 0x54)) {
            var s = "";
            for (var i = 3; i < d.length && d[i] !== 0xF7; i++) { s += String.fromCharCode(d[i]); }
            var p = s.split("|");
            if (d[2] === 0x54) { engine.setValue(p[0], p[1], Number(p[2])); }
            AIDJ.ack(d[2] === 0x47 ? "dbg_get" : "dbg_set",
                     p[0] + "|" + p[1] + "|" + AIDJ.num(engine.getValue(p[0], p[1])));
            return;
        }
        orig(data);
    };
})();
"""


def library_tracks() -> list[dict]:
    """[{path, duration}] for every mp3/wav under songs/ (ffprobe durations, cached)."""
    cache = SCRATCH / "durations.json"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    out = []
    for p in sorted(SONGS.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".mp3", ".wav"):
            continue
        if "__MACOSX" in p.parts or p.name.startswith("._"):
            continue
        key = str(p)
        if key not in known:
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", key], capture_output=True, text=True)
            known[key] = float(r.stdout.strip())
        out.append({"path": key, "duration": known[key]})
    cache.write_text(json.dumps(known))
    return out


class Rec(MixxxBridge):
    """MixxxBridge that records every raw incoming message with a monotonic timestamp."""

    def __init__(self, *a, **kw):
        self.raw: list[tuple[float, list[int]]] = []
        self.acks: list[tuple[float, str, str]] = []
        self.snaps: list[tuple[float, dict]] = []     # (t, state copy) per published sample
        self._last_state_t = None
        super().__init__(*a, **kw)
        self.add_listener(self._on_any)

    def _on_any(self, kind, data):
        if kind == "ack":
            self.acks.append((time.monotonic(), data["command"], data["detail"]))

    def feed(self, msg, t=None):
        now = time.monotonic()
        self.raw.append((now, list(msg)))
        super().feed(msg, t)

    # ---- debug probe over SysEx
    def sysex(self, text: str):
        self._out.send_message(protocol.encode_sysex(text))

    def dbg_get(self, group: str, key: str, timeout=1.0):
        n = len(self.acks)
        self.sysex(f"G{group}|{key}")
        return self._await_ack("dbg_get", f"{group}|{key}|", n, timeout)

    def dbg_set(self, group: str, key: str, value: float, timeout=1.0):
        n = len(self.acks)
        self.sysex(f"T{group}|{key}|{value}")
        return self._await_ack("dbg_set", f"{group}|{key}|", n, timeout)

    def _await_ack(self, cmd, prefix, n, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for t, c, d in self.acks[n:]:
                if c == cmd and d.startswith(prefix):
                    v = d[len(prefix):]
                    return float(v) if v != "" else None
            time.sleep(0.005)
        raise TimeoutError(f"no {cmd} ack for {prefix}")


class Session:
    def __init__(self, profile: Path = PROFILE, debug=True, fresh=False):
        self.profile = Path(profile)
        self.proc = None
        if fresh and self.profile.exists():
            shutil.rmtree(self.profile)
        if not self.profile.exists():
            install.make_silent_profile("~/.mixxx", self.profile)
        install.install_mapping(self.profile)       # refreshes the JS/XML, sets cfg flags
        if debug:
            js = self.profile / "controllers" / install.MAPPING_JS
            js.write_text(js.read_text() + DEBUG_JS)
        self.bridge = Rec()                           # ports first
        self.log = open(SCRATCH / "mixxx-live.stdout", "ab")

    def start(self, hello_timeout=60.0, env_extra=None):
        # xcb (XWayland) so that wmctrl can close the window cleanly; Wayland has no such API
        env = dict(os.environ, QT_QPA_PLATFORM="xcb", **(env_extra or {}))
        self.proc = subprocess.Popen(
            [str(LAUNCHER), "--settings-path", str(self.profile)],
            stdout=self.log, stderr=subprocess.STDOUT, env=env)
        self.t_launch = time.monotonic()
        end = time.monotonic() + hello_timeout
        while time.monotonic() < end:
            if self.bridge.connections:
                break
            if self.proc.poll() is not None:
                raise RuntimeError(f"Mixxx exited early rc={self.proc.returncode}")
            time.sleep(0.05)
        else:
            raise TimeoutError("no hello from Mixxx")
        self.t_hello = time.monotonic()
        self.bridge.set("[Master]", "gain", 0)        # mute right away
        return self

    def quit(self):
        """Close the window (clean shutdown) via xdotool; SIGTERM only as a last resort."""
        if self.proc is None or self.proc.poll() is not None:
            return "already-exited"
        how = "sigterm"
        try:
            r = subprocess.run(["wmctrl", "-lp"], capture_output=True, text=True, timeout=5)
            for line in r.stdout.splitlines():
                f = line.split(None, 4)
                if len(f) >= 3 and f[2] == str(self.proc.pid):
                    subprocess.run(["wmctrl", "-ic", f[0]], timeout=5)   # _NET_CLOSE_WINDOW
            for _ in range(150):
                if self.proc.poll() is not None:
                    how = "wmctrl-close"
                    break
                time.sleep(0.1)
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        return how

    def close(self):
        how = self.quit()
        try:
            self.bridge.close()
        except Exception:
            pass
        return how


def wait_for(cond, timeout=5.0, step=0.005):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = cond()
        if v:
            return v
        time.sleep(step)
    return None
