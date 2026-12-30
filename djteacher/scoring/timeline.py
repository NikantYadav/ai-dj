"""Event log -> per-deck time series and beat-grid queries. Pure; no I/O.

Grid convention: beat_distance supplies the beat PHASE, the track's anchor supplies beat
NUMBERING (beat 0 = anchor). Times passed to beat_at() are teacher receipt times.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..contracts import Event, TrackMeta, beat_index
from ..protocol import DECKS

NAN = float("nan")


def deck_label(group: str) -> str:
    """"[Channel2]" -> "deck2" (also the prefix of hands control names)."""
    return "deck" + group.strip("[]").replace("Channel", "")


def runs(mask) -> list[tuple[int, int]]:
    """Inclusive index ranges where mask is true."""
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(mask) - 1))
    return out


def bursts(items: list, gap: float) -> list[list]:
    """Group time-sorted (t, ...) tuples separated by less than `gap` seconds."""
    out: list[list] = []
    for it in items:
        if out and it[0] - out[-1][-1][0] <= gap:
            out[-1].append(it)
        else:
            out.append([it])
    return out


class Series:
    def __init__(self, events: list[Event]):
        self.t = np.array([e.t for e in events], dtype=float)
        self.ids = [e.id for e in events]
        self._v = [e.data.get("v", {}) for e in events]

    def __len__(self):
        return len(self.ids)

    def col(self, key: str) -> np.ndarray:
        return np.array([NAN if v.get(key) is None else v[key] for v in self._v], dtype=float)

    def index_at(self, t: float) -> Optional[int]:
        i = int(np.searchsorted(self.t, t + 1e-9, side="right")) - 1
        return i if i >= 0 else None


class Deck:
    def __init__(self, group: str, series: Series, meta: Optional[TrackMeta]):
        self.group, self.s, self.meta = group, series, meta
        self.t = series.t
        for k in ("bpm", "playposition", "beat_distance", "volume", "pregain",
                  "vu_meter", "peak_indicator", "eq_low", "filter", "play"):
            setattr(self, "raw_" + k, series.col(k))
        self.playing = np.nan_to_num(self.raw_play) > 0.5
        self.bpm = self.raw_bpm
        self.pos = np.full(len(series), NAN)
        self.beat = np.full(len(series), NAN)
        self.seg = np.zeros(len(series), dtype=int)
        self.clean = np.ones(len(series), dtype=bool)


class Timeline:
    def __init__(self, events: list[Event], tracks: dict[str, TrackMeta], th,
                 left_deck: str = "[Channel1]"):
        events = sorted(events, key=lambda e: e.t)
        self.events, self.tracks, self.th, self.left_deck = events, tracks, th, left_deck
        starts = [e.t for e in events if e.kind == "mark" and e.data.get("label") == "attempt_start"]
        ends = [e.t for e in events if e.kind == "mark" and e.data.get("label") == "attempt_end"]
        live = [e.t for e in events if e.kind != "ctl"] or [e.t for e in events] or [0.0]
        self.start = starts[-1] if starts else min(live)
        self.end = ends[-1] if ends else max(live)
        self.ctl: dict[tuple[str, str], list[tuple[float, float, str]]] = {}
        self.midi: list[tuple[float, str, int, str]] = []
        snaps: dict[str, list[Event]] = {}
        for e in events:
            if e.kind == "ctl":
                v = e.data.get("value")
                if v is not None:
                    self.ctl.setdefault((e.data["group"], e.data["key"]), []).append((e.t, v, e.id))
            elif e.kind == "snap":
                if self.start - 1e-9 <= e.t <= self.end + 1e-9:
                    snaps.setdefault(e.data["group"], []).append(e)
            elif e.kind == "midi" and e.data.get("name"):
                if self.start - 1e-9 <= e.t <= self.end + 1e-9:
                    self.midi.append((e.t, e.data["name"], e.data.get("value") or 0, e.id))
        self.main = Series(snaps.get("[Main]", []))
        self.decks = {g: Deck(g, Series(snaps.get(g, [])), tracks.get(g)) for g in DECKS}
        for d in self.decks.values():
            self._prepare(d)

    # ------------------------------------------------------------------ controls
    def value_at(self, group: str, key: str, t: float) -> Optional[float]:
        out = None
        for tt, v, _ in self.ctl.get((group, key), []):
            if tt > t + 1e-9:
                break
            out = v
        return out

    def state_in_window(self, group: str, key: str) -> tuple[Optional[bool], list[str]]:
        """True if on at any time in the window, False if known off throughout,
        None if never reported (unknown, not the same as off)."""
        hist = self.ctl.get((group, key), [])
        before = [h for h in hist if h[0] <= self.start + 1e-9][-1:]
        during = [h for h in hist if self.start + 1e-9 < h[0] <= self.end + 1e-9]
        on = [h for h in before + during if h[1] > 0.5]
        if on:
            return True, [on[0][2]]
        if before:
            return False, []
        # first report came mid-window: the earlier value is unknown
        return None, []

    def edges(self, group: str, key: str) -> list[tuple[float, bool, str]]:
        """Value transitions (t, rising, id) inside the window. Re-sent values are ignored."""
        out, prev = [], None
        for t, v, i in self.ctl.get((group, key), []):
            on = v > 0.5
            if prev is not None and on != prev and self.start - 1e-9 <= t <= self.end + 1e-9:
                out.append((t, on, i))
            prev = on
        return out

    def midi_of(self, name: str, t0: float = -1e18, t1: float = 1e18, press: bool = False):
        return [m for m in self.midi
                if m[1] == name and t0 <= m[0] <= t1 and (not press or m[2] > 0)]

    def pitched(self, group: str) -> bool:
        """Playing tempo differs from the file tempo (`rate`'s sign depends on the
        controller profile, so it is never used)."""
        d, m = self.decks[group], self.tracks.get(group)
        if m is None:
            return False
        bpm = d.bpm[np.isfinite(d.bpm) & (d.bpm > 0)]
        return bool((np.abs(bpm / m.file_bpm - 1) > 1e-3).any())

    def bpm_changed(self, group: str, t0: float, t1: float) -> bool:
        d = self.decks[group]
        bpm = d.bpm[(d.t >= t0) & (d.t <= t1) & np.isfinite(d.bpm)]
        return len(bpm) > 1 and float(bpm.max() - bpm.min()) > 0.01

    def jog_of(self, group: str) -> list:
        """Jog rotation messages (djteacher.hands names), time-sorted."""
        lab = deck_label(group)
        return sorted(self.midi_of(lab + ".jog_bend") + self.midi_of(lab + ".jog_scratch"))

    # ------------------------------------------------------------------ decks
    def _prepare(self, d: Deck):
        n = len(d.s)
        if n == 0:
            return
        duration = d.meta.duration if d.meta else self.value_at(d.group, "duration", self.end)
        file_bpm = d.meta.file_bpm if d.meta else self.value_at(d.group, "file_bpm", self.end)
        if not duration or not file_bpm:
            return
        d.file_bpm = file_bpm
        d.pos = d.raw_playposition * duration
        anchor = d.meta.anchor_s if d.meta and d.meta.anchor_s is not None else 0.0
        b = beat_index(d.pos, anchor, file_bpm)
        bd = d.raw_beat_distance
        d.beat = np.where(np.isfinite(bd), np.round(b - np.nan_to_num(bd)) + np.nan_to_num(bd), b)
        d.playing = d.playing & ~(np.nan_to_num(d.raw_playposition) >= 0.999)
        tl = self.th.timeline
        seg, j, last_discard = 0, None, -1e18
        for i in range(n):
            if np.isfinite(d.pos[i]) and j is not None:
                dt = d.t[i] - d.t[j]
                ratio = d.bpm[i] / file_bpm if np.isfinite(d.bpm[i]) and d.bpm[i] > 0 else 1.0
                moved = d.pos[i] - d.pos[j]
                hi = dt * ratio if (d.playing[i] or d.playing[j]) else 0.0
                lo = dt * ratio if (d.playing[i] and d.playing[j]) else 0.0
                if max(lo - moved, moved - hi) > tl.seek_tolerance_s:
                    seg += 1
                    if not self._is_loop_wrap(d, i, moved - dt * ratio):
                        last_discard = d.t[i] + tl.post_seek_discard_s
            d.seg[i] = seg
            d.clean[i] = d.t[i] >= last_discard or last_discard < -1e17
            if np.isfinite(d.pos[i]):
                j = i

    def _is_loop_wrap(self, d: Deck, i: int, jump_s: float) -> bool:
        t = d.t[i]
        if not (self.value_at(d.group, "loop_enabled", t) or 0) > 0.5:
            return False
        length = self.loop_seconds(d.group, t)
        return length is not None and abs(-jump_s - length) <= self.th.timeline.seek_tolerance_s

    def samples_to_s(self, group: str, samples: Optional[float], t: float) -> Optional[float]:
        """Mixxx positions are interleaved stereo samples; negative = unset."""
        sr = self.value_at(group, "track_samplerate", t)
        if samples is None or samples < 0 or not sr:
            return None
        return samples / (2.0 * sr)

    def loop_seconds(self, group: str, t: float) -> Optional[float]:
        a = self.samples_to_s(group, self.value_at(group, "loop_start_position", t), t)
        b = self.samples_to_s(group, self.value_at(group, "loop_end_position", t), t)
        return None if a is None or b is None or b <= a else b - a

    def beat_at(self, group: str, t: float, until: Optional[float] = None,
                extrapolate: bool = True) -> Optional[float]:
        """Deck's beat number at time t, projected forward from clean playing samples at
        or before min(t, until). With extrapolate=True the grid keeps running after the
        deck stops, ends or is braked (pass `until` for the moment that began)."""
        d = self.decks[group]
        if len(d.s) == 0:
            return None
        ok = d.clean & d.playing & np.isfinite(d.beat) & np.isfinite(d.bpm)
        cut = t if until is None else min(t, until)
        idx = np.nonzero(ok & (d.t <= cut + 1e-9))[0]
        if len(idx) == 0:
            idx = np.nonzero(ok & (d.t > cut) & (d.t <= cut + 0.15))[0][:1]
            if len(idx) == 0:
                return None
        last = idx[-1]
        if not extrapolate and t - d.t[last] > 0.25:
            return None
        use = idx[(d.seg[idx] == d.seg[last]) & (d.t[idx] >= d.t[last] - 0.4)]
        return float(np.median(d.beat[use] + (t - d.t[use]) * d.bpm[use] / 60.0))

    def bpm_at(self, group: str, t: float) -> Optional[float]:
        d = self.decks[group]
        ok = np.nonzero(np.isfinite(d.bpm) & d.playing & (d.t <= t + 1e-9))[0]
        if len(ok) == 0:
            ok = np.nonzero(np.isfinite(d.bpm))[0]
            if len(ok) == 0:
                return None
        return float(d.bpm[ok[-1]])

    def pos_at(self, group: str, t: float) -> Optional[float]:
        d = self.decks[group]
        i = d.s.index_at(t)
        return None if i is None or not np.isfinite(d.pos[i]) else float(d.pos[i])

    def snap_id(self, group: str, t: float) -> list[str]:
        s = self.main if group == "[Main]" else self.decks[group].s
        i = s.index_at(t)
        return [] if i is None else [s.ids[i]]

    # ------------------------------------------------------------------ mixer
    def xf_gain(self, group: str, xf) -> np.ndarray:
        """Linear approximation of the crossfader: full at centre, 0 at the far side."""
        side = 1.0 if group == self.left_deck else -1.0
        return np.clip(1.0 - side * np.asarray(xf, dtype=float), 0.0, 1.0)

    def crossfader(self, t: np.ndarray) -> np.ndarray:
        if len(self.main) == 0:
            return np.zeros(len(t))
        xf = self.main.col("crossfader")
        ok = np.isfinite(xf)
        if not ok.any():
            return np.zeros(len(t))
        tm, xf = self.main.t[ok], xf[ok]
        idx = np.clip(np.searchsorted(tm, t + 1e-9, side="right") - 1, 0, len(tm) - 1)
        return xf[idx]

    def level(self, group: str) -> np.ndarray:
        """volume x crossfader gain per deck snap (0 where volume is unavailable)."""
        d = self.decks[group]
        return np.nan_to_num(d.raw_volume) * self.xf_gain(group, self.crossfader(d.t))

    def audible(self, group: str) -> np.ndarray:
        return (self.level(group) > self.th.timeline.audible_level) & self.decks[group].playing

    def intervals(self, group: str) -> list[tuple[float, float]]:
        d = self.decks[group]
        return [(float(d.t[i]), float(d.t[j])) for i, j in runs(self.audible(group))]

    # ------------------------------------------------------------------ moves
    def play_onsets(self, group: str) -> list[float]:
        d = self.decks[group]
        return [float(d.t[i]) for i in range(1, len(d.s)) if d.playing[i] and not d.playing[i - 1]]

    def press_before(self, name: str, t: float) -> Optional[tuple]:
        m = self.midi_of(name, t - self.th.timeline.midi_match_s, t + 0.05, press=True)
        return m[-1] if m else None

    def start_of(self, group: str, before: Optional[float] = None) -> Optional[dict]:
        """The Play that started this deck: last onset before it first became audible.
        Raw MIDI time when a matching press exists, else the snapshot time."""
        onsets = self.play_onsets(group)
        if before is None:
            iv = self.intervals(group)
            before = iv[0][0] if iv else None
        if before is not None:
            onsets = [o for o in onsets if o <= before + 1e-9]
        if not onsets:
            return None
        o = onsets[-1]
        press = self.press_before(deck_label(group) + ".play", o)
        if press:
            return {"t": press[0], "ids": [press[3]] + self.snap_id(group, o), "source": "midi"}
        return {"t": o, "ids": self.snap_id(group, o), "source": "snap"}

    def level_changes(self, group: str, opening: bool) -> list[float]:
        """Snap times where the deck's level crosses the audible threshold."""
        up = self.level(group) > self.th.timeline.audible_level
        d = self.decks[group]
        return [float(d.t[i]) for i in range(1, len(up)) if up[i] != up[i - 1] and up[i] == opening]

    def refine_move(self, group: str, t_snap: float, opening: bool) -> dict:
        """Time a crossfader/fader cut from raw MIDI; the snapshot confirms Mixxx moved."""
        thr, lab = self.th.timeline.audible_level, deck_label(group)
        d = self.decks[group]
        i = d.s.index_at(t_snap)
        vol = float(np.nan_to_num(d.raw_volume[i]))
        gain = float(self.xf_gain(group, self.crossfader(np.array([t_snap])))[0])
        for t, name, v, eid in self.midi:
            if not (t_snap - self.th.timeline.midi_match_s <= t <= t_snap + 0.03):
                continue
            if name == "crossfader":
                level = vol * float(self.xf_gain(group, v / 127.0 * 2.0 - 1.0))
            elif name == lab + ".volume":
                level = v / 127.0 * gain
            else:
                continue
            if (level > thr) == opening:
                return {"t": t, "ids": [eid] + self.snap_id(group, t_snap), "source": "midi"}
        return {"t": t_snap, "ids": self.snap_id(group, t_snap), "source": "snap"}
