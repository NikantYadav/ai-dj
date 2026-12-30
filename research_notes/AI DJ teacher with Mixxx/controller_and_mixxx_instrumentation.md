# Instrumenting the Hercules DJControl Inpulse 200 MK3 + Mixxx for an AI DJ teacher

Research date: 2026-12-28. Notes on versions: the Mixxx source was read from the `2.5` branch, the `2.5.6` tag (script interface), the `2.6` branch, `main` and the `2.6.0` CHANGELOG. Mixxx 2.5.7 (2026-12-19), 2.6.0 (2026-12-21) and 2.6.1 (2026-12-22) all shipped in the week before this research ([GitHub releases API](https://api.github.com/repos/mixxxdj/mixxx/releases); [2.6.0 release](https://github.com/mixxxdj/mixxx/releases/tag/2.6.0)). 2.5.6 was released 2026-03-27 ([releases](https://github.com/mixxxdj/mixxx/releases/tag/2.5.6)).

**Read-only checks on the user's Arch machine (2026-12-28):** `pacman -Q` reports `mixxx 2.5.6-6`, `portmidi 1:2.0.8-1`, `alsa-utils 1.2.16-1`, `pipewire 1:1.6.8-1`. python-rtmidi and python-mido are not installed as pacman packages (they may exist in pip/pyenv). The controller is plugged in and Mixxx is running. Details are in the sections below, labelled "local check".

---

## Q1. Hardware: controls, Beatmatch Guide, LEDs, audio interface, MIDI spec

### Takeaway
The Inpulse 200 MK3 is a small 2-deck, class-compliant USB MIDI and audio controller. It has **4 pads per deck in 4 modes (HOT CUE / FX / LOOP / SAMPLER)**, two Stems buttons per deck, a 3-band EQ plus filter, touch-sensitive jog wheels, and Beatmatch Guide arrows (Tempo up/down, Beat Align left/right). I found no evidence of Roll, Beatjump or Toneplay pad modes, or of per-channel level meters; those belong to the Inpulse 300/500. I found **no published MK3 MIDI chart**: the Hercules support pages returned HTTP 403 to automated fetches. Hercules did publish a "MIDI Commands" PDF for the **original** Inpulse 200, and it is a close template for the MK3.

### Cited Findings
- Retail and press specs: compact 2-deck USB-bus-powered controller with USB-C. Two 3.5" touch-sensitive jog wheels, 4 performance pads per deck with Hot Cue / FX / Loop / Sampler modes, two tempo faders, RCA master out and a 3.5 mm headphone out, a "virtual sound card" for streaming, bundled DJUCED and Serato DJ Lite, about $119.99 — [Musician's Friend](https://www.musiciansfriend.com/pro-audio/hercules-dj-djcontrol-inpulse-200-mk3-2-channel-dj-controller/m28110000000000), [zZounds](https://www.zzounds.com/a--4000096/item--HERDJCINPLS200M3), [Serato hardware page](https://serato.com/dj/hardware/hercules-djcontrol-inpulse-200-mk3) (from search-result snippets).
- Gearnews (10 Mar 2026, Adam Douglas) lists a 3-band EQ, filters, headphone monitoring, dedicated stems controls for vocal and instrumental separation, and a Beatmatch guide with "dynamic light guides" that "flash in tempo to help with beat alignment". It also lists DJ Academy tutorials and a virtual sound card for OBS streaming. It says nothing about level meters — [Gearnews](https://www.gearnews.com/hercules-djcontrol-inpulse-200-mk3-dj/).
- The audio interface is described as "a built-in 4 channel output sound card, with MASTER output (RCA) and HEADPHONES output (3.5mm jack)". In Mixxx, Main = Channels 1-2 and Headphones = Channels 3-4. The MASTER and HEADPHONES volume knobs and the MASTER button are hardware controls of the sound card and are not visible to Mixxx. The MASTER button routes the main output to the headphones. The device is class compliant on Linux, macOS and Windows; ASIO on Windows needs the Hercules driver — [community MK3 manual page](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/manual/hercules_djcontrol_inpulse_200_mk3.md).
- MK3 MIDI map, as reverse-engineered in the community mapping header (deck A shown; deck B uses the next channel) — [MK3 midi.xml header](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.midi.xml):
  - **Status bytes:**
    - global: `0x90`; global + SHIFT: `0x93`
    - deck A/B: `0x91`/`0x92`; deck A/B + SHIFT: `0x94`/`0x95`
    - pads A/B: `0x96`/`0x97`
    - global knobs: `0xB0`; deck knobs A/B: `0xB1`/`0xB2`; browser + SHIFT: `0xB3`; deck knobs A/B + SHIFT: `0xB4`/`0xB5`
  - **Buttons (0x91):** `0x03` Loop, `0x04` SHIFT, `0x05` Sync, `0x06` Cue, `0x07` Play, `0x08` jog touch, `0x09`/`0x0A` left/right Stems, `0x0C` PFL, `0x0D` Load. `0x0F`/`0x10` are the HOT CUE/FX mode buttons, "handled by the controller".
  - **Pads (0x96):**
    - `0x00` is the base note for HOT CUE, `0x10` for FX, `0x20` for LOOP and `0x30` for SAMPLER.
    - Add +1 per pad, and +0x08 with SHIFT.
  - **Knobs (0xB1):**
    - `0x00` volume, `0x01` filter, `0x02` low, `0x04` mid, `0x05` gain/high
    - `0x08`/`0x28` pitch fader MSB/LSB (14-bit)
    - `0x09` jog ring, `0x0A` jog top
  - **Global CCs (0xB0):** `0x00` crossfader, `0x01` browser encoder, `0x03`/`0x04` master/headphone volume (hardware, not mapped).
  - **Global notes (0x90):** `0x00` browser press, `0x01` BEATMATCH GUIDE, `0x02` MASTER, `0x03` Assistant.
  - **LEDs:**
    - Button and pad LEDs use the note number of their button.
    - Beat Align left/right: `0x91 0x21`/`0x22`; Tempo down/up: `0x91 0x23`/`0x24`.
    - Vinyl: `0x94 0x03`. Assistant: `0x90 0x03`. Browser: `0x90 0x04` (`0x05` blue, `0x07` green).
    - The SHIFT LEDs (`0x93`-`0x95`, pads +0x08) are a separate layer that the controller shows while SHIFT is held.
- On the MK3, the pads have 4 modes (HOT CUE, FX, LOOP, SAMPLER) — [MK3 midi.xml header](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.midi.xml).
- **Official Hercules MIDI chart, original Inpulse 200** ("MIDI COMMANDS OF HERCULES DJCONTROL INPULSE 200", V1.0, 29 pages) — [Hercules PDF](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse200/DJControlInpulse200_MIDI_Commands_V_1_0.pdf). Highlights:
  - Same scheme as the MK3. PLAY_A is `91 07`, JOG_TOUCH_A is `91 08` and VINYL_A is `91 03`. The pads use `96 00-03` (mode 1), `96 10-13`, `96 20-23` and `96 30-33`, with SHIFT adding +0x08. The mode buttons are `91 0F-12`.
  - LED values are `7F` = on and `00` = off.
  - "LEDs in Master & Beatmatch Guides keys are hardware controlled."
  - **The Beatmatch Guide has two LED sets that depend on the state of the hardware BEATMATCH GUIDE button.**
    - With Guide = ON: Tempo PITCH_UP/DOWN_A = `91 1E`/`91 1F`, Beat-Align JOG_BEND_LEFT/RIGHT_A = `91 1C`/`91 1D`.
    - With Guide = OFF: Tempo = `91 23`/`91 24`, Beat-Align = `91 21`/`91 22`.
    - Deck B uses `92 xx`.
  - The browser-ring "Energy meter" backlight is `90 05 <colour>`, e.g. `00` off, `05` medium-dark blue, `3C` light green, `60` full red, `7C` yellow, `7F` white.
  - "Get the status of all controls: send `B0 7F 7F`".
  - Device identity request: SysEx `F0 7E 7F 06 01 F7`. The reply `F0 7E 7F 06 02 00 01 4E 02 00 19 00 01 00 00 00 F7` decodes as manufacturer 00 01 4E Guillemot, range 02 00 Hercules, product 19 00 Inpulse 200, version 1.0.
  - Note: the PDF's page header also mentions "INPULSE 300" on page 1, so it may be a shared template.
- Mixxx's manual page for the (original) Inpulse 200 also says the Master/Headphone knobs are hardware controls of the sound card — [Mixxx manual 2.6, Inpulse 200](https://manual.mixxx.org/2.6/en/hardware/controllers/hercules_djcontrol_inpulse_200) (search snippet).

### Inferences
- The MK3 community map reuses the original 200's codes for play/cue/pads/Beat Align/Tempo, including the 0x21-0x24 arrow LEDs. So the 2018 Hercules PDF is a reasonable reference for the MK3, but verify every code on the hardware with `aseqdump` (see Q3).
- The original PDF has a second, "Guide = ON" LED set (0x1C-0x1F). This suggests the firmware can show arrows itself, or that it offers a different LED bank, depending on the hardware button state. The MK3 mapping's comment "toggled by the controller, lit = off" and its 300 ms LED-cache reset after a press fit this. Whether the MK3 firmware computes anything itself is **unverified**. Most likely the software (DJUCED/Mixxx script) computes the arrows and the firmware only gates them.
- For a teacher, these are the "free" visual channels on the hardware:
  - 4 arrow LEDs per deck, which are ideal for "speed up / slow down" and "nudge forward / back" coaching
  - Play/Cue/Sync/PFL/Loop/Stems LEDs
  - 4 pad LEDs × 4 modes × 2 SHIFT layers per deck
  - the Vinyl LED
  - the browser-ring colour LED (`0x90 0x04`/`0x05`)

  There appear to be no VU meters to use.

### Gaps
- I found no official Hercules MIDI chart for the MK3. support.hercules.com, www.hercules.com and the hercules.cn mirror all returned 403 or empty responses to automated fetches. The user should check the "Downloads" tab of https://support.hercules.com/product/djcontrolinpulse200mk3/ manually.
- I could not confirm the MK3's SysEx identity reply, its pad LED colour capability (pads may be single-colour or RGB), or whether the MK3 also has the "Guide ON" LED bank 0x1C-0x1F.
- Release date: the earliest dated press item found is 10 Mar 2026 (Gearnews).

---

## Q2. Mixxx support for the Inpulse 200 MK3 and how the Beatmatch Guide LEDs are computed

### Takeaway
**No MK3 mapping ships with Mixxx 2.5.x, 2.6.x or `main`** (Dec 2026). The only Inpulse files are `Hercules_DJControl_Inpulse_200.midi.xml` + `Hercules-DJControl-Inpulse-200-script.js`, the original-model mapping (v1.2, 2020) with no Beatmatch Guide logic. The best MK3 mapping is the community repo `dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3` (v1.0, Oct 2026, last commit 2026-12-08, tested on macOS only). Its script computes the Tempo arrows from the `bpm` difference and the Beat Align arrows from the `beat_distance` difference, on a 50 ms timer. **Local check: the user's Mixxx is currently bound to the Inpulse 300 mapping**, which is probably wrong for this hardware.

### Cited Findings
- The `res/controllers` listings on the `2.5`, `2.6` and `main` branches contain only `Hercules-DJControl-Inpulse-{200,300,500}-script.js` and `Hercules_DJControl_Inpulse_{200,300,500}.midi.xml`. There is no MK3 file — [GitHub contents API, 2.6](https://api.github.com/repos/mixxxdj/mixxx/contents/res/controllers?ref=2.6), [main](https://github.com/mixxxdj/mixxx/tree/main/res/controllers).
- The 2.6.0 CHANGELOG "Controller Mappings" section mentions the Inpulse 500 (new mapping, #14316) and Inpulse 500 fixes "Vinyl button, deck B Shift+Play and beat-align LED" (#17082), but nothing for the 200 MK3 — [CHANGELOG 2.6.0](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md).
- The built-in Inpulse 200 mapping:
  - It has `<controller id="DJControl Inpulse 200">`, author "DJ Phatso for Hercules Technical Support" and `mixxxVersion="2.2"`.
  - The script is "Version 1.2 (March 2020)". Its init sends `0xB0 0x7F 0x7F` to request all knob positions, and shutdown sends `0xB0 0x7F 0x7E`.
  - Its outputs include `play_indicator` → `0x91 0x07`.
  - It has no Beatmatch Guide code.

  Sources: [Hercules_DJControl_Inpulse_200.midi.xml (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Hercules_DJControl_Inpulse_200.midi.xml), [Hercules-DJControl-Inpulse-200-script.js (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Hercules-DJControl-Inpulse-200-script.js).
- The community MK3 mapping consists of `Hercules-DJControl-Inpulse-200-MK3.midi.xml` (2352 lines) and `Hercules-DJControl-Inpulse-200-MK3.scripts.js` (568 lines), function prefix `DJCi200mk3`, `<controller id="DJControl Inpulse 200 MK3">`, `mixxxVersion="2.5"`, author Dušan Ivančo. The README says "for Mixxx 2.5 or newer (tested on 2.5.x, macOS)" and that it is "based on the Inpulse 200 MK2 mapping by DJ Phatso and Kerrick Staley". Stems need Mixxx 2.6 and are "not tested on the hardware yet". Install by copying both files into the user `controllers` folder — [repo README](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3).
- Features of the community MK3 mapping:
  - The Stems buttons play instrumental-only or vocals-only on 2.6+, and act as Brake/Spinback otherwise.
  - Manual loop, ½/×2 loop via SHIFT + jog ring, and SHIFT knob layer with pickup (gain, key, FX super knob, FX mix).
  - Key lock, fast scrolling, Vinyl per deck, and SHIFT+MASTER = `[Recording],toggle_recording`.
  - Beatmatch Guide with half/double-tempo detection. The settings `guideTempoTolerance` (default 0.1 BPM) and `guidePhaseTolerance` (default 0.03 beat) are exposed in the Preferences mapping settings.

  Sources: [midi.xml](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.midi.xml), [manual page](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/manual/hercules_djcontrol_inpulse_200_mk3.md).
- **Beatmatch Guide algorithm (community MK3 script)** — [scripts.js](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.scripts.js):
  - `init` starts `engine.beginTimer(50, DJCi200mk3._updateGuide)`, so the arrows are recalculated 20 times per second for both decks against the other deck (`[Channel${3-deck}]`).
  - If the other deck is not playing, the Beat Align arrows instead flash as an end-of-track warning (`end_of_track > 0`).
  - Tempo: `multiple = _tempoMultiple(bpm, otherBpm)`. This is 2 or 0.5 if the ratio is within 10% of double or half, otherwise 1. Then `diff = bpm - otherBpm*multiple`; `slower = diff > tol`, `faster = diff < -tol`.
  - The up/down arrow choice respects `rate_dir`: with `rate_dir < 0` (the Mixxx default), up is faster.
  - Beat Align runs only when the tempo matches and the deck is playing. It computes `phase = beat_distance(own) - beat_distance(other)`, scaled for half/double tempo and wrapped to [-0.5, 0.5]. `phase > tol` lights the left arrow (`0x21`, "turn the jog backward, deck is ahead"); `phase < -tol` lights the right arrow (`0x22`).
  - LEDs are sent with `midi.sendShortMsg(0x91/0x92, 0x21..0x24, on?0x7F:0x00)`, **only on change** (via `ledCache`).
  - A BEATMATCH GUIDE press (`0x90 0x01`) clears the cache after 300 ms so the arrows are resent. Shutdown turns all arrows off.
- From search snippets only (the Discourse pages returned 403):
  - A Mixxx Discourse thread "Herculex DJControl Inpulse 200 MK3" (April 2026, DJ_Phatso) shared a MIDI file and script. EQ high worked with Shift; stems and master/headphone did not.
  - A separate thread offers a 4-channel MK3 variant that uses Sync to switch decks 1-2/3-4.

  Sources: [thread 33590](https://mixxx.discourse.group/t/herculex-djcontrol-inpulse-200-mk3/33590), [thread 33973](https://mixxx.discourse.group/t/4-channel-hercules-inpulse-200-mk3/33973).
- The community manual page has a `versionadded 2.6.0` marker and links to `manual.mixxx.org/latest/.../hercules_djcontrol_inpulse_200_mk3.html`, but the mapping is not in Mixxx 2.6.0 — [manual md](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/manual/hercules_djcontrol_inpulse_200_mk3.md) vs [2.6 tree](https://github.com/mixxxdj/mixxx/tree/2.6/res/controllers). Treat the marker and link as aspirational, not official.
- **Local check** (`~/.mixxx/mixxx.cfg` and `~/.mixxx/mixxx.log`):
  - The config contains `DJControl_Inpulse_200_Mk3_MIDI_ /usr/share/mixxx/controllers/Hercules_DJControl_Inpulse_300.midi.xml` and `[Controller] DJControl_Inpulse_200_Mk3_MIDI_ 1`.
  - The log shows "Loading controller mapping from /usr/share/mixxx/controllers/Hercules_DJControl_Inpulse_300.midi.xml", and that the search paths are `/home/nikant/.mixxx/controllers/,/usr/share/mixxx/controllers/`.
  - `~/.mixxx/controllers/` is empty.

### Inferences
- Recommended base for the teacher: install the community MK3 mapping in `~/.mixxx/controllers/`, then fork it into a "teacher" variant. It already has the Beatmatch Guide computation, and its `_guideState` logic is a ready-made "beatmatch error" signal: tempo error in BPM and phase error in beats.
- The teacher program can compute the same metrics externally from `bpm`, `rate`, `beat_distance` and `play` (see Q3 c) and compare them with what the learner does on the pitch fader and jog.
- The Inpulse 300 mapping the user currently has bound was written for a different MIDI layout, so some controls and LEDs are probably wrong. This should be fixed before building any teacher.

### Gaps
- There is no confirmation that the community mapping has been opened as a PR to mixxxdj/mixxx. Its last commit (2026-12-08) concerns CLAUDE.md and review notes. It has not been tested on Linux.
- The "MK2 mapping by DJ Phatso" referenced by the README was not found as a separate file in Mixxx. It may be the forum-distributed version.

---

## Q3. How an external program can observe the learner's actions and Mixxx's state

### Takeaway
There are four practical data sources, best combined:

- **(a) Raw controller MIDI.** A second ALSA-sequencer reader on the controller port. Concurrent reading with Mixxx is safe because PortMidi uses the sequencer, not rawmidi.
- **(b) The MK3 mapping script.** It can only *log* (`console.log` → `mixxx.log`), because `midi.sendShortMsg` reaches only its own controller.
- **(c) A second "telemetry" mapping bound to a virtual MIDI port.** It uses `engine.makeConnection` on the ControlObjects of interest and emits their values as MIDI/SysEx. This is the only way to stream *Mixxx's interpreted state* (BPM, phase, EQ after soft-takeover, etc.).
- **(e) `--controller-debug` logs**, which are useful for development but coarse.

**(d) There is no OSC or network API in any Mixxx release.** The OSC PR #14388 is still open and unmerged.

### Cited Findings
**(a) Parallel raw MIDI on Linux**
- PortMidi's Linux backend is ALSA-sequencer based (`pm_linux/pmlinuxalsa.c`).
  - It opens the sequencer with `snd_seq_open(&seq, "default", SND_SEQ_OPEN_DUPLEX, 0)`.
  - It creates its own port and attaches to the device port with `snd_seq_connect_to` (output) and `snd_seq_subscribe_port` (input).
  - No exclusive-subscription flag is used (a grep for EXCLUSIVE finds nothing).

  Source: [pmlinuxalsa.c](https://github.com/PortMidi/portmidi/blob/master/pm_linux/pmlinuxalsa.c).
- ALSA sequencer ports can be shared between programs, while the rawmidi API wants exclusive access and returns "device busy". "If possible, prefer configuring your software to use ALSA Sequencer over RawMIDI" — [Blokas ALSA doc](https://blokas.io/pimidi/docs/alsa/). Concurrent rawmidi and sequencer access to the same device is forbidden: when something uses the sequencer, the raw port is busy — [linux-audio-user 2005](https://lists.linuxaudio.org/pipermail/linux-audio-user/2005-August/026281.html), [PlanetCCRMA 2009](https://cm-mail.stanford.edu/pipermail/planetccrma/2009-June/015872.html). These are older sources; the behaviour is believed unchanged.
- **Local check (`aconnect -l`, `amidi -l`)** while Mixxx 2.5.6 is running:
  - The controller is kernel client `24: 'DJControl Inpulse 200 Mk3' [card=2]`, port `0 'DJControl Inpulse 200 Mk3 MIDI '`. The name has a trailing space.
  - The rawmidi device is `hw:2,0,0`.
  - A user client `128 'Client-128'` (Mixxx/PortMidi) has `port-2` connecting to 24:0 (LED output) and `port-3` connected from 24:0 (input). PipeWire's clients 142/143 also exist.
  - The Mixxx log confirms "PortMidiController: Opening DJControl Inpulse 200 Mk3 MIDI index 3 for input / index 2 for output".
- Mixxx shows the MIDI Through port only in `--developer` mode on 2.5. In `portmidienumerator.cpp` the constant `kMidiThroughPortPrefix = "MIDI Through Port"` is hidden unless `CmdlineArgs::getDeveloper()` is set — [portmidienumerator.cpp (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidienumerator.cpp). Mixxx 2.6.0 adds a preference ("Allow to enable MIDI Through Port in non-developer sessions", stored as `[Controller] midi_through_enabled`, takes effect after a restart) — [PR #13909](https://github.com/mixxxdj/mixxx/pull/13909), [CHANGELOG 2.6.0](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md).

**(b) Modifying the controller's JS mapping**
- Script API (2.5.6):
  - `engine.getValue/setValue/getParameter/setParameter`
  - `makeConnection`, `makeUnbufferedConnection`, `connectControl` (deprecated)
  - `trigger`, `log`, `beginTimer(interval, fn, oneShot)`, `stopTimer`
  - `scratchEnable/Tick/Disable`, `softTakeover`, `brake/spinback/softStart`, `getSetting`

  Sources: [controllerscriptinterfacelegacy.h](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.h). `engine.log` is deprecated ("Use `console.log` instead!"); the QJSEngine installs `QJSEngine::ConsoleExtension` — [controllerscriptinterfacelegacy.cpp (2.5.6)](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.cpp), [controllerscriptenginebase.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/scripting/controllerscriptenginebase.cpp).
- `makeConnection` calls `makeConnectionInternal(..., skipSuperseded=false)` and `makeUnbufferedConnection` calls it with `skipSuperseded=true`. **For event logging use `makeConnection`, so that every value change is delivered.** A non-existent control returns an empty value ("script tried to connect to ControlObject ... which is non-existent") — [controllerscriptinterfacelegacy.cpp (2.5.6)](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.cpp).
- 2.6 adds `isBrakeActive()`, `isSpinbackActive()`, `isSoftStartActive()`, TypeScript control definitions, file/colour setting types, and deprecates `lodash.mixxx.js` — [CHANGELOG 2.6.0](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md).

**(c) A telemetry mapping on a virtual port (precedent: "MIDI for light")**
- Mixxx ships `Midi_for_light.midi.xml` + `Midi_for_light-scripts.js`, a mapping that is *output only*. It sends "beat, bpm, deck number, deck change, MTC timecode, many, many vu-meter values" over MIDI "for using in a light software", with settings such as `midi_channel` and `enable_bpm` — [Midi_for_light-scripts.js (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Midi_for_light-scripts.js). The 2.5 changelog section lists "MIDI for light: Implement new Active deck heuristic #13513" and "Add settings GUI #13721" — [CHANGELOG](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md).
- Useful ControlObjects, from the 2.5 manual controls appendix ([Mixxx controls](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)):
  - `[ChannelN]`:
    - `beat_distance`: 0.0-1.0, "relative position of the play marker in the section between the previous and next beat marker"
    - `bpm`: "perceived (rate-adjusted) BPM"
    - `beat_active`: read-only; 0 / 1 forward / 2 reverse
    - `end_of_track`: read-only
    - `cue_indicator`, `keylock`
    - `hotcue_X_activate`, `hotcue_X_status` (0 unset / 1 set / 2 active; replaces deprecated `hotcue_X_enabled` since 2.4.0)
    - `loop_enabled`
  - `[Master],crossfader`: -1.0 to 1.0.
  - `[Main],vu_meter`, `vu_meter_left/right`, `peak_indicator*` (the `[Master]` meters were renamed to `[Main]` in 2.4.0). Counters moved to `[App]` (`num_decks`, `samplerate`).
  - Additional controls used by the MK3 script ([scripts.js](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.scripts.js)):
    - `play`, `track_loaded`, `rate_dir`, `jog`
    - EQ: `[EqualizerRack1_[ChannelN]_Effect1]` `parameter1/2/3` (low/mid/high)
    - `[Recording],toggle_recording`
- Mixxx's MIDI device-name matching uses regexes such as `^(.*) MIDI (\d+)( .*)?$` and `^(.*) in( \d+)?( .*)?$` / `out` to pair input and output ports into one controller — [portmidienumerator.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidienumerator.cpp).

**(d) OSC / network API**
- There is no OSC source directory in the `2.6` or `main` trees (GitHub tree API searched for "osc").
- PR [#14388 "OSC Tree/Branch/Leaf LIBLO"](https://github.com/mixxxdj/mixxx/pull/14388) is **open and unmerged**, last updated 2026-09-22. It is described as "the 'ONLY' PR for further dev" and is the base for the OSCleton app.
- Earlier attempts (#13662, #13714, #13835, #14181, #14238; 2019's #2062, #2064, #2078) were closed. Issue [#5082 "Parameter access via OSC"](https://github.com/mixxxdj/mixxx/issues/5082) is open.
- Source: [GitHub search API](https://api.github.com/search/issues?q=repo:mixxxdj/mixxx+OSC+in:title).
- Mixxx 2.6's changelog lists no OSC, HTTP or WebSocket API — [CHANGELOG 2.6.0](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md).

**(e) Logs and developer tools**
- `--controller-debug`: "Causes Mixxx to display/log all of the controller data it receives and script functions it loads". `--developer`: "Enables developer-mode. Includes extra log info, stats on performance, and a Developer tools menu". Also `--log-level`, `--log-flush-level` ("level at which the log buffer is flushed to mixxx.log") and `--settings-path` — [cmdlineargs.cpp (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/src/util/cmdlineargs.cpp).
- Debug line format for short messages: `incoming: <device>: t:<ms> status 0x91 (ch 2, opcode 0x9), ctrl 0x07, val 0x7F`. Outgoing messages are logged as `outgoing: ...`, and SysEx is formatted separately — [midiutils.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/midiutils.cpp), [midicontroller.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/midicontroller.cpp), [portmidicontroller.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidicontroller.cpp). The community MK3 README documents the same `--controller-debug` procedure — [README](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3).
- Linux settings directory: `~/.mixxx/` (Flatpak: `~/.var/app/org.mixxx.Mixxx/.mixxx`). Log files are `mixxx.log`, `mixxx.log.1`, ... (newest first); the library database is `mixxxdb.sqlite`; mappings go in `controllers/`; preferences are in `mixxx.cfg` — [Mixxx manual: settings directory](https://manual.mixxx.org/2.5/en/chapters/appendix/settings_directory).
- **Local check:** `~/.mixxx/` contains `mixxx.log` through `mixxx.log.10`. Log lines look like `19:24:57.956 Info [Controller] PortMidiController: Opening ...`: wall-clock time to the millisecond, then level, then `[thread]`.

### Inferences
- **The recommended architecture combines (a) and (c).**
  - **(a) Raw controller stream.** python-rtmidi or mido (ALSA backend) subscribes to `DJControl Inpulse 200 Mk3:DJControl Inpulse 200 Mk3 MIDI` (24:0). For a quick look, run `aseqdump -p 24:0` or `aseqdump -p "DJControl Inpulse 200 Mk3"`. This captures exactly what the learner's hands did (press/release timing, jog ticks, fader moves) with ALSA timestamps. **Do not use `amidi -p hw:2,0,0`**: the rawmidi device is held by the kernel's sequencer bridge while Mixxx is subscribed, so it is expected to fail with EBUSY. This is inferred from the sources above and was not tested here.
  - **(c) Mixxx-state stream.** Write a tiny `Teacher-Telemetry.midi.xml`/`.js` mapping, bound in Preferences → Controllers to a virtual port. It calls `engine.makeConnection` on the COs of interest plus a ~20-50 ms timer for continuous values (`beat_distance`, `playposition`, `bpm`), and sends them via `midi.sendShortMsg`/`midi.sendSysexMsg`.

  Options for the virtual port:
  1. `sudo modprobe snd-virmidi` creates "Virtual Raw MIDI" sequencer clients that Mixxx will enumerate. The teacher reads the other side.
  2. An rtmidi `open_virtual_port()` created **before** Mixxx starts. PortMidi enumerates at `Pm_Initialize`, so a port that appears later is probably not seen until Mixxx rescans or restarts.
  3. On 2.5.6, the MIDI Through port only with `mixxx --developer`; on 2.6, the new preference.
- **Resolution:** short messages carry 7-bit values (0-127).
  - For BPM (e.g. 0-300 with 0.01 precision), `beat_distance`, play position and EQ (0-4 gain range), encode as two 7-bit CCs (MSB/LSB, 14-bit) or pack several values into a SysEx frame (`F0 7D ... F7`; 0x7D is the non-commercial manufacturer ID).
  - The telemetry mapping can also accept MIDI *from* the teacher. For example, a teacher note could trigger `engine.setValue` to auto-load a lesson track, set a hot cue or toggle recording, which gives the teacher remote control of Mixxx.
- **Raw MIDI ≠ Mixxx state.** Because of SHIFT layers, knob pickup and soft-takeover, a raw knob movement may have no effect in Mixxx until the knob is "caught". The MK3 script's `knob` pickup and `engine.softTakeover` on the pitch fader do this. The teacher therefore needs both streams: (a) to see intent and timing, (c) to see the effect. That difference is itself a teaching signal ("your pitch fader hasn't picked up yet").
- **(b) within the MK3 mapping:** the script can only `console.log` structured lines (e.g. JSON with `Date.now()`) into `mixxx.log`, which a teacher could tail. However:
  - Log flushing depends on `--log-flush-level`, so latency is uncertain.
  - The script engine has no file or network I/O.
  - Separate mappings have separate JS engines and can communicate only through ControlObjects.
- Mixxx 2.6.0 shipped on 2026-12-21. Upgrading from 2.5.6 to 2.6.x gives stems control (MK3 Stems buttons), the MIDI Through preference and the new script helpers. It is not required for the teacher.

### Gaps
- Not tested on the hardware:
  - that `aseqdump` and python-rtmidi read concurrently with Mixxx without disturbing it
  - that `amidi` gets EBUSY
  - whether Mixxx 2.5.6 sees an rtmidi virtual port created before launch (port naming must match Mixxx's in/out pairing regexes, or Mixxx may show separate in-only and out-only devices)
- Whether `console.log` output from controller scripts reaches `mixxx.log` without `--controller-debug`, and with what flush latency (I did not read `src/util/logging.cpp`).
- I did not fetch the kernel docs for snd-virmidi or the python-rtmidi/mido ALSA backend docs. Their sequencer-based behaviour is widely known but not cited here.

---

## Q4. Feedback through the hardware: LEDs, Beatmatch Guide, blinking; sharing the controller output with Mixxx

### Takeaway
An external program can send LED messages to the controller while Mixxx owns it: ALSA sequencer ports accept multiple writers, and PortMidi itself writes via `snd_seq_connect_to`. However, **the last writer wins**, so Mixxx's output mappings and script will overwrite the teacher's LEDs whenever the related control changes. The cleanest design is a "teacher mode" inside a forked MK3 mapping, driven by a ControlObject or by the telemetry mapping. Direct external writes are best kept for quick prototypes.

### Cited Findings
- LED messages, all Note On with `7F` = on and `00` = off:
  - Play A: `91 07`; Cue A: `91 06`; Sync A: `91 05`; PFL A: `91 0C`; Loop A: `91 03`
  - Pads deck A: `96 00..03` (hot cue), `96 10..13` (FX), `96 20..23` (loop), `96 30..33` (sampler); SHIFT layer +0x08
  - Beatmatch arrows: `91 21`/`22` (Beat Align left/right), `91 23`/`24` (Tempo down/up)
  - Vinyl: `94 03`; browser LED: `90 04` (`05` blue / `07` green)
  - Deck B uses `92`/`95`/`97`.

  Sources: [MK3 midi.xml header](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.midi.xml), [Inpulse 200 MIDI PDF](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse200/DJControlInpulse200_MIDI_Commands_V_1_0.pdf).
- "LEDs in Master & Beatmatch Guides keys are hardware controlled." The original 200 has separate arrow note numbers for Guide ON (0x1C-0x1F) and OFF (0x21-0x24) — [Inpulse 200 MIDI PDF](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse200/DJControlInpulse200_MIDI_Commands_V_1_0.pdf).
- The MK3 script sends arrow LEDs only when its computed state changes (`ledCache`) and resets the cache 300 ms after a BEATMATCH GUIDE press — [scripts.js](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.scripts.js).
- Mixxx `<output>` mappings, e.g. `[Channel1] play_indicator` → `0x91 0x07` with `<minimum>0.5</minimum>` and `on 0x7f`/`off 0x0`, send the LED whenever the CO changes — [Inpulse 200 midi.xml](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Hercules_DJControl_Inpulse_200.midi.xml).
- PortMidi output attaches with `snd_seq_connect_to` from its own port to the device. The device port also accepts connections from other clients — [pmlinuxalsa.c](https://github.com/PortMidi/portmidi/blob/master/pm_linux/pmlinuxalsa.c). Local check: `aconnect -l` shows `24:0` "Connected From: 128:2" (Mixxx).
- `B0 7F 7F` asks the controller to report all knob and fader positions. The Mixxx mappings send it at init to sync the GUI — [Inpulse 200 script](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Hercules-DJControl-Inpulse-200-script.js), [Hercules PDF](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse200/DJControlInpulse200_MIDI_Commands_V_1_0.pdf).

### Inferences
- **Prototype path (no Mixxx changes).** The teacher opens an rtmidi output to 24:0 and sends, for example, `0x96 0x00 0x7F` ("press hot cue 1 now") or blinks it with a timer. It can also drive the arrows (`0x91 0x24 0x7F` = "move pitch up"). This works as long as Mixxx isn't changing the same LED:
  - Pad LEDs bound to `hotcue_X_status` revert when a cue is set or cleared.
  - The MK3 arrows are overwritten whenever `_guideState` changes, and a teacher-written arrow can stay wrong until the guide state next changes. The teacher should restore it, or the BEATMATCH GUIDE button should be used to force a resend.
- **Robust path.** Fork the MK3 mapping into a teacher variant:
  - A `teacherMode` flag suspends `_updateGuide` and the pad output for chosen LEDs.
  - Commands come from the telemetry mapping through a shared ControlObject. Scripts cannot define new COs, so this would need an otherwise-unused existing control. The available choices are not verified.
  - Alternatively, the teacher writes LEDs directly while teacher mode keeps the script from touching them.

  Coaching patterns that fit the hardware:
  - Tempo arrows = "ride the pitch fader up/down"
  - Beat Align arrows = "nudge jog forward/back"
  - Blinking Play = "start deck B on the next downbeat"; the teacher can blink in time with `beat_active`
  - Pad flash = "trigger hot cue N"
  - Browser LED colour = lesson status (blue = listening, green = correct, red/yellow = error; colour values are from the original 200's energy-meter table and are unverified on the MK3)
- Mixxx's own GUI can be used as a feedback channel through the telemetry mapping. For example, `engine.setValue("[Skin]","show_maximized_library",...)` is used by the MK3 mapping, and hot cue placement can be set. Mixxx has no on-screen text or overlay API.

### Gaps
- I did not verify on the hardware whether the MK3 firmware gates or overrides the arrow LEDs when the BEATMATCH GUIDE button is off, and whether external writes to 0x1C-0x1F do anything on the MK3.
- I did not verify whether pad LEDs accept velocity-as-colour or brightness on the MK3.

---

## Q5. Recording practice sessions and logging timestamped control changes

### Takeaway
Mixxx records the main mix natively (`[Recording],toggle_recording`; the MK3 community mapping puts it on SHIFT+MASTER) in WAV, FLAC, AIFF, OGG, MP3, Opus, AAC, HE-AAC or HE-AACv2, with optional CUE sheets. Each session's played tracks land in a hidden "history" playlist in `~/.mixxx/mixxxdb.sqlite` (`Playlists.hidden = 2`, with per-track `pl_datetime_added`). Mixxx has **no native control-event recording**: a 2014 feature request is still open as GitHub issue #7529. The teacher must log the MIDI and telemetry streams itself.

### Cited Findings
- Recording encodings are `WAV`, `FLAC`, `AIFF`, `OGG`, `MP3`, `Opus`, `AAC`, `HE-AAC` and `HE-AACv2`. The `[Recording]` status values are 0 off, 1 ready, 2 on and 3 split-continue. Split sizes include 650 MB, 700 MB, 1/2/4 GB and 60/74/80/120 min — [defs_recording.h (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/src/recording/defs_recording.h).
- 2.5.x/2.6 changelog items: "Recording: Fix bogus timestamp in CUE sheet after restarting a recording", and in 2.6 "Recording: check target folder writability and reject non-persistent tmpfs/ramfs storage" — [CHANGELOG 2.6.0](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md).
- SHIFT + MASTER → `[Recording] toggle_recording` in the MK3 mapping — [midi.xml](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.midi.xml).
- The playlist hidden types are `PLHT_NOT_HIDDEN=0`, `PLHT_AUTO_DJ=1`, `PLHT_SET_LOG=2` (history) — [playlistdao.h (2.5)](https://github.com/mixxxdj/mixxx/blob/2.5/src/library/dao/playlistdao.h). Tracks are inserted with `INSERT INTO PlaylistTracks (playlist_id, track_id, position, pl_datetime_added)` — [playlistdao.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/library/dao/playlistdao.cpp). The schema adds `library.timesplayed` and `library.last_played_at`, the latter populated from `MAX(PlaylistTracks.pl_datetime_added)` — [schema.xml](https://github.com/mixxxdj/mixxx/blob/2.5/res/schema.xml). The DB file is `~/.mixxx/mixxxdb.sqlite` — [settings dir](https://manual.mixxx.org/2.5/en/chapters/appendix/settings_directory).
- Launchpad bug #1338409 "Recording the performance NOT the audio" (2014-07-07; Wishlist, migrated to GitHub #7529) asks Mixxx to record control actions. daschuer suggested a MIDI-file-based approach, and no implementation was agreed — [Launchpad #1338409](https://bugs.launchpad.net/mixxx/+bug/1338409).

### Inferences
- Session package for the teacher:
  1. Mixxx WAV/FLAC recording, started by the telemetry mapping via `engine.setValue("[Recording]","toggle_recording",1)` or by the learner.
  2. Raw MIDI log from the ALSA reader, in JSONL with monotonic timestamps, or as a Standard MIDI File via mido for replay.
  3. A telemetry CO log.
  4. A query of the SQLite history playlist for the track list and load times.

  Align the streams by having the teacher note its own clock at recording start, and the `[Recording]` status change via telemetry.
- Open `mixxxdb.sqlite` read-only (`sqlite3 'file:...?mode=ro'`) while Mixxx runs, to avoid lock contention.
- Recordings can be analysed offline for beatmatch drift (onset cross-correlation of the two decks is not possible from the mixdown alone). The CO log (`beat_distance` per deck) is the better source of drift ground truth.

### Gaps
- I did not verify the default recordings folder (commonly `~/Music/Mixxx/Recordings`) or the exact CUE-sheet option names in the 2.5 manual.
- I did not verify the history playlist naming scheme (date-based names).

---

## Q6. Linux setup details (Arch, PipeWire, ALSA tools)

### Takeaway
On this machine the controller is sequencer client 24 / rawmidi `hw:2,0,0`, and Mixxx 2.5.6 uses PortMidi 2.0.8 over the ALSA sequencer alongside PipeWire's sequencer clients. Use sequencer-level tools for observation (`aseqdump`, `aconnect`, python-rtmidi/mido with the ALSA backend). Avoid `amidi` on `hw:2,0,0` while Mixxx runs.

### Cited Findings
- **Local check:**
  - Packages: `mixxx 2.5.6-6`, `portmidi 1:2.0.8-1`, `alsa-utils 1.2.16-1`, `pipewire 1:1.6.8-1`.
  - `aconnect -l` shows: `client 14: 'Midi Through'`; `client 24: 'DJControl Inpulse 200 Mk3' [type=kernel,card=2]`, port 0; `client 128` (Mixxx PortMidi, ports 2/3); `142 'PipeWire-System'`; `143 'PipeWire-RT-Event'`.
  - `amidi -l` shows: `IO hw:2,0,0 DJControl Inpulse 200 Mk3 MIDI`.
  - Mixxx log: "Scanning PortMIDI devices: Found output device # 2 ... Found input device # 3 DJControl Inpulse 200 Mk3 MIDI".
- Rawmidi vs sequencer exclusivity — [Blokas ALSA doc](https://blokas.io/pimidi/docs/alsa/). To find the holder of a rawmidi device, use `fuser /dev/snd/midiC2D0` or `lsof /dev/snd/midiC*` ([search result summarising linux-audio-user threads](https://lists.linuxaudio.org/hyperkitty/list/linux-audio-user@lists.linuxaudio.org/message/WU3H6XXULJB3OURSKEWWD3WYGTAROU6O)).
- PortMidi on Linux needs ALSA ("On Linux, you need ALSA") — [PortMidi README](https://github.com/PortMidi/portmidi/blob/master/README.md).

### Inferences
- Quick recipes. These are standard alsa-utils and rtmidi usage; check the man pages:
  - `aseqdump -p "DJControl Inpulse 200 Mk3"` shows live learner input next to Mixxx.
  - `aconnect -l` lists the subscriptions.
  - `sudo modprobe snd-virmidi midi_devs=1` creates a virtual port for the telemetry mapping. Make it persistent with `/etc/modules-load.d/virmidi.conf`. Mixxx must be restarted, or the controller list rescanned, to see it.
  - Python: `pip install python-rtmidi mido` (into a venv); `mido.open_input('DJControl Inpulse 200 Mk3:DJControl Inpulse 200 Mk3 MIDI  24:0')`. The exact name includes the trailing space; list the names with `mido.get_input_names()`.
- PipeWire's ALSA-sequencer bridge clients (142/143) coexist with Mixxx and add no exclusivity. If PipeWire's MIDI bridge is used, the controller may also appear as a PipeWire MIDI node; for this project, stay with ALSA sequencer names.
- Run Mixxx as `mixxx --controller-debug` (optionally `--developer`) during development and tail `~/.mixxx/mixxx.log`.

### Gaps
- Not verified: whether Mixxx 2.5.6 hot-plug rescans pick up a new virmidi or rtmidi port without a restart.
- No test was performed against the live device: no MIDI was sent and Mixxx was not restarted.

---

## Q7. Existing projects (Mixxx practice tools, controller loggers, tutors)

### Takeaway
I found no mature open-source "Mixxx tutor" or Mixxx-integrated gamified trainer. The closest items are a blog post about "DeckTrainer" (Hercules Starlight/Mix, its own engine, Phase 1 of 6) and Mixxx's own "MIDI for light" output mapping, which is the technical precedent for streaming Mixxx state out over MIDI. Hercules' own training lives in DJUCED/DJ Academy, not in Mixxx.

### Cited Findings
- DeckTrainer, "a Simply-Piano-style coaching tool for the Hercules DJControl" (blog, 2026-05-19, author "Russ"):
  - Targets the DJControl Starlight and Mix, which "share firmware".
  - Uses rtmidi over USB with a `midi-sniff` command that prints every MIDI event.
  - Reuses the controller mapping "sourced from the Mixxx mainline mapping definitions".
  - Planned: its own audio engine (Phase 2), pure `score()` functions per drill, and a local SQLite session log (Phase 4+).
  - No repository link.

  Source: [DeckTrainer blog](https://landingpage-79b.pages.dev/blog/inside-decktrainer.html).
- MIDI for light mapping (official, ships with Mixxx) — [Midi_for_light-scripts.js](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Midi_for_light-scripts.js).
- The Inpulse 200 MK3 marketing advertises DJ Academy tutorials and DJUCED's Assistant — [Gearnews](https://www.gearnews.com/hercules-djcontrol-inpulse-200-mk3-dj/).
- OSCleton is an app built on the unmerged Mixxx OSC PR — [PR #14388](https://github.com/mixxxdj/mixxx/pull/14388).
- Related wishlist: record performance control events (#1338409 → GitHub #7529) — [Launchpad](https://bugs.launchpad.net/mixxx/+bug/1338409).
- Other hits are unrelated to training, e.g. [mixxx_midi_clock](https://github.com/apmiller108/mixxx_midi_clock) (Arduino MIDI clock).

### Inferences
- The teacher is greenfield. The reusable building blocks are:
  - the community MK3 mapping (Beatmatch Guide maths)
  - the MIDI-for-light pattern (output-only telemetry mapping)
  - rtmidi/mido sniffing as DeckTrainer does it
  - DeckTrainer's drill and score structure (target event vs observed event)

### Gaps
- I did not search GitHub code search for terms like "mixxx telemetry" or "mixxx tutor", or check the Mixxx Discourse "Controller mappings" and "Using Mixxx" categories (Discourse returned 403 to automated fetches). Something small may exist there.
