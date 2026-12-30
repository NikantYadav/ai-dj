from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import time
import traceback
from pathlib import Path

from ..contracts import REPO, data_root
from . import derive, extract
from .mixxxdb import read_library

AUDIO = {".mp3", ".wav", ".flac", ".m4a"}


def songs_dir() -> Path:
    import os
    return Path(os.environ.get("AIDJ_SONGS", REPO / "songs")).resolve()


def walk(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*")
                  if p.is_file() and p.suffix.lower() in AUDIO
                  and "__MACOSX" not in p.parts and not p.name.startswith("."))


def file_hash(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def run(only: str | None, force: bool) -> int:
    root = data_root()
    cache, features = root / "analysis_cache", root / "features"
    paths = walk(songs_dir())
    target = Path(only).resolve() if only else None
    if target and target not in paths:
        if not (target.is_file() and target.suffix.lower() in AUDIO):
            print(f"not an audio file: {target}")
            return 2
        paths.append(target)
    hashes = {p: file_hash(p) for p in paths}
    # keep previously analysed tracks that live outside the songs folder (--only PATH)
    index_file = features / "index.json"
    if index_file.exists():
        import json
        for p, h in json.loads(index_file.read_text()).items():
            if Path(p) not in hashes and Path(p).is_file():
                hashes[Path(p)] = file_hash(Path(p))

    models, failed = None, {}
    for i, path in enumerate(paths, 1):
        if target and path != target:
            continue
        cache_file = cache / f"{hashes[path]}.npz"
        if cache_file.exists() and not force:
            if extract.load_cache(cache_file)["extract_version"] == extract.EXTRACT_VERSION:
                continue
        print(f"[{i}/{len(paths)}] {path.name}", flush=True)
        try:
            models = models or extract.Models()
            t = extract.extract(path, cache_file, models)
            print(f"  beat_this {t['beat_this_s']}s  demucs {t['demucs_s']}s ({t['demucs_device']})"
                  f"  total {t['total_s']}s", flush=True)
        except Exception as exc:
            traceback.print_exc()
            failed[str(path)] = f"{type(exc).__name__}: {exc}"

    library = read_library()
    items = []
    for path, h in sorted(hashes.items()):
        cache_file = cache / f"{h}.npz"
        if not cache_file.exists():
            continue
        try:
            items.append(derive.analyse(path, h, extract.load_cache(cache_file), library.get(str(path))))
        except Exception as exc:
            traceback.print_exc()
            failed[str(path)] = f"{type(exc).__name__}: {exc}"
    derive.fix_swapped_names([f for f, _ in items])
    derive.normalise_library(items)
    derive.save_features(items, features)
    features.mkdir(parents=True, exist_ok=True)
    derive.write_json(index_file, {f.path: f.content_hash for f, _ in items})
    live = {f.content_hash for f, _ in items}
    for old in features.glob("*.json"):
        if re.fullmatch(r"[0-9a-f]{40}", old.stem) and old.stem not in live:
            old.unlink()
    print(f"{len(items)} tracks in {features}; {len(failed)} failed")
    for p, why in failed.items():
        print(f"FAILED {p}: {why}")
    return 1 if failed else 0


def _tag(f, name: str, default: str = "-") -> str:
    return next((t.split(":", 1)[1] for t in f.tags if t.startswith(name + ":")), default)


def report() -> int:
    tracks = derive.load_features(data_root() / "features")
    if not tracks:
        print("no features; run `python -m aidj.analysis run` first")
        return 1
    head = (f"{'track':30} {'category':12} {'bpm':>7} {'mixxx':>6} {'rel':6} {'drift':>5} {'worst':>5} {'rawmx':>5} {'ok':3} "
            f"{'mxdrift':>7} {'mxphase':>7} {'key':>4} {'conf':>4} {'E':>2} {'voc%':>4} "
            f"{'intro':>6} {'outro':>6}")
    print(head)
    for f in tracks:
        voc = 100 * sum(v > derive.VOCAL_BAR for v in f.bar_vocal) / max(len(f.bar_vocal), 1)
        print(f"{Path(f.path).stem[:30]:30} {f.category:12} {f.bpm:7.2f} "
              f"{f.mixxx_bpm or 0:6.1f} {_tag(f, 'mixxx_bpm'):6} {f.grid_drift_ms:5.0f} "
              f"{_tag(f, 'grid_drift_worst_ms'):>5} {_tag(f, 'grid_raw_max_ms'):>5} "
              f"{'yes' if f.grid_reliable else 'NO':3} {_tag(f, 'mixxx_grid_drift_ms'):>7} "
              f"{_tag(f, 'mixxx_grid_phase_ms'):>7} {f.key_camelot or '-':>4} {f.key_confidence:4.2f} "
              f"{f.energy_level:2d} {voc:4.0f} {f.intro_beat_only_s:6.1f} {f.outro_beat_only_s:6.1f}")
    print("\ngrid-reliable share per category")
    for cat in sorted({f.category for f in tracks}):
        group = [f for f in tracks if f.category == cat]
        n = sum(f.grid_reliable for f in group)
        print(f"  {cat:12} {n}/{len(group)} ({100 * n / len(group):.0f}%)")
    return 0


def audit_sheet() -> int:
    tracks = derive.load_features(data_root() / "features")
    out = data_root() / "audit_sheet.csv"
    if out.exists():
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(out.stat().st_mtime))
        out.replace(out.with_name(f"audit_sheet.{stamp}.csv"))     # keep filled-in judgements
    judge = ["ear_bpm", "octave_error(none/half/double)", "beats_ok(y/n)", "downbeat_1_ok(y/n)",
             "mixxx_grid_ok(y/n)", "drift_heard(y/n)", "key_ok(y/n)", "vocal_map_ok(y/n)",
             "sections_ok(y/n)", "notes"]
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["track", "path", "category", "bpm", "mixxx_bpm", "grid_reliable", "drift_ms", "drift_worst_ms", "drift_raw_max_ms",
                    "beats_per_bar", "first_downbeat_s", "key", "first_vocal_s", "sections", *judge])
        for f in tracks:
            w.writerow([f.title, f.path, f.category, f.bpm, f.mixxx_bpm, f.grid_reliable,
                        f.grid_drift_ms, _tag(f, 'grid_drift_worst_ms'),
                        _tag(f, 'grid_raw_max_ms'), f.beats_per_bar, f.downbeats_s[0], f.key_camelot,
                        f.first_vocal_s,
                        " | ".join(f"{s.label}@{int(s.start_s // 60)}:{s.start_s % 60:04.1f}"
                                   for s in f.sections), *[""] * len(judge)])
    print(f"{len(tracks)} rows -> {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m aidj.analysis")
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--only")
    r.add_argument("--force", action="store_true")
    sub.add_parser("report")
    sub.add_parser("audit-sheet")
    args = ap.parse_args(argv)
    if args.command == "run":
        return run(args.only, args.force)
    return report() if args.command == "report" else audit_sheet()


if __name__ == "__main__":
    sys.exit(main())
