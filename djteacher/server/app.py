"""FastAPI server for the web UI: one TeacherEngine for its whole lifetime. See API.md.

Plain `def` routes run in FastAPI's thread pool, so anything that sleeps or shells out
stays off the event loop; the `async def` ones use asyncio.to_thread for the same reason.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from .. import catalog, library, mixxx_setup, paths, theory
from ..contracts import DrillCard, TrackMeta
from ..engine import EngineBusy, Settings, TeacherEngine, listen_first, live_help_allowed
from ..mastery import PROFILE_LOCK, LearnerProfile
from . import coaching
from .help import DOCTOR_HELP, LESSONS
from .hub import Hub

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
STATIC_DIR = Path(__file__).resolve().parent / "static"
LIVE_PERIOD_S = 0.1
TICK_PERIOD_S = 0.25
HISTORY_LIMIT = 200
LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver"}   # testserver: Starlette's TestClient
# what preflight can offer as a one-click fix
FIXABLE = {(g, k) for g in ("[Channel1]", "[Channel2]") for k in ("sync_enabled", "quantize")}
AUDIO_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac",
               ".ogg": "audio/ogg", ".opus": "audio/ogg", ".aiff": "audio/aiff"}
PLACEHOLDER = """<!doctype html><meta charset="utf-8"><title>DJ teacher</title>
<body style="font-family:sans-serif;margin:3rem">
<h1>DJ teacher server is running</h1>
<p>The web interface files are not installed yet (djteacher/server/static/index.html).</p>
<p><a href="/api/status">/api/status</a> · <a href="/api/catalog">/api/catalog</a></p>"""


# --------------------------------------------------------------------------- bodies

class DrillBody(BaseModel):
    drill_id: str
    variant: Optional[str] = None
    deck_a: Literal["1", "2"] = "1"
    fade_bars: Optional[Literal[8, 16]] = None
    random: bool = False


class FixBody(BaseModel):
    action: Literal["set"]
    group: str
    key: str
    value: float


class AnchorBody(BaseModel):
    deck: Literal["1", "2"]
    phrase_bars: int
    confirmed_by_ear: bool = False


class AskBody(BaseModel):
    question: str
    attempt_id: Optional[str] = None
    drill_id: Optional[str] = None
    lesson_id: Optional[str] = None


class QuizBody(BaseModel):
    answers: dict[str, list[int]]


class TrackBody(BaseModel):
    phrase_bars: Optional[Literal[4, 8, 16]] = None
    grid_reliable: Optional[bool] = None
    variable_tempo: Optional[bool] = None


class PlaylistBody(BaseModel):
    drill_id: str
    track_ids: list[int]


class LaunchBody(BaseModel):
    track_ids: list[int]


class DevSetBody(BaseModel):
    group: str
    key: str
    value: float


# --------------------------------------------------------------------------- helpers

def clean(obj: Any) -> Any:
    """NaN and infinity are not JSON: the browser would reject the whole message."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    return obj


class SafeJSON(JSONResponse):
    def render(self, content: Any) -> bytes:
        return super().render(clean(content))


def card_info(card: DrillCard) -> dict[str, Any]:
    return dict(asdict(card), scored=bool(card.scorer), listen_first=listen_first(card),
                live_help=live_help_allowed(card))


def track_info(meta: TrackMeta) -> dict[str, Any]:
    return dict(asdict(meta), title=Path(meta.path).stem)


def local_request(headers: Any) -> bool:
    """Refuse DNS rebinding and other web pages driving Mixxx through the browser."""
    if urlsplit("//" + headers.get("host", "")).hostname not in LOCAL_HOSTS:
        return False
    origin = headers.get("origin")
    return origin is None or urlsplit(origin).netloc == headers.get("host")


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def withheld_ids(engine: TeacherEngine) -> set[str]:
    """This session's attempts whose results the learner may not see yet."""
    return {a.attempt_id for a in list(engine.attempts)
            if a.listen_first and not a.listened and a.t_end is not None}


