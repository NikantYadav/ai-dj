"""The JS mapping must mirror djteacher/protocol.py."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from djteacher import protocol

MIXXX = Path(__file__).resolve().parents[1] / "djteacher" / "mixxx"
JS = (MIXXX / "DJ-Teacher-Telemetry.js").read_text()


def js_literal(name: str):
    match = re.search(rf"^DJTeacher\.{name} = (\[.*?\]|\{{.*?\}});", JS, re.S | re.M)
    assert match, name
    return json.loads(match.group(1))


def test_set_targets():
    assert [tuple(t) for t in js_literal("SET_TARGETS")] == protocol.SET_TARGETS


def test_snap_keys_and_group_order():
    assert js_literal("DECK_SNAP_KEYS") == protocol.DECK_SNAP_KEYS
    assert js_literal("MAIN_SNAP_KEYS") == protocol.MAIN_SNAP_KEYS
    assert js_literal("SNAP_GROUPS") == list(protocol.SNAP_KEYS)
    assert {k: tuple(v) for k, v in js_literal("SYNTHETIC").items()} == protocol.SYNTHETIC


def test_event_keys():
    groups = js_literal("EVENT_GROUPS")
    assert groups == list(protocol.EVENT_KEYS)
    by_prefix = {"[Channel": "DECK", "[Recording]": "RECORDING", "[EffectRack1_": "FX"}
    for group in groups:
        kind = next(v for k, v in by_prefix.items() if group.startswith(k))
        assert js_literal(f"{kind}_EVENT_KEYS") == protocol.EVENT_KEYS[group]


def test_xml_binds_every_command_cc():
    root = ET.parse(MIXXX / "DJ-Teacher-Telemetry.midi.xml").getroot()
    bound = {(int(c.findtext("status"), 16), int(c.findtext("midino"), 16))
             for c in root.iter("control")}
    ccs = (protocol.CC_TOGGLE_RECORDING, protocol.CC_DUMP_STATE, protocol.CC_SET_TARGET,
           protocol.CC_SET_MSB, protocol.CC_SET_LSB)
    assert bound == {(protocol.CMD_STATUS, cc) for cc in ccs}
    assert root.find("controller").get("id") == protocol.MAPPING_CONTROLLER_KEY
    for control in root.iter("control"):
        assert f"{control.findtext('key')} = function" in JS
