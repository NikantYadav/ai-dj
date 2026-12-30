"""Synthetic attempt generator for tests (no hardware, no Mixxx).

Assumption: Mixxx's beatgrid has a beat exactly on the track's anchor, so
beat_distance = frac((position_s - anchor_s) * file_bpm / 60).

deck vu_meter is PRE-fader (unaffected by volume); [Main] vu_meter is post-mix.
`rate` follows RateDir 1 (positive slows the deck), as seen on the real profile.

Every sim_* function returns (events, tracks, params). Attempt time starts at t=0.
By default deck A plays from its anchor at t=0, so A's beat number = t * bpm_A / 60.
"""
from __future__ import annotations

import random
from typing import Optional

import numpy as np

from ..contracts import Event, TrackMeta

SR = 44100
RATE_RANGE = 0.16
A, B = "[Channel1]", "[Channel2]"


def track(track_id: int = 1, file_bpm: float = 120.0, anchor_s: Optional[float] = 0.5,
          duration: float = 600.0, phrase_bars: Optional[int] = 8, key: str = "Am", **kw) -> TrackMeta:
    kw.setdefault("anchor_verified", anchor_s is not None)
    kw.setdefault("grid_reliable", True)
    return TrackMeta(track_id=track_id, path=f"/sim/{track_id}.mp3", file_bpm=file_bpm,
                     duration=duration, key=key, anchor_s=anchor_s, phrase_bars=phrase_bars, **kw)


