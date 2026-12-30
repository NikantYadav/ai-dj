"""brief -> skeleton: validation against the requested length, energies and the library vocabulary."""
import pytest

from aidj.llm import LLMClient, LLMConfig, brief_to_skeleton, library_summary, parse_minutes, plan_skeleton, validate_blocks
from aidj.llm.library import vocabulary
from aidj.llm.skeleton import schema_for
from aidj.planner.features import make_track, synthetic_library

BRIEF = "Sangeet, 2 hours, families, peak with Punjabi, a romantic slot for the couple dance"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    monkeypatch.delenv("AIDJ_NO_LLM", raising=False)
    from djteacher.coach import claude_code
    monkeypatch.setattr(claude_code, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("real claude")))


def client_for(reply, delay=0.0):
    log, calls = [], []

    def runner(prompt, system, schema, model, effort=None, timeout=60):
        calls.append((prompt, schema, timeout))
        if isinstance(reply, Exception):
            raise reply
        return reply
    return LLMClient(LLMConfig(), runner=runner, logger=lambda k, d: log.append((k, d))), log, calls


def blocks(*rows):
    return [{"name": n, "minutes": m, "energy_start": a, "energy_end": b, **f} for n, m, a, b, f in rows]


GOOD = {"total_minutes": 120, "blocks": blocks(
    ("welcome", 25, 3, 5, {"category": ["bollywood"]}), ("punjabi_peak", 45, 7, 9, {"category": ["punjabi"]}),
    ("romantic", 15, 4, 3, {"category": ["romantic_pop"]}), ("finale", 35, 8, 10, {"language": ["hindi", "punjabi"]}))}


@pytest.fixture
def summary():
    return library_summary(synthetic_library(24))


def test_parse_minutes():
    assert parse_minutes(BRIEF) == 120
    assert parse_minutes("90 min set") == 90
    assert parse_minutes("2h 30m") == 150
    assert parse_minutes("two and a half hours") == 150
    assert parse_minutes("no length here") is None


def test_valid_skeleton_is_accepted_and_scaled_to_the_request(summary):
    reply = {**GOOD, "blocks": blocks(*[(b["name"], b["minutes"] * 1.05, b["energy_start"], b["energy_end"], {})
                                        for b in GOOD["blocks"]])}
    client, log, calls = client_for(reply)
    res = plan_skeleton(BRIEF, summary, None, client)
    assert res.source == "llm" and abs(sum(b.minutes for b in res.blocks) - 120) < 0.5
    assert log[0][1]["ok"] is True and log[0][1]["fn"] == "brief_to_skeleton"
    assert "Sangeet" in calls[0][0] and calls[0][2] <= 45


def test_minutes_arg_overrides_brief(summary):
    client, _, _ = client_for({**GOOD, "total_minutes": 60, "blocks": blocks(("a", 60, 5, 6, {}))})
    res = plan_skeleton(BRIEF, summary, 60, client)
    assert res.source == "llm" and res.minutes == 60


def test_wrong_total_falls_back_to_default_skeleton(summary):
    reply = {"total_minutes": 120, "blocks": blocks(("only", 40, 5, 6, {}))}
    client, log, _ = client_for(reply)
    res = plan_skeleton(BRIEF, summary, None, client)
    assert res.source == "fallback" and "add up" in res.error
    assert [b.name for b in res.blocks][0] == "welcome_dinner"     # sangeet -> the wedding skeleton
    assert abs(sum(b.minutes for b in res.blocks) - 120) < 0.5 or sum(b.minutes for b in res.blocks) == 120
    assert log[0][1]["ok"] is False and log[0][1]["fallback"]


@pytest.mark.parametrize("bad", [
    {"category": ["jazz"]}, {"language": ["klingon"]}, {"tags_any": ["nonexistent"]},
])
def test_invented_vocabulary_is_rejected(summary, bad):
    reply = {"total_minutes": 120, "blocks": blocks(("a", 120, 5, 6, bad))}
    res = plan_skeleton(BRIEF, summary, None, client_for(reply)[0])
    assert res.source == "fallback" and "not in the library" in res.error


@pytest.mark.parametrize("e0,e1", [(0, 5), (5, 11), (5.5, 6), (-1, 3)])
def test_energies_must_be_1_to_10(summary, e0, e1):
    reply = {"total_minutes": 120, "blocks": blocks(("a", 120, e0, e1, {}))}
    res = plan_skeleton(BRIEF, summary, None, client_for(reply)[0])
    assert res.source == "fallback" and "energies" in res.error


def test_timeout_and_runner_errors_fall_back(summary):
    res = plan_skeleton("house party 60 minutes", summary, None, client_for(RuntimeError("boom"))[0])
    assert res.source == "fallback" and res.blocks[0].name == "warmup"      # party skeleton, not wedding
    assert abs(sum(b.minutes for b in res.blocks) - 60) < 0.2


def test_no_client_gives_default_skeleton(summary):
    out = brief_to_skeleton("wedding reception", summary)
    assert out[0].name == "welcome_dinner" and abs(sum(b.minutes for b in out) - 180) < 0.2


def test_duplicate_block_names_are_made_unique():
    vocab = vocabulary(library_summary(synthetic_library(8)))
    out = validate_blocks(blocks(("Peak!", 10, 5, 6, {}), ("peak", 10, 6, 7, {}), ("peak", 10, 7, 8, {})), vocab)
    assert [b.name for b in out] == ["peak", "peak_2", "peak_3"]


def test_edited_blocks_without_requested_length_keep_their_minutes():
    vocab = vocabulary(library_summary(synthetic_library(8)))
    out = validate_blocks(blocks(("a", 37, 2, 4, {"category": "punjabi"})), vocab)
    assert out[0].minutes == 37 and out[0].filters == {"category": ["punjabi"]}
    with pytest.raises(ValueError):
        validate_blocks([], vocab)
    with pytest.raises(ValueError):
        validate_blocks(blocks(("a", -5, 2, 4, {})), vocab)


def test_schema_has_no_empty_enum_when_library_has_no_tags():
    vocab = vocabulary(library_summary([make_track("a"), make_track("b")]))
    props = schema_for(vocab)["properties"]["blocks"]["items"]["properties"]
    assert "tags_any" not in props and props["category"]["items"]["enum"] == ["bollywood"]


def test_default_skeleton_is_pruned_to_the_library_vocabulary():
    summary = library_summary([make_track("a", category="bollywood"), make_track("b", category="punjabi")])
    out = brief_to_skeleton("wedding", summary)
    cats = {c for b in out for c in b.filters.get("category", [])}
    assert cats <= {"bollywood", "punjabi"} and "other" not in cats
    only = brief_to_skeleton("wedding", library_summary([make_track("a", category="electronic")]))
    assert all("category" not in b.filters or b.filters["category"] == ["electronic"] for b in only)
    assert any("category" not in b.filters for b in only)            # an emptied filter allows everything
