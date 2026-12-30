"""Where the teacher keeps its data. Override with DJTEACHER_DATA=/some/dir (tests do)."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DJTEACHER_DATA") or PROJECT_ROOT / "data").expanduser()
SESSIONS_DIR = DATA_DIR / "sessions"
TRACKS_META = DATA_DIR / "tracks.json"
PROFILE = DATA_DIR / "profile.json"
SETTINGS = DATA_DIR / "settings.json"
PLAYLISTS_DIR = DATA_DIR / "playlists"
