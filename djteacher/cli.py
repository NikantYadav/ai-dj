"""djteacher command line: doctor, install, tracks, anchor, lessons, card, plan, playlist,
practice (live drill loop), ui (web app), score (re-score a recorded session), observe.

Run with:  .venv/bin/python -m djteacher <command> ...
"""
from __future__ import annotations

import argparse
import json
import sys
import textwrap
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from . import catalog, library
from .contracts import AttemptResult, Event, TrackMeta, load_events

from .paths import DATA_DIR as DATA  # noqa: E402
DECKS = {"1": "[Channel1]", "2": "[Channel2]"}


# ----------------------------------------------------------------- helpers

def tracks_from_events(events: list[Event], attempt_id: Optional[str] = None) -> dict[str, TrackMeta]:
    """Identify the track on each deck from the duration/file_bpm values in force when the
    attempt started (the last attempt_start, or the one named). Loads after that are ignored,
    so loading the next track before ending an attempt does not change who is scored."""
    start_t = None
    for e in events:
        if e.kind == "mark" and e.data.get("label") == "attempt_start" and (
                attempt_id is None or e.data.get("attempt_id") == attempt_id):
            start_t = e.t
    seen: dict[str, dict[str, float]] = {}
    for e in events:
        if start_t is not None and e.t > start_t + 1.0:   # +1 s: the dump_state reply
            break
        if e.kind == "ctl" and e.data.get("group") in DECKS.values():
            if e.data.get("key") in ("duration", "file_bpm") and e.data.get("value") is not None:
                seen.setdefault(e.data["group"], {})[e.data["key"]] = e.data["value"]
    out: dict[str, TrackMeta] = {}
    for group, v in seen.items():
        meta = library.match_loaded_track(v.get("duration"), v.get("file_bpm"))
        if meta:
            out[group] = meta
    return out


def drill_params(args: argparse.Namespace) -> dict:
    p: dict = {"deck_a": DECKS[args.deck_a], "deck_b": DECKS["2" if args.deck_a == "1" else "1"]}
    if getattr(args, "variant", None):
        p["variant"] = args.variant
    if getattr(args, "fade_bars", None):
        p["fade_bars"] = args.fade_bars
    if getattr(args, "latency_ms", None) is not None:
        p["latency_ms"] = args.latency_ms
    if getattr(args, "random", False):
        p["random"] = True
    return p


STATUS_ICON = {"pass": "PASS", "fail": "FAIL", "not_observed": " -- "}


def print_result(result: AttemptResult, tracks: dict[str, TrackMeta]) -> None:
    print(f"\n== {result.drill_id}  attempt {result.attempt_id}  "
          f"({result.t_end - result.t_start:.1f} s)")
    for group, meta in sorted(tracks.items()):
        print(f"   {group}: {Path(meta.path).stem}  [{meta.file_bpm:.1f} BPM, "
              f"anchor {'yes' if meta.anchor_s is not None else 'NO'}, "
              f"phrase {meta.phrase_bars or '?'} bars]")
    for s in result.steps:
        line = f"  [{STATUS_ICON[s.status]}] {s.label}"
        if s.measured:
            line += "  " + ", ".join(f"{k}={_fmt(v)}" for k, v in s.measured.items())
        print(line)
        if s.status != "pass":
            print(textwrap.indent(textwrap.fill(f"target: {s.target}" + (f" | {s.note}" if s.note else ""),
                                                96), "         "))
    if result.validity:
        print("  validity: " + ", ".join(result.validity))


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.3g}"
    if isinstance(v, list) and len(v) > 6:
        return f"[{len(v)} values]"
    return str(v)


