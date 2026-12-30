"""Cheap stage: cached raw arrays -> TrackFeatures, including library-wide normalisation."""
from __future__ import annotations

import json
import math
import os
import re
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..contracts import SCHEMA_VERSION, Section, TrackFeatures
from . import ANALYSIS_VERSION, dsp, extract

VOCAL_BAR = 0.15          # a bar counts as "has vocals" above this fraction
FEAT_HOP_S = extract.FEAT_HOP / extract.FEAT_SR


def category_of(path: Path, genre: str, vocal_share: float, bpm: float) -> str:
    folders = [p.lower() for p in path.parts[:-1]]
    for name, cat in (("bollywood", "bollywood"), ("punjabi", "punjabi"),
                      ("romantic pop", "romantic_pop"), ("electronic", "electronic")):
        if name in folders:
            return cat
    g = genre.lower()
    if re.search(r"house|techno|trance|electro|dance|drum|bass|dubstep|edm|garage", g):
        return "electronic"
    if re.search(r"bolly|hindi", g):
        return "bollywood"
    if "punjabi" in g:
        return "punjabi"
    # the DJ practice folders carry no usable genre tag ("Music"): dance tempo -> electronic
    if {"practice", "how to dj songs"} & set(folders):
        return "electronic" if 110 <= bpm <= 180 else "other"
    return "electronic" if 110 <= bpm <= 180 and vocal_share < 0.5 else "other"


def clean_name(text: str) -> str:
    text = re.sub(r"\s*[\(\[][^)\]]*\.(com|in|net|io|org)[^)\]]*[\)\]]", "", text or "", flags=re.I)
    text = re.sub(r"\s*-\s*Topic$", "", text)
    text = re.sub(r"-\d{6,}$", "", text)
    text = re.sub(r"\s*-\s*PagalNew.*$|\s*\d{2,3}\s*Kbps", "", text, flags=re.I)
    text = text.replace("_", " ").strip()
    return "" if text.lower() in ("free download", "various", "unknown artist") else text


def read_tags(path: Path) -> dict:
    out = {}
    try:
        import mutagen
        f = mutagen.File(path, easy=True)
        for key in ("title", "artist", "genre", "date", "language"):
            value = f.get(key) if f is not None and f.tags is not None else None
            if value:
                out[key] = str(value[0])
    except Exception:
        pass
    return out


def names(path: Path, tags: dict, library: dict) -> tuple[str, str]:
    """File tags, then the Mixxx library's title/artist, then the filename."""
    title = clean_name(tags.get("title") or library.get("title") or "")
    artist = clean_name(tags.get("artist") or library.get("artist") or "")
    if not title:
        stem = clean_name(path.stem)
        parts = stem.split(" - ", 1)
        title = clean_name(parts[0])
        artist = artist or (clean_name(parts[1]) if len(parts) > 1 else "")
    return title, artist


def decoder_offset(info: dict, duration: float, mixxx: dict | None) -> tuple[float, str]:
    """Mixxx (MAD) keeps the MP3 encoder+decoder delay that ffmpeg trims; the trimmed
    amount is the stream start_time. Confirmed per file by Mixxx's duration when known."""
    if info["codec"] != "mp3" or info["start_time"] <= 0:
        return 0.0, "none_needed"
    if not mixxx or not mixxx.get("duration_s"):
        return info["start_time"], "start_time"
    extra = mixxx["duration_s"] - duration
    if info["start_time"] - 0.002 <= extra <= info["start_time"] + 0.06:
        return info["start_time"], "start_time+duration"
    if abs(extra) < 0.002:
        return 0.0, "durations_equal"
    return 0.0, "unclear"