def read_history(engine: TeacherEngine) -> list[dict[str, Any]]:
    hidden = withheld_ids(engine)
    current = Path(engine.rec.session_dir).name
    out: list[dict[str, Any]] = []
    files = sorted(paths.SESSIONS_DIR.glob("*/reports.jsonl"),
                   key=lambda p: (p.stat().st_mtime, p.parent.name), reverse=True)
    for path in files:
        session = path.parent.name
        rows: dict[str, dict[str, Any]] = {}
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines):
            try:
                row = json.loads(line)
                result = row.get("result") or {}
                aid = row.get("attempt_id") or result.get("attempt_id") or str(n)
                statuses = [s["status"] for s in result.get("steps", [])
                            if s["status"] != "not_observed"]
            except (ValueError, AttributeError, KeyError, TypeError):
                continue
            row.update(session=session, attempt_id=aid, drill_id=result.get("drill_id"),
                       passed=all(s == "pass" for s in statuses) if statuses else None)
            rows.pop(aid, None)   # a later line (with Claude's text) replaces the earlier one
            rows[aid] = row
        out += [r for r in reversed(list(rows.values()))
                if not (session == current and r["attempt_id"] in hidden)]
        if len(out) >= HISTORY_LIMIT:
            break
    return out[:HISTORY_LIMIT]


def theory_row(data: dict[str, Any], profile: LearnerProfile) -> dict[str, Any]:
    """One lesson as the overview lists it."""
    lid = data["id"]
    result = profile.theory_quiz_results.get(lid, {})
    return {"id": lid, "title": data["title"], "level": data["level"], "track": data["track"],
            "summary": data["summary"], "skills": data["skills"],
            "prerequisites": data["prerequisites"], "questions": len(data["quiz"]),
            "unlocked": profile.theory_unlocked(data), "read": lid in profile.lessons_read,
            "best_score": profile.best_score(lid), "attempts": result.get("attempts", 0),
            "passed": profile.theory_passed(lid)}


def theory_progress(profile: LearnerProfile) -> dict[str, Any]:
    lessons = theory.available()

    def title(lid: str) -> str:
        return lessons[lid]["title"] if lid in lessons else lid

    return {"skills": {s: profile.p_known(s) for s in theory.SKILLS},
            "practised": [s for s in theory.SKILLS if s in profile.skills],
            "results": profile.theory_quiz_results,
            "history": [dict(h, title=title(h["lesson_id"]))
                        for h in reversed(profile.theory_quiz_history)],
            "read": profile.lessons_read}


# --------------------------------------------------------------------------- app

