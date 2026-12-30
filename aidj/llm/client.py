"""Claude access for the AI DJ: `claude -p` through the user's Claude Code login, nothing else.

HARD RULES (see reports/AI DJ with Mixxx plan.md, "narrow, grounded role"):
  * no local model of any kind, no API key (the runner strips the environment);
  * every call has a deadline <= MAX_TIMEOUT_S and runs in a worker thread that is abandoned
    on timeout, so a stuck call can never hold up a caller or the music;
  * every answer is schema-checked by the CLI, then validated and grounded in code;
  * on timeout, error or failed grounding the caller falls back deterministically, and exactly
    one `llm_call` record with ok=false is logged.
Nothing in here is ever called from the conductor's timing loop.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Optional

from ..contracts import data_root

log = logging.getLogger("aidj.llm")

MAX_TIMEOUT_S = 45.0
DEFAULT_MODEL = "sonnet"
Logger = Callable[[str, dict], None]
Runner = Callable[..., dict]


def emit_event(logger: Any, kind: str, src: str, fields: dict) -> None:
    """Write one event to either log flavour: the conductor's EventLog (`emit(kind, src=..., **f)`)
    or a plain `logger(kind, data)` callable. A logger can never raise into a caller."""
    if logger is None:
        return
    try:
        if hasattr(logger, "emit"):
            logger.emit(kind, src=src, **fields)
        else:
            logger(kind, {"src": src, **fields})
    except Exception:       # noqa: BLE001
        log.exception("event logger failed")


class LLMError(RuntimeError):
    """Transport, timeout or schema failure of one call."""


class GroundingError(LLMError):
    """The model answered, but not with something the library can back up."""


@dataclass
class LLMConfig:
    model: str = DEFAULT_MODEL
    effort: str = ""            # "" = CLI default; low | medium | high | xhigh | max
    timeout_s: float = 30.0     # clamped to MAX_TIMEOUT_S
    enabled: bool = True

    def clamped_timeout(self, timeout: Optional[float] = None) -> float:
        t = self.timeout_s if timeout is None else timeout
        return max(1.0, min(float(t), MAX_TIMEOUT_S))

    def public(self) -> dict[str, Any]:
        return asdict(self)


def default_runner(prompt: str, system: str, schema: dict, model: str,
                   effort: Optional[str] = None, timeout: float = 30) -> dict:
    """The teacher's headless runner (no tools, no MCP, no settings, no session, no API key)."""
    from djteacher.coach import claude_code
    return claude_code.run(prompt, system, schema, model, effort or None, timeout)


class LLMClient:
    """One place that makes (and logs) every Claude call. `runner` is injectable for tests."""

    def __init__(self, config: Optional[LLMConfig] = None, runner: Optional[Runner] = None,
                 logger: Optional[Logger] = None) -> None:
        self.config = config or LLMConfig()
        self.runner = runner or default_runner
        self.logger = logger
        self.calls = 0
        self.failures = 0
        self.last_error: Optional[str] = None

    # ------------------------------------------------------------------ plumbing

    def available(self) -> bool:
        if not self.config.enabled or os.environ.get("AIDJ_NO_LLM"):
            return False
        if self.runner is not default_runner:
            return True
        from djteacher.coach import claude_code
        return claude_code.find_binary() is not None

    def log(self, fn: str, ok: bool, ms: float, error: Optional[str] = None, **extra: Any) -> None:
        record = {"fn": fn, "ok": ok, "ms": round(ms), "model": self.config.model, **extra}
        if error:
            record["error"] = error[:300]
        if not ok:
            record["fallback"] = True
        emit_event(self.logger, "llm_call", "llm", record)

    def _run_with_deadline(self, prompt: str, system: str, schema: dict, timeout: float) -> dict:
        box: dict[str, Any] = {}

        def work() -> None:
            try:
                box["result"] = self.runner(prompt, system, schema, self.config.model,
                                            self.config.effort or None, timeout)
            except BaseException as exc:    # noqa: BLE001 - reported to the caller
                box["error"] = exc

        thread = threading.Thread(target=work, name="aidj-llm-call", daemon=True)
        thread.start()
        thread.join(timeout + 1.0)
        if thread.is_alive():
            raise LLMError(f"Claude did not answer within {timeout:.0f} s")
        if "error" in box:
            exc = box["error"]
            raise LLMError(str(exc) or type(exc).__name__) from None
        result = box.get("result")
        if not isinstance(result, dict):
            raise LLMError("Claude returned no structured output")
        return result

    # ------------------------------------------------------------------ the one entry point

    def ask(self, fn: str, prompt: str, system: str, schema: dict,
            validate: Callable[[dict], Any], timeout: Optional[float] = None,
            **extra: Any) -> tuple[Any, Optional[str]]:
        """-> (validated value, None) or (None, error). `validate` raises LLMError/GroundingError
        (or ValueError) to reject an answer. Logs exactly one llm_call."""
        started = time.monotonic()
        error: Optional[str] = None
        value: Any = None
        if not self.config.enabled or os.environ.get("AIDJ_NO_LLM"):
            error = "LLM disabled"
        else:
            self.calls += 1
            try:
                value = validate(self._run_with_deadline(prompt, system, schema,
                                                         self.config.clamped_timeout(timeout)))
            except (LLMError, ValueError, KeyError, TypeError) as exc:
                error = str(exc) or type(exc).__name__
                if isinstance(exc, GroundingError):
                    error = f"grounding: {error}"
        ms = (time.monotonic() - started) * 1000
        if error:
            self.failures += 1
            self.last_error = error
            value = None
        self.log(fn, error is None, ms, error, **extra)
        return value, error

    async def aask(self, *args: Any, **kwargs: Any) -> tuple[Any, Optional[str]]:
        return await asyncio.to_thread(self.ask, *args, **kwargs)


# --------------------------------------------------------------------------- persisted settings

def config_path() -> Any:
    return data_root() / "ui_settings.json"
