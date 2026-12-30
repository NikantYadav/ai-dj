"""Pure DSP on the raw arrays: beat grid, bars, vocal activity, phrases, sections, key."""
from __future__ import annotations

from typing import Optional

import numpy as np

DRIFT_LIMIT_MS = 20.0
MAX_OUTLIER_SHARE = 0.10
IGNORE_SHARE = 0.05       # worst beats left out of the robust drift
THREE_METER_SHARE = 0.7
STEADY_CONCENTRATION = 0.7
DRIFT_WINDOW = 8          # beats each side of the running median


def running_median(x: np.ndarray, half: int) -> np.ndarray:
    return np.array([np.median(x[max(0, i - half): i + half + 1]) for i in range(len(x))])


def best_period(beats: np.ndarray, guess: float) -> tuple[float, float, float]:
    """Constant period near guess that best lines the beats up (circular statistics).
    Unlike counting beat to beat it cannot slip when the model inserts half beats or
    loses the phase for a passage. Returns (period, time of beat 0, concentration 0..1)."""
    span = beats[-1] - beats[0]
    step = 0.01 * guess / max(span / guess, 1)          # < 0.01 beat error over the track
    periods = np.arange(guess * 0.98, guess * 1.02, step)
    vectors = np.array([np.exp(2j * np.pi * (beats - beats[0]) / p).mean() for p in periods])
    i = int(np.argmax(np.abs(vectors)))
    t0 = beats[0] + np.angle(vectors[i]) / (2 * np.pi) * periods[i]
    return float(periods[i]), float(t0), float(np.abs(vectors[i]))


