// DJ Teacher telemetry mapping. Wire format: see djteacher/protocol.py.
// The arrays below mirror protocol.py and are checked by tests/test_protocol_mirror.py;
// keep them as plain JSON-style literals.
var DJTeacher = {};

DJTeacher.VERSION = "1.0";
DJTeacher.SNAP_MS = 50;
DJTeacher.HELLO_MS = 2000;

DJTeacher.DECK_SNAP_KEYS = [
    "beat_distance", "bpm", "rate", "playposition", "play", "volume", "pregain",
    "vu_meter", "peak_indicator", "eq_low", "eq_mid", "eq_high", "filter"
];
DJTeacher.MAIN_SNAP_KEYS = ["crossfader", "vu_meter", "peak_indicator"];
DJTeacher.SNAP_GROUPS = ["[Channel1]", "[Channel2]", "[Main]"];

// synthetic key -> [group template ("{g}" = deck group), real key]
DJTeacher.SYNTHETIC = {
    "eq_low": ["[EqualizerRack1_{g}_Effect1]", "parameter1"],
    "eq_mid": ["[EqualizerRack1_{g}_Effect1]", "parameter2"],
    "eq_high": ["[EqualizerRack1_{g}_Effect1]", "parameter3"],
    "filter": ["[QuickEffectRack1_{g}]", "super1"],
    "crossfader": ["[Master]", "crossfader"]
};

DJTeacher.DECK_EVENT_KEYS = [
    "play", "cue_default", "sync_enabled", "quantize", "keylock", "pfl", "track_loaded",
    "duration", "file_bpm", "track_samplerate", "rateRange", "visual_key", "beat_active",
    "loop_enabled", "loop_start_position", "loop_end_position", "beatloop_size",
    "hotcue_1_position", "hotcue_2_position", "hotcue_3_position", "hotcue_4_position",
    "hotcue_5_position", "hotcue_6_position", "hotcue_7_position", "hotcue_8_position",
    "beats_translate_curpos", "beats_translate_match_alignment", "LoadSelectedTrack"
];
DJTeacher.RECORDING_EVENT_KEYS = ["status"];
DJTeacher.FX_EVENT_KEYS = ["enabled", "group_[Channel1]_enable", "group_[Channel2]_enable"];
DJTeacher.EVENT_GROUPS = [
    "[Channel1]", "[Channel2]", "[Recording]",
    "[EffectRack1_EffectUnit1]", "[EffectRack1_EffectUnit2]"
];

// [group, key, lo, hi]; the index is the CC 0x60 value.
DJTeacher.SET_TARGETS = [
    ["[Channel1]", "volume", 0.0, 1.0],
    ["[Channel2]", "volume", 0.0, 1.0],
    ["[Master]", "crossfader", -1.0, 1.0],
    ["[EqualizerRack1_[Channel1]_Effect1]", "parameter1", 0.0, 4.0],
    ["[EqualizerRack1_[Channel2]_Effect1]", "parameter1", 0.0, 4.0],
    ["[QuickEffectRack1_[Channel1]]", "super1", 0.0, 1.0],
    ["[QuickEffectRack1_[Channel2]]", "super1", 0.0, 1.0],
    ["[Channel1]", "quantize", 0.0, 1.0],
    ["[Channel2]", "quantize", 0.0, 1.0],
    ["[Channel1]", "sync_enabled", 0.0, 1.0],
    ["[Channel2]", "sync_enabled", 0.0, 1.0],
    ["[Channel1]", "rate", -1.0, 1.0],
    ["[Channel2]", "rate", -1.0, 1.0],
    ["[Channel1]", "play", 0.0, 1.0],
    ["[Channel2]", "play", 0.0, 1.0],
    ["[Channel1]", "pfl", 0.0, 1.0],
    ["[Channel2]", "pfl", 0.0, 1.0],
    ["[Auxiliary1]", "pfl", 0.0, 1.0],
    ["[Auxiliary1]", "main_mix", 0.0, 1.0],
    ["[Master]", "gain", 0.0, 5.0]
];

DJTeacher.target = -1;
DJTeacher.msb = 0;
DJTeacher.connections = [];   // live event connections, also used by dumpState
DJTeacher.snapSources = [];   // [[group, [[srcGroup, srcKey] | null, ...]], ...]

// ---------------------------------------------------------------- output

DJTeacher.send = function(payload) {
    var a = [0xF0, 0x7D];
    for (var i = 0; i < payload.length; i++) {
        a.push(payload.charCodeAt(i) & 0x7F);
    }
    a.push(0xF7);
    midi.sendSysexMsg(a, a.length);
};

// Up to 6 decimals, trailing zeros removed; "" for unavailable values.
DJTeacher.num = function(v) {
    if (v === undefined || v === null) {
        return "";
    }
    var n = Number(v);
    if (!isFinite(n)) {
        return "";
    }
    var s = n.toFixed(6);
    if (s.indexOf(".") >= 0) {
        s = s.replace(/0+$/, "").replace(/\.$/, "");
    }
    return s === "-0" ? "0" : s;
};

