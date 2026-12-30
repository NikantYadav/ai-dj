"""LLM layer: grounding, deadlines, fallbacks. The claude runner is always mocked."""
import json
import time

import pytest

from aidj.llm import (LLMClient, LLMConfig, candidates_for, interpret_request, library_summary, rerank,
                      rerank_detailed, request_to_filter, view)
from aidj.llm.client import MAX_TIMEOUT_S, default_runner
from aidj.llm.library import semantic_tags
from aidj.llm.request import keyword_request, schema_for
from aidj.planner.features import make_track, synthetic_library


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDJ_DATA", str(tmp_path))
    monkeypatch.delenv("AIDJ_NO_LLM", raising=False)

    def boom(*a, **k):
        raise AssertionError("a test reached the real `claude -p`")
    from djteacher.coach import claude_code
    monkeypatch.setattr(claude_code, "run", boom)
    monkeypatch.setattr(claude_code, "run_full", boom)
    monkeypatch.setattr(claude_code, "find_binary", lambda: None)


class Runner:
    """Stands in for claude -p: returns/raises/sleeps, and records what it was asked."""

    def __init__(self, reply=None, error=None, delay=0.0):
        self.reply, self.error, self.delay, self.calls = reply, error, delay, []

    def __call__(self, prompt, system, schema, model, effort=None, timeout=60):
        self.calls.append({"prompt": prompt, "system": system, "schema": schema, "model": model,
                           "effort": effort, "timeout": timeout})
        if self.delay:
            time.sleep(self.delay)
        if self.error:
            raise self.error
        return self.reply(self) if callable(self.reply) else self.reply


def make_client(runner, **cfg):
    log = []
    client = LLMClient(LLMConfig(**cfg), runner=runner, logger=lambda kind, data: log.append((kind, data)))
    return client, log


@pytest.fixture
def lib():
    kala = make_track("kala", category="bollywood", language="hindi", energy_level=5, artist="Badshah")
    kala.title = "KAALA_CHASMA"
    tracks = [
        kala,
        make_track("dil", category="punjabi", language="punjabi", energy_level=7, tags=["staple"]),
        make_track("oho", category="punjabi", language="punjabi", energy_level=9),
        make_track("rom", category="romantic_pop", language="english", energy_level=3, tags=["romantic"]),
        make_track("edm", category="electronic", language="instrumental", energy_level=8),
    ]
    tracks[0].tags = ["mixxx_bpm:equal", "offset_method:x", "era:2010s"]
    return tracks


def test_semantic_tags_hide_analysis_diagnostics(lib):
    assert semantic_tags(lib[0].tags) == ["era:2010s"]
    summary = library_summary(lib)
    assert set(summary["tags"]) == {"era:2010s", "staple", "romantic"}
    assert all(":" not in k or k.startswith("era:") for k in summary["tags"])


def test_library_summary_counts(lib):
    s = library_summary(lib)
    assert s["n_tracks"] == 5 and s["categories"]["punjabi"] == 2
    assert s["languages"]["punjabi"] == 2 and s["energy"]["9"] == 1
    assert {t["title"] for t in s["tracks"]} >= {"KAALA_CHASMA", "dil"}


# ------------------------------------------------------------------ grounding

def test_invented_hash_is_rejected_and_falls_back(lib):
    runner = Runner(reply={"track_hashes": ["deadbeef"]})
    client, log = make_client(runner)
    res = interpret_request("play something punjabi", library_summary(lib), candidates_for(lib), 5, client)
    assert res.source == "fallback" and "grounding" in res.error
    assert res.request.get("category") == ["punjabi"]            # keyword fallback took over
    (kind, rec), = log
    assert kind == "llm_call" and rec["ok"] is False and rec["fallback"] and rec["fn"] == "request_to_filter"
    assert "grounding" in rec["error"]


