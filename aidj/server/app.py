"""FastAPI app for the AI DJ web UI, on 127.0.0.1:8766 (the teacher uses 8765).

It wraps a Conductor-like object (status / nudge / skip / request / rate / pause_ai / resume / stop).
Without one (plain `aidj ui`) the Plan, Library, Log and Settings screens still work and
"Start set" launches Mixxx + the conductor through SetLauncher. Plain `def` routes run in the
thread pool, so planning and LLM calls (up to 45 s) never block the event loop or the live feed.
"""
from __future__ import annotations

import asyncio
import math
import sys
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from ..bridge import install
from ..contracts import BlockSpec, SetPlan, TrackFeatures, data_root, to_json
from ..llm.client import GroundingError, emit_event
from ..llm.library import semantic_tags, with_lyric_tags
from ..llm import (LLMClient, blocks_json, candidates_for, interpret_request, library_summary, plan_skeleton,
                   validate_blocks, vocab_warnings, vocabulary)
from ..planner import Planner, load_features
from ..planner.setplan import repeat_gap
from . import doctor
from .eventlog import latest_events, new_event_log
from .hub import Hub
from .launcher import HOST, PORT, LaunchError, SetLauncher
from .settings import UISettings, load_settings, save_settings

STATIC_DIR = Path(__file__).resolve().parent / "static"
LIVE_PERIOD_S = 0.25                    # 4 Hz
LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver"}   # testserver: Starlette's TestClient
AUDIT_SHEET = "audit_sheet.csv"
ENDED = ("done", "stopped", "failed")


# --------------------------------------------------------------------------- helpers

def clean(obj: Any) -> Any:
    """NaN and infinity are not JSON; dataclasses become dicts."""
    obj = to_json(obj)
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [clean(v) for v in obj]
    return obj


class SafeJSON(JSONResponse):
    def render(self, content: Any) -> bytes:
        return super().render(clean(content))


def local_request(headers: Any) -> bool:
    """Refuse DNS rebinding and other web pages driving Mixxx through the browser."""
    if urlsplit("//" + headers.get("host", "")).hostname not in LOCAL_HOSTS:
        return False
    origin = headers.get("origin")
    return origin is None or urlsplit(origin).netloc == headers.get("host")


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def vocal_pct(t: TrackFeatures) -> float:
    bars = t.bar_vocal or []
    return round(100.0 * sum(1 for v in bars if v > 0.35) / len(bars), 1) if bars else 0.0


def library_rows(tracks: list[TrackFeatures]) -> list[dict[str, Any]]:
    return [{"hash": t.content_hash, "title": t.title, "artist": t.artist, "category": t.category,
             "language": t.language, "bpm": round(t.bpm, 1), "key": t.key_camelot, "energy": t.energy_level,
             "vocal_pct": vocal_pct(t), "grid_reliable": t.grid_reliable, "drift_ms": round(t.grid_drift_ms, 1),
             "duration_s": round(t.duration_s, 1), "tags": semantic_tags(t.tags), "path": t.path,
             "lyrics": bool(getattr(t, "lyric_lines", None)), "lyric_confidence": round(getattr(t, "lyrics_confidence", 0.0) or 0.0, 2),
             "lyric_tags": [x for x in (getattr(t, "lyric_tags", None) or []) if not x.startswith("hook:")],
             "intro_beat_only_s": round(t.intro_beat_only_s, 1), "outro_beat_only_s": round(t.outro_beat_only_s, 1)}
            for t in sorted(tracks, key=lambda t: (t.category, t.title.lower()))]


