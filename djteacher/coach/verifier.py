"""Checks coach text against a TransitionReport.

It checks numbers, bar references, event ids, drill ids and Camelot keys. It cannot
check free prose, so a passing text is not proof that every sentence is true.
Bar numbers count from 0 at the track anchor, as in contracts.
"""
from __future__ import annotations

import math
import re
from typing import Any, Optional

from .. import catalog
from ..contracts import TransitionReport

EVENT_RE = re.compile(r"\be\d+\b")
# Anything shaped like a drill id, known or invented.
DRILL_RE = re.compile(r"\b(?:(?:L\d{1,2}|SB|OPT)(?:\.[A-Za-z0-9_]+)+|[DB]\d{1,2})\b")
CAMELOT_RE = re.compile(r"\b(?:1[0-2]|[1-9])[AB]\b")
_IDENTIFIERS = re.compile(r"\b(?:Lesson\s+\d+|L\d{1,2}|[Dd]eck\s+[12]|Channel[12])\b")

_NUM = r"\d+/\d+|\d+(?:\.\d+)?"
_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
          "sixteen": 16, "thirty-two": 32, "half": 0.5}
_WORD = "|".join(sorted(_WORDS, key=len, reverse=True))
_UNITS = [
    ("ms", r"ms\b|milliseconds?\b"),
    ("pct", r"%|percent\b"),
    ("bars", r"bars?\b"),
    ("beats", r"beats?\b"),
    ("s", r"s\b|sec\b|seconds?\b"),
    ("db", r"dB\b"),
    ("bpm", r"BPM\b"),
    ("lu", r"LU\b"),
    ("count", r"times?\b|clips?\b|nudges?\b|steps?\b|events?\b"),
]
_UNIT_ALT = "|".join(f"(?P<{n}>{p})" for n, p in _UNITS)
_AFTER_UNIT = re.compile(rf"[\s-]*(?:{_UNIT_ALT})", re.I)
_QUANTITY = re.compile(rf"(?<![A-Za-z_\d.])({_NUM})")
_WORD_QUANTITY = re.compile(rf"\b({_WORD})\b(?=[\s-]+(?:{_UNIT_ALT}))", re.I)
_TIMES_WORD = re.compile(r"\b(twice|thrice)\b", re.I)
_POSITION = re.compile(
    rf"\b(?P<kind>bar|bars|beat|phrase)\s+(?P<a>{_NUM}|(?:{_WORD})\b)"
    rf"(?:\s*(?:–|-|to|and|through)\s*(?P<b>{_NUM}))?(?![\d/]|\.\d)(?![\s-]*(?:%|ms\b|bars?\b|beats?\b))", re.I)

_KEY_UNITS = {"ms": "ms", "pct": "pct", "percent": "pct", "bars": "bars", "bar": "bars",
              "beats": "beats", "beat": "beats", "s": "s", "sec": "s", "db": "db",
                 "bpm": "bpm", "lu": "lu", "count": "count"}


def _value(token: str) -> float:
    token = token.lower()
    if token in _WORDS:
        return float(_WORDS[token])
    if "/" in token:
        a, b = token.split("/")
        return float(a) / float(b) if float(b) else math.inf
    return float(token)


def _tolerance(token: str) -> float:
    if "." in token:
        return 0.5 * 10 ** -len(token.split(".")[1]) + 1e-9
    if token.isdigit():
        return 0.5 + 1e-9
    return 1e-6


def unit_for_key(key: str) -> Optional[str]:
    """Unit named anywhere in a key (phase_error_ms_p50, start_bar). "s" counts only
    as the suffix; in "beat_in_bar" the unit is the part before "in"."""
    parts = key.lower().split("_")
    if "in" in parts[1:]:
        parts = parts[:parts.index("in", 1)]
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] in _KEY_UNITS and (parts[i] != "s" or i == len(parts) - 1):
            return _KEY_UNITS[parts[i]]
    return None


def _mask(text: str) -> str:
    for rx in (DRILL_RE, EVENT_RE, CAMELOT_RE, _IDENTIFIERS):
        text = rx.sub(" ", text)
    return text


