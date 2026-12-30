"""Every catalogue claim must trace to the research report."""
import re
from pathlib import Path

from djteacher import catalog

REPORT = (Path(__file__).parents[1] / "reports" / "AI DJ teacher with Mixxx.md").read_text(encoding="utf-8")
SCORERS = {"levels", "cue_play", "song_map", "fade", "cut", "bass_swap", "beatmatch",
           "filter_fade", "echo_out", "loop_blend", "spinback"}
CARDS = list(catalog.load_catalog().values())


def norm(s):
    return " ".join(s.split())


def urls_in(text):
    return set(re.findall(r"\]\((https?://[^)\s]+)\)", text))


def sections():
    """Report text per lesson id, split on level-3 headings."""
    out = {}
    for chunk in re.split(r"^(?=## |### )", REPORT, flags=re.M):
        head = chunk.splitlines()[0] if chunk else ""
        m = re.match(r"### Lesson (\d+)", head)
        if m:
            out["L" + m.group(1)] = chunk
        elif head.startswith("### Strand B"):
            out["SB"] = chunk
        elif head.startswith("### Optional"):
            out["OPT"] = chunk
    return out


SECTIONS = sections()


def strings(card):
    def walk(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, dict):
            for x in v.values():
                yield from walk(x)
        elif isinstance(v, list):
            for x in v:
                yield from walk(x)
    for name, value in vars(card).items():
        if name != "source_urls":
            yield from walk(value)


def quoted(text):
    straight = text.split('"')
    assert len(straight) % 2 == 1, f"unbalanced quotes: {text}"
    return straight[1::2] + re.findall("\u201c([^\u201d]*)\u201d", text)


def test_quotes_are_verbatim_in_their_lesson():
    for c in CARDS:
        section = norm(SECTIONS[c.lesson])
        spans = [s for t in strings(c) for s in quoted(t)]
        if c.verbatim_drill is not None:
            spans.append(c.verbatim_drill)
        for span in spans:
            assert norm(span) in norm(REPORT), (c.id, span)
            assert norm(span) in section, (c.id, "quote from another lesson", span)


def test_verbatim_drills_were_quoted_in_report():
    for c in CARDS:
        if c.verbatim_drill is not None:
            assert f'"{c.verbatim_drill}"' in REPORT, c.id


def test_urls_come_from_the_lesson_section():
    for c in CARDS:
        assert c.source_urls, c.id
        for u in c.source_urls:
            assert u in urls_in(REPORT), (c.id, u)
            assert u in urls_in(SECTIONS[c.lesson]), (c.id, u)


def test_scorers_labels_and_skills():
    labels = {"published exercise", "published technique", "published practice method",
              "reference", "practitioner guidance", "teacher design"}
    for c in CARDS:
        assert c.scorer is None or c.scorer in SCORERS, c.id
        assert c.evidence_label in labels, c.id
        assert set(c.skills) <= set(catalog.SKILLS), c.id
        if c.lesson in {"L9", "L10", "L11", "OPT"}:
            assert c.scorer is None, c.id
    assert {c.scorer for c in CARDS if c.scorer} == SCORERS


def test_no_published_drill_is_stated():
    for c in CARDS:
        if c.lesson in {"L0", "L9", "L10"}:
            assert "No published drill exists" in c.source_steps, c.id
            assert c.verbatim_drill is None, c.id


def test_design_numbers_are_flagged():
    for c in CARDS:
        if re.search(r"\d", c.teacher_design_choice):
            assert re.search("calibrate", c.teacher_design_choice, re.I), c.id


def test_ids_unique_and_prerequisites_exist():
    import json
    raw = json.loads((Path(catalog.__file__).with_name("drills.json")).read_text(encoding="utf-8"))
    ids = [c["id"] for c in raw["cards"]]
    assert len(ids) == len(set(ids))
    lessons = {c.lesson for c in CARDS}
    for c in CARDS:
        assert c.id.split(".")[0] == c.lesson
        assert set(c.prerequisites) <= lessons, c.id


def test_beatmatching_is_not_a_gate():
    for c in CARDS:
        if c.lesson != "SB":
            assert not {"tempo_match", "phase_lock"} & set(c.skills), c.id
            assert "SB" not in c.prerequisites, c.id


def test_strand_b_shares_no_skill_with_main_path():
    sb = {s for c in catalog.query(lesson="SB") for s in c.skills}
    main = {s for c in CARDS if c.lesson in {f"L{i}" for i in range(1, 9)} for s in c.skills}
    assert not sb & main


def test_query():
    assert [c.id for c in catalog.query(lesson="L4")] == ["L4.D8.DDJT", "L4.D8.DDJP"]
    assert all("bollywood" in c.reps for c in catalog.query(genre="punjabi"))
    assert all("cut" in c.skills for c in catalog.query(skill="cut"))