def compare_grid(beats: np.ndarray, offset: float, bpm: float, mixxx: dict,
                 reliable: bool = True) -> list[str]:
    """How the Mixxx grid (which sync runs on) sits against the detected beats."""
    ratio = mixxx["bpm"] / bpm
    relation = next((name for name, r in (("equal", 1), ("double", 2), ("half", 0.5))
                     if abs(ratio / r - 1) < 0.03), "other")
    tags = [f"mixxx_bpm:{relation}"]
    if mixxx.get("first_beat_s") is None or relation == "other":
        return tags
    period = max(60.0 / mixxx["bpm"], 0.0) if relation != "double" else 120.0 / mixxx["bpm"]
    step = 60.0 / mixxx["bpm"] if relation == "half" else period
    res = beats + offset - mixxx["first_beat_s"]
    res = res - step * np.round(res / step)
    # unwrap so a slow drift shows as a slope instead of a jump
    res = np.unwrap(res, period=step)
    smooth = dsp.running_median(res, dsp.DRIFT_WINDOW)
    phase = float(np.median(smooth))
    drift = float(np.max(np.abs(smooth - phase)))
    phase -= step * round(phase / step)
    tags.append(f"mixxx_grid_phase_ms:{phase * 1000:+.0f}")
    tags.append(f"mixxx_grid_phase_beats:{phase / step:+.2f}")
    if relation == "equal" and abs(phase) > 0.3 * step and reliable:
        tags.append("mixxx_grid_offbeat")       # Mixxx sync would land half a beat off
    tags.append(f"mixxx_grid_drift_ms:{drift * 1000:.0f}")
    return tags