def extract(text: str) -> tuple[list[tuple[float, Optional[str], str]],
                                list[tuple[str, float, str]]]:
    """(quantities as (value, unit, token), positions as (kind, value, token))."""
    text = _mask(text)
    positions: list[tuple[str, float, str]] = []

    def take_position(m: re.Match) -> str:
        kind = "beats" if m["kind"].lower() == "beat" else m["kind"].lower().rstrip("s")
        for tok in (m["a"], m["b"]):
            if tok:
                positions.append((kind, _value(tok), tok))
        return " ; "

    text = _POSITION.sub(take_position, text)
    quantities: list[tuple[float, Optional[str], str]] = []
    for m in _QUANTITY.finditer(text):
        unit = _AFTER_UNIT.match(text, m.end())
        # "9-12 ms" or "16- or 32-bar": the earlier number shares the later unit.
        if not unit:
            shared = re.compile(rf"-?\s*(?:–|-|to|or|and)\s*(?:{_NUM})").match(text, m.end())
            if shared:
                unit = _AFTER_UNIT.match(text, shared.end())
        quantities.append((_value(m[1]), unit.lastgroup if unit else None, m[1]))
    for m in _WORD_QUANTITY.finditer(text):
        unit = _AFTER_UNIT.match(text, m.end())
        quantities.append((_value(m[1]), unit.lastgroup if unit else None, m[1]))
    for m in _TIMES_WORD.finditer(text):
        quantities.append((2.0 if m[1].lower() == "twice" else 3.0, "count", m[1]))
    return quantities, positions


def _pool(report: TransitionReport) -> list[tuple[float, Optional[str]]]:
    """Every number the report contains, with its unit where known."""
    pool: list[tuple[float, Optional[str]]] = []

    def add(obj: Any, unit: Optional[str] = None) -> None:
        if isinstance(obj, bool) or obj is None:
            return
        if isinstance(obj, (int, float)):
            pool.append((abs(float(obj)), unit))
        elif isinstance(obj, str):
            quantities, positions = extract(obj)
            pool.extend((v, u) for v, u, _ in quantities)
            pool.extend((v, "beats" if k == "beats" else "bars") for k, v, _ in positions)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("event_id", "event_ids", "id"):
                    continue
                add(v, unit_for_key(str(k)) or unit)
        elif isinstance(obj, (list, tuple)):
            for v in obj:
                add(v, unit)

    for step in report.steps:
        add(step.measured)
        for text in (step.label, step.target, step.note):
            add(text)
    add(report.phase_error_ms_p50, "ms")
    add(report.phase_error_ms_p95, "ms")
    add(report.tempo_error_pct, "pct")
    add(report.bass_clash_bars, "bars")
    add(report.bar_range, "bars")
    for events in (report.drift_events, report.clip_events):
        add(events)
        if events:
            add(len(events), "count")
    return pool


def _known_drill(token: str) -> bool:
    cards = catalog.load_catalog()
    return token in cards or any(token in cid.split(".")[1:] for cid in cards)


def verify(text: str, report: TransitionReport) -> tuple[bool, list[str]]:
    problems: list[str] = []
    for eid in EVENT_RE.findall(text):
        if eid not in report.event_ids:
            problems.append(f"event id {eid} is not in the report")
    for drill in DRILL_RE.findall(text):
        if not _known_drill(drill):
            problems.append(f"drill id {drill} is not in the catalogue")
    for key in CAMELOT_RE.findall(text):
        if key not in CAMELOT_RE.findall(report.key_relation or ""):
            problems.append(f"key {key} is not in the report")

    pool = _pool(report)
    quantities, positions = extract(text)
    for value, unit, token in quantities:
        tol = _tolerance(token)
        if not any(abs(value - v) <= tol and (unit is None or u is None or u == unit)
                   for v, u in pool):
            problems.append(f"number {token}{' ' + unit if unit else ''} does not match the report")
    for kind, value, token in positions:
        unit = "beats" if kind == "beats" else "bars"
        if kind == "bar":
            if report.bar_range is None:
                problems.append(f"bar {token} cited but the report has no bar range")
                continue
            lo, hi = report.bar_range
            if not math.floor(lo) <= value <= math.ceil(hi):
                problems.append(f"bar {token} is outside the report's bar range")
                continue
        if not any((abs(value - v) <= _tolerance(token) or value == math.floor(v))
                   and (u is None or u == unit) for v, u in pool):
            problems.append(f"{kind} {token} does not match the report")
    return (not problems), problems
