"""Run the real JS (under node, with a stubbed engine) on the bytes Python generates."""
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

from aidj.bridge import MixxxBridge, protocol as p
from aidj.bridge.install import MAPPING_DIR, MAPPING_JS, MAPPING_XML

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")
HARNESS = r"""// Runs AIDJ-Bridge.js against stubbed Mixxx globals with a virtual clock.
// stdin: {script, loadTrack: bool, decks: n, ops: [["midi",[s,n,v]] | ["sysex",[...]] |
//         ["advance",ms] | ["numDecks",n]]}   stdout: {frames, values, loads, xmlNames}
const fs = require("fs");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
let now = 1000000, nextTimer = 1, decks = input.decks;
const values = {}, timers = {}, conns = {}, frames = [], loads = [];
Date.now = () => now;

function exists(group) {
    const m = group.match(/\[Channel(\d)\]/);
    return !m || Number(m[1]) <= decks;
}
function fire(id) { (conns[id] || []).slice().forEach(cb => cb(values[id] || 0)); }
global.midi = {sendSysexMsg: a => frames.push(String.fromCharCode(...a.slice(2, -1)))};
global.console = {warn() {}, log() {}};
global.engine = {
    getValue: (g, k) => values[g + "," + k] || 0,
    setValue: (g, k, v) => {
        const id = g + "," + k;
        if (values[id] !== v) { values[id] = v; fire(id); }
    },
    makeConnection: (g, k, cb) => {
        if (!exists(g)) {
            if (input.abortOnWarning) { throw new Error("non-existent control"); }
            return undefined;
        }
        const id = g + "," + k;
        (conns[id] = conns[id] || []).push(cb);
        return {disconnect: () => conns[id].splice(conns[id].indexOf(cb), 1)};
    },
    beginTimer: (ms, cb) => {
        if (ms < 20) { throw new Error("timer too short"); }
        timers[nextTimer] = {ms, cb, due: now + ms};
        return nextTimer++;
    },
    stopTimer: id => delete timers[id]
};
if (input.loadTrack) {
    engine.loadTrack = (g, path) => { loads.push([g, path]); return !path.includes("missing"); };
}
const AIDJ = new Function(fs.readFileSync(input.script, "utf8") + "; return AIDJ;")();
const handlers = {};
for (const [key, status, no] of input.bindings) { handlers[status + ":" + no] = AIDJ[key]; }
AIDJ.init();

function advance(ms) {
    const end = now + ms;
    for (;;) {
        let id = null;
        for (const k in timers) { if (id === null || timers[k].due < timers[id].due) { id = k; } }
        if (id === null || timers[id].due > end) { break; }
        now = timers[id].due;
        timers[id].due += timers[id].ms;
        timers[id].cb();
    }
    now = end;
}
for (const [op, arg] of input.ops) {
    if (op === "midi") { handlers[arg[0] + ":" + arg[1]](arg[0] & 15, arg[1], arg[2], arg[0]); }
    else if (op === "sysex") { handlers["240:255"](new Uint8Array(arg), arg.length); }
    else if (op === "advance") { advance(arg); }
    else if (op === "numDecks") { decks = arg; engine.setValue("[App]", "num_decks", arg); }
}
process.stdout.write(JSON.stringify({frames, values, loads}));
"""
PATH = "/music/तुम ही हो | 100% #1.mp3"