def analyse(path: Path, content_hash: str, raw: dict, mixxx: dict | None) -> tuple[TrackFeatures, dict]:
    """One track, everything except library-wide normalisation. Returns (features, raw energy)."""
    duration = float(raw["duration_s"])
    beats = np.asarray(raw["beats"], float)
    grid = dsp.fit_grid(beats)
    tags: list[str] = []
    factor = dsp.octave_factor(grid["bpm"], (mixxx or {}).get("bpm")) if grid else 1.0
    if factor != 1.0:
        changed = dsp.change_octave(beats, raw["downbeats"], grid, factor)
        regrid = dsp.fit_grid(changed)
        if regrid:
            tags.append(f"beat_octave:{'halved' if factor < 1 else 'doubled'}_to_mixxx")
            tags.append(f"model_bpm:{grid['bpm']:.1f}")
            beats, grid = changed, regrid
    if grid is None:
        beats = beats if len(beats) else np.arange(0, duration, 0.5)
        grid = {"period": 0.5, "t0": 0.0, "bpm": 120.0, "drift_ms": 999.0, "reliable": False,
                "raw_max_ms": 999.0, "outlier_share": 1.0,
                "index": np.round(beats / 0.5).astype(int)}
        tags.append("no_beats")
    sung_folders = {"bollywood", "punjabi", "romantic pop"}
    machine_made = not sung_folders & {p.lower() for p in path.parts[:-1]}
    starts, bpb, irregular = dsp.regular_bars(beats, raw["downbeats"], grid, duration, machine_made)
    if not starts:
        starts, tags = [0.0], tags + ["no_bars"]
    beat_s, bar_s = grid["period"], grid["period"] * bpb

    segments = dsp.vocal_segments(raw["vocal_ms"], extract.ENV_HOP_S)
    vocal = np.array(dsp.bar_vocal_fraction(segments, starts, duration, bar_s))
    bar_ms = dsp.bar_mean(np.asarray(raw["ms"], float), FEAT_HOP_S, starts, duration)
    bar_low = dsp.bar_mean(np.asarray(raw["ms_low"], float), FEAT_HOP_S, starts, duration)
    feats = np.concatenate([
        dsp.bar_mean(np.asarray(raw["mfcc"], float), FEAT_HOP_S, starts, duration)[1:],
        dsp.bar_mean(np.asarray(raw["chroma"], float), FEAT_HOP_S, starts, duration)])
    db = 10 * np.log10(bar_ms + 1e-10)
    rel = np.clip((db - np.percentile(db, 5)) / max(np.percentile(db, 95) - np.percentile(db, 5), 1), 0, 1)

    info = raw["probe"]
    meta = read_tags(path)
    title, artist = names(path, meta, mixxx or {})
    vocal_share = float(np.mean(vocal > VOCAL_BAR))
    category = category_of(path, meta.get("genre", ""), vocal_share, grid["bpm"])
    sung = sum(e - s for s, e in segments) / duration
    if sung < 0.03:
        language = "instrumental"
    else:
        tag_lang = meta.get("language", "").lower()[:3]
        language = {"hin": "hindi", "pan": "punjabi", "pun": "punjabi", "eng": "english"}.get(
            tag_lang) or {"bollywood": "hindi", "punjabi": "punjabi"}.get(category, "english")

    anchor = dsp.anchor_bar(bar_ms)
    phrases = dsp.phrase_starts(starts, anchor, segments, beat_s,
                                category in ("bollywood", "punjabi"))
    bounds = dsp.section_boundaries(feats, rel, vocal, anchor)
    labelled = dsp.label_sections(bounds, feats, rel, vocal)
    edges = starts + [duration]

    # beat-only intro/outro: bars without vocals, over the stretch that actually has beats
    has_vocal = vocal > VOCAL_BAR
    beat_end = min(duration, float(beats[-1]) + beat_s)
    voiced = np.flatnonzero(has_vocal)
    first_vocal = segments[0][0] if segments else None
    last_vocal = segments[-1][1] if segments else None
    if len(voiced) == 0:
        intro = outro = max(0.0, beat_end - starts[0])
    else:
        intro = max(0.0, starts[voiced[0]] - starts[0])
        after = voiced[-1] + 1
        outro = max(0.0, beat_end - starts[after]) if after < len(starts) else 0.0
    if first_vocal is not None and first_vocal < starts[0] + bar_s / 2:
        intro = 0.0

    mixxx = mixxx or {}
    offset, method = decoder_offset(info, duration, mixxx)
    tags.append(f"offset_method:{method}")
    if mixxx.get("bpm"):
        tags += compare_grid(beats, offset, grid["bpm"], mixxx, grid["reliable"])
    cam, key_name, conf, votes = dsp.key_consensus(np.asarray(raw["chroma"]), mixxx.get("key"))
    tags += [f"key_{k}:{v}" for k, v in votes.items() if v]
    year = re.match(r"(19|20)\d\d", meta.get("date", ""))
    if year:
        tags.append(f"era:{year.group(0)[:3]}0s")
    tags.append("remix" if re.search("remix", f"{path.stem} {title}", re.I) else "original")
    if category == "romantic_pop":
        tags.append("romantic")
    if grid["outlier_share"] > dsp.MAX_OUTLIER_SHARE:
        tags.append("bpm_uncertain")
    tags += [f"grid_drift_worst_ms:{grid.get('drift_worst_ms', grid['drift_ms']):.0f}",
             f"grid_raw_max_ms:{grid['raw_max_ms']:.0f}",
             f"beat_outlier_share:{grid['outlier_share']:.2f}",
             f"downbeat_irregular_share:{irregular:.2f}"]

    bpm = grid["bpm"]
    alternatives = [bpm * 2, bpm / 2] if bpm < 100 else [bpm / 2, bpm * 2]
    if mixxx.get("bpm") and abs(mixxx["bpm"] / alternatives[1] - 1) < 0.03:
        alternatives.reverse()

    sections = [Section(start_s=round(edges[a], 3), end_s=round(edges[b], 3), label=label,
                        energy=0.0, vocal=round(float(np.mean(vocal[a:b] > VOCAL_BAR)), 3))
                for a, b, label in labelled]
    features = TrackFeatures(
        schema=SCHEMA_VERSION, content_hash=content_hash, path=str(path), title=title,
        artist=artist, category=category, language=language, duration_s=round(duration, 4),
        bpm=round(bpm, 3), bpm_candidates=[round(x, 3) for x in [bpm, *alternatives]],
        beats_s=[round(float(x), 3) for x in beats],
        downbeats_s=[round(x, 3) for x in starts], beats_per_bar=bpb,
        grid_drift_ms=round(grid["drift_ms"], 1), grid_reliable=grid["reliable"],
        mixxx_bpm=mixxx.get("bpm"), mixxx_first_beat_s=mixxx.get("first_beat_s"),
        decoder_offset_s=round(offset, 6),
        phrase_starts_s=[round(x, 3) for x in phrases], sections=sections,
        key_camelot=cam, key_name=key_name, key_confidence=conf,
        lufs=round(float(raw["lufs"]), 2), bar_energy=[], bar_low_energy=[],
        bar_vocal=[round(float(x), 3) for x in vocal], energy_level=0,
        intro_beat_only_s=round(float(intro), 3), outro_beat_only_s=round(float(outro), 3),
        first_vocal_s=None if first_vocal is None else round(first_vocal, 3),
        last_vocal_s=None if last_vocal is None else round(last_vocal, 3),
        tags=tags,
        analysis_versions={"analysis": ANALYSIS_VERSION, "extract": raw["extract_version"],
                           "beat_this": f"{raw['beat_this']},dbn=False", "demucs": "htdemucs"})
    energy = {"db": db, "low_db": 10 * np.log10(bar_low + 1e-10),
              "overall": (float(raw["lufs"]), float(np.median(10 * np.log10(bar_low + 1e-10))),
                          float(raw["onset_rate"]), math.log(float(raw["centroid"]) + 1))}
    return features, energy


