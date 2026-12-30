"""Code-side checks on model output, beyond verifier.verify (numbers and ids).

Sign conventions, from the scorers:
  * offset_beats / offset_ms / a_end_after_line_beats: negative = early (before the line).
  * tempo_error_pct: positive = B is faster than A.
  * phase_error_ms_p50/p95 are absolute values: they support no direction word.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from ..contracts import DrillCard, StepResult, TransitionReport
from .verifier import CAMELOT_RE, EVENT_RE, extract

MIN_QUOTE_WORDS = 4
_NOUN = r"(?:(?:the|a|its|that|your|next|correct)\s+)*(?:(?:phrase|bar)\s+)?(?:line|phrase|bar|downbeat|boundary|one\b)"
_DIRECTIONS = {
    # family, sign the measured value must have
    ("offset", -1): rf"\bearly\b|\bearlier\b|\btoo soon\b|\bsooner\b|\brush(?:ed|ing)?\b|\bpremature\w*|\bahead\b|\bbefore\s+{_NOUN}",
    ("offset", 1): rf"\blate\b|\blater\b|\bdelay(?:ed)?\b|\bbehind\b|\blagg?\w*|\bdragg?(?:ed|ing)\b|\bafter\s+{_NOUN}",
    ("tempo", 1): r"\bfast(?:er)?\b|\bquick(?:er|ly)?\b",
    ("tempo", -1): r"\bslow(?:er|ly)?\b",
}
_ADVICE = re.compile(
    r"\b(?:try|trying|should|must|need(?:s)? to|aim(?:ing)? (?:to|for)|focus|make sure|ensure|"
    r"practi[sc]e|remember|next time|anchor(?:ing)? your|consider|you could|you can|work on|"
    r"recommend\w*|suggest\w*|instead|avoid|so that|in order to|will help|to fix|"
    r"because|due to|caused|probably|likely|which means)\b"
    r"|(?:^|[.!?;]\s+)(?:start|keep|count|wait|listen|move|press|lower|raise|use|set|bring|cue|"
    r"match|watch|hold|nudge|anchor|begin)\s", re.I)


# The only words an observation may use besides the report's own: enough to restate a
# measurement, too few to say how to mix.
_PLAIN_WORDS = set("""
a an the this that these those it its and but or nor so than then while
of on in at to for from by with within over under about around into out off up down
is are was were be been being has have had did does do not no none neither both each all any
one two three four five six seven eight nine ten eleven twelve sixteen half twice thrice first
second last next same only still again zero once
b deck track incoming outgoing your you their the
ms millisecond milliseconds percent beat bar phrase db bpm lu s sec second time times
passed pass failed fail met miss missed check step goal target threshold result attempt
measured measure measurement value observed scored recorded clip clipped clipping event
early earlier late later ahead behind fast faster slow slower before after
was started start began came entered launched pressed landed went happened occurred ran
played playing took lasted rose fell closed opened moved exited triggered stayed reached
differed differ equal equals exceeding exceeded above below between against per
long longer short shorter high higher low lower more less far near close
there here which who whom whose what when where as also yet just very only overall total
approximately approx roughly about nearly almost around exactly instead whereas compared across during
throughout per level levels jumped jump jumps rise rising fall falling change changed changes
reading readings value values amount count counted counts number numbers duration length lengths
seconds minutes beats bars phrases tracks decks steps checks times events while until since
neither either both other others another my our we i they them he she him her his
line boundary downbeat grid length offset gap error tempo phase level
too soon plus minus other
""".split())


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def unknown_words(text: str, report: TransitionReport) -> list[str]:
    """Words that are neither the report's own nor plain measurement vocabulary."""
    own: list[str] = [report.key_relation or ""]
    for step in report.steps:
        own += [step.label, step.target, step.note, *(k.replace("_", " ") for k in step.measured)]
    known = {_stem(w) for w in re.findall(r"[a-z]+", " ".join(own).lower())}
    known |= {_stem(w) for w in _PLAIN_WORDS}
    words = re.findall(r"[a-z]+", CAMELOT_RE.sub(" ", EVENT_RE.sub(" ", text)).lower())
    return list(dict.fromkeys(w for w in words if _stem(w) not in known))


def squash(s: str) -> str:
    return " ".join(s.split())


def card_texts(card: DrillCard) -> list[str]:
    return [squash(t) for t in (card.source_steps, card.verbatim_drill,
                                card.source_success_criterion) if t]


