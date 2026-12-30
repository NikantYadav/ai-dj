# djteacher: a drill-first AI DJ teacher for Mixxx

This is the build of `reports/AI DJ teacher with Mixxx.md`. The teacher does three things:
- It watches two streams: your hands (raw MIDI from the Inpulse 200 MK3) and Mixxx's state (a telemetry mapping on a virtual MIDI port).
- It scores each attempt step by step against a closed catalogue of drills, each with a source.
- It coaches only from measured events.

## Start here: the web UI

With Mixxx closed, run:

```bash
cd ~/Desktop/dj && source .venv/bin/activate
djteacher ui            # opens http://127.0.0.1:8765 in your browser
```

1. On first use, go to **Settings** and click **Install telemetry mapping**. Mixxx must be closed for this.
2. Start Mixxx, or use **Tracks → Launch Mixxx with these**. The status bar turns green when Mixxx connects.
3. Go to **Learn path**, pick a drill and click **Practise this**.
4. Press **Start attempt** (or Space), do one transition, then press **Stop**.

You can also open the page in VS Code's Simple Browser (Ctrl+Shift+P, then "Simple Browser: Show"). Stop the teacher with Ctrl+C. Mixxx keeps running.

**AI coach.** The coach runs on Claude Code from VS Code, headless, so it uses your Claude Code login and needs no API key. Pick the models in **Settings**: one for feedback after each attempt (Haiku by default) and one for planning and **Ask the coach** (Sonnet by default). You can also set effort, or switch to the offline template coach. Every Claude reply is checked before you see it:
- Numbers and event IDs must match the measurements.
- Advice must be a verbatim quote from the drill card.
- Early/late and fast/slow wording must match the measured sign.

If a check fails, you see the template text instead.

## One-time setup

```bash
cd ~/Desktop/dj
djteacher doctor        # shows what is still wrong (the command lives in .venv/bin/: activate the venv or use the full path)
# Quit Mixxx first, then:
djteacher install       # adds the DJTeacher telemetry mapping and backs up mixxx.cfg
```

Recommended steps from the report, done by you:
1. **Install the MK3 mapping.** Run `bash djteacher/mixxx/install_mk3_community_mapping.sh`. It backs up `~/.mixxx`, clones the community MK3 mapping and copies it in. Then pick it in Preferences → Controllers. Your Inpulse currently uses the *Inpulse 300* mapping.
2. **Widen the pitch range.** Set it to at least ±10% in Preferences → Decks, as Strand B needs. It is ±8% now.
3. **Upgrade Mixxx when you can.** 2.5.6 can report stale `beat_distance` right after a seek; 2.5.7 or later fixes this.

## Every session

```bash
source .venv/bin/activate
djteacher plan                 # next drill, from your mastery
djteacher card L3.B1           # read the drill, its source and its success criterion
djteacher practice L3.B1       # then start Mixxx (restarting practice while Mixxx runs also works)
```

`practice` waits for Mixxx's telemetry. Then for each attempt:
1. Press Enter to start. The teacher marks the start and toggles Mixxx recording.
2. Do one transition.
3. Press Enter again.

Inside `practice` you can also type:
- `d L4.D8.DDJP` to switch drill.
- `a 1 8` to save deck 1's hot cue 1 as the verified downbeat anchor, with 8-bar phrases.

Drills whose source says "listen back without looking" ask you to listen before they show any numbers. The SB.D5 ear drills switch the live readout off.

**If Mixxx shows a sound-device dialog at startup,** for example because your Bluetooth headphones aren't connected, controllers stay offline until you dismiss it. The teacher keeps waiting for up to 3 minutes.

You get per-step PASS, FAIL or `--` (not observed), with measured numbers and a 1–3 sentence coach note that cites event IDs. Logs go to `data/sessions/<time>/events.jsonl`, and reports go to `reports.jsonl` in the same folder.

**Scoring rules to know**
- **One transition per attempt.** Ten fades inside one attempt are mis-scored.
- **Bar and phrase scores need an anchor.** In Mixxx, put hot cue 1 on the track's first dependable downbeat (Lesson 1). Then run `djteacher anchor <track_id> --phrase-bars 8 --verified`. Use `djteacher tracks` to see IDs and status.
- **Sync on, or quantize on deck B, means beatmatching is not observed.** This is by design.

**Other commands**

