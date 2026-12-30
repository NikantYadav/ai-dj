# djteacher UI server API (contract between server and frontend)

The server is FastAPI on `http://127.0.0.1:8765` (`djteacher ui`). It owns one
`djteacher.engine.TeacherEngine` for its whole lifetime. The engine must start before
Mixxx, but restarting it while Mixxx runs also works. Static frontend files are in
`djteacher/server/static/` and served at `/`. JSON bodies only. Errors are
`{"detail": "<human message>"}` with status 400, 404 or 409.

## Live channel

`WS /ws`: the server pushes JSON messages at about 10 Hz.

```jsonc
{"type": "live", "data": <TeacherEngine.live()>, "status": <TeacherEngine.status()>}
{"type": "coach", "attempt_id": "a3", "coach": {...}}   // when Claude Code's text arrives
{"type": "toast", "level": "info|warn|error", "message": "..."}
```

`live()` shape:

```jsonc
{
  "connected": true,
  "recording": false,
  "attempt_running": false,
  "live_help_allowed": true,
  "phase_ms": -12.3,          // only if live_help_allowed and both decks playing
  "crossfader": 0.0,          // only if live_help_allowed
  "decks": {
    "1": {
      "loaded": true, "playing": true, "volume": 1.0,
      "sync": 0, "quantize": 1, "has_hotcue1": true,
      "track": {"track_id": 14, "title": "Stay - Phil Harris", "folder": "practice",
                "key": "Fm", "anchor_s": 122.4, "anchor_verified": true, "phrase_bars": 8} | null,
      // only if live_help_allowed:
      "bpm": 128.0, "file_bpm": 128.0,
      "count": {"beat_in_bar": 1, "bar": 33, "bar_in_phrase": 1, "phrase": 5,
                "phrase_bars": 8, "before_anchor": false}   // only with a verified anchor
    },
    "2": {...}
  }
}
```

When `live_help_allowed` is false (SB.D5 ear drills, or the learner turned the live
display off), the keys `bpm`, `file_bpm`, `count`, `phase_ms` and `crossfader` are absent.
The server is responsible for this. The UI must never compute them.

`status()` shape:
`{mixxx_connected, hello_age_s, mixxx_running, controller_open, session_dir, drill_id, params, attempt: null | {attempt_id, drill_id, elapsed_s}, recording, settings, live_help_allowed}`

## REST

