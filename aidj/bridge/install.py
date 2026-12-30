"""Install the AIDJ mapping into a Mixxx settings dir, and build a silent test profile."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from . import protocol

MAPPING_DIR = Path(__file__).resolve().parent.parent / "mixxx"
MAPPING_XML = "AIDJ-Bridge.midi.xml"
MAPPING_JS = "AIDJ-Bridge.js"
DEFAULT_SETTINGS = "~/.mixxx"


def mixxx_running() -> bool:
    return subprocess.run(["pgrep", "-x", "mixxx"], capture_output=True).returncode == 0


def _require_mixxx_stopped() -> None:
    if mixxx_running():
        raise RuntimeError("Mixxx is running; quit it first")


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


def _suppress_menubar_hint(text: str) -> str:
    """Mixxx 2.6 opens a modal "menubar hidden" hint when show_menubar_hint is 1; the
    dialog blocks controller initialisation (verified live), so the aidj profiles clear it."""
    return set_cfg_value(text, "Config", "show_menubar_hint", "0")


def install_mapping(settings_dir: str | Path = DEFAULT_SETTINGS) -> Path:
    """Copy the mapping into <settings_dir>/controllers and enable it in mixxx.cfg.
    Refuses while Mixxx runs (it rewrites mixxx.cfg on exit). Returns the cfg backup."""
    _require_mixxx_stopped()
    profile = Path(settings_dir).expanduser().resolve()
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
    key = protocol.CONTROLLER_KEY
    text = set_cfg_value(text, "ControllerPreset", key, str(controllers / MAPPING_XML))
    text = set_cfg_value(text, "Controller", key, "1")
    text = _suppress_menubar_hint(text)
    tmp = cfg.with_name("mixxx.cfg.tmp")
    tmp.write_bytes(text.encode("utf-8", errors="surrogateescape"))
    os.replace(tmp, cfg)
    return backup


def make_silent_profile(src: str | Path, dst: str | Path,
                        device: str = "laptop_speakers") -> Path:
    """Copy a settings dir (without logs) to dst and leave `device` as the only sound
    device, used as Main output. Set [Master],gain to 0 after connecting for silence.
    dst must be new or empty; src is only read."""
    _require_mixxx_stopped()      # copying a live sqlite database can corrupt the copy
    src = Path(src).expanduser().resolve()
    dst = Path(dst).expanduser().resolve()
    if not (src / "mixxx.cfg").is_file():
        raise FileNotFoundError(f"{src} is not a Mixxx settings dir")
    if dst == src or src in dst.parents or dst == Path(DEFAULT_SETTINGS).expanduser().resolve():
        raise ValueError(f"refusing to write the silent profile to {dst}")
    if dst.exists() and any(dst.iterdir()):
        raise FileExistsError(f"{dst} is not empty")

    tree = ET.parse(src / "soundconfig.xml")
    root = tree.getroot()
    keep = next((d for d in root.findall("SoundDevice") if d.get("name") == device), None)
    if keep is None:
        raise ValueError(f"sound device {device!r} is not in {src / 'soundconfig.xml'}")
    for child in list(root):
        root.remove(child)
    for child in list(keep):
        keep.remove(child)
    ET.SubElement(keep, "output", channel="0", channel_count="2", index="0", type="Master")
    root.append(keep)

    shutil.copytree(src, dst, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("mixxx.log*", "mixxx.cfg.bak-*"))
    with open(dst / "soundconfig.xml", "wb") as f:
        f.write(b"<!DOCTYPE SoundManagerConfig>\n")
        tree.write(f, encoding="utf-8")

    # controller presets stored under the old profile must point into the copy
    cfg = dst / "mixxx.cfg"
    data = cfg.read_bytes().replace(f"{src}/".encode(), f"{dst}/".encode())
    text = _suppress_menubar_hint(data.decode("utf-8", errors="surrogateescape"))
    cfg.write_bytes(text.encode("utf-8", errors="surrogateescape"))
    return dst
