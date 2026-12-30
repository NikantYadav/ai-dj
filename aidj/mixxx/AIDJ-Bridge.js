// AIDJ bridge mapping. Wire format: see aidj/bridge/protocol.py.
// The tables below mirror protocol.py and are checked by tests/aidj/test_bridge_mirror.py;
// keep them as plain JSON-style literals.
var AIDJ = {};

AIDJ.VERSION = "1.0";
AIDJ.SNAP_MS = 40;
AIDJ.HELLO_MS = 2000;
AIDJ.RAMP_MS = 20;              // engine.beginTimer rejects intervals below 20 ms
AIDJ.VALUE_SCALE = 16380;
AIDJ.MAX_PATH_BYTES = 4000;
AIDJ.DECKS = ["[Channel1]", "[Channel2]", "[Channel3]", "[Channel4]"];

AIDJ.SNAP_KEYS = ["beat_distance", "bpm", "rate", "playposition", "play", "volume", "vu_meter", "track_loaded", "duration", "file_bpm", "sync_enabled", "loop_enabled", "eq_low", "eq_mid", "eq_high", "filter"];

// alias -> [group template ("{g}" = deck group), real key]
AIDJ.SYNTHETIC = {
    "eq_low": ["[EqualizerRack1_{g}_Effect1]", "parameter1"],
    "eq_mid": ["[EqualizerRack1_{g}_Effect1]", "parameter2"],
    "eq_high": ["[EqualizerRack1_{g}_Effect1]", "parameter3"],
    "filter": ["[QuickEffectRack1_{g}]", "super1"]
};

AIDJ.DECK_EVENT_KEYS = ["track_loaded", "duration", "file_bpm", "play", "beat_active", "loop_enabled", "LoadSelectedTrack"];
AIDJ.GLOBAL_EVENTS = [
    ["[EffectRack1_EffectUnit1]", "enabled"],
    ["[EffectRack1_EffectUnit1]", "mix"],
    ["[EffectRack1_EffectUnit1]", "super1"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel1]_enable"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel2]_enable"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel3]_enable"],
    ["[EffectRack1_EffectUnit1]", "group_[Channel4]_enable"],
    ["[EffectRack1_EffectUnit1_Effect1]", "enabled"],
    ["[AutoDJ]", "enabled"],
    ["[App]", "num_decks"]
];

// [group template, key, lo, hi]; expanded for decks 1..4, then GLOBAL_TARGETS.
AIDJ.DECK_TARGETS = [
    ["{g}", "play", 0, 1],
    ["{g}", "cue_gotoandstop", 0, 1],
    ["{g}", "cue_gotoandplay", 0, 1],
    ["{g}", "playposition", 0, 1],
    ["{g}", "sync_enabled", 0, 1],
    ["{g}", "quantize", 0, 1],
    ["{g}", "keylock", 0, 1],
    ["{g}", "volume", 0, 1],
    ["{g}", "pregain", 0, 4],
    ["{g}", "rate", -1, 1],
    ["{g}", "beatsync", 0, 1],
    ["{g}", "eject", 0, 1],
    ["{g}", "reloop_toggle", 0, 1],
    ["{g}", "beatloop_4_toggle", 0, 1],
    ["{g}", "beatloop_8_toggle", 0, 1],
    ["{g}", "beatloop_16_toggle", 0, 1],
    ["{g}", "beatloop_4_activate", 0, 1],
    ["{g}", "beatloop_8_activate", 0, 1],
    ["{g}", "beatloop_16_activate", 0, 1],
    ["{g}", "hotcue_1_activate", 0, 1],
    ["{g}", "hotcue_2_activate", 0, 1],
    ["{g}", "hotcue_3_activate", 0, 1],
    ["{g}", "hotcue_4_activate", 0, 1],
    ["{g}", "hotcue_5_activate", 0, 1],
    ["{g}", "hotcue_6_activate", 0, 1],
    ["{g}", "hotcue_7_activate", 0, 1],
    ["{g}", "hotcue_8_activate", 0, 1],
    ["{g}", "hotcue_1_goto", 0, 1],
    ["{g}", "hotcue_2_goto", 0, 1],
    ["{g}", "hotcue_3_goto", 0, 1],
    ["{g}", "hotcue_4_goto", 0, 1],
    ["{g}", "hotcue_5_goto", 0, 1],
    ["{g}", "hotcue_6_goto", 0, 1],
    ["{g}", "hotcue_7_goto", 0, 1],
    ["{g}", "hotcue_8_goto", 0, 1],
    ["{g}", "LoadSelectedTrack", 0, 1],
    ["[EqualizerRack1_{g}_Effect1]", "parameter1", 0, 4],
    ["[EqualizerRack1_{g}_Effect1]", "parameter2", 0, 4],
    ["[EqualizerRack1_{g}_Effect1]", "parameter3", 0, 4],
    ["[EqualizerRack1_{g}_Effect1]", "button_parameter1", 0, 1],
    ["[EqualizerRack1_{g}_Effect1]", "button_parameter2", 0, 1],
    ["[EqualizerRack1_{g}_Effect1]", "button_parameter3", 0, 1],
    ["[QuickEffectRack1_{g}]", "super1", 0, 1],
    ["[EffectRack1_EffectUnit1]", "group_{g}_enable", 0, 1]
];