def quote_in(quote: str, texts: list[str]) -> bool:
    """Exact substring (whitespace aside) of one text, whole words, not a fragment."""
    q = squash(quote)
    if len(q.split()) < MIN_QUOTE_WORDS or q.lower().startswith("none stated"):
        return False
    rx = re.compile((r"(?<!\w)" if q[0].isalnum() else "") + re.escape(q)
                    + (r"(?!\w)" if q[-1].isalnum() else ""))
    return any(rx.search(squash(t)) for t in texts)


def quote_ok(quote: str, cards: list[DrillCard]) -> bool:
    return quote_in(quote, [t for c in cards for t in card_texts(c)])


def _signed_values(steps: list[StepResult], report: TransitionReport) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for s in steps:
        for key, value in s.measured.items():
            family = ("offset" if "offset" in key and "spread" not in key or key == "a_end_after_line_beats"
                      else "tempo" if "tempo_error" in key else None)
            if family:
                for v in value if isinstance(value, list) else [value]:
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        out.append((family, float(v)))
    if report.tempo_error_pct is not None:
        out.append(("tempo", report.tempo_error_pct))
    return out


def _about_deck_a(text: str, at: int) -> bool:
    """Is deck A the subject of the direction word at `at`? Default subject is B."""
    subjects = re.findall(r"\b(?:[Dd]eck\s+|[Tt]rack\s+)([AB])\b|\b([AB])\b(?=\s+(?:was|is|ran|played|started|came))"
                          r"|\b([AB])(?='s)|\b(outgoing|incoming)\b", text[:at])
    if not subjects:
        return False
    return next(x for x in subjects[-1] if x) in ("A", "outgoing")


def direction_problems(text: str, steps: list[StepResult], report: TransitionReport) -> list[str]:
    """Every early/late/ahead/behind/fast/slow word must agree with the measured sign."""
    signed = _signed_values(steps, report)
    stated = [(v, tok) for v, _, tok in extract(text)[0]]
    problems = []
    for (family, sign), pattern in _DIRECTIONS.items():
        for m in re.finditer(pattern, text, re.I):
            values = [v for f, v in signed if f == family]
            # if the text states a measured number, the word is about that measurement
            named = [v for v in values if any(abs(abs(v) - n) <= 0.5 * 10 ** -len(tok.partition(".")[2]) + 1e-9
                                              for n, tok in stated)]
            values = [v for v in (named or values) if v != 0]
            want = sign
            if family == "tempo" and _about_deck_a(text, m.start()):
                want = -sign
            if not values:
                problems.append(f'"{m.group()}" is not supported by any signed measurement')
            elif any((v > 0) != (want > 0) for v in values):
                problems.append(f'"{m.group()}" contradicts the sign of the measured value')
    return problems


def observation_problems(text: str, event_ids: list[str], report: TransitionReport) -> list[str]:
    """The observation must restate a measurement, with no advice, cause or grade flip."""
    problems: list[str] = []
    bad_ids = [e for e in event_ids if e not in report.event_ids]
    if bad_ids:
        problems.append(f"event_ids not in the report: {', '.join(bad_ids)}")
    if report.event_ids and not event_ids:
        problems.append("event_ids is empty; cite the event ids of the fact you state")
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
    if not sentences:
        return problems + ["observation is empty"]
    if len(sentences) > 2:
        problems.append("observation must be 1 or 2 sentences")
    advice = _ADVICE.search(text)
    if advice:
        problems.append(f'observation contains advice or a cause ("{advice.group().strip()}"); '
                        "state only the measurement, advice goes in advice_quote")
    for s in sentences:
        if not (extract(s)[0] or extract(s)[1] or EVENT_RE.search(s)
                or re.search(r"\b(?:passed|failed|not met|met|clip\w*|observed)\b", s, re.I)):
            problems.append(f'this sentence states no measured fact: "{s}"')
    cited = set(event_ids) | set(EVENT_RE.findall(text))
    steps = [s for s in report.steps if cited & set(s.event_ids)]
    observed = steps or [s for s in report.steps if s.status != "not_observed"]
    statuses = {s.status for s in observed}
    unknown = unknown_words(text, report)
    if unknown:
        problems.append(f"words not allowed in observation: {', '.join(unknown)}; "
                        "use the report's own step labels and plain measurement words")
    admits_failure = re.search(r"\b(?:fail\w*|not met|miss\w*)\b", text, re.I)
    if statuses == {"fail"} and not admits_failure and re.search(
            r"(?<!not )\b(?:passed|succeeded|on time|on the phrase|on phrase|correct(?:ly)?|good|well)\b", text, re.I):
        problems.append("the cited check failed, but the observation says it went right")
    if statuses == {"pass"} and re.search(r"\b(?:failed|missed|not met|too)\b", text, re.I):
        problems.append("the cited check passed, but the observation says it went wrong")
    return problems + direction_problems(text, observed, report)