| Command | What it does |
|---|---|
| `djteacher lessons` | Lists the catalogue. Locks are advisory. |
| `djteacher playlist L2.D6 --tracks 14,16` | Writes an `.m3u` to import into Mixxx. The library database is never written. |
| `djteacher score <session_dir> L2.D6 --attempt a1` | Re-scores a recorded session. It does not change your mastery profile. |
| `djteacher observe` | Records both streams with a live phase readout. |

**Coach**
- **Template coach (default).** It is deterministic and works offline.
- **Claude Code coach (default when Claude Code is installed).** CLI flags: `--coach {auto,claude_code,template}` and `--model haiku|sonnet|opus|…`.

## Layout

| Path | What |
|---|---|
| `djteacher/contracts.py`, `protocol.py` | Shared types, beat math, and the wire protocol (SysEx out, CC commands in) |
| `djteacher/mixxx/` | Telemetry mapping (XML+JS) and the MK3 install script |
| `bridge.py`, `hands.py`, `session.py`, `observe.py` | The two observation streams on one clock, and the JSONL recorder |
| `library.py` | Read-only Mixxx DB access, track identification, per-track anchors in `data/tracks.json` |
| `scoring/` | One pure scorer per drill, validity rules, `thresholds.toml`, synthetic simulator |
| `catalog/drills.json` | 31 drill cards, each traced to the report. A test checks every quote and URL against it. |
| `coach/`, `mastery.py` | Template and Claude Code coach, grounding checks, BKT mastery, learner profile in `data/profile.json` |
| `engine.py`, `server/` | Session engine shared by CLI and UI; FastAPI server, WebSocket, static UI (`server/static/`) |
| `theory/` | Sourced theory lessons (core, EDM, Bollywood/Punjabi) with quizzes |

Run tests with `.venv/bin/pytest -q`.

## Every threshold is uncalibrated

`djteacher/scoring/thresholds.toml` holds every number. No source publishes pass/fail numbers for DJ drills. To calibrate:
1. Record your attempts.
2. Rate them blind by ear.
3. Move the thresholds until the teacher's verdicts match yours.

## What has been verified on this machine

Verified against real Mixxx 2.5.6, using a copy of your profile with silenced output:
- **Telemetry:** about 20 snapshots/s.
- **Commands:** volume, recording and gain commands work.
- **Library:** tracks were identified from it, and a live hot cue matched the DB.
- **Fade scorer:** a good fade passed. A start 2 beats late failed, measured at 1.92 beats.
- **Beatmatch scorer:** with B 0.4% fast, it measured a 0.400% tempo error and −3.98 ms/s drift. An independent calculation gave −3.99.
- **The `practice` loop end to end:** attempt marks, recording start/stop, drill switch, live anchor.
- **Reconnect:** restarting the teacher while Mixxx runs works.
- **Hand stream:** deck A's pitch-fader messages (`B1 08/28`) were read alongside Mixxx while the Inpulse 300 mapping was loaded.

The other scorers (cue_play, song_map, cut, bass_swap, filter/echo/loop/spinback) have only been tested on synthetic data. The Claude Code coach was tested live with Haiku and Sonnet, including through the UI server against real Mixxx.

## Hardware acceptance checklist (not yet verified: needs your hands and ears)

- [ ] **Controls.** Press every Inpulse control (only the pitch fader has been seen) during `djteacher observe` and check `data/sessions/*/events.jsonl`. Each control should log a `hands` event with the right `name`. The MK3 codes come from the community mapping header and were never captured from your unit.
- [ ] **Two mappings together.** Telemetry should keep flowing while the Inpulse mapping is also enabled. It was tested only with the Inpulse disabled in a profile copy.
- [ ] **One real attempt.** Do one L2.D6 fade with your hands. The timings it reports should match what you hear on the recording.
- [ ] **Latency.** Measure it with a tap-along to a metronome track, then pass `--latency-ms` for press-timing drills (L1.D3 and the cuts).
- [ ] **Pitch fader.** Its smallest `rate` step is unknown; it sets the reachable tempo-match goal.

## Deferred (later phases in the report)

These wait on the hardware tests above:
- LED cues through a forked MK3 mapping (`teacherMode`)
- Headphone voice through `[Auxiliary1]` PFL
- Demo mode with a ghost overlay
- The Lesson 9 grid audit with Beat This
- Pre-synthesised live cues


## Credits
BPM and key data provided by [GetSongBPM.com](https://getsongbpm.com).
Lyrics from [LRCLIB](https://lrclib.net).