DJTeacher.hello = function() {
    DJTeacher.send("H|" + Date.now() + "|" + DJTeacher.VERSION);
};

DJTeacher.ack = function(command, detail) {
    DJTeacher.send("A|" + Date.now() + "|" + command + "|" + detail);
};

DJTeacher.sendEvent = function(group, key, value) {
    DJTeacher.send("E|" + Date.now() + "|" + group + "|" + key + "|" + DJTeacher.num(value));
};

DJTeacher.snapshot = function() {
    var frame = "S|" + Date.now();
    for (var i = 0; i < DJTeacher.snapSources.length; i++) {
        var entry = DJTeacher.snapSources[i];
        var values = [];
        for (var j = 0; j < entry[1].length; j++) {
            var src = entry[1][j];
            values.push(src === null ? "" : DJTeacher.num(engine.getValue(src[0], src[1])));
        }
        frame += "|" + entry[0] + ":" + values.join(",");
    }
    DJTeacher.send(frame);
};

// ---------------------------------------------------------------- setup

// makeConnection returns a falsy value (and logs a warning) for a missing control.
DJTeacher.exists = function(group, key) {
    var c = engine.makeConnection(group, key, function() {});
    if (!c) {
        return false;
    }
    c.disconnect();
    return true;
};

DJTeacher.buildSnapSources = function() {
    DJTeacher.snapSources = DJTeacher.SNAP_GROUPS.map(function(group) {
        var keys = group === "[Main]" ? DJTeacher.MAIN_SNAP_KEYS : DJTeacher.DECK_SNAP_KEYS;
        var sources = keys.map(function(key) {
            var syn = DJTeacher.SYNTHETIC[key];
            var src = syn ? [syn[0].replace("{g}", group), syn[1]] : [group, key];
            if (DJTeacher.exists(src[0], src[1])) {
                return src;
            }
            if (group === "[Main]" && DJTeacher.exists("[Master]", key)) {
                return ["[Master]", key];
            }
            console.warn("DJTeacher: no control for " + group + " " + key);
            return null;
        });
        return [group, sources];
    });
};

DJTeacher.eventKeys = function(group) {
    if (group === "[Recording]") {
        return DJTeacher.RECORDING_EVENT_KEYS;
    }
    if (group.indexOf("[EffectRack1_") === 0) {
        return DJTeacher.FX_EVENT_KEYS;
    }
    return DJTeacher.DECK_EVENT_KEYS;
};

DJTeacher.connectEvents = function() {
    DJTeacher.EVENT_GROUPS.forEach(function(group) {
        DJTeacher.eventKeys(group).forEach(function(key) {
            var c = engine.makeConnection(group, key, function(value) {
                DJTeacher.sendEvent(group, key, value);
            });
            if (c) {
                DJTeacher.connections.push([group, key, c]);
            } else {
                console.warn("DJTeacher: cannot connect " + group + " " + key);
            }
        });
    });
};

DJTeacher.init = function() {
    DJTeacher.connections = [];
    DJTeacher.buildSnapSources();
    DJTeacher.connectEvents();
    DJTeacher.hello();
    engine.beginTimer(DJTeacher.HELLO_MS, DJTeacher.hello);
    engine.beginTimer(DJTeacher.SNAP_MS, DJTeacher.snapshot);
};

DJTeacher.shutdown = function() {};

// ---------------------------------------------------------------- commands (CC on 0xBF)

DJTeacher.toggleRecording = function(channel, control, value) {
    if (value === 0) {
        return;
    }
    engine.setValue("[Recording]", "toggle_recording", 1);
    engine.setValue("[Recording]", "toggle_recording", 0);
    DJTeacher.ack("toggle_recording", "");
};

DJTeacher.dumpState = function(channel, control, value) {
    if (value === 0) {
        return;
    }
    DJTeacher.connections.forEach(function(entry) {
        DJTeacher.sendEvent(entry[0], entry[1], engine.getValue(entry[0], entry[1]));
    });
    DJTeacher.ack("dump_state", String(DJTeacher.connections.length));
};

DJTeacher.setTarget = function(channel, control, value) {
    DJTeacher.target = value;
    DJTeacher.msb = 0;
};

DJTeacher.setMsb = function(channel, control, value) {
    DJTeacher.msb = value;
};

DJTeacher.setLsb = function(channel, control, value) {
    var t = DJTeacher.SET_TARGETS[DJTeacher.target];
    if (!t) {
        DJTeacher.ack("set_error", "bad target " + DJTeacher.target);
        return;
    }
    var v14 = (DJTeacher.msb << 7) | value;
    var v = t[2] + (t[3] - t[2]) * v14 / 16383;
    engine.setValue(t[0], t[1], v);
    DJTeacher.ack("set", t[0] + "," + t[1] + "," + DJTeacher.num(v));
};
