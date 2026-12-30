"""`aidj` command line: ui | plan | analyze | install | play | doctor."""
from __future__ import annotations

import argparse
import sys
from typing import Optional

from .contracts import REPO, SetPlan, TrackFeatures


def _tracks() -> list[TrackFeatures]:
    from .llm.library import with_lyric_tags
    from .planner import load_features
    return with_lyric_tags(load_features())


def _client(args: argparse.Namespace, logger=None):
    from .llm import LLMClient
    from .server.settings import load_settings
    s = load_settings()
    if getattr(args, "model", None):
        s.model = args.model
    if getattr(args, "effort", None):
        s.effort = args.effort
    c = LLMClient(s.llm_config(), logger=logger)
    if getattr(args, "no_llm", False):
        c.config.enabled = False
    return c


def mmss(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}"


def format_plan(plan: SetPlan, tracks: list[TrackFeatures]) -> str:
    by_hash = {t.content_hash: t for t in tracks}
    lines = [f"{len(plan.slots)} tracks, {sum(b.minutes for b in plan.blocks):.0f} min requested"]
    lines += [f"note: {n}" for n in plan.notes]
    for i, slot in enumerate(plan.slots):
        t = by_hash[slot.track_hash]
        tr = slot.transition_in
        if tr:
            prev = by_hash[tr.a_hash]
            lines.append(f"      -> {tr.technique}{' (FALLBACK)' if tr.fallback_only else ''}: "
                         f"a_out {mmss(tr.cue.a_out_s)}/{mmss(prev.duration_s)} b_in {mmss(tr.cue.b_in_s)}, "
                         f"{tr.overlap_beats / (prev.beats_per_bar or 4):g} bars, score {tr.score:.2f}")
        lines.append(f"{i + 1:2d}. [{slot.block}] {t.title[:42]} - {t.artist[:24]} "
                     f"({t.bpm:.0f} bpm, {t.key_camelot or '?'}, E{t.energy_level} target {slot.target_energy})")
    return "\n".join(lines)


def _blocks_for(args: argparse.Namespace, tracks: list[TrackFeatures], client, logger=None):
    from .llm import library_summary, plan_skeleton
    from .planner import party_blocks
    if getattr(args, "brief", None):
        res = plan_skeleton(args.brief, library_summary(tracks), args.minutes, client)
        print(f"skeleton from {'Claude' if res.source == 'llm' else 'the default skeleton'}"
              f"{f' (Claude not used: {res.error})' if res.error else ''}")
        for b in res.blocks:
            print(f"  {b.name:18} {b.minutes:5.1f} min  E{b.energy_start}->{b.energy_end}  {b.filters or ''}")
        return res.blocks
    return party_blocks(args.minutes or 120.0)


# --------------------------------------------------------------------------- commands