def plan_json(plan: SetPlan, by_hash: dict[str, TrackFeatures]) -> dict[str, Any]:
    slots = []
    for i, s in enumerate(plan.slots):
        t = by_hash.get(s.track_hash)
        tr = s.transition_in
        slots.append({
            "i": i + 1, "hash": s.track_hash, "title": t.title if t else s.track_hash,
            "artist": t.artist if t else "", "block": s.block, "target_energy": s.target_energy,
            "energy": t.energy_level if t else None, "bpm": round(t.bpm, 1) if t else None,
            "key": t.key_camelot if t else None, "duration_s": round(t.duration_s, 1) if t else None,
            "transition": None if tr is None else {
                "from": tr.a_hash, "technique": tr.technique, "overlap_beats": tr.overlap_beats,
                "tempo_policy": tr.tempo_policy, "score": round(tr.score, 2), "fallback_only": tr.fallback_only,
                "a_out_s": round(tr.cue.a_out_s, 1), "b_in_s": round(tr.cue.b_in_s, 1),
                "reason": tr.cue.reason, "checks": tr.checks}})
    return {"blocks": blocks_json(plan.blocks), "slots": slots, "notes": plan.notes,
            "allow_repeats": plan.allow_repeats, "tracks": len(slots)}


class RequestBody(BaseModel):
    text: str


class SkeletonBody(BaseModel):
    brief: str
    minutes: Optional[float] = None


class PlanBody(BaseModel):
    blocks: list[dict[str, Any]]
    allow_repeats: Optional[bool] = None


class NudgeBody(BaseModel):
    delta: int


class RateBody(BaseModel):
    value: int


class StartBody(BaseModel):
    settings_path: Optional[str] = None


class InstallBody(BaseModel):
    settings_path: Optional[str] = None


# --------------------------------------------------------------------------- app