| Method & path | Body | Returns |
|---|---|---|
| GET `/api/status` | | `status()` |
| GET `/api/doctor` | | `[{"check": str, "ok": bool, "detail": str, "help": str}]`. `help` is plain-language guidance for each check. |
| POST `/api/install-mapping` | | `{"ok": true, "path": ...}`. 409 if Mixxx is running. |
| GET `/api/catalog` | | `{"lessons": [{"id": "L0", "title": str, "unlocked": bool, "mastered": bool, "p_known": float, "cards": [CardSummary]}], "order": [...]}`. Lessons are in teaching order: L0, L1, L2, L3, L4, SB, L5…L11, OPT. |
| GET `/api/card/{drill_id}` | | full DrillCard (`contracts.DrillCard` fields) plus `"scored": bool`, `"listen_first": bool`, `"live_help": bool` |
| GET `/api/profile` | | `{"skills": {skill: p_known}, "unlocked": [lesson], "history": [...], "recurring_errors": {...}, "personal_bests": {...}, "fade_cues": [skill]}` |
| GET `/api/plan` | | `plan_next_session(...)`: `{"drill_id", "lesson", "strand_b", "source", "reason"?}`. Uses the Claude Code backend when enabled. Can be slow. |
| POST `/api/drill` | `{"drill_id", "variant"?, "deck_a": "1"\|"2", "fade_bars"?: 8\|16, "random"?: bool}` | `{"card": ..., "params": ...}` |
| GET `/api/preflight` | | `[{"id", "ok", "message", "fix": null \| {"action": "set", ...} \| {"action": "anchor", "deck": "1"}}]` |
| POST `/api/fix` | the `fix` object from preflight (action "set" only) | `{"ok": true}` |
| POST `/api/anchor` | `{"deck": "1", "phrase_bars": 4\|8\|16, "confirmed_by_ear": true}` | `{"track": TrackMeta}` |
| POST `/api/attempt/start` | | `{"attempt_id"}` |
| POST `/api/attempt/stop` | | `results(attempt_id)`. If the coach backend is claude_code and results are not withheld, the server starts the Claude Code call in a worker thread and later pushes `{"type": "coach"}` over the WebSocket. Until then `coach.source == "template"` and `coach.pending == true`. |
| POST `/api/attempt/{id}/listened` | | `results(id)` (now unwithheld) and starts the coach call |
| GET `/api/attempt/{id}` | | `results(id)` |
| GET `/api/attempt/{id}/recording` | | the audio file (only by attempt id; never by path) |
| GET `/api/attempts` | | this session's attempts, newest first: `[{attempt_id, drill_id, passed, duration_s, withheld}]` |
| GET `/api/history` | | past sessions' reports from `data/sessions/*/reports.jsonl`, newest first, max 200 |
| POST `/api/ask` | `{"question": str, "attempt_id"?: str, "drill_id"?: str, "lesson_id"?: str}` | `{"text", "cited_cards": [id], "cited_lessons": [id], "lesson_titles": {id: title}, "source": "claude_code"\|"template", "verified": bool, "problems": [...]}`. The three theory lessons that best match the question (plus `lesson_id`) are given to the coach. A quote must be an exact substring of a cited card's text, or of a cited lesson's section body or claim quote (citation markers and Markdown emphasis ignored). 404 for an unknown `lesson_id`. |
| GET `/api/tracks` | | `[TrackMeta + {"title"}]` from the library |
| POST `/api/tracks/{id}` | `{"phrase_bars"?, "grid_reliable"?, "variable_tempo"?}` | TrackMeta |
| POST `/api/playlist` | `{"drill_id", "track_ids": [int]}` | `{"path"}` |
| POST `/api/launch-mixxx` | `{"track_ids": [a, b]}` | `{"ok": true}`. 409 if Mixxx is already running. |
| GET `/api/settings` | | Settings plus `"models": [...]`, `"efforts": [...]` and `"claude_code": {"available", "binary", "version", "error"?}` |
| POST `/api/settings` | partial Settings | Settings |

## Theory

Lessons are read from `djteacher/theory/lessons/*.json` (or `$DJTEACHER_THEORY_DIR`), and re-read
when the files change. Invalid files are left out. There may be no lessons at all. A lesson is
unlocked when every prerequisite has a best quiz score of 80% or more (a design choice); the lock
is advisory, so locked lessons can still be read and quizzed.

`Row` = `{id, title, level, track, summary, skills, prerequisites, questions, unlocked, read,
best_score: 0..1 | null, attempts, passed}`

| Method & path | Body | Returns |
|---|---|---|
| GET `/api/theory` | | `{"tracks": [{"id": "core"\|"edm"\|"bollywood", "title", "lessons": [Row]}], "skipped": ["<file>: <problem>"]}` |
| GET `/api/theory/next` | | `{"lesson": Row \| null, "reason": str \| null}`. The first unlocked lesson not yet passed: core first, then whichever of EDM and Bollywood has fewer passed (tie: EDM). |
| GET `/api/theory/{id}` | | the lesson (SCHEMA.md) plus the Row fields and `needs: [{id, title, passed}]`. `quiz` holds only `{id, type, question, options}`. |
| POST `/api/theory/{id}/read` | | `{"ok": true}` |
| POST `/api/theory/{id}/quiz` | `{"answers": {qid: [option index]}}` | `{score, total, per_question: [{qid, correct, your_answer, correct_answer, explanation, source: {url, title}, quote}], best_score, passed}`. Exact match per question; unanswered is wrong. Updates the profile. 400 for an unknown question or option. |

`GET /api/profile` also returns `theory: {skills: {skill: p_known}, practised: [skill], results:
{lesson_id: {best_score, attempts, last_date}}, history: [{lesson_id, title, score, total, date}]
(newest first), read: [lesson_id]}`. Theory skills are kept out of the drill `skills`.

Settings fields: `coach_backend` ("claude_code" | "template"), `attempt_model`,
`plan_model`, `effort`, `record`, `latency_ms`, `mixxx_profile`, `live_display`.
The model list comes from `djteacher.coach.claude_code.MODELS`, as
`[{"id": "haiku", "label": "Haiku 5.5 (fast)"}, ...]`.
