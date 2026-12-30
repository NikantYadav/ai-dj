import pytest

from aidj.bridge import FakeMixxx, FakeTrack

A, B = "[Channel1]", "[Channel2]"


def rig(**kw):
    fake = FakeMixxx({"/a.mp3": FakeTrack(120, 120, 0.1), "/b.mp3": FakeTrack(100, 126, 0.37)},
                     **kw)
    fake.load_path(A, "/a.mp3")
    fake.load_path(B, "/b.mp3")
    fake.advance(0.5)
    return fake


def test_load_acks_before_the_track_arrives():
    fake, seen = FakeMixxx({"/a.mp3": FakeTrack()}), []
    fake.add_listener(lambda kind, data: seen.append(kind))
    fake.load_path(A, "/a.mp3")
    fake.advance(0.05)
    assert "load" in seen and not fake.state()[A].track_loaded
    fake.advance(0.5)
    assert fake.state()[A].track_loaded and fake.state()[A].duration == 240


@pytest.mark.parametrize("mode,loaded", [("err", False), ("silent", False), ("wrong", True)])
def test_load_failures(mode, loaded):
    fake = FakeMixxx({"/a.mp3": FakeTrack()})
    fake.fail_next_loads(1, mode)
    fake.load_path(A, "/a.mp3")
    fake.advance(1)
    assert fake.state()[A].track_loaded == loaded
    if loaded:
        assert fake.state()[A].duration == 100


def test_beat_distance_progression():
    fake = rig()
    fake.set(A, "play", 1)
    fake.advance(0.1)                            # first beat at 0.1 s
    assert fake.state()[A].beat_distance == pytest.approx(0.0, abs=1e-6)
    fake.advance(0.125)                          # a quarter beat at 120 BPM
    assert fake.state()[A].beat_distance == pytest.approx(0.25)
    assert fake.state()[A].playposition == pytest.approx(0.225 / 120)


def test_quantized_start_aligns_phase():
    fake = rig()
    fake.set(A, "play", 1)
    fake.advance(7.31)
    fake.set(B, "sync_enabled", 1)
    fake.seek_seconds(B, 8.0)
    fake.set(B, "play", 1)
    s = fake.state()
    assert s[B].bpm == pytest.approx(120) and s[B].file_bpm == 126
    assert s[B].beat_distance == pytest.approx(s[A].beat_distance, abs=1e-6)
    fake.advance(10)
    s = fake.state()
    assert s[B].beat_distance == pytest.approx(s[A].beat_distance, abs=1e-6)
    fake.set(A, "rate", 0.2)                     # synced deck follows the leader
    assert fake.state()[B].bpm == pytest.approx(fake.state()[A].bpm)


def test_unquantized_start_keeps_position():
    fake = rig()
    fake.set(A, "play", 1)
    fake.advance(0.33)
    fake.set(B, "quantize", 0)
    fake.set(B, "play", 1)
    assert fake.state()[B].playposition == 0.0


def test_ramps_and_vu():
    fake, done = rig(), []
    fake.add_listener(lambda k, d: done.append(d) if d.get("command") == "ramp_done" else None)
    fake.set(A, "play", 1)
    fake.ramp(A, "volume", 0.0, 1000)
    fake.ramp(A, "eq_low", 0.0, 500)
    fake.advance(0.5)
    assert fake.state()[A].volume == pytest.approx(0.5)
    assert fake.state()[A].vu == pytest.approx(0.4)
    assert fake.value(A, "eq_low") == 0.0
    fake.advance(0.6)
    assert fake.state()[A].volume == 0 and fake.main_vu() == 0
    assert len(done) == 2
    fake.ramp(A, "volume", 1.0, 1000)
    fake.advance(0.2)
    fake.set(A, "volume", 0.3)                   # cancels the ramp
    fake.advance(2)
    assert fake.state()[A].volume == 0.3


def scenario(step, total=20.0):
    fake = rig()
    events = []
    fake.add_listener(lambda k, d: events.append((k, d.get("key"), d.get("value"))))
    fake.set(A, "play", 1)
    fake.ramp(A, "rate", 0.5, 3000)
    fake.ramp(A, "volume", 0.0, 7000)
    start = fake.now
    for _ in range(round(total / step)):
        fake.advance(step)
    assert fake.now == pytest.approx(start + total)
    s = fake.state()[A]
    return (s.playposition, s.beat_distance, s.volume, s.bpm), events


def test_results_do_not_depend_on_step_size():
    coarse, events_coarse = scenario(20.0)
    fine, events_fine = scenario(0.01)
    assert coarse == pytest.approx(fine, abs=1e-6)
    assert events_coarse == events_fine


def test_loop_and_track_end():
    fake = rig()
    fake.set(A, "play", 1)
    fake.advance(1.0)
    fake.trigger(A, "beatloop_4_activate")       # 2 s loop from the previous beat
    assert fake.state()[A].loop_enabled
    fake.advance(20)
    assert fake.state()[A].playposition * 120 < 3.0
    fake.trigger(A, "reloop_toggle")
    fake.advance(200)
    s = fake.state()[A]
    assert not s.play and s.playposition == 1.0 and not s.loop_enabled


def test_disconnect_underruns_and_unpatched():
    fake = rig()
    fake.set_connected(False)
    fake.set(A, "play", 1)
    assert not fake.connected() and not fake.state()[A].play
    fake.inject_underrun(2)
    assert fake.underruns() == 2 and FakeMixxx(underruns=None).underruns() is None
    with pytest.raises(NotImplementedError):
        FakeMixxx(load_track=False).load_path(A, "/a.mp3")
    with pytest.raises(KeyError):
        fake.set(A, "nope", 1)


def test_synced_decks_move_together():
    fake = rig()
    for deck in (A, B):
        fake.set(deck, "sync_enabled", 1)
        fake.set(deck, "play", 1)
    before = fake.state()[B].bpm
    fake.set(A, "rate", 0.3)
    s = fake.state()
    assert s[A].bpm == pytest.approx(s[B].bpm) and s[B].bpm != pytest.approx(before)


@pytest.mark.parametrize("rate_dir", [-1, 1])
def test_rate_direction(rate_dir):
    fake = rig(rate_dir=rate_dir)
    fake.set(A, "rate", 0.5)
    assert fake.state()[A].bpm == pytest.approx(120 * (1 + rate_dir * 0.05))


def test_replacing_and_ejecting_like_mixxx():
    fake, seen = rig(), []
    fake.add_listener(lambda k, d: seen.append((d.get("group"), d.get("key"), d.get("value"))))
    fake.set(A, "play", 1)
    fake.load_path(A, "/b.mp3")
    assert not fake.state()[A].play and fake.state()[A].track_loaded
    fake.advance(1)
    assert fake.state()[A].duration == 100
    assert (A, "track_loaded", 0.0) not in seen
    fake.trigger(A, "eject")
    assert not fake.state()[A].track_loaded
    fake.trigger(A, "eject")                      # empty deck: brings the track back
    assert fake.state()[A].track_loaded and fake.deck_path(A) == "/b.mp3"
