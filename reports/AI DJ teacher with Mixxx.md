# Build a drill-first DJ teacher on Mixxx

You can build a hands-on AI DJ teacher on your setup, and most of it would be new: none of the tools found scores live mixing in Mixxx on an Inpulse 200 MK3 against your own library ([DJ Trainer](https://github.com/kodog2008/dj-trainer); [Coach DJ Pro](https://coachdj.net/en/)). The plan has four parts. First, **fix the controller mapping before anything else**. Your Mixxx currently loads the *Inpulse 300* mapping for the 200 MK3, and Mixxx ships no MK3 mapping. A community MK3 mapping exists, and it already works out the tempo and phase error behind the Beatmatch Guide arrows. Second, **teach from a bank of published drills**, mostly from Digital DJ Pool, Digital DJ Tips and VirtualDJ. Every drill below names its source, and each keeps the label from the research notes: *published exercise*, *published technique* or *reference*. Third, **measure every attempt from Mixxx's own controls and your raw controller MIDI**. Phase error, drift, phrase timing, the bass swap and clipping can all be computed about 20 times a second. Feedback reaches you through the controller LEDs, short cues in your headphones, and an LLM coach that may only talk about measured events. Fourth, **be honest about the gaps**. No source publishes pass/fail numbers for DJ drills, so every threshold here is marked as the teacher's own setting, for you to adjust. No school was found that publishes graded Bollywood or Punjabi drills either. The Bollywood track therefore uses published open-format, pop and hip-hop drills on your Bollywood folders, plus practitioner guidance from desi wedding DJs. It does not invent drills.

## Step zero: swap the Inpulse 300 mapping for an MK3 mapping

**Local check on your machine, 2026-12-28.** `~/.mixxx/mixxx.cfg` binds `DJControl_Inpulse_200_Mk3_MIDI_` to `/usr/share/mixxx/controllers/Hercules_DJControl_Inpulse_300.midi.xml`. `mixxx.log` confirms Mixxx loads that file, and `~/.mixxx/controllers/` is empty. The same check found the controller as ALSA sequencer client `24: 'DJControl Inpulse 200 Mk3'` (port 0, with a trailing space in the port name) and rawmidi `hw:2,0,0`, running beside Mixxx's PortMidi client 128 and PipeWire's sequencer clients. The Mixxx `res/controllers` folders on the 2.5, 2.6 and main branches hold only the original-model Inpulse 200, 300 and 500 mappings, with no MK3 file ([GitHub 2.6 tree](https://github.com/mixxxdj/mixxx/tree/2.6/res/controllers)). The 2.6.0 changelog lists Inpulse 500 work but nothing for the 200 MK3 ([CHANGELOG 2.6.0](https://github.com/mixxxdj/mixxx/blob/2.6.0/CHANGELOG.md)). The 300 mapping was written for a different MIDI layout, so some controls and LEDs are probably wrong now. That matters doubly for a teacher, because every score depends on knowing what your hands did.

The best replacement is **Dušan Ivančo's community mapping `dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3`** (v1.0, October 2026). Its README says it is "for Mixxx 2.5 or newer (tested on 2.5.x, macOS)" and installs by copying both files into your user `controllers` folder ([repo README](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3)). It has a Beatmatch Guide that detects half and double tempo, with tolerance settings `guideTempoTolerance` (default 0.1 BPM) and `guidePhaseTolerance` (default 0.03 beat) in the mapping preferences. It also has a manual loop, key lock, Vinyl mode, a SHIFT layer with pickup for gain, key and FX knobs, and **SHIFT+MASTER bound to `[Recording],toggle_recording`**. On Mixxx below 2.6, the Stems buttons act as Brake and Spinback ([midi.xml](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.midi.xml); [manual page](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/manual/hercules_djcontrol_inpulse_200_mk3.md)). It is unofficial, has not been tested on Linux, and its stems support is "not tested on the hardware yet". Treat the first session as an acceptance test.

```bash
# 1. Quit Mixxx, then back up your profile (copying a live SQLite database can give a bad backup)
cp -a ~/.mixxx ~/.mixxx.bak-$(date +%F)

# 2. Get the community MK3 mapping and install both files in the user controllers folder
git clone https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3 ~/src/inpulse200mk3
cp ~/src/inpulse200mk3/Hercules-DJControl-Inpulse-200-MK3.midi.xml \
   ~/src/inpulse200mk3/Hercules-DJControl-Inpulse-200-MK3.scripts.js ~/.mixxx/controllers/

# 3. Restart Mixxx with controller logging, then in Preferences > Controllers select
#    "DJControl Inpulse 200 Mk3 MIDI", load the "DJControl Inpulse 200 MK3" mapping, enable it
mixxx --controller-debug

# 4. In a second terminal, watch what the hardware sends while Mixxx runs
aseqdump -p "DJControl Inpulse 200 Mk3"
grep "Loading controller mapping" ~/.mixxx/mixxx.log | tail -1   # should now name the MK3 file
```

Mixxx searches `~/.mixxx/controllers/` before `/usr/share/mixxx/controllers/`. The `--controller-debug` flag logs every incoming message, in the form `incoming: <device>: t:<ms> status 0x91 ... ctrl 0x07, val 0x7F` ([cmdlineargs.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/util/cmdlineargs.cpp)). Use `aseqdump` rather than `amidi`. PortMidi on Linux uses the ALSA sequencer and does not ask for exclusive access, so sequencer readers can share the port ([pmlinuxalsa.c](https://github.com/PortMidi/portmidi/blob/master/pm_linux/pmlinuxalsa.c); [Blokas ALSA doc](https://blokas.io/pimidi/docs/alsa/)). A rawmidi `amidi -p hw:2,0,0` is expected to fail as busy, though this was not tested. Press every control and compare the output with the codes in the mapping header:

- Deck A buttons are on `0x91`: Play `0x07`, Cue `0x06`, Sync `0x05`, PFL `0x0C`, Loop `0x03`, jog touch `0x08`, Stems `0x09`/`0x0A`.
- Pads are on `0x96`, with bases `0x00`/`0x10`/`0x20`/`0x30` for HOT CUE, FX, LOOP and SAMPLER. SHIFT adds `+0x08`.
- Deck knobs are on `0xB1`: volume `0x00`, filter `0x01`, low `0x02`, mid `0x04`, high/gain `0x05`, the 14-bit pitch fader `0x08`/`0x28`, and the jog `0x09`/`0x0A`.
- The crossfader is `0xB0 0x00`.
- Deck B uses the next channel up.

Hercules' official MIDI chart for the *original* Inpulse 200 uses the same scheme and is the closest official reference ([Hercules MIDI PDF](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse200/DJControlInpulse200_MIDI_Commands_V_1_0.pdf)). No MK3 chart could be retrieved, because Hercules' support site refused automated fetches.

If the community mapping fails on Linux, fall back to Mixxx's built-in *Inpulse 200* mapping. The MK3 map reuses the original 200's codes for play, cue, pads and the arrow LEDs, so it is a closer fit than the 300. That is an inference, not a test. You would lose the Beatmatch Guide: Mixxx's original-200 page lists it as not mapped ([Mixxx manual: Inpulse 200](https://manual.mixxx.org/2.4/en/hardware/controllers/hercules_djcontrol_inpulse_200)).

**On the Mixxx version**, the companion report *AI DJ with Mixxx plan.md* recommends 2.6.1, with 2.5.7 as the minimum. The deciding reason applies even more to a teacher: **2.5.6 can report stale `beat_distance` right after a seek**, fixed in 2.5.7 ([#17663](https://github.com/mixxxdj/mixxx/pull/17663)). The beatmatch scores below are built on `beat_distance`. Upgrading to 2.6 has a cost: the MK3 mapping's Stems buttons switch from Brake/Spinback to stem playback. Decide the version before building Lesson 8.

## Twelve core lessons plus an ear-training strand, every drill traced to a source

### How to read the lesson cards

Each card keeps the evidence labels from the research notes:

- **[published exercise]**: the source itself frames it as a practice drill.
- **[published technique]**: the source gives how-to steps but not a drill.
- **[reference]**: background or rules only.
- **Practitioner guidance**: technique principles from desi wedding DJ sites (Lunarkal, Dance Mania Dubai) and phrase conventions from an Indian DJ school's YouTube channel (Destiny School of DJ). The notes did not label these, so this plan treats them as guidance, not drills.

The "Source steps" row paraphrases the source closely. Text in quotation marks is verbatim: it was checked against the research notes, which record that their quotes were matched against the page text. Quoted text in *italics* inside Feedback rows is this plan's example message, not a source quote. The "Source's success criterion" row gives only what the source states, and most sources state nothing numeric. Everything in a **"Teacher's design choice (calibrate)"** row is this plan's own setting. That covers ms bands, bar tolerances, extra repetitions and scaffolding, and none of it is an established standard. Shared signal names are `[ChannelN]` controls from the Mixxx controls reference ([Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)), plus raw MIDI codes from the MK3 mapping header.

### Why this order

Only one published ordering was found. Digital DJ Pool, citing Native Instruments, says "The first three DJ transitions to learn are the fade, the cut, and the bass swap… Once those feel automatic, add a filter fade, echo out, loop blend, and spinback. That order matters." It adds that "Effects come later because no echo can rescue two tracks that were started at the wrong point" ([Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)). Lessons 2–8 follow that order exactly.

Putting levels, counting and cue prep first is this plan's own sequencing. Existing scored trainers do something similar: DJ Trainer starts with hot-cue prep and counting phrases ([DJ Trainer](https://github.com/kodog2008/dj-trainer)), and DJ Life Simulator opens with beats, bars and phrases ([Steam](https://store.steampowered.com/app/3994790)). Beatmatching by ear runs as a parallel strand, not a gate. Digital DJ Tips argues it is important but only a small part of DJing ([DDJT](https://www.digitaldjtips.com/is-dj-beatmatching-by-ear-important/)), and its fade and cut lessons can run with Mixxx Sync on.

Bollywood reps sit inside each lesson, not in an appendix. Bollywood, Punjabi and romantic pop lean most on Lessons 1, 3, 6, 7, 8 and 9.

**Session format.** VirtualDJ advises: "Practice in focused 15-minute sessions. A short session with a clear target beats an hour of casually starting and stopping tracks" ([VirtualDJ](https://virtualdj.com/articles/how-to-beatmatch-by-ear)). Digital DJ Tips names three practice areas: technical transitions until they are consistent, full-set run-throughs "mistakes and all", and "Record every set and listen back" ([DDJT where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)). The teacher therefore runs each session as one 15-minute drill block with a single target. It records through Mixxx and ends with a review.

**Track folders.** Put teacher-chosen pairs in the `practice` folder as a Mixxx playlist (a design choice, explained in the architecture section).

### Lesson 0 — Keep the meters green and match loudness

| | |
|---|---|
| Evidence | **[reference]** [Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx); [DDJT 10 mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/); [DDJT radio edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/). **No published drill exists**, so this is a standing check inside every later lesson, not a separate exercise. |
| Source steps | Keep meters mostly near the top of the green. The average should not sit in yellow, though transients may briefly enter it. Red means clipping, so turn gain down. Change listening volume as close to the speakers as possible. Level-match the incoming track in the headphones with trim/gain: "The new song has to be as loud as the old one!" DDJT mistake #5: "Get in the habit of keeping things 'green' early on." |
| Source's success criterion | Meters average in the green and never sit in the red. The new track is as loud as the old one. |
| On your controller | No level meters were found on the 200 MK3, so watch Mixxx's on-screen meters. Gain sits on the SHIFT layer (with pickup) in the community mapping. The MASTER and HEADPHONES knobs are hardware sound-card controls that Mixxx cannot see ([MK3 manual page](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/manual/hercules_djcontrol_inpulse_200_mk3.md)). They are the "close to the speakers" volume. |
| Teacher observes | `[ChannelN] pregain`, `vu_meter`, `peak_indicator`; `[Main] vu_meter`, `peak_indicator`. |
| Teacher's design choice (calibrate) | Count clip events and their duration in each attempt. Flag a per-deck VU jump at the handoff. Flag a loudness jump of more than about 2–3 LU between outgoing and incoming sections; that figure is a starting value from the notes, not a standard. |
| Feedback | Example post-attempt message: *Main clipped 3 times in bars 9–12; deck B gain was high. Use SHIFT + high knob.* Optional live cue: flash the browser LED red on a `[Main]` peak. The colour values come from the original 200's table and are unverified on the MK3. |

### Lesson 1 — Count, map and cue: beats, bars, phrases

| | |
|---|---|
| Evidence | **D2 [published exercise]** [DDJT five transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/). **D3 [published technique]** [DDJT radio edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/). Phrase and hot-cue advice: [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). Bollywood: **[practitioner guidance]** [Destiny School of DJ](https://www.youtube.com/watch?v=-0_8zeA8VXA) and [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/). |
| Source steps (D2) | "Songs have beats, beats are grouped into bars of four, and bars are grouped into phrases of eight." Count out loud while learning. "We get our students to scribble down song maps showing where everything comes and goes." "The rule is to line up phrases, not just beats and bars". Digital DJ Pool adds: "Phrases commonly run for 4, 8, or 16 bars"; put a hot cue on the first beat of a useful intro; count the outgoing track in groups of four bars. |
| Source steps (D3) | Count "1, 2, 3, 4", pressing CUE on each count, then press PLAY on the fifth. Quantize corrects small errors. |
| Bollywood material | Destiny School of DJ's video descriptions say "4 Bars = 1 Phrase (Pop, Hip Hop, Bollywood Down Tempo & Original Music)" and "8 Bars = 1 Phrase (EDM Music)". They give a structure: "Intro - Breakdown (1st Verse Lyrics) - Buildup - Drop - 2nd Break (2nd Verse) - Buildup - 2nd Drop - Outro." Lunarkal: "Mark the first dependable downbeat, vocal entry, hook, performance start, and safe exit where relevant." Only the video descriptions were read; the step-by-step video content could not be extracted. |
| Source's success criterion | D2: "Count along with the video and you'll hear the changes land exactly where you expect them" (qualitative). D3: none stated. |
| EDM rep | A song map of two `electronic` tracks, with hot cues at each section start. |
| Bollywood rep | A song map of one `bollywood`, one `punjabi` and one `romantic pop` track, marking Lunarkal's five points as hot cues. The 4-bar (Destiny) and 8-bar (DDJT) phrase rules conflict, so **the learner decides the phrase length for each track by ear, and the teacher stores it per track**. |
| Teacher observes | Song map: `hotcue_X_position`, converted to bar numbers on the deck's beatgrid. Positions are interleaved stereo samples, so divide by 2 × `track_samplerate` to get seconds ([Mixxx Controls](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)). Cue-play: raw MIDI timestamps of CUE (`0x91 0x06`) and PLAY (`0x91 0x07`) presses, compared with the playing deck's beat times from `beat_distance` and `beat_active`. |
| Teacher's design choice (calibrate) | **Downbeat anchor.** Mixxx's beatgrid has beats but no downbeats or phrases, so every bar and phrase score in later lessons needs a per-track anchor. In this lesson the learner sets hot cue 1 on the first dependable downbeat (Lunarkal's first mark) and confirms it by ear; the teacher numbers bars and phrases from it, using the phrase length stored for that track. No verified anchor means no phrase score for that track. Run D3 twice. First run it as published, with quantize on. Then run it with quantize off, so the press timing is visible, because with quantize on Mixxx phase-aligns the deck when it starts ([enginebuffer.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/engine/enginebuffer.cpp#L776-L788)). Score press offset in ms after a latency calibration (see risks). Compare song-map cues with an automatic section analysis, tolerantly: in real mixes, different DJs' cue points on the same track matched exactly only 23.6% of the time, and 40.4% fell within 4 beats ([Kim et al. 2020](https://ar5iv.labs.arxiv.org/html/2008.10267)). |
| Feedback | Early on, blink the Play LED on each downbeat and fade this out later. `beat_active` fires on every beat, so the teacher counts beats from the track's anchor to pick out the downbeats. Example post-attempt message: *Your hook cue sits 2 beats before the bar line; snap it to bar 33?* |

### Lesson 2 — The fade and the basic beatmix (published order, step 1)

| | |
|---|---|
| Evidence | **D6 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). **D7 [published technique]** [DDJT five transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/). |
| Source steps (D6) | Setup: choose two tracks within a few BPM; find a clean 16- or 32-bar intro on the incoming track; mark an outro on the outgoing track; match tempo and check beatgrids; preview in headphones. Then: play A with its fader fully up; cue B and match tempo; start B on the first beat of a new phrase; raise B over 8 or 16 bars, then lower A over the next 8 or 16. Use instrumentals or sparse intros at first. |
| Drill (D6, verbatim) | "Record ten fades using the same two tracks. Make five over 8 bars and five over 16. Listen back without looking at the waveforms." |
| Source steps (D7) | "Set a cue point on the first beat of the new track (which is also the first beat of its first phrase). Press play at the start of a phrase in the old track, and slowly bring the new one in. Leave everything else on the mixer at 12 o'clock and the crossfader in the middle". |
| Source's success criterion | D6 is qualitative: "Which length sounds like the songs intended it?" D7: none stated. |
| EDM rep | The D6 drill as written, using two `electronic` tracks with beat-only intros. |
| Bollywood rep | D6 applied to Bollywood by this plan. The source says to use sparse intros, and DDJT notes that "hip-hop, pop, rock and funk… often have no long sections to beat mix over". So use DJ edits or remixes with an intro from the `bollywood` and `punjabi` folders. DDJT names intro/outro edits as DJ tools ([DDJT where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)). |
| Teacher observes | `[ChannelN] volume`, `[Master] crossfader`, `play`; B's start beat on A's phrase grid; fade length in bars, from B becoming audible to A becoming inaudible; `[Recording] status`. |
| Teacher's design choice (calibrate) | The sources only say "match tempo", so Sync is allowed in this lesson and beatmatching is marked "not observed". A start within ±1 beat of a phrase line counts as *on phrase*. **B's rise and A's fall are scored as two separate segments**, because the source raises B over 8 or 16 bars and then lowers A over the next 8 or 16. Each segment should be within ±1 bar of the intended length, so a correct 16-bar fade spans 32 bars in total. |
| Feedback | The source says to listen back *without waveforms*, so the teacher first plays back the recording and asks you which length worked, before showing any plot. Then it shows the measured start offset and fade length for all ten fades, task-focused and with no grade alone ([Shute 2008](https://myweb.fsu.edu/vshute/pdf/shute%202008_b.pdf)). |

### Lesson 3 — Cuts: cut on the one, dropmix, end-to-end (published order, step 2)

This is **the core Bollywood lesson**. Digital DJ Pool recommends the cut for "hip-hop, pop, open-format sets, large BPM changes". Native Instruments says "Hip hop, drum'n'bass, open format and urban DJs tend to use shorter mixes, cut in tracks 'on the one' (the downbeat)" ([Native Instruments](https://www.native-instruments.com/blogs/blog/dj-transitions)).

| | |
|---|---|
| Evidence | **D9 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). **B1/B2 [published technique]** [DDJT dropmix](https://www.digitaldjtips.com/dropmix-like-a-pro-hip-hop-dj/). **D14 [published technique]** [DDJT five transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/). Bollywood: **[practitioner guidance]** [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/). |
| Source steps (D9) | Put B at the first beat of a recognisable section. Match gain in the headphones. Count A's final phrase. On the next "one", close A and open B together. Keep hands off the effects. |
| Drill (D9, verbatim) | "Load two songs with very different tempos. Cut between them at random points, then at phrase boundaries." |
| Source steps (B1, drop on the one) | Cue the incoming track at a phrase start. Raise both channel faders. Set the crossfader to the side away from the incoming deck. At the end of the outgoing phrase, "at the beginning of the next bar you will hit play on the deck you are transitioning to and quickly move the crossfader to that side." It does not work "if the vocals start before the beginning of the bar". |
| Source steps (B2, drop on the four) | Find the 2 and 4 snares. Cue on the "four", one beat before the next 1. Press play on the four and move the crossfader more slowly so the songs briefly overlap. Use it when vocals start just before the 1. The source says it feels awkward to beginners. |
| Source steps (D14) | End-to-end: let A finish, then start B on the first beat of the next phrase. Fade-out: fade A to silence just as B starts on the 1 of a phrase. Stop/start: stop A dead; B should open with something recognisable or dramatic. DDJT's pop fade variant drops A by about "two-thirds" over a few seconds, starts B, then finishes the fade. |
| Bollywood guidance | Lunarkal: "A direct cut can sound cleaner than a long blend when both tracks have dense vocals or percussion. Set a hot cue on the first strong downbeat of the incoming track, then make the switch at the end of a phrase in the outgoing song." |
| Source's success criterion | D9: "The second version will usually feel intentional even without beatmatching"; "A clean cut preserves the rhythm". B1: "If timed correctly the transition, while being very fast, should sound pretty seamless." B2 and D14: none stated. |
| EDM rep | D9 with an `electronic` track into a `punjabi` track (a very different tempo, as the drill requires). |
| Bollywood rep | D9 within `bollywood`, `punjabi` and `romantic pop`, then B1 into tracks whose vocals start on the 1 and B2 into tracks whose vocals start just before it. This is **a published open-format drill applied to Bollywood by this plan**, not a published Bollywood drill. |
| Teacher observes | Raw MIDI times of the crossfader (`0xB0 0x00`) and fader (`0xB1/0xB2 0x00`) moves and of the Play press. A's `beat_distance` and bar-in-phrase at those moments, and B's start against its hot cue (`hotcue_1_position`). A `pregain`/VU comparison just before and after the cut, for DDJT's "as loud as the old one" rule. |
| Teacher's design choice (calibrate) | Turn quantize off on B, so the timing of B's Play press is yours. Each move has its own target, all within about 1/8 beat (about 59 ms at 128 BPM). D9 and B1: A closes and B opens on the downbeat that starts A's next phrase. B2: B's Play lands on beat 4 of A's last bar, and the crossfader reaches B by the following one. D14 end-to-end and fade-out: B starts on the 1 of a phrase, with A finished or faded to silence at that moment. Stop/start: A stops and B starts at a phrase change. For the "random points" half of the drill, record the points without scoring them, so the learner can hear the contrast the source describes. |
| Feedback | Example messages: *Cut landed on beat 3 of bar 4, two beats early. Count A's last phrase aloud.* For B2: *Play was pressed on beat 4; crossfader reached B 120 ms later.* |

### Lesson 4 — Bass swap (published order, step 3)

| | |
|---|---|
| Evidence | **D8 [published technique]** [DDJT five transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/), plus a variant in [DDJT muddy mixes](https://www.digitaldjtips.com/why-your-dj-mixes-sound-muddy/). **D8 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). |
| Source steps (DDJT) | "The same mix, but with the new track's bass EQ turned down as it comes in. Four bars into the eight-bar transition, swap them over: bass down on the old track, bass up on the new one." Alternative: "after a couple of musical phrases, swap the bass over: down on the old track and up on the new one, on the start of a phrase." |
| Source steps (DDJP) | Match B's tempo and phrase to A. Turn B's low EQ down before opening its fader. Bring B in over 8 or 16 bars. At the next phrase, swap the low EQs. Fade A out. "Don't boost both bass controls past their center position." |
| Drill (DDJP, verbatim) | "Use two drum-forward tracks at the same BPM. Record five swaps at different phrase changes." |
| Source's success criterion | "Your channel meters should remain stable through the swap." (DDJP). The sources disagree on swap timing, but all of them put the swap on a bar or phrase boundary. **The teacher scores against whichever variant you are practising.** |
| EDM rep | The DDJP drill as written, with two drum-forward `electronic` tracks. |
| Bollywood rep | Only with remixes or edits that have a rhythmic intro. Lunarkal: "When an edit has a usable rhythmic intro, bring it in under the current track and control the low end." This is practitioner guidance, not a drill. |
| Teacher observes | `[EqualizerRack1_[ChannelN]_Effect1] parameter1` on both decks (0–1–4, with 1 as centre); the swap time on the bar and phrase grid; per-deck and `[Main] vu_meter`. |
| Teacher's design choice (calibrate) | The swap time is taken as the moment each low knob passes a midpoint (for example `parameter1` ≈ 0.5, a design choice). *On boundary* means both decks pass that midpoint within one beat of the chosen bar line. *Overlap* is time with both lows above the midpoint; in a correct swap it is close to zero. The source's no-boost rule is a separate check: flag either low above 1.0 (centre) while both decks are audible. For *meters remain stable*, use the variance of `[Main] vu_meter` across the swap window compared with the 4 bars before it; first check whether `vu_meter` is measured before or after the fader and EQ (see risks). Bass-clash detection weights each deck's low-EQ gain by that track's precomputed low-band energy, so breakdowns without bass do not raise false alarms. That method comes from the notes and is not a published one. |
| Feedback | Early reps: a short headphone count (*swap in 4, 3, 2, 1*) before the target bar, faded out as mastery rises. Example post-attempt message: *Both lows were up for 1.5 bars at bar 5 and the main meter jumped; swap in one motion.* |

### Strand B — Beatmatching by ear, 15 minutes a session alongside Lessons 2–8

| | |
|---|---|
| Evidence | **D4 [published exercise]** [DDJT learn to beatmatch](https://www.digitaldjtips.com/learn-to-beatmatch/). **D5 [published exercise]** [VirtualDJ](https://virtualdj.com/articles/how-to-beatmatch-by-ear). |
| Source steps (D4, eight steps) | 1) Pick "two electronic songs that are a similar BPM and a 4/4 time signature" that you know. 2) Cue B on the first beat of a bar at a phrase start, where the beat runs at least 30 s without a breakdown. 3) A goes to the speakers, B to the headphones, one ear on. 4) Choose one easy sound in B that plays once or twice a bar. 5) Start A, then start B so the first beats of the bars align. 6) Listen for B's sound getting ahead or falling behind. 7) When it gets confusing, stop B, go back to the cue and retry. Slow B if it got ahead, speed it up if it fell behind; "If you're not sure, try adjusting the pitch either way by 10% – now can you tell a difference?" 8) "Using your controller's pitch bend or jog wheel, give track B a tiny nudge forward or back until the sound is back in line, and then alter the pitch to get closer to the correct setting. Always remember that when adjusting you always need to make these two steps, and in that order." |
| Drills (D5, verbatim) | "The covered-screen drill: Hide BPM values and waveforms, then match two steady tracks for 30 seconds using only headphones. Check the display afterward, not during the attempt." "The one-minute hold: Get two tracks aligned and keep them together for a full minute. If you need frequent nudges, focus on finer pitch-fader adjustments." "The phrase-launch drill: Start the incoming track on the first beat of a 16- or 32-beat phrase. Practice until your launch timing feels automatic." "The recovery drill: Intentionally knock the incoming track out of time, then correct it without stopping." Home exercise: "deliberately set Deck B a little too fast. Listen until you can confidently say which track is pulling ahead before looking at the display." |
| Source rules | "Think of the pitch fader as the long-term correction and the jog wheel as the short-term correction." If you cannot tell fast from slow: "Make the tempo difference bigger on purpose, identify the direction, then reduce the difference." |
| Source's success criterion | 30 s matched by ear; held for "a full minute"; launch timing "feels automatic"; recovery "before the crowd notices." DDJT states none. |
| Material | D4 explicitly calls for electronic 4/4 tracks, so the strand starts in `electronic`. **No Bollywood beatmatching drill was found.** Later reps may use `punjabi` or `bollywood` remixes only after they pass the grid check in Lesson 9. That is this plan's choice. |
| Required settings | **Widen the pitch range first.** D4's 10% test move is impossible at an ±8% range, so set a wider range in Mixxx preferences (read back as `rateRange`). **Sync off and quantize off on deck B.** Sync makes beatmatching unobservable, and quantize phase-aligns B on Play ([enginebuffer.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/engine/enginebuffer.cpp#L776-L788)). For the covered-screen drill, **all live help is off**: guide arrows, headphone voice and on-screen overlay. The source says to check the display afterward. |
| Teacher observes | `rate` (pitch fader) and `bpm` on both decks, and the raw jog messages (`0x09`/`0x0A`, touch `0x08`). The phase difference is computed **inside one JS timer callback** from both decks' `beat_distance`, not from two separately streamed values. Derived values: tempo error %, phase error in ms, drift slope over 4–8 bars, nudge count (phase steps with no `rate` change), pitch-fader moves, and time to lock. |
| Teacher's design choice (calibrate) | Phase bands from the notes, all **uncalibrated starting values**: under 10 ms tight; 10–20 ms fine-tune; 20–40 ms audible flam; 40–60 ms correct now; over 60 ms trainwreck. "Held" means under 20 ms for 90% of the window. A 0.1% tempo error drifts about 1 ms per second. **The mapping's default 0.1 BPM guide tolerance therefore still drifts about 47 ms per minute at 128 BPM**, so arrows going dark does not mean the track will hold for a minute. Measure the pitch fader's smallest `rate` step before setting tempo goals. |
| Scaffolding | Hercules suggests switching the Beatmatch Guide off once the basics are learned ([Hercules datasheet](https://www.fullcompass.com/common/files/34101-HerculesDJDJControlInpulse200Datasheet.pdf)). VirtualDJ describes moving "from a fully assisted workflow to a stripped-back setup that makes your ears lead the mix." The teacher therefore uses the arrows in early D4 reps and removes them for D5. |
| Feedback | Live, early reps only: the Tempo arrows mean *ride the pitch fader* and the Beat Align arrows mean *nudge the jog*. Example post-attempt message: *B was 0.4% fast. You nudged 9 times and moved the pitch fader once. Nudge, then fix the pitch, in that order* (DDJT's two steps). |

### Lesson 5 — Filter fade

| | |
|---|---|
| Evidence | **D10 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). The source says NI includes the filter fade in its beginner set of five. |
| Source steps | Bring B in quietly on the phrase, with its bass reduced. Over 8 bars, turn A's filter slowly toward high-pass. Swap the basslines as A thins. Lower A's fader before the filter sounds harsh. Return the filter to centre before loading the next track. |
| Drill (verbatim) | "Repeat the same transition with a high-pass and a low-pass exit." |
| Source's success criterion | None numeric. The source notes that high-pass "usually preserves energy" and low-pass "often feels like the room is moving away." |
| Bollywood rep | The same drill applied to `punjabi` → `bollywood` pairs with rhythmic intros (this plan's application). |
| Teacher observes | `[QuickEffectRack1_[ChannelN]] super1` (0.5 = centre), with raw filter knob `0xB1 0x01`; `volume`; low EQ; `LoadSelectedTrack` events. |
| Teacher's design choice (calibrate) | Sweep length should be within ±2 bars of 8. A's fader should be down before `super1` reaches its extreme. The source's own last step is directly checkable: **was the filter back at 0.5 before the next load?** |
| Feedback | Example message: *Filter still at 0.82 when you loaded the next track. Re-centre it first.* |

### Lesson 6 — Echo out

| | |
|---|---|
| Evidence | **D11 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). **[published technique]** [DDJT echo out at any BPM](https://www.digitaldjtips.com/echo-out-any-bpm/) and [DDJT where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/). Caveat: [DDJT stop using echo out](https://www.digitaldjtips.com/stop-using-echo-out/). |
| Source steps (DDJP) | Prepare B at the start of a strong phrase. On the final word or drum hit in A, activate a 1/2- or 1-beat echo. Close A's fader while the tail continues. Start B on the next downbeat. Switch the echo off before it crowds B. |
| Source steps (DDJT, any BPM) | Set the echo to 1 beat with high feedback. Tap the *incoming* track's BPM into the FX unit so the repeats match the new tempo. Trigger the echo and cut the old track. Let 4 repeats play and start the new track on the 5th; with a faster echo, wait 8 repeats and come in on the 9th. Their example goes from about 149 to 117 BPM. |
| Drill (DDJP, verbatim) | "Try the echo on a vocal, a snare, and a melodic stab." |
| Source's success criterion | None stated. DDJT's caveat: "The moment you trigger that echo, you've lost control of it…" |
| On your controller | The FX pad mode (`0x96 0x10`+) exists, but which effects the community mapping's FX pads trigger is not in the notes. Verify it in the mapping before the lesson; otherwise enable the echo unit from the screen. |
| Bollywood rep | The source recommends echo out for "tempo changes and tracks without a clean outro". That describes many Bollywood originals, so this is a primary Bollywood technique, for example `romantic pop` → `punjabi`. |
| Teacher observes | `[EffectRack1_EffectUnitN] enabled` and `group_[ChannelN]_enable`, with Echo loaded from a saved chain preset; A's `volume` close time; B's `play` time relative to the echo repeats (beats at the tapped BPM); echo-off time. |
| Teacher's design choice (calibrate) | **Score against the variant being taught, with the Digital DJ Pool version as the default.** DDJP: B starts on the next downbeat after A closes, and the echo is off before it crowds B. DDJT: B starts on repeat 5 (or 9). Both within 1/8 beat. Whether Mixxx's Echo can be set to the incoming track's tempo rather than the deck's own is unverified, so the DDJT variant waits on a hardware test. The *final word* step has no Mixxx signal, so the teacher can only check it if a vocal-activity map is precomputed from a separated vocal stem (see the companion AI DJ report's analysis pipeline). Otherwise score only the bar position. |
| Feedback | Example message: *B came in on repeat 4. Count the repeats: four, then go on five.* |

### Lesson 7 — Loop blend: stretch a short intro or outro

| | |
|---|---|
| Evidence | **D12 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). The source cites NI on loop lengths of 1, 2, 4, 8, 16 or 32 beats. Bollywood: **[practitioner guidance]** [Dance Mania Dubai](https://www.dancemaniadubai.com/post/bollywood-dj-remix-setup-guide-for-beginners). |
| Source steps | Find a clean 4- or 8-beat section without vocals. Set and test the loop *before* the live transition. Start the incoming track on the phrase. Blend or bass-swap while the loop repeats. Exit the loop on a phrase boundary, or fade that deck out. |
| Drill (verbatim) | "Turn a four-bar intro into a 16-bar mixing section." |
| Bollywood guidance | "many songs have non-standard intros, live-feeling percussion, tempo changes, or dramatic breakdowns. You can mark the first beat of a dhol section, jump to a hook, or loop an instrumental bar to stretch a transition." |
| Source's success criterion | "If the loop becomes obvious after the second repeat, choose a less melodic passage." |
| On your controller | The LOOP pad mode (`0x96 0x20`+), the Loop button (`0x91 0x03`), and ½/×2 loop length via SHIFT + jog ring in the community mapping. |
| Teacher observes | `loop_enabled`, `loop_start_position`/`loop_end_position`, `beatloop_size`, and the loop exit time on the phrase grid. Whether a loop was set on that deck *before* the incoming deck became audible: the source's *set and test before the live transition* step. |
| Teacher's design choice (calibrate) | The loop must be an exact power-of-two beat length. The exit must land within one beat of a phrase line. The intro must be extended to 16 bars ±1. |
| Feedback | Example message: *You set the loop while B was already audible. Prepare it during A's previous phrase.* |

### Lesson 8 — Spinback and brake

| | |
|---|---|
| Evidence | **D13 [published exercise]** [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/). |
| Source steps | Prepare B at a recognisable first beat. Count to the end of A's phrase. Trigger the spinback or brake on the final beat. Close A before the effect becomes noise. Drop B on the next "one". |
| Drill (verbatim) | "Record three versions with different effect lengths." |
| Source's success criterion | "The shortest version that communicates the move is usually the strongest." |
| Bollywood rep | The source lists it for "high-energy open-format changes, throwbacks, and large BPM jumps". Use it for `bollywood` → `punjabi` peak changes (this plan's application). |
| On your controller | On Mixxx below 2.6, the community mapping puts Brake/Spinback on the Stems buttons (`0x91 0x09`/`0x0A`). On 2.6 those buttons play stems instead, so the lesson needs a remap. |
| Teacher observes | Raw Stems-button MIDI, `play`, A's `volume` close, B's `play` time against A's downbeat grid. |
| Teacher's design choice (calibrate) | Trigger on A's final beat, ±1/8 beat. B starts on the next one. Log the three effect lengths so you can compare them blind. |
| Feedback | After the attempt, a blind A/B/C playback of the three takes, then the timing numbers. |

### Lesson 9 — Bollywood-grade prep: variable-tempo grids, BPM gaps and half-time

This lesson has **no published drill**. It brings together the practitioner guidance that matters most for your folders and practises it with the drills from Lessons 3, 6 and 7.

| | |
|---|---|
| Evidence | **B3 [published technique]** [DDJT radio edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/); **D15 [reference]** [Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx); **[practitioner guidance]** [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/); BPM-gap techniques from [NaJade](https://djnajade.com/how-to-mix-different-bpms/) (practitioner, with steps). |
| Grid check (Lunarkal) | "Check the beginning and ending of older or variable-tempo tracks instead of trusting the first analyzed grid. If the markers move away from the drums, correct the grid or prepare a shorter section that you know is dependable." For tempo-changing edits, "mark where the tempo begins to move, because the displayed BPM may describe only part of the file." |
| Half-time and tempo (Lunarkal) | "Tracks at 64 and 128 BPM can share the same underlying pulse. Thinking in half-time can help connect slower and faster sections without applying a large pitch change to either song. Confirm the phrasing by ear rather than relying only on the numbers." Also: "Pitching every song toward a single BPM can make the music sound strained." Mixxx's Sync Lock handles half and double tempo ([Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx)). |
| Radio-edit workflow (B3) | Prep grids, hot cues, mixloops, key and "minisets". Count and map sections, then mix at section boundaries into a recognisable "big" part. If the new track is faster or slower "by some margin, you can't beatmix it – and so you need to use one of the many techniques that don't require beatmixing, or execute an obvious, synced, BPM shift." |
| BPM-gap techniques (NaJade) | 0–6 BPM: normal blend. 6–12: gradual pitch ride over 8–16 bars in a breakdown or percussion-only outro. 12–20: drum-loop bridge (loop 4 bars of kick and percussion, run it solo 4 bars while nudging tempo, then bring in B), or an acapella or stem bridge. Over 20: halftime or double-time switch, or a hard cut on beat 1. |
| Practice | Lesson 3's D9 drill across your largest BPM gaps; Lesson 6's echo out from about 100 to about 128; Lesson 7's loop as the drum-loop bridge. **These are published drills applied to these tempo gaps by this plan.** Song BPM ranges for Bollywood and bhangra were not found in an authoritative source; the 100–120 BPM dhol figures describe loop packs, not songs ([Platinum Loops](https://www.platinumloops.com/downloads/dhol-loops/)). Measure your own folders instead. |
| Teacher observes | `local_bpm` stability across the track against `file_bpm`. Grid-versus-onset alignment from an offline beat tracker such as Beat This ([PyPI](https://pypi.org/project/beat-this/)). Your corrections through `beats_translate_curpos` and `beats_translate_match_alignment`. |
| Teacher's design choice (calibrate) | A track is "grid-reliable" if the beat-tracker residual stays within about ±20 ms. That is the companion report's threshold and a judgement call. Unreliable tracks are **blocked from beatmatch scoring** and allowed only in cut, echo and loop lessons. A 2:1 tempo ratio is treated as compatible. |
| Why the caution | No beat, key or structure benchmark on Bollywood or Punjabi music was found. On Carnatic music, off-the-shelf Beat This dropped to 71.3 beat F1 and 27.6 downbeat F1 ([arXiv 2509.11241](https://arxiv.org/html/2509.11241)). A wrong grid makes every phase score wrong. |
| Feedback | Example message: *This track's grid drifts 60 ms by the last chorus. Fix the grid, or use only cut, echo and loop techniques on it.* |

### Lesson 10 — Harmonic choices

**[reference]** [Mixed In Key](https://mixedinkey.com/workflows/how-to-use-the-camelot-wheel/): "If your current track is 8A, try mixing into 8A, 7A, 9A, or 8B. Those are the safest starting points for harmonic mixing." These moves "do not guarantee every pair will blend". Digital DJ Tips' mistake #3 is mixing vocal over vocal ([DDJT 10 mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/)). **No harmonic drill was found**, so there is no exercise card. Every transition report shows the Camelot relation, computed from `[ChannelN] visual_key`, the key after any pitch shift (including the shift from tempo changes when keylock is off), never the file key. Track suggestions favour compatible keys. For Bollywood, the companion analysis notes warn that Western key labels fit raga-derived melodies only loosely. So a clash flag on a Bollywood pair is a prompt to listen, not a verdict.

### Lesson 11 — Selection, energy, full run-throughs and record-and-review

| | |
|---|---|
| Evidence | **D18 [published practice method]** [DDJT where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/); [Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx). **D19 [reference]** [DDJT 10 mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/); [DDJT radio edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/). Bollywood: **[practitioner guidance]** [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/). |
| Source steps | Full-set run-throughs "mistakes and all", recorded and listened back. "You ALWAYS choose the song first, then decide how to mix". Avoid peak tracks at warm-up, overusing FX, rigid playlists, and back-to-back pre-mixed edits. Let the key moment play before leaving. Lunarkal adds event-moment playlists, 1–5 energy ratings, dhol-led Baraat blocks, and must-play and do-not-play lists. |
| Source's success criterion | None numeric. DDJT also warns: "You simply cannot learn the right place to transition in your tracks at home." The teacher's limits should be stated to you, not hidden. |
| Teacher observes | The Mixxx recording (WAV or FLAC); the session's history playlist in `~/.mixxx/mixxxdb.sqlite` (`Playlists.hidden = 2`), opened read-only ([playlistdao.h](https://github.com/mixxxdj/mixxx/blob/2.5/src/library/dao/playlistdao.h)); every transition report from the session. |
| Teacher's design choice (calibrate) | A 30-minute open-format run-through: `bollywood` → `punjabi` → `electronic` → `romantic pop`. The block order is this plan's choice. Each transition is scored with the matching lesson scorer. The review ends with **one thing to work on next**, a pattern from Crossfader's Mix Feedback ([Crossfader](https://wearecrossfader.co.uk/)), plus self-referenced progress, such as "your average phase error dropped from 28 to 14 ms this week" (the notes' example). |

### Optional — Scratching basics

**D17 [published technique with practice advice]** [Crossfader](https://wearecrossfader.co.uk/blog/scratching-for-beginners/):

1. Calibrate jog and crossfader sensitivity, and set the tightest crossfader cut-in.
2. Baby scratch: hand on the jog with the crossfader open, move forward and back to a beat or metronome, then vary to half and double speed.
3. Transformer: a baby scratch plus a quick crossfader open and close.
4. Practise slow before fast, use a metronome, and record and listen back.

The source gives no formal criteria. DJ Class teaches the baby scratch one-handed with no crossfader ([DJ Class](https://djclass.net/learn/scratching-for-beginners)), so the teacher should follow one source per session. The teacher observes jog-top messages (`0x0A`), touch (`0x08`) and the Vinyl state, and could score stroke timing against a metronome. That is a design choice with no published threshold.

## The teacher's machinery: observe, score, cue, coach, demonstrate

The companion report *AI DJ with Mixxx plan.md* already covers the virtual-MIDI bridge, the read-only database checks and the offline analysis pipeline (Beat This, sections, vocal stems). **Build those once and share them.** This section covers only what a teacher adds. Two parts of the teacher are new: what it observes (your hands as well as Mixxx's state) and what it outputs (cues and coaching, not mixing).

**Observation needs two streams.** Mixxx has **no OSC or network API in any release**; PR #14388 is still open ([PR #14388](https://github.com/mixxxdj/mixxx/pull/14388)). Mixxx also does not record control events, a 2014 request that is still open ([Launchpad #1338409](https://bugs.launchpad.net/mixxx/+bug/1338409)). The teacher therefore logs everything itself:

- **Stream A: your hands.** A python-rtmidi/mido reader subscribes to sequencer port 24:0 next to Mixxx. It records press and release timing, jog ticks and fader moves with timestamps. Shared reading is supported by how PortMidi subscribes ([pmlinuxalsa.c](https://github.com/PortMidi/portmidi/blob/master/pm_linux/pmlinuxalsa.c)).
- **Stream B: what Mixxx did.** A small `Teacher-Telemetry` mapping is bound to a virtual port, extending the pattern of Mixxx's own output-only "MIDI for light" mapping ([Midi_for_light-scripts.js](https://github.com/mixxxdj/mixxx/blob/2.5/res/controllers/Midi_for_light-scripts.js)). It uses `engine.makeConnection` for event controls; use `makeConnection`, not the unbuffered variant, so that no change is skipped ([controllerscriptinterfacelegacy.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/scripting/legacy/controllerscriptinterfacelegacy.cpp)). A 20–50 ms timer handles continuous values. Values go out as 14-bit pairs or SysEx (`F0 7D … F7`). Unlike MIDI for light, this mapping is **bidirectional**: it also accepts teacher commands and applies them with `engine.setValue` (starting recording, setting a hot cue, driving controls in demo mode). **Both streams are timestamped on one clock** in the teacher process, and beat phase between telemetry samples is interpolated from `bpm` and the last `beat_distance`.

You need both streams because **raw MIDI is not the same as Mixxx's state**. With SHIFT layers and knob pickup, a knob movement may do nothing until the knob is "caught". That gap is itself a teaching signal: *your pitch fader hasn't picked up yet*. Create the virtual port before Mixxx starts (via `snd-virmidi`, or an rtmidi port with matching in/out names). Don't start its name with "MIDI Through Port", which 2.5.6 hides outside developer mode ([portmidienumerator.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidienumerator.cpp)).

**Lesson tracks come from a prepared playlist.** Stock Mixxx cannot load a file by path; `engine.loadTrack` exists only in a stale PR ([PR #16518](https://github.com/mixxxdj/mixxx/pull/16518)). The teacher therefore builds each lesson's pairs into the `practice` playlist, and you press Load. The teacher confirms which track is on each deck by matching `duration` and `file_bpm` against a read-only database query.

**The scoring engine is rule-based, one pure scorer per drill.** This is the structure DeckTrainer plans ([DeckTrainer](https://landingpage-79b.pages.dev/blog/inside-decktrainer.html)). Each scorer takes the drill's target events (the source steps on the cards) and the observed event log, and outputs per-step results. That granularity matters. In VanLehn's review, step-based tutoring (d ≈ 0.76) came close to human tutoring (0.79), while answer-based tutoring reached only about 0.31 ([VanLehn](https://eric.ed.gov/?id=EJ946764); [slides](https://quality.mit.edu/files/2012/01/Quality-Symposium-Kurt-VanLehn.pdf)). So the teacher reports each step (*tempo matched, phase locked, entered on the phrase, bass swapped*) rather than one grade.

Before it blames you, the engine applies these validity rules:

| Condition | What the engine does |
|---|---|
| Suspect beatgrid | Check the grid first and blame the grid, not you |
| `sync_enabled` = 1 | Mark beatmatching "not observed" |
| Quantize on | Score press timing from raw MIDI only, and mark phase "not observed" |
| Just after a seek or cue jump | Discard samples on 2.5.6 |
| Variable-tempo track | Score cuts against hand-verified hot cues, not the grid |
| No verified downbeat anchor | Give no bar or phrase score for that track |

Mastery is tracked per skill with Bayesian Knowledge Tracing. A lesson unlocks when P(known) ≥ 0.95 on its prerequisites, a threshold conventional in BKT tutors ([BKT demo](https://www.cs.williams.edu/~iris/res/bkt-balloon/index.html); [pyBKT](https://ar5iv.labs.arxiv.org/html/2105.00385)). Turning each attempt into a pass or fail for BKT uses the calibrate-yourself thresholds on the cards.

**Real-time cues go through LEDs first and voice second.** The controller's free visual channels per deck:

| Channel | MIDI | Teaching meaning |
|---|---|---|
| Tempo arrows | `0x91 0x23`/`0x24` (deck B `0x92`) | Pitch fader down/up |
| Beat Align arrows | `0x91 0x21`/`0x22` | Nudge jog back/forward |
| Play LED | `0x91 0x07` | Blink on downbeats: *start B on the next downbeat* |
| Pads | `0x96 0x00–0x03` (+mode, +SHIFT) | *Trigger hot cue N now* |
| Browser LED colour | `0x90 0x04`/`0x05` | Lesson status (colours unverified on MK3) |

LED values are `7F` on and `00` off ([Hercules MIDI PDF](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse200/DJControlInpulse200_MIDI_Commands_V_1_0.pdf)). External programs can write to the controller while Mixxx owns it, but **the last writer wins**. Mixxx's output bindings and the MK3 script's change-only arrow updates will overwrite the teacher's LEDs. The robust design is a forked "teacher" variant of the MK3 mapping with a `teacherMode` flag that suspends `_updateGuide` and the chosen pad outputs ([scripts.js](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3/blob/master/Hercules-DJControl-Inpulse-200-MK3.scripts.js)). That script already computes tempo error from the `bpm` difference and phase error from the wrapped `beat_distance` difference every 50 ms, so the fork reuses an existing beatmatch-error signal (tested by its author only on macOS).

The feedback policy follows the learning research. Shute's review supports immediate, specific, task-focused feedback for novices and harder tasks, and delayed or summary feedback for easier tasks and stronger learners. It warns against grades without comments, normative comparison, interrupting an engaged learner, and text-only feedback ([Shute 2008](https://myweb.fsu.edu/vshute/pdf/shute%202008_b.pdf)). The motor-learning "guidance hypothesis" warns that constant augmented feedback creates dependence. It recommends bandwidth feedback, given only when error leaves a band, with fading over time ([PMC3153799](https://pmc.ncbi.nlm.nih.gov/articles/PMC3153799)). The evidence for complex skills is mixed ([PMC4893479](https://pmc.ncbi.nlm.nih.gov/articles/PMC4893479)), so fading the cues once mastery passes about 0.7 is a design choice to A/B test, not a rule.

**Headphone voice is cached, short and phrase-timed.** Shute lists oral delivery among things to avoid where possible. For a DJ whose hands and eyes are busy, this plan's design choice is that short neutral cues may still be the best channel, to be tested, paired with an LED or on-screen record you can re-check. Cues live at three tiers:

- **Live tier.** Pre-synthesised clips of 1–4 words (*faster*, *nudge*, *swap in 4*), rate-limited to about one per 8 bars and spoken only at phrase boundaries or breakdowns.
- **Post-attempt tier.** Full speech from local Piper. Its maintained fork is now GPL-3.0 ([piper1-gpl](https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/main/README.md)), and a vendor benchmark puts its time to first audio at about 1.7–1.8 s ([Picovoice](https://picovoice.ai/docs/benchmark/tts/)). That is too slow for in-beat cues, which is why live cues are cached.
- **Questions.** Push-to-talk into faster-whisper with VAD ([faster-whisper](https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/README.md)), using an unused controller button. The Assistant button `0x90 0x03` is a candidate to test.

Routing works by feeding the speech into `[Auxiliary1]` with `pfl = 1` and `main_mix = 0`, so the coach is heard only in your headphones ([Mixxx Controls](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)). Whether a PipeWire loopback works as a Mixxx aux input is unverified.

**The LLM coach may only talk about measured events and prescribe catalogued drills.** After each attempt the analyser emits a `TransitionReport`:

- event IDs and bar range
- phase error p50/p95, drift events, tempo error
- bass-clash bars, clip events, key relation
- whether sync was used, and grid confidence

The coach turns the report into 1–3 sentences on the single most important issue. Claude is called with client tools under `strict: true` ([tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview); [strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)). The tools are:

- `get_transition_report`, `get_metric_timeseries`, `get_skill_mastery`
- `set_exercise`, `start_demo`, `cue_tts`
- `query_lesson_library`

**`query_lesson_library` returns only the drill cards in this report, by ID, with their source URLs.** So the coach can schedule *D9 with a Punjabi pair* but cannot make up a drill. That enforces your *actually correct, not made up* requirement in software, not by trust. The grounding matters because LLM feedback can contain substantial errors even when the model is given correct solutions ([arXiv 2511.04213](https://arxiv.org/pdf/2511.04213)). A second-model screen before delivery is a workable mitigation ([arXiv 2508.05952](https://arxiv.org/pdf/2508.05952)). The coach therefore cites event IDs, a cheap verifier checks every number and bar reference against the report, and when no event explains *why did that sound bad?*, the coach says so and labels its guesses as hypotheses. Use a fast model for per-attempt comments and a stronger one for planning the next session. Keep the learner profile in your own store: BKT state, recurring errors, personal bests.

**Demo mode shows you the move, then hands the controls back.** The evidence for learning by watching is real but limited. Observation beats practice alone, but the advantage is much larger for movement form than for outcomes ([Ashford et al.](https://core.ac.uk/download/10876139.pdf)), and a 2022 review calls the PE evidence divided ([Han et al.](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9407861/)). Several demonstrations before and early in practice worked best ([Weeks & Anderson](https://epublications.regis.edu/facultypubs/1235)). Backspin already ships a "Show me" button that performs the move and then judges your retry ([Notebookcheck](https://notebookcheck.net/Backspin-teaches-DJ-mixing-in-your-browser-with-21-free-lessons.1456398.0.html)).

A demo runs in this order:

1. Narrate the plan.
2. Drive `play`, `rate`, `volume`, the crossfader and EQ through the telemetry mapping, following the drill's source steps.
3. Record the control curves as a "ghost".
4. Reset to the same cues and let you repeat.
5. Overlay your curves on the ghost.

Demo two or three times early, then stop. The Inpulse faders are not motorised, so after a demo your physical knobs no longer match Mixxx. The mapping needs `engine.softTakeover` on every continuous control the teacher drives ([Launchpad 555547](https://bugs.launchpad.net/bugs/555547)). Writes that arrive over a virtual MIDI device may not count as non-MIDI changes, so this must be tested.

## From mapping fix to adaptive coach in five phases

| Phase | Deliverable | Lessons enabled | Exit test |
|---|---|---|---|
| 0. Hardware truth | Community MK3 mapping installed; every control verified with `aseqdump` against the header codes; Mixxx version decided (2.5.7+); the risk tests below run | — | Every control and LED confirmed; arrows light on a BPM mismatch |
| 1. MVP observer | Raw-MIDI logger and bidirectional `Teacher-Telemetry` mapping on a virtual port, on one clock; per-track downbeat anchors and phrase lengths; JSONL logs; recording toggled by the teacher; lesson pairs as a `practice` playlist; text reports after each attempt | L0, L1, L2, L3 (with Bollywood reps) | 10 D6 fades and a D9 cut set scored, with timings matching a hand check of the recording |
| 2. Ear and EQ | Beatmatch metrics computed in JS; forked "teacher" MK3 mapping with `teacherMode` LEDs; cached headphone cues through aux PFL | Strand B, L4 | D5 drills scored with guide on and off; LED writes not overwritten |
| 3. Grounded coach | `TransitionReport`; Claude with strict tools; drill-catalogue lookup; verifier; session planner | All so far | Every coach claim traceable to an event ID; no drill outside the catalogue |
| 4. FX and demo | Echo, filter, loop and spinback scorers; demo mode with ghost overlay; soft takeover on driven controls | L5–L8 | Hand-back with no value jumps |
| 5. Bollywood depth and adaptivity | Grid-reliability audit with the shared analysis pipeline; BPM-gap practice; harmonic display; run-through reviews; BKT gating and cue fading; optional Mixxx 2.6 stem variants | L9–L11 | Variable-tempo tracks kept out of beatmatch scoring; thresholds recalibrated from your own blind listening ratings |

No source gives time-to-learn figures sturdy enough to put dates on these phases. Point Blank runs beginner DJ skills as a roughly three-month course ([Point Blank](https://dev.pointblankmusicschool.com/courses/la/dj-courses/dj-skills-level-1)). Beatmatching estimates are anecdotal.

## Risks and questions to settle on the hardware first

The biggest risk is not technical. **No validated method for automatically scoring DJ transitions was found**, and no published audible-phase-error tolerance exists for DJ beatmatching. The perception figures in the notes (roughly 10–30 ms) came from search summaries, and which paper reports which figure was not verified. So every band in this report is a starting value. Calibrate them in the first weeks: record your attempts, rate them blind by ear, and move the thresholds until the teacher's verdicts match yours. The second risk is **thin Bollywood evidence**. No graded Bollywood or Punjabi curriculum exists in the sources. Destiny School of DJ's videos were read only through their descriptions. Lunarkal and Dance Mania Dubai are small commercial sites. If a better Indian source turns up, add its drills to the catalogue with their own labels. Do not let the coach fill the gap.

Test these on your machine before building past Phase 1:

| Open question | Why it matters | How to test |
|---|---|---|
| Does the community MK3 mapping work fully on Linux? | Tested only on macOS | Press every control under `--controller-debug`; check every LED |
| Can `aseqdump` or python-rtmidi read port 24:0 while Mixxx runs, without disturbing it? | Stream A depends on it | Run both; confirm no dropped input in Mixxx |
| Does Mixxx 2.5.6 see a virtual port created before launch, paired as one in/out device? | Stream B depends on it | `snd-virmidi`, or an rtmidi port with identical names; check Preferences → Controllers |
| Do teacher-written LEDs persist? Do the "Guide ON" arrow notes `0x1C–0x1F` exist on the MK3? Are the pads single-colour or RGB? | Cue design | Send test notes; toggle the BEATMATCH GUIDE button |
| What is the latency from audio to ear and from button to log? | Press-timing scores are meaningless without it | A tap-along calibration to a metronome track at the start of each session |
| What is the pitch fader's smallest `rate` step? | Sets the reachable tempo-match goal | Sweep slowly and log `rate` |
| Is `vu_meter` pre- or post-fader and EQ? | The bass-swap *meters remain stable* criterion | Move the fader on a steady tone and watch `vu_meter` |
| Does `beat_distance` go stale after cue jumps on your version? | Phase scores | Jump to hot cues and log `beat_distance` against the beat |
| Do teacher writes through virtual MIDI trigger soft takeover? | Demo hand-back | Drive the EQ from the teacher, then touch the knob |
| Can a PipeWire loopback act as a Mixxx aux input for headphone-only speech? | Voice channel | Route TTS into `[Auxiliary1]` with `pfl = 1`, `main_mix = 0` |
| How fast does `console.log` from a script reach `mixxx.log`? | Fallback telemetry | Timestamped log lines |
| How does the telemetry mapping switch the forked MK3 mapping into `teacherMode`? | Scripts cannot create new controls and each mapping has its own JS engine, so they can only talk through an existing control. The notes leave this unresolved | Find an existing control that is unused in your setup and that both mappings can read and write; otherwise write LEDs directly while teacher mode keeps the script off them |
| Can Mixxx's Echo run at the incoming track's tempo, as DDJT's echo-out-at-any-BPM needs? | Lesson 6 variant | Check the echo's sync and period parameters with two decks at different BPMs |

The sources also flag two teaching limits. Digital DJ Tips says you "simply cannot learn the right place to transition in your tracks at home", so the teacher should send you out to play for people, not imply it replaces that. And because removing scaffolds too late builds dependence, every assist the teacher adds — arrows, count-ins, waveforms — needs a planned exit.

## Conclusion

The research changes what "AI teacher" should mean here. The intelligence that matters is not a model that knows DJing. It is a measurement layer that turns Mixxx's control state and your raw MIDI into per-step facts, plus a closed drill catalogue that keeps the coach from inventing what to practise. Mixxx already exposes almost everything such a teacher needs, and the community MK3 mapping already computes the core beatmatch error signal. The real unknowns are hardware behaviour and threshold calibration, and both can be settled in the first sessions on your own controller.

For Bollywood the conclusion is pointed. The published drills that fit your music best are the open-format ones: cut on the one, dropmix, echo out, loop blend and spinback. They do not need long beat-only intros or rock-steady grids. Running them on your own Bollywood, Punjabi and romantic-pop folders, with a grid check that decides which tracks can be scored for beatmatching at all, gives you a practical curriculum without inventing one. Your own logged and blind-rated attempts are also the first dataset that could tell anyone what good Bollywood transitions measure like.
