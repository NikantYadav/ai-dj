"""The theory curriculum: one sourced JSON lesson per file (see SCHEMA.md).

`load_lessons` is strict (the test suite runs it on every shipped file). The server and
the coach use `available`, which skips broken files, so one half-written lesson cannot
take the whole curriculum down. Lessons are re-read when files change on disk.

The directory is `DJTEACHER_THEORY_DIR` if set, else `lessons/` next to this file.
"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Optional

from .. import catalog

__all__ = ["SKILLS", "TRACKS", "TheoryError", "lessons_dir", "load_lessons", "available",
           "tracks", "lesson", "public_lesson", "quiz_for", "grade", "search", "plain",
           "quotable_texts"]

log = logging.getLogger(__name__)

LESSONS_DIR = Path(__file__).resolve().parent / "lessons"
SKILLS = ("theory_rhythm", "theory_structure", "theory_harmony", "theory_sound",
          "theory_energy", "theory_genre_edm", "theory_genre_bollywood", "theory_sets")
# core first; edm and bollywood are parallel tracks after it
TRACKS = (("core", "Core"), ("edm", "EDM"), ("bollywood", "Bollywood & Punjabi"))
ID_PREFIX = {"core": "T-CORE-", "edm": "T-EDM-", "bollywood": "T-BW-"}
SOURCE_KINDS = ("academic", "encyclopedia", "educational", "practitioner", "manufacturer",
                "reference")
QUIZ_TYPES = ("mcq", "truefalse", "multi")
PRACTICE_TYPES = ("listen", "count", "tap", "mixxx_drill", "analyse")

MARKER_RE = re.compile(r"\[\s*(s\d+[a-z]?(?:\s*[,;]\s*s\d+[a-z]?)*)\s*\]")
LESSON_ID_RE = re.compile(r"\bT-(?:CORE|EDM|BW)-\d+\b")


class TheoryError(ValueError):
    """Invalid lesson files. `problems` lists every one of them."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("invalid theory lessons:\n  " + "\n  ".join(problems))
        self.problems = problems


def lessons_dir(directory: Optional[os.PathLike | str] = None) -> Path:
    return Path(directory or os.environ.get("DJTEACHER_THEORY_DIR") or LESSONS_DIR)


# --------------------------------------------------------------------------- validation