def score_and_coach(drill_id: str, events: list[Event], params: dict,
                    session_dir: Optional[Path], backend: str = "auto", record: bool = True,
                    overrides: Optional[dict[str, TrackMeta]] = None,
                    model: Optional[str] = None) -> dict:
    """Score one attempt, coach it, and (only for live practice) update mastery."""
    from .coach import coach_attempt
    from .mastery import LearnerProfile
    from .scoring import build_transition_report, score_attempt

    tracks = tracks_from_events(events, params.get("attempt_id"))
    tracks.update(overrides or {})
    result = score_attempt(drill_id, events, tracks, params)
    print_result(result, tracks)
    report = build_transition_report(result, tracks)
    profile = LearnerProfile.load()
    coach = coach_attempt(report, profile, backend=backend, model=model)
    if record:
        # attempt ids restart at a1 each session and record() ignores ids it has seen
        from dataclasses import replace
        sid = Path(session_dir).name if session_dir else "cli"
        profile.record(replace(result, attempt_id=f"{sid}:{result.attempt_id}"))
        profile.save()
    print(f"\n  coach ({coach['source']}{'' if coach['verified'] else ', UNVERIFIED'}): {coach['text']}")
    if coach["problems"]:
        print("  coach notes: " + "; ".join(coach["problems"]))
    if session_dir:
        with open(Path(session_dir) / "reports.jsonl", "a") as f:
            f.write(json.dumps({"result": asdict(result), "report": report.to_dict(),
                                "coach": coach}, default=str) + "\n")
    return {"result": result, "report": report, "coach": coach}


# ----------------------------------------------------------------- commands

def cmd_doctor(args) -> int:
    from .mixxx_setup import doctor
    rows = doctor(args.profile)
    for name, ok, detail in rows:
        print(f"  [{'ok' if ok else '!!'}] {name}: {detail}")
    return 0


def cmd_install(args) -> int:
    from .mixxx_setup import install_telemetry_mapping
    path = install_telemetry_mapping(args.profile)
    print(f"Installed DJ-Teacher-Telemetry mapping into {path} (mixxx.cfg backed up).")
    print("Start `djteacher practice ...` (or `observe`) BEFORE starting Mixxx each time.")
    return 0


def cmd_tracks(args) -> int:
    for t in library.list_tracks():
        if args.folder and t.folder != args.folder:
            continue
        anchor = "-" if t.anchor_s is None else f"{t.anchor_s:.2f}s{'*' if t.anchor_verified else '?'}"
        grid = {None: "?", True: "ok", False: "BAD"}[t.grid_reliable]
        print(f"{t.track_id:>4} {t.folder or '':<13} {t.file_bpm:6.1f} {t.key or '':<4} "
              f"anchor {anchor:<9} phrase {t.phrase_bars or '?':<2} grid {grid:<3} {Path(t.path).stem}")
    print("\nanchor: * = verified by ear, ? = from hotcue 1 but not confirmed. "
          "Set with `djteacher anchor <id> --phrase-bars N --verified`.")
    return 0


def cmd_anchor(args) -> int:
    meta = library.set_anchor_from_hotcue1(args.track_id)
    if meta is None or meta.anchor_s is None:
        print("Track has no hot cue 1. In Mixxx, set hot cue 1 on the first dependable downbeat "
              "(Lesson 1), then rerun.")
        return 1
    if args.phrase_bars:
        meta.phrase_bars = args.phrase_bars
    meta.anchor_verified = args.verified
    if args.grid is not None:
        meta.grid_reliable = args.grid == "ok"
    if args.variable_tempo:
        meta.variable_tempo = True
    library.save_track_meta(meta)
    print(f"Track {meta.track_id}: anchor {meta.anchor_s:.3f}s (verified={meta.anchor_verified}), "
          f"phrase {meta.phrase_bars} bars, grid_reliable={meta.grid_reliable}")
    return 0


def cmd_lessons(args) -> int:
    from .mastery import LearnerProfile
    prof = LearnerProfile.load()
    cards = catalog.query(lesson=args.lesson) if args.lesson else list(catalog.load_catalog().values())
    for c in cards:
        lock = "" if prof.lesson_unlocked(c.lesson) else " (locked)"
        print(f"{c.id:<16} {c.lesson:<4} [{c.evidence_label}] {c.title}"
              f"{'' if c.scorer else '  (not scored)'}{lock}")
    return 0


