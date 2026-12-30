# Mixxx as a Programmable Mixing Engine for an External AI DJ (state as of 28 Dec 2026)

Scope: every practical way an external program (ideally Python) can drive Mixxx and read its state. The target setup is Mixxx 2.5.6 on Arch Linux with PipeWire, the ALSA backend and a Hercules DJControl Inpulse 200 Mk3.

**Recommended control path on stock 2.5.6 / 2.6, based on the evidence below.** Not tested end to end.
- **Commands:** Python (python-rtmidi or mido) creates a virtual ALSA-seq MIDI port. A custom Mixxx MIDI mapping (XML + JS) receives the messages and calls `engine.setValue()` / `engine.setParameter()`.
- **State:** JS `engine.makeConnection()` callbacks plus a `engine.beginTimer()` poller send `midi.sendShortMsg` / `midi.sendSysexMsg` back out of the same port to Python.
- **Track selection:** prepared playlists or the Auto DJ queue, reached through `[Library]` / `[Playlist]` navigation and `LoadSelectedTrack`. No stock API loads a file path.
- **Phase alignment:** use Mixxx's own `sync_enabled` / `beatsync` / `quantize`, so that Python never needs sample-accurate timing. With `quantize` on, `play` phase-syncs on start.
- **Port setup:** create the virtual port before launching Mixxx, and use identical in/out names.
- **Analysis import:** write `mixxxdb.sqlite` only while Mixxx is closed.

---

## 1. ControlObject system: key controls and the official reference

### Takeaway
All of Mixxx's engine state is exposed as `[Group],key` ControlObjects (COs). They are documented on the "Mixxx Controls" appendix page, and an AI DJ can do everything it needs through them: transport, tempo/sync, EQ, filter, loops, hotcues, intro/outro markers, Auto DJ and library navigation. The main gaps are loading a specific file and reading track metadata (artist/title/path), neither of which is exposed as a CO.