def create_app(conductor: Any = None, *, tracks: Optional[list[TrackFeatures]] = None,
               planner: Optional[Planner] = None, settings: Optional[UISettings] = None,
               llm: Optional[LLMClient] = None, logger: Any = None,
               launcher: Optional[SetLauncher] = None, launcher_factory: Any = None,
               persist_settings: bool = True) -> FastAPI:
    """Everything is injectable for tests. `launcher` is an already-running SetLauncher
    (`aidj play`); `launcher_factory(tracks, settings, logger, planner)` builds one for Start set."""
    hub = Hub()
    tasks: set[asyncio.Task] = set()
    S = type("State", (), {})()
    S.conductor = conductor
    S.tracks = with_lyric_tags(list(tracks) if tracks is not None else load_features())
    S.planner = planner or Planner()
    S.settings = settings or (load_settings() if persist_settings else UISettings())
    S.log = logger or new_event_log()
    S.llm = llm or LLMClient(S.settings.llm_config(), logger=S.log)
    S.launcher = launcher
    S.plan = None
    S.blocks = []
    S.start_lock = threading.Lock()
    S.starting = False

    def by_hash() -> dict[str, TrackFeatures]:
        return {t.content_hash: t for t in S.tracks}

    def ui_log(kind: str, **data: Any) -> None:
        emit_event(S.log, kind, "ui", data)

    def active() -> bool:
        """A set is running: there is a conductor and it has not finished, stopped or failed."""
        return S.conductor is not None and getattr(S.conductor, "phase", None) not in ENDED

    def need_conductor() -> Any:
        if not active():
            raise RuntimeError("no set is running: plan a set and press Start set")
        return S.conductor

    def enrich(status: Any) -> Any:
        """Add what the conductor's status leaves out (key, energy, target energy, block) from the
        feature store and the conductor's current plan. Never overwrites a key the conductor sent."""
        if not isinstance(status, dict):
            return status
        lib = by_hash()
        for part in ("now_playing", "next"):
            d = status.get(part)
            t = lib.get(d.get("hash", "")) if isinstance(d, dict) else None
            if t is not None:
                for k, v in (("key", t.key_camelot), ("energy", t.energy_level), ("artist", t.artist),
                             ("category", t.category)):
                    d.setdefault(k, v)
                if part == "now_playing":
                    d.setdefault("duration_s", round(t.duration_s, 2))
        now = status.get("now_playing")
        plan = getattr(S.conductor, "plan", None)
        if isinstance(now, dict) and plan is not None:
            slot = next((x for x in getattr(plan, "slots", []) if x.track_hash == now.get("hash")), None)
            if slot is not None:
                status.setdefault("target_energy", slot.target_energy)
                status.setdefault("block", slot.block)
        return status

    def live() -> dict[str, Any]:
        status = None
        if S.conductor is not None:
            try:
                status = enrich(S.conductor.status())
            except Exception as exc:        # noqa: BLE001 - a broken status must not kill the feed
                status = {"error": f"status() failed: {exc}"}
        return clean({"type": "live", "running": active(),
                      "ended": getattr(S.conductor, "phase", None) if S.conductor is not None and not active() else None,
                      "status": status,
                      "launch": S.launcher.status() if S.launcher else {"phase": "idle", "message": ""},
                      "llm": {"available": S.llm.available(), "model": S.llm.config.model,
                              "calls": S.llm.calls, "failures": S.llm.failures, "last_error": S.llm.last_error}})

    def facts() -> tuple[Optional[str], list[str], Optional[int]]:
        """(current hash, played hashes, current energy) from the conductor's status, defensively."""
        try:
            st = S.conductor.status() or {}
        except Exception:                    # noqa: BLE001
            return None, [], None
        now = st.get("now_playing") or st.get("current") or {}
        if not isinstance(now, dict):
            now = {}
        current = st.get("current_hash") or now.get("hash") or now.get("track_hash") or now.get("content_hash")
        # the real Conductor reports a count in status["played"] and keeps the hashes in .played
        raw = getattr(S.conductor, "played", None)
        if not isinstance(raw, (list, tuple)):
            raw = st.get("played_hashes") or (st.get("played") if isinstance(st.get("played"), list) else [])
        played = [p if isinstance(p, str) else (p.get("hash") or p.get("track_hash") or "") for p in raw]
        track = by_hash().get(current or "")
        energy = track.energy_level if track else now.get("energy") or now.get("energy_level")
        return current, [p for p in played if p], energy

    async def push_live() -> None:
        failed = ""
        while True:
            started = time.monotonic()
            if hub.clients:
                try:
                    hub.publish(await asyncio.to_thread(live))
                    failed = ""
                except Exception as exc:     # noqa: BLE001 - keep streaming; say it once
                    if str(exc) != failed:
                        failed = str(exc)
                        print(f"live update failed: {exc!r}", file=sys.stderr)
            await asyncio.sleep(max(0.01, LIVE_PERIOD_S - (time.monotonic() - started)))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(push_live())
        tasks.add(task)
        try:
            yield
        finally:
            for t in list(tasks):
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if S.launcher is not None:
                await asyncio.to_thread(S.launcher.stop)
            getattr(S.log, "close", lambda: None)()

    app = FastAPI(title="aidj", lifespan=lifespan, default_response_class=SafeJSON,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.s = S
    app.state.hub = hub

    @app.middleware("http")
    async def only_local(request: Request, call_next):
        if not local_request(request.headers):
            return error(400, "this server only answers its own page on 127.0.0.1")
        return await call_next(request)

    def on(exc_type: type, status: int, text=str) -> None:
        @app.exception_handler(exc_type)
        async def handler(_request: Request, exc: Exception):
            return error(status, text(exc))

    on(ValueError, 400)
    on(KeyError, 404, lambda e: f"not found: {e.args[0] if e.args else ''}")
    on(RuntimeError, 409)
    on(FileNotFoundError, 404)
    on(OSError, 409)
    on(LaunchError, 409)
    on(GroundingError, 400)
    on(RequestValidationError, 400, lambda e: "invalid request: " + "; ".join(
        f"{'.'.join(str(x) for x in i['loc'][1:]) or 'body'}: {i['msg']}" for i in e.errors()))

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return error(exc.status_code, str(exc.detail))

    # ----------------------------------------------------------- live channel

    @app.websocket("/ws")
    async def ws(socket_: WebSocket) -> None:
        if not local_request(socket_.headers):
            await socket_.close(code=1008)
            return
        await socket_.accept()
        queue = hub.join()

        async def send() -> None:
            await socket_.send_json(await asyncio.to_thread(live))
            while True:
                await socket_.send_json(await queue.get())

        async def receive() -> None:        # only here to notice the disconnect
            while (await socket_.receive())["type"] != "websocket.disconnect":
                pass

        both = [asyncio.create_task(send()), asyncio.create_task(receive())]
        try:
            await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
        finally:
            hub.leave(queue)
            for task in both:
                task.cancel()
            await asyncio.gather(*both, return_exceptions=True)

    # ----------------------------------------------------------- state + controls

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return live()

    def control(name: str, *args: Any) -> dict[str, Any]:
        cond = need_conductor()
        getattr(cond, name)(*args)
        ui_log(name, args=list(args))
        return {"ok": True}

    @app.post("/api/nudge")
    def nudge(body: NudgeBody) -> dict[str, Any]:
        if body.delta not in (-1, 1):
            raise ValueError("delta must be +1 or -1")
        return control("nudge", body.delta)

    @app.post("/api/skip")
    def skip() -> dict[str, Any]:
        return control("skip")

    @app.post("/api/rate")
    def rate(body: RateBody) -> dict[str, Any]:
        if body.value not in (-1, 1):
            raise ValueError("value must be +1 or -1")
        return control("rate", body.value)

    @app.post("/api/pause")
    def pause() -> dict[str, Any]:
        return control("pause_ai")

    @app.post("/api/resume")
    def resume() -> dict[str, Any]:
        return control("resume")

    @app.post("/api/stop")
    def stop() -> dict[str, Any]:
        return control("stop")

    @app.post("/api/request")
    def request_(body: RequestBody) -> dict[str, Any]:
        """typed text -> request_to_filter (Claude, with a deterministic fallback) -> conductor.request"""
        cond = need_conductor()
        text = body.text.strip()
        if not text:
            raise ValueError("type a request first")
        current, played, energy = facts()
        plan = getattr(S.conductor, "plan", None) or S.plan
        if plan is not None and plan.allow_repeats:     # like the planner: only the last few are blocked
            played = played[-max(1, repeat_gap(len(S.tracks))):]
        cands = candidates_for(S.tracks, played, current)
        result = interpret_request(text, library_summary(S.tracks), cands, energy, S.llm,
                                   tracks=S.tracks, exclude={*played, *([current] if current else [])})
        applied = False
        if result.understood:
            cond.request(result.request)
            applied = True
        ui_log("request", text=text, request=result.request, source=result.source,
               understood=result.understood, applied=applied)
        return {**result.public(), "applied": applied}

    # ----------------------------------------------------------- plan

    @app.post("/api/skeleton")
    def skeleton(body: SkeletonBody) -> dict[str, Any]:
        if not body.brief.strip():
            raise ValueError("write a brief first (for example: Sangeet, 2 hours, families, peak with Punjabi)")
        res = plan_skeleton(body.brief, library_summary(S.tracks), body.minutes, S.llm)
        return {"blocks": blocks_json(res.blocks), "source": res.source, "minutes": res.minutes,
                "error": res.error, "notes": res.notes}

    @app.post("/api/plan")
    def make_plan(body: PlanBody) -> dict[str, Any]:
        if not S.tracks:
            raise ValueError("the feature store is empty; run the analysis first")
        vocab = vocabulary(library_summary(S.tracks))
        blocks = validate_blocks(body.blocks, vocab, strict=False)
        repeats = S.settings.allow_repeats if body.allow_repeats is None else body.allow_repeats
        plan = S.planner.plan_set(S.tracks, blocks, allow_repeats=repeats)
        plan.notes += vocab_warnings(blocks, vocab)
        S.blocks, S.plan = blocks, plan
        ui_log("plan", blocks=len(blocks), tracks=len(plan.slots))
        return plan_json(plan, by_hash())

    @app.get("/api/plan")
    def get_plan() -> dict[str, Any]:
        return plan_json(S.plan, by_hash()) if S.plan else {"blocks": [], "slots": [], "notes": [], "tracks": 0}

    @app.post("/api/start", status_code=202)
    def start(body: StartBody) -> dict[str, Any]:
        with S.start_lock:
            if active():
                raise RuntimeError("a set is already running")
            if S.starting:
                raise RuntimeError("already starting")
            if S.plan is None:
                raise ValueError("plan a set first")
            if body.settings_path is not None:
                S.settings.update({"settings_path": body.settings_path})
                if persist_settings:
                    save_settings(S.settings)
            if S.launcher is not None:      # a finished or failed earlier set: release its bridge first
                S.launcher.stop()
            S.conductor = None
            S.starting = True
            factory = launcher_factory or SetLauncher
            S.launcher = factory(S.tracks, S.settings, S.log, S.planner)
            launcher_ = S.launcher
            plan = S.plan

        def work() -> None:
            try:
                S.conductor = launcher_.start(plan=plan)
            except Exception as exc:        # noqa: BLE001 - shown in the live feed
                emit_event(S.log, "error", "ui", {"where": "start", "detail": str(exc)})
            finally:
                S.starting = False

        threading.Thread(target=work, name="aidj-start", daemon=True).start()
        ui_log("start", plan_tracks=len(plan.slots))
        return {"started": True}

    # ----------------------------------------------------------- library + log

    @app.get("/api/library")
    def library(reload: bool = False) -> dict[str, Any]:
        if reload:
            S.tracks = with_lyric_tags(load_features())
        sheet = data_root() / AUDIT_SHEET
        return {"tracks": library_rows(S.tracks), "summary": {k: v for k, v in library_summary(S.tracks).items()
                                                              if k != "tracks"},
                "audit_sheet": {"exists": sheet.is_file(), "url": "/api/audit-sheet",
                                "how": ".venv-analysis/bin/python -m aidj.analysis audit-sheet"}}

    @app.get("/api/audit-sheet")
    def audit_sheet():
        sheet = data_root() / AUDIT_SHEET
        if not sheet.is_file():
            return error(404, "no audit sheet yet: run  .venv-analysis/bin/python -m aidj.analysis audit-sheet")
        return FileResponse(sheet, media_type="text/csv", filename=AUDIT_SHEET)

    @app.get("/api/log")
    def log(n: int = 200) -> dict[str, Any]:
        n = max(1, min(n, 1000))
        events = list(getattr(S.log, "recent", []))[-n:] or latest_events(n)
        return {"events": events}

    # ----------------------------------------------------------- settings + install + doctor

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        from djteacher.coach import claude_code
        return {**S.settings.public(), "models": claude_code.MODELS, "efforts": claude_code.EFFORTS,
                "mixxx_running": install.mixxx_running()}

    @app.post("/api/settings")
    def set_settings(body: dict[str, Any]) -> dict[str, Any]:
        S.settings.update(body)
        S.llm.config = S.settings.llm_config()
        if persist_settings:
            save_settings(S.settings)
        return get_settings()

    @app.post("/api/install-mapping")
    def install_mapping(body: InstallBody) -> dict[str, Any]:
        path = (body.settings_path if body.settings_path is not None else S.settings.settings_path).strip()
        if not path:
            raise ValueError("choose the Mixxx settings folder first; it has no default")
        backup = install.install_mapping(path)      # RuntimeError (409) while Mixxx runs
        ui_log("install_mapping", settings_path=path, backup=str(backup))
        return {"ok": True, "backup": str(backup), "check": doctor.mapping_installed(path)}

    @app.get("/api/doctor")
    def get_doctor() -> dict[str, Any]:
        return {"checks": doctor.run_checks(S.settings, serving=True)}

    # ----------------------------------------------------------- static UI

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def serve(app: FastAPI, port: int = PORT, open_browser: bool = False) -> None:
    import uvicorn
    if open_browser:
        import webbrowser
        threading.Timer(1.0, webbrowser.open, args=(f"http://{HOST}:{port}/",)).start()
    uvicorn.run(app, host=HOST, port=port, log_level="warning")
