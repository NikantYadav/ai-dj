"""UI settings persisted in <data_root>/ui_settings.json. The Mixxx settings path has NO default:
the patched launcher upgrades whatever profile it opens, so the user must choose one."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from ..contracts import REPO, data_root
from ..llm.client import DEFAULT_MODEL, LLMConfig, MAX_TIMEOUT_S

LAUNCHER = REPO / "aidj" / "mixxx" / "mixxx-2.6.1-aidj.sh"
PATCHED_BIN = Path.home() / ".local" / "opt" / "mixxx-2.6.1-aidj" / "bin" / "mixxx"
EFFORTS = ["", "low", "medium", "high", "xhigh", "max"]


def patched_mixxx_present() -> bool:
    return LAUNCHER.is_file() and os.access(LAUNCHER, os.X_OK) and PATCHED_BIN.is_file()


def default_mixxx_binary() -> str:
    if LAUNCHER.is_file() and os.access(LAUNCHER, os.X_OK):
        return str(LAUNCHER)
    return shutil.which("mixxx") or "mixxx"


@dataclass
class UISettings:
    model: str = DEFAULT_MODEL
    effort: str = ""
    timeout_s: float = 30.0
    mixxx_binary: str = ""            # "" = default_mixxx_binary()
    settings_path: str = ""           # Mixxx --settings-path; required, never defaulted
    allow_repeats: bool = False

    def binary(self) -> str:
        return self.mixxx_binary or default_mixxx_binary()

    def llm_config(self) -> LLMConfig:
        return LLMConfig(model=self.model, effort=self.effort, timeout_s=self.timeout_s)

    def public(self) -> dict[str, Any]:
        return {**asdict(self), "mixxx_binary_effective": self.binary()}

    def update(self, patch: dict[str, Any]) -> None:
        """Validate then apply; raises ValueError."""
        known = {f.name for f in fields(self)}
        unknown = set(patch) - known - {"mixxx_binary_effective"}
        if unknown:
            raise ValueError(f"unknown settings {sorted(unknown)}")
        new = {**asdict(self), **{k: v for k, v in patch.items() if k in known}}
        if not isinstance(new["model"], str) or not new["model"].strip() or len(new["model"]) > 80:
            raise ValueError("model must be a model name such as sonnet, haiku or opus")
        if new["effort"] not in EFFORTS:
            raise ValueError(f"effort must be one of {EFFORTS}")
        try:
            new["timeout_s"] = float(new["timeout_s"])
        except (TypeError, ValueError):
            raise ValueError("timeout must be a number of seconds") from None
        if not 1 <= new["timeout_s"] <= MAX_TIMEOUT_S:
            raise ValueError(f"timeout must be 1..{MAX_TIMEOUT_S:.0f} seconds")
        for key in ("mixxx_binary", "settings_path"):
            if not isinstance(new[key], str):
                raise ValueError(f"{key} must be text")
            new[key] = new[key].strip()
        new["allow_repeats"] = bool(new["allow_repeats"])
        for k, v in new.items():
            setattr(self, k, v)


def settings_file() -> Path:
    return data_root() / "ui_settings.json"


def load_settings() -> UISettings:
    s = UISettings()
    try:
        data = json.loads(settings_file().read_text())
        s.update({k: v for k, v in data.items() if k in {f.name for f in fields(s)}})
    except (OSError, ValueError):
        pass
    return s


def save_settings(s: UISettings) -> None:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(s), indent=2))
    os.replace(tmp, path)