AIDJ.GLOBAL_TARGETS = [
    ["[EffectRack1_EffectUnit1]", "mix", 0, 1],
    ["[EffectRack1_EffectUnit1]", "super1", 0, 1],
    ["[EffectRack1_EffectUnit1]", "enabled", 0, 1],
    ["[EffectRack1_EffectUnit1_Effect1]", "enabled", 0, 1],
    ["[EffectRack1_EffectUnit1_Effect1]", "meta", 0, 1],
    ["[Master]", "crossfader", -1, 1],
    ["[Master]", "gain", 0, 5],
    ["[App]", "num_decks", 0, 4],
    ["[AutoDJ]", "enabled", 0, 1],
    ["[AutoDJ]", "fade_now", 0, 1],
    ["[AutoDJ]", "skip_next", 0, 1],
    ["[Library]", "MoveDown", 0, 1],
    ["[Library]", "MoveUp", 0, 1],
    ["[Library]", "MoveVertical", -63, 63],
    ["[Library]", "GoToItem", 0, 1],
    ["[Library]", "ScrollVertical", -63, 63],
    ["[Playlist]", "SelectNextTrack", 0, 1],
    ["[Playlist]", "SelectPrevTrack", 0, 1]
];

AIDJ.targets = [];       // [[group, key, lo, hi], ...]
AIDJ.connections = {};   // "group,key" -> {group, key, connection}
AIDJ.snapSources = [];   // per deck: [[group, key] | null, ...]
AIDJ.mainSources = [null, null];
AIDJ.overloadSource = null;
AIDJ.ramps = {};         // "group,key" -> {timer}
AIDJ.reg = {};           // registers of the set/ramp command being received
AIDJ.path = null;        // {bytes: [], lenHi, lenLo, sumHi, sumLo}
AIDJ.bootId = "";

// ---------------------------------------------------------------- output

AIDJ.send = function(payload) {
    var a = [0xF0, 0x7D];
    for (var i = 0; i < payload.length; i++) {
        a.push(payload.charCodeAt(i) & 0x7F);
    }
    a.push(0xF7);
    midi.sendSysexMsg(a, a.length);
};