def run(ops, load_track=True, decks=4, abort=False):
    bindings = [(c.findtext("key").split(".")[1], int(c.findtext("status"), 16),
                 int(c.findtext("midino"), 16))
                for c in ET.parse(MAPPING_DIR / MAPPING_XML).getroot().iter("control")]
    data = {"script": str(MAPPING_DIR / MAPPING_JS), "bindings": bindings,
            "loadTrack": load_track, "decks": decks, "ops": ops,
            "abortOnWarning": abort}
    out = subprocess.run([NODE, "-e", HARNESS], input=json.dumps(data), capture_output=True,
                         text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def midi(messages):
    return [["midi", m] for m in messages]


def acks(result, command):
    frames = [p.parse_frame(f) for f in result["frames"]]
    return [f["detail"] for f in frames if f["type"] == "A" and f["command"] == command]


def test_every_target_sets_the_right_control():
    ops = []
    for group, key, lo, hi in p.TARGETS:
        ops += midi(p.set_command(group, key, hi))
    result = run(ops)
    for group, key, lo, hi in p.TARGETS:
        assert result["values"][f"{group},{key}"] == pytest.approx(hi), (group, key)


def test_frames_feed_the_python_bridge():
    ops = midi(p.set_command("[Channel3]", "playposition", 0.25)) + [["advance", 2100]]
    result = run(ops)
    assert max(len(f) for f in result["frames"]) < 500
    bridge = MixxxBridge(open_ports=False)
    for frame in result["frames"]:
        bridge.feed(p.encode_sysex(frame), 1.0)
    assert bridge.bad_frames == 0 and bridge.capabilities()["load_track"]
    assert bridge.state()["[Channel3]"].playposition == pytest.approx(0.25, abs=1e-6)
    assert bridge.state()["[Channel3]"].t == 1.0


def test_ramp_is_linear_ends_exactly_and_is_cancelled_by_set():
    ramp = midi(p.ramp_command("[Channel1]", "volume", 1.0, 1000))
    mid = run(ramp + [["advance", 500]])
    assert mid["values"]["[Channel1],volume"] == pytest.approx(0.5, abs=0.03)
    end = run(ramp + [["advance", 1100]])
    assert end["values"]["[Channel1],volume"] == 1.0
    assert acks(end, "ramp_done") == ["[Channel1]|volume|1"]
    cancelled = run(ramp + [["advance", 500]] + midi(p.set_command("[Channel1]", "volume", 0.25))
                    + [["advance", 1000]])
    assert cancelled["values"]["[Channel1],volume"] == pytest.approx(0.25, abs=1e-4)
    assert not acks(cancelled, "ramp_done")


def test_incomplete_command_is_refused():
    full = p.set_command("[Channel1]", "volume", 1.0)
    result = run(midi([m for m in full if m[1] != p.CC_VALUE_LSB]))
    assert "[Channel1],volume" not in result["values"]
    assert acks(result, "set_error")


def test_load_path():
    ok = run(midi(p.path_command("[Channel2]", PATH)))
    assert ok["loads"] == [["[Channel2]", PATH]]
    assert p.parse_load_ack(acks(ok, "load_path")[0]) == ("[Channel2]", "ok", PATH)
    missing = run(midi(p.path_command("[Channel1]", "/missing.mp3")))
    assert p.parse_load_ack(acks(missing, "load_path")[0])[1] == "err"
    stock = run(midi(p.path_command("[Channel1]", PATH)), load_track=False)
    assert p.parse_load_ack(acks(stock, "load_path")[0])[1] == "unsupported"
    assert any(f.startswith("H|") and f.endswith("load_track=0") for f in stock["frames"])


@pytest.mark.parametrize("drop", [3, -2])
def test_damaged_path_is_not_loaded(drop):
    msgs = p.path_command("[Channel1]", PATH)
    del msgs[drop]
    result = run(midi(msgs))
    assert not result["loads"]
    if drop == 3:
        assert p.parse_load_ack(acks(result, "load_path")[0])[1] == "err"


def test_commands_interleave_with_a_path_transfer():
    msgs = p.path_command("[Channel1]", PATH)
    ops = midi(msgs[:20]) + midi(p.set_command("[Channel1]", "volume", 0.0)) + midi(msgs[20:])
    assert run(ops)["loads"] == [["[Channel1]", PATH]]


def test_decks_added_later_are_picked_up_once():
    ops = [["numDecks", 4], ["advance", 40], ["numDecks", 4]] + midi(p.dump_state_command())
    result = run(ops, decks=2)
    assert any(f.startswith("S2|") and "|4:0," in f for f in result["frames"])
    plays = [f for f in result["frames"] if f.startswith("E|") and "|[Channel4]|play|" in f]
    assert len(plays) == 1


def test_init_survives_missing_controls_that_throw():
    result = run([["advance", 40]], decks=2, abort=True)
    assert any(f.startswith("S2|") for f in result["frames"])


def test_sysex_probe():
    assert acks(run([["sysex", p.SYSEX_PROBE]]), "sysex_probe") == [""]
