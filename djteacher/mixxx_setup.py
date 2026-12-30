"""Install the telemetry mapping and check the setup. Plain functions for a CLI to call."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from . import protocol
from .hands import PORT_SUBSTRING, find_port

if TYPE_CHECKING:
    from .bridge import TelemetryBridge

MAPPING_DIR = Path(__file__).resolve().parent / "mixxx"
MAPPING_XML = "DJ-Teacher-Telemetry.midi.xml"
MAPPING_JS = "DJ-Teacher-Telemetry.js"
DEFAULT_PROFILE = "~/.mixxx"
INPULSE_KEY = "DJControl_Inpulse_200_Mk3"

Check = tuple[str, bool, str]


def mixxx_running() -> bool:
    return subprocess.run(["pgrep", "-x", "mixxx"], capture_output=True).returncode == 0


# ------------------------------------------------------------------ mixxx.cfg

def set_cfg_value(text: str, section: str, key: str, value: str) -> str:
    """Set "key value" under [section], leaving every other line untouched."""
    lines = text.splitlines(keepends=True)
    entry = f"{key} {value}\n"
    header = f"[{section}]"
    start = next((i for i, l in enumerate(lines) if l.strip() == header), None)
    if start is None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        if lines and lines[-1].strip():
            lines.append("\n")
        return "".join(lines + [header + "\n", entry])
    last = start
    for i in range(start + 1, len(lines)):
        stripped = lines[i].strip()
        if re.fullmatch(r"\[.*\]", stripped):
            break
        if stripped.split(" ", 1)[0] == key:
            lines[i] = entry
            return "".join(lines)
        if stripped:
            last = i
    if not lines[last].endswith("\n"):
        lines[last] += "\n"
    lines.insert(last + 1, entry)
    return "".join(lines)


def read_cfg(path: Path) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="surrogateescape").splitlines():
        stripped = line.strip()
        if re.fullmatch(r"\[.*\]", stripped):
            current = sections.setdefault(stripped[1:-1], {})
        elif stripped:
            key, _, value = stripped.partition(" ")
            current[key] = value
    return sections


def install_telemetry_mapping(profile_dir: str | Path = DEFAULT_PROFILE) -> Path:
    """Copy the mapping into the profile and enable it. Returns the cfg backup path."""
    if mixxx_running():
        raise RuntimeError("Mixxx is running; quit it first (it rewrites mixxx.cfg on exit)")
    profile = Path(profile_dir).expanduser().resolve()
    cfg = profile / "mixxx.cfg"
    if not cfg.is_file():
        raise FileNotFoundError(f"{cfg} not found; start Mixxx once to create it")
    backup = cfg.with_name(f"mixxx.cfg.bak-{datetime.now():%Y-%m-%d-%H%M%S-%f}")
    shutil.copy2(cfg, backup)

    controllers = profile / "controllers"
    controllers.mkdir(exist_ok=True)
    for name in (MAPPING_XML, MAPPING_JS):
        shutil.copy2(MAPPING_DIR / name, controllers / name)

    text = cfg.read_bytes().decode("utf-8", errors="surrogateescape")
    key = protocol.MAPPING_CONTROLLER_KEY
    text = set_cfg_value(text, "ControllerPreset", key, str(controllers / MAPPING_XML))
    text = set_cfg_value(text, "Controller", key, "1")
    tmp = cfg.with_name("mixxx.cfg.tmp")
    tmp.write_bytes(text.encode("utf-8", errors="surrogateescape"))
    os.replace(tmp, cfg)
    return backup


# ------------------------------------------------------------------ doctor

def _mixxx_version() -> Optional[str]:
    # `mixxx --version` needs a Qt platform; offscreen keeps it windowless.
    try:
        result = subprocess.run(
            ["mixxx", "--version"], capture_output=True, text=True, timeout=20,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"(\d+\.\d+\.\d+)", result.stdout + result.stderr)
    return match.group(1) if match else None


def _input_ports() -> Optional[list[str]]:
    try:
        import rtmidi

        midi_in = rtmidi.MidiIn(name="DJTeacherDoctor")
        ports = midi_in.get_ports()
        midi_in.delete()
        return ports
    except Exception:  # no ALSA sequencer available
        return None


def doctor(profile_dir: str | Path = DEFAULT_PROFILE,
           bridge: Optional["TelemetryBridge"] = None) -> list[Check]:
    """(check, ok, detail) rows; ok=False is a warning or a problem."""
    profile = Path(profile_dir).expanduser().resolve()
    checks: list[Check] = []

    version = _mixxx_version()
    if version is None:
        checks.append(("mixxx_version", False, "could not run `mixxx --version`"))
    else:
        ok = tuple(map(int, version.split("."))) >= (2, 5, 7)
        note = "" if ok else ": beat_distance can be stale after a seek before 2.5.7"
        checks.append(("mixxx_version", ok, version + note))

    running = mixxx_running()
    checks.append(("mixxx_running", running, "running" if running else "not running"))

    ports = _input_ports()
    index = None if ports is None else find_port(ports)
    checks.append(("controller_port", index is not None,
                   ports[index] if ports is not None and index is not None
                   else f"no port containing {PORT_SUBSTRING!r}"))

    cfg_path = profile / "mixxx.cfg"
    cfg = read_cfg(cfg_path) if cfg_path.is_file() else {}
    presets, enabled = cfg.get("ControllerPreset", {}), cfg.get("Controller", {})

    key = protocol.MAPPING_CONTROLLER_KEY
    mapping = presets.get(key)
    files = [profile / "controllers" / n for n in (MAPPING_XML, MAPPING_JS)]
    installed = mapping is not None and Path(mapping).is_file() and all(f.is_file() for f in files)
    stale = installed and any(f.read_bytes() != (MAPPING_DIR / f.name).read_bytes() for f in files)
    checks.append(("telemetry_mapping", installed and not stale and enabled.get(key) == "1",
                   f"preset={mapping}, enabled={enabled.get(key)}"
                   + (", installed copy differs from the project's: reinstall" if stale else "")))

    bound = next((v for k, v in presets.items() if k.startswith(INPULSE_KEY)), None)
    if bound is None:
        checks.append(("inpulse_mapping", False, "no mapping bound to the Inpulse 200 MK3"))
    else:
        wrong = "Inpulse_300" in bound
        checks.append(("inpulse_mapping", not wrong,
                       bound + (": Inpulse 300 mapping, install the MK3 one" if wrong else "")))

    hidden = protocol.PORT_NAME.startswith("MIDI Through Port")
    checks.append(("virtual_port_name", not hidden,
                   f"{protocol.PORT_NAME!r} (Mixxx hides 'MIDI Through Port*')"))

    percent = int(cfg.get("Controls", {}).get("RateRangePercent", "0") or 0)
    checks.append(("rate_range", percent >= 10,
                   f"+/-{percent}%" + ("" if percent >= 10 else
                                       ": a 10% tempo move is impossible, set it to 10 or more")))

    directory = cfg.get("Recording", {}).get("Directory", "")
    checks.append(("recording_dir", bool(directory) and Path(directory).is_dir(),
                   directory or "not set"))

    if bridge is not None:
        age = bridge.last_hello_age()
        checks.append(("telemetry_live", age is not None and age < 5.0,
                       "no hello received" if age is None else f"last hello {age:.1f} s ago"))
    return checks
