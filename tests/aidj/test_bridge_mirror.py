"""The AIDJ JS/XML mapping must mirror aidj/bridge/protocol.py."""
import json
import re
import xml.etree.ElementTree as ET

from aidj.bridge import protocol
from aidj.bridge.install import MAPPING_DIR, MAPPING_JS, MAPPING_XML

JS = (MAPPING_DIR / MAPPING_JS).read_text()


def js_value(name: str):
    match = re.search(rf"^AIDJ\.{name} = (.*?);(?:\s*//[^\n]*)?$", JS, re.S | re.M)
    assert match, name
    return json.loads(match.group(1))


def test_tables():
    for name in ("SNAP_KEYS", "SYNTHETIC", "DECK_EVENT_KEYS", "GLOBAL_EVENTS",
                 "DECK_TARGETS", "GLOBAL_TARGETS", "DECKS"):
        assert js_value(name) == getattr(protocol, name), name
    assert js_value("VALUE_SCALE") == protocol.VALUE_SCALE
    assert js_value("MAX_PATH_BYTES") == protocol.MAX_PATH_BYTES


def test_target_table():
    assert len(protocol.TARGET_INDEX) == len(protocol.TARGETS)     # no duplicates
    assert len(protocol.TARGETS) == 4 * len(protocol.DECK_TARGETS) + len(protocol.GLOBAL_TARGETS)
    assert 128 < len(protocol.TARGETS) < 1 << 14


def test_xml_binds_every_command():
    root = ET.parse(MAPPING_DIR / MAPPING_XML).getroot()
    assert root.find("controller").get("id") == protocol.CONTROLLER_KEY
    bound = []
    for control in root.iter("control"):
        bound.append((int(control.findtext("status"), 16), int(control.findtext("midino"), 16)))
        assert control.find("options/script-binding") is not None
        assert f"{control.findtext('key')} = function" in JS
    expected = {(protocol.CMD_STATUS, cc) for cc in protocol.ALL_CCS} | {(0xF0, 0xFF)}
    assert set(bound) == expected and len(bound) == len(expected)
