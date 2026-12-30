"""Expensive per-track stage: decode once, run Beat This! and Demucs, keep compact raw
arrays in <data_root>/analysis_cache/<hash>.npz. No stems or temp audio are written."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import numpy as np

SR = 44100
ENV_HOP_S = 0.01          # vocal envelope hop
ENV_WIN_S = 0.05
FEAT_SR = 22050
FEAT_HOP = 2048           # ~93 ms
MIN_FREE_MB = 2000
EXTRACT_VERSION = "1"


def probe(path: Path) -> dict:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-of", "json", "-select_streams",
                                   "a:0", "-show_streams", "-show_format", str(path)])
    d = json.loads(out)
    st = d["streams"][0]
    tags = {k.lower(): v for k, v in {**d["format"].get("tags", {}), **st.get("tags", {})}.items()}
    return {"codec": st.get("codec_name"), "sample_rate": int(st["sample_rate"]),
            "start_time": float(st.get("start_time") or 0.0), "tags": tags}


def decode(path: Path, sr: int = SR) -> np.ndarray:
    """(n, 2) float32. ffmpeg applies the MP3 gapless trim; see derive.decoder_offset."""
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map",
                                   "0:a:0", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"])
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def mean_square_frames(x: np.ndarray, sr: int, hop_s: float, win_s: float) -> np.ndarray:
    """Mean square per frame (frame i centred on i*hop_s). x is mono or (n, ch)."""
    p = x.astype(np.float64) ** 2
    if p.ndim == 2:
        p = p.mean(axis=1)
    cum = np.concatenate([[0.0], np.cumsum(p)])
    centres = (np.arange(int(np.ceil(len(p) / (hop_s * sr)))) * hop_s * sr).astype(np.int64)
    half = int(win_s * sr / 2)
    lo = np.clip(centres - half, 0, len(p))
    hi = np.clip(centres + half, 0, len(p))
    return ((cum[hi] - cum[lo]) / np.maximum(hi - lo, 1)).astype(np.float32)


def mix_features(audio: np.ndarray, sr: int = SR) -> dict:
    """Everything derived from the full mix (pure DSP)."""
    import librosa
    import pyloudnorm
    from scipy.signal import butter, sosfiltfilt

    lufs = float(pyloudnorm.Meter(sr).integrated_loudness(audio.astype(np.float64)))
    mono = audio.mean(axis=1)
    y = librosa.resample(mono, orig_sr=sr, target_sr=FEAT_SR, res_type="soxr_hq")
    low = sosfiltfilt(butter(4, 150, "lowpass", fs=FEAT_SR, output="sos"), y).astype(np.float32)
    hop_s = FEAT_HOP / FEAT_SR
    ms = mean_square_frames(y, FEAT_SR, hop_s, 2 * hop_s)
    ms_low = mean_square_frames(low, FEAT_SR, hop_s, 2 * hop_s)
    harm = librosa.effects.harmonic(y, margin=2.0)
    chroma = librosa.feature.chroma_cqt(y=harm, sr=FEAT_SR, hop_length=FEAT_HOP)
    mfcc = librosa.feature.mfcc(y=y, sr=FEAT_SR, n_mfcc=13, hop_length=FEAT_HOP)
    onset = librosa.onset.onset_strength(y=y, sr=FEAT_SR, hop_length=512)
    onsets = librosa.onset.onset_detect(onset_envelope=onset, sr=FEAT_SR, hop_length=512)
    centroid = librosa.feature.spectral_centroid(y=y, sr=FEAT_SR, hop_length=FEAT_HOP)
    return {"lufs": lufs, "duration_s": len(audio) / sr, "ms": ms, "ms_low": ms_low,
            "chroma": chroma.astype(np.float32), "mfcc": mfcc.astype(np.float32),
            "onset_rate": len(onsets) / (len(y) / FEAT_SR), "centroid": float(np.median(centroid))}


def available_mb() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 1 << 30


def wait_for_memory(need_mb: int = MIN_FREE_MB, timeout_s: int = 1800) -> None:
    deadline = time.time() + timeout_s
    while available_mb() < need_mb:
        if time.time() > deadline:
            raise MemoryError(f"less than {need_mb} MB available for {timeout_s}s")
        print(f"  waiting for memory ({available_mb()} MB available)", flush=True)
        time.sleep(60)


class Models:
    """The two approved local neural models, loaded lazily and kept for the whole run."""

    def __init__(self) -> None:
        import torch
        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self._beat = None
        self._demucs = None

    def beats(self, mono: np.ndarray, sr: int = SR):
        from beat_this.inference import Audio2Beats
        ckpt = "final0" if self.device == "cuda" else "small0"
        if self._beat is None:
            self._beat = Audio2Beats(checkpoint_path=ckpt, device=self.device, dbn=False)
        try:
            beats, downbeats = self._beat(mono, sr)
        except self.torch.cuda.OutOfMemoryError:
            self.torch.cuda.empty_cache()
            beats, downbeats = Audio2Beats(checkpoint_path="small0", device="cpu", dbn=False)(mono, sr)
        return np.asarray(beats, np.float64), np.asarray(downbeats, np.float64)

    def vocals(self, audio: np.ndarray) -> tuple[np.ndarray, str]:
        """Vocal stem (n, 2) from htdemucs, in memory. Returns (stem, device used)."""
        torch = self.torch
        from demucs.apply import apply_model
        from demucs.pretrained import get_model
        if self._demucs is None:
            # demucs 4.0.1 checkpoints are pickled classes (official, hash-checked URL);
            # torch >= 2.6 needs weights_only=False to read them.
            original = torch.load
            torch.load = lambda *a, **k: original(*a, **{**k, "weights_only": False})
            try:
                self._demucs = get_model("htdemucs")
            finally:
                torch.load = original
            self._demucs.eval()
        model = self._demucs
        x = torch.from_numpy(audio.T.copy())
        ref = x.mean(0)
        mean, std = ref.mean(), ref.std() + 1e-8
        x = (x - mean) / std

        def run(device: str):
            with torch.no_grad():
                return apply_model(model, x[None], device=device, split=True, segment=7,
                                   shifts=0, overlap=0.25)[0]

        device = self.device
        try:
            out = run(device)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            device = "cpu"
            out = run(device)
        stem = out[model.sources.index("vocals")] * std + mean
        result = stem.T.cpu().numpy().astype(np.float32)
        del out, stem
        if self.device == "cuda":
            torch.cuda.empty_cache()
        return result, device


def extract(path: Path, cache_file: Path, models: Models) -> dict:
    """Run the expensive stage for one track and write the cache. Returns timings."""
    t0 = time.time()
    info = probe(path)
    audio = decode(path)
    t = time.time()
    beats, downbeats = models.beats(audio.mean(axis=1))
    t_beat = time.time() - t
    wait_for_memory()
    t = time.time()
    stem, device = models.vocals(audio)
    t_demucs = time.time() - t
    vocal_ms = mean_square_frames(stem, SR, ENV_HOP_S, ENV_WIN_S)
    del stem
    mix = mix_features(audio)
    timings = {"beat_this_s": round(t_beat, 2), "demucs_s": round(t_demucs, 2),
               "total_s": round(time.time() - t0, 2), "demucs_device": device}
    meta = {"probe": info, "timings": timings, "extract_version": EXTRACT_VERSION,
            "beat_this": "final0" if models.device == "cuda" else "small0",
            "scalars": {k: mix.pop(k) for k in ("lufs", "duration_s", "onset_rate", "centroid")}}
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_file.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, beats=beats, downbeats=downbeats, vocal_ms=vocal_ms,
                        meta=np.array(json.dumps(meta)), **mix)
    tmp.replace(cache_file)
    return timings


def load_cache(cache_file: Path) -> dict:
    with np.load(cache_file, allow_pickle=False) as z:
        data = {k: z[k] for k in z.files if k != "meta"}
        meta = json.loads(str(z["meta"]))
    data.update(meta.pop("scalars"))
    data.update(meta)
    return data
