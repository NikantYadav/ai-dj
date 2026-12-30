# Skill Assessment and Coaching for an AI DJ Teacher (Mixxx + Hercules DJControl Inpulse 200 MK3)

Research date: 2026-12-28. Every finding has a URL. Formulas and thresholds that I worked out myself, without a source, are listed under **Inferences** and marked as starting values that need tuning.

---

## 1. Measuring skill from Mixxx state (phase error, tempo error, drift, phrasing, EQ handoff, levels, key)

### Takeaway
Mixxx exposes almost every signal a tutor needs as readable per-deck controls: `beat_distance`, `bpm`, `rate`, `playposition`, `pregain`, `volume`, `vu_meter`, `peak_indicator`, `sync_enabled`/`sync_mode`, `key`/`visual_key`, the crossfader, intro/outro/hotcue positions and EQ parameters. Phase error, drift, phrase alignment, bass clash and clipping can all be computed from deterministic state at about 20 Hz. Two things decide whether those numbers mean anything. If a beatgrid is wrong, every phase score from it is wrong. If sync is on, beatmatching was not observed at all.

### Cited Findings
**Mixxx controls the teacher can read** (Mixxx 2.5 manual, Controls appendix):
- A control is addressed by a group and a key, and `[ChannelN]` means Deck N — [Mixxx Controls 2.3](https://manual.mixxx.org/2.3/id/chapters/appendix/mixxx_controls)
- `beat_distance`: where the play marker sits between the previous and next beat markers, from 0.0 to 1.0 — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `beat_closest`: sample position of the nearest beat, which drives the beat LEDs — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `beat_active`: shows whether the playhead is within 50 ms of a beat — [Mixxx Controls 2.3](https://manual.mixxx.org/2.3/id/chapters/appendix/mixxx_controls)
- `bpm`: the file's perceived BPM adjusted for rate. `local_bpm`: average BPM around the play position. `file_bpm`: the detected BPM, read-only — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `rate`: speed control from -1.0 to 1.0. `rateRange`: the slider range (0.08 = 8%). `rate_dir`: the slider orientation — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `pregain`: from 0.0 through 1.0 to 4.0. `volume`: the channel fader. `vu_meter`, `vu_meter_left` and `vu_meter_right`: instantaneous deck level. `peak_indicator`: binary clip flag — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `[Main],vu_meter` and `[Main],peak_indicator` (plus left/right versions) replace the old `[Master]VuMeter`/`PeakIndicator` names, which were deprecated in 2.4.0. `[Master],crossfader` runs from -1.0 to 1.0, with -1.0 fully left — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `playposition` runs from -0.14 to 1.14. `track_samples` and `track_samplerate` are read-only. `duration` is the length in seconds — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `sync_enabled` is binary. `sync_leader` is binary. `sync_mode` is 0 = off, 1 = follower, 2 = leader. `quantize` is binary. `pfl` is binary headphone cueing. `beatsync`, `beatsync_phase` and `beatsync_tempo` are one-shot sync actions, and phase alignment depends on quantize — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `key` is an integer from 1 to 24. The manual maps each value to OpenKey, Lancelot and traditional names (for example, 1 = 1d / 8b / C). `visual_key` is the key after pitch shifting. `keylock` makes rate changes affect tempo only — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `hotcue_X_position` is in samples (-1 when unset). `intro_start_position`/`intro_end_position` were added in 2.3.0. `outro_end_position` is in samples (-1 when unset) — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- EQ rack parameters, `[EqualizerRack1_[ChannelN]_Effect1]`, from the legacy-control mappings:
  - `parameter1` = low EQ gain (replaces `filterLow`), `parameter2` = mid, `parameter3` = high. Each runs from 0.0 through 1.0 to 4.0.
  - `button_parameter1/2/3` = low/mid/high kill, which "holds the gain … to -inf while active"
  - `[QuickEffectRack1_[ChannelN]] super1` (the filter knob on most mappings) runs from 0.0 to 1.0
  - Source: [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `beats_translate_curpos` and `beats_translate_match_alignment` shift the beatgrid (useful when the teacher fixes a bad grid) — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- Scripted VU polling should use a throttled timer such as `[App],gui_tick_50ms_period_s` to reduce load — [Mixxx Controls 2.7](https://manual.mixxx.org/2.7/en/chapters/appendix/mixxx_controls)
- Running Mixxx with `--developer` lets you view and set controls under Developer Tools — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)

**How real DJs behave (reference values for "what good looks like"):**
- In 1,557 real mixes (13,728 tracks, 20,765 transitions, mostly house and trance), 86.1% of tracks were tempo-adjusted by less than 5%, 94.5% by less than 10% and 98.6% by less than 20% — [Kim et al., ISMIR 2020 (ar5iv)](https://ar5iv.labs.arxiv.org/html/2008.10267); [arXiv 2008.10267](https://arxiv.org/abs/2008.10267v1)
- Only 2.5% of matched tracks were key-transposed, and 94.3% of those moved by one semitone — [Kim et al. 2020](https://ar5iv.labs.arxiv.org/html/2008.10267)
- Transition-length histograms peak at every 32 beats, which the paper treats as a phrase. Cue-out points also peak about every 32 beats — [Kim et al. 2020](https://ar5iv.labs.arxiv.org/html/2008.10267)
- When different DJs played the same track, 23.6% of cue-point pairs matched exactly, 40.4% were within 4 beats, 73.6% within 8 measures and 86.2% within 16 measures. DJs agree on regions, not on exact beats — [Kim et al. 2020](https://ar5iv.labs.arxiv.org/html/2008.10267)

**Reference for hardware phase meters:**
- Pioneer's CDJ phase meter shows how far the current player's bars and beats have drifted from the master player — [CDJ-2000NXS manual](https://office.manualsonline.com/manuals/mfg/pioneer/cdj2000nxs.html?p=20)
- Traktor's phase meter shows ahead/behind, centred when in phase. DJ TechTools warns that both tracks need correct beatgrids or the meter misleads — [DJ TechTools 2014](https://djtechtools.com/2014/01/31/how-traktor-can-help-you-learn-to-beatmatch/)
- CDJ sync works from rekordbox-analysed grid data — [CDJ-900NXS manual](https://docs.pioneerdj.com/Manuals/CDJ_900NXS_DRI1168_manual/?Page=4)
- If you use sync, check BPM and beatgrid first — [Pirate beatmatching guide](https://pirate.com/en/blog/how-to-beatmatch/)

**Perceptual thresholds (for choosing error bands):**
- One review puts synchrony-detection thresholds about 5–10x below temporal-order and interval-discrimination thresholds, which are around 10 ms even in easy conditions — [core.ac.uk review](https://core.ac.uk/download/357302442.pdf)
- With synthetic stimuli, onset asynchrony was detected at about 1 ms. Offset asynchrony was coarser at about 5–10 ms — [AES Europe 2025 abstract](https://aeseurope2025.sched.com/event/222b4/detection-of-spectral-component-asynchrony-applying-psychoacoustic-research-to-transient-phenomena-in-music)
- Musicians had lower JNDs than non-musicians for onset asynchrony in a funk groove (64 participants). I could not see the exact values — [JND asynchrony groove study 2025](https://www.ebsco.com/articles/physics/95de1f13-1cbb-5d38-97a7-5e0eec67f036/just-noticeable-difference-thresholds-of-asynchrony-and-non-isochrony-in-a-multi-instrumental-groove-based-context)

### Inferences
These are my own derivations from the cited controls. Every threshold is an uncalibrated starting value.

**Sampling.** Poll or subscribe to the controls at about 20 Hz (the 50 ms GUI tick). Log each sample as `(t, deck, bpm, rate, beat_distance, playposition, volume, pregain, eq_low/mid/high, vu, peak, sync_mode, pfl)` together with `[Master],crossfader`. Write raw logs to disk so a session can be replayed offline.

**Phase error** (two playing decks, both audible: fader above a threshold and crossfader not fully cutting):
- `dphi = wrap(beat_distance_A − beat_distance_B)` into [−0.5, +0.5) beat
- `err_ms = dphi × 60000 / bpm_master`
- At 128 BPM, one beat is 468.75 ms, so 0.05 beat ≈ 23 ms
- Handle half or double tempo first. If `bpm_A / bpm_B` is near 2 or 0.5, compare on the common grid; otherwise the phase is ambiguous.
- `beat_distance` is grid-relative. The score is only as good as both beatgrids.

**Tempo error:**
- `tempo_err_pct = (bpm_A − bpm_B) / bpm_B × 100`
- Also track the `rate` slider so you can tell "moved the pitch fader" apart from "nudged the jog wheel"

**Drift:**
- Unwrap `dphi(t)` and fit a slope over a sliding window of 4–8 bars
- Slope in beats/min ≈ the BPM mismatch. A 0.1 BPM mismatch at 128 BPM drifts about 0.1 beat/min ≈ 47 ms/min.
- Classify the learner's corrections:
  - Step changes in `dphi` with no `rate` change are nudges or jog-wheel corrections
  - Slope changes are tempo fixes

**Suggested starting bands, to tune with users and listening tests:**

| Band | Phase error |
|---|---|
| Tight | < 10 ms |
| OK, fine-tune | 10–20 ms |
| Audible flam | 20–40 ms |
| Clearly off: correct now | 40–60 ms |
| Trainwreck | > 60 ms, or > ~1/8 beat (≈ 59 ms at 128 BPM) sustained over 1 bar |

**Tempo-match tolerance.** Drift in ms per second equals the tempo error in percent × 10:
- 0.1% drifts about 1 ms/s, which is 60 ms over 32 bars (about 60 s at 128 BPM). That reaches the trainwreck band with no correction.
- 0.03% drifts about 0.3 ms/s, so roughly 20 ms per 32 bars
- So "tempo matched, no nudging needed for a 32-bar blend" requires about 0.03%. At 128 BPM that is about 0.04 BPM.
- Within 0.1%, expect one or two nudges per 32 bars.

The Inpulse pitch-fader resolution may not allow 0.03%. Measure the smallest `rate` step the mapping produces before setting this goal.

**Phrase alignment:**
- Use the phrase index `floor(beats_since_anchor / 32)` and the offset `beats_since_anchor mod 32` (or mod 16 for some genres)
- `beats_since_anchor` = `(play_sample − anchor_sample) / samples_per_beat`, rounded to the grid
- Track-time samples per beat: `samples_per_beat = track_samplerate × 60 / file_bpm`
  - Use `file_bpm`, not the rate-adjusted `bpm`. Positions are in track time.
  - Mixxx sample positions (`playposition × track_samples`, hotcue and intro positions) may count interleaved stereo samples
  - Check: if `track_samples / track_samplerate ≈ 2 × duration`, positions are interleaved stereo and you must multiply `samples_per_beat` by 2. Otherwise every phrase index is off by 2x.
- Choosing the anchor:
  - Use the first downbeat, `intro_start_position`, or a learner/teacher hotcue
  - Otherwise use an offline downbeat and structure analysis (Beat This and CUE-DETR, Section 2)
- Score a transition by comparing:
  - the incoming deck's start, measured as the beat where it becomes audible, with its offset relative to the outgoing deck's phrase grid
  - whether the main handoff (bass swap) lands on a phrase boundary of the outgoing track
- Kim et al.'s 32-beat peaks justify 32 as the default phrase unit. Their data is mostly house and trance, so verify it for other genres.

**Transition length:**
- Run from the moment the incoming deck becomes audible to the moment the outgoing deck is inaudible (gain below a threshold or paused)
- Report it in beats and bars
- Compare it against the genre norm, using the Kim et al. histogram peaks at multiples of 32

**EQ handoff and bass clash:**
- Compute an effective low-band gain per deck: `g_low = pregain × fader_curve(volume) × xfader_curve(crossfader, side) × eq_low_gain`
- Multiply it by the actual low-band energy of the track at that position. You can precompute a per-beat low-band (<150 Hz) RMS envelope offline for each track.
- Flag "bass clash" when both decks have a high effective low-band contribution for more than about 1 bar
- Using knob positions alone would raise false alarms during breakdowns that have no bass
- Also flag "bass hole", when neither deck has bass for a long stretch outside a breakdown

**Gain staging and clipping:**
- Count `peak_indicator` events per deck and on `[Main]`, with duration
- Track the per-deck VU difference during a blend: a level jump at handoff means unmatched gain

**Loudness continuity:**
- Offline, compute integrated or short-term loudness (LUFS) per track, or from the recorded mix
- Flag jumps of more than about 2–3 LU between outgoing and incoming sections at handoff (a starting value)

**Key clash:**
- Map `visual_key`, the key after pitch shift, to Camelot/Lancelot
- "Compatible" means the same number, ±1 number, or the relative major/minor
- Flag pairs that are further apart when the overlap has melodic or harmonic content, whether keylock is on or off
- `visual_key` already reflects any pitch shift from tempo changes when keylock is off, so always compare `visual_key` and never the file key

**Abrupt fader moves:**
- Compute the velocity and jerk of `volume`, `crossfader` and the EQ knobs
- Flag large jumps in less than 1 beat that were not on a beat or phrase boundary, unless the lesson is a cut or scratch transition

**Validity rules the engine must apply:**
1. Before blaming the learner, validate the beatgrid: check `local_bpm` stability, and check audio-onset versus grid alignment (Section 2). If the grid is off, attribute the error to the grid and offer to fix it with `beats_translate_*`.
2. If `sync_enabled = 1` on the incoming deck, mark beatmatching as "not observed", not "mastered". Phrasing and EQ can still be scored.

### Gaps
- I did not find definitions for `rate_ratio` or `beat_next`/`beat_prev` in the parts of the manual I read. Check them in Mixxx `--developer` tools.
- The exact dB curve from EQ `parameter1` (0–4) to gain is not given. Measure it, or treat the value as a linear gain factor.
- I did not confirm whether Mixxx's beatgrid stores downbeat or bar positions, or any phrase information, so the anchor for phrase alignment may need external analysis.
- I found no published, calibrated thresholds for audible phase error in DJ beatmatching. The flam and trainwreck bands above are my own starting values.
- I did not fetch a source for the details of the LUFS (ITU-R BS.1770) algorithm.

---

## 2. Measuring skill from audio alone (recorded mix)

### Takeaway
DJ-mix analysis research gives an offline toolchain for checking a recorded mix:
- align the mix to its source tracks (Kim et al. 2020)
- estimate fader and EQ gain curves in each transition (Kim et al. NIME 2021)
- evaluate against synthetic ground truth (UnmixDB)
- compare the learner's cue choices to expert-like predictions (Zehren 2020; CUE-DETR 2024)

Modern beat trackers such as Beat This (ISMIR 2024) can find beat and downbeat positions for phrase checks and catch double-onset "flams". The general field of automatic performance assessment groups methods as rule-based, data-driven or hybrid. For DJing, a rule-based core with data-driven parts is the realistic choice.

### Cited Findings
- **Kim et al. 2020, mix-to-track alignment.** Beat-synchronous CENS chroma plus 12-D MFCC (Librosa), with subsequence DTW. The chroma is circularly shifted across 12 semitones to estimate transposition, and mismatches are filtered with a match rate above 0.4. Cue-out is the last beat where the preceding 32 beats align diagonally; cue-in is the first beat where the following 32 do. Code: mir-aidj/djmix-analysis — [ar5iv 2008.10267](https://ar5iv.labs.arxiv.org/html/2008.10267); [GitHub djmix-analysis](https://github.com/mir-aidj/djmix-analysis); [ISMIR 2020 PDF](https://program.ismir2020.net/static/final_papers/352.pdf)
- **Kim, Yang and Nam, NIME 2021.** They estimate mixing-gain trajectories between two tracks with sub-band analysis and constrained convex optimisation. The method beats a linear-crossfade baseline and single-band analysis on reconstruction, and a 14-person listening survey preferred it. The demo repo (mir-aidj/transition-analysis) labels the method "EQ-3" — [NIME 2021](https://nime.org/proc/nime21_87); [GitHub transition-analysis](https://www.github.com/mir-aidj/transition-analysis)
- **UnmixDB (Schwarz and Fourer, ISMIR 2018 late-breaking).** Open-licensed dance track excerpts plus automatically generated mixes, with ground-truth label files, for evaluating DJ-mix reverse engineering. About 4 GB on Zenodo; generation code under Ircam-RnD — [HAL UnmixDB](https://hal.archives-ouvertes.fr/hal-02010431); [Zenodo](https://dx.doi.org/10.5281/zenodo.1422385); [Methods and Datasets for DJ-Mix Reverse Engineering](https://hal.archives-ouvertes.fr/hal-02172427)
- **André, Fourer and Schwarz (2024).** DJ-mix transcription with multi-pass NMF, framed as a step toward estimating the parameters and effects applied to source tracks — [arXiv 2410.04198](https://arxiv.org/abs/2410.04198v1); [HAL](https://hal.univ-lyon2.fr/AUDIOCARNET/hal-04770415v1)
- **Zehren, Alunno and Bientinesi (2020).** Cue-point ("switch point") detection for EDM, with rules drawn from interviews with professional DJs. About 96% of generated points were judged usable; 134 annotated tracks — [arXiv 2007.08411](https://arxiv.org/abs/2007.08411)
- **Argüello, Lanzendörfer and Wattenhofer, ISMIR 2024, CUE-DETR.** Object-detection cue estimation (DETR) on the EDM-CUE dataset: 4,710 tracks, about 21k expert cue points. Closer to human placements than earlier methods, with no hand-built rules — [arXiv 2407.06823](https://arxiv.org/abs/2407.06823v1); [ISMIR 2024 poster](https://ismir2024program.ismir.net/poster_19.html)
- **Beat This (Foscarin, Schlüter and Widmer, ISMIR 2024).** A transformer predicts frame-wise beat and downbeat probabilities and reaches state-of-the-art F1 without DBN post-processing. It can still fail on underrepresented genres and is weaker on continuity metrics. `pip install beat-this`, with a CLI and Python API and an optional `--dbn` — [arXiv 2407.21658](https://arxiv.org/html/2407.21658v1); [PyPI beat-this](https://pypi.org/project/beat-this/); [README](https://raw.githubusercontent.com/CPJKU/beat_this/main/README.md)
- **Lerch et al., "Music Performance Analysis: A Survey" (ISMIR 2019).** Covers measuring performance parameters, relating them to performer intent and listener perception, and assessment, which it links to music education and automated feedback. It notes that only about a dozen of roughly 1,800 ISMIR papers addressed performance analysis. The extended version is in TISMIR vol. 3 (2020), DOI 10.5334/tismir.53 — [arXiv 1907.00178](https://arxiv.org/pdf/1907.00178); [ISMIR 2019 slides](https://musicinformatics.gatech.edu/wp-content_nondefault/uploads/2019/11/MusicPerformanceAnalysis-lerch-ISMIR2019.pdf); [TISMIR](https://refworks.reference-global.com/article/10.5334/tismir.53)
- **Assessment approaches.** The survey groups assessment systems as rule-based (expert knowledge), data-driven (ML) or hybrid. This breakdown came from a secondary summary and I did not verify it in the PDF — [alphaxiv summary](https://alphaxiv.org/abs/1907.00178)
- **Automatic DJ systems already encode DJ best practice.** Vande Veire and De Bie (2018) implement beatmatching, cue-point selection, style-based track selection, EQ and transition types for drum and bass. Their system could serve as the teacher's reference performer and rubric — [EURASIP 2018](https://link.springer.com/article/10.1186/s13636-018-0134-8); [blog](https://lenvdv.github.io/2018-03-20-autodj/)

### Inferences
- **Prefer the control data.** When the session happens inside Mixxx, control-state metrics (Section 1) are exact and cheap. Use audio mainly to:
  1. validate beatgrids: run onset detection or Beat This per track and compare with Mixxx grid positions
  2. score recordings made outside the tutor, or on other gear
  3. supply per-beat band-energy envelopes for the bass-clash check
- **Flam and trainwreck detection on a mix recording:**
  - Run a low-frequency onset detector (kick band, about 40–120 Hz) on the mix
  - Inside overlap regions found by alignment, look for paired onsets 15–80 ms apart that repeat every beat. Single, aligned kicks mean a tight match.
  - Beat-tracker confidence or activation that falls or smears during an overlap is a second signal
  - These are design proposals, not a published method
- **Better: per-deck reference.** Because the tutor knows which track and position each deck played (from the logs), it can render or locate the expected onsets of each source track. It can then measure the onset offset between decks directly, as a DTW-free version of Kim et al.'s alignment.
- **Cue-choice feedback.** Run CUE-DETR or Zehren-style cue estimation on each track. If the learner's mix-in point falls outside every predicted cue region (for example, more than 8 bars away), the tutor can suggest "a stronger entry point was at bar X". Kim et al.'s finding that DJs themselves often disagree by up to 8–16 bars argues for tolerant scoring, not exact-match scoring.
- **Use UnmixDB-style synthetic mixes as a regression test.** Generate mixes with known fades, EQ curves and offsets to check the tutor's own scoring.

### Gaps
- I found no published method that scores DJ-mix quality from audio, such as a "trainwreck detector" with evaluation numbers. Crossfader's Mix Feedback product claims to do it but does not disclose a method (Section 6).
- I did not verify the NIME 2021 paper's exact EQ modelling (whether "EQ-3" means three bands), or the 2024 NMF transcription results on UnmixDB.

---

## 3. Feedback design: intelligent tutoring systems and music-practice apps

### Takeaway
Step-level feedback is what makes ITS effective: step-based tutors (d ≈ 0.76) come close to human tutors (d ≈ 0.79). That points to feedback on each step of a transition, such as "tempo matched / phase locked / entered on the phrase / bass swapped", rather than only a final grade. Practical recipe (Shute 2008):
- Keep feedback specific, elaborated and task-focused, never normative
- Make it immediate for novices and for tasks that are difficult for the learner
- Make it delayed or summary for tasks that are easy for the learner, and for advanced learners
- Reduce its frequency, or give it only when error exceeds a band, as skill grows (evidence for complex skills is mixed)
- Track mastery per skill, for example with BKT and a 0.95 threshold

Music apps add continuous early/late timing feedback, streak and precision scores, slower-tempo practice and step gating. Independent evidence that these apps work is thin.

### Cited Findings
**ITS evidence:**
- VanLehn (2011) found human tutoring at d = 0.79 rather than the assumed 2.0, and ITS at 0.76, so nearly as effective — [ERIC EJ946764](https://eric.ed.gov/?id=EJ946764)
- The 0.76 figure is for step-based systems (28 effects). Sub-step-based systems came out at about 0.40, so finer-grained feedback did not do better than step-level. Answer-based systems were about 0.31. The comparison condition, "no tutoring", was mostly students reading text and solving problems without feedback — [VanLehn MIT slides](https://quality.mit.edu/files/2012/01/Quality-Symposium-Kurt-VanLehn.pdf); [IDA report](https://www.ida.org/-/media/feature/publications/e/ef/effectiveness-of-intelligent-tutoring-systems/d-4664.ashx)
- Kulik and Fletcher's meta-analysis found a median ITS effect of 0.66 SD across 50 evaluations, and a human-tutoring median of 0.79 SD (0.68 without one study) — [IDA / Kulik & Fletcher](https://www.ida.org/-/media/feature/publications/e/ef/effectiveness-of-intelligent-tutoring-systems/d-4664.ashx)

**Formative feedback (Shute 2008, Review of Educational Research 78(1)):**
- Feedback can significantly improve learning if delivered correctly — [Shute 2008 (FSU)](https://myweb.fsu.edu/vshute/pdf/shute%202008_b.pdf); [ETS report](https://www.ets.org/research/policy_research_reports/publications/report/2007/hslv.html)
**Shute 2008, read firsthand (pp. 165–181):**
- **Timing (Table 4):**
  - For difficult tasks relative to the learner, use immediate feedback, at least at first
  - For relatively simple tasks, delay feedback to avoid a sense of intrusion and annoyance
  - "There is wide support for use of immediate feedback to promote learning and performance on verbal, procedural, and even tasks requiring motor skills"
  - Delayed feedback may be better for transfer
- **Schmidt et al. (1989), ballistic timing task:**
  - Longer gaps between feedback episodes (every 1, 5, 10 or 15 trials) made acquisition worse but retention better
  - Field studies tend to favour immediate feedback and lab studies delayed feedback
  - Mathan and Koedinger (2002): the effect of timing depends on the task and the learner
- **Learner level (Table 5, and the Mason & Bruning framework, Fig. 5):**
  - Low achievers: immediate, directive or corrective feedback with scaffolding, correct response plus elaboration
  - High achievers: consider delayed, facilitative feedback (hints, cues, prompts). Verification may be enough.
- **Things to do (Table 2):**
  - Focus on the task, not the learner
  - Give elaborated feedback (what, how, why) in manageable units, specific and as simple as possible
  - Give feedback after the learner has attempted the task
- **Things to avoid (Table 3):**
  - Normative comparisons with others
  - Overall grades without comments: grades alone produced no gains, comments alone large gains
  - Discouraging or self-esteem-threatening feedback
  - Praise, used sparingly if at all
  - Oral delivery, to be avoided where possible
  - Interrupting an engaged learner
  - Progressive hints that always end with the answer
  - Text-only feedback: use other modes (acoustic, visual) too
  - Extensive error diagnosis
- **Kluger and DeNisi (1996), as summarised by Shute:**
  - In more than a third of 607 effect sizes, feedback reduced performance
  - "Velocity" (self-referenced, change-over-time) feedback and correct-response feedback raise effects
  - Effects are lower for physical and complex tasks
  - Computer-delivered feedback beats non-computer feedback
- Low achievers should get self-referenced rather than normative feedback
- Sources: [Shute 2008 (FSU PDF)](https://myweb.fsu.edu/vshute/pdf/shute%202008_b.pdf); [open copy](https://andymatuschak.org/files/papers/Shute%20-%202008%20-%20Focus%20on%20Formative%20Feedback.pdf)

**Motor-learning guidance hypothesis (Salmoni, Schmidt and Walter, 1984):**
- Too much augmented feedback can hurt retention, because learners come to depend on it and ignore their own sensory feedback. Reduced-frequency feedback and "bandwidth" feedback (only when error exceeds a threshold) are the usual remedies — [Frontiers / PMC review](https://pmc.ncbi.nlm.nih.gov/articles/PMC3153799)
- Evidence for complex skills is mixed. Some studies find little benefit from reducing frequency. One sonification study found more concurrent auditory feedback improved retention. Another found that the effect of 33% vs 100% feedback flipped with attentional focus (internal vs external) — [PMC4893479](https://pmc.ncbi.nlm.nih.gov/articles/PMC4893479); [Frontiers Neurosci 2016](https://www.frontiersin.org/articles/10.3389/fnins.2016.00251/full); [UFMG bandwidth KR](https://repositorio.ufmg.br/bitstream/1843/41055/2/Effects%20of%20bandwidth%20knowledge%20of%20results%20by%20components%20in%20learning%20a%20sequential%20motor%20task.pdf)

**Mastery modelling, Bayesian Knowledge Tracing (Corbett and Anderson, 1995, UMUAI 4(4)):**
- BKT has four parameters: prior P(L0), learn P(T), guess P(G) and slip P(S) — [Wikipedia BKT](https://en.wikipedia.org/wiki/Bayesian_knowledge_tracing); [arXiv 1803.05926](https://arxiv.org/pdf/1803.05926)
- Mastery is conventionally declared at P(known) ≥ 0.95 — [BKT tutor demo](https://www.cs.williams.edu/~iris/res/bkt-balloon/index.html); [Corbett et al.](https://escholarship.org/content/qt5bs755pr/qt5bs755pr.pdf?t=sh6hsd)
- Suggested bounds are P(G) < 0.3 and P(S) < 0.1 — [Penn MOOT slides](https://learninganalytics.upenn.edu/MOOT/slides/W004V002.pdf)
- pyBKT is an accessible Python library — [pyBKT](https://ar5iv.labs.arxiv.org/html/2105.00385)

**Music apps:**
- **Melodics** scores mostly on timing precision plus streaks:
  - A very accurate hit scores more than a slightly off one even when both show green
  - A miss resets the streak, and scores can exceed 100 as a per-lesson benchmark
  - Notes change colour live to show early, late, missed or perfect
  - Each step needs a certain accuracy to pass
  - It suggests slowing the tempo first, with AutoBPM to find a suitable tempo
  - Sources: [Melodics lesson scoring](https://support.melodics.com/en/articles/15092017-lesson-scoring); [Melodics progress guide](https://support.melodics.com/en/articles/13876438-your-guide-to-progress-in-melodics); [Melodics how it works](https://melodics.com/how-it-works)
- **Yousician:**
  - Each song part earns one silver to three gold stars, and gold needs every note correct with good timing
  - There is a leaderboard and an end-of-song review
  - Sources: [Yousician support](https://support.yousician.com/hc/en-us/articles/208014795-Song-scoring-and-leaderboards)
  - "Perfect / a bit late" timing labels come from one user write-up — [Medium](https://medium.com/music-tech-alliance/yousician-f8ff8bbdde66)
- **Rocksmith** dynamic difficulty and Riff Repeater, from reviews and community reports only:
  - Difficulty rises when a section is played without misses
  - "Leveler" gives five attempts before a riff's difficulty rises
  - "Accelerate" raises speed after successful runs
  - No official algorithm documentation was found
  - Sources: [GameSpot review](https://gamespot.com/reviews/rocksmith-2014-edition-review/1900-6415495/); [Steam discussion](https://steamcommunity.com/app/221680/discussions/0/143387886723449164); [CustomsForge](https://customsforge.com/topic/24170-dynamic-difficulty-revisited-for-me-anyway/)

**Effectiveness evidence for apps is thin:**
- A 2024 Lancaster PhD (autoethnography) reports frequent frustration from instructional and technical limits of piano apps, including Simply Piano — [Lancaster thesis](https://eprints.lancs.ac.uk/226859/3/2024gottlerphd.pdf)
- A 2025 Bournemouth EngD reports that most adult beginner keyboard learners abandon early — [Bournemouth thesis](https://eprints.bournemouth.ac.uk/41015/1/BRETT%2C%20Jack_Eng.D._2025.pdf)
- A 2026 quasi-experiment with 60 pupils found gains from game-based piano instruction (not a commercial app) and notes the literature lacks long-term retention data — [JMIR Serious Games 2026](https://games.jmir.org/2026/1/e80766); [PMC12865349](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12865349/)

### Inferences
- **Map DJ skills to BKT "skills"** and drive the curriculum with mastery gating, unlocking a lesson when P(mastery) ≥ 0.95 on its prerequisites:
  1. cueing and starting on the beat
  2. tempo matching by pitch fader
  3. phase correction by jog wheel
  4. holding a beatmatch for 32 bars without sync
  5. counting phrases and entering on phrase
  6. bass swap
  7. gain staging and no clipping
  8. harmonic choice
  9. transition types (cut, echo-out, filter)
- Each attempt becomes a binary or graded observation, for example "held phase < 20 ms for at least 90% of 16 bars".
- **Real-time layer (rule-based, no LLM):**
  - Use sparse, bandwidth-style cues, given only when error leaves the band, such as "Deck B running fast" or "drifting — nudge back"
  - Prefer visual/LED or short earcons over speech while the music is playing
  - Fade the cues as BKT mastery rises. For example, at P > 0.7 switch the Beatmatch-Guide-style LEDs off and give only summary feedback.
  - This puts the guidance hypothesis into practice. The evidence for complex skills is mixed, so treat it as a design choice and A/B test it.
- **Post-attempt layer:** give step-based elaborated feedback on a timeline (what happened at bar N, why, and one thing to change). Crossfader's "one thing to work on next" and Melodics' per-lesson personal-best scoring are good patterns.
- **Scoring display:**
  - Use continuous precision plus streaks: "bars held in phase" is the DJ version of Melodics' streak
  - Use personal-best per exercise and "velocity" feedback ("your average phase error dropped from 28 to 14 ms this week") rather than leaderboards. Shute and Kluger & DeNisi warn against normative comparison, especially for low achievers.
  - Always pair a grade with a comment
  - Keep praise sparse and specific
- **Applying Shute's cautions to voice:**
  - "Do not interrupt an engaged learner" supports holding spoken comments until a phrase boundary, a breakdown or the end of the attempt
  - "Avoid oral delivery" is a caution worth testing. For a hands-busy, eyes-busy DJ, short neutral voice cues may still be the best channel.
  - Pair speech with a visual or LED record the learner can re-check, which matches Shute's "don't limit to one mode"
- **Difficulty knobs:**
  - BPM gap between tracks (0 → 2 → 6 BPM)
  - Sync allowed → tempo-only sync → no sync
  - Grid lines and phase meter shown → hidden
  - Track pairs with clear vs busy percussion
  - Phrase length cues shown → hidden

### Gaps
- I found no controlled outcome study of Yousician or Melodics in my searches.
- Shute's review is general education and computer-based-instruction research, not DJ- or music-specific. The mapping to DJ skills above is my inference.
- Melodics' adaptive algorithm is not publicly documented beyond "adaptive learning and lesson suggestions".
- I found no studies on the effectiveness of feedback specifically for DJ skills.
- I found a "Simply Piano 7.5% above control" claim in a search snippet but could not identify or verify its source paper, so it is excluded.

---

## 4. LLM coaching layer (Claude tool calling) on top of deterministic measurements

### Takeaway
The safest pattern is: deterministic analysers emit typed, time-stamped events and metrics → the LLM receives only those (through tools or JSON) → it explains, prioritises and plans, and must cite event IDs → an optional verifier pass checks claims against the event log. Live, in-the-moment cues stay rule-based. Research shows LLM feedback in tutoring can contain hallucinations even when the model is given correct solutions. It also shows that grounding (knowledge graphs or RAG) and pre-delivery screening by a second model are workable mitigations.

### Cited Findings
**Claude tool-use mechanics:**
- For client tools, Claude returns `stop_reason: "tool_use"` with `tool_use` blocks. Your code runs them and returns `tool_result` blocks — [Claude tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- `tool_choice` defaults to auto, `disable_parallel_tool_use` exists, and adding `strict: true` to tool definitions makes calls follow the schema — [Claude tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview); [Strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)
- A system-prompt line such as "Always call a tool first before responding" pushes the model toward tool use. The SDK "tool runner" automates the loop — [Claude tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- The token table lists tool-use system-prompt overhead of about 285–286 tokens for Opus 5.6/5.5, Sonnet 5.6/5.5 and Haiku 5.5. The "any, tool" (forced) column is blank for Opus/Sonnet 5.5–5.6 but filled for Haiku 5.5 (406) — [Claude tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- The Memory tool stores and retrieves information across conversations in files you control (useful for a learner profile) — [Claude tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)

**Risks of LLM feedback:**
- **Steinbach et al. (EDM / L@S 2025):** 252 learners received math ITS feedback that was 0%, 50% or 100% hallucinated. Significant pre/post gains were reported for the 0% and 100% conditions. The authors suggest learners in the 100% condition detected errors and spent more time on the feedback. This does not show that hallucinations are harmless — [EDM 2025](https://educationaldatamining.org/EDM2025/proceedings/2025.EDM.doctoral-consortium-papers.254/index.html)
- LLM feedback can contain substantial errors even when given correct solutions (GPT-4 statistics-exam pilot) — [arXiv 2511.04213](https://arxiv.org/pdf/2511.04213)

**Mitigations:**
- A KG-RAG tutor grounded in a structured concept graph reported positive outcomes (n = 50) — [arXiv 2311.17696](https://arxiv.org/pdf/2311.17696v5)
- "Dean of LLM Tutors": a separate evaluator screens feedback for hallucinations before delivery. A fine-tuned, few-shot GPT-4.1 judge matched human experts — [arXiv 2508.05952](https://arxiv.org/pdf/2508.05952)
- TEAS argues that tutor safety (citing Khanmigo) comes from verification layers, domain tools and pedagogical guardrails. The author has a commercial interest — [arXiv 2601.06066](https://arxiv.org/html/2601.06066v1)

### Inferences
**Architecture.** Split the teacher brain into three tiers:
1. **Real-time tier (< 50 ms, no LLM).** The rule engine turns metrics into LED, earcon or short pre-recorded or cached TTS cues ("faster", "slower", "nudge", "phrase in 4… 3… 2… 1"). Hard rate limit, for example at most one spoken cue per 8 bars.
2. **Near-real-time tier (seconds).** After each attempt or transition, the analyser emits a `TransitionReport` JSON:
   - `id`, `start_bar`, `end_bar`, `incoming_offset_in_phrase`
   - `phase_err_ms` p50/p95, `drift_events[]`, `tempo_err_pct`
   - `bass_clash_bars`, `clip_events[]`, `key_relation`, `sync_used`, `grid_confidence`
   The LLM turns it into 1–3 sentences of coaching, focused on the single most important issue.
3. **Reflective tier (minutes).** At the end of a session, the LLM reads the session summary and the BKT state, then plans the next lesson and adjusts difficulty parameters through tools.

**Tools to expose to Claude** (with `strict: true`):
- `get_transition_report(id)`
- `get_metric_timeseries(deck, metric, bar_range)`
- `get_skill_mastery()`
- `set_exercise(params)`
- `start_demo(transition_spec)`
- `cue_tts(text, channel="headphones")`
- `highlight_bar(deck, bar)`
- `query_lesson_library(topic)` (RAG over a curated DJ-technique knowledge base, so advice comes from vetted material)

**Rules for grounding:**
- The system prompt says the LLM may only state facts that appear in tool results, and must reference event IDs
- A cheap verifier pass checks every numeric claim and bar reference in the reply against the report
- "Why did that sound bad?" maps to ranking the detected events by severity at the time the learner refers to. Use the timestamp of the speech, or "the last transition".
- If no event explains it, the coach says so and offers likely causes from the knowledge base, labelled as hypotheses

**Model choice:**
- Use a fast or cheap model (for example Haiku-class) for per-transition comments
- Use a stronger model for session planning
- Don't design around forced `tool_choice` on Opus/Sonnet 5.5–5.6. Use auto plus prompting, or check the define-tools docs.

**Learner profile:** persist it across sessions (Memory tool or your own database): BKT parameters, recurring errors, preferred genres, personal bests.

### Gaps
- I found no measured LLM latency figures (time to first token) for current Claude models in my sources. Measure end-to-end latency yourself rather than budgeting from assumptions.
- I did not confirm whether forced `tool_choice` ("any"/"tool") is supported on Opus/Sonnet 5.5–5.6. The table cells are blank; check [define-tools#forcing-tool-use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools).
- I found no study of LLM coaching for music or DJ performance specifically.

---

## 5. Voice I/O: TTS, STT, latency, and not talking over the music

### Takeaway
A fully local voice loop is practical:
- **Speech to text:** faster-whisper (CTranslate2, Silero VAD built in) for push-to-talk questions
- **Text to speech:** Piper (lowest latency, now maintained at OHF-Voice/piper1-gpl under GPL-3.0) or Kokoro-82M (higher quality, needs streaming tuning)

Mixxx can route an aux or mic input to the headphone cue only (`pfl` on, `main_mix`/`talkover` off), so the coach can speak in the learner's headphones without reaching the main output. Manual and auto ducking exist but have confusing semantics.

### Cited Findings
**faster-whisper:**
- Up to 4x faster than openai/whisper at the same accuracy, with less memory — [faster-whisper README](https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/README.md)
- Old CPU benchmark (small model, int8, beam 5): 2m04s and 995 MB, vs 10m31s for openai/whisper fp32 (Xeon Gold 6226R, 8 threads) — [PyPI 0.5.1](https://pypi.org/project/faster-whisper/0.5.1)
- Silero VAD is integrated (`vad_filter`, `vad_parameters=dict(min_silence_duration_ms=500)`), and `word_timestamps=True` is available — [faster-whisper README](https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/README.md); [PyPI](https://pypi.org/project/faster-whisper)
- Blog figures, unverified: distil-medium RTF of about 0.25 on CPU, and tiny.en under 300 ms on Apple Silicon — [DEV voice-AI guide](https://dev.to/programmerraja/2025-voice-ai-guide-how-to-make-your-own-real-time-voice-agent-part-3-3ocb); [DEV Apple Silicon](https://dev.to/xadenai/building-a-local-voice-ai-stack-whisper-ollama-kokoro-tts-on-apple-silicon-eo0)

**Piper:**
- The original rhasspy/piper repo (MIT) was archived, reportedly on 2025-10-06. Development moved to OHF-Voice/piper1-gpl (GPL-3.0, Open Home Foundation). Voices remain at HF rhasspy/piper-voices — [OHF-Voice/piper1-gpl README](https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/main/README.md); [DeepWiki rhasspy/piper](https://deepwiki.com/rhasspy/piper); [HF piper-voices](https://huggingface.co/rhasspy/piper-voices); [PromptQuorum review](https://www.promptquorum.com/power-local-llm/piper-tts-review)

**Kokoro-82M:**
- An ONNX streaming export offers fixed chunk "buckets" that trade latency against continuity, with b16 the lowest latency and b64 the recommended default — [HF Kokoro-82M-streaming-onnx](https://huggingface.co/msgflux/Kokoro-82M-streaming-onnx)
- The FastKokoro server reports time to first speech chunk — [PyPI fastkokoro](https://pypi.org/project/fastkokoro/0.6.2/)

**TTS latency benchmark (vendor):**
- Piper about 1.7–1.8 s and Kokoro about 3.7 s time to first audio, streaming, on identical hardware
- Picovoice sells a competing TTS product, and I did not verify the hardware or test conditions — [Picovoice TTS benchmark](https://picovoice.ai/docs/benchmark/tts/)

**Mixxx routing for headphone-only speech:**
- `[AuxiliaryN] pfl` / `[MicrophoneN] pfl` toggle headphone cueing
- `[AuxiliaryN] main_mix` / `[MicrophoneN] talkover` (hold at 1) send the input to the main output
- `[AuxiliaryN] orientation` is the crossfader assignment
- `[Master] headMix` blends cue and main in the headphones, and `headSplit` puts PFL in one ear and main in the other
- Sources: [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)

**Mixxx ducking:**
- Manual ducking lowers everything except the mics by the Strength amount
- A developer says the Strength knob works in opposite directions in Auto and Manual modes
- A bug where manual ducking at minimum strength muted the master output has been fixed
- The manual advises setting mic gain on the audio interface, not in Mixxx
- Sources: [Mixxx manual: Using Microphones](https://manual.mixxx.org/2.5/en/chapters/microphones); [Launchpad bug 1414483](https://bugs.launchpad.net/bugs/1414483); [Launchpad bug 1394968](https://bugs.launchpad.net/mixxx/+bug/1394968)

### Inferences
**Licensing:** if the teacher app will be distributed, the move of maintained Piper to GPL-3.0 matters. Pin the archived MIT version, accept the GPL, or use Kokoro (check its licence separately).

**Routing:**
- Feed TTS audio into Mixxx as `[Auxiliary1]` through a virtual or loopback input (PipeWire on Linux)
- Set `pfl = 1` and `main_mix = 0`, so the coach is heard only in headphones (the Inpulse 200 MK3 headphone output) and never on the speakers
- Or play TTS on a separate OS audio device mixed into the headphone path
- Use Mixxx's own ducking only in "speaker coaching" mode, where the coach talks over the speakers when no one else is listening

**Timing speech to the music:**
- Speak on phrase boundaries or during breakdowns. The rule engine knows the phrase position.
- Keep live utterances to 1–4 words
- Use pre-synthesised, cached clips for the fixed live cue vocabulary, so the real-time tier never waits on TTS
- Use full TTS only for post-transition comments

**Speech input:**
- Push-to-talk on an unused controller button (mapped in the Mixxx script to a key or OSC/MIDI event), or a foot pedal, avoids false VAD triggers from the music
- Run faster-whisper (small.en or distil) on the push-to-talk audio
- Use a close-talk headset mic, and keep the mic out of the main mix

**Latency:**
- Rough budget for a spoken Q&A answer: STT about 0.3–1 s, plus LLM time to first token (unmeasured; see Gap), plus TTS time to first audio (Piper about 1–2 s per the vendor benchmark)
- So conversational answers will take a few seconds, which is fine between transitions but not for in-beat cues
- That is why live cues have to be rule-based or cached

### Gaps
- I found no independent end-to-end latency measurement for a faster-whisper + Claude + Piper/Kokoro loop.
- I did not confirm the hardware behind the Picovoice benchmark.
- I did not confirm whether Mixxx can take a virtual or loopback device as an aux input on Linux (likely through PipeWire/JACK, but unverified here).

---

## 6. Demonstration mode, guide overlays, and existing DJ-tutor products and research (2018–2026)

### Takeaway
"Watch me, now you" has reasonable but not decisive support:
- A meta-analysis finds observation beats practice alone, but the effect is much larger for movement form than for movement outcomes, and outcomes are what this tutor mostly scores
- A 2022 review calls the evidence in PE settings divided
- Several demonstrations before practice and early in practice work best
- Backspin (browser, reportedly launched Nov 2026) already ships a "Show me" button that performs the move, then judges the retry
- Hercules' Beatmatch Guide LEDs on the Inpulse 200 MK3 (tempo arrows by the pitch faders, beat-align guide under the jogs) could serve as a hardware guide overlay. It is unconfirmed whether Mixxx's mapping drives them or can drive them.

The Inpulse faders are not motorised. After the teacher drives a control in software, the physical control no longer matches, so soft-takeover handling is needed. Several 2025–26 consumer products now claim automated DJ feedback, but none publish their scoring method. I found no peer-reviewed DJ tutor that scores a learner's mixing.

### Cited Findings
**Learning by watching:**
- Ashford, Bennett and Davids (2006) meta-analysis: observational modelling has a significant advantage over practice-only, with much larger effects on movement-dynamics measures than on outcome measures — [Ashford et al. 2006](https://informahealthcare.com/doi/ref/10.3200/JMBR.38.3.185-205?scroll=top); [core.ac.uk](https://core.ac.uk/download/10876139.pdf)
- Weeks and Anderson (2000): several demonstrations before practice, plus more early in practice, gave the best acquisition and retention of form — [Regis ePublications](https://epublications.regis.edu/facultypubs/1235)
- Han et al. (2022) systematic review (PE): observational learning appears useful, but conclusions are divided, and the authors suggest studying how it interacts with verbal cues — [PMC9407861](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9407861/)

**Backspin:**
- A free browser DJ course with 21 interactive lessons, reportedly launched 2026-11-21: basic transitions, beatmatching by ear, EQ mixing, scratching
- "Show me" performs the move on screen with a pointer on the control, then judges the user's attempt and gives specific corrections, such as coming in early or slipping off the beat
- The developer attribution conflicts between sources
- Sources: [Notebookcheck](https://notebookcheck.net/Backspin-teaches-DJ-mixing-in-your-browser-with-21-free-lessons.1456398.0.html); [Gappsy](https://www.gappsy.com/tools/backspin/); [Product Hunt](https://producthunt.com/products/backspin)

**Hercules Beatmatch Guide:**
- The button turns the TEMPO and BEAT ALIGN guides on or off. Red arrow LEDs show whether to raise or lower tempo to match the other deck's BPM, and both arrows off means matched. The beat-align arrows show whether to speed up or slow down to match the other deck's beatgrid.
- According to VirtualDJ's hardware manuals, so possibly specific to that software's implementation, the guide works only on the non-master deck, and on the Inpulse 200 only while that deck is not playing
- On the Inpulse 200 MK3, the tempo guide lights sit beside each tempo fader and the beat-align guide sits beneath each jog wheel
- Sources: [VirtualDJ Inpulse 200 manual](https://virtualdj.com/manuals/hardware/hercules/inpulse200/controls.html); [VirtualDJ Inpulse 200 MK2](https://virtualdj.com/manuals/hardware/hercules/inpulse200mk2/controls.html); [VirtualDJ Inpulse 300](https://virtualdj.com/manuals/hardware/hercules/inpulse300/controls.html); [Musician's Friend Inpulse 200 MK3 listing](https://www.musiciansfriend.com/pro-audio/open-box-hercules-dj-djcontrol-inpulse-200-mk3-2-channel-dj-controller/m28110004000000)

**Mixxx soft takeover:**
- Enabled per control in a mapping script with `engine.softTakeover(group, key, true)`
- `engine.softTakeoverIgnoreNextValue()` is described as the call to make before reassigning a physical control to a different parameter
- Per the same bug thread, the out-of-sync state is adopted when the control changes through a non-MIDI write, so a software or teacher change should already trigger takeover protection
- Known issues from about 2015–2019 include failures after switching controls and the GUI drifting from the last hardware value
- Sources: [Launchpad bug 555547](https://bugs.launchpad.net/bugs/555547); [Launchpad bug 1805049](https://bugs.launchpad.net/mixxx/+bug/1805049); [Launchpad bug 1817487](https://bugs.launchpad.net/mixxx/+bug/1817487)

**Existing products, 2025–2026 (mostly vendor claims):**
- **Beatmatch PRO** (iOS): a match-two-tracks-by-ear game, scored 0–100% per attempt, with a daily challenge (the same pair for everyone) and leaderboards — [App Store](https://apps.apple.com/us/app/beatmatch-pro/id6754094372); [DJ Mag](https://djmag.com/news/free-app-helps-djs-practice-beatmatching-ear-daily-challenges)
- **Crossfader Coach / Mix Feedback:**
  - Coach is a Mac/Windows app whose lessons play over your DJ software
  - Mix Feedback "analyses every transition and gives you a score", with timestamped notes (for example, kicks drifting out of sync for 8 bars at 24:15) and one focus recommendation; the sample score is 7.4/10
  - The method is undisclosed, and the page does not say whether it is AI or human-reviewed
  - "Nudge" is described as trained on Crossfader lessons
  - Source: [Crossfader](https://wearecrossfader.co.uk/)
- **onset:** described in search results as a free browser app with 30 lessons, scoring on real hardware through MIDI, spaced repetition and XP. The site returned 404 when I fetched it, so this is snippet-only — [onsetdj.com](https://onsetdj.com/)
- **DJ Carlo (Studio.com):** "step-by-step video guidance … instant feedback". The feedback mechanism is unclear — [Studio.com](https://studio.com/apps/dj/dj)
- **BedJ:** described as a timestamped, sheet-music-inspired DJ learning tool — [Attack Magazine](https://attackmagazine.com/?p=119186)

**Research:**
- **BeatJockey (NIME 2011):** suggests song slices that fit the beat of the master song. A performance aid, not a grader — [NIME 2011](https://www.nime.org/proceedings/2011/nime2011_288.pdf)
- **hpDJ:** an automated DJ using crowd ("floorshow") feedback — [ResearchGate](https://www.researchgate.net/publication/39993807_hpDJ_An_Automated_DJ_with_Floorshow_Feedback)
- **MusicMix DJ:** a research toolkit that generates and self-checks transitions — [GitHub musicmix-dj](https://github.com/Jacopo888/musicmix-dj)
- **KAIST MAC lab AI DJ research page:** [mac.kaist.ac.kr](https://mac.kaist.ac.kr/ai_dj.html)

### Inferences
**Demo flow:**
1. The teacher narrates the plan ("we'll bring B in at the next phrase, bass swap on bar 17")
2. It drives Mixxx (`rate`, `play`, `volume`, `crossfader`, EQ parameters) from a scripted timeline. A reference auto-DJ such as the Vande Veire and De Bie-style logic produces that timeline in the learner's genre.
3. It narrates in headphones at phrase boundaries
4. It records the demo's control curve as a ghost trajectory
5. It resets the decks to the same cue points and asks the learner to repeat
6. It overlays the learner's curve against the ghost in a post-attempt plot: fader/EQ/crossfader vs bar, and phase error vs bar
7. It gives step feedback

Following Weeks and Anderson, demo two or three times early, then fade the demos.

**Handing control back:**
- Because the Inpulse faders and knobs aren't motorised, the Mixxx mapping must enable soft takeover on every continuous control the teacher may drive: volume, EQ, pregain, rate, filter. The crossfader may be an exception, since some users prefer it to jump.
- Test empirically that a value written by the teacher (through `engine.setValue` from a script, or through a MIDI or other bridge) leaves the hardware control in the "waiting to pick up" state
- If the teacher writes through a virtual MIDI device, those writes count as MIDI writes and may not trigger takeover
- At hand-off, speak a prompt such as "bring the low EQ on deck B to where the screen shows before moving it", or briefly light the related LEDs
- Otherwise the first hardware touch makes the value jump

**Hardware guide overlay:**
- Recreate the Beatmatch Guide behaviour in the Mixxx Inpulse 200 MK3 mapping: tempo arrows from `bpm` difference, beat-align from wrapped `beat_distance` difference
- Treat it as a scaffold that switches off as mastery rises (fading, Section 3)
- On screen, a custom skin widget or an external overlay window can show a phase meter, a phrase counter ("bar 13 of 16") and the ghost curve

**Learner evaluation modes:**
- Beatmatch-by-ear drills, Beatmatch PRO style: hide BPM, waveforms and grid, then score time-to-lock and residual error
- "Daily challenge" pairs for motivation
- Mix-recording review, Crossfader style, using the Section 2 offline pipeline plus LLM summaries

### Gaps
- I did not confirm whether the existing Mixxx mapping for the Inpulse 200 MK3 drives the Beatmatch Guide LEDs, or which MIDI messages control them. Check the Mixxx mapping and the Hercules MIDI spec.
- I found no peer-reviewed system (2018–2026) that automatically assesses a learner's DJ mixing and gives feedback. The commercial products don't disclose their methods or publish effectiveness data.
- The Backspin launch date (Nov 2026) and its developer come from press and directory sources only.
- I found no research on observational learning for DJ or controller skills specifically.