def test_valid_hash_returns_exactly_track_hashes(lib):
    runner = Runner(reply={"track_hashes": ["dil"], "category": ["romantic_pop"], "energy_min": 9})
    client, log = make_client(runner)
    req = request_to_filter("play dil next", library_summary(lib), candidates_for(lib), 5, client)
    assert req == {"track_hashes": ["dil"]}                       # nothing else leaks into the request
    assert log[0][1]["ok"] is True and "fallback" not in log[0][1]


def test_schema_enum_is_exactly_the_candidates_of_this_call(lib):
    runner = Runner(reply={})
    client, _ = make_client(runner)
    cands = candidates_for(lib, played=["oho", "edm"])
    interpret_request("x", library_summary(lib), cands, None, client)
    schema, prompt = runner.calls[0]["schema"], runner.calls[0]["prompt"]
    assert schema["type"] == "object"
    assert schema["properties"]["track_hashes"]["items"]["enum"] == ["kala", "dil", "rom"]
    assert "oho" not in prompt and "edm" not in prompt.split("Candidates")[1]
    assert schema["properties"]["category"]["items"]["enum"] == sorted(library_summary(lib)["categories"])


def test_unknown_filter_values_are_rejected(lib):
    runner = Runner(reply={"category": ["jazz"]})
    client, log = make_client(runner)
    res = interpret_request("some jazz", library_summary(lib), candidates_for(lib), 5, client)
    assert res.source == "fallback" and log[0][1]["ok"] is False
    assert res.request == {} and not res.understood


def test_extra_keys_are_rejected(lib):
    client, log = make_client(Runner(reply={"category": ["punjabi"], "interpretation": "punjabi!"}))
    res = interpret_request("punjabi", library_summary(lib), candidates_for(lib), 5, client)
    assert res.source == "fallback" and log[0][1]["ok"] is False


def test_filter_request_is_clean_planner_dict(lib):
    client, _ = make_client(Runner(reply={"category": ["punjabi"], "language": [], "energy_min": 8, "tags_any": []}))
    res = interpret_request("more upbeat punjabi", library_summary(lib), candidates_for(lib), 6, client)
    assert res.source == "llm" and res.request == {"category": ["punjabi"], "energy_min": 8}
    assert "Oh" not in res.summary and "category punjabi" in res.summary


def test_unmatched_filter_relaxes_deterministically(lib):
    client, _ = make_client(Runner(reply={"category": ["punjabi"], "energy_min": 10}))
    res = interpret_request("peak punjabi", library_summary(lib), candidates_for(lib), 9, client)
    assert res.request == {"category": ["punjabi"]} and res.notes == ["dropped energy window: nothing matched"]


def test_empty_vocab_and_no_candidates_leave_out_empty_enums():
    schema = schema_for((set(), set(), set()), [])
    assert schema["properties"].keys() == {"energy_min", "energy_max"}
    lib = [make_track("a"), make_track("b")]
    summary = library_summary(lib)
    assert summary["tags"] == {}
    runner = Runner(reply={"tags_any": ["x"]})
    client, _ = make_client(runner)
    res = interpret_request("hi", summary, candidates_for(lib), None, client)
    assert "tags_any" not in runner.calls[0]["schema"]["properties"]
    assert res.source == "fallback"          # the model invented a tag anyway: rejected in code


# ------------------------------------------------------------------ deadlines and outages

def test_timeout_falls_back_and_logs(lib):
    runner = Runner(reply={"category": ["punjabi"]}, delay=5)
    client, log = make_client(runner, timeout_s=1)
    started = time.monotonic()
    res = interpret_request("more punjabi", library_summary(lib), candidates_for(lib), 5, client)
    assert time.monotonic() - started < 3.5
    assert res.source == "fallback" and res.request == {"category": ["punjabi"]}
    assert "did not answer" in res.error
    assert log[0][1]["ok"] is False and log[0][1]["fallback"] is True


