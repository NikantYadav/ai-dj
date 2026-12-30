"""MixxxBridge without ports."""
import pytest

from aidj.bridge import MixxxBridge, protocol as p


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def rig():
    clock, sent, records = Clock(), [], []
    bridge = MixxxBridge(open_ports=False, send=sent.append, clock=clock,
                         logger=lambda kind, data: records.append(kind))
    yield bridge, clock, sent, records
    bridge.close()


def feed(bridge, payload):
    bridge.feed(p.encode_sysex(payload))


def snapshot(mt, **values):
    deck = ",".join(str(values.get(k, "")) for k in p.SNAP_KEYS)
    empty = "," * (len(p.SNAP_KEYS) - 1)
    return (f"S1|{mt}|1:{deck}|2:{empty}", f"S2|{mt}|3:{empty}|4:{empty}|M:0.5,1|A:3")


def test_connect_snapshot_and_reconnect(rig):
    bridge, clock, sent, records = rig
    assert not bridge.connected() and bridge.underruns() is None
    feed(bridge, "H|1|1.0|A|load_track=1")
    bridge.flush()
    assert p.SYSEX_PROBE in sent and p.dump_state_command()[0] in sent
    assert bridge.connected() and bridge.connections == 1

    s1, s2 = snapshot(5, play=1, bpm=128, playposition=0.5, duration=200, vu_meter=0.3)
    feed(bridge, s1)
    assert not bridge.state()["[Channel1]"].play       # waits for the second half
    feed(bridge, s2)
    deck = bridge.state()["[Channel1]"]
    assert (deck.play, deck.bpm, deck.vu, deck.t) == (True, 128.0, 0.3, 100.0)
    assert bridge.main_vu() == 0.5 and bridge.underruns() == 3

    clock.t += 4.0
    assert not bridge.connected()
    feed(bridge, "H|2|1.0|A|load_track=1")             # short gap, same boot
    assert bridge.connections == 1
    feed(bridge, "H|3|1.0|B|load_track=1")             # quick Mixxx restart
    assert bridge.connections == 2 and not bridge.state()["[Channel1]"].play
    clock.t += 6.0
    feed(bridge, "H|4|1.0|B|load_track=1")
    assert bridge.connections == 3
    assert records.count("bridge_connect") == 3


def test_events_acks_and_capabilities(rig):
    bridge, *_ = rig
    seen = []
    bridge.add_listener(lambda kind, data: seen.append((kind, data)))
    feed(bridge, "H|1|1.0|A|load_track=1")
    feed(bridge, "E|2|[Channel2]|track_loaded|1")
    feed(bridge, "A|3|sysex_probe|")
    feed(bridge, "A|4|load_path|[Channel2]|ok|/a%20b.mp3")
    assert bridge.state()["[Channel2]"].track_loaded
    assert bridge.capabilities() == {"load_track": True, "sysex_in": True}
    assert ("load", {"deck": "[Channel2]", "status": "ok", "path": "/a b.mp3"}) in seen
    bridge.feed([0xF0, 0x7D, ord("?"), 0xF7])
    assert bridge.bad_frames == 1


def test_commands(rig):
    bridge, _, sent, _ = rig
    bridge.trigger("[Channel1]", "beatsync")
    bridge.load_path("[Channel1]", "/x.mp3")
    assert bridge.flush()
    expected = (p.set_command("[Channel1]", "beatsync", 1)
                + p.set_command("[Channel1]", "beatsync", 0))
    assert sent[:len(expected)] == expected
    assert sent[len(expected):] == p.path_command("[Channel1]", "/x.mp3")
    with pytest.raises(ValueError):
        bridge.load_path("[Channel1]", "relative.mp3")
    with pytest.raises(ValueError):
        bridge.seek_seconds("[Channel1]", 3)


def test_unpatched_mixxx_uses_the_fallback(rig):
    bridge, *_ = rig
    feed(bridge, "H|1|1.0|A|load_track=0")
    with pytest.raises(NotImplementedError):
        bridge.load_path("[Channel1]", "/x.mp3")
    calls = []
    bridge._load_fallback = lambda b, deck, path: calls.append((deck, path))
    bridge.load_path("[Channel1]", "/x.mp3")
    assert calls == [("[Channel1]", "/x.mp3")]