class Sim:
    def __init__(self, tracks: Optional[dict[str, TrackMeta]] = None, jitter_s: float = 0.0, seed: int = 0):
        self.tracks = tracks or {A: track(1), B: track(2, key="Em")}
        self.jitter, self.rng = jitter_s, random.Random(seed)
        self.rate = {g: 0.0 for g in (A, B)}
        self.actions: dict[str, list] = {A: [], B: []}
        self.keys: dict[tuple[str, str], list] = {}
        self.ctls: list[tuple] = []
        self.midis: list[tuple] = []
        for g, m in self.tracks.items():
            for k, v in (("sync_enabled", 0), ("quantize", 0), ("keylock", 1), ("duration", m.duration),
                         ("file_bpm", m.file_bpm), ("track_samplerate", SR), ("loop_enabled", 0),
                         ("LoadSelectedTrack", 0)):
                self.ctl(-1.0, g, k, v)
        self.ctl(-1.0, "[Recording]", "status", 2)
        for g in (A, B):
            for k, v in (("volume", 1.0), ("pregain", 1.0), ("vu_meter", 0.6), ("peak_indicator", 0),
                         ("eq_low", 1.0), ("eq_mid", 1.0), ("eq_high", 1.0), ("filter", 0.5)):
                self.keys[(g, k)] = [(0.0, v)]
        for k, v in (("crossfader", 0.0), ("vu_meter", 0.6), ("peak_indicator", 0)):
            self.keys[("[Main]", k)] = [(0.0, v)]

    # ---------------------------------------------------------------- building
    def bpm(self, g: str) -> float:
        return self.tracks[g].file_bpm * (1 + self.rate[g])

    def beats_s(self, g: str, beats: float) -> float:
        """Real seconds taken by `beats` beats of deck g."""
        return beats * 60.0 / self.bpm(g)

    def ctl(self, t: float, group: str, key: str, value: float):
        self.ctls.append((t, group, key, float(value)))

    def midi(self, t: float, name: str, value: int = 127):
        self.midis.append((t, name, value))

    def set(self, group: str, key: str, value: float, t: float = 0.0):
        """Step change at time t (from 0 = the whole attempt)."""
        k = self.keys[(group, key)]
        if t <= 0:
            self.keys[(group, key)] = [(0.0, value)]
        else:
            k += [(t - 1e-4, k[-1][1]), (t, value)]

    def ramp(self, group: str, key: str, t0: float, t1: float, value: float, midi: bool = True):
        k = self.keys[(group, key)]
        start = k[-1][1]
        k += [(t0, start), (t1, value)]
        if not midi:
            return
        n = 24
        for i in range(1, n + 1):
            v = start + (value - start) * i / n
            t = t0 + (t1 - t0) * i / n
            deck = "deck1" if group == A else "deck2"
            if key == "crossfader":
                self.midi(t, "crossfader", int(round((v + 1) / 2 * 127)))
            elif key == "volume":
                self.midi(t, f"{deck}.volume", int(round(v * 127)))

    def play(self, g: str, t: float, pos_s: Optional[float] = None, press: bool = True):
        """Start deck g at time t (default position: its anchor)."""
        if pos_s is None:
            pos_s = self.tracks[g].anchor_s or 0.0
        self.actions[g].append((t, "play", pos_s))
        if press:
            deck = "deck1" if g == A else "deck2"
            self.midi(t, deck + ".play", 127)
            self.midi(t + 0.08, deck + ".play", 0)

    def stop(self, g: str, t: float, press: bool = True):
        self.actions[g].append((t, "stop", None))
        if press:
            deck = "deck1" if g == A else "deck2"
            self.midi(t, deck + ".play", 127)

    def seek(self, g: str, t: float, pos_s: float):
        self.actions[g].append((t, "seek", pos_s))

    def nudge(self, g: str, t: float, delta_s: float, dur: float = 0.2):
        """Jog nudge: position shifts by delta_s (track time) spread over `dur`."""
        deck = "deck1" if g == A else "deck2"
        for i in range(8):
            self.actions[g].append((t + dur * i / 8, "shift", delta_s / 8))
            self.midi(t + dur * i / 8, deck + ".jog_bend", 1 if delta_s > 0 else 127)

    def position(self, g: str, t: float) -> tuple[float, bool]:
        m = self.tracks[g]
        pos, playing, last = m.anchor_s or 0.0, False, 0.0
        ratio = 1 + self.rate[g]
        for at, kind, val in sorted(self.actions[g], key=lambda a: a[0]):
            if at > t:
                break
            if playing:
                pos += (at - last) * ratio
            last = at
            if kind == "play":
                pos, playing = val, True
            elif kind == "stop":
                playing = False
            elif kind == "seek":
                pos = val
            else:
                pos += val
        if playing:
            pos += (t - last) * ratio
        if pos >= m.duration:
            return m.duration, playing
        return pos, playing

    def value(self, group: str, key: str, t: float) -> float:
        pts = self.keys[(group, key)]
        return float(np.interp(t, [p[0] for p in pts], [p[1] for p in pts]))

    # ---------------------------------------------------------------- output
    def events(self, end: float, attempt_id: str = "att1", drill_id: str = "sim") -> list[Event]:
        raw: list[tuple[float, str, str, dict]] = []
        for t, g, k, v in self.ctls:
            raw.append((t, "mixxx", "ctl", {"group": g, "key": k, "value": v}))
        for t, name, v in self.midis:
            raw.append((t, "hands", "midi", {"bytes": [], "name": name, "value": v,
                                             "deck": 1 if name.startswith("deck1") else
                                             2 if name.startswith("deck2") else None}))
        for i in range(int(end / 0.05) + 1):
            t = i * 0.05
            tr = t + self.rng.uniform(0, self.jitter)  # receipt time
            for g in (A, B):
                m = self.tracks[g]
                pos, playing = self.position(g, t)
                beat = (pos - (m.anchor_s or 0.0)) * m.file_bpm / 60
                v = {k: self.value(g, k, t) for k in ("volume", "pregain", "vu_meter", "peak_indicator",
                                                      "eq_low", "eq_mid", "eq_high", "filter")}
                v.update(beat_distance=beat % 1.0, bpm=self.bpm(g), rate=-self.rate[g] / RATE_RANGE,  # RateDir 1: bpm = file_bpm*(1 - range*rate)
                         
                         playposition=pos / m.duration, play=1.0 if playing else 0.0)
                raw.append((tr, "mixxx", "snap", {"group": g, "v": v}))
            main = {k: self.value("[Main]", k, t) for k in ("crossfader", "vu_meter", "peak_indicator")}
            raw.append((tr, "mixxx", "snap", {"group": "[Main]", "v": main}))
        mark = {"drill_id": drill_id, "attempt_id": attempt_id}
        raw.append((0.0, "teacher", "mark", {"label": "attempt_start", **mark}))
        raw.append((end + self.jitter, "teacher", "mark", {"label": "attempt_end", **mark}))
        order = {"ctl": 0, "mark": 1, "midi": 2, "snap": 3}
        raw.sort(key=lambda r: (r[0], order[r[2]] if not (r[2] == "mark" and r[3]["label"] == "attempt_end") else 9))
        return [Event(id=f"e{i}", t=t, src=s, kind=k, data=d) for i, (t, s, k, d) in enumerate(raw)]


def _out(sim: Sim, end: float, **params):
    return sim.events(end), sim.tracks, {"deck_a": A, "deck_b": B, **params}


# --------------------------------------------------------------------------- drills

def sim_fade(good: bool = True, fade_bars: int = 8, sync: bool = False, sim: Optional[Sim] = None):
    """good: B starts on A's second phrase line, rises and A falls over fade_bars each."""
    s = sim or Sim()
    if sync:
        s.ctl(-0.5, B, "sync_enabled", 1)
    phrase = 4 * (s.tracks[A].phrase_bars or 8)
    start = s.beats_s(A, phrase if good else phrase + 3)
    seg = s.beats_s(A, 4 * (fade_bars if good else fade_bars - 3))
    s.set(B, "volume", 0.0)
    s.play(A, 0.0)
    s.play(B, start)
    s.ramp(B, "volume", start + 0.05, start + 0.05 + seg, 1.0)
    s.ramp(A, "volume", start + seg + 0.2, start + 2 * seg + 0.2, 0.0)
    return _out(s, start + 2 * seg + 4, fade_bars=fade_bars)