def cmd_card(args) -> int:
    c = catalog.get(args.drill_id)
    print(f"{c.id} — {c.title}\nLesson {c.lesson} · evidence: {c.evidence_label}\n")
    for label, text in [("Source steps", c.source_steps), ("Drill (verbatim)", c.verbatim_drill),
                        ("Source's success criterion", c.source_success_criterion),
                        ("Teacher's design choice (calibrate)", c.teacher_design_choice)]:
        if text:
            print(f"{label}:\n{textwrap.indent(textwrap.fill(text, 92), '  ')}\n")
    for k, v in c.reps.items():
        print(f"{k} rep: {v}")
    if c.required_settings:
        print("Required settings: " + "; ".join(c.required_settings))
    print("Sources: " + " ".join(c.source_urls))
    print(f"Scorer: {c.scorer or 'none (practise and self-review)'}")
    return 0


def cmd_plan(args) -> int:
    from .coach import plan_next_session
    from .mastery import LearnerProfile
    plan = plan_next_session(LearnerProfile.load(), backend=args.coach, model=args.model)
    print(json.dumps(plan, indent=2))
    if plan.get("drill_id"):
        print(f"\nRead it: djteacher card {plan['drill_id']}")
    return 0


def cmd_playlist(args) -> int:
    ids = [int(x) for x in args.tracks.split(",")]
    out = DATA / "playlists" / f"{args.drill_id}.m3u"
    out.parent.mkdir(parents=True, exist_ok=True)
    library.export_m3u(ids, out)
    print(f"Wrote {out}. In Mixxx: Playlists > right-click > Import Playlist, choose this file.")
    return 0


PRACTICE_HELP = """commands:
  [Enter]               start an attempt (one transition), [Enter] again to end it
  d <drill_id> [variant]  switch drill, e.g. `d L3.B1` or `d SB.D5.hold`
  a <1|2> <4|8|16>      take deck N's hot cue 1 as the verified downbeat anchor, with phrase length
  h                     this help
  q                     quit"""

# Drills where the source says all live help is off (VirtualDJ covered-screen etc.).
NO_LIVE_HELP = ("SB.D5",)


def _live_help_allowed(card, args) -> bool:
    return not args.quiet and not card.id.startswith(NO_LIVE_HELP)


def _listen_first(card) -> bool:
    text = f"{card.verbatim_drill or ''} {card.source_steps}".lower()
    return "listen back" in text or "without looking" in text


def _anchor_from_live(bridge, deck: str, phrase_bars: int) -> str:
    from .observe import track_on_deck
    group = DECKS[deck]
    meta = track_on_deck(bridge, int(deck))
    st = bridge.latest.get(group, {})
    pos, sr = st.get("hotcue_1_position"), st.get("track_samplerate")
    if meta is None:
        return f"could not identify the track on deck {deck} in the library"
    if pos is None or pos < 0 or not sr:
        return f"deck {deck} has no hot cue 1: set it on the first dependable downbeat first"
    ok = input(f"  {Path(meta.path).stem}: anchor {pos / (2 * sr):.3f}s, phrase {phrase_bars} bars."
               f" Confirmed by ear? [y/N] ").strip().lower() == "y"
    if not ok:
        return "anchor not saved (confirm it by ear first: count the bars from it)"
    meta.anchor_s, meta.anchor_verified, meta.phrase_bars = pos / (2 * sr), True, phrase_bars
    library.save_track_meta(meta)
    return f"saved: track {meta.track_id} anchor {meta.anchor_s:.3f}s, {phrase_bars}-bar phrases"