def cmd_ui(args: argparse.Namespace) -> int:
    from .server.app import create_app, serve
    from .server.demo import DemoConductor
    from .server.launcher import PORT, port_free
    if not port_free(args.port):
        print(f"port {args.port} is already in use (is another `aidj ui` running?)", file=sys.stderr)
        return 1
    tracks = _tracks()
    if args.demo and not tracks:
        from .planner.features import synthetic_library
        tracks = synthetic_library()
    app = create_app(DemoConductor(tracks) if args.demo else None, tracks=tracks)
    print(f"AI DJ UI on http://127.0.0.1:{args.port}/" + ("  (demo conductor: nothing plays)" if args.demo else ""))
    serve(app, args.port, open_browser=not args.no_browser)
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    from .planner import Planner
    tracks = _tracks()
    if len(tracks) < 2:
        print("the feature store has fewer than 2 tracks: run `aidj analyze` and follow its command", file=sys.stderr)
        return 1
    blocks = _blocks_for(args, tracks, _client(args))
    plan = Planner().plan_set(tracks, blocks, allow_repeats=args.allow_repeats)
    print(format_plan(plan, tracks))
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    print("Analysis needs torch/Beat This!/Demucs, which live in .venv-analysis. Run:\n\n"
          f"  cd {REPO} && .venv-analysis/bin/python -m aidj.analysis run\n\n"
          "then (optional) `... -m aidj.analysis report` and `... -m aidj.analysis audit-sheet`.")
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    from .bridge import install
    try:
        backup = install.install_mapping(args.settings)
    except (RuntimeError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"AIDJ mapping installed into {args.settings}\nmixxx.cfg backup: {backup}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from .server import doctor
    from .server.settings import load_settings
    s = load_settings()
    if args.settings:
        s.settings_path = args.settings
    checks = doctor.run_checks(s)
    for c in checks:
        mark = {True: " ok ", False: "FIX ", None: " -- "}[c["ok"]]
        print(f"[{mark}] {c['name']:20} {c['detail']}")
    return 1 if any(c["ok"] is False for c in checks) else 0


def cmd_play(args: argparse.Namespace) -> int:
    from .planner import Planner
    from .server.app import create_app, serve
    from .server.eventlog import new_event_log
    from .server.launcher import LaunchError, SetLauncher, port_free
    from .server.settings import load_settings
    tracks = _tracks()
    if len(tracks) < 2:
        print("the feature store has fewer than 2 tracks: run `aidj analyze`", file=sys.stderr)
        return 1
    if not port_free(args.port):
        print(f"port {args.port} is in use: another `aidj` is running", file=sys.stderr)
        return 1
    settings = load_settings()
    settings.settings_path = args.settings
    settings.allow_repeats = args.allow_repeats
    log = new_event_log()
    planner = Planner()
    client = _client(args, log)
    blocks = _blocks_for(args, tracks, client)
    plan = planner.plan_set(tracks, blocks, allow_repeats=args.allow_repeats)
    print(format_plan(plan, tracks))
    launcher = SetLauncher(tracks, settings, log, planner)
    try:
        launcher.start(plan=plan)       # bridge first, then Mixxx, then hello, then the conductor
    except LaunchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        launcher.stop()
        return 1
    print(f"set running; UI on http://127.0.0.1:{args.port}/ (Ctrl-C stops the AI DJ; Mixxx stays open)")
    app = create_app(launcher.conductor, tracks=tracks, planner=planner, settings=settings, logger=log, llm=client,
                     launcher=launcher, persist_settings=False)
    serve(app, args.port, open_browser=not args.no_browser)
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="aidj", description="AI DJ for Mixxx: Claude plans, Mixxx mixes.")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ui", help="serve the web UI on 127.0.0.1:8766")
    p.add_argument("--demo", action="store_true", help="a pretend conductor (nothing plays)")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--port", type=int, default=8766)
    p.set_defaults(fn=cmd_ui)

    p = sub.add_parser("plan", help="plan a set from a brief and print it")
    p.add_argument("--brief")
    p.add_argument("--minutes", type=float)
    p.add_argument("--allow-repeats", action="store_true")
    p.add_argument("--no-llm", action="store_true", help="use the default skeleton, never call Claude")
    p.add_argument("--model")
    p.add_argument("--effort")
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("analyze", help="print the analysis command (runs in .venv-analysis)")
    p.set_defaults(fn=cmd_analyze)

    p = sub.add_parser("install", help="install the AIDJ mapping into a Mixxx settings folder")
    p.add_argument("--settings", required=True, metavar="PATH")
    p.set_defaults(fn=cmd_install)

    p = sub.add_parser("play", help="open the MIDI port, launch Mixxx, run the set, serve the UI")
    p.add_argument("--settings", required=True, metavar="PATH", help="Mixxx --settings-path (no default)")
    p.add_argument("--minutes", type=float)
    p.add_argument("--allow-repeats", action="store_true")
    p.add_argument("--brief")
    p.add_argument("--no-llm", action="store_true")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--model")
    p.add_argument("--effort")
    p.add_argument("--port", type=int, default=8766)
    p.set_defaults(fn=cmd_play)

    p = sub.add_parser("doctor", help="check claude, the feature store, mapping, patched Mixxx, port")
    p.add_argument("--settings", metavar="PATH")
    p.set_defaults(fn=cmd_doctor)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
