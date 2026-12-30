"""Grounded coach: the learner's Claude Code CLI, with a deterministic template fallback.

Claude never writes free advice into an attempt comment: it restates one measured fact
(checked here) and picks an exact quote from the drill card. The text is composed in code.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import replace
from typing import Any, Callable, Optional

from .. import catalog, theory
from ..contracts import DrillCard, StepResult, TransitionReport
from ..mastery import CUE_FADE_THRESHOLD, UNLOCK_THRESHOLD, LearnerProfile
from . import claude_code, grounding
from .template import candidate_drills, next_drill_suggestion, template_coach
from .verifier import verify

__all__ = ["coach_attempt", "plan_next_session", "ask_coach", "next_drill_suggestion", "verify"]

log = logging.getLogger(__name__)

BACKENDS = ("auto", "claude_code", "template")
FAST_MODEL = "haiku"
SMART_MODEL = "sonnet"
MAIN_LESSONS = ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8")
NOT_COVERED = ("The teacher's drill catalogue and theory lessons do not cover this. "
               "General orientation only, not from a cited source: ")

_SIGNS = """Sign conventions: offset_beats / offset_ms negative = early, positive = late.
tempo_error_pct positive = deck B is faster than deck A. phase_error_ms values are absolute
(no direction: never say ahead or behind from them)."""

ATTEMPT_SYSTEM = f"""You comment on one DJ practice attempt for a beginner. You are given the
measured report and the drill card. Fill the fields:
observation: 1 or 2 short plain sentences restating the single most important measured fact
  (a failed step before a passed one). Only facts and numbers from the report, with their
  numbers as digits, using the step's own label words and plain measurement words. NO advice, technique, explanation, cause or guess of any kind. Do not
  mention the drill id.
event_ids: the report's event ids that support that fact.
advice_quote: one clause or sentence copied character for character from the card's
  source_steps, verbatim_drill or source_success_criterion that bears on that fact, at least
  four words. Use "" if nothing in the card fits. Never paraphrase.
next_drill_id: the drill to do next, or null.
{_SIGNS}"""

PLAN_SYSTEM = """You pick the single drill for a beginner DJ's next 15-minute practice block.
Choose only from the candidate cards given, preferring the earliest lesson with weak skills
and recurring errors."""

ASK_SYSTEM = f"""You answer a beginner DJ's question using only the drill cards and theory
lessons given.
answer: short plain prose (at most 120 words), no lists, no headings. Say only what the cards,
  lessons (and the latest report, if given) support. Do not invent techniques, numbers,
  settings or button names. Do not mention event ids that are not in the report.
covered: true only if the cards or lessons answer the question. If false, answer may give only
  brief general orientation; the program labels it as not from a source.
cited_cards: ids of the drill cards you relied on.
cited_lessons: ids of the theory lessons you relied on (only if lessons are given).
quotes: exact character-for-character substrings (at least four words) that support the
  answer, from a cited card's source_steps, verbatim_drill or source_success_criterion, or
  from a cited lesson's section body or claim_quotes.