def cmd_practice(args) -> int:
    """Live drill loop. Start this before Mixxx (restarting it while Mixxx runs also works)."""
    from .bridge import TelemetryBridge
    from .hands import HandsReader
    from .session import Clock, SessionRecorder

    card = catalog.get(args.drill_id)
    if not card.scorer:
        print(f"{card.id} has no scorer (it is a {card.evidence_label} card). "
              f"Read it with `djteacher card {card.id}`.")
        return 1
    params = drill_params(args)
    clock = Clock()
    rec = SessionRecorder(clock)
    bridge = TelemetryBridge(rec)
    hands = HandsReader(rec)
    if not hands.open():
        print("warning: Inpulse controller not found; raw hand timing will be missing.")
    print(f"Session: {rec.session_dir}")

    def announce(c):
        print(f"\nDrill {c.id}: {c.title}  [{c.evidence_label}]")
        if c.verbatim_drill:
            print(f'  "{c.verbatim_drill}"')
        if c.required_settings:
            print("  settings: " + "; ".join(c.required_settings))
        if c.id.startswith(NO_LIVE_HELP):
            print("  live display is OFF for this drill (the source says check the display afterward)")

    announce(card)
    print("\nStart Mixxx now if it isn't running. Waiting for telemetry...\n"
          "(If Mixxx shows a sound-device dialog, e.g. Bluetooth headphones not connected,\n"
          " controllers stay offline until you dismiss it.)", flush=True)
    try:
        t0 = time.monotonic()
        while bridge.last_hello_age() is None:
            if time.monotonic() - t0 > args.wait:
                print("No telemetry from Mixxx. Run `djteacher doctor`: the DJTeacher mapping must "
                      "be installed and enabled.")
                return 2
            time.sleep(0.2)
        bridge.dump_state()
        print("Connected to Mixxx.\n" + PRACTICE_HELP)
        deadline = time.monotonic() + args.minutes * 60
        n = 0
        while time.monotonic() < deadline:
            cmd = input(f"\n[{card.id}] Enter = attempt {n + 1}, h = help: ").strip()
            parts = cmd.split()
            if cmd.lower() == "q":
                break
            if cmd.lower() == "h":
                print(PRACTICE_HELP)
                continue
            if parts and parts[0] == "d" and len(parts) >= 2:
                try:
                    new = catalog.get(parts[1])
                except KeyError:
                    print(f"  unknown drill {parts[1]!r}; see `djteacher lessons`")
                    continue
                if not new.scorer:
                    print(f"  {new.id} has no scorer; practise it from `djteacher card {new.id}`")
                    continue
                card = new
                params.pop("variant", None)
                if len(parts) >= 3:
                    params["variant"] = parts[2]
                announce(card)
                continue
            if parts and parts[0] == "a" and len(parts) == 3 and parts[1] in DECKS \
                    and parts[2] in ("4", "8", "16"):
                bridge.dump_state()
                time.sleep(0.4)
                print("  " + _anchor_from_live(bridge, parts[1], int(parts[2])))
                continue
            if cmd:
                print("  ?  " + PRACTICE_HELP.splitlines()[0])
                continue

            n += 1
            attempt_id = f"a{n}"
            bridge.dump_state()
            time.sleep(0.3)
            rec.mark("attempt_start", drill_id=card.id, attempt_id=attempt_id, params=params)
            started_rec = False
            if args.record and not bridge.latest.get("[Recording]", {}).get("status"):
                bridge.toggle_recording()        # only start what we can safely stop later
                started_rec = True
            stop = threading.Event()
            if _live_help_allowed(card, args):
                def show():
                    from .observe import status_line
                    while not stop.is_set():
                        print(f"\r  {status_line(bridge.latest, bridge.last_hello_age()):<78}",
                              end="", flush=True)
                        time.sleep(0.25)
                threading.Thread(target=show, daemon=True).start()
            input("  attempt running... [Enter] when done\n")
            stop.set()
            if started_rec and bridge.latest.get("[Recording]", {}).get("status"):
                bridge.toggle_recording()
            rec.mark("attempt_end", drill_id=card.id, attempt_id=attempt_id)
            time.sleep(0.2)
            if _listen_first(card):
                input("  The source says: listen back first, without looking at waveforms. "
                      "Play the recording, decide what worked, then [Enter] for the numbers.")
            events = load_events(str(rec.path))
            p = dict(params, attempt_id=attempt_id)
            try:
                score_and_coach(card.id, events, p, rec.session_dir, args.coach, model=args.model)
            except Exception as exc:  # keep the session alive; the log is saved
                print(f"  scoring failed: {exc!r}. The log is kept at {rec.path}.")
        print("\nSession over. Recordings are in Mixxx's recording folder; reports in "
              f"{rec.session_dir}/reports.jsonl")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        hands.close()
        bridge.close()
        rec.close()
    return 0


def cmd_score(args) -> int:
    path = Path(args.session)
    log = path / "events.jsonl" if path.is_dir() else path
    events = load_events(str(log))
    params = drill_params(args)
    if args.attempt:
        params["attempt_id"] = args.attempt
    score_and_coach(args.drill_id, events, params, None, args.coach, record=False,
                    model=args.model)
    print("  (re-score only: your mastery profile was not changed)")
    return 0


