"""`aidj doctor` and the Settings screen: what is ready, what is not."""
from __future__ import annotations

import filecmp
import re
from pathlib import Path
from typing import Any, Optional

from ..bridge import install, protocol
from ..contracts import data_root
from ..planner import load_features
from .launcher import PORT, port_free
from .settings import LAUNCHER, PATCHED_BIN, UISettings, patched_mixxx_present


def _check(name: str, ok: Optional[bool], detail: str) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def cfg_value(text: str, section: str, key: str) -> Optional[str]:
    header = f"[{section}]"
    inside = False
    for line in text.splitlines():
        s = line.strip()
        if re.fullmatch(r"\[.*\]", s):
            inside = s == header
        elif inside and s.split(" ", 1)[0] == key:
            return s.split(" ", 1)[1] if " " in s else ""
    return None


def mapping_installed(settings_path: str) -> dict[str, Any]:
    if not settings_path:
        return _check("mapping installed", None, "no Mixxx settings path chosen (Settings)")
    profile = Path(settings_path).expanduser()
    cfg = profile / "mixxx.cfg"
    if not cfg.is_file():
        return _check("mapping installed", False, f"{cfg} not found")
    text = cfg.read_text(encoding="utf-8", errors="replace")
    preset = cfg_value(text, "ControllerPreset", protocol.CONTROLLER_KEY)
    enabled = cfg_value(text, "Controller", protocol.CONTROLLER_KEY)
    stale = [n for n in (install.MAPPING_XML, install.MAPPING_JS)
             if not (profile / "controllers" / n).is_file()
             or not filecmp.cmp(profile / "controllers" / n, install.MAPPING_DIR / n, shallow=False)]
    if not preset or enabled != "1":
        return _check("mapping installed", False, f"{protocol.CONTROLLER_KEY} controller not enabled in mixxx.cfg "
                      "(run: aidj install --settings PATH, with Mixxx closed)")
    if stale:
        return _check("mapping installed", False, f"out of date or missing: {', '.join(stale)} (re-run aidj install)")
    return _check("mapping installed", True, f"enabled in {cfg}, files match this checkout")


def port_check() -> dict[str, Any]:
    try:
        import rtmidi
    except ImportError:
        return _check("virtual MIDI port", False, "python-rtmidi is not installed")
    visible = False
    try:
        m = rtmidi.MidiIn()
        visible = any(protocol.PORT_NAME in p for p in m.get_ports())
        m.delete()
    except Exception:       # noqa: BLE001
        pass
    return _check("virtual MIDI port", True, f"name \"{protocol.PORT_NAME}\" (created by the bridge before Mixxx "
                  f"starts); currently visible: {'yes' if visible else 'no'}")


def claude_check() -> dict[str, Any]:
    from djteacher.coach import claude_code
    st = claude_code.status()
    if st["available"]:
        return _check("claude binary", True, f"{st['binary']} ({st['version']}); uses your Claude Code login, no API key")
    return _check("claude binary", False, st.get("error") or "not found")


def run_checks(settings: UISettings, serving: bool = False) -> list[dict[str, Any]]:
    out = [claude_check()]
    tracks = load_features()
    if tracks:
        ok = sum(t.grid_reliable for t in tracks)
        out.append(_check("feature store", True, f"{len(tracks)} tracks in {data_root() / 'features'} "
                          f"({ok} with a reliable grid)"))
    else:
        out.append(_check("feature store", False, f"no features in {data_root() / 'features'}; run "
                          ".venv-analysis/bin/python -m aidj.analysis run"))
    out.append(mapping_installed(settings.settings_path))
    if patched_mixxx_present():
        out.append(_check("patched Mixxx", True, f"{LAUNCHER} -> {PATCHED_BIN}"))
    else:
        out.append(_check("patched Mixxx", False, f"{PATCHED_BIN} missing or {LAUNCHER} not executable "
                          "(build with aidj/mixxx/build_mixxx_2.6.1.sh); stock Mixxx cannot load tracks by path"))
    out.append(port_check())
    if serving:
        out.append(_check(f"port {PORT}", True, "serving this page"))
    else:
        free = port_free()
        out.append(_check(f"port {PORT}", free, "free" if free else "in use (another aidj UI?)"))
    out.append(_check("Mixxx running", None, "yes" if install.mixxx_running() else "no"))
    return out
