"""python -m aidj.conductor simulate [--tracks N] [--speed X]"""
from __future__ import annotations

import argparse
import sys


def _simulate(args: argparse.Namespace) -> int:
    import random

    from ..contracts import SetSlot, data_root
    from ..planner import Planner, load_features, party_blocks
    from ..planner.features import synthetic_library
    from .config import ConductorConfig
    from .sim import make_conductor, run, summarize

    feats = [f for f in load_features() if f.beats_s]
    source = "feature store"
    if len(feats) < args.tracks:
        need = max(args.tracks + 4, 10)
        synth = synthetic_library(need)
        known = {f.content_hash for f in feats}
        feats = feats + [f for f in synth if f.content_hash not in known]
        source = f"feature store + synthetic ({len(load_features())} real)" if load_features() else "synthetic"
    planner = Planner()
    blocks = party_blocks(args.tracks * 3.0)
    plan = planner.plan_set(feats, blocks, allow_repeats=len(feats) < args.tracks)
    plan.slots = plan.slots[:args.tracks]
    if len(plan.slots) < 2:
        print("need at least 2 tracks", file=sys.stderr)
        return 2
    cfg = ConductorConfig(echo="on" if args.echo else "off")
    cond, bridge, fake, audit = make_conductor(feats, plan, config=cfg, lag=args.lag, strict=False,
                                               write=not args.no_log, session=args.session or "simulate",
                                               fake_cls=_echo_cls() if args.echo else _plain_cls())
    print(f"simulating {len(plan.slots)} tracks from {source}; log: {cond.log.path}")
    limit = sum(f.duration_s for f in feats[:len(plan.slots)]) * 1.3 + 120
    run(cond, bridge, limit, audit=audit, speed=args.speed,
        until=lambda: cond.phase in ("done", "stopped", "failed"))
    cond.log.close()
    s = summarize(cond.log)
    print(f"phase={cond.phase} sim_time={bridge.now:.0f}s played={len(cond.played) + 1}")
    for kind, tech, a, b, err in s["transitions"]:
        print(f"  {kind:8s} {tech:16s} {a} -> {b}  max step error {err} ms")
    print(f"steps timed: {s['steps']}  max error {s['max_step_error_ms']:.1f} ms  "
          f"mean {s['mean_step_error_ms']:.1f} ms")
    print(f"fallbacks: {s['fallbacks'] or 'none'}")
    print(f"longest silence {audit.longest_silence_s:.2f}s  wrong-track plays {len(audit.wrong_plays)}  "
          f"loads-while-playing {len(audit.loads_while_playing)}  errors {cond.errors}")
    print("event counts:", {k: v for k, v in sorted(s["counts"].items()) if k not in ("deck_state",)})
    return 0


def _plain_cls():
    from ..bridge import FakeMixxx
    return FakeMixxx


def _echo_cls():
    from .sim import EchoFake
    return EchoFake


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m aidj.conductor")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate", help="run a set against the simulated Mixxx and print the log summary")
    s.add_argument("--tracks", type=int, default=5)
    s.add_argument("--speed", type=float, default=0.0, help="pace at X times real time (0 = as fast as possible)")
    s.add_argument("--lag", action="store_true", help="serve 40 ms old snapshots")
    s.add_argument("--echo", action="store_true", help="pretend an Echo effect is loaded")
    s.add_argument("--no-log", action="store_true", help="do not write the JSONL log")
    s.add_argument("--session", default=None)
    args = p.parse_args(argv)
    return _simulate(args)


if __name__ == "__main__":
    raise SystemExit(main())
