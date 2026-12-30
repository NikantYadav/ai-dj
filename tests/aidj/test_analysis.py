"""Analysis pipeline tests on synthetic audio. Run with .venv-analysis/bin/python -m pytest."""
import json
from dataclasses import asdict
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("librosa")
pytest.importorskip("pyloudnorm")

from aidj.contracts import Section, TrackFeatures  # noqa: E402
from aidj.analysis import derive, dsp, extract, mixxxdb  # noqa: E402

SR = extract.SR
BPM = 120.0
BEAT = 60.0 / BPM


@pytest.fixture(autouse=True)
def _tmp_data(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path / "data"))


def click_track(seconds=40.0, start=0.5):
    """Clicks at 120 BPM, a louder low thump on every downbeat (4/4)."""
    audio = np.zeros(int(seconds * SR), np.float32)
    t = np.arange(int(0.08 * SR)) / SR
    beats = np.arange(start, seconds - 0.2, BEAT)
    for i, b in enumerate(beats):
        strong = i % 4 == 0
        hit = np.exp(-t * 60) * np.sin(2 * np.pi * (1000 if strong else 2000) * t) * (0.9 if strong else 0.4)
        if strong:
            hit = hit + np.exp(-t * 30) * np.sin(2 * np.pi * 60 * t) * 0.9
        a = int(b * SR)
        audio[a:a + len(t)] += hit[: len(audio) - a].astype(np.float32)
    return np.stack([audio, audio], axis=1), beats


def vocal_band(seconds, spans, level=0.1):
    """A synthetic 'vocal stem': a 440 Hz tone inside the given spans, silence elsewhere."""
    stem = np.zeros(int(seconds * SR), np.float32)
    for a, b in spans:
        t = np.arange(int((b - a) * SR)) / SR
        stem[int(a * SR):int(a * SR) + len(t)] = level * np.sin(2 * np.pi * 440 * t)
    return stem


def raw_for(audio, beats, stem):
    mix = extract.mix_features(audio)
    return {**mix, "beats": beats, "downbeats": beats[::4],
            "vocal_ms": extract.mean_square_frames(stem, SR, extract.ENV_HOP_S, extract.ENV_WIN_S),
            "probe": {"codec": "pcm_s16le", "start_time": 0.0, "tags": {}},
            "extract_version": "1", "beat_this": "final0"}


def test_grid_fit_tolerates_jitter_and_missed_beats():
    rng = np.random.default_rng(1)
    beats = 0.3 + BEAT * np.arange(400) + rng.uniform(-0.01, 0.01, 400)
    beats = np.delete(np.round(beats * 50) / 50, [50, 51, 52, 200])
    grid = dsp.fit_grid(beats)
    assert grid["bpm"] == pytest.approx(BPM, abs=0.02)
    assert grid["reliable"] and grid["drift_ms"] < 15


def test_grid_fit_flags_tempo_drift_but_not_a_short_bad_passage():
    n = np.arange(400)
    assert not dsp.fit_grid(np.cumsum(np.linspace(0.49, 0.51, 400)))["reliable"]
    beats = 0.3 + BEAT * n
    beats[200:212] += 0.04          # 3% of beats
    grid = dsp.fit_grid(beats)
    assert grid["reliable"] and grid["drift_worst_ms"] > 25


def test_half_beat_slips_do_not_tilt_the_grid():
    beats = 0.3 + BEAT * np.arange(300)
    beats[100:110] += BEAT / 2                                   # model loses the phase
    beats = np.sort(np.append(beats, beats[200:206] + BEAT / 2))  # and inserts half beats
    grid = dsp.fit_grid(beats)
    assert grid["bpm"] == pytest.approx(BPM, abs=0.02)
    assert grid["reliable"] and grid["drift_ms"] < 5
    starts = dsp.regular_bars(beats, beats[:96:4], grid, 151.0, one_phase=True)[0]
    assert np.allclose(np.diff(starts), 4 * BEAT, atol=0.01)


def test_octave_follows_mixxx():
    beats = 1.0 + 0.3 * np.arange(200)
    grid = dsp.fit_grid(beats)
    assert dsp.octave_factor(grid["bpm"], 101.0) == 0.5
    assert dsp.octave_factor(grid["bpm"], 200.0) == 1.0
    half = dsp.change_octave(beats, beats[1::8], grid, 0.5)
    assert dsp.fit_grid(half)["bpm"] == pytest.approx(100.0, abs=0.1)
    assert half[0] == pytest.approx(beats[1])