def fit_grid(beats: np.ndarray) -> Optional[dict]:
    """Constant-tempo fit that tolerates missed and extra beats.

    Residuals are smoothed with a 17-beat running median (hides the model's 20 ms frame
    quantisation and single bad beats). drift_ms is the 95th percentile of its magnitude,
    so up to 5% of beats (an alaap, a breakdown) cannot fail a track on their own;
    drift_worst_ms is its maximum and raw_max_ms the largest single-beat residual.
    """
    beats = np.asarray(beats, float)
    if len(beats) < 8:
        return None
    step = float(np.median(np.diff(beats)))
    span = min(16, len(beats) // 2)
    d = beats[span:] - beats[:-span]
    n = np.round(d / step)
    ok = (n >= span - 1) & (n <= span + 1)
    period = float(np.median(d[ok] / n[ok])) if ok.any() else step

    best, t0, concentration = best_period(beats, period)
    steady = concentration >= STEADY_CONCENTRATION
    if steady:
        index = np.round((beats - t0) / best).astype(int)
        index -= index[0]
    else:                               # tempo really moves: count from beat to beat
        index = np.zeros(len(beats), int)
        last_t, last_k = beats[0], 0
        for i in range(1, len(beats)):
            jump = int(round((beats[i] - last_t) / period))
            index[i] = last_k + jump
            if jump >= 1:
                last_t, last_k = beats[i], index[i]

    def solve(k: np.ndarray):
        mask = np.ones(len(beats), bool)
        for _ in range(4):
            slope, intercept = np.polyfit(k[mask], beats[mask], 1)
            res = beats - (intercept + slope * k)
            mask = np.abs(res - np.median(res[mask])) < max(0.04, 2.5 * np.std(res[mask]))
            if mask.sum() < 8:
                mask[:] = True
                break
        return slope, intercept

    slope, intercept = solve(index)
    res = beats - (intercept + slope * index)
    smooth = running_median(res, DRIFT_WINDOW)
    outliers = float(np.mean(np.abs(res - smooth) > 0.05))
    drift = float(np.quantile(np.abs(smooth), 1 - IGNORE_SHARE) * 1000)
    worst = float(np.max(np.abs(smooth)) * 1000)
    return {"steady": steady, "period": float(slope), "t0": float(intercept), "index": index,
            "bpm": float(60.0 / slope), "drift_ms": drift, "drift_worst_ms": worst,
            "raw_max_ms": float(np.max(np.abs(res)) * 1000), "outlier_share": outliers,
            "reliable": bool(drift <= DRIFT_LIMIT_MS and outliers <= MAX_OUTLIER_SHARE)}


def octave_factor(bpm: float, mixxx_bpm: Optional[float], tolerance: float = 0.05) -> float:
    """0.5 or 2 when the model's beat level is double or half of Mixxx's, else 1."""
    if mixxx_bpm:
        for factor in (0.5, 2.0):
            if abs(bpm * factor / mixxx_bpm - 1) <= tolerance:
                return factor
    return 1.0


def change_octave(beats: np.ndarray, downbeats: np.ndarray, grid: dict, factor: float) -> np.ndarray:
    """Halve (keep every other beat, the parity holding most downbeats) or double (add
    midpoints) the beat level."""
    beats = np.asarray(beats, float)
    if factor == 2.0:
        gaps = np.diff(beats)
        mids = (beats[:-1] + gaps / 2)[gaps < 1.5 * grid["period"]]
        return np.sort(np.concatenate([beats, mids]))
    index, first = np.unique(grid["index"], return_index=True)
    kept = beats[first]
    parity = 0
    if len(downbeats):
        nearest = np.abs(kept[None, :] - np.asarray(downbeats)[:, None]).argmin(axis=1)
        parity = int(np.bincount(index[nearest] % 2, minlength=2).argmax())
    return kept[index % 2 == parity]


def regular_bars(beats: np.ndarray, downbeats: np.ndarray, grid: dict, duration: float,
                 one_phase: bool = False):
    """Turn noisy downbeats into a regular bar list in beat-index space.

    beats_per_bar = most common downbeat spacing; the bar phase is the local majority over
    +-8 detected downbeats, so sporadic misses/doubles are dropped but a real phase shift
    is followed, unless one_phase (machine-made 4/4) asks for the global majority.
    Returns (bar_start_times, beats_per_bar, share_of_irregular_downbeats).
    """
    beats = np.asarray(beats, float)
    index = grid["index"]
    if len(downbeats) == 0:
        downbeats = beats[::4]
    pos = np.clip(np.searchsorted(beats, downbeats), 1, len(beats) - 1)
    pos = np.where(np.abs(beats[pos - 1] - downbeats) <= np.abs(beats[pos] - downbeats), pos - 1, pos)
    down_k = np.unique(index[pos])
    gaps = np.diff(down_k)
    gaps = gaps[(gaps >= 2) & (gaps <= 8)]
    # 4 unless the downbeat spacing is strongly and consistently 3 (or 6): dadra / 6-8
    all_gaps = np.diff(down_k)
    three = float(np.mean((all_gaps == 3) | (all_gaps == 6))) if len(all_gaps) else 0.0
    bpb = 3 if three >= THREE_METER_SHARE else 4
    irregular = float(np.mean(np.diff(down_k) != bpb)) if len(down_k) > 1 else 1.0

    phase = np.array([np.bincount(down_k[max(0, i - 8): i + 9] % bpb, minlength=bpb).argmax()
                      for i in range(len(down_k))])
    if one_phase:
        phase = np.full(len(down_k), np.bincount(down_k % bpb, minlength=bpb).argmax())
    period = grid["period"]
    time_of: dict[int, float] = {}
    for k, t in zip(index.tolist(), beats.tolist()):
        # on a steady track a beat far off the line is a model slip, not a beat
        if not grid.get("steady") or abs(t - (grid["t0"] + period * k)) < 0.25 * period:
            time_of[k] = t
    k_end = int(np.floor((duration - grid["t0"]) / grid["period"]))
    starts: list[float] = []
    last_k = None
    for k in range(int(index[0]), max(int(index[-1]), k_end) + 1):
        near = int(np.clip(np.searchsorted(down_k, k), 0, len(down_k) - 1))
        if k % bpb != phase[near]:
            continue
        if last_k is not None and k - last_k < bpb:
            continue
        t = time_of.get(k, grid["t0"] + grid["period"] * k)
        if k > index[-1] and t + bpb * grid["period"] * 0.5 > duration:
            break
        if 0 <= t < duration and (not starts or t > starts[-1]):
            starts.append(float(t))
            last_k = k
    return starts, bpb, irregular


def vocal_segments(vocal_ms: np.ndarray, hop_s: float = 0.01, threshold_db: float = -40.0,
                   fill_gap_s: float = 0.3, min_len_s: float = 0.4) -> list[tuple[float, float]]:
    """Stretches of the vocal stem above threshold. Gaps shorter than fill_gap_s (syllable
    breaks) are joined first, then segments shorter than min_len_s are ignored."""
    active = 10 * np.log10(np.asarray(vocal_ms, float) + 1e-12) > threshold_db
    edges = np.flatnonzero(np.diff(np.concatenate([[0], active.astype(np.int8), [0]])))
    merged: list[list[float]] = []
    for a, b in zip(edges[::2] * hop_s, edges[1::2] * hop_s):
        if merged and a - merged[-1][1] < fill_gap_s:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(float(a), float(b)) for a, b in merged if b - a >= min_len_s]


