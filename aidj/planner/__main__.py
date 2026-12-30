"""python -m aidj.planner demo [--minutes 60] [--kind party|wedding] [--repeats]"""
from __future__ import annotations

import argparse
import logging

from . import Planner, load_features, party_blocks, wedding_blocks
from .features import synthetic_library


def mmss(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m aidj.planner")
    ap.add_argument("command", choices=["demo"])
    ap.add_argument("--minutes", type=float, default=60.0)
    ap.add_argument("--kind", choices=["party", "wedding"], default="party")
    ap.add_argument("--repeats", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(format="warning: %(message)s")

    tracks = load_features()
    source = "real feature store"
    if len(tracks) < 2:
        tracks, source = synthetic_library(), "synthetic tracks"
    by_hash = {t.content_hash: t for t in tracks}
    blocks = (party_blocks if args.kind == "party" else wedding_blocks)(args.minutes)
    plan = Planner().plan_set(tracks, blocks, allow_repeats=args.repeats)
    print(f"{args.kind} set, {args.minutes:.0f} min, {len(plan.slots)} tracks from {len(tracks)} ({source})")
    for note in plan.notes:
        print(f"note: {note}")
    for i, slot in enumerate(plan.slots):
        t = by_hash[slot.track_hash]
        tr = slot.transition_in
        if tr:
            prev = by_hash[tr.a_hash]
            flag = " FALLBACK" if tr.fallback_only else ""
            print(f"    {prev.title[:28]} -> {t.title[:28]}: {tr.technique}{flag} "
                  f"a_out {mmss(tr.cue.a_out_s)}/{mmss(prev.duration_s)} b_in {mmss(tr.cue.b_in_s)} "
                  f"overlap {tr.overlap_beats / (prev.beats_per_bar or 4):g} bars, {tr.tempo_policy}, "
                  f"score {tr.score:.2f}")
            print(f"      cue: {tr.cue.reason}")
            for c in tr.checks:
                print(f"      check: {c}")
        print(f"{i + 1:2d}. [{slot.block}] {t.title[:40]} - {t.artist[:24]} ({t.bpm:.1f} bpm, "
              f"{t.key_camelot or '?'}, E{t.energy_level} target {slot.target_energy})")


if __name__ == "__main__":
    main()