def cmd_ui(args) -> int:
    from .server.app import run
    return run(port=args.port, open_browser=not args.no_browser)


def cmd_observe(args) -> int:
    from .observe import run_observer
    path = run_observer(duration=args.seconds)
    print(f"Saved {path}/events.jsonl")
    return 0


# ----------------------------------------------------------------- main

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="djteacher", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def coach_opts(p):
        p.add_argument("--coach", choices=["auto", "claude_code", "template"], default="auto",
                       help="auto: your Claude Code login if installed, else the offline template")
        p.add_argument("--model", help="Claude Code model, e.g. haiku, sonnet, opus")

    def drill_opts(p):
        p.add_argument("drill_id", help="catalogue id, e.g. L2.D6 (see `lessons`)")
        p.add_argument("--deck-a", choices=["1", "2"], default="1", help="outgoing deck (default 1)")
        p.add_argument("--variant", help="scorer variant, e.g. b1, b2, ddjt_4_into_8, one_minute_hold")
        p.add_argument("--fade-bars", type=int, choices=[8, 16])
        p.add_argument("--latency-ms", type=float, help="from your tap-along calibration")
        p.add_argument("--random", action="store_true", help="D9 'random points' half: record, don't score")
        coach_opts(p)

    p = sub.add_parser("doctor", help="check Mixxx, controller, mapping and settings")
    p.add_argument("--profile", default="~/.mixxx")
    p.set_defaults(func=cmd_doctor)
    p = sub.add_parser("install", help="install the telemetry mapping (Mixxx must be closed)")
    p.add_argument("--profile", default="~/.mixxx")
    p.set_defaults(func=cmd_install)
    p = sub.add_parser("tracks", help="list library tracks with anchor/phrase/grid status")
    p.add_argument("--folder")
    p.set_defaults(func=cmd_tracks)
    p = sub.add_parser("anchor", help="take hot cue 1 as the track's downbeat anchor")
    p.add_argument("track_id", type=int)
    p.add_argument("--phrase-bars", type=int, choices=[4, 8, 16])
    p.add_argument("--verified", action="store_true", help="you confirmed it by ear")
    p.add_argument("--grid", choices=["ok", "bad"])
    p.add_argument("--variable-tempo", action="store_true")
    p.set_defaults(func=cmd_anchor)
    p = sub.add_parser("lessons", help="list the drill catalogue")
    p.add_argument("--lesson")
    p.set_defaults(func=cmd_lessons)
    p = sub.add_parser("card", help="show one drill card with its sources")
    p.add_argument("drill_id")
    p.set_defaults(func=cmd_card)
    p = sub.add_parser("plan", help="suggest the next drill from your mastery")
    coach_opts(p)
    p.set_defaults(func=cmd_plan)
    p = sub.add_parser("playlist", help="export a practice .m3u for a drill")
    p.add_argument("drill_id")
    p.add_argument("--tracks", required=True, help="comma-separated track ids from `tracks`")
    p.set_defaults(func=cmd_playlist)
    p = sub.add_parser("practice", help="live drill session (start BEFORE Mixxx)")
    drill_opts(p)
    p.add_argument("--minutes", type=float, default=15, help="session block length (VirtualDJ: 15)")
    p.add_argument("--wait", type=float, default=180, help="seconds to wait for Mixxx telemetry")
    p.add_argument("--no-record", dest="record", action="store_false",
                   help="don't toggle Mixxx recording per attempt")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_practice)
    p = sub.add_parser("score", help="re-score a recorded session")
    p.add_argument("session", help="session dir or events.jsonl")
    drill_opts(p)
    p.add_argument("--attempt")
    p.set_defaults(func=cmd_score)
    p = sub.add_parser("ui", help="web UI on 127.0.0.1 (start BEFORE Mixxx)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    p.set_defaults(func=cmd_ui)
    p = sub.add_parser("observe", help="just record both streams (start BEFORE Mixxx)")
    p.add_argument("--seconds", type=float)
    p.set_defaults(func=cmd_observe)

    args = ap.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