def bar_edges(starts: list[float], duration: float) -> list[tuple[float, float]]:
    return list(zip(starts, starts[1:] + [duration]))


def bar_vocal_fraction(segments, starts: list[float], duration: float, bar_s: float) -> list[float]:
    out = []
    for a, b in bar_edges(starts, duration):
        b = min(b, a + 2 * bar_s)
        covered = sum(max(0.0, min(b, e) - max(a, s)) for s, e in segments)
        out.append(float(min(1.0, covered / max(b - a, 1e-6))))
    return out


def bar_mean(frames: np.ndarray, hop_s: float, starts: list[float], duration: float) -> np.ndarray:
    """Mean of frames (last axis = time) inside each bar."""
    n = frames.shape[-1]
    cols = []
    for a, b in bar_edges(starts, duration):
        i = min(int(a / hop_s), n - 1)
        j = max(i + 1, min(int(b / hop_s), n))
        cols.append(frames[..., i:j].mean(axis=-1))
    return np.stack(cols, axis=-1)


def anchor_bar(bar_ms: np.ndarray) -> int:
    """First strong downbeat: first bar with at least half the track's median bar RMS."""
    rms = np.sqrt(np.maximum(bar_ms, 0))
    strong = np.flatnonzero(rms >= 0.5 * np.median(rms))
    return int(strong[0]) if len(strong) else 0


def phrase_starts(starts: list[float], anchor: int, segments, beat_s: float,
                  add_vocal_ends: bool) -> list[float]:
    chosen = set(range(anchor % 8, len(starts), 8))
    if add_vocal_ends:
        for i, (_, end) in enumerate(segments):
            nxt = segments[i + 1][0] if i + 1 < len(segments) else float("inf")
            if nxt - end < 2 * beat_s:
                continue
            for j, t in enumerate(starts):
                if t - 2 * beat_s <= end <= t + beat_s:
                    # keep phrases at least 2 bars apart
                    if all(abs(j - c) >= 2 for c in chosen):
                        chosen.add(j)
                    break
    return [starts[j] for j in sorted(chosen)]


def _z(x: np.ndarray) -> np.ndarray:
    return (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-9)


def section_boundaries(bar_feats: np.ndarray, energy: np.ndarray, vocal: np.ndarray,
                       anchor: int, half: int = 4) -> list[int]:
    """Bar indices where sections start: checkerboard novelty on a bar self-similarity
    matrix plus energy and vocal changes. Peaks next to an 8-bar line snap onto it."""
    n = bar_feats.shape[1]
    if n < 2 * half:
        return [0]
    f = _z(bar_feats)
    f = f / (np.linalg.norm(f, axis=0, keepdims=True) + 1e-9)
    ssm = f.T @ f
    nov, de, dv = np.zeros(n), np.zeros(n), np.zeros(n)
    for i in range(2, n - 1):
        w = min(half, i, n - i)
        a, b = slice(i - w, i), slice(i, i + w)
        nov[i] = (ssm[a, a].mean() + ssm[b, b].mean()) / 2 - ssm[a, b].mean()
        de[i] = abs(energy[b].mean() - energy[a].mean())
        dv[i] = abs(vocal[b].mean() - vocal[a].mean())
    score = sum(x / (x.max() + 1e-9) * w for x, w in ((nov, 0.5), (de, 0.25), (dv, 0.25)))
    floor = score.mean() + 0.3 * score.std()
    peaks: list[int] = []
    for i in np.argsort(score)[::-1]:
        if score[i] < floor:
            break
        if all(abs(i - p) >= 4 for p in peaks) and 4 <= i <= n - 3:
            peaks.append(int(i))
    snapped = set()
    for p in peaks:
        off = (p - anchor) % 8
        if off == 1:
            p -= 1
        elif off == 7:
            p += 1
        snapped.add(p)
    return [0] + sorted(x for x in snapped if 0 < x < n)


