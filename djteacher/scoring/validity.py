"""The report's validity table (lines 274-283): check before blaming the learner."""
from __future__ import annotations

from typing import Optional

from .timeline import Timeline, deck_label


class Validity:
    def __init__(self, tl: Timeline, decks: list[str]):
        self.tl, self.decks = tl, decks
        self.sync = {g: tl.state_in_window(g, "sync_enabled") for g in decks}
        self.quantize = {g: tl.state_in_window(g, "quantize") for g in decks}

    def meta(self, g: str):
        return self.tl.tracks.get(g)

    # ---------------------------------------------------------------- reasons (None = ok)
    def grid_problem(self, g: str) -> Optional[str]:
        m = self.meta(g)
        if m is None:
            return f"no track metadata for {deck_label(g)}"
        if m.grid_reliable is False:
            return f"{deck_label(g)} beatgrid is unreliable; fix the grid before judging timing"
        if m.variable_tempo:
            return f"{deck_label(g)} has variable tempo; its grid is not used for scoring"
        return None

    def bar_problem(self, g: str) -> Optional[str]:
        p = self.grid_problem(g)
        if p:
            return p
        m = self.meta(g)
        if m.anchor_s is None or not m.anchor_verified:
            return f"no verified downbeat anchor for {deck_label(g)}"
        return None

    def phrase_problem(self, g: str) -> Optional[str]:
        p = self.bar_problem(g)
        if p:
            return p
        if not self.meta(g).phrase_bars:
            return f"no phrase length stored for {deck_label(g)}"
        return None

    def phase_problem(self, a: str, b: str) -> Optional[str]:
        for g in (a, b):
            lab = deck_label(g)
            if self.sync[g][0]:
                return f"sync_enabled on {lab}: beatmatching not observed"
            if self.sync[g][0] is None:
                return f"sync state of {lab} never reported: beatmatching not observed"
            # only the launched/matched deck (B) needs quantize off (report line 155)
            if g == b and self.quantize[g][0]:
                return f"quantize on for {lab}: phase not observed"
            if g == b and self.quantize[g][0] is None:
                return f"quantize state of {lab} never reported: phase not observed"
            p = self.grid_problem(g)
            if p:
                return p
        return None

    def flags(self) -> list[str]:
        out: list[str] = []
        if any(s[0] for s in self.sync.values()):
            out.append("sync_enabled")
        a, b = self.decks
        if self.quantize[b][0]:
            out.append("quantize_on")  # phase not observed
        elif self.quantize[a][0]:
            out.append(f"quantize_on:{deck_label(a)}")  # outgoing deck only: phase still valid
        for g in self.decks:
            lab, m = deck_label(g), self.meta(g)
            for key, st in (("sync_enabled", self.sync), ("quantize", self.quantize)):
                if st[g][0] is None:
                    out.append(f"state_unknown:{key}:{lab}")
            if m is None:
                out.append(f"no_track:{lab}")
                continue
            if m.anchor_s is None or not m.anchor_verified:
                out.append(f"no_anchor:{lab}")
            if not m.phrase_bars:
                out.append(f"no_phrase_length:{lab}")
            if m.grid_reliable is False:
                out.append(f"grid_unreliable:{lab}")
            if m.variable_tempo:
                out.append(f"variable_tempo:{lab}")
        if any((~d.clean).any() for d in self.tl.decks.values() if len(d.s)):
            out.append("post_seek_samples_discarded")
        return out
