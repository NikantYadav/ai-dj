"""Headless Claude Code CLI as the coach's model: `claude -p` with a JSON schema.

Uses the learner's own Claude Code login (the VS Code extension's binary), never an API
key. Every call is isolated: no tools, no MCP servers, no settings files, no session.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any, Optional

MODELS = [
    {"id": "haiku", "label": "Haiku (fast)"},
    {"id": "sonnet", "label": "Sonnet"},
    {"id": "opus", "label": "Opus"},
    {"id": "claude-haiku-5-5", "label": "Haiku 5.5"},
    {"id": "claude-sonnet-5-6", "label": "Sonnet 5.6"},
    {"id": "claude-opus-5-6", "label": "Opus 5.6"},
    {"id": "claude-fable-5-2", "label": "Fable 5.2"},
]
EFFORTS = ["", "low", "medium", "high", "xhigh", "max"]   # "" = CLI default

_ENV_KEEP = ("HOME", "PATH", "USER", "LANG")   # no API keys, no parent-session variables
_EXTENSION_GLOBS = (
    "~/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude",
    "~/.vscode-server/extensions/anthropic.claude-code-*/resources/native-binary/claude",
)
_FALLBACK = "/usr/local/bin/claude"
_STATUS_TTL_S = 60.0
_status_cache: Optional[tuple[float, str, dict[str, Any]]] = None

NOT_FOUND = ("Claude Code was not found. Install the Claude Code extension in VS Code "
             "(or set DJTEACHER_CLAUDE to the claude binary).")
SIGN_IN = "Open Claude Code in VS Code and sign in."


class ClaudeCodeError(RuntimeError):
    pass


def _usable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def _version_key(path: str) -> tuple[int, ...]:
    m = re.search(r"anthropic\.claude-code-(\d+(?:\.\d+)*)", path)
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def find_binary() -> Optional[str]:
    """$DJTEACHER_CLAUDE, else the newest VS Code extension binary, else one on PATH."""
    override = os.environ.get("DJTEACHER_CLAUDE")
    if override:
        return override if _usable(override) else None
    found = [p for g in _EXTENSION_GLOBS for p in glob.glob(os.path.expanduser(g)) if _usable(p)]
    if found:
        return max(found, key=_version_key)
    on_path = shutil.which("claude")
    if on_path:
        return on_path
    return _FALLBACK if _usable(_FALLBACK) else None


def clean_env() -> dict[str, str]:
    return {k: os.environ[k] for k in _ENV_KEEP if k in os.environ}


def clear_status_cache() -> None:
    global _status_cache
    _status_cache = None


def status() -> dict[str, Any]:
    """{available, binary, version, error?}. "available" means the binary runs; a missing
    login only shows up on the first real call."""
    global _status_cache
    binary = find_binary()
    if binary is None:
        return {"available": False, "binary": None, "version": None, "error": NOT_FOUND}
    now = time.monotonic()
    if _status_cache and _status_cache[1] == binary and now - _status_cache[0] < _STATUS_TTL_S:
        return dict(_status_cache[2])
    out: dict[str, Any] = {"available": False, "binary": binary, "version": None}
    try:
        p = subprocess.run([binary, "--version"], capture_output=True, text=True,
                           timeout=15, env=clean_env())
        if p.returncode == 0 and p.stdout.strip():
            out.update(available=True, version=p.stdout.split()[0])
        else:
            out["error"] = (p.stderr or p.stdout).strip()[:300] or f"exit code {p.returncode}"
    except (OSError, subprocess.SubprocessError) as exc:
        out["error"] = str(exc)
    _status_cache = (now, binary, out)
    return dict(out)


def run_full(prompt: str, system: str, schema: dict[str, Any], model: str,
             effort: Optional[str] = None, timeout: float = 60) -> dict[str, Any]:
    """One headless call. Returns the CLI's whole JSON result (structured_output checked)."""
    binary = find_binary()
    if binary is None:
        raise ClaudeCodeError(NOT_FOUND)
    if effort and effort not in EFFORTS:
        raise ClaudeCodeError(f"unknown effort {effort!r}; use one of {EFFORTS[1:]}")
    cmd = [binary, "-p", "--output-format", "json", "--model", model, "--tools", "",
           "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
           "--setting-sources", "", "--json-schema", json.dumps(schema),
           "--system-prompt", system]
    if effort:
        cmd += ["--effort", effort]
    try:
        with tempfile.TemporaryDirectory(prefix="djteacher-claude-") as cwd:
            p = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                               timeout=timeout, env=clean_env(), cwd=cwd)
    except subprocess.TimeoutExpired:
        raise ClaudeCodeError(f"Claude Code did not answer within {timeout:.0f} s") from None
    except OSError as exc:
        raise ClaudeCodeError(f"could not start Claude Code ({binary}): {exc}") from None
    try:
        reply = json.loads(p.stdout)
        assert isinstance(reply, dict)
    except (ValueError, AssertionError):
        detail = (p.stderr or p.stdout or "").strip()[:300]
        raise ClaudeCodeError(f"Claude Code returned no JSON (exit code {p.returncode}): {detail}") from None
    if reply.get("is_error") or reply.get("subtype") != "success":
        detail = str(reply.get("result") or reply.get("subtype") or "unknown error")[:300]
        hint = f" {SIGN_IN}" if re.search(r"logged|log\s?in|sign\s?in|auth|credential|api key|401|403",
                                          detail, re.I) else ""
        raise ClaudeCodeError(f"Claude Code error: {detail}.{hint}")
    if not isinstance(reply.get("structured_output"), dict):
        raise ClaudeCodeError("Claude Code returned no structured output")
    return reply


def run(prompt: str, system: str, schema: dict[str, Any], model: str,
        effort: Optional[str] = None, timeout: float = 60) -> dict[str, Any]:
    return run_full(prompt, system, schema, model, effort, timeout)["structured_output"]