def normalise_library(items: list[tuple[TrackFeatures, dict]]) -> None:
    """Second pass: bar energies on a library-wide dB scale (2nd..98th percentile -> 0..1)
    and energy_level 1..10 from a loudness / bass / onset-rate / brightness composite."""
    if not items:
        return
    for name, field in (("db", "bar_energy"), ("low_db", "bar_low_energy")):
        every = np.concatenate([e[name] for _, e in items])
        lo, hi = np.percentile(every, [2, 98])
        for f, e in items:
            values = np.clip((e[name] - lo) / max(hi - lo, 1e-6), 0, 1)
            setattr(f, field, [round(float(v), 3) for v in values])
    table = np.array([e["overall"] for _, e in items])
    z = (table - table.mean(axis=0)) / (table.std(axis=0) + 1e-9)
    score = z @ np.array([0.4, 0.2, 0.25, 0.15])
    lo, hi = score.min(), score.max()
    for (f, _), s in zip(items, score):
        f.energy_level = 5 if hi - lo < 1e-9 else int(round(1 + 9 * (s - lo) / (hi - lo)))
        for section in f.sections:
            bars = [v for t, v in zip(f.downbeats_s, f.bar_energy)
                    if section.start_s - 1e-3 <= t < section.end_s - 1e-3]
            section.energy = round(float(np.mean(bars)), 3) if bars else 0.0


def fix_swapped_names(features: list[TrackFeatures]) -> None:
    """Uploads tagged 'title = uploader': one 'title' shared by different 'artists' is swapped."""
    by_title = defaultdict(list)
    for f in features:
        by_title[f.title.lower()].append(f)
    for group in by_title.values():
        if len(group) > 1 and len({f.artist.lower() for f in group}) == len(group) \
                and all(f.artist for f in group):
            for f in group:
                f.title, f.artist = f.artist, f.title


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, default=_plain))
    os.replace(tmp, path)


def _plain(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value))


def save_features(items: list[tuple[TrackFeatures, dict]], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for f, _ in items:
        write_json(folder / f"{f.content_hash}.json", asdict(f))


def load_features(folder: Path) -> list[TrackFeatures]:
    index = folder / "index.json"
    if not index.exists():
        return []
    out = []
    for h in sorted(set(json.loads(index.read_text()).values())):
        d = json.loads((folder / f"{h}.json").read_text())
        d["sections"] = [Section(**s) for s in d["sections"]]
        out.append(TrackFeatures(**d))
    return sorted(out, key=lambda f: f.path)
