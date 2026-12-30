import pytest

from djteacher import observe, protocol
from djteacher.bridge import TelemetryBridge
from djteacher.contracts import load_events
from djteacher.hands import Decoder, HandsReader, decode
from djteacher.session import Clock, SessionRecorder


@pytest.fixture
def recorder(tmp_path):
    with SessionRecorder(Clock(), tmp_path / "s") as rec:
        yield rec


def snap_payload():
    deck = {k: 0.0 for k in protocol.DECK_SNAP_KEYS}
    groups = {"[Channel1]": {**deck, "bpm": 120.0, "beat_distance": 0.98},
              "[Channel2]": {**deck, "bpm": 120.0, "beat_distance": 0.02, "filter": None},
              "[Main]": {"crossfader": -0.5, "vu_meter": 0.1, "peak_indicator": 0.0}}
    return protocol.encode_snapshot(1000, groups)


def test_snapshot_becomes_one_event_per_group_with_shared_t(recorder):
    bridge = TelemetryBridge(recorder, open_ports=False)
    bridge.feed(protocol.encode_sysex(snap_payload()), t=1.5)
    events = load_events(str(recorder.path))
    assert [e.data["group"] for e in events] == ["[Channel1]", "[Channel2]", "[Main]"]
    assert {e.t for e in events} == {1.5}
    assert all(e.kind == "snap" and e.src == "mixxx" and e.mt == 1000 for e in events)
    assert "filter" not in events[1].data["v"]
    assert bridge.latest["[Main]"]["crossfader"] == -0.5
    # -40 ms-of-a-beat: deck 1 is 0.04 beats behind deck 2 across the wrap
    assert observe.phase_diff_ms(bridge.latest) == pytest.approx(-20.0)


def test_ctl_hello_ack_and_bad_frames(recorder):
    bridge = TelemetryBridge(recorder, open_ports=False)
    assert bridge.last_hello_age() is None
    for payload in ("H|1|1.0", "E|2|[Recording]|status|2", "E|3|[Channel1]|duration|",
                    "A|4|set|[Channel1],volume,0.3"):
        bridge.feed(protocol.encode_sysex(payload))
    bridge.feed([0xF0, 0x01, 0xF7])
    events = load_events(str(recorder.path))
    assert [e.kind for e in events] == ["hello", "ctl", "ack"]
    assert events[1].data == {"group": "[Recording]", "key": "status", "value": 2.0}
    assert events[2].data["detail"] == "[Channel1],volume,0.3"
    assert bridge.connections == 1 and bridge.bad_frames == 1
    assert bridge.last_hello_age() < 1.0


def test_empty_decks_have_no_phase():
    zero = {"bpm": 0.0, "beat_distance": 0.0}
    assert observe.phase_diff_ms({"[Channel1]": zero, "[Channel2]": zero}) is None
    assert "no Mixxx" in observe.status_line({}, None)


def test_recorder_ids_and_roundtrip(tmp_path):
    with SessionRecorder(Clock(), tmp_path) as rec:
        first = rec.mark("attempt_start", drill_id="L2.D6", attempt_id="a1")
        rec.record("mixxx", "hello", {"version": "1.0"}, t=2.0, mt=5.0)
    with SessionRecorder(Clock(), tmp_path) as again:
        again.mark("attempt_end", attempt_id="a1")
    events = load_events(str(tmp_path / "events.jsonl"))
    assert [e.id for e in events] == ["e1", "e2", "e3"]
    assert events[0] == first
    assert events[0].data == {"label": "attempt_start", "drill_id": "L2.D6", "attempt_id": "a1"}
    assert events[1].mt == 5.0


@pytest.mark.parametrize("msg,name,deck,value", [
    ([0x91, 0x07, 0x7F], "deck1.play", 1, 127),
    ([0x82, 0x06, 0x40], "deck2.cue", 2, 0),
    ([0x96, 0x00, 0x7F], "deck1.pad.hotcue.1", 1, 127),
    ([0x97, 0x2B, 0x7F], "deck2.pad.loop.4.shift", 2, 127),
    ([0xB2, 0x02, 0x10], "deck2.low", 2, 16),
    ([0xB0, 0x00, 0x40], "crossfader", None, 64),
    ([0x90, 0x04, 0x7F], "browser.0x04", None, 127),
    ([0x91, 0x7F, 0x7F], None, None, None),
    ([0xF8], None, None, None),
])
def test_decode(msg, name, deck, value):
    assert decode(msg) == {"name": name, "deck": deck, "value": value}


def test_14_bit_pitch_is_combined_per_deck():
    decoder = Decoder()
    decoder.decode([0xB1, 0x08, 0x7F])
    assert decoder.decode([0xB1, 0x28, 0x7F])["value"] == 16383
    assert decoder.decode([0xB2, 0x08, 0x40])["value"] == 8192
    assert decoder.decode([0xB1, 0x08, 0x40]) == {"name": "deck1.pitch", "deck": 1, "value": 8319}


def test_hands_reader_records_midi_events(recorder):
    HandsReader(recorder).feed([0x91, 0x07, 0x7F], t=0.25)
    (event,) = load_events(str(recorder.path))
    assert (event.src, event.kind, event.t) == ("hands", "midi", 0.25)
    assert event.data == {"bytes": [0x91, 0x07, 0x7F], "name": "deck1.play",
                          "deck": 1, "value": 127}