def test_timeout_is_capped_at_45_seconds(lib):
    runner = Runner(reply={})
    client, _ = make_client(runner, timeout_s=600)
    assert client.config.clamped_timeout() == MAX_TIMEOUT_S == 45
    assert client.config.clamped_timeout(500) == 45
    interpret_request("x", library_summary(lib), candidates_for(lib), None, client)
    assert runner.calls[0]["timeout"] == 45


def test_runner_error_never_raises(lib):
    client, log = make_client(Runner(error=RuntimeError("Claude Code error: not logged in")))
    res = interpret_request("play dil", library_summary(lib), candidates_for(lib), 5, client)
    assert res.source == "fallback" and "not logged in" in res.error
    assert log[0][1]["ok"] is False
    assert client.failures == 1


def test_disabled_client_never_calls_the_runner(lib):
    runner = Runner(reply={})
    client, log = make_client(runner, enabled=False)
    res = interpret_request("more punjabi", library_summary(lib), candidates_for(lib), 5, client)
    assert runner.calls == [] and res.request == {"category": ["punjabi"]}
    assert log[0][1]["error"] == "LLM disabled"


def test_no_client_is_pure_fallback(lib):
    assert request_to_filter("chill", library_summary(lib), candidates_for(lib), 6) == {"energy_max": 5}


def test_runner_environment_has_no_api_key(monkeypatch):
    from djteacher.coach import claude_code
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "x")
    assert not any("ANTHROPIC" in k or "TOKEN" in k for k in claude_code.clean_env())
    assert default_runner.__module__ == "aidj.llm.client"


def test_model_and_effort_are_passed_through(lib):
    runner = Runner(reply={})
    client, _ = make_client(runner, model="haiku", effort="low")
    interpret_request("x", library_summary(lib), candidates_for(lib), None, client)
    assert runner.calls[0]["model"] == "haiku" and runner.calls[0]["effort"] == "low"
    assert LLMConfig().model == "sonnet"


# ------------------------------------------------------------------ keyword fallback

def test_kala_chashma_matches_kaala_chasma(lib):
    cands = candidates_for(lib)
    vocab = (set(library_summary(lib)["categories"]), set(), set())
    for text in ("play Kala Chashma next", "kaala chasma", "can you put on kala chashma please"):
        assert keyword_request(text, vocab, cands) == {"track_hashes": ["kala"]}


def test_upbeat_and_calm_use_current_energy(lib):
    s, c = library_summary(lib), candidates_for(lib)
    assert request_to_filter("something more upbeat Punjabi", s, c, 6) == {"category": ["punjabi"], "energy_min": 7}
    assert request_to_filter("calm romantic", s, c, 6) == {"category": ["romantic_pop"], "energy_max": 5}
    assert request_to_filter("play something upbeat", s, c, 8) == {"energy_min": 9}
    # nothing is above the top energy: the window is relaxed away and nothing is understood
    assert request_to_filter("play something upbeat", s, c, 10) == {}


def test_artist_request_names_tracks_by_that_artist(lib):
    assert request_to_filter("play some Badshah", library_summary(lib), candidates_for(lib), 5) == {"track_hashes": ["kala"]}


def test_nonsense_is_not_understood(lib):
    res = interpret_request("asdf qwerty", library_summary(lib), candidates_for(lib), 5, None)
    assert res.request == {} and not res.understood


def test_candidates_exclude_played_and_current(lib):
    cands = candidates_for(lib, played=["dil"], current="oho")
    assert [c["hash"] for c in cands] == ["kala", "rom", "edm"]
    assert view(lib[0])["title"] == "KAALA_CHASMA"


# ------------------------------------------------------------------ rerank

def cands5():
    return [view(t) for t in synthetic_library(8)]


def test_rerank_accepts_a_valid_permutation():
    c = cands5()
    order = [x["hash"] for x in c][::-1]
    client, log = make_client(Runner(reply={"order": order}))
    assert rerank(c, {"target_energy": 6}, client) == order
    assert log[0][1]["ok"] is True