def create_app(engine: Optional[TeacherEngine] = None) -> FastAPI:
    """`engine` may be injected (tests, or `run`); it is closed on shutdown either way."""
    hub = Hub()
    tasks: set[asyncio.Task] = set()
    coaching_now: set[str] = set()

    def eng() -> TeacherEngine:
        return app.state.engine

    def snapshot() -> dict[str, Any]:
        e = eng()
        return clean({"type": "live", "data": e.live(), "status": e.status()})

    async def push_live() -> None:
        failed = ""
        while True:
            started = time.monotonic()
            if hub.clients:
                try:
                    hub.publish(await asyncio.to_thread(snapshot))
                    failed = ""
                except Exception as exc:   # keep streaming; say it once
                    if str(exc) != failed:
                        failed = str(exc)
                        print(f"live update failed: {exc!r}", file=sys.stderr)
                        hub.toast("error", f"live update failed: {exc}")
            await asyncio.sleep(max(0.01, LIVE_PERIOD_S - (time.monotonic() - started)))

    async def tick() -> None:
        while True:
            try:
                eng().tick()
            except Exception as exc:
                print(f"tick failed: {exc!r}", file=sys.stderr)
            await asyncio.sleep(TICK_PERIOD_S)

    def spawn(coro: Any) -> None:
        task = asyncio.create_task(coro)
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine if engine is not None else TeacherEngine()
        spawn(push_live())
        spawn(tick())
        try:
            yield
        finally:
            for task in list(tasks):
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.to_thread(app.state.engine.close)

    app = FastAPI(title="djteacher", lifespan=lifespan, default_response_class=SafeJSON,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.hub = hub

    # ----------------------------------------------------------- errors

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
    on(sqlite3.Error, 409, lambda e: f"could not read the Mixxx library: {e}")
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
            await socket_.send_json(await asyncio.to_thread(snapshot))
            while True:
                await socket_.send_json(await queue.get())

        async def receive() -> None:   # only here to notice the disconnect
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

    # ----------------------------------------------------------- status + setup

    @app.get("/api/status")
    def status():
        return eng().status()

    @app.get("/api/doctor")
    def doctor():
        e = eng()
        rows = mixxx_setup.doctor(e.settings.mixxx_profile, bridge=e.bridge)
        running = any(name == "mixxx_running" and ok for name, ok, _ in rows)
        blocked = running and not e.connected
        rows.append(("sound_device", not blocked,
                     "Mixxx is running but not answering: look for a dialog in Mixxx" if blocked
                     else "no sign of a blocking dialog"))
        return [{"check": name, "ok": ok, "detail": detail, "help": DOCTOR_HELP.get(name, "")}
                for name, ok, detail in rows]

    @app.post("/api/install-mapping")
    def install_mapping():
        backup = mixxx_setup.install_telemetry_mapping(eng().settings.mixxx_profile)
        return {"ok": True, "path": str(backup)}

    # ----------------------------------------------------------- catalogue + learner

    @app.get("/api/catalog")
    def get_catalog():
        profile = LearnerProfile.load()
        lessons = []
        for lesson, title in LESSONS:
            skills = profile.lesson_skills(lesson)
            lessons.append({
                "id": lesson, "title": title,
                "unlocked": profile.lesson_unlocked(lesson),
                "mastered": bool(skills) and profile.lesson_mastered(lesson),
                "p_known": sum(map(profile.p_known, skills)) / len(skills) if skills else 0.0,
                "cards": [{"id": c.id, "title": c.title, "evidence_label": c.evidence_label,
                           "scored": bool(c.scorer), "lesson": c.lesson}
                          for c in catalog.query(lesson=lesson)]})
        return {"lessons": lessons, "order": [lesson for lesson, _ in LESSONS]}

    @app.get("/api/card/{drill_id}")
    def get_card(drill_id: str):
        return card_info(catalog.get(drill_id))

    @app.get("/api/profile")
    def get_profile():
        e = eng()
        profile = LearnerProfile.load()
        hidden = {e.profile_attempt_id(a) for a in withheld_ids(e)}
        skills = {s: profile.p_known(s) for s in catalog.SKILLS}
        return {"skills": skills,
                "unlocked": [l for l, _ in LESSONS if profile.lesson_unlocked(l)],
                "history": [dict(h, passed=None, metrics={}) if h["attempt_id"] in hidden else h
                            for h in profile.history],
                "recurring_errors": profile.recurring_errors,
                "personal_bests": profile.personal_bests,
                "fade_cues": [s for s in skills if profile.should_fade_cues(s)],
                "theory": theory_progress(profile)}

    @app.get("/api/plan")
    def get_plan():
        return coaching.plan(LearnerProfile.load(), eng().settings)

    @app.get("/api/history")
    def history():
        return read_history(eng())

    # ----------------------------------------------------------- theory

    @app.get("/api/theory")
    def get_theory():
        profile = LearnerProfile.load()
        return {"tracks": [dict(t, lessons=[theory_row(l, profile) for l in t["lessons"]])
                           for t in theory.tracks()],
                "skipped": theory.skipped()}

    @app.get("/api/theory/next")   # before /{lesson_id}
    def next_theory():
        profile = LearnerProfile.load()
        tracks = theory.tracks()
        data = profile.next_theory_lesson(tracks)
        lessons = [l for t in tracks for l in t["lessons"]]
        if data:
            reason = None
        elif not lessons:
            reason = "No theory lessons are installed yet."
        elif all(profile.theory_passed(l["id"]) for l in lessons):
            reason = "You have passed every lesson's quiz."
        else:
            reason = "The remaining lessons wait on a prerequisite that is not available."
        return {"lesson": theory_row(data, profile) if data else None, "reason": reason}

    @app.get("/api/theory/{lesson_id}")
    def get_theory_lesson(lesson_id: str):
        profile = LearnerProfile.load()
        lessons = theory.available()
        data = theory.public_lesson(lesson_id)
        return dict(data, **theory_row(theory.lesson(lesson_id), profile),
                    needs=[{"id": p, "title": lessons[p]["title"] if p in lessons else p,
                            "passed": profile.theory_passed(p)} for p in data["prerequisites"]])

    @app.post("/api/theory/{lesson_id}/read")
    def read_theory(lesson_id: str):
        theory.lesson(lesson_id)
        with PROFILE_LOCK:
            profile = LearnerProfile.load()
            profile.mark_read(lesson_id)
            profile.save()
        return {"ok": True}

    @app.post("/api/theory/{lesson_id}/quiz")
    def quiz_theory(lesson_id: str, body: QuizBody):
        data = theory.lesson(lesson_id)
        graded = theory.grade(lesson_id, body.answers)
        with PROFILE_LOCK:
            profile = LearnerProfile.load()
            profile.record_quiz(lesson_id, data["skills"],
                                [q["correct"] for q in graded["per_question"]])
            profile.save()
        return dict(graded, best_score=profile.best_score(lesson_id),
                    passed=profile.theory_passed(lesson_id))

    # ----------------------------------------------------------- drill

    @app.post("/api/drill")
    def set_drill(body: DrillBody):
        e = eng()
        card = e.set_drill(body.drill_id, variant=body.variant, deck_a=body.deck_a,
                           fade_bars=body.fade_bars, random=body.random)
        return {"card": card_info(card), "params": e.params}

    @app.get("/api/preflight")
    def preflight():
        return eng().preflight()

    @app.post("/api/fix")
    def fix(body: FixBody):
        if (body.group, body.key) not in FIXABLE:
            raise ValueError(f"{body.group} {body.key} is not a preflight fix")
        eng().apply_fix(body.model_dump())
        return {"ok": True}

    @app.post("/api/anchor")
    def anchor(body: AnchorBody):
        meta = eng().save_anchor(body.deck, body.phrase_bars, body.confirmed_by_ear)
        return {"track": track_info(meta)}

    # ----------------------------------------------------------- attempts

    def finished(attempt_id: str):
        a = eng().attempt(attempt_id)
        if a.t_end is None:
            raise RuntimeError("that attempt is still running: stop it first")
        return a

    async def run_coach(attempt_id: str) -> None:
        e = eng()
        try:
            out = await asyncio.to_thread(e.coach, attempt_id)
            if out.get("source") == "template" and out.get("problems"):
                hub.toast("warn", "Claude Code gave no usable comment; showing the built-in one: "
                          + "; ".join(map(str, out["problems"])))
        except Exception as exc:
            att = e.attempt(attempt_id)
            out = dict(att.coach or {}, pending=False)
            att.coach = out
            hub.toast("error", f"the coach failed, keeping the built-in comment: {exc}")
        finally:
            coaching_now.discard(attempt_id)
        hub.publish(clean({"type": "coach", "attempt_id": attempt_id, "coach": out}))

    def start_coach(attempt_id: str) -> None:
        """Ask Claude Code in the background, if wanted and the results may be shown."""
        e = eng()
        a = e.attempt(attempt_id)
        if (e.settings.coach_backend != "claude_code" or a.report is None or a.coach is None
                or (a.listen_first and not a.listened) or attempt_id in coaching_now):
            return
        coaching_now.add(attempt_id)
        a.coach = dict(a.coach, pending=True)
        spawn(run_coach(attempt_id))

    @app.post("/api/attempt/start")
    def start():
        return {"attempt_id": eng().start_attempt().attempt_id}

    @app.post("/api/attempt/stop")
    async def stop():
        e = eng()
        att = await asyncio.to_thread(e.stop_attempt)
        if att.error:
            hub.toast("error", f"scoring failed (the log is kept): {att.error}")
        start_coach(att.attempt_id)
        return e.results(att.attempt_id)

    @app.post("/api/attempt/{attempt_id}/listened")
    async def listened(attempt_id: str):
        a = finished(attempt_id)
        first = not a.listened
        eng().confirm_listened(attempt_id)
        if first and a.listen_first:
            start_coach(attempt_id)
        return eng().results(attempt_id)

    @app.get("/api/attempt/{attempt_id}")
    def attempt(attempt_id: str):
        finished(attempt_id)
        return eng().results(attempt_id)

    @app.get("/api/attempt/{attempt_id}/recording")
    def recording(attempt_id: str):
        name = finished(attempt_id).recording_file
        if not name or not Path(name).is_file():
            raise FileNotFoundError("there is no recording for that attempt")
        path = Path(name)
        return FileResponse(path, media_type=AUDIO_TYPES.get(path.suffix.lower()))

    @app.get("/api/attempts")
    def attempts():
        e = eng()
        hidden = withheld_ids(e)
        return [{"attempt_id": a.attempt_id, "drill_id": a.drill_id,
                 "passed": None if a.attempt_id in hidden or a.result is None else a.result.passed,
                 "duration_s": a.t_end - a.t_start, "withheld": a.attempt_id in hidden}
                for a in reversed(list(e.attempts)) if a.t_end is not None]

    @app.post("/api/ask")
    def ask(body: AskBody):
        e = eng()
        if not body.question.strip():
            raise ValueError("type a question first")
        report, drill_id = None, body.drill_id
        if body.attempt_id:
            a = finished(body.attempt_id)
            if body.attempt_id in withheld_ids(e):
                raise RuntimeError("listen back to the attempt before asking about it")
            report, drill_id = a.report, drill_id or a.drill_id
        if drill_id:
            catalog.get(drill_id)
        if body.lesson_id:
            theory.lesson(body.lesson_id)
        out = coaching.ask(body.question.strip(), LearnerProfile.load(), e.settings,
                           report, drill_id, body.lesson_id)
        lessons = theory.available()
        return dict(out, lesson_titles={i: lessons[i]["title"]
                                        for i in out.get("cited_lessons", []) if i in lessons})

    # ----------------------------------------------------------- library + Mixxx

    @app.get("/api/tracks")
    def tracks():
        return [track_info(t) for t in library.list_tracks()]

    @app.post("/api/tracks/{track_id}")
    def update_track(track_id: int, body: TrackBody):
        meta = library.load_track_meta(track_id)
        if meta is None:
            raise KeyError(f"track {track_id}")
        for name, value in body.model_dump(exclude_unset=True).items():
            if name == "variable_tempo":
                value = bool(value)
            setattr(meta, name, value)
        library.save_track_meta(meta)
        eng().invalidate_tracks()
        return track_info(meta)

    @app.post("/api/playlist")
    def playlist(body: PlaylistBody):
        drill_id = catalog.get(body.drill_id).id   # also keeps the filename safe
        out = library.export_m3u(body.track_ids, paths.PLAYLISTS_DIR / f"{drill_id}.m3u")
        return {"path": str(out)}

    @app.post("/api/launch-mixxx")
    def launch(body: LaunchBody):
        eng().launch_mixxx(body.track_ids)
        return {"ok": True}

    # ----------------------------------------------------------- settings

    def settings_payload() -> dict[str, Any]:
        return dict(asdict(eng().settings), models=coaching.models(), efforts=coaching.efforts(),
                    claude_code=coaching.status())

    @app.get("/api/settings")
    def get_settings():
        return settings_payload()

    @app.post("/api/settings")
    def post_settings(body: dict[str, Any]):
        e = eng()
        changes = {k: v for k, v in body.items() if k not in ("models", "efforts", "claude_code")}
        unknown = set(changes) - set(Settings.__dataclass_fields__)
        if unknown:
            raise ValueError("unknown setting: " + ", ".join(sorted(unknown)))
        for key, value in changes.items():
            if key == "coach_backend" and value not in ("claude_code", "template"):
                raise ValueError("coach_backend must be claude_code or template")
            if key in ("attempt_model", "plan_model") and value not in coaching.model_ids():
                raise ValueError(f"{key} must be one of: {', '.join(coaching.model_ids())}")
            if key == "effort":
                changes[key] = value = value or ""
                if value not in coaching.efforts():
                    raise ValueError("effort must be one of: "
                                     + ", ".join(x for x in coaching.efforts() if x)
                                     + " (or empty)")
            if key in ("record", "live_display") and not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false")
            if key == "latency_ms" and (isinstance(value, bool) or not isinstance(value, (int, float))
                                        or not math.isfinite(value)):
                raise ValueError("latency_ms must be a number")
            if key == "mixxx_profile" and not (
                    isinstance(value, str) and value.strip()
                    and (Path(value).expanduser() / "mixxx.cfg").is_file()):
                raise ValueError("mixxx_profile must be a Mixxx settings folder (with mixxx.cfg)")
        for key, value in changes.items():
            setattr(e.settings, key, value)
        e.settings.save()
        return settings_payload()

    # ----------------------------------------------------------- dev (silencing test runs)

    if os.environ.get("DJTEACHER_DEV") == "1":
        @app.post("/api/dev/set")
        def dev_set(body: DevSetBody):
            eng().bridge.set(body.group, body.key, body.value)
            return {"ok": True}

    # ----------------------------------------------------------- frontend (keep last)

    @app.get("/{name:path}")
    def static(name: str):
        root = STATIC_DIR.resolve()
        path = (root / (name or "index.html")).resolve()
        if path.is_relative_to(root) and path.is_file():
            return FileResponse(path, headers={"Cache-Control": "no-cache"})
        if not name:
            return HTMLResponse(PLACEHOLDER)
        raise FileNotFoundError(f"/{name} does not exist")

    return app


# --------------------------------------------------------------------------- run

def _open_when_up(port: int) -> None:
    for _ in range(100):
        try:
            socket.create_connection((HOST, port), timeout=0.2).close()
        except OSError:
            time.sleep(0.1)
            continue
        webbrowser.open(f"http://{HOST}:{port}/")
        return


def run(port: int = DEFAULT_PORT, open_browser: bool = True) -> int:
    import uvicorn

    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((HOST, port))
        except OSError:
            print(f"Port {port} is already in use. Is the teacher already running? "
                  f"Otherwise pick another with `djteacher ui --port N`.", file=sys.stderr)
            return 1
    try:
        engine = TeacherEngine()
    except EngineBusy as exc:
        print(f"Cannot start: {exc}. Close the other `djteacher practice` or `ui` first.",
              file=sys.stderr)
        return 1
    print(f"DJ teacher UI on http://{HOST}:{port}/  (Ctrl+C to stop). Start Mixxx now if it "
          f"isn't running.", flush=True)
    if open_browser:
        threading.Thread(target=_open_when_up, args=(port,), daemon=True).start()
    uvicorn.run(create_app(engine=engine), host=HOST, port=port, log_level="warning",
                timeout_graceful_shutdown=3)
    return 0
