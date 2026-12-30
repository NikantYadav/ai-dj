# Let Mixxx keep time, let AI choose cues

The research points to one design for a very good AI DJ on Mixxx. An external Python "conductor" analyses your library offline, plans the set, and decides where and how each transition happens. A custom Mixxx controller mapping, reached over a virtual MIDI port, carries those decisions out using Mixxx's own sync, quantize, loop and EQ controls, and the language model stays out of anything timing-critical. What matters most is **choosing cue points, phrases and vocal-safe overlaps**, not elaborate crossfade curves. In the strongest recent study on vocal pop, changing only the source of the cue points cut listener ratings from **5.6 to 4.8 out of 10** ([DJustify](https://arxiv.org/pdf/2610.33434)). Because your library is mostly Bollywood, Punjabi and romantic Hindi pop, the plan defaults to short overlaps, cuts on the downbeat and echo-outs, and keeps long blends for tracks with clean beat-only intros and outros. Two unknowns must be tested before anything else. First, **stock Mixxx has no command to load a specific file**, and whether its library-selection controls can stand in for one is unproven. Second, the research found **no beat, key or structure benchmark for Bollywood or Punjabi music**, so you have to measure accuracy on your own tracks.

## Cue placement, not crossfade curves, separates good AI DJs from crossfaders