def label_sections(bounds: list[int], bar_feats: np.ndarray, energy: np.ndarray,
                   vocal: np.ndarray) -> list[tuple[int, int, str]]:
    """Heuristic labels. energy is relative within the track (0..1)."""
    n = bar_feats.shape[1]
    spans = list(zip(bounds, bounds[1:] + [n]))
    f = _z(bar_feats)
    means = np.stack([f[:, a:b].mean(axis=1) for a, b in spans])
    means /= np.linalg.norm(means, axis=1, keepdims=True) + 1e-9
    sim = means @ means.T
    e = np.array([energy[a:b].mean() for a, b in spans])
    v = np.array([(vocal[a:b] > 0.2).mean() for a, b in spans])
    high = e >= np.median(e)
    out = []
    for i, (a, b) in enumerate(spans):
        repeated = any(j != i and sim[i, j] > 0.5 and high[j] for j in range(len(spans)))
        if i == 0 and v[i] < 0.25:
            label = "intro"
        elif i == len(spans) - 1 and v[i] < 0.25:
            label = "outro"
        elif v[i] < 0.2:
            label = "breakdown" if e[i] < 0.6 * np.median(e) or (not high[i] and e[i] < 0.5) \
                else "instrumental"
        elif high[i] and repeated:
            label = "chorus"
        elif not repeated and i > 0.6 * len(spans) and i < len(spans) - 1:
            label = "bridge"
        else:
            label = "verse"
        out.append((a, b, label))
    return out


# ------------------------------------------------------------------------------- key
NOTES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
PROFILES = {
    "krumhansl": ([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
                  [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]),
    "temperley": ([5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0],
                  [5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0]),
}
Key = tuple[int, str]     # (pitch class, "major"|"minor")


def estimate_key(chroma_mean: np.ndarray, profile: str) -> Key:
    major, minor = PROFILES[profile]
    best = max((float(np.corrcoef(chroma_mean, np.roll(p, pc))[0, 1]), pc, mode)
               for p, mode in ((major, "major"), (minor, "minor")) for pc in range(12))
    return best[1], best[2]


def parse_key(text: str) -> Optional[Key]:
    """Mixxx key_text such as 'Cm', 'Ebm', 'C#m', 'D'."""
    text = (text or "").strip().replace("\u266d", "b").replace("\u266f", "#")
    if not text:
        return None
    mode = "minor" if text.endswith("m") else "major"
    root = text[:-1] if text.endswith("m") else text
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}.get(root[:1].upper())
    if base is None:
        return None
    return (base + root.count("#") - root[1:].count("b")) % 12, mode


def camelot(key: Key) -> str:
    pc, mode = key
    major_pc = pc if mode == "major" else (pc + 3) % 12
    return f"{((major_pc * 7) + 7) % 12 + 1}{'B' if mode == 'major' else 'A'}"


def key_consensus(chroma: np.ndarray, mixxx_key: Optional[str]):
    """Majority of two profile estimators and Mixxx's key. Returns (camelot, name, conf, votes)."""
    mean = chroma.mean(axis=1)
    k, t = estimate_key(mean, "krumhansl"), estimate_key(mean, "temperley")
    m = parse_key(mixxx_key or "")
    if m is None:
        key, conf = k, 0.7 if k == t else 0.35
    elif k == t == m:
        key, conf = k, 1.0
    elif k == t:
        key, conf = k, 0.55
    elif m in (k, t):
        key, conf = m, 0.65
    else:
        key, conf = k, 0.2
    votes = {"krumhansl": camelot(k), "temperley": camelot(t), "mixxx": camelot(m) if m else None}
    return camelot(key), f"{NOTES[key[0]]} {key[1]}", conf, votes
