"""Soak: 20 simulated tracks, random load failures (err / silent / wrong), stale snapshots."""
import random
import time

import pytest

from aidj.conductor.config import ConductorConfig
from aidj.conductor.sim import make_conductor, make_plan, run, summarize
from cond_util import SECTIONS, Truth, Watcher, make_tracks, step_errors_ms


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    return tmp_path


def soak(seed: int, n_set: int = 20, p_fail: float = 0.15, lag: bool = True):
    rng = random.Random(seed)
    tracks = make_tracks(n_set + 8, bpm=112, spread=9.0, first_beat_s=0.4, offset_s=0.02, energy=5, seed=seed)
    for i, t in enumerate(tracks):
        t.energy_level = 3 + (i * 5) % 7
        t.category = ["bollywood", "punjabi", "romantic_pop", "electronic"][i % 4]
    plan = make_plan(tracks[:n_set])
    cond, bridge, fake, audit = make_conductor(tracks, plan, lag=lag, config=ConductorConfig(echo="off"))
    truth, watch = Truth(fake), Watcher(cond)
    orig = fake.load_path                                  # (already wrapped by the audit)
    modes = ["err", "silent", "wrong"]

    def flaky(deck, path):
        if rng.random() < p_fail:
            fake.fail_next_loads(1, rng.choice(modes))
        orig(deck, path)
    fake.load_path = flaky
    t0 = time.time()
    run(cond, bridge, n_set * 130 + 600, audit=audit, on_step=watch,
        until=lambda: cond.phase in ("done", "failed"))
    return cond, bridge, fake, audit, truth, watch, time.time() - t0


@pytest.mark.parametrize("seed", [1, 2])
def test_20_track_soak_with_random_load_failures(seed):
    cond, bridge, fake, audit, truth, watch, wall = soak(seed)
    s = summarize(cond.log)
    print(f"\nsoak seed={seed}: sim {bridge.now/60:.1f} min in {wall:.1f}s wall; transitions "
          f"{[t[0] for t in s['transitions']].count('planned')} planned / "
          f"{sum(1 for t in s['transitions'] if t[0] != 'planned')} fallback; load_fail "
          f"{s['counts'].get('load_fail', 0)}; fallbacks {s['fallbacks']}; longest silence "
          f"{audit.longest_silence_s:.3f}s; max step error {s['max_step_error_ms']:.1f} ms")
    assert cond.phase == "done", (cond.phase, cond.log.tail(10))
    assert cond.errors == 0
    assert audit.longest_silence_s <= 1.5, audit.silences            # zero silences longer than 1.5 s
    assert not audit.silences or max(d for _, d in audit.silences) <= 1.5
    assert not audit.wrong_plays                                      # zero wrong-track plays
    assert not audit.loads_while_playing
    assert s["counts"].get("load_fail", 0) >= 5                      # the failures really happened
    assert not cond.log.of("silence")                                 # and the watchdog never had to fire
    assert cond.log.counts.get("error", 0) == 0, cond.log.of("error")[:3]
    assert len(cond.played) + 1 == 20 or len(audit.paths_played) >= 17   # fallbacks may skip a planned track
    # every played path was something the conductor intended to play, in a sane count
    known = {t.path for t in cond.pool}
    assert set(audit.paths_played) <= known
    errs = step_errors_ms(watch.execs, truth)
    assert errs and max(abs(e[2]) for e in errs) < 25.0, max(errs, key=lambda e: abs(e[2]))
    assert fake.underruns() == 0
