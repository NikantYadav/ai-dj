import pytest

from aidj.bridge import protocol as p


def decode_value(msgs, group, key):
    """What the JS computes from a set command."""
    reg = {m[1]: m[2] for m in msgs}
    index, _, _, lo, hi = p.resolve(group, key)
    assert (reg[p.CC_TARGET_HI] << 7 | reg[p.CC_TARGET_LO]) == index
    v14 = reg[p.CC_VALUE_MSB] << 7 | reg[p.CC_VALUE_LSB]
    scaled = (v14 * 128 + reg.get(p.CC_VALUE_FINE, 0)) / (p.VALUE_SCALE * 128)
    return lo + (hi - lo) * scaled


@pytest.mark.parametrize("group,key,value", [
    ("[Master]", "crossfader", 0.0), ("[Master]", "crossfader", -1.0),
    ("[QuickEffectRack1_[Channel2]]", "super1", 0.5), ("[Channel1]", "rate", 0.0),
    ("[Channel3]", "eq_low", 1.0), ("[Channel1]", "eq_high", 4.0),
    ("[Master]", "gain", 1.0), ("[Library]", "MoveVertical", -5.0), ("[App]", "num_decks", 4.0),
])
def test_neutral_points_are_exact(group, key, value):
    assert decode_value(p.set_command(group, key, value), group, key) == value


def test_values_clamp_and_stay_7_bit():
    msgs = p.set_command("[Channel4]", "volume", 7.0)
    assert decode_value(msgs, "[Channel4]", "volume") == 1.0
    assert all(m[0] == 0xBF and 0 <= m[1] < 128 and 0 <= m[2] < 128 for m in msgs)
    assert msgs[-1][1] == p.CC_APPLY_SET


def test_seek_resolution_is_below_a_millisecond():
    for x in (0.0, 0.123456789, 0.5, 0.999999, 1.0):
        got = decode_value(p.set_command("[Channel1]", "playposition", x), "[Channel1]",
                           "playposition")
        assert abs(got - x) * 600 < 0.001          # a 10-minute track


def test_ramp_duration():
    msgs = p.ramp_command("[Channel1]", "volume", 0.0, 123456)
    reg = {m[1]: m[2] for m in msgs}
    assert reg[p.CC_DUR_HI] << 14 | reg[p.CC_DUR_MID] << 7 | reg[p.CC_DUR_LO] == 123456
    assert msgs[-1][1] == p.CC_APPLY_RAMP


def test_unknown_control_and_nan():
    with pytest.raises(KeyError):
        p.set_command("[Channel1]", "nope", 1)
    with pytest.raises(ValueError):
        p.set_command("[Channel1]", "volume", float("nan"))


HARD_PATH = "/home/x/Music/Bollywood/तुम ही हो | 100% (Remix) #1 [a].mp3"


def test_path_chunking_and_checksum():
    msgs = p.path_command("[Channel3]", HARD_PATH)
    assert msgs[0][1] == p.CC_PATH_BEGIN and msgs[-1][1:] == [p.CC_PATH_COMMIT, 2]
    data = bytes(m[2] for m in msgs if m[1] == p.CC_PATH_BYTE)
    assert p.decode_path(data.decode("ascii")) == HARD_PATH
    assert "|" not in data.decode()
    reg = {m[1]: m[2] for m in msgs}
    assert reg[p.CC_PATH_LEN_HI] << 7 | reg[p.CC_PATH_LEN_LO] == len(data)
    assert reg[p.CC_PATH_SUM_HI] << 7 | reg[p.CC_PATH_SUM_LO] == p.checksum(data)
    assert p.checksum(data) != p.checksum(data[:-1])
    assert p.checksum(b"ab") != p.checksum(b"ba")


def test_too_long_path():
    with pytest.raises(ValueError):
        p.path_command("[Channel1]", "/" + "é" * 1000)


def test_sysex_round_trip_and_frames():
    assert p.decode_sysex(p.encode_sysex("H|1|1.0|5|load_track=1")) == "H|1|1.0|5|load_track=1"
    assert p.decode_sysex([0xF0, 0x01, 0xF7]) is None
    hello = p.parse_frame("H|1|1.0|5|load_track=1")
    assert hello["boot"] == "5" and hello["caps"] == {"load_track": True}
    event = p.parse_frame("E|2|[Channel1]|duration|201.5")
    assert event["value"] == 201.5
    ack = p.parse_frame("A|3|load_path|[Channel1]|ok|/a%7Cb")
    assert p.parse_load_ack(ack["detail"]) == ("[Channel1]", "ok", "/a|b")
    for bad in ("", "Z|1", "H|x", "S1|1|1:1,2", "E|1|a"):
        assert p.parse_frame(bad) is None