### Cited Findings
**Official reference.** Mixxx Controls appendix:
- [2.5 manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- [2.6 manual](https://manual.mixxx.org/2.6/en/chapters/appendix/mixxx_controls)

**`[App]` group (new in 2.4.0, replacing deprecated `[Master]` equivalents)** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `num_decks`, `num_samplers`, `samplerate`
- `audio_latency_usage`, `audio_latency_overload`, `audio_latency_overload_count`
- `indicator_250ms`, `indicator_500ms`

**`[Master]` mixer controls** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `crossfader`: −1.0..1.0, where −1 is fully left.
- `crossfader_up` / `crossfader_down` step by 1/10; the `_small` variants step by 1/100.
- `gain`: 0..1..5, the main output.
- `headGain`, `headMix`, `headSplit`, `balance`, `booth_gain`
- `[Main] vu_meter`, `vu_meter_left` / `vu_meter_right`, `peak_indicator` (2.4.0)

**No `[Mixer]` rename.** There is no `[Master]`→`[Mixer]` rename. Deprecated `[Master]` controls moved to `[App]`, `[Main]` or `[Skin]` — [2.6 manual, deprecated section](https://manual.mixxx.org/2.6/en/chapters/appendix/mixxx_controls)

**`[ChannelN]` transport** (same keys for `[PreviewDeckN]` and `[SamplerN]`) — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `play` (binary), `play_indicator`, `play_latched` (2.3.0)
- `cue_default`, `cue_gotoandplay`, `cue_point`
- `start_play`, `stop`, `eject`, `repeat`, `slip_enabled`
- `playposition`: −0.14..1.14, where 0 is the start and 1 is the end.
- `duration`: seconds.
- `track_samples`, `track_samplerate`, `track_loaded`: read-only (`track_loaded` since 2.1.0).
- `end_of_track`: read-only warning flag.

**`[ChannelN]` tempo and pitch** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `rate`: −1..1. `rateRange`: 0..4, where 0.08 means ±8%. `rate_dir`: ±1.
- `bpm`: the rate-adjusted BPM, and writable.
- `file_bpm` and `local_bpm`: read-only.
- `keylock`. `pitch`: −6..6 semitones in total. `pitch_adjust`: −3..3 semitones, reset when a track loads.
- `key`: 1–24. `file_key`. `visual_key`. `reset_key`. `sync_key`.

**`[ChannelN]` sync** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `sync_enabled`: syncs tempo plus phase, with phase depending on quantize. Holding it for 1 s or more enables sync lock.
- `sync_leader` (2.4.0; replaces deprecated `sync_master`).
- `sync_mode`: 0 off, 1 follower, 2 leader.
- `beatsync`, `beatsync_phase`, `beatsync_tempo` (1.10.0): one-shot syncs.

**`[ChannelN]` beat information** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `beat_active`: read-only. 0 means off, 1 means on a beat going forward, 2 means on a beat in reverse.
- `beat_distance`: 0..1, the phase between the previous and next beat.
- `beat_closest`: sample position.
- `bpmlock` (2.5.0), `tempo_tap` / `bpm_tap`
- `beats_translate_curpos`, `beats_translate_match_alignment`, `beats_translate_move` (2.5.0), `beats_undo_adjustment` (2.5.0)
- `beats_set_halve`, `beats_set_double`, etc. (2.5.0)
- `beats_translate_half` is new in 2.6 — [2.6 changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)

**`[ChannelN]` quantize.**
- The manual says `quantize` (binary) "snaps hot cues and loop in/out to the next beat" — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- The source shows it also affects `play`. In `EngineBuffer::slotControlPlayRequest`, a stopped→playing transition with `quantize` on calls `requestSyncPhase()`, so pressing play phase-aligns the deck to the other playing or leader deck. This does not apply when vinyl control is enabled — [enginebuffer.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/engine/enginebuffer.cpp#L776-L788)

**`[ChannelN]` hotcues** (X = 1..N) — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `hotcue_X_activate`: sets the cue if it is empty, otherwise seeks.
- `hotcue_X_set`, `_clear`, `_goto`, `_gotoandplay`, `_gotoandstop`, `_gotoandloop` (2.4.0), `_cueloop` (2.4.0)
- `hotcue_X_position`: samples, −1 if unset.
- `hotcue_X_status`: 0 unset, 1 set, 2 active (2.4.0; replaces `_enabled`).
- `hotcue_X_type`: 1 hotcue, 4 saved loop.
- `hotcue_X_color`
- New in 2.6: `hotcue_X_swap`, `sort_hotcues` — [2.6 manual](https://manual.mixxx.org/2.6/en/chapters/appendix/mixxx_controls)

**`[ChannelN]` intro/outro markers (2.3.0)** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `intro_start_position`, `intro_end_position`, `outro_start_position`, `outro_end_position`: samples, −1 if unset.
- `*_set`, `*_clear`, `*_activate`
- `*_enabled`: read-only.

**`[ChannelN]` loops** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `beatloop_size`, `beatloop_activate`, `beatloop_X_activate` / `_toggle` / `_enabled`
- `beatloop_rX_activate` (reverse, 2.5.0), `beatlooproll_X_activate`
- `loop_in`, `loop_out`, `loop_enabled` (writable since 2.4.0), `reloop_toggle`, `loop_remove`
- `loop_start_position`, `loop_end_position`
- `loop_double`, `loop_halve`, `loop_move`, `loop_scale`, `loop_anchor` (2.5.0)

**`[ChannelN]` beatjump** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `beatjump`: a real number of beats.
- `beatjump_size`, `beatjump_forward` / `_backward`
- `beatjump_X_forward` / `_backward`, for X = 0.03125..512

**`[ChannelN]` loading and mixing** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `LoadSelectedTrack`, `LoadSelectedTrackAndPlay`
- `CloneFromDeck` (2.3.0), `LoadTrackFromDeck` (2.4.0)
- `volume`, `pregain` (0..1..4), `pfl`, `mute`
- `orientation`: 0 left, 1 center, 2 right.
- `vu_meter`, `track_color`, `jog`, `scratch2`, `scratch2_enable`

**EQ and quick effect** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls); [2.6 manual](https://manual.mixxx.org/2.6/en/chapters/appendix/mixxx_controls)
- `[EqualizerRack1_[ChannelN]_Effect1]`: `parameter1` / `parameter2` / `parameter3` are low / mid / high, and `button_parameter1..3` are the kills. These replace the deprecated `filterLow` / `filterMid` / `filterHigh` and `filter*Kill`.
- `[QuickEffectRack1_[ChannelN]]`: `super1` (0..1; the default filter is centered at 0.5), `enabled`, `chain_preset_selector`.

**Effect units** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `[EffectRack1_EffectUnitN]`: `enabled`, `mix`, `super1`, `group_[ChannelN]_enable`, `group_[Master]_enable`, `group_[Headphone]_enable`, `chain_preset_selector`, `focused_effect`.
- `[EffectRack1_EffectUnitN_EffectM]`: `enabled`, `effect_selector`, `loaded_effect`, `meta`, `parameterK`, `parameterK_link_type`, `parameterK_link_inverse`.

**`[Library]`** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `MoveUp`, `MoveDown`, `MoveVertical`, `ScrollVertical`, `MoveFocus`, `GoToItem` (2.1.0)
- `focused_widget`: 0–6, writable for 1–3 (2.4.0).
- `sort_column`, `sort_order` (2.3.0)
- `AutoDjAddBottom`, `AutoDjAddTop`, `AutoDjAddReplace` (2.0.0)
- `search_history_*`, `clear_search` (2.4.0)

**`[Playlist]`** ("group to be deprecated") — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `SelectNextPlaylist`, `SelectPrevPlaylist`, `SelectNextTrack`, `SelectPrevTrack`, `SelectTrackKnob`
- `LoadSelectedIntoFirstStopped`

**`[AutoDJ]`** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `enabled`, `shuffle_playlist`, `skip_next`, `fade_now` (1.11.0)
- `add_random_track` (2.4.0)

**`[Recording]` and `[Shoutcast]`** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `[Recording] toggle_recording` and `status`
- `[Shoutcast] enabled`

**ControlPotMeter suffixes:** `_up`, `_down`, `_up_small`, `_set_default`, `_set_zero`, `_toggle` — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)

**Position units.**
- The `*_position` COs, `track_samples` and `cue_point` are in **samples**, meaning interleaved stereo samples (2 × frames) — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls).
- The DB stores cue `position` as an engine sample position too. `cuedao.cpp` converts with `FramePos::fromEngineSamplePosMaybeInvalid` and stores `length = lengthFrames * kEngineChannelCount`, even though a `schema.xml` comment says "frame values" — [cuedao.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/library/dao/cuedao.cpp); [schema.xml](https://github.com/mixxxdj/mixxx/blob/2.5/res/schema.xml)
- `beats.proto` uses `frame_position`, which is in frames — [beats.proto](https://github.com/mixxxdj/mixxx/blob/2.5/src/proto/beats.proto)

**TypeScript definitions.** 2.6 adds TypeScript definitions for Mixxx controls, which are useful for code generation — [2.6 changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)

### Inferences
- A Python CO name table can be generated from the 2.6 TypeScript definitions rather than hand-written.
- Python should convert units explicitly at each boundary:
  - CO sample positions and DB cue positions: samples = frames × 2.
  - `beats.proto`: frames.
  - Seconds: `samples / (2 × track_samplerate)`.
- Seeking to an exact time is done by setting `playposition = target_samples / track_samples`.

### Gaps
- I did not fully read the 2.6 manual page (264 KB); new 2.6 `[Library]` or `[AutoDJ]` controls may exist there.
- There is no CO for track title, artist or file path. They can only be inferred through the DB (see §5).

---

## 2. Controller scripting (JS + XML), virtual MIDI and getting state out

### Takeaway
A virtual MIDI port plus a custom JS mapping is the most robust stock route in both 2.5.6 and 2.6.
- The JS engine has no network or file I/O.
- Bidirectional communication is possible because a JS mapping can send MIDI (short messages and SysEx) back to the virtual port, so Python receives state over MIDI.
- Encode high-resolution values (BPM, positions) as 14-bit pairs or SysEx payloads, because 7-bit CCs are too coarse.

### Cited Findings
**Engine.**
- Since 2.4, mappings run in a `QJSEngine` with ES7 support but no ES6 modules — [Midi Scripting wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)
- In 2.5.6 the engine is created as `std::make_shared<QJSEngine>` with only `installExtensions(QJSEngine::ConsoleExtension)`. That gives no `XMLHttpRequest`, sockets or file API — [controllerscriptenginebase.cpp @2.5](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/scripting/controllerscriptenginebase.cpp)
- In the 2.6 branch, when built with `MIXXX_USE_QML` and the controller is in "QML mode" (used for controller screens), the engine is a `QQmlEngine`. Otherwise it is the same plain `QJSEngine` + ConsoleExtension — [controllerscriptenginebase.cpp @2.6](https://github.com/mixxxdj/mixxx/blob/2.6/src/controllers/scripting/controllerscriptenginebase.cpp)
- 2.6 adds a "screen renderer to support controllers with a screen" — [2.6 changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)

**Script API (`Q_INVOKABLE` in `controllerscriptinterfacelegacy.h`, 2.5.6)** — [header](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.h); [wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)
- Values: `getValue`, `setValue`, `getParameter`, `setParameter`, `getParameterForValue`, `reset`, `getDefaultValue`, `getDefaultParameter`, `getSetting`
- Connections: `makeConnection` and `makeUnbufferedConnection`. `connectControl` is deprecated. A connection object has `.disconnect()`, `.trigger()` and `.isConnected`.
- Other: `trigger`, `log`, `beginTimer(ms, fn, oneShot)`, `stopTimer`, `scratchEnable` / `scratchTick` / `scratchDisable`, `softTakeover`, `brake`, `spinback`, `softStart`

**2.6 additions to that API** — [header @2.6](https://github.com/mixxxdj/mixxx/blob/2.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.h); [changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- Only `softTakeoverWillIgnore`, `isBrakeActive`, `isSpinbackActive`, `isSoftStartActive` and `convertCharset` were added.
- There is no track-load or metadata API.

**MIDI output from scripts** — [wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)
- `midi.sendShortMsg(status, d1, d2)`
- `midi.sendSysexMsg(array, length)`, where the array starts with 0xF0 and ends with 0xF7.
- The input handler signature is `function(channel, control, value, status, group)`. SysEx handlers receive `(data, length)`.

**XML mapping** — [wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)
- `<controller>` contains `<scriptfiles><file filename=".." functionprefix=".."/>`.
- Each `<control>` has `<group>`, `<key>`, `<status>`, `<midino>` and `<options><Script-Binding/>`.
- SysEx input uses status 0xF0.

**Timers.** Timers have about 20 ms resolution. The wiki warns: "NEVER use busy-wait loops!" — [wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)

**Polling interval.** The controller poll interval is **5 ms on Linux** and 1 ms elsewhere: "Many Linux distros ship with the system tick set to 250Hz". The controller thread runs at `QThread::HighPriority` — [controllermanager.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/controllermanager.cpp)

**MIDI Through port.**
- In 2.5.6, ports named "MIDI Through Port…" are hidden unless Mixxx runs in developer mode — [portmidienumerator.cpp @2.5](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidienumerator.cpp)
- 2.6 adds a config key to enable it in normal sessions — [2.6 source](https://github.com/mixxxdj/mixxx/blob/2.6/src/controllers/midi/portmidienumerator.cpp); [changelog #13909](https://github.com/mixxxdj/mixxx/pull/13909)

**Open PR: `engine.loadTrack(group, path)`.** PR #16518 adds a script API to load an arbitrary file path. It reuses `PlayerManager::slotLoadLocationToPlayer`, the same path drag-and-drop uses. It is open, labelled stale, and not merged — [PR #16518](https://github.com/mixxxdj/mixxx/pull/16518)

**libremidi backend.** A WIP PR to replace PortMIDI with libremidi is open and unmerged — [PR #16135](https://github.com/mixxxdj/mixxx/pull/16135)

**Hercules mapping.** Mixxx ships `Hercules_DJControl_Inpulse_200.midi.xml` plus a script in both 2.5 and 2.6. No separate "Mk3" file exists — [res/controllers @2.6](https://github.com/mixxxdj/mixxx/tree/2.6/res/controllers)

### Inferences
- **Python side:**
  - `mido.open_ioport('AI-DJ', virtual=True)` (python-rtmidi backend) creates an ALSA sequencer client/port on Linux.
  - Mixxx's PortMidi backend uses ALSA seq on Linux, so the port should appear in Preferences → Controllers.
  - Create the virtual port **before** starting Mixxx. `Pm_Initialize()` is called only once, in the `PortMidiEnumerator` constructor, and PortMidi caches its device list at initialisation, so a port created later should not appear until Mixxx restarts. This is an inference from the code; hotplug was not tested.
  - Give the virtual input and output ports the same name. Mixxx pairs input and output into one controller only if the names match, or match after stripping a "From"/"To" prefix (`shouldLinkInputToOutput`). Without a pair there is no feedback channel.
  - Code references: [portmidienumerator.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/midi/portmidienumerator.cpp)
  - Alternatively, load `snd-virmidi`, which gives a persistent hardware-like port.
- **Encoding commands:** use NRPN, 14-bit CC pairs, or a custom SysEx `F0 7D <cmd> <group-id> <key-id> <float as 5×7-bit> F7` (0x7D is the non-commercial manufacturer ID). The JS side decodes it and calls `engine.setValue`.
- **Encoding state:** `makeConnection` on key COs (`play`, `beat_active`, `bpm`, `track_loaded`, `duration`, `playposition` throttled by a timer) sends SysEx back.
- **Worst-case latency:** roughly 5 ms poll on Linux, plus the audio buffer, plus script time. That is well under one beat (about 470 ms at 128 BPM).
- **Second controller:** the Inpulse 200 hardware mapping can stay active alongside the virtual-port mapping, because each controller has its own mapping.
- **QML-mode network route (speculative):** in a 2.6 QML-mode engine, `XMLHttpRequest` might be available, because QQmlEngine globals include it in Qt. This is speculative and untested, and mixxx-mcp's suggestion of XHR is unsupported on 2.5.

### Gaps
- No source confirms whether Mixxx 2.5.6 hot-detects ALSA seq ports created after startup.
- I did not verify that the Mixxx Inpulse 200 mapping fully supports the Mk3 hardware revision.
- There is no official statement documenting "no network I/O"; that conclusion comes from source code only.
- On `main`, the legacy script interface adds `isTrackLoaded(group)` but still has no load or metadata API — [header @main](https://github.com/mixxxdj/mixxx/blob/main/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.h). I did not check every main-only addition.

---

## 3. OSC, HTTP/REST, WebSocket and other remote APIs

### Takeaway
No released Mixxx (2.5.x or 2.6.0) has OSC, HTTP, WebSocket, MPRIS or any IPC remote API.
- Maintainers have explicitly rejected HTTP/REST servers in favour of OSC.
- The only live OSC effort is PR #14388 (liblo; addresses like `/Channel1/play`), which is open and unmerged in Dec 2026.
- Ableton Link (PR #10999) is milestoned 2.7-beta but still open.

### Cited Findings
**OSC.**
- Issue #5082, "Parameter access via OSC" (originally Launchpad 2009), is still open — [#5082](https://github.com/mixxxdj/mixxx/issues/5082)
- PR #14388 "OSC Tree/Branch/Leaf LIBLO" by Eve00000 (created Feb 2025, open) — [#14388](https://github.com/mixxxdj/mixxx/pull/14388):
  - It is the "ONLY" PR for further OSC development.
  - It is based on liblo and translates paths like `/Channel1/play`, `/Channel2_Stem1/volume` and `/QuickEffectRack1/Channel1_Stem4/super1` to COs.
  - All values are floats. `/Get/cop/...` and `/Get/cov/...` query parameter and value.
  - Preferences hold an OSC enable, UDP Port-In, Port-Out, up to 5 receiver IPs and a periodic "sync push" interval in ms.
  - It pushes pseudo-COs on track load: `TrackArtist`, `TrackTitle`, `TrackLocation`, `TrackAlbum`, `TrackBPM`.
  - A user reported in Apr 2026 that it was "working so far". It is also the base for the OSCleton app.
- Earlier OSC PRs were closed: #2062, #2064, #2078, #13662, #13714, #13835, #14181, #14238 — [search](https://github.com/mixxxdj/mixxx/pulls?q=is%3Apr+osc+in%3Atitle); [#2062](https://github.com/mixxxdj/mixxx/pull/2062); [#14238](https://github.com/mixxxdj/mixxx/pull/14238)
- An OSCQuery proof of concept by daschuer (#14229) is open; it would allow subscribing to CO updates remotely — [#14229](https://github.com/mixxxdj/mixxx/pull/14229)

**HTTP/REST — rejected.**
- PR #15904 (REST API with TLS, scoped tokens and SSE, by mccartyp) was closed unmerged on 28 Mar 2026 — [#15904](https://github.com/mixxxdj/mixxx/pull/15904)
- PR #16239 ("HTTP REST API for remote control and automation… AI-assisted DJing") was closed unmerged — [#16239](https://github.com/mixxxdj/mixxx/pull/16239)
- Maintainer ronso0's reason: "the consensus amongst Mixxx developer[s is] to not include a protocol over an HTTP server and rather focusing on supporting OSC" (referencing #4858) — [#16239 comment](https://github.com/mixxxdj/mixxx/pull/16239)
- Tuxist's "Httpremote" PRs #14647 and #16682 were also closed unmerged — [#14647](https://github.com/mixxxdj/mixxx/pull/14647); [#16682](https://github.com/mixxxdj/mixxx/pull/16682)
- mccartyp's fork with the REST API still exists, along with a Bitfocus Companion module — [mccartyp/mixxx](https://github.com/mccartyp/mixxx); [issue #15741](https://github.com/mixxxdj/mixxx/issues/15741)

**Other channels.**
- MPRIS / NowPlaying.txt / ListenBrainz (#3483) was closed unmerged — [#3483](https://github.com/mixxxdj/mixxx/pull/3483)
- "Mixxx status files" (#13157), which writes artist/title to a JS file, is open and unmerged — [#13157](https://github.com/mixxxdj/mixxx/pull/13157)
- Ableton Link (#10999) is open with milestone 2.7-beta — [#10999](https://github.com/mixxxdj/mixxx/pull/10999)
- "Midi Clock Out" (#14395) is an open feature request — [#14395](https://github.com/mixxxdj/mixxx/issues/14395)

### Inferences
- The OSC PR branch is the most realistic network path if the user is willing to build Mixxx from a PR branch: python-osc on UDP, with push-on-change state. Otherwise, design the system around the MIDI bridge with a swappable transport layer, so OSC can replace it once #14388 lands.
- Building mccartyp's REST fork gives an HTTP + SSE API with a deck, playlist and Auto DJ schema. It is unsupported upstream and tied to an older base.

### Gaps
- There is no timeline for OSC merging; it is not in the 2.7 changelog yet ([CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)).
- I did not check Zulip discussions.

---

## 4. Auto DJ, and loading a specific track (key design constraint)

### Takeaway
Auto DJ is a simple crossfader automator:
- It uses the first pair of opposing decks.
- It works from the hidden "Auto DJ" playlist, plus random crates.
- It has four transition modes in 2.5 and adds a fifth in 2.6.
- It ignores volume, frequency content and rhythm.

An AI DJ can use it as a fallback, or as a queue-and-load mechanism, while doing its own EQ, filter and sync work.

**Loading a specific track is the main constraint.** Stock 2.5.6 and 2.6 have no runtime "load file X into deck N" API (CO, script or network). Loading works only from the current library selection, and no CO reports which library row is selected.

### Cited Findings
**Requirements and behaviour** — [2.5 manual, Auto DJ](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx#auto-dj)
- At least one deck must be oriented left and one right; Auto DJ uses "the first two opposing decks" it finds.
- It "does not check which decks are visible".
- The crossfader stays where it is when Auto DJ is disabled.

**Transition modes in 2.5** (`TransitionMode` enum: `FullIntroOutro`, `FadeAtOutroStart`, `FixedFullTrack`, `FixedSkipSilence`) — [autodjprocessor.h @2.5](https://github.com/mixxxdj/mixxx/blob/2.5/src/library/autodj/autodjprocessor.h); [manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx#auto-dj)
- **Full Intro + Outro** (default): the shorter of outro and intro sets the crossfade length, and both play in full.
- **Fade At Outro Start**: the starts are aligned, and a long outro gets cut.
- **Full Track** and **Skip Silence**: fixed time in seconds, ignoring cues. Skip Silence trims at −60 dBFS.
- Intro start and outro end are auto-placed at the first and last sound at −60 dBFS. You set intro end and outro start yourself.

**2.6 additions** — [2.6 changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- New mode "Skip Silence, Start with Xfader centered" — [#13628](https://github.com/mixxxdj/mixxx/pull/13628). The brief's "Skip silence start full volume" probably refers to this; it is not in 2.5.
- Option to re-center the crossfader on disable — [#13303](https://github.com/mixxxdj/mixxx/pull/13303)
- Fix for Auto DJ sometimes stopping at the end of a track — [#16885](https://github.com/mixxxdj/mixxx/pull/16885)
- Reset when deck orientation changes, and a confirm dialog for queue replace.

**Sources and options** — [manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx#auto-dj)
- Auto DJ crates act as random sources; with none set, the whole library is used.
- Preferences: auto-add a random track below a minimum queue count, and "Re-queue tracks after playback".

**Limitation** — [manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx#auto-dj)
- It "ignores track volume, frequency content, and rhythm" and is "not meant to replace a human DJ".

**External control** — [controls manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls); [playlistdao.h](https://github.com/mixxxdj/mixxx/blob/2.5/src/library/dao/playlistdao.h)
- COs: `[AutoDJ] enabled`, `fade_now`, `skip_next`, `shuffle_playlist`, `add_random_track`; `[Library] AutoDjAddTop`, `AutoDjAddBottom`, `AutoDjAddReplace`.
- **Loading** — [controls manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls); [header diff 2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.h) vs [2.6](https://github.com/mixxxdj/mixxx/blob/2.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.h); [PR #16518](https://github.com/mixxxdj/mixxx/pull/16518)
  - The only loading COs are `LoadSelectedTrack`, `LoadSelectedTrackAndPlay`, `[Playlist] LoadSelectedIntoFirstStopped`, `LoadTrackFromDeck` and `CloneFromDeck`. No script API loads a path in 2.5.6 or 2.6. `engine.loadTrack(group, path)` exists only in open, stale PR #16518.
  - At startup, files given as positional command-line arguments are loaded "into the next virtual deck" (`mixxx a.mp3 b.mp3`). That covers launch only — [cmdlineargs.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/util/cmdlineargs.cpp)
- In the DB, the Auto DJ queue is the `Playlists` row with `hidden = 1` (`PLHT_AUTO_DJ`). History/set-log playlists are `hidden = 2` (`PLHT_SET_LOG`). Tracks are in `PlaylistTracks(playlist_id, track_id, position)`.

### Inferences
**Hybrid strategy.**
- Python pre-writes the Auto DJ playlist in the DB while Mixxx is closed, or adds tracks at runtime with `[Library]` navigation plus `AutoDjAddBottom`.
- With Auto DJ enabled, Mixxx loads and starts tracks reliably, which solves the "load a specific track" gap.
- Python then rides EQ and filter during the crossfade, and can trigger `fade_now` at a beat-aligned moment chosen from `beat_distance` and phrase analysis.
- Auto DJ's crossfade is time-based and not beat-aware, so `sync_enabled` on both decks is still needed.
- To fully own transitions, disable Auto DJ and instead use the queue only as a source: navigate with `[Playlist] SelectNextTrack` and `LoadSelectedIntoFirstStopped` or `[ChannelN] LoadSelectedTrack`.
- **Options for loading specific tracks:**
  - **A.** Pre-order a playlist or the Auto DJ queue (DB write with Mixxx closed). The AI then walks it in order.
  - **B.** Navigate blind at runtime: focus the tracks table (`[Library] focused_widget=3`), move with `MoveVertical`, load, then **confirm** by matching `duration`, `file_bpm` and `track_samples / track_samplerate` against a read-only DB query, and retry if wrong.
  - **C.** Build Mixxx with PR #16518 (`engine.loadTrack`) or OSC PR #14388.
  - **D.** Re-plan live by adding to the Auto DJ queue with `AutoDjAddTop`/`AutoDjAddBottom` after navigating.
- **Consequence:** because DB writes need Mixxx closed (§5), the AI **cannot freely re-plan the set live through the DB**. Live re-planning must go through B, D or a custom build.

### Gaps
- I found no documentation of negative transition times in the 2.5 manual.
- I did not read the 2.6 manual Auto DJ chapter.
- I found no CO that reads back the selected library row or the loaded track's id or path. That is why runtime navigation needs the confirm step.

---

## 5. Library database (mixxxdb.sqlite): location, schema, writing and importing analysis

### Takeaway
The library is a plain SQLite file at `~/.mixxx/mixxxdb.sqlite` on Linux. Mixxx does not use XDG folders, and `--settings-path` overrides the location.
- Beatgrids and keys are protobuf blobs; cues are rows.
- External analysis can be imported by writing these tables, but only safely while Mixxx is not running, because Mixxx caches track objects. Back up first.

### Cited Findings
**Location.**
- Linux keeps `$HOME/.mixxx` ("We are not ready to switch to XDG folders under Linux", #8090) — [cmdlineargs.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/util/cmdlineargs.cpp)
- The default file name is `mixxxdb.sqlite`, inside the settings path — [mixxxdb.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/database/mixxxdb.cpp)

**Schema** (`res/schema.xml`, revisions 1–39) — [schema.xml](https://github.com/mixxxdj/mixxx/blob/2.5/res/schema.xml)
- `track_locations(id, location UNIQUE, filename, directory, filesize, fs_deleted, needs_verification)`
- `library(id, artist, title, album, genre, location → track_locations.id, duration, samplerate, bpm, key, key_id, replaygain, replaygain_peak, beats BLOB, beats_version, beats_sub_version, bpm_lock, keys BLOB, keys_version, keys_sub_version, rating, timesplayed, last_played_at, color, mixxx_deleted, source_synchronized_ms, …)`
- `cues(id, track_id, type, position, length, hotcue, label, color)`
- `Playlists(id, name, position, hidden, locked, date_created, date_modified)`
- `PlaylistTracks(playlist_id, track_id, position, pl_datetime_added)`
- `crates`, `crate_tracks`; `crates.autodj_source` marks Auto DJ source crates.
- `track_analysis`, `directories`, `settings`

**Cue types** (`enum class CueType`) — [cueinfo.h](https://github.com/mixxxdj/mixxx/blob/2.5/src/track/cueinfo.h)
- 0 Invalid, 1 HotCue, 2 MainCue, 3 Beat (unused), 4 Loop, 5 Jump, 6 Intro, 7 Outro, 8 N60dBSound (the audible range, not shown to the user).

**Hotcue numbering.**
- The DB `hotcue` field is 0-based (`kFirstHotCueIndex = 0`; −1 means no hotcue). CO `hotcue_1_*` maps to DB index 0 — [cueinfo.h @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/track/cueinfo.h); [cuecontrol.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/engine/controls/cuecontrol.cpp)
- `position` and `length` are stored as engine samples (frames × 2), and loops need length > 0 — [cuedao.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/library/dao/cuedao.cpp)

**Beats blob** — [beats.proto](https://github.com/mixxxdj/mixxx/blob/2.5/src/proto/beats.proto); [beats.h @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/track/beats.h)
- proto2 package `mixxx.track.io`.
- `BeatGrid { Bpm bpm; Beat first_beat }` and `BeatMap { repeated Beat beat }`, where `Beat { int32 frame_position; bool enabled; Source source }`.
- `Source` is ANALYZER, FILE_METADATA or USER.
- `beats_version` strings: `"BeatGrid-1.0"`, `"BeatGrid-2.0"`, `"BeatMap-1.0"`.

**Keys blob** — [keys.proto](https://github.com/mixxxdj/mixxx/blob/2.5/src/proto/keys.proto)
- `mixxx.track.io.key.KeyMap { global_key (ChromaticKey 1..24: C_MAJOR=1 … B_MAJOR=12, C_MINOR=13 … B_MINOR=24), global_key_text, repeated KeyChange{frame_position,key}, source }`

**Community tooling.**
- "cratekeeper" describes itself as "The one way into Mixxx's database: a mod host that writes only while Mixxx is closed" — [druppin/cratekeeper](https://github.com/druppin/cratekeeper)
- "MixxxPreflight" checks hot cues, key and BPM against audio tags — [y9295915-pixel/MixxxPreflight](https://github.com/y9295915-pixel/MixxxPreflight)

### Inferences
- **Do not write while Mixxx runs.** Mixxx holds cached `Track` objects in `GlobalTrackCache` and saves them back to the DB when they are evicted (`saveEvictedTrack`), which can overwrite external edits — [globaltrackcache.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/track/globaltrackcache.cpp). Write with Mixxx closed, wrap writes in a transaction, and back up `mixxxdb.sqlite` first.
- **Reading at runtime is fine.** Open the DB read-only, e.g. `sqlite3 'file:…?mode=ro'`, to resolve a deck's loaded track. Match `duration`, `file_bpm` and `track_samples` against `library` rows, or use history playlists (`hidden=2`), which get rows as tracks play.
- **Importing a constant-BPM grid:** serialize `BeatGrid` with `bpm` and `first_beat.frame_position` (frames), set `beats_version='BeatGrid-2.0'`, set `bpm` to match, and optionally set `bpm_lock=1` to stop re-analysis.
- **Importing a variable-tempo grid:** use `BeatMap-1.0`.
- **Importing cues:** insert `cues` rows (type 1 for hotcues, 6 and 7 for intro and outro) with positions in engine samples. For intro/outro, `position` is the start and `length` is the span.
- **Safer path:** use metadata Mixxx itself imports (Serato file tags, or the Rekordbox/Serato library features), so Mixxx does the writing.
  - Mixxx 2.5.6 has Serato tag importers for beatgrids and cue info, which suggests that writing Serato `Markers2`/`BeatGrid` tags with an external tool could bring analysis in through Mixxx's own code. Code: `src/track/serato/beatsimporter.cpp`, `cueinfoimporter.cpp`, `markers2.cpp`, `tags.cpp`, used from `track.cpp` — [serato dir @2.5.6](https://github.com/mixxxdj/mixxx/tree/2.5.6/src/track/serato)
  - Not verified: when import is triggered, e.g. first add or a "re-import metadata from file" action.

### Gaps
- I found no official wiki or forum statement on concurrent DB writes; the "close Mixxx" rule is an inference supported by cratekeeper's design.
- I did not verify whether Mixxx imports Serato GEOB beatgrid and cue tags from files in 2.5.x. It has Serato tag code, but that was not checked in this research.
- I did not determine exactly how intro/outro `length` is interpreted at the boundaries.

---

## 6. Mixxx's own analysis (beats, key, loudness) and overriding it

### Takeaway
- **Beats:** Queen Mary DSP (`TempoTrackV2` + `DetectionFunction`), with a SoundTouch alternative. 2.6 "improves beat detection".
- **Key:** Queen Mary is the default analyzer; KeyFinder is optional.
- **Loudness:** ReplayGain 2.0 via libebur128 at a −18 LUFS reference.

All results live in the DB, so a better external analyzer (e.g. madmom/beat_this for downbeats) can override them (§5). Downbeats and phrases are not modelled in Mixxx's beatgrid at all.

### Cited Findings
**Analyzer plugins** — [plugins dir](https://github.com/mixxxdj/mixxx/tree/2.5/src/analyzer/plugins); [analyzerqueenmarybeats.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/analyzer/plugins/analyzerqueenmarybeats.cpp)
- `analyzerqueenmarybeats`, `analyzersoundtouchbeats`, `analyzerqueenmarykey`, `analyzerkeyfinder`.
- QM beats uses `TempoTrackV2` and `DetectionFunction` with a 0.01161 s step.

**Default key analyzer.** `analyzerkey.cpp` pushes QueenMaryKey first ("First one below is the default"), then KeyFinder — [analyzerkey.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/analyzer/analyzerkey.cpp)

**ReplayGain.** `kReplayGain2ReferenceLUFS = -18` via `ebur128` — [analyzerebur128.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/analyzer/analyzerebur128.cpp)

**2.6 changes** — [2.6 changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- "Improve beat detection" — [#15127](https://github.com/mixxxdj/mixxx/pull/15127), [#15067](https://github.com/mixxxdj/mixxx/pull/15067), [#15657](https://github.com/mixxxdj/mixxx/pull/15657), [#15076](https://github.com/mixxxdj/mixxx/pull/15076)
- "Add analyser support for stem"
- Search filters for locked and constant BPM.
- The AnalyzerKey fix "only weight the global key over the analyzed part in fast analysis" is listed under **2.5.7**, not 2.6 — [CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)

**Runtime beatgrid edits** are possible through COs: `beats_translate_*`, `beats_adjust_faster` / `slower`, `beats_set_*`, `bpmlock`, `beats_undo_adjustment` — [controls manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)

### Inferences
- The AI DJ should compute its own downbeats, phrases (16/32 bars), energy and vocal activity externally.
- It should then either push a corrected grid into the DB before the set, or align at runtime with `beats_translate_curpos` / `beats_translate_move`.
- Phrase boundaries can be encoded as hotcues or intro/outro cues so that Auto DJ and the AI can use them.

### Gaps
- I found no quantitative accuracy benchmarks for Mixxx's QM beat or key detection.

---

## 7. Stems (2.6)

### Takeaway
Mixxx 2.6.0 (21 Dec 2026) plays NI STEM files (`.stem.mp4`, AAC or ALAC through FFmpeg) with up to four stems per deck.
- Each stem has its own COs (`[ChannelN_StemM] volume`, `mute`, `color`) and its own quick effect (`[QuickEffectRack1_[ChannelN_StemM]]`).
- Mixxx does not separate stems itself.

The AI DJ would need to pre-render `.stem.mp4` files, e.g. Demucs plus an NI stem container tool, to get vocal-swap or drums-only transitions.

### Cited Findings
**Format and engine** — [CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md); [2.6 release post](https://mixxx.org/news/2026-12-21-mixxx-2_6-released)
- 2.6.0 adds "support for playing NI STEM files (.stem.mp4) using FFmpeg for ALAC and AAC", stem controls and waveforms, analyser support for stems, quick effect on stems, and cloning of stem decks.
- "Multithreaded Rubberband (Smooth keylock support)" keeps the stems in sync.

**Controls** — [2.6 manual](https://manual.mixxx.org/2.6/en/chapters/appendix/mixxx_controls)
- `[ChannelN] stem_count`: 0, or 2..4; read-only; new in 2.6.0; 0 means the deck is not a stem deck.
- `[ChannelN_StemM]`: `volume`, `mute`, `color` (read-only, 2.6.0).
- `[QuickEffectRack1_[ChannelI_StemJ]]`: `super1`, `enabled`, `chain_preset_selector`, plus `_Effect1` parameters.
- `[Waveform] stem_split_tracks` and `[Skin] show_stem_controls` (2.6.0).

**No built-in separation.**
- Stem separation is not built in; a GSoC 2025 project explored running Demucs inside Mixxx — [Digital DJ Tips](https://www.digitaldjtips.com/mixxx-2-6-stems/); [ubuntuhandbook](https://ubuntuhandbook.org/index.php/2026/12/mixxx-2-6-0-released-with-stem-mixing-support/)
- I did not verify this against a primary Mixxx source.

**Beta history.** The 2.6 beta was released 11 May 2025 — [mixxx.org](https://mixxx.org/news/2025-05-11-mixxx-2_6_beta-released)

**Open PR.** "Cues & Loops upgrade for Stems" (#13759) is open — [#13759](https://github.com/mixxxdj/mixxx/pull/13759)

### Inferences
- For an AI DJ, stems allow transitions such as "mute incoming vocals until the outgoing vocal ends" and "swap basslines at the phrase boundary". The control is `[ChannelN_StemM] volume`, with `mute` for hard cuts. This requires upgrading from 2.5.6 to 2.6.x.

### Gaps
- Stem M ordering (drums, bass, other, vocals) follows the NI container order, which I did not verify in source.
- I did not determine whether stems can be applied to non-stem files at runtime (they cannot, per the release notes, but that is not definitive).

---

## 8. Effects and how to control them

### Takeaway
- Every deck has a fixed EQ rack and a quick-effect slot (filter by default).
- There are four effect units, each with three effect slots. They are routable per deck and fully CO-addressable.
- 2.6 improves effect quality, and there is a VST plugin request (#9019, open).

### Cited Findings
**Control structure** — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls); [2.6 manual](https://manual.mixxx.org/2.6/en/chapters/appendix/mixxx_controls)
- EQ: `[EqualizerRack1_[ChannelN]_Effect1] parameter1/2/3`, with kills on `button_parameter1/2/3`.
- Filter: `[QuickEffectRack1_[ChannelN]] super1`.
- Effect units: `[EffectRack1_EffectUnitN] mix`, `super1`, `group_[ChannelN]_enable`, `chain_preset_selector`.
- Effect slots: `[EffectRack1_EffectUnitN_EffectM] loaded_effect` (index), `effect_selector`, `parameterK`, `meta`, `enabled`.
- `[Master] num_effectsavailable` (2.1.0).

**Changes and requests**
- 2.6: effects "improved sound quality and usability", plus a control to show/hide the effect/chain preset popup (#15984) — [2.6 release](https://mixxx.org/news/2026-12-21-mixxx-2_6-released); [changelog](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- VST effect plugin support is an open issue — [#9019](https://github.com/mixxxdj/mixxx/issues/9019)

### Inferences
- The AI should use chain presets saved in the GUI, e.g. Unit1 = Echo, Unit2 = Reverb, and switch them with `chain_preset_selector`. Selecting effects by index with `loaded_effect` is fragile, because the index depends on the list of available effects.
- Typical transition automation:
  - Ramp the outgoing `[QuickEffectRack1_[ChannelA]] super1` 0.5→0.1 (low-pass) while bringing the incoming deck's low EQ up from about 0.
  - Do the bass swap by setting `parameter1` on both decks at a phrase boundary.
  - Do echo-out by enabling the echo unit on the outgoing deck and cutting its `volume` on a downbeat.

### Gaps
- I did not compile the full list of built-in effect names for 2.6, e.g. Echo, Reverb, Flanger, Filter, Bitcrusher, Autopan, Phaser, Tremolo, Moog Ladder, Loudness Contour, Metronome, Compressor, Glitch, and their parameter indices.

---

## 9. Releases as of Dec 2026

### Takeaway
- The current stable release is **Mixxx 2.6.1** (22 Dec 2026), a hotfix for **2.6.0** (21 Dec 2026).
- **2.5.7** (19 Dec 2026) concludes the 2.5 series.
- **2.7** is unreleased (main). It has the PipeWire backend merged, and Ableton Link is milestoned for it.
- There is no 3.0 release.
- The user's 2.5.6 lacks a 2.5.7 fix for beat-phase COs after a seek, which matters for an external controller.

### Cited Findings
**Releases** — [mixxx.org/news](https://mixxx.org/news/)
- "Mixxx 2.6 Released" (21 Dec 2026) — [post](https://mixxx.org/news/2026-12-21-mixxx-2_6-released)
- "Mixxx 2.5.7 Released" (19 Dec 2026) — [post](https://mixxx.org/news/2026-12-19-mixxx-2_5_7-released)

**Changelog dates and the 2.7 entry** — [CHANGELOG.md](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- 2.5.6: 2026-03-25 (2.5.5 skipped). 2.5.4: 2025-12-14. 2.5.3: 2025-09-02. 2.5.2: 2025-06-13. 2.5.1: 2025-04-27. 2.5.0: 2024-12-24.
- "2.7.0 (Unreleased)"

**2.6.1.**
- The official 2.6 post says "Mixxx 2.6.1 fixes a library search/playlist switching regression in 2.6.0" — [2.6 post](https://mixxx.org/news/2026-12-21-mixxx-2_6-released)
- The 2.6-branch CHANGELOG has "2.6.1 (2026-12-22)" — [CHANGELOG @2.6](https://github.com/mixxxdj/mixxx/blob/2.6/CHANGELOG.md)
- The 2.6 branch also contains the #17663 beat_distance-after-seek fix — [CHANGELOG @2.6](https://github.com/mixxxdj/mixxx/blob/2.6/CHANGELOG.md)

**2.5.7 fix (important for the user on 2.5.6).** "Ensure correct values for `beat_next`, `beat_closest` and `beat_distance` after seek" ([#17663](https://github.com/mixxxdj/mixxx/pull/17663)) is listed in the 2.5.7 section — [CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)

**PipeWire backend.** The GSoC 2026 PipeWire backend (#16590) was merged into main on 8 Jul 2026 and is absent from the 2.6.0 changelog, so it is 2.7 material — [#16590](https://github.com/mixxxdj/mixxx/pull/16590); [GSoC post](https://mixxx.org/news/2026-08-24-gsoc-2026-pipewire-support)

**Other 2.6 items** — [CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- Sync now uses the current BPM, not the file BPM, for the target.
- Sync clamps user offset to under one beat.
- Loop endpoints are always quantized.
- "Rubberband R3 SW (fast, high quality)" keylock was added.
- An Arch Linux build environment script was added (#16594, listed under 2.5.7).

### Inferences
- Recommend that the user upgrade to 2.6.1, for stems, sync fixes and the beat_distance-after-seek fix. At minimum, upgrade to 2.5.7.

### Gaps
- I did not check whether the Arch `extra/mixxx` package version is at 2.6 yet.

---

## 10. Existing projects that externally automate Mixxx

### Takeaway
The available projects are small and immature, but they confirm the MIDI-bridge approach:
- **mixxx-mcp** (Python MCP → rtmidi virtual port → JS mapping; OSC read-back needs extra work)
- **py-mixxx** (Python MIDI)
- **claw-dj** ("autonomous DJ with mixxx")
- OSC users of PR #14388 (TouchOSC, OSCleton)
- mccartyp's REST fork with a Companion module

None is a mature, maintained AI DJ.

### Cited Findings
**mixxx-mcp** (MIT, 1 star, last push Jun 2026) — [github.com/cloudygetty-ai/mixxx-mcp](https://github.com/cloudygetty-ai/mixxx-mcp); [Glama listing](https://glama.ai/mcp/servers/cloudygetty-ai/mixxx-mcp)
- Write path: tools → rtmidi CC on the virtual port "mixxx-mcp" → JS → `engine.setValue()`.
- Read path: OSC UDP 57121 at `/mixxx/<group>/<key>`. The listing admits full state push needs "a Mixxx build with liblo, or a modified script that POSTs … via XMLHttpRequest", neither of which stock 2.5 supports (§2).
- Tools: play, stop, cue, sync, set_volume, set_crossfader, set_eq, set_rate, loops, hotcues, beatjump, effects and send_control.

**Other repositories found**
- **py-mixxx**: "Python library for controlling Mixxx through MIDI signals" — [Jasper-Nelligan/py-mixxx](https://github.com/Jasper-Nelligan/py-mixxx)
- **claw-dj**: "Autonomous DJ with mixxx" (Dec 2026, 0 stars). It is the closest match to this project — [InServiceOfX/claw-dj](https://github.com/InServiceOfX/claw-dj); [README](https://github.com/InServiceOfX/claw-dj/blob/HEAD/README.md)
  - Started at a computer-use hackathon in Jul 2026.
  - Its computer-use agent "visibly drives Mixxx's GUI" for judgment calls. A "deterministic MIDI engine (`hands/`) executes anything beat-critical, because a screenshot-loop agent is too slow".
  - It also has a "more mature Mixxx-driving implementation (Rust core + Python MIDI bridge)".
  - It scans the library with mutagen, plans BPM/key/"sample lineage" order and exports a Mixxx playlist.
- **RanaFM-NervyMusic**: a "Bridge Mixxx -> Ableton Link -> MIDI Clock" — [ArelyX1/RanaFM-NervyMusic](https://github.com/ArelyX1/RanaFM-NervyMusic)
- **Mixxx-GenreData**: genre JSON for playlist generation, by the OSC PR author — [Eve00000/Mixxx-GenreData](https://github.com/Eve00000/Mixxx-GenreData)
- **cratekeeper**: safe DB writer — [druppin/cratekeeper](https://github.com/druppin/cratekeeper)
- mccartyp REST fork and Bitfocus Companion module — [mccartyp/mixxx](https://github.com/mccartyp/mixxx); [companion-module-mixxx](https://github.com/mccartyp/companion-module-mixxx)
- OSC PR #14388 with the TouchOSC layout "MixxxInTouchOSCv56" — [#14388](https://github.com/mixxxdj/mixxx/pull/14388)
- Mixxx blog: "The Growing Community of Mixxx-based Projects" (30 Nov 2026) — [post](https://mixxx.org/news/2026-11-30-growing-community)

### Inferences
- Reuse mixxx-mcp's tool surface as a starting API, but replace its OSC read path with SysEx-over-MIDI feedback.
- Be wary of high-star "Mixxx 2.4" mirror repositories that turned up in search. One unknown repo had 412 stars and generic text, which suggests possible malware/SEO spam. Use only `mixxxdj/mixxx`.

### Gaps
- I did not read the mixxx-mcp JS file or the claw-dj / py-mixxx code; claw-dj's `docs/ARCHITECTURE.md` should be read next.
- **dj-treta**: a search snippet described a "pure Python AI DJ engine" that pairs with a Mixxx HTTP-API fork. Both the ecosyste.ms page and `github.com/veltriaai/dj-treta` returned 404, so this is unverified.
- I did not open the "Growing Community" post.
- I found no academic research using Mixxx as an automatic-mixing backend.

---

## 11. Latency and timing when driving via MIDI

### Takeaway
Let Mixxx do the sample-accurate work (sync lock, quantize, beatloop and beatjump in beats, `cue_gotoandplay` on quantized cues). Python makes musical decisions at beat or phrase granularity with tens of milliseconds of slack. The jitter sources are the 5 ms Linux controller poll, the audio buffer, and about 20 ms JS timers.

### Cited Findings
- The Linux controller poll is 5 ms, on a high-priority thread — [controllermanager.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/controllermanager.cpp)
- JS timers have about 20 ms resolution — [wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)
- `sync_enabled` syncs tempo and phase (phase only with quantize). `beatsync_phase` does phase only — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `quantize` snaps hotcues and loop points to beats. `beatjump` and `loop_move` work in beats. `beat_distance` and `beat_active` give phase — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- Monitoring: `[App] audio_latency_usage` and `audio_latency_overload` — [manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- In 2.6, sync uses the current BPM for the target, and loop endpoints are always quantized — [CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)
- 2.5.6 can report stale `beat_distance` and `beat_closest` right after a seek; this is fixed in 2.5.7 — [#17663](https://github.com/mixxxdj/mixxx/pull/17663)

### Inferences
**Scheduling pattern.**
- Python keeps a model of the playhead from periodic state, e.g. `playposition` and `beat_distance` every 50–100 ms via JS timer → SysEx, plus `beat_active` edges.
- It schedules actions about 1 beat ahead, and lets quantized operations snap them.

**Starting the incoming track in phase.** With `quantize=1` on the incoming deck, `play=1` triggers `requestSyncPhase()` (§1, [enginebuffer.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/engine/enginebuffer.cpp#L776-L788)), so the deck starts phase-aligned. Add `sync_enabled=1` for tempo match, or set `bpm` explicitly first. Python only needs to send play in roughly the right beat; picking the right phrase is the AI's job.

**Continuous ramps.** Ramps such as EQ, filter and crossfader sweeps over N beats can be generated in Python at about 50–100 Hz. Alternatively, run them inside the JS mapping with `beginTimer`, which avoids MIDI round trips.

**Running the logic in JS.** For tightest timing, implement "transition recipes" in the JS mapping, triggered by one SysEx command such as "bass-swap at the next downbeat". JS can watch `beat_active` and act within the same controller-thread tick.

### Gaps
- I found no measured end-to-end MIDI-to-audio latency numbers for Mixxx on Linux.

---

## 12. Linux specifics (Arch, PipeWire, ALSA backend, Inpulse 200 Mk3)

### Takeaway
On Linux, PortMidi exposes ALSA sequencer ports, so a python-rtmidi virtual port (an ALSA seq client) or `snd-virmidi` ports should show up as controllers.
- Name the port so it does not start with "MIDI Through Port", which 2.5.6 hides outside developer mode.
- A native PipeWire audio backend is only on main (2.7). On 2.5.6 and 2.6, use ALSA, JACK through pipewire-jack, or the PortAudio PulseAudio route.

### Cited Findings
- The "MIDI Through Port" prefix is filtered unless in developer mode (2.5); 2.6 adds a config opt-in — [portmidienumerator.cpp @2.5](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidienumerator.cpp); [#13909](https://github.com/mixxxdj/mixxx/pull/13909)
- The PipeWire backend, with graph editing and hotplug, was merged to main in Jul 2026 — [#16590](https://github.com/mixxxdj/mixxx/pull/16590); PipeWire hardware volume controls are open in [#16834](https://github.com/mixxxdj/mixxx/pull/16834)
- The Linux settings directory is `~/.mixxx` — [cmdlineargs.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/util/cmdlineargs.cpp)
- The Hercules Inpulse 200 mapping ships in 2.5 and 2.6, with "AutoDJ On/Off", Play, Cue, Sync, PFL and LOAD controls in the XML — [Hercules_DJControl_Inpulse_200.midi.xml @2.6](https://github.com/mixxxdj/mixxx/blob/2.6/res/controllers/Hercules_DJControl_Inpulse_200.midi.xml)
- A WIP libremidi backend, which could later change MIDI enumeration, is unmerged — [#16135](https://github.com/mixxxdj/mixxx/pull/16135)

### Inferences
- **Practical recipe:**
  1. Start the Python bridge first; it creates the virtual port, e.g. `AI-DJ-Bridge`.
  2. Start Mixxx.
  3. In Preferences → Controllers, select the `AI-DJ-Bridge` input/output and load the custom mapping. The Inpulse 200 hardware mapping stays enabled.
- Verify ports with `aconnect -l` / `aplaymidi -l`.
- `sudo modprobe snd-virmidi` gives persistent "Virtual Raw MIDI" ports, independent of process start order.
- Running Mixxx through pipewire-jack (`pw-jack mixxx`) with the JACK API is a common PipeWire setup. This is unverified here.

### Gaps
- I found no primary source confirming PortMidi's ALSA-seq enumeration of rtmidi virtual ports in Mixxx specifically. It is standard PortMidi behaviour on Linux, but I did not cite it.
- I could not confirm whether the stock Inpulse 200 mapping covers the Mk3 revision.