def sim_cut(variant: str = "d9", error_beats: float = 0.0, sim: Optional[Sim] = None,
            random_points: bool = False):
    """A cut at A's second phrase line, every move late by error_beats."""
    s = sim or Sim()
    phrase = 4 * (s.tracks[A].phrase_bars or 8)
    line = s.beats_s(A, 2 * phrase if variant != "d9" else phrase)
    err = s.beats_s(A, error_beats)
    t = line + err
    s.play(A, 0.0)
    if variant in ("d9", "b1", "b2"):
        s.set(B, "volume", 1.0)
        s.set("[Main]", "crossfader", -1.0)
        if variant == "b2":
            press = line - s.beats_s(A, 1) + err
            s.play(B, press)
            s.ramp("[Main]", "crossfader", press + 0.05, line + err - 0.02, 1.0)
        else:
            s.play(B, t)
            s.ramp("[Main]", "crossfader", t - 0.03, t + 0.03, 1.0)
    elif variant == "end_to_end":
        s.stop(A, line - 0.03 + min(err, 0.0), press=False)
        s.play(B, t)
    elif variant == "fade_out":
        s.ramp(A, "volume", t - s.beats_s(A, 8), t + 0.01, 0.0)
        s.play(B, t)
    elif variant == "stop_start":
        s.stop(A, t)
        s.play(B, t)
    else:
        raise ValueError(variant)
    return _out(s, line + s.beats_s(A, 12), variant=variant, random=random_points)


def sim_bass_swap(error_beats: float = 0.0, double_bass_bars: float = 0.0, boost: bool = False,
                  meter_jump: bool = False, variant: str = "ddjp_phrase", sim: Optional[Sim] = None):
    """B enters on A's first phrase line with bass cut; basses swap at the next line."""
    s = sim or Sim()
    phrase = 4 * (s.tracks[A].phrase_bars or 8)
    start = s.beats_s(A, phrase)
    swap_beat = phrase + 16 if variant == "ddjt_4_into_8" else 2 * phrase
    swap = s.beats_s(A, swap_beat + error_beats)
    s.play(A, 0.0)
    s.set(B, "eq_low", 0.0)
    s.set(B, "volume", 0.0)
    s.play(B, start)
    s.ramp(B, "volume", start + 0.05, start + s.beats_s(A, 4), 1.0)
    s.ramp(B, "eq_low", swap - 0.05, swap + 0.05, 1.4 if boost else 1.0, midi=False)
    a_t = swap + s.beats_s(A, 4 * double_bass_bars)
    s.ramp(A, "eq_low", a_t - 0.05, a_t + 0.05, 0.0, midi=False)
    end = swap + s.beats_s(A, 24)
    s.ramp(A, "volume", end - 3, end - 1, 0.0)
    if meter_jump:
        s.set("[Main]", "vu_meter", 0.95, swap)
        s.set("[Main]", "vu_meter", 0.3, swap + 1.0)
    return _out(s, end, variant=variant)


def sim_beatmatch(tempo_err_pct: float = 0.0, phase_offset_ms: float = 0.0, seconds: float = 70.0,
                  variant: str = "one_minute_hold", launch_error_beats: float = 0.0,
                  knockout: Optional[float] = None, recover_after: Optional[float] = None,
                  sync: bool = False, quantize: bool = False, sim: Optional[Sim] = None):
    """phase_offset_ms > 0 puts B behind A. knockout: time B is bumped 120 ms late."""
    s = sim or Sim()
    if sync:
        s.ctl(-0.5, B, "sync_enabled", 1)
    if quantize:
        s.ctl(-0.5, B, "quantize", 1)
    s.rate[B] = tempo_err_pct / 100.0
    start = s.beats_s(A, 16 + launch_error_beats)
    s.play(A, 0.0)
    m = s.tracks[B]
    s.play(B, start, pos_s=(m.anchor_s or 0.0))
    if phase_offset_ms:
        s.actions[B].append((start + 1e-6, "shift", -phase_offset_ms / 1000 * (1 + s.rate[B])))
    if knockout is not None:
        s.nudge(B, start + knockout, -0.12, dur=0.4)
        if recover_after is not None:
            s.nudge(B, start + knockout + recover_after, 0.12, dur=0.4)
    return _out(s, start + seconds, variant=variant)