The most relevant evidence for your library is DJustify, an October 2026 preprint submitted to ICASSP 2027. Unlike the EDM-focused systems, it targets vocal-rich pop: 400 English, Mandarin, Korean and Japanese tracks at 75–140 BPM. Its authors argue that fixed rules work for EDM because of its regular phrases and instrumental intros, but fail for pop, where track choice, cue point and technique depend on each other ([DJustify PDF](https://arxiv.org/pdf/2610.33434)).

An LLM (Qwen3.6-35B-A3B, 4-bit, run locally on one 48 GB GPU) proposes the next track, the cue-out and cue-in points, the overlap length and a technique. Techniques range from long blends to cuts with echo, brake, backspin or filter. Cue points may only fall on phrase ends, section boundaries, harmonic restarts or low-frequency onsets. A deterministic checker then catches four kinds of failure and repairs them for up to four rounds: mid-phrase cuts, vocal collisions, energy holes, and entries that stay stuck in the incoming track's intro.

Its blind single-transition test used 103 listeners and a 1–10 scale:

| System | Mean rating |
|---|---|
| Human DJ | 6.7 |
| DJustify | 5.6 |
| DJustify with Bittner-style cues | 4.8 |
| Spotify-style crossfade | 4.7 |
| Mosaikbox | 4.0 |

DJustify stayed **significantly below the human DJ on single transitions** (p = .0003). Its "no detectable gap from a human" result comes only from the separate set-level test, which rated story coherence and transitions within whole sets ([DJustify PDF](https://arxiv.org/pdf/2610.33434)). The checker made the system more reliable without raising its mean rating. It rescued rare disasters, such as a lead vocal cut mid-phrase, where experienced listeners' ratings rose from about 2 to about 5. The share of plans that could actually be executed was 91% with neither reasoning nor checker, 98% with reasoning alone and 99% with both, so reasoning, not the checker, produced most of that gain. The paper's footnote points to a repository at github.com/ddman1101/DJustify, which the research did not inspect.

Two older results point the same way. In DJtransGAN's test with 136 valid participants, there was **no significant difference among GAN-learned, linear and rule-based EQ and fader curves**. Experienced listeners blamed bad pairing and poor cue choice instead ([arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)). Mosaikbox (ISMIR 2024) showed that **removing clashing stems** during transitions significantly improved perceived quality on drum & bass. Its rule attenuates the outgoing vocal when vocals overlap for more than 2 s ([Mosaikbox, TU Wien](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)). On DJustify's pop test, however, Mosaikbox scored below a plain crossfade, which warns against carrying EDM rules into a Bollywood library; the notes give no significance test for that pair. Commercial automix fails in the same places. Apple Music AutoMix has been criticised for transitioning too early and for odd genre pairings ([9to5Mac](https://9to5mac.com/2025/06/16/automix-apple-music-ios-26/); [heise](https://heise.de/-11139247)).

The largest analysis of real DJ mixes, by Kim et al. (ISMIR 2020), covers 1,557 mixes and 20,765 transitions and supplies most of the defaults. Transition lengths **peak at multiples of 32 beats**, one 8-bar phrase. **86.1% of tracks are tempo-stretched by less than 5%.** Only 2.5% of tracks are transposed, almost always by one semitone. And 73.6% of cue points that different DJs chose on the same track fall within 8 bars of each other, so good cues are predictable. That corpus is **mostly House and Trance** ([arXiv 2008.10267](https://arxiv.org/abs/2008.10267)), and the research found no comparable analysis of pop or Bollywood mixes.

Practitioner guidance for open-format sets points the other way. Open-format and urban DJs "tend to use shorter mixes, cut in tracks 'on the one'" ([Native Instruments](https://www.native-instruments.com/blogs/blog/dj-transitions)). Digital DJ Tips notes it "wouldn't make sense to mix out of a pop song before it's even hit the chorus" ([Digital DJ Tips](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)).

The South Asian sources are thinner. **Lunarkal**, a vendor that sells Bollywood edit packs, recommends direct cuts on clear downbeats when both tracks are dense, halftime links such as 64↔128 BPM, and checking for beatgrid drift on variable-tempo recordings ([Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)). A wedding guide warns that **garba and raas have their own rhythmic structure**, and that playing them at the wrong tempo clears the floor ([weddingdjfinder](https://weddingdjfinder.com/blog/south-asian-wedding-dj-guide)). Another wedding-DJ guide calls beatmatched club transitions "a bonus at a wedding, not the point", a quote known only from a search summary ([VirtualDJ](https://virtualdj.com/articles/how-to-prepare-wedding-playlists)).

The plan therefore puts most of its effort into downbeat, phrase, section and vocal analysis, and into pairing tracks according to the technique that will join them. The library of transition templates stays small and simple.

## Stock Mixxx can be driven over virtual MIDI, but loading a named track is unsolved

Released Mixxx (2.5.x and 2.6.x) has **no OSC, HTTP, WebSocket or other remote-control API**. Maintainers closed HTTP/REST pull requests, including one pitched for "AI-assisted DJing", saying the consensus is to support OSC rather than an HTTP server ([PR #16239](https://github.com/mixxxdj/mixxx/pull/16239)). The only active OSC effort, PR #14388, is still unmerged ([#14388](https://github.com/mixxxdj/mixxx/pull/14388)). The controller scripting engine has no network or file access. In 2.5.6 it is a plain `QJSEngine` with only the console extension ([controllerscriptenginebase.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/scripting/controllerscriptenginebase.cpp)).

Scripts can still talk to the outside world over MIDI. They can send MIDI short messages and SysEx, and `engine.makeConnection()` fires a callback whenever a control changes ([Midi Scripting wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)). The workable channel is therefore a loop: Python opens a virtual ALSA-sequencer MIDI port, a custom XML+JS mapping turns incoming messages into `engine.setValue()` calls, and the same mapping streams deck state back to Python as SysEx.

The closest existing implementation is **visterion/mixxx-mcp-bridge**. It is Linux-only and targets Mixxx 2.5. It sends commands as 14-bit CC, subscribes its script to 122 controls, and streams `S|group|key|value` SysEx frames back with a 2 s heartbeat. It also lists a `load_track` tool, which the research did not inspect. It is very immature: 0 stars and 3 commits when checked. Its notes say Mixxx must be started after the bridge, because there is no MIDI hot-plug, and that a blocking 16-bar fade can exceed MCP client timeouts ([visterion/mixxx-mcp-bridge](https://github.com/visterion/mixxx-mcp-bridge)). The same fork reports that the original cloudygetty mixxx-mcp is broken on 2.5, so visterion is the better reference.

Every control a DJ touches is exposed as a `[Group],key` pair ([Mixxx Controls, 2.5 manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)):

| Area | Controls |
|---|---|
| Transport and position | `play`, `cue_gotoandplay`, `playposition`, `duration`, `track_samples` |
| Beat and tempo | `beat_distance`, `beat_active`, `bpm`, `rate`, `sync_enabled`, `beatsync`, `quantize`, `keylock` |
| Cues, loops, jumps | hotcues, intro/outro markers, `beatloop_X_activate`, `beatjump_X_forward` |
| Mixer and FX | `[EqualizerRack1_[ChannelN]_Effect1] parameter1–3` and kills, `[QuickEffectRack1_[ChannelN]] super1`, four effect units |
| Auto DJ | `[AutoDJ] enabled`, `fade_now`, `skip_next` |

One undocumented behaviour helps a lot. In the 2.5.6 source, pressing `play` on a stopped deck with `quantize` on calls `requestSyncPhase()`, so **the deck starts beat-aligned with the deck already playing** ([enginebuffer.cpp @2.5.6](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/engine/enginebuffer.cpp#L776-L788)). That alignment is to the beat, not the bar. **Mixxx has no downbeat or phrase model**, so the conductor has to count bars and send `play` during the correct beat. At 128 BPM a beat lasts about 470 ms, which is a wide target. On Linux the controller thread polls every 5 ms, and script timers have roughly 20 ms resolution ([controllermanager.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/controllers/controllermanager.cpp); [wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)). Both are fine for beat-level decisions, provided the sample-accurate work stays inside Mixxx.

**Loading a chosen track is the main constraint.** No control, script call or network command in stock 2.5.6 or 2.6 loads a given file path. `LoadSelectedTrack` and `[Playlist] LoadSelectedIntoFirstStopped` act on whichever library row is selected, and no control reports which row that is. The other loaders, `LoadTrackFromDeck` and `CloneFromDeck`, only copy from another deck ([controls manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)). According to the manual, the `[Library]` Move and Scroll controls emulate keypresses and need the Mixxx window focused. `AutoDjAddTop` and `AutoDjAddBottom` also act on the current selection, so topping up the Auto DJ queue during a set has the same problem. A script call, `engine.loadTrack(group, path)`, exists only in **PR #16518, which is open, marked stale and unmerged** ([PR #16518](https://github.com/mixxxdj/mixxx/pull/16518)).

The library database could carry a pre-planned order. It is a plain SQLite file at `~/.mixxx/mixxxdb.sqlite`. Beatgrids and keys are stored as protobuf blobs; cues, playlists and the hidden Auto DJ queue are ordinary rows ([schema.xml](https://github.com/mixxxdj/mixxx/blob/2.5/res/schema.xml)). However, Mixxx caches track objects and writes them back when they are evicted, so **external writes have to happen with Mixxx closed**. That rule is inferred from the source and from the design of the community tool cratekeeper ([globaltrackcache.cpp](https://github.com/mixxxdj/mixxx/blob/2.5.6/src/track/globaltrackcache.cpp); [cratekeeper](https://github.com/druppin/cratekeeper)). Reading the database while Mixxx runs is fine.

The only stock mechanism documented to load tracks in order on its own is Auto DJ, working from its queue. A conductor that walks a prepared playlist itself, using `[Playlist] SelectNextTrack` and then `LoadSelectedIntoFirstStopped`, relies on the same untested selection behaviour. If that fails, the MVP fails, not just the request feature.

The loading strategy is therefore a ladder, settled by testing in M0. The first choice is conductor-driven playlist navigation, with each load checked against a read-only database query. If that fails, try the same with the Mixxx window kept focused. If that also fails, let Auto DJ do all the loading while the conductor rides EQ and triggers `fade_now`. The last resort is a Mixxx build with PR #16518. Building from source is realistic on Arch; an Arch build-environment script landed in 2.5.7 ([CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)).

On version, upgrade from 2.5.6 to **2.6.1** (22 December 2026) after backing up `~/.mixxx`. The minimum acceptable version is 2.5.7. Version 2.5.6 can report stale `beat_distance` and `beat_closest` values right after a seek, and that fix (#17663) is in 2.5.7 and the 2.6 branch ([#17663](https://github.com/mixxxdj/mixxx/pull/17663)). Version 2.6 also adds two things this plan uses. It plays NI `.stem.mp4` files with volume, mute and quick-effect controls for each stem ([Mixxx 2.6 release](https://mixxx.org/news/2026-12-21-mixxx-2_6-released)). Its sync now targets the current BPM rather than the file BPM ([CHANGELOG](https://github.com/mixxxdj/mixxx/blob/main/CHANGELOG.md)). The research did not check whether Arch's `extra/mixxx` package already ships 2.6. A native PipeWire backend exists only on main, which will become 2.7 ([#16590](https://github.com/mixxxdj/mixxx/pull/16590)), so keep your ALSA backend.

Mixxx ships a `Hercules_DJControl_Inpulse_200` mapping but **no separate Mk3 file**, and whether the stock mapping fully covers the Mk3 was not verified ([res/controllers @2.6](https://github.com/mixxxdj/mixxx/tree/2.6/res/controllers)). A read-only check of your machine (in the companion teacher research) found that `~/.mixxx/mixxx.cfg` currently binds the Mk3 to the **Inpulse 300** mapping. The strongest Mk3-specific option is the community mapping [dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3](https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3). It was tested only on macOS, so try it in M0. Each controller in Mixxx has its own mapping, so the Inpulse and the AI bridge should be able to run side by side.

## Architecture: a slow planner, a beat-locked executor and an always-armed fallback

The architecture copies the split that every credible system uses: an LLM or optimiser plans, and deterministic code handles timing ([visterion bridge](https://github.com/visterion/mixxx-mcp-bridge); [DJustify](https://arxiv.org/pdf/2610.33434)). This also follows Anthropic's advice to prefer predefined workflows over open-ended agent loops and to design tools so that mistakes are hard to make ([Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)). The claw-dj hackathon project reached the same conclusion: its GUI-driving agent was too slow for anything beat-critical, so a deterministic MIDI engine handles those parts ([claw-dj README](https://github.com/InServiceOfX/claw-dj/blob/HEAD/README.md)).

The system has five parts:

| Part | Job |
|---|---|
| Offline analysis pipeline | Analyses every track ahead of time and writes a feature store keyed by an audio-content hash |
| Set planner | Scores track pairs for each technique, searches over orders, and optionally uses an LLM for event briefs and requests |
| Executor | Runs the plan in a fast loop measured in beats |
| Mixxx bridge mapping (JS) | Applies commands, runs short ramps and streams deck state |
| Logger and replay harness | Records everything so bad transitions can be reproduced |

**Mixxx is the master clock.** The bridge streams `beat_distance`, `bpm`, `playposition` and `play` for each deck at roughly 20–50 Hz. The executor keeps a running estimate of the current beat index and resets it on every `beat_active` edge. Transition plans are written in beats on the outgoing track's bar grid, for example: "at A.beat 256 start B; at 272 swap lows; at 288 fade A out; eject A at 296".

Beat-critical starts use quantized `play` or hotcue calls. Only smooth ramps (fader, EQ, filter) are stepped from outside Mixxx. For the tightest timing, a recipe such as "bass swap at the next downbeat" can run inside the JS mapping, triggered by `beat_active`. This design is a synthesis from the control reference and the scheduling notes; no single source describes it.

Each deck moves through EMPTY, LOADING, VERIFIED, CUED, BACKGROUND, LIVE, OUTGOING and STOPPED. A deck may become CUED only after the correct track is confirmed loaded and has a usable grid. A transition may start only if the incoming deck is CUED about 32 beats in advance. Tracks without a reliable grid get only cut and echo techniques.

A fallback ladder stays armed at all times, so a planner failure never produces silence:

| Level | Trigger | Action |
|---|---|---|
| L0 | Normal | Planned transition |
| L1 | Plan invalid or incoming deck not CUED | 8–16 beat crossfade on the next phrase into a preloaded backup track |
| L2 | No backup loaded | Set `[AutoDJ] enabled` and then `fade_now`. The queue holds reserve tracks kept out of the main set, so nothing repeats |
| L3 | Outgoing track nearly over, nothing ready | `beatloop_activate` on the last clean 8–16 beats until a deck is ready |

Mixxx supports four software decks. The next planned track and one backup sit cued on the two decks that are not playing. A watchdog checks that at least one deck is audible and that the underrun counter, `[App] audio_latency_overload_count`, is not climbing ([controls manual](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)). Auto DJ needs one deck oriented left and one right, and it uses "the first two opposing decks" it finds ([Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx#auto-dj)). Whether it will engage cleanly mid-set, with two decks already playing, still has to be tested.

The LLM has a narrow, grounded role, and the MVP does not need it at all. It turns an event brief into a block skeleton, for example welcome/dinner, Bollywood warm-up, Punjabi peak, romantic interlude, final-hour peak. It turns spoken or typed requests such as "something more upbeat Punjabi" into structured filters. It re-ranks up to about 30 pre-filtered candidates. It may return only track IDs from the list it was given in that call, which is enforced by the output schema and checked again in code. It never touches `play` or the crossfader.

These limits target the main failure mode reported for production music agents, which is inventing tracks or artists that are not in the catalogue. NetEase's Melo agent countered it with catalogue grounding and a "reflective retry" (abstract only, [arXiv 2607.23718](https://arxiv.org/abs/2607.23718)). The research also found no evaluation of how well LLMs know Bollywood or Punjabi catalogues.

At current Claude list prices ([Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing)), the notes estimate roughly $0.05 to $2 for a 50-track set with one call per track. That is a calculation, not a measurement:

| Model | Price per million tokens (input / output) |
|---|---|
| Haiku 5.5 | $0.10 / $0.50 |
| Sonnet 5.5/5.6 | $2 / $10 |
| Opus 5.5/5.6 | $4 / $20 |

Wedding halls often have poor internet, so the conductor must keep running on the optimiser alone when the model is unreachable.

| Component | Choice | Why | Caveat |
|---|---|---|---|
| Mixxx | 2.6.1 (2.5.7 minimum), with KeyFinder selected as the key analyser | Seek/beat-phase fix, stems, current-BPM sync. Queen Mary is the default key analyser ([analyzerkey.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/analyzer/analyzerkey.cpp)); Mixxx's 2.3 announcement said KeyFinder outperformed it, per a search summary ([Mixxx news](https://mixxx.org/news/2021-04-08-new-in-2-3-keyfinder)) | Arch package version unchecked; back up `~/.mixxx` |
| Transport | python-rtmidi/mido virtual port, custom XML/JS mapping, SysEx state return | Only route on stock Mixxx ([visterion](https://github.com/visterion/mixxx-mcp-bridge)) | Start the bridge before Mixxx; give the in and out ports identical names; avoid the "MIDI Through" prefix, which 2.5 hides ([portmidienumerator.cpp](https://github.com/mixxxdj/mixxx/blob/2.5/src/controllers/midi/portmidienumerator.cpp)) |
| Transport upgrade | OSC (PR #14388) behind a swappable interface | Maintainers favour OSC ([#16239](https://github.com/mixxxdj/mixxx/pull/16239)) | Unmerged, no timeline |
| Track loading | The M0 ladder above | No stock load-by-path ([PR #16518](https://github.com/mixxxdj/mixxx/pull/16518)) | PR stale; compatibility with 2.6 untested |
| Beats and downbeats | Beat This! (`final0` on GPU, `small0` on CPU), `dbn=False` | 89.1 beat F1 and 78.3 downbeat F1 on GTZAN; MIT code and weights ([paper](https://arxiv.org/html/2407.21658); [repo](https://github.com/CPJKU/beat_this)) | Weaker continuity without the DBN; poor off the shelf on Carnatic music |
| Sections | All-In-One, with SongFormer as an upgrade; MSAF (MIT) plus energy and vocal boundaries as the licence-clean option | All-In-One gives beats and intro/verse/chorus/outro in one pass ([all-in-one](https://github.com/mir-aidj/all-in-one)); SongFormer leads on its authors' benchmark ([SongFormer](https://github.com/aslp-lab/songformer)); [MSAF](https://github.com/urinieto/msaf) | All-In-One code is MIT, but it depends on madmom, whose model files are CC BY-NC-SA if loaded. SongFormer loads MuQ weights licensed CC BY-NC ([OpenMuQ](https://huggingface.co/OpenMuQ/MuQ-large-msd-iter)). None labels "drop" |
| Key | Mixxx KeyFinder plus Essentia `KeyExtractor` (`bgate`, its default); agreement sets confidence | Two independent estimates ([KeyExtractor](https://essentia.upf.edu/reference/std_KeyExtractor.html)) | No accuracy figure was found for `bgate`; Essentia is AGPL; no Bollywood key benchmark |
| Energy | Per-bar loudness and low-band (<150 Hz) energy, scaled to 1–10 levels on your own library | Licence-clean, and Mixed In Key-style one-level steps are the practitioner rule ([Mixed In Key](https://mixedinkey.com/book/control-the-energy-level-of-your-dj-sets/)) | The 1–10 scaling is this plan's design |
| Style similarity | Discogs-EffNet embeddings ([Essentia models](https://essentia.upf.edu/models.html)) or LAION-CLAP, which also allows text queries ([CLAP](https://github.com/LAION-AI/CLAP)) | Cheap style distance; CLAP lets the LLM search by description | EffNet weights are CC BY-NC-SA; CLAP checkpoint licence unstated; no embedding has been benchmarked for DJ transitions |
| Loudness | pyloudnorm (BS.1770, MIT) | Integrated LUFS, LRA and per-bar curves ([pyloudnorm](https://github.com/csteinmetz1/pyloudnorm)) | — |
| Vocals and stems | RoFormer vocal stem via audio-separator; Demucs `htdemucs_ft` for 4 stems; `stemgen` to `.stem.mp4` | Vocal-overlap detection is central for pop ([audio-separator](https://github.com/nomadkaraoke/python-audio-separator); [Demucs](https://github.com/facebookresearch/demucs); [stemgen](https://github.com/jclsn/stemgen)) | Demucs repo archived; licences of community RoFormer checkpoints vary; CPU separation takes about 1.5× the track length |
| Set ordering | Greedy start plus simulated annealing within blocks; receding horizon during the set | Proven in `setlist`; DJ-MC replans after every song ([setlist](https://github.com/AndrewBarba/setlist); [DJ-MC](https://arxiv.org/html/1401.1880)) | No existing tool targets an energy curve; that objective must be added |
| LLM | Claude structured outputs, or a local model, kept off the timing path | Schema-checked decisions that can only reference real track IDs ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)) | Local-model options were not researched |

## Analysis and transition logic tuned for a vocal-heavy Bollywood library

On GTZAN, Beat This! scores 89.1 beat F1 and 78.3 downbeat F1 without its optional DBN post-processing. The DBN improves downbeat continuity (CMLt rises from 67.3 to 73.3) at a cost of about one F1 point ([arXiv 2407.21658](https://arxiv.org/html/2407.21658)). Continuity is what a DJ grid needs. The closest evidence on Indian music comes from Carnatic classical recordings, not film music. There, off-the-shelf Beat This! fell to **71.3 beat F1 and 27.6 downbeat F1**, and fine-tuning on Carnatic data lifted it to 90.3 and 66.8 ([arXiv 2509.11241](https://arxiv.org/html/2509.11241)). Read that as a warning about downbeats, not as an estimate for your library. The notes hypothesise, without measurement, that DAW-produced Bollywood and Punjabi tracks from about 2000 onward will track well. The likely hard cases are older live-played film songs, rubato ālāp intros, and songs with 6/8 or dadra feels.

The M1 MVP uses Mixxx's own beatgrid for sync and hand-set phrase anchors. Beat This! downbeat and phrase labels arrive in M2, and the conductor maps them onto Mixxx's beats rather than writing them into the database. That avoids writing protobuf blobs. It also sidesteps the 20–40 ms shift that different MP3 decoders can introduce, which matters against a 70 ms beat tolerance ([all-in-one README](https://github.com/mir-aidj/all-in-one)).

For every track, fit a constant-tempo line to its beats and record the residual drift. Tracks within roughly ±20 ms over the whole song count as "grid-reliable". The rest are marked for cut or echo transitions only. That threshold is this plan's choice, informed by the Mixxx manual's warning that "even a 0.02 BPM error can make the grid drift on long tracks" ([Mixxx beat detection](https://manual.mixxx.org/2.6/en/chapters/preferences/beat_detection)).

Writing grids back into Mixxx (a `BeatGrid-2.0` blob plus `bpm_lock`, with Mixxx closed) waits until a round-trip test passes on a copied profile, using `--settings-path`. Mixxx's Serato-tag importer might be a safer way in, but that route is unverified. No model's rate of half-time or double-time BPM errors has been published. Cross-check BPM against a second tempo estimate and genre priors, and let the scorer accept 2:1 tempo relationships.

Phrase boundaries come from counting downbeats from an anchor bar, then snapping section boundaries from All-In-One or SongFormer to the bar grid. On electronic tracks, trust the 8-bar grid when a model boundary falls a bar or two away from it. On Bollywood tracks, where verses are often irregular, trust the model or the end of the vocal phrase. That split is a judgement call, not a measured rule.

CUE-DETR is the only learned open cue-point model. At one-beat tolerance with 16-bar phrasing it reaches F1 0.46, against 0.16 for Mixed In Key. It was **trained only on EDM** and accepts only MP3 input ([arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)), so use it only on the electronic part of the library. Its F1 and Zehren et al.'s figure of "about 96% usable" cues for a rule-based method measure different things and cannot be compared ([arXiv 2007.08411](https://arxiv.org/abs/2007.08411)).

For pop, the most important feature is **vocal activity per bar**, taken from a separated vocal stem. Mosaikbox counts a vocal as present above −40 dBFS and ignores segments shorter than 400 ms ([Mosaikbox](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)). Demucs runs at about 1.5× track length on a CPU ([Demucs](https://github.com/facebookresearch/demucs)), roughly 100 hours per 1,000 tracks by the notes' estimate. Unless a GPU is available, separate only tracks shortlisted for upcoming sets. Your hardware is unknown. Whisper is unreliable on songs: search summaries report that its language detection is often wrong and that it hallucinates on non-speech audio ([arXiv 2408.06370](https://arxiv.org/pdf/2408.06370)). Take language tags from file metadata first.

Key accuracy depends heavily on the analyser profile. Essentia's `edmm` profile scores 70.1 on EDM (GiantSteps) but **28.9 on Billboard pop**. The madmom CNN and Deezer's S-KEY sit around 71–74 on EDM ([arXiv 1706.02921](https://arxiv.org/pdf/1706.02921); [S-KEY](https://arxiv.org/html/2501.12907v2)). Most errors across genres confuse relative or parallel major and minor keys. For raga-inflected film songs, a rule of "same tonic, or ±1 on the Camelot wheel" should therefore be more robust than strict mode matching; that is an inference, not a tested result.

Licences narrow the choices. madmom's model files are CC BY-NC-SA ([madmom README](https://raw.githubusercontent.com/CPJKU/madmom/main/README.rst)), as are Essentia's models ([Essentia licensing](https://essentia.upf.edu/licensing_information.html)), and S-KEY's weights are limited to non-commercial research ([S-KEY repo](https://github.com/deezer/s-key)). The Essentia library itself is AGPL and KeyFinder is GPL, which restricts redistribution but not use. Beat This! with `dbn=False`, Demucs, pyloudnorm and MSAF are permissive. Personal use is unaffected. Before relying on the non-commercial models at paid wedding gigs, settle whether that counts as commercial use; this report is not legal advice.

The template library starts small. Vande Veire & De Bie's open-source drum & bass system supplies the most concrete blend parameters ([songtransitions.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/songtransitions.py); [tracklister.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/tracklister.py)). Its fade-ins last 16 bars. At the crossover it does a hard bass swap within one bar, with the highs swapped around it. It never plays two double drops in a row. Its 70 Hz and 13 kHz shelving filters and its dB curve do not map directly onto Mixxx's 3-band EQ, and the related dnb-autodj code is AGPL-3.0 ([aida-ugent/dnb-autodj](https://github.com/aida-ugent/dnb-autodj)), so borrow the ideas, not the code.

Two practitioner templates complete the core set. The first is an 8-bar bass swap with the lows swapped at bar 4 ([Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)). The second is an echo-out: set a 1-beat, high-feedback echo, cut track A, and bring track B in on the fifth repeat ([Digital DJ Tips](https://www.digitaldjtips.com/echo-out-any-bpm/)). A wedding DJ's guide matches technique to the tempo gap: a normal blend under 6 BPM, a tempo ride in a breakdown at 6–12, a drum-loop or acapella bridge at 12–20, and a halftime switch or hard cut on beat 1 beyond 20 ([NaJade](https://djnajade.com/how-to-mix-different-bpms/)).

The decision table below combines those sources with thresholds chosen for this plan. The ±5% stretch budget follows Kim et al.'s 86% figure. The vocal rule follows NaJade's advice to keep vocal tracks within ±4–6%.

| Condition | Default technique |
|---|---|
| Grid unreliable on either track | Cut on A's phrase end into B's first strong downbeat, or echo-out |
| BPM ratio near 2:1 | Halftime link, preferably as a cut or a short overlap |
| Stretch needed above 8% | Echo-out or hard cut |
| Stretch of 5–8%, or a vocal track needing more than 4% | Tempo ride in a drum-only section, or a cut |
| Vocals active in both tracks across the overlap | End the overlap before B's vocal entry, or cut or echo-out (Mosaikbox's 2 s rule) |
| Keys not the same, ±1 or relative major/minor | Overlap of 2 bars or less, or an echo or filter exit |
| Pop or Bollywood track with no beat-only intro | Let A pass its last chorus or hook, then a quick cut or fade into B's first downbeat or chorus |
| Electronic tracks, both with beat-only intro and outro | 16–32 bar rolling blend with a bass swap on a phrase line |

For set selection, score each candidate pair once for every technique, as `compat(A, B, technique)`, rather than giving the pair a single score. The `setlist` tool combines key and tempo scores by geometric mean, so a zero on either one vetoes the pair ([setlist](https://github.com/AndrewBarba/setlist)). That would block most genre jumps, even though key and tempo hardly matter for an echo-out or a cut.

Each pair score draws on the BPM difference (taking the best of 1×, 2× and ½×), Camelot distance, the energy change measured against the target curve, embedding similarity, the risk of overlapping vocals, language and genre cluster, era, and repeat penalties. Hard rules live in code, not in the scorer: no track repeats, artist spacing, a do-not-play list, an explicit-lyrics filter and the set end time.

Within each block of 10–20 tracks, a greedy start followed by simulated annealing with `setlist`'s moves is enough. Those moves are swap, relocate, 2-opt reversal and block move. During the set, commit only the next one or two tracks and replan after each transition. DJ-MC does the same because model error accumulates over long horizons ([DJ-MC](https://arxiv.org/html/1401.1880)). The research found no head-to-head comparison of solvers for DJ sets and no published validated weights, so the weights start hand-tuned and are later fitted to your logged ratings.

## A build plan that retires the riskiest unknowns first

The plan has three parts. Eight risk tests come first, each with a proposed pass condition and a fallback. Five milestones follow, ordered so that each one plays music unattended before the next layer depends on it. The last part sets out how quality will be judged. No calendar estimates are given, because nothing in the research supports one.

### Risks to test first

| Risk | Early test | Pass condition (proposed) | Fallback |
|---|---|---|---|
| Virtual MIDI bridge does not enumerate or pair | Start the bridge, then Mixxx 2.6.1. Check `aconnect -l` and Preferences → Controllers, then echo state back | In/out pair shows as one controller; SysEx round-trip works | `snd-virmidi` kernel ports, which do not depend on start order |
| **Wrong track or no track loads** | First read how visterion's `load_track` works. Then run 100 consecutive loads with `[Playlist] SelectNextTrack` and `LoadSelectedIntoFirstStopped`, once unfocused and once focused. Confirm each load by matching `duration` and `track_samples / track_samplerate` against a read-only DB query | 100/100 correct, or every mismatch detected and retried | The loading ladder: keep the window focused, then Auto DJ does all loading, then a Mixxx build with PR #16518 |
| **Beatgrid and downbeat accuracy on your tracks** | Hand-audit 40–50 tracks split across modern Bollywood, pre-2000 film, Punjabi/bhangra and electronic. Compare the Mixxx grid, Beat This! downbeats and your ear; log octave errors and drift | The share of grid-reliable tracks and the downbeat error rate are known for each category | Restrict unreliable tracks to cut or echo. Later, fine-tune Beat This! on corrected grids, which worked for Carnatic music ([arXiv 2509.11241](https://arxiv.org/html/2509.11241)) |
| Auto DJ fights the conductor | Enable it mid-set with two decks playing, then trigger `fade_now`; watch who controls the crossfader and decks | It engages and hands control back cleanly | Drop L2 and keep only L1 and L3 |
| EQ, filter and echo behave unexpectedly | Sweep `parameter1–3`, `super1` and an echo chain preset by ear and meter. Check whether the echo tail continues after the deck volume is cut | A calibrated value-to-dB table; the echo tail is audible after the cut | Use filter and fader exits instead of an echo tail |
| Inpulse 200 Mk3 and the AI fight over controls | Load a Mk3 mapping, either the community Mk3 mapping or stock Inpulse 200 (not the Inpulse 300 mapping currently bound), and move physical knobs after the AI has changed the same values | Every control works, and values do not jump | Add `engine.softTakeover` to the mapping, plus a "pause AI" button |
| Analysis throughput | Time each tool on 20–50 tracks on your machine | The first-pass analysis of the full library fits in a weekend | On CPU only, separate stems for shortlisted sets only |
| Non-commercial model licences at paid gigs | List every model in use with its licence | A commercial-safe tool path exists | Beat This! (no DBN), KeyFinder, pyloudnorm, MSAF, Demucs |

### Five milestones

| Milestone | Scope | Exit criteria (proposed) |
|---|---|---|
| **M0: Foundations and risk tests** | Upgrade to 2.6.1 after backing up `~/.mixxx`. Build the bridge mapping (commands in, SysEx state out). Run every risk test above | Every go/no-go question answered, a loading strategy chosen from the ladder, and grid reliability known for each genre |
| **M1: MVP, a fixed-playlist AI DJ** | A Python conductor with a beat-index estimator and the deck state machine. Mixxx's own grid with `sync_enabled` and `quantize`. Hand-set phrase anchors. Three templates: 8-bar bass swap, echo-out and cut on the 1. Fallbacks L1–L3, a JSONL event log, and no LLM | A two-hour unattended run with zero silences, zero wrong-track loads and a flat underrun counter. Zero whole-beat or bar placement errors, with quantize handling phase within the beat |
| **M2: Analysis and cue intelligence** | A feature store. Beat This! downbeats and a phrase grid; All-In-One (or MSAF) sections; key consensus; pyloudnorm. Vocal maps from RoFormer stems on shortlisted tracks. A DJustify-style checker with repairs | On a test set, electronic transitions land on 8-bar lines and Bollywood/Punjabi transitions on section or vocal-phrase ends at least 90% of the time. Vocal overlaps over 2 s are rare. Blind ratings beat Mixxx Auto DJ on the same pairs |
| **M3: Set planner and live context** | Technique-aware `compat()`. Party and wedding block skeletons with annealing inside blocks, replanned during the set. Tags for language, era, staple, romantic, remix vs original and grid reliability. Events for energy nudge, skip and special moments. An LLM turns briefs into skeletons and requests into filters, grounded by track ID | A three-hour mixed-genre set planned and played. Requests served by their deadline, only if M0 proved that loading works. The set keeps running through an LLM outage |
| **M4: Advanced** | `.stem.mp4` vocal-swap and acapella-bridge templates on 2.6. Grid write-back after a round-trip test. Fine-tune Beat This! on a few hundred corrected Bollywood grids. Learn weights from your ratings, then run a bandit over safe top-k candidates. An optional, sparse TTS MC. Switch to OSC if PR #14388 merges | Measurable blind-test gains and fewer fallbacks than at M3 |

Two features stay experimental. The first is camera-based crowd sensing. The research found no validated estimator, and one hackathon reported "misleading energy outputs", via a search summary ([Devpost](https://devpost.com/software/vibe-check-m9ujqd)). An explicit energy up/down button for you or the host should therefore stay the main feedback signal. The second is generative bridges such as MusicGen or Stable Audio inpainting. These are mostly student projects, and the published one showed only small objective gains ([DJ AI, Audio Mostly 2025](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf)). If you add an MC voice, keep it optional and sparse. Spotify added a reduced-commentary setting to its AI DJ, which suggests constant chatter is unwelcome ([Spotify, 2026-11-10](https://newsroom.spotify.com/2026-11-10/dj-new-voices-controls/)).

### How quality is judged

The research found no standard objective benchmark for DJ transitions. Published systems are judged in blind listening tests against crossfade baselines, earlier systems and a human DJ. They use fixed track pairs, so the quality of a transition is judged apart from the choice of tracks, and they rate the coherence of a whole set separately. Listener DJ experience is recorded because it shifts ratings ([DJustify](https://arxiv.org/pdf/2610.33434); [DJtransGAN](https://arxiv.org/pdf/2110.06525)).

Your baseline is Mixxx Auto DJ in its default "Full Intro + Outro" mode. It is a time-based crossfader that "ignores track volume, frequency content, and rhythm" ([Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx#auto-dj)). The proposed protocol takes about 30 fixed track pairs spread across your genres and renders each pair through both systems with Mixxx's `[Recording]` control. The clips are loudness-matched, shuffled and rated blind on a 1–10 scale by listeners who include at least a few people who know Bollywood and Punjabi music. A paired Wilcoxon signed-rank test, the test DJtransGAN used, then decides whether the AI DJ beats Auto DJ.

Alongside the listening test, track the automatic metrics below. They are this plan's synthesis, not established benchmarks.

| Category | Metric | Proposed target |
|---|---|---|
| Reliability | Silent gaps; wrong-track loads | 0; 0 |
| Reliability | Underruns (`audio_latency_overload_count`) | Not increasing |
| Reliability | Fallback use (L1–L3) | Falling across milestones |
| Timing | Downbeat offset between decks during overlaps, computed from each deck's logged `playposition` and that track's own beat annotations | Within about 20 ms, with no whole-beat errors |
| Timing | Transitions on 8-bar lines (electronic), or on section or vocal-phrase ends (Bollywood/Punjabi) | At least 90% |
| Musical | Vocal overlap of more than 2 s; mid-phrase vocal cuts | Rare and deliberate; 0 |
| Musical | Key clashes in overlaps longer than 2 bars | Low, and confined to short or cut moves |
| Musical | Tracks stretched beyond 5% / 8% | A minority / none |
| Loudness | Short-term LUFS dips or bumps across a transition | Within a few LU |
| Set | Energy change per track; artist and key repeats | At most ±1 level; within the rules |

Learning starts with a log of every transition. Each entry records the pair's features, the technique, the planned and actual beat, the fallback level used, your thumbs up or down, and whether you skipped. Once enough is logged, fit a logistic or Bradley–Terry preference model to the ratings. DJ-MC's human study found that modelling transitions, not songs, produced its significant gain over a greedy baseline ([DJ-MC](https://arxiv.org/html/1401.1880)). Any exploration should only choose among candidates the optimiser already rates as safe. Kim et al.'s mix-to-track alignment method could also estimate transition lengths in recorded Bollywood wedding mixes ([djmix-analysis](https://mir-aidj.github.io/djmix-analysis)). That would fill the biggest gap in the evidence, since the published statistics on real DJ practice come from mostly House and Trance mixes.

## Conclusion

The usual idea of an AI DJ as a smarter crossfader puts the effort in the wrong place. For a vocal-heavy, multi-genre library, the hard parts are knowing where a phrase starts, where a vocal ends, and when not to blend at all. Mixxx already handles sample-accurate sync. The research found no public analysis data for Indian popular music. So the most valuable thing this project produces is your own: a few hundred hand-corrected Bollywood and Punjabi grids with vocal-activity maps, which later make fine-tuning possible. Two facts about stock Mixxx limit how adaptive the system can be. It has no load-by-path command, and its database cannot be written while it runs. If selection-based loading fails the M0 test, the cost of taking live requests is maintaining a small patched build with PR #16518.

The evidence also suggests a realistic goal. DJustify, the best published system on vocal pop, still trails a human DJ by about one point per transition, and most of its lead over the baselines comes from where it places cues. So the goal for this build is to clearly beat Mixxx's Auto DJ in blind tests and never go silent. Matching a human DJ is not the first target. Logging your own judgements is what narrows that gap over time.