def test_three_meter_only_when_consistent():
    beats = BEAT * np.arange(240)
    grid = dsp.fit_grid(beats)
    assert dsp.regular_bars(beats, beats[::3], grid, 120.0)[1] == 3
    mixed = beats[np.cumsum([3, 4, 3, 2, 3, 4, 5, 3] * 8)]
    assert dsp.regular_bars(beats, mixed, grid, 120.0)[1] == 4


def test_bars_repair_missed_and_doubled_downbeats():
    beats = 0.5 + BEAT * np.arange(128)
    downs = np.delete(beats[::4], [3, 4, 10])
    downs = np.sort(np.append(downs, beats[50]))
    starts, bpb, _ = dsp.regular_bars(beats, downs, dsp.fit_grid(beats), float(beats[-1] + BEAT))
    assert bpb == 4
    assert np.allclose(starts, beats[::4])


def test_vocal_activity_threshold_and_minimum_length():
    stem = vocal_band(20.0, [(2.0, 6.0), (10.0, 10.2)])
    stem += vocal_band(20.0, [(14.0, 18.0)], level=0.001)          # -63 dBFS: absent
    env = extract.mean_square_frames(stem, SR, extract.ENV_HOP_S, extract.ENV_WIN_S)
    segments = dsp.vocal_segments(env)
    assert len(segments) == 1
    assert segments[0] == pytest.approx((2.0, 6.0), abs=0.05)
    fractions = dsp.bar_vocal_fraction(segments, [0.0, 2.0, 4.0, 6.0], 8.0, 2.0)
    assert fractions == pytest.approx([0, 1, 1, 0], abs=0.05)


def test_keys_and_beatgrid_decoding():
    assert dsp.camelot(dsp.parse_key("Am")) == "8A"
    assert dsp.camelot(dsp.parse_key("C")) == "8B"
    assert dsp.camelot(dsp.parse_key("C#m")) == "12A"
    blob = bytes.fromhex("0A09090000000000005F40120408DDF501")
    assert mixxxdb.decode_beatgrid(blob) == (124.0, 31453)


def test_features_normalisation_and_json_round_trip(tmp_path):
    audio, beats = click_track()
    stem = vocal_band(40.0, [(8.5, 24.5)])
    items = []
    for name, gain in (("loud", 1.0), ("quiet", 0.1)):
        path = tmp_path / "bollywood" / f"{name}.wav"
        raw = raw_for(audio * gain, beats, stem)
        items.append(derive.analyse(path, ("a" if gain == 1 else "b") * 40, raw, None))
    derive.normalise_library(items)
    loud, quiet = items[0][0], items[1][0]
    assert loud.bpm == pytest.approx(BPM, abs=0.05) and loud.grid_reliable
    assert loud.downbeats_s[0] == pytest.approx(0.5, abs=0.01)
    assert len(loud.bar_energy) == len(loud.bar_vocal) == len(loud.downbeats_s) == len(loud.bar_low_energy)
    assert np.mean(loud.bar_energy) > np.mean(quiet.bar_energy)
    assert loud.energy_level > quiet.energy_level
    assert all(0 <= v <= 1 for v in loud.bar_energy + quiet.bar_energy)
    assert loud.category == "bollywood" and loud.language == "hindi"
    assert loud.intro_beat_only_s == pytest.approx(8.0, abs=0.1)
    assert loud.first_vocal_s == pytest.approx(8.5, abs=0.05)

    folder = tmp_path / "data" / "features"
    derive.save_features(items, folder)
    derive.write_json(folder / "index.json", {f.path: f.content_hash for f, _ in items})
    data = json.loads((folder / f"{loud.content_hash}.json").read_text())
    data["sections"] = [Section(**s) for s in data["sections"]]
    assert asdict(TrackFeatures(**data)) == asdict(loud)
    assert len(derive.load_features(folder)) == 2


def test_beat_this_on_click_track():
    pytest.importorskip("beat_this")
    torch = pytest.importorskip("torch")
    name = "final0" if torch.cuda.is_available() else "small0"
    if not (Path(torch.hub.get_dir()) / "checkpoints" / f"beat_this-{name}.ckpt").exists():
        pytest.skip("Beat This! weights not downloaded")
    audio, beats = click_track()
    found, downbeats = extract.Models().beats(audio.mean(axis=1))
    grid = dsp.fit_grid(found)
    assert grid["bpm"] == pytest.approx(BPM, abs=0.5) and grid["reliable"]
    assert np.median([np.min(np.abs(beats - d)) for d in downbeats]) < 0.05
    assert np.median([np.min(np.abs(beats[::4] - d)) for d in downbeats]) < 0.05