def sim_cue_play(offsets_ms=(0, 0, 0, 0, 0), quantize: bool = False, sim: Optional[Sim] = None):
    """Four CUE presses then PLAY on consecutive beats of A, each off by offsets_ms."""
    s = sim or Sim()
    if quantize:
        s.ctl(-0.5, B, "quantize", 1)
    s.play(A, 0.0)
    for i, off in enumerate(offsets_ms):
        t = s.beats_s(A, 8 + i) + off / 1000.0
        if i < 4:
            s.midi(t, "deck2.cue", 127)
            s.midi(t + 0.08, "deck2.cue", 0)
        else:
            s.play(B, t)
    return _out(s, s.beats_s(A, 20))


def sim_filter_fade(good: bool = True, sim: Optional[Sim] = None):
    s = sim or Sim()
    phrase = 4 * (s.tracks[A].phrase_bars or 8)
    start = s.beats_s(A, phrase)
    sweep = s.beats_s(A, 4 * (8 if good else 3))
    s.set(B, "volume", 0.0)
    s.set(B, "eq_low", 0.3 if good else 1.0)
    s.play(A, 0.0)
    s.play(B, start)
    s.ramp(B, "volume", start + 0.05, start + 4, 1.0)
    s.ramp(A, "filter", start, start + sweep, 1.0, midi=False)
    close = start + sweep - 1.5 if good else start + sweep + 3
    s.ramp(A, "volume", close - 2, close, 0.0)
    load = close + 4
    if good:
        s.ramp(A, "filter", close + 1, close + 2, 0.5, midi=False)
    s.stop(A, load - 0.5, press=False)
    s.ctl(load, A, "LoadSelectedTrack", 1)
    return _out(s, load + 1)


def sim_echo_out(good: bool = True, variant: str = "ddjp", repeat: int = 5, sim: Optional[Sim] = None):
    s = sim or Sim()
    unit = "[EffectRack1_EffectUnit1]"
    s.ctl(-0.5, unit, "enabled", 0)
    s.ctl(-0.5, unit, f"group_{A}_enable", 1)
    s.set(B, "volume", 1.0)
    s.play(A, 0.0)
    trigger = s.beats_s(A, 31)
    close = trigger + 0.2
    s.ctl(trigger, unit, "enabled", 1)
    s.ramp(A, "volume", close - 0.03, close + 0.03, 0.0)
    if variant == "ddjp":
        start = s.beats_s(A, 32 if good else 33)
    else:
        start = trigger + s.beats_s(B, repeat if good else repeat - 1)
    s.play(B, start)
    if good:
        s.ctl(start + s.beats_s(B, 2), unit, "enabled", 0)
    return _out(s, start + 8, variant=variant, repeat=repeat)


def sim_loop_blend(good: bool = True, sim: Optional[Sim] = None):
    """B loops a 4-bar intro (good) and exits on A's phrase line 16 bars after entering."""
    s = sim or Sim()
    bpm = s.tracks[B].file_bpm
    anchor = s.tracks[B].anchor_s or 0.0
    loop_beats = 16 if good else 12
    start, exit_t = s.beats_s(A, 32), s.beats_s(A, 96 if good else 85)
    s.set(B, "volume", 0.0)
    s.play(A, 0.0)
    a_pos, b_pos = anchor, anchor + loop_beats * 60 / bpm
    on = start - 2 if good else start + 4
    s.ctl(on - 0.01, B, "loop_start_position", a_pos * 2 * SR)
    s.ctl(on - 0.01, B, "loop_end_position", b_pos * 2 * SR)
    s.ctl(on, B, "loop_enabled", 1)
    s.play(B, start)
    s.ramp(B, "volume", start + 0.05, start + 2, 1.0)
    t = start + (b_pos - a_pos)
    while t < exit_t:
        s.seek(B, t, a_pos)
        t += b_pos - a_pos
    s.ctl(exit_t, B, "loop_enabled", 0)
    return _out(s, exit_t + 6)


def sim_spinback(error_beats: float = 0.0, sim: Optional[Sim] = None):
    s = sim or Sim()
    phrase = 4 * (s.tracks[A].phrase_bars or 8)
    line = s.beats_s(A, phrase)
    trig = s.beats_s(A, phrase - 1 + error_beats)
    s.set(B, "volume", 1.0)
    s.play(A, 0.0)
    s.midi(trig, "deck1.stems_a", 127)
    # the track spins backwards, then stops
    for i in range(1, 9):
        s.seek(A, trig + i * 0.05, (s.tracks[A].anchor_s or 0) + trig - i * 0.6)
    s.stop(A, trig + 0.42, press=False)
    s.ramp(A, "volume", trig + 0.2, trig + 0.3, 0.0)
    s.play(B, line + s.beats_s(A, error_beats))
    return _out(s, line + 6)