def _text(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _check_file(data: Any, stem: str) -> list[str]:
    """Problems within one lesson file (prerequisites are checked across files)."""
    if not isinstance(data, dict):
        return ["not a JSON object"]
    out: list[str] = []
    need = ("id", "track", "title", "level", "prerequisites", "skills", "summary", "sections",
            "sources", "quiz")
    missing = [k for k in need if k not in data]
    if missing:
        return ["missing fields: " + ", ".join(missing)]
    lists = ("prerequisites", "skills", "sections", "sources", "quiz", "dj_application",
             "practice", "caveats", "glossary")
    bad = [k for k in lists if not isinstance(data.get(k, []), list)]
    if bad:
        return ["these fields must be lists: " + ", ".join(bad)]

    if data["id"] != stem:
        out.append(f"id {data['id']!r} does not match the file name")
    prefix = ID_PREFIX.get(data["track"]) if isinstance(data["track"], str) else None
    if prefix is None:
        out.append(f"unknown track {data['track']!r}")
    elif not str(data["id"]).startswith(prefix):
        out.append(f"id must start with {prefix} for track {data['track']}")
    for key in ("title", "summary"):
        if not _text(data[key]):
            out.append(f"{key} is empty")
    if data["level"] not in (1, 2, 3, 4):
        out.append("level must be 1, 2, 3 or 4")
    if not data["skills"]:
        out.append("skills is empty")
    out += [f"unknown skill {s!r}" for s in data["skills"] if s not in SKILLS]
    out += [f"prerequisite {p!r} is not a lesson id" for p in data["prerequisites"]
            if not _text(p)]

    sources: set[str] = set()
    for i, s in enumerate(data["sources"]):
        where = f"sources[{i}]"
        if not isinstance(s, dict) or not _text(s.get("id")):
            out.append(f"{where} has no id")
            continue
        if s["id"] in sources:
            out.append(f"duplicate source id {s['id']}")
        sources.add(s["id"])
        out += [f"source {s['id']} has no {k}" for k in ("url", "title", "publisher")
                if not _text(s.get(k))]
        if not re.match(r"https?://", str(s.get("url", ""))):
            out.append(f"source {s['id']} url is not http(s)")
        if s.get("kind") not in SOURCE_KINDS:
            out.append(f"source {s['id']} has unknown kind {s.get('kind')!r}")

    def resolve(where: str, source: Any) -> None:
        if source not in sources:
            out.append(f"{where} cites unknown source {source!r}")

    def markers(where: str, text: Any) -> None:
        for m in MARKER_RE.finditer(text if isinstance(text, str) else ""):
            for sid in re.split(r"\s*[,;]\s*", m[1]):
                resolve(where, sid)

    def cited(where: str, item: Any) -> None:
        resolve(where, item.get("source"))
        if not _text(item.get("quote")):
            out.append(f"{where} has no quote")

    def items(key: str) -> list[tuple[str, dict]]:
        found = []
        for i, item in enumerate(data.get(key, [])):
            if isinstance(item, dict):
                found.append((f"{key}[{i}]", item))
            else:
                out.append(f"{key}[{i}] is not an object")
        return found

    markers("summary", data["summary"])
    if not data["sections"]:
        out.append("sections is empty")
    for where, sec in items("sections"):
        if not (_text(sec.get("heading")) and _text(sec.get("body"))):
            out.append(f"{where} needs a heading and a body")
        markers(where, sec.get("body"))
        claims = sec.get("claims", [])
        if not isinstance(claims, list):
            out.append(f"{where}.claims must be a list")
            continue
        for j, claim in enumerate(claims):
            if not isinstance(claim, dict) or not _text(claim.get("text")):
                out.append(f"{where}.claims[{j}] has no text")
            else:
                cited(f"{where}.claims[{j}]", claim)

    for where, item in items("dj_application"):
        if not _text(item.get("text")):
            out.append(f"{where} has no text")
        markers(where, item.get("text"))
        if not isinstance(item.get("course_inference"), bool):
            out.append(f"{where}.course_inference must be true or false")
        elif not item["course_inference"]:
            cited(where, item)
        elif item.get("source") is not None:
            resolve(where, item["source"])

    if not data["quiz"]:
        out.append("quiz is empty (dependent lessons could never unlock)")
    seen: set[str] = set()
    for where, q in items("quiz"):
        qid = q.get("id")
        if not _text(qid):
            out.append(f"{where} has no id")
        elif qid in seen:
            out.append(f"duplicate quiz id {qid}")
        else:
            seen.add(qid)
        options, answer = q.get("options"), q.get("answer")
        if q.get("type") not in QUIZ_TYPES:
            out.append(f"{where} has unknown type {q.get('type')!r}")
        if not _text(q.get("question")) or not _text(q.get("explanation")):
            out.append(f"{where} needs a question and an explanation")
        markers(where, q.get("explanation"))
        cited(where, q)
        if not (isinstance(options, list) and len(options) >= 2 and all(map(_text, options))):
            out.append(f"{where} needs at least two options")
            continue
        if not (isinstance(answer, list) and answer and len(set(map(str, answer))) == len(answer)
                and all(type(a) is int and 0 <= a < len(options) for a in answer)):
            out.append(f"{where} answer {answer!r} is not a list of valid option indexes")
        elif q.get("type") != "multi" and len(answer) != 1:
            out.append(f"{where} ({q.get('type')}) must have exactly one answer")

    drills = catalog.load_catalog()
    pids: set[str] = set()
    for where, p in items("practice"):
        pid = p.get("id")
        if not _text(pid) or pid in pids:
            out.append(f"{where} needs a unique id")
        else:
            pids.add(pid)
        if p.get("type") not in PRACTICE_TYPES:
            out.append(f"{where} has unknown type {p.get('type')!r}")
        if not _text(p.get("instructions")):
            out.append(f"{where} has no instructions")
        if not isinstance(p.get("folders", []), list):
            out.append(f"{where}.folders must be a list")
        if p.get("drill_id") is not None and p["drill_id"] not in drills:
            out.append(f"{where} drill_id {p['drill_id']!r} is not in the drill catalogue")

    for where, g in items("glossary"):
        if not (_text(g.get("term")) and _text(g.get("definition"))):
            out.append(f"{where} needs a term and a definition")
        resolve(where, g.get("source"))
        markers(where, g.get("definition"))
    for i, c in enumerate(data.get("caveats", [])):
        if not _text(c):
            out.append(f"caveats[{i}] is not text")
        markers(f"caveats[{i}]", c)
    return out


def _cross_problems(lessons: dict[str, dict]) -> list[str]:
    out = [f"{lid}: prerequisite {p} does not exist" for lid, l in lessons.items()
           for p in l["prerequisites"] if p not in lessons]
    done: set[str] = set()

    def walk(lid: str, path: tuple[str, ...]) -> None:
        if lid in path:
            out.append("prerequisite cycle: " + " -> ".join(path[path.index(lid):] + (lid,)))
            return
        if lid in done or lid not in lessons:
            return
        for p in lessons[lid]["prerequisites"]:
            walk(p, path + (lid,))
        done.add(lid)

    for lid in lessons:
        walk(lid, ())
    return out


_cache: dict[Path, tuple[tuple, dict[str, dict], list[str]]] = {}


def _read(directory: Path) -> tuple[dict[str, dict], list[str]]:
    """(valid files by id, problems of the other files)."""
    files = sorted(directory.glob("*.json"))
    stamp = []
    for f in files:
        try:
            st = f.stat()
        except OSError:
            continue
        stamp.append((f.name, st.st_mtime_ns, st.st_size))
    key = tuple(stamp)
    hit = _cache.get(directory)
    if hit and hit[0] == key:
        return hit[1], hit[2]
    good: dict[str, dict] = {}
    problems: list[str] = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            found = _check_file(data, f.stem)
        except Exception as exc:   # unreadable, not JSON, or a shape nobody expected
            found = [f"could not be read: {exc}"]
        if found:
            problems += [f"{f.name}: {p}" for p in found]
        else:
            good[data["id"]] = data
    if problems:
        log.warning("skipping invalid theory lessons: %s", "; ".join(problems))
    _cache[directory] = (key, good, problems)
    return good, problems


def load_lessons(dir: Optional[os.PathLike | str] = None) -> dict[str, dict]:
    """Every lesson by id. Raises TheoryError listing all problems."""
    good, problems = _read(lessons_dir(dir))
    problems = problems + _cross_problems(good)
    if problems:
        raise TheoryError(problems)
    return dict(good)


def available(dir: Optional[os.PathLike | str] = None) -> dict[str, dict]:
    """Like load_lessons, but skips broken files. A lesson whose prerequisite is missing
    stays in (it shows as locked)."""
    return dict(_read(lessons_dir(dir))[0])


def skipped(dir: Optional[os.PathLike | str] = None) -> list[str]:
    return list(_read(lessons_dir(dir))[1])


# --------------------------------------------------------------------------- access

def _order(l: dict) -> tuple:
    return (l["level"], [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", l["id"])])


def tracks(lessons: Optional[dict[str, dict]] = None) -> list[dict[str, Any]]:
    """[{id, title, lessons}] in teaching order: core, then edm and bollywood."""
    lessons = available() if lessons is None else lessons
    return [{"id": tid, "title": title,
             "lessons": sorted((l for l in lessons.values() if l["track"] == tid), key=_order)}
            for tid, title in TRACKS]


def lesson(id: str, lessons: Optional[dict[str, dict]] = None) -> dict[str, Any]:
    lessons = available() if lessons is None else lessons
    if id not in lessons:
        raise KeyError(f"theory lesson {id}")
    return lessons[id]


def quiz_for(id: str) -> list[dict[str, Any]]:
    """The questions without anything that gives the answer away."""
    return [{k: q[k] for k in ("id", "type", "question", "options")} for q in lesson(id)["quiz"]]


def public_lesson(id: str) -> dict[str, Any]:
    return dict(lesson(id), quiz=quiz_for(id))


def grade(id: str, answers: dict[str, list[int]]) -> dict[str, Any]:
    """A question is right only if exactly the correct options are chosen. Unanswered
    questions count as wrong."""
    data = lesson(id)
    questions = {q["id"]: q for q in data["quiz"]}
    unknown = [k for k in answers if k not in questions]
    if unknown:
        raise ValueError(f"unknown question: {', '.join(unknown)}")
    sources = {s["id"]: s for s in data["sources"]}
    rows = []
    for qid, q in questions.items():
        yours = answers.get(qid) or []
        if any(type(i) is not int or not 0 <= i < len(q["options"]) for i in yours):
            raise ValueError(f"{qid}: answers must be option numbers from 0 to {len(q['options']) - 1}")
        yours = sorted(set(yours))
        src = sources[q["source"]]
        rows.append({"qid": qid, "correct": yours == sorted(q["answer"]), "your_answer": yours,
                     "correct_answer": sorted(q["answer"]), "explanation": q["explanation"],
                     "source": {"url": src["url"], "title": src["title"]}, "quote": q["quote"]})
    return {"score": sum(r["correct"] for r in rows), "total": len(rows), "per_question": rows}


# --------------------------------------------------------------------------- search

_STOP = set("a an and are as at be but by can do does dj for from how i if in is it me my of on "
            "or should so song songs that the this to track tracks was what when where why with "
            "you your mix mixing music about explain tell".split())


def plain(text: str) -> str:
    """Lesson text without citation markers and Markdown emphasis, whitespace squashed:
    the form quotes are compared in."""
    text = MARKER_RE.sub("", text)
    text = re.sub(r"\[([^\]]*)\]\((?:https?://)[^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(?:#{1,6}|[-*+]|\d+\.|>)\s+", "", text, flags=re.M)
    text = re.sub(r"\*\*|__|`|(?<!\w)[*_](?=\w)|(?<=[\w.,!?)])[*_](?!\w)", "", text)
    text = " ".join(text.split())
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


def quotable_texts(data: dict) -> list[str]:
    """What the coach may quote: section bodies and claim quotes."""
    out = []
    for sec in data["sections"]:
        out.append(sec["body"])
        out += [c["quote"] for c in sec.get("claims", [])]
    return [plain(t) for t in out]


def search(text: str, limit: int = 3, include: Optional[str] = None) -> list[dict[str, Any]]:
    """The lessons that best match the words of `text`; `include` (a lesson id) always
    comes first."""
    words = {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOP and len(w) > 2}
    words |= {w[:-1] for w in words if w.endswith("s") and len(w) > 3}
    patterns = [re.compile(rf"\b{w}") for w in words]
    scored = []
    for data in available().values():
        title = " ".join([data["title"], *data["skills"],
                          *(g["term"] for g in data.get("glossary", [])),
                          *(s["heading"] for s in data["sections"])]).lower().replace("_", " ")
        body = " ".join([data["summary"], *quotable_texts(data)]).lower()
        score = sum(3 * bool(p.search(title)) + bool(p.search(body)) for p in patterns)
        if data["id"] == include:
            score += 1000
        if score:
            scored.append((score, data))
    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    return [d for _, d in scored[:limit]]