// Up to 6 decimals, trailing zeros removed; "" for unavailable values.
AIDJ.num = function(v) {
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

AIDJ.canLoadTrack = function() {
    return typeof engine.loadTrack === "function";
};

AIDJ.hello = function() {
    AIDJ.send("H|" + Date.now() + "|" + AIDJ.VERSION + "|" + AIDJ.bootId +
              "|load_track=" + (AIDJ.canLoadTrack() ? "1" : "0"));
};

AIDJ.ack = function(command, detail) {
    AIDJ.send("A|" + Date.now() + "|" + command + "|" + detail);
};

AIDJ.sendEvent = function(group, key, value) {
    AIDJ.send("E|" + Date.now() + "|" + group + "|" + key + "|" + AIDJ.num(value));
};

AIDJ.read = function(source) {
    return source === null ? "" : AIDJ.num(engine.getValue(source[0], source[1]));
};

// Two frames with one timestamp, so that each stays a few hundred bytes.
AIDJ.snapshot = function() {
    var mt = Date.now();
    var decks = AIDJ.snapSources.map(function(sources, i) {
        return (i + 1) + ":" + sources.map(AIDJ.read).join(",");
    });
    AIDJ.send("S1|" + mt + "|" + decks[0] + "|" + decks[1]);
    AIDJ.send("S2|" + mt + "|" + decks[2] + "|" + decks[3] +
              "|M:" + AIDJ.mainSources.map(AIDJ.read).join(",") +
              "|A:" + AIDJ.read(AIDJ.overloadSource));
};

// ---------------------------------------------------------------- setup

// makeConnection returns a falsy value for a missing control and logs a warning, or
// throws when Mixxx runs with --abort-on-warning.
AIDJ.tryConnect = function(group, key, callback) {
    try {
        return engine.makeConnection(group, key, callback) || null;
    } catch (e) {
        return null;
    }
};

AIDJ.exists = function(group, key) {
    var c = AIDJ.tryConnect(group, key, function() {});
    if (c === null) {
        return false;
    }
    c.disconnect();
    return true;
};

AIDJ.firstExisting = function(candidates) {
    for (var i = 0; i < candidates.length; i++) {
        if (AIDJ.exists(candidates[i][0], candidates[i][1])) {
            return candidates[i];
        }
    }
    return null;
};

AIDJ.buildTargets = function() {
    var out = [];
    AIDJ.DECKS.forEach(function(deck) {
        AIDJ.DECK_TARGETS.forEach(function(t) {
            out.push([t[0].replace("{g}", deck), t[1].replace("{g}", deck), t[2], t[3]]);
        });
    });
    return out.concat(AIDJ.GLOBAL_TARGETS);
};

AIDJ.connect = function(group, key, callback) {
    var id = group + "," + key;
    if (AIDJ.connections[id] || !AIDJ.exists(group, key)) {
        return;
    }
    var c = AIDJ.tryConnect(group, key, callback || function(value) {
        AIDJ.sendEvent(group, key, value);
    });
    if (c) {
        AIDJ.connections[id] = {group: group, key: key, connection: c};
    }
};

AIDJ.numDecksChanged = function(value) {
    AIDJ.sendEvent("[App]", "num_decks", value);
    AIDJ.refresh();
};

// (Re)probe controls. Decks 3/4 may not exist at init; this adds them once they do.
AIDJ.refresh = function() {
    AIDJ.connect("[App]", "num_decks", AIDJ.numDecksChanged);
    AIDJ.GLOBAL_EVENTS.forEach(function(e) {
        AIDJ.connect(e[0], e[1]);
    });
    AIDJ.DECKS.forEach(function(deck, i) {
        AIDJ.DECK_EVENT_KEYS.forEach(function(key) {
            AIDJ.connect(deck, key);
        });
        var old = AIDJ.snapSources[i] || [];
        AIDJ.snapSources[i] = AIDJ.SNAP_KEYS.map(function(key, j) {
            if (old[j]) {
                return old[j];
            }
            var syn = AIDJ.SYNTHETIC[key];
            var src = syn ? [syn[0].replace("{g}", deck), syn[1]] : [deck, key];
            return AIDJ.exists(src[0], src[1]) ? src : null;
        });
    });
    AIDJ.mainSources = [
        AIDJ.firstExisting([["[Main]", "vu_meter"], ["[Master]", "vu_meter"],
                            ["[Master]", "VuMeter"]]),
        AIDJ.firstExisting([["[Master]", "gain"]])
    ];
    AIDJ.overloadSource = AIDJ.firstExisting([
        ["[App]", "audio_latency_overload_count"],
        ["[Master]", "audio_latency_overload_count"]]);
};

AIDJ.init = function() {
    AIDJ.bootId = String(Date.now());
    AIDJ.targets = AIDJ.buildTargets();
    AIDJ.connections = {};
    AIDJ.snapSources = [];
    AIDJ.ramps = {};
    AIDJ.reg = {};
    AIDJ.path = null;
    AIDJ.refresh();
    AIDJ.hello();
    engine.beginTimer(AIDJ.HELLO_MS, AIDJ.hello);
    engine.beginTimer(AIDJ.SNAP_MS, AIDJ.snapshot);
};

AIDJ.shutdown = function() {};

// SysEx from Python. Only used to report whether it arrives at all.
AIDJ.incomingData = function(data) {
    var d = data.length === undefined ? new Uint8Array(data) : data;
    if (d[0] === 0xF0 && d[1] === 0x7D && d[2] === 0x50) {
        AIDJ.ack("sysex_probe", "");
    }
};

// ---------------------------------------------------------------- commands (CC on 0xBF)

AIDJ.dumpState = function(channel, control, value) {
    if (value === 0) {
        return;
    }
    AIDJ.refresh();
    var ids = Object.keys(AIDJ.connections);
    ids.forEach(function(id) {
        var c = AIDJ.connections[id];
        AIDJ.sendEvent(c.group, c.key, engine.getValue(c.group, c.key));
    });
    AIDJ.ack("dump_state", String(ids.length));
};

AIDJ.targetHi = function(channel, control, value) {
    AIDJ.reg = {hi: value};
};
AIDJ.targetLo = function(channel, control, value) {
    AIDJ.reg.lo = value;
};
AIDJ.valueMsb = function(channel, control, value) {
    AIDJ.reg.msb = value;
};
AIDJ.valueLsb = function(channel, control, value) {
    AIDJ.reg.lsb = value;
};
AIDJ.valueFine = function(channel, control, value) {
    AIDJ.reg.fine = value;
};
AIDJ.durHi = function(channel, control, value) {
    AIDJ.reg.d2 = value;
};
AIDJ.durMid = function(channel, control, value) {
    AIDJ.reg.d1 = value;
};
AIDJ.durLo = function(channel, control, value) {
    AIDJ.reg.d0 = value;
};

// Returns {group, key, value, ms} from the registers, or null (and acks an error) if any
// required CC is missing. Registers are cleared either way.
AIDJ.take = function(needDuration) {
    var r = AIDJ.reg;
    AIDJ.reg = {};
    var required = ["hi", "lo", "msb", "lsb"].concat(needDuration ? ["d2", "d1", "d0"] : []);
    for (var i = 0; i < required.length; i++) {
        if (r[required[i]] === undefined) {
            AIDJ.ack("set_error", "incomplete command, missing " + required[i]);
            return null;
        }
    }
    var index = (r.hi << 7) | r.lo;
    var t = AIDJ.targets[index];
    if (!t) {
        AIDJ.ack("set_error", "bad target " + index);
        return null;
    }
    var v14 = (r.msb << 7) | r.lsb;
    var scaled = (v14 * 128 + (r.fine || 0)) / (AIDJ.VALUE_SCALE * 128);
    var v = t[2] + (t[3] - t[2]) * Math.min(1, scaled);
    var ms = needDuration ? r.d2 * 16384 + r.d1 * 128 + r.d0 : 0;
    return {group: t[0], key: t[1], value: v, ms: ms};
};

AIDJ.cancelRamp = function(id) {
    if (AIDJ.ramps[id]) {
        engine.stopTimer(AIDJ.ramps[id].timer);
        delete AIDJ.ramps[id];
    }
};

AIDJ.applySet = function(channel, control, value) {
    var c = value === 0 ? null : AIDJ.take(false);
    if (c === null) {
        return;
    }
    AIDJ.cancelRamp(c.group + "," + c.key);
    engine.setValue(c.group, c.key, c.value);
    AIDJ.ack("set", c.group + "|" + c.key + "|" + AIDJ.num(c.value));
};

AIDJ.applyRamp = function(channel, control, value) {
    var c = value === 0 ? null : AIDJ.take(true);
    if (c === null) {
        return;
    }
    var id = c.group + "," + c.key;
    AIDJ.cancelRamp(id);
    var start = engine.getValue(c.group, c.key);
    var t0 = Date.now();
    var done = function() {
        AIDJ.cancelRamp(id);
        engine.setValue(c.group, c.key, c.value);
        AIDJ.ack("ramp_done", c.group + "|" + c.key + "|" + AIDJ.num(c.value));
    };
    if (c.ms <= 0) {
        done();
        return;
    }
    AIDJ.ramps[id] = {timer: engine.beginTimer(AIDJ.RAMP_MS, function() {
        // Position from the wall clock, so late timer ticks do not stretch the ramp.
        var frac = (Date.now() - t0) / c.ms;
        if (frac >= 1) {
            done();
        } else {
            engine.setValue(c.group, c.key, start + (c.value - start) * frac);
        }
    })};
};

// ---------------------------------------------------------------- load by path

AIDJ.pathBegin = function() {
    AIDJ.path = {bytes: []};
};
AIDJ.pathByte = function(channel, control, value) {
    if (AIDJ.path && AIDJ.path.bytes.length <= AIDJ.MAX_PATH_BYTES) {
        AIDJ.path.bytes.push(value);
    }
};
AIDJ.pathLenHi = function(channel, control, value) {
    if (AIDJ.path) {
        AIDJ.path.lenHi = value;
    }
};
AIDJ.pathLenLo = function(channel, control, value) {
    if (AIDJ.path) {
        AIDJ.path.lenLo = value;
    }
};
AIDJ.pathSumHi = function(channel, control, value) {
    if (AIDJ.path) {
        AIDJ.path.sumHi = value;
    }
};
AIDJ.pathSumLo = function(channel, control, value) {
    if (AIDJ.path) {
        AIDJ.path.sumLo = value;
    }
};

AIDJ.checksum = function(bytes) {
    var s = 0;
    for (var i = 0; i < bytes.length; i++) {
        s = (s + (i % 127 + 1) * bytes[i]) % 16384;
    }
    return s;
};

// "ok" means Mixxx found the file and queued the load, not that the deck has it yet.
AIDJ.pathCommit = function(channel, control, value) {
    var p = AIDJ.path;
    AIDJ.path = null;
    var deck = AIDJ.DECKS[value];
    if (!deck) {
        return;
    }
    var encoded = "";
    var reply = function(status) {
        AIDJ.ack("load_path", deck + "|" + status + "|" + encoded);
    };
    if (!p || p.bytes.length !== p.lenHi * 128 + p.lenLo ||
            AIDJ.checksum(p.bytes) !== p.sumHi * 128 + p.sumLo) {
        reply("err");
        return;
    }
    encoded = String.fromCharCode.apply(null, p.bytes);
    var path;
    try {
        path = decodeURIComponent(encoded);
    } catch (e) {
        reply("err");
        return;
    }
    if (!AIDJ.canLoadTrack()) {
        reply("unsupported");
        return;
    }
    reply(engine.loadTrack(deck, path) ? "ok" : "err");
};