A lesson's course_inference items are this course's own advice, not sourced fact: say so if
you use one.
{_SIGNS}"""


def _backend(backend: str) -> tuple[str, list[str]]:
    """Resolve "auto". Returns (backend, problems)."""
    if backend not in BACKENDS:
        raise ValueError(f"unknown coach backend {backend!r}")
    if backend != "auto":
        return backend, []
    st = claude_code.status()
    if st["available"]:
        return "claude_code", []
    return "template", [st.get("error") or "Claude Code is not available"]


def _checked_call(prompt: str, system: str, schema: dict, model: str, effort: Optional[str],
                  check: Callable[[dict], list[str]], timeout: float) -> tuple[dict, float]:
    """Call, check, retry once with the problems listed. Returns (output, total cost)."""
    cost, problems, ask = 0.0, [], prompt
    for _ in range(2):
        reply = claude_code.run_full(ask, system, schema, model, effort,
                                     timeout * (3 if effort in ("high", "xhigh", "max") else 1))
        cost += reply.get("total_cost_usd") or 0.0
        out = reply["structured_output"]
        problems = check(out)
        if not problems:
            return out, cost
        ask = (f"{prompt}\n\nYour previous reply was:\n{json.dumps(out, ensure_ascii=False)}\n"
               f"It failed these checks: {'; '.join(problems)}. Reply again, fixing them.")
    raise claude_code.ClaudeCodeError("reply failed checking twice: " + "; ".join(problems))


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _strings(enum: Optional[list[str]] = None) -> dict[str, Any]:
    return {"type": "array", "items": {"type": "string", "enum": enum} if enum else {"type": "string"}}


def _card_dict(c: DrillCard) -> dict[str, Any]:
    keys = ("id", "title", "lesson", "evidence_label", "source_steps", "verbatim_drill",
            "source_success_criterion")
    return {k: getattr(c, k) for k in keys}


def _offerable(profile: LearnerProfile) -> list[str]:
    """Drills the coach may send the learner to: scored, unlocked, not hardware gated."""
    return [c.id for c in catalog.load_catalog().values()
            if c.scorer and c.lesson != "L0" and c.id not in catalog.HARDWARE_GATED
            and profile.lesson_unlocked(c.lesson)]


# --------------------------------------------------------------------------- attempt

def _claude_attempt(report: TransitionReport, profile: LearnerProfile, model: str,
                    effort: Optional[str]) -> dict[str, Any]:
    card = catalog.get(report.drill_id)
    if not any(s.status != "not_observed" for s in report.steps):
        raise claude_code.ClaudeCodeError("nothing was observed, so there is no fact to comment on")
    if report.grid_confidence == "unreliable":
        raise claude_code.ClaudeCodeError("the beatgrid is unreliable, so timing facts are not passed on")
    allowed = _offerable(profile)
    next_schema: dict[str, Any] = {"type": "null"}
    if allowed:
        next_schema = {"anyOf": [{"type": "string", "enum": allowed}, next_schema]}
    schema = _object({"observation": {"type": "string"}, "event_ids": _strings(),
                      "advice_quote": {"type": "string"}, "next_drill_id": next_schema})
    prompt = json.dumps({"report": report.to_dict(), "drill_card": vars(card),
                         "drills_you_may_suggest_next": allowed}, ensure_ascii=False, default=str)

    def check(out: dict) -> list[str]:
        obs, ids = out.get("observation"), out.get("event_ids")
        quote, nxt = out.get("advice_quote"), out.get("next_drill_id")
        if not (isinstance(obs, str) and isinstance(quote, str) and isinstance(ids, list)
                and all(isinstance(i, str) for i in ids)):
            return ["the reply does not match the schema"]
        problems = verify(obs, report)[1] + grounding.observation_problems(obs, ids, report)
        if quote and not grounding.quote_ok(quote, [card]):
            problems.append('advice_quote is not an exact quote of four or more words from the card; use ""')
        if nxt is not None and nxt not in allowed:
            problems.append(f"next_drill_id {nxt} is not an unlocked catalogued drill")
        return problems

    out, cost = _checked_call(prompt, ATTEMPT_SYSTEM, schema, model, effort, check, 60)
    quote, nxt = grounding.squash(out["advice_quote"]), out["next_drill_id"]
    text = out["observation"].strip()
    if quote:
        text += f' Source advice: "{quote}"'
    if nxt:
        text += f" Next: {nxt} ({catalog.get(nxt).title})."
    return {"text": text, "source": "claude_code", "verified": True, "problems": [],
            "observation": out["observation"].strip(), "advice_quote": quote,
            "next_drill_id": nxt, "model": model, "cost_usd": cost}


def coach_attempt(report: TransitionReport, profile: LearnerProfile, backend: str = "auto",
                  model: Optional[str] = None, effort: Optional[str] = None) -> dict[str, Any]:
    """{text, source: "claude_code"|"template", verified, problems, observation?, advice_quote?,
    next_drill_id?, model?, cost_usd?}. `problems` says why Claude was not used."""
    chosen, problems = _backend(backend)
    if chosen == "claude_code":
        try:
            return _claude_attempt(report, profile, model or FAST_MODEL, effort)
        except Exception as exc:  # the coach must never break a session
            log.warning("Claude Code coach unavailable, using template: %s", exc)
            problems = [str(exc)]
    text = template_coach(report, profile)
    ok, found = verify(text, report)
    return {"text": text, "source": "template", "verified": ok, "problems": problems + found}


# --------------------------------------------------------------------------- plan

def _weak(card: DrillCard, profile: LearnerProfile) -> list[str]:
    return [s for s in card.skills if profile.p_known(s) < UNLOCK_THRESHOLD]


def _reason(card: DrillCard, profile: LearnerProfile) -> str:
    weak = ", ".join(s.replace("_", " ") for s in _weak(card, profile))
    what = f"it practises {weak}, not yet mastered" if weak else "it keeps your skills in use"
    return f"{card.id} ({card.title}), lesson {card.lesson}: {what}."


def _plan_candidates(profile: LearnerProfile) -> list[DrillCard]:
    return [c for lesson in MAIN_LESSONS if profile.lesson_unlocked(lesson)
            for c in candidate_drills(profile, lesson) if _weak(c, profile)]


def plan_next_session(profile: LearnerProfile, backend: str = "auto", model: Optional[str] = None,
                      effort: Optional[str] = None) -> dict[str, Any]:
    """{drill_id, lesson, strand_b, source, reason}. strand_b is the parallel beatmatching
    drill, offered alongside and never a gate. The reason is composed in code."""
    chosen, problems = _backend(backend)
    drill_id, source = None, "template"
    candidates = _plan_candidates(profile)
    if chosen == "claude_code" and candidates:
        ids = [c.id for c in candidates]
        prompt = json.dumps({
            "candidates": [_card_dict(c) | {"skills": {s: _level(profile, s) for s in c.skills},
                                            "attempts": profile.attempts(c.id)} for c in candidates],
            "recurring_errors": profile.recurring_errors,
            "recent_attempts": [{k: h.get(k) for k in ("drill_id", "passed")}
                                for h in profile.history[-10:]]}, ensure_ascii=False)
        try:
            out, _ = _checked_call(
                prompt, PLAN_SYSTEM, _object({"drill_id": {"type": "string", "enum": ids}}),
                model or SMART_MODEL, effort,
                lambda o: [] if o.get("drill_id") in ids else ["drill_id is not a candidate"], 120)
            drill_id, source = out["drill_id"], "claude_code"
        except Exception as exc:
            log.warning("Claude Code planner unavailable, using template: %s", exc)
            problems = [str(exc)]
    if drill_id is None:
        card = next_drill_suggestion(profile)
        drill_id = card.id if card else None
    if drill_id is None:
        reason = "No unlocked drill with a scorer is left to suggest."
    else:
        reason = _reason(catalog.get(drill_id), profile)
        if source == "template" and problems and backend != "template":
            reason += f" (Chosen without Claude: {problems[0]})"
    strand = next_drill_suggestion(profile, lessons=("SB",))
    return {"drill_id": drill_id,
            "lesson": catalog.get(drill_id).lesson if drill_id else None,
            "strand_b": strand.id if strand and strand.id != drill_id else None,
            "source": source, "reason": reason}


# --------------------------------------------------------------------------- ask

_STOP = set("a an and are as at be by can do does dj for from how i if in is it me my of on or "
            "should so that the this to track tracks was what when where why with you your".split())
# Sentences about the learner's own attempt, where a direction word must match the report.
_ABOUT_ATTEMPT = re.compile(
    r"\b(?:you (?:were|started|came|launched|pressed|cut|did)|your (?:last )?(?:attempt|entry|start|"
    r"launch|cut|fade)|B (?:was|started|came|entered|launched))\b", re.I)


def _level(profile: LearnerProfile, skill: str) -> str:
    p = profile.p_known(skill)
    return "mastered" if p >= UNLOCK_THRESHOLD else "learning" if p > CUE_FADE_THRESHOLD else "weak"


def _search(question: str, drill_id: Optional[str]) -> list[DrillCard]:
    words = {w for w in re.findall(r"[a-z]+", question.lower()) if w not in _STOP and len(w) > 2}
    words |= {w[:-1] for w in words if w.endswith("s") and len(w) > 3}
    scored = []
    for c in catalog.load_catalog().values():
        title = f"{c.title} {' '.join(c.skills)}".lower().replace("_", " ")
        body = " ".join(grounding.card_texts(c)).lower()
        score = sum(3 * bool(re.search(rf"\b{w}", title)) + bool(re.search(rf"\b{w}", body))
                    for w in words) + (100 if c.id == drill_id else 0)
        if score:
            scored.append((score, c))
    return [c for _, c in sorted(scored, key=lambda x: -x[0])[:3]]


def _lessons_for(question: str, lesson_id: Optional[str]) -> list[dict[str, Any]]:
    try:
        return theory.search(question, 3, include=lesson_id)
    except Exception as exc:   # a theory problem must never break the coach
        log.warning("theory search failed: %s", exc)
        return []


def _lesson_dict(l: dict[str, Any]) -> dict[str, Any]:
    """What the model sees of a lesson. Never the quiz."""
    return {"id": l["id"], "title": l["title"], "summary": theory.plain(l["summary"]),
            "sections": [{"heading": s["heading"], "body": theory.plain(s["body"]),
                          "claim_quotes": [theory.plain(c["quote"]) for c in s.get("claims", [])]}
                         for s in l["sections"]],
            "dj_application": [{"text": theory.plain(d["text"]),
                                "course_inference": d["course_inference"]}
                               for d in l.get("dj_application", [])],
            "caveats": [theory.plain(c) for c in l.get("caveats", [])]}


def _lesson_facts(l: dict[str, Any]) -> str:
    d = _lesson_dict(l)
    return " ".join([d["title"], d["summary"], *d["caveats"],
                     *(x["text"] for x in d["dj_application"]), *theory.quotable_texts(l)])


def _template_ask(question: str, drill_id: Optional[str], problems: list[str],
                  lesson_id: Optional[str] = None) -> dict[str, Any]:
    cards = _search(question, drill_id)
    lessons = _lessons_for(question, lesson_id)
    parts = []
    if cards:
        names = "; ".join(f"{c.id}: {c.title}" for c in cards)
        parts.append(f"These drill cards look related, read them for the sourced steps: {names}.")
    if lessons:
        names = "; ".join(f"{l['id']}: {l['title']}" for l in lessons)
        parts.append(f"These theory lessons look related: {names}.")
    text = " ".join(parts) or ("No drill card matches that question; the teacher's drill "
                               "catalogue does not seem to cover it.")
    return {"text": text, "cited_cards": [c.id for c in cards],
            "cited_lessons": [l["id"] for l in lessons], "source": "template",
            "verified": True, "problems": problems}


def _with_card_facts(report: TransitionReport, cards: list[DrillCard],
                     lessons: list[dict[str, Any]] = ()) -> TransitionReport:
    """The report plus the cited cards' and lessons' text, so verify() accepts numbers from
    any of them."""
    extra = [StepResult(f"card:{c.id}", c.title, "not_observed", " ".join(grounding.card_texts(c)))
             for c in cards]
    extra += [StepResult(f"lesson:{l['id']}", l["title"], "not_observed", _lesson_facts(l))
              for l in lessons]
    keys = " ".join([report.key_relation or ""] + [e.target for e in extra])
    return replace(report, steps=report.steps + extra, key_relation=keys)


def ask_coach(question: str, profile: LearnerProfile, report: Optional[TransitionReport] = None,
              drill_id: Optional[str] = None, backend: str = "auto", model: Optional[str] = None,
              effort: Optional[str] = None, lesson_id: Optional[str] = None) -> dict[str, Any]:
    """Free-form question. {text, cited_cards, cited_lessons, source, verified, problems}.
    Quotes, numbers and ids are checked; the surrounding explanation is Claude's own summary
    and is labelled so."""
    chosen, problems = _backend(backend)
    if chosen != "claude_code":
        return _template_ask(question, drill_id, problems, lesson_id)
    cards = catalog.load_catalog()
    lessons = {l["id"]: l for l in _lessons_for(question, lesson_id)}
    base = report or TransitionReport("none", drill_id or "none", None, [])
    properties = {"answer": {"type": "string"}, "covered": {"type": "boolean"},
                  "cited_cards": _strings(list(cards)), "quotes": _strings()}
    if lessons:
        properties["cited_lessons"] = _strings(list(lessons))
    schema = _object(properties)
    prompt = json.dumps({
        "drill_cards": [_card_dict(c) for c in cards.values()],
        "theory_lessons": [_lesson_dict(l) for l in lessons.values()],
        "lesson_the_learner_is_asking_about": lesson_id if lesson_id in lessons else None,
        "learner_skills": {s: _level(profile, s) for s in (*catalog.SKILLS, *theory.SKILLS)},
        "current_drill_id": drill_id or (report.drill_id if report else None),
        "latest_report": report.to_dict() if report else None,
        "question": question}, ensure_ascii=False, default=str)

    def lesson_texts(cited_lessons: list[str]) -> list[str]:
        # cards are compared raw; only lesson text loses its Markdown and citation markers
        return [t for i in cited_lessons for t in theory.quotable_texts(lessons[i])]

    def check(out: dict) -> list[str]:
        answer, cited, quotes = out.get("answer"), out.get("cited_cards"), out.get("quotes")
        from_lessons = out.get("cited_lessons", [])
        if not (isinstance(answer, str) and isinstance(cited, list) and isinstance(quotes, list)
                and isinstance(from_lessons, list)
                and all(isinstance(x, str) for x in cited + quotes + from_lessons)):
            return ["the reply does not match the schema"]
        if not answer.strip():
            return ["the answer is empty"]
        unknown = [i for i in cited if i not in cards]
        if unknown:
            return [f"cited_cards not in the catalogue: {', '.join(unknown)}"]
        unknown = [i for i in from_lessons if i not in lessons]
        if unknown:
            return [f"cited_lessons not among the lessons given: {', '.join(unknown)}"]
        covered = out.get("covered")
        used = [cards[i] for i in cited] if covered else []
        used_lessons = [lessons[i] for i in from_lessons] if covered else []
        # lesson ids and citation markers are not numbers to check
        spoken = theory.MARKER_RE.sub(" ", theory.LESSON_ID_RE.sub(" ", answer))
        found = verify(spoken, _with_card_facts(base, used, used_lessons))[1]
        if used_lessons and not report:
            # theory talks about "bar 9 of a phrase"; there is no attempt it could misreport
            found = [f for f in found if not f.endswith("but the report has no bar range")]
        if covered:
            if not (used or used_lessons):
                found.append("covered is true but no card or lesson is cited")
            if not quotes:
                found.append("covered is true but quotes is empty")
            allowed = lesson_texts(from_lessons)
            found += [f'not an exact quote from a cited card or lesson: "{q}"'
                      for q in quotes
                      if not (grounding.quote_ok(q, used) or grounding.quote_in(theory.plain(q), allowed))]
        if report:
            for sentence in re.split(r"(?<=[.!?])\s+", answer):
                if _ABOUT_ATTEMPT.search(sentence):
                    found += grounding.direction_problems(sentence, report.steps, report)
        return found

    try:
        out, cost = _checked_call(prompt, ASK_SYSTEM, schema, model or SMART_MODEL, effort, check, 120)
    except Exception as exc:
        log.warning("Claude Code answer unavailable, using catalogue search: %s", exc)
        return _template_ask(question, drill_id, [str(exc)], lesson_id)
    answer = theory.MARKER_RE.sub("", out["answer"]).strip()
    if not out["covered"]:
        cited, from_lessons, text = [], [], NOT_COVERED + answer
    else:
        cited = list(dict.fromkeys(out["cited_cards"]))
        from_lessons = list(dict.fromkeys(out.get("cited_lessons", [])))
        lines = []
        for q in out["quotes"]:
            owner = next((i for i in cited if grounding.quote_ok(q, [cards[i]])), None)
            if owner:
                lines.append(f'- {owner} ({cards[owner].title}): "{grounding.squash(q)}"')
            else:
                q = theory.plain(q)
                owner = next(i for i in from_lessons if grounding.quote_in(q, lesson_texts([i])))
                lines.append(f'- {owner} ({lessons[owner]["title"]}): "{q}"')
        heading = " and ".join((["drill cards"] if cited else [])
                               + (["theory lessons"] if from_lessons else []))
        text = (f"{answer}\n\nFrom the {heading}:\n" + "\n".join(lines)
                + "\n(The quoted lines are checked word for word; the explanation above is "
                  "Claude's summary.)")
    return {"text": text, "cited_cards": cited, "cited_lessons": from_lessons,
            "source": "claude_code", "verified": True, "problems": [],
            "model": model or SMART_MODEL, "cost_usd": cost}