def test_rerank_subset_keeps_the_rest_in_optimiser_order():
    c = cands5()
    hashes = [x["hash"] for x in c]
    client, _ = make_client(Runner(reply={"order": [hashes[5], hashes[2]]}))
    out = rerank(c, {}, client)
    assert out[:2] == [hashes[5], hashes[2]] and sorted(out) == sorted(hashes)
    assert out[2:] == [h for h in hashes if h not in out[:2]]


@pytest.mark.parametrize("reply", [{"order": ["nope"]}, {"order": ["synth00", "synth00"]}, {"order": []}, {}])
def test_rerank_rejects_bad_answers_and_keeps_order(reply):
    c = cands5()
    client, log = make_client(Runner(reply=reply))
    order, source, error = rerank_detailed(c, {}, client)
    assert order == [x["hash"] for x in c] and source == "fallback" and error
    assert log[0][1]["ok"] is False


def test_rerank_only_sends_30_candidates():
    c = [view(t) for t in synthetic_library(40)]
    runner = Runner(reply=lambda r: {"order": r.calls[0]["schema"]["properties"]["order"]["items"]["enum"][:3]})
    client, _ = make_client(runner)
    out = rerank(c, {}, client)
    assert len(runner.calls[0]["schema"]["properties"]["order"]["items"]["enum"]) == 30
    assert sorted(out) == sorted(x["hash"] for x in c)           # the 10 unsent ones are kept at the end


# ------------------------------------------------------------------ lyrics (optional aidj.lyrics module)

@pytest.fixture
def fake_lyrics(monkeypatch):
    import sys
    import types
    mod = types.ModuleType("aidj.lyrics")
    mod.calls = []

    def search_lyrics(text, tracks):
        mod.calls.append((text, len(tracks)))
        return [("rom", 0.9, "abhi toh party shuru hui hai"), ("rom", 0.4, "other"), ("dil", 0.2, "meh")]
    mod.search_lyrics = search_lyrics
    monkeypatch.setitem(sys.modules, "aidj.lyrics", mod)
    return mod


def test_lyric_hits_are_added_to_the_candidates_given_to_claude(lib, fake_lyrics):
    runner = Runner(reply={"track_hashes": ["rom"]})
    client, _ = make_client(runner)
    played = ["rom"]                        # a played track is never offered, even when the lyrics match
    r1 = interpret_request("play the one that goes abhi toh party", library_summary(lib),
                           candidates_for(lib, played=played), 5, client, tracks=lib, exclude=played)
    assert fake_lyrics.calls and "rom" not in runner.calls[0]["schema"]["properties"]["track_hashes"]["items"]["enum"]
    assert r1.source == "fallback"          # Claude named a hash that was withheld: grounding rejected it
    runner = Runner(reply={"track_hashes": ["rom"]})
    client, _ = make_client(runner)
    # a hit outside the (limited) candidate list is appended, with its matching line shown to the model
    res = interpret_request("play the one that goes abhi toh party", library_summary(lib), [view(lib[1])], 5,
                            client, tracks=lib)
    enum = runner.calls[0]["schema"]["properties"]["track_hashes"]["items"]["enum"]
    assert enum == ["dil", "rom"] and 'lyric match: "abhi toh party shuru hui hai"' in runner.calls[0]["prompt"]
    assert res.request == {"track_hashes": ["rom"]} and res.source == "llm"


def test_keyword_fallback_uses_lyric_hits(lib, fake_lyrics):
    s, c = library_summary(lib), candidates_for(lib)
    assert request_to_filter("the one that goes abhi toh party", s, c, 5, None, tracks=lib) == {"track_hashes": ["rom"]}
    # a genre word without a lyric cue stays a filter request
    assert request_to_filter("upbeat punjabi", s, c, 5, None, tracks=lib) == {"category": ["punjabi"], "energy_min": 6}


def test_missing_lyrics_module_is_tolerated(lib, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "aidj.lyrics", None)           # import raises ImportError
    assert request_to_filter("chill", library_summary(lib), candidates_for(lib), 6, None, tracks=lib) == {"energy_max": 5}


def test_a_crashing_lyrics_module_is_tolerated(lib, monkeypatch):
    import sys
    import types
    mod = types.ModuleType("aidj.lyrics")
    mod.search_lyrics = lambda *a: 1 / 0
    monkeypatch.setitem(sys.modules, "aidj.lyrics", mod)
    assert request_to_filter("calm", library_summary(lib), candidates_for(lib), 6, None, tracks=lib) == {"energy_max": 5}


def test_lyric_tags_are_filterable_and_summarised(lib):
    from aidj.llm.library import with_lyric_tags
    lib[1].lyric_tags = ["family_safe", "theme:romance", "hook:aaja nachle", "explicit"]
    lib[1].lyric_lines = [object()]
    with_lyric_tags(lib)
    s = library_summary(lib)
    assert {"family_safe", "theme:romance", "explicit"} <= set(s["tags"]) and "hook:aaja nachle" not in s["tags"]
    assert s["lyrics"] == {"with_lyrics": 1, "coverage": 0.2}
    assert "family_safe" in lib[1].tags                 # the planner's matches() reads .tags
    with_lyric_tags(lib)
    assert lib[1].tags.count("family_safe") == 1
    from aidj.planner.setplan import matches
    assert matches(lib[1], {"tags_any": ["family_safe"]}) and not matches(lib[2], {"tags_any": ["family_safe"]})
    assert "family_safe" in schema_for(vocabulary_of(s), ["dil"])["properties"]["tags_any"]["items"]["enum"]


def vocabulary_of(summary):
    from aidj.llm import vocabulary
    return vocabulary(summary)


# ------------------------------------------------------------------ fallback regressions

def test_every_real_looking_title_is_found_by_its_own_name():
    """"play I Love You So" is a song, not 'love' = romantic_pop; partial titles work too."""
    titles = ["I Love You So", "Abhi Toh Party Shuru Hui Hai", "Until I Found You", "Say What", "Stay", "4th Song",
              "Sun is Shining (Lovelee Dae)", "Right Round (Feat. Ke$ha)", "Pan Jabi", "Dil Luteya", "Oh Ho Ho Ho (Remix)"]
    tracks = []
    for i, name in enumerate(titles):
        t = make_track(f"h{i}", category=["bollywood", "punjabi", "romantic_pop", "electronic"][i % 4],
                       language="english", energy_level=3 + i % 6)
        t.title = name
        tracks.append(t)
    s, c = library_summary(tracks), candidates_for(tracks)
    for t in tracks:
        assert request_to_filter("play " + t.title, s, c, 5) == {"track_hashes": [t.content_hash]}, t.title
    assert request_to_filter("play abhi toh party", s, c, 5) == {"track_hashes": ["h1"]}


def test_negation_in_the_fallback(lib):
    for t in lib:
        t.tags = [*t.tags]
    lib[1].tags.append("explicit")
    lib[2].tags.append("family_safe")
    s, c = library_summary(lib), candidates_for(lib)
    assert request_to_filter("no explicit songs", s, c, 5) == {"exclude_tags": ["explicit"]}
    assert request_to_filter("family_safe please", s, c, 5) == {"tags_any": ["family_safe"]}
    assert request_to_filter("no more punjabi", s, c, 5) == {"category": ["bollywood", "electronic", "romantic_pop"]}
    assert request_to_filter("less upbeat", s, c, 6) == {"energy_max": 5}
    assert request_to_filter("not too chill", s, c, 6) == {"energy_min": 7}


def test_exclusions_are_never_relaxed(lib):
    lib[1].tags.append("explicit")                       # dil: punjabi, explicit
    lib[2].tags.append("explicit")                       # oho: punjabi, explicit
    client, _ = make_client(Runner(reply={"category": ["punjabi"], "exclude_tags": ["explicit"]}))
    res = interpret_request("clean punjabi", library_summary(lib), candidates_for(lib), 5, client)
    assert res.request == {} and not res.understood      # nothing clean and punjabi: no silent loosening
