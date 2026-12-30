# DJ Curriculum, Pedagogy and Existing DJ-Learning Tools (for an AI DJ Teacher on Mixxx + Hercules DJControl Inpulse 200 MK3)

Research date: 2026-12-28. Every claim has an inline URL.

**Verification method.** The key pages were downloaded with curl and converted to plain text. Every phrase in quotation marks below was checked by grep as a verbatim match in that text. Unquoted steps are close paraphrases of the source.

**Tags used in the drill catalogue:**
- **[published exercise]**: the source presents it explicitly as a practice drill or exercise.
- **[published technique]**: the source gives how-to steps for a technique but does not frame it as a drill.
- **[reference]**: background or rules only.
- **Success criteria** are given *only as the source states them*. Anything else is marked **[inferred, not in source]**. Most sources state no numeric pass/fail thresholds.

---

## 1. Core beginner-to-intermediate skills, their teaching order, and sourced drills (EDM/electronic track)

### Takeaway
The only explicit published *ordering* found comes from Digital DJ Pool, citing Native Instruments. First learn the fade, the cut and the bass swap. Then add the filter fade, echo out, loop blend and spinback, with effects coming later. Other courses (Point Blank, Crossfader) list topics without a sequence. The fuller order used below (setup and levels, then counting/phrasing, then simple transitions, then beatmatching and bass swap, then filter/echo/loops, then hot cues and prep, then harmonic mixing, then selection and programming, with recording throughout and scratching optional) is **an inference** from the sources, not a published syllabus. Digital DJ Tips, VirtualDJ, Digital DJ Pool, Crossfader and the Mixxx manual give concrete steps. VirtualDJ and Digital DJ Pool give explicit practice drills.

### Cited Findings: ordering and syllabus evidence
- "The first three DJ transitions to learn are the fade, the cut, and the bass swap… Once those feel automatic, add a filter fade, echo out, loop blend, and spinback. That order matters." The source also says "Native Instruments teaches the fade, cut, single-phrase beatmatch, bass swap, and filter fade as its five basic transitions," and "Effects come later because no echo can rescue two tracks that were started at the wrong point." — [Digital DJ Pool: DJ Transitions for Beginners](https://digitaldjpool.com/blog/dj-transitions-for-beginners/), citing [Native Instruments blog: DJ transitions](https://blog.native-instruments.com/dj-transitions/). The NI page itself was not fetched.
- Digital DJ Tips' five basics are the basic beatmix, bass swap, end-to-end, fade-out and stop/start. Master these before creative transitions. — [Digital DJ Tips: The Only Five DJ Transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)
- Point Blank's DJ Skills Level 1 (LA, about 3 months / 1 term) lists cueing, drop mixing, analog and digital DJing, beatmatching, EQ, back-to-back mixing and rekordbox. These are topics only, with no lesson sequence. — [Point Blank DJ Skills Level 1 (LA)](https://dev.pointblankmusicschool.com/courses/la/dj-courses/dj-skills-level-1); [Point Blank Online](https://pointblankmusicschool.com/courses/online-us/dj-courses/dj-skills-level-1); [Point Blank Complete DJ Level 1 (London)](https://pointblankmusicschool.com/courses/london/dj-courses/complete-dj)
- Crossfader's "Complete DJ Package" page lists courses and a "Transitions Library" "sorted by genre, BPM and level" (for example, smooth EQ blends in house at 130 BPM for beginners). It gives no lesson sequence. — [Crossfader Complete Curriculum](https://wearecrossfader.co.uk/complete-curriculum/)
- The DJ Life Simulator game groups 26 lessons into Beginner, Intermediate, Advanced and Expert. Topics: beats/bars/phrases; crossfader and volume transitions; EQ; gain/master; filters; Beat FX; harmonic mixing; loops; headphone cue; beatmatching by ear with Sync off; ending a set; track selection. Controls unlock progressively. — [Steam: DJ Life Simulator](https://store.steampowered.com/app/3994790)
- The open-source DJ Trainer orders 7 lessons as: hot-cue prep, counting phrases, bass swap, EQ blend, filter fade, loop the outro, echo out. — [GitHub kodog2008/dj-trainer](https://github.com/kodog2008/dj-trainer)

### Drill catalogue

**D1. Gain staging / no clipping in Mixxx [reference]**
- Source: [Mixxx manual, DJing with Mixxx](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx)
- Steps: keep meters mostly near the top of the green. The average should not sit in yellow, though transients may briefly enter it. If a meter is in the red, the signal is clipping and gain should be turned down. Too-low levels add noise when amplified later. Change listening volume as close to the speakers as possible.
- Success criteria in source: meters average in the green and never sit in the red.
- Digital DJ Tips mistake #5, "DJ with the levels in the red": gear applies a limiter, which "makes your music sound terrible". "Get in the habit of keeping things 'green' early on." It "fatigues your audiences' ears". — [Digital DJ Tips: 10 Mistakes Beginner DJs Make](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/)
- Level matching: "The new song has to be as loud as the old one!" Check in headphones and use the level/trim/gain control to balance. Dropping in when floor volume halves "is not acceptable". — [Digital DJ Tips: How To DJ With Radio Edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/)

**D2. Counting beats/bars/phrases and song mapping [published exercise]**
- Source: [Digital DJ Tips: Only Five Transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)
- Steps: "Songs have beats, beats are grouped into bars of four, and bars are grouped into phrases of eight." Count out loud while learning. "We get our students to scribble down song maps showing where everything comes and goes." "The rule is to line up phrases, not just beats and bars".
- Success criterion in source: "Count along with the video and you'll hear the changes land exactly where you expect them." This is qualitative.
- Related: count beats and bars in fours, group into sections of 4, 8 or 16 bars, label the sections, and mix only at section boundaries. — [DDJT Radio Edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/)
- Phrase lengths: "Phrases commonly run for 4, 8, or 16 bars". Put a hot cue at the first beat of a useful intro, count the outgoing track in groups of four bars, and start the new track when a fresh phrase begins. — [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)

**D3. Cue-play on the fifth count [published technique]**
- Source: [DDJT Radio Edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/)
- Steps: count "1, 2, 3, 4", pressing CUE on each count, then press PLAY on the fifth. Quantize corrects small errors.
- Success criteria: none stated in source.

**D4. Beatmatching by ear: Digital DJ Tips eight steps [published exercise]**
- Source: [Digital DJ Tips: Learn To Beatmatch](https://www.digitaldjtips.com/learn-to-beatmatch/)
- Steps (close paraphrase):
  1. Pick "two electronic songs that are a similar BPM and a 4/4 time signature" that you know.
  2. Cue track B on the first beat of a bar at a phrase start, where the beat runs at least 30 s without a breakdown.
  3. Send A to the speakers and B to the headphones, one ear on.
  4. Choose one easy sound in B that plays once or twice a bar.
  5. Start A, then start B so the first beats of the bars align.
  6. Listen for B's sound getting ahead or falling behind.
  7. When it gets confusing, stop B, return to the cue and retry. If B got ahead, slow it; if behind, speed it up. "If you're not sure, try adjusting the pitch either way by 10% – now can you tell a difference? Next time go to an extreme the other way, and make ever-decreasing circles until you start to home in on the beat match."
  8. Once you hear drift quickly, "Using your controller's pitch bend or jog wheel, give track B a tiny nudge forward or back until the sound is back in line, and then alter the pitch to get closer to the correct setting. Always remember that when adjusting you always need to make these two steps, and in that order."
- Expert tips: use waveforms when lost, record attempts and listen back, keep headphone volume low.
- Context: "our brains aren't really wired for it; without a hefty amount of practice, your grey matter simply won't be able to discern two tracks simultaneously as separate entities."
- Success criteria: none stated in source, and no practice duration.

**D5. Beatmatching by ear: VirtualDJ "Four Drills That Build Real Beatmatching Control" [published exercise]**
- Source: [VirtualDJ: How to Beatmatch by Ear](https://virtualdj.com/articles/how-to-beatmatch-by-ear)
- Session format: "Practice in focused 15-minute sessions. A short session with a clear target beats an hour of casually starting and stopping tracks."
- Drills, verbatim:
  - "The covered-screen drill: Hide BPM values and waveforms, then match two steady tracks for 30 seconds using only headphones. Check the display afterward, not during the attempt."
  - "The one-minute hold: Get two tracks aligned and keep them together for a full minute. If you need frequent nudges, focus on finer pitch-fader adjustments."
  - "The phrase-launch drill: Start the incoming track on the first beat of a 16- or 32-beat phrase. Practice until your launch timing feels automatic."
  - "The recovery drill: Intentionally knock the incoming track out of time, then correct it without stopping."
- Additional home exercise in the same article (not one of the four named drills): "deliberately set Deck B a little too fast. Listen until you can confidently say which track is pulling ahead before looking at the display. Do the same with Deck B slightly too slow."
- Fix for "can't tell fast or slow": "Make the tempo difference bigger on purpose, identify the direction, then reduce the difference."
- Rules: "Think of the pitch fader as the long-term correction and the jog wheel as the short-term correction." Split-cue at first, then blended cue.
- Success criteria in source: the time targets in the drills (30 s by ear, then hold for "a full minute") and launch timing "feels automatic". The recovery goal is "recovering before the crowd notices."

**D6. Simple fade [published exercise]**
- Source: [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)
- Setup before any transition: choose two tracks within a few BPM, find a clean 16- or 32-bar intro on the incoming track, mark an outro on the outgoing track, match tempo and check beat grids, and preview in headphones.
- Steps: play A with its fader fully up. Cue B and match tempo. Start B on the first beat of a new phrase. Raise B over 8 or 16 bars, then lower A over the next 8 or 16. Use instrumentals or sparse intros at first.
- Practice drill: "Record ten fades using the same two tracks. Make five over 8 bars and five over 16. Listen back without looking at the waveforms."
- Success criteria in source: qualitative ("Which length sounds like the songs intended it?").

**D7. Basic beatmix (8-bar) [published technique]**
- Source: [DDJT Only Five Transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)
- Steps: "Set a cue point on the first beat of the new track (which is also the first beat of its first phrase). Press play at the start of a phrase in the old track, and slowly bring the new one in. Leave everything else on the mixer at 12 o'clock and the crossfader in the middle".
- Success criteria: none stated in source.

**D8. Bass swap [published technique (DDJT); published exercise (Digital DJ Pool)]**
- DDJT version: "The same mix, but with the new track's bass EQ turned down as it comes in. Four bars into the eight-bar transition, swap them over: bass down on the old track, bass up on the new one." — [DDJT Only Five Transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)
- DDJT alternative timing: "after a couple of musical phrases, swap the bass over: down on the old track and up on the new one, on the start of a phrase." Stems variant: switch the new track's bass stem off, then swap after two lots of eight bars. — [DDJT: Why Your DJ Mixes Sound Muddy](https://www.digitaldjtips.com/why-your-dj-mixes-sound-muddy/)
- Digital DJ Pool version: match B's tempo and phrase to A. Turn B's low EQ down before opening its fader. Bring B in over 8 or 16 bars. At the next phrase, swap the low EQs. Fade A out. "Don't boost both bass controls past their center position."
  - Practice drill: "Use two drum-forward tracks at the same BPM. Record five swaps at different phrase changes."
  - Success criterion in source: "Your channel meters should remain stable through the swap." — [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)
- Note: the swap timing differs between sources (4 bars into an 8-bar mix, versus after one or two phrases). All put the swap on a bar or phrase boundary.
- Implied: no doubled low end **[inferred, not in source]**.

**D9. Cut on the one [published exercise]**
- Source: [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)
- Steps: put B at the first beat of a recognizable section. Match gain in headphones. Count A's final phrase. On the next "one", close A and open B together. Hands off the effects.
- Use for "hip-hop, pop, open-format sets, large BPM changes".
- Practice drill: "Load two songs with very different tempos. Cut between them at random points, then at phrase boundaries."
- Success criterion in source: qualitative ("The second version will usually feel intentional even without beatmatching"). "A clean cut preserves the rhythm".

**D10. Filter fade [published exercise]**
- Source: [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/), which says NI includes it in its five-transition beginner set, learned after fading and bass control.
- Steps: bring B in quietly on phrase with its bass reduced. Over 8 bars, turn A's filter slowly toward high-pass. Swap basslines as A thins. Lower A's fader before the filter sounds harsh. Return the filter to centre before loading the next track.
- Practice drill: "Repeat the same transition with a high-pass and a low-pass exit."
- Success criteria: none numeric. The source notes high-pass "usually preserves energy" and low-pass "often feels like the room is moving away."

**D11. Echo out [published exercise (Digital DJ Pool); technique (DDJT)]**
- Digital DJ Pool steps: prepare B at the start of a strong phrase. On the final word or drum hit in A, activate a 1/2- or 1-beat echo. Close A's fader while the tail continues. Start B on the next downbeat. Switch the echo off before it crowds B.
  - Practice drill: "Try the echo on a vocal, a snare, and a melodic stab."
  - Success criteria: none stated. — [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)
- DDJT technique: trigger a large effect at the transition point, stop the outgoing track, and start the incoming one before the tail fades. — [DDJT: Where To Transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)
- DDJT caveat: "kill the track, echo it, then drop something new over the top. It works, but it's also a dead end. The moment you trigger that echo, you've lost control of it…" (published 6 Nov 2026; the alternative technique is in the video, not the text). — [DDJT: Stop Using Echo Out](https://www.digitaldjtips.com/stop-using-echo-out/)

**D12. Loop blend (extend a short intro/outro) [published exercise]**
- Source: [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/), citing NI on loop lengths of 1, 2, 4, 8, 16 or 32 beats.
- Steps: find a clean 4- or 8-beat section without vocals. Set and test the loop before the live transition. Start the incoming track on phrase. Blend or bass-swap while the loop repeats. Exit the loop on a phrase boundary, or fade that deck out.
- Practice drill: "Turn a four-bar intro into a 16-bar mixing section."
- Success criterion in source: "If the loop becomes obvious after the second repeat, choose a less melodic passage."

**D13. Spinback / brake [published exercise]**
- Source: [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)
- Steps: prepare B at a recognizable first beat. Count to the end of A's phrase. Trigger the spinback or brake on the final beat. Close A before the effect becomes noise. Drop B on the next "one".
- Practice drill: "Record three versions with different effect lengths."
- Success criterion in source: "The shortest version that communicates the move is usually the strongest."

**D14. End-to-end, fade-out, stop/start [published technique]**
- Source: [DDJT Only Five Transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)
- End-to-end: let the old track finish and start the new one on the first beat of the next phrase. DDJT notes "hip-hop, pop, rock and funk… often have no long sections to beat mix over, or tracks that are too far apart in tempo and feel."
- Fade-out: fade the old track to silence just as the new one starts on the 1 of a phrase.
- Stop/start: stop the old track dead. The new one should open with something recognisable or dramatic.
- Fade variant: drop the outgoing track by about "two-thirds" over a few seconds, start the incoming track, then finish the fade. — [DDJT Where To Transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)
- Success criteria: none stated in source.

**D15. Track prep: beatgrids, hot cues, mixloops, key; Mixxx sync facts [reference]**
- Prep steps: check beatgrids, add colour-coded hot cues, save mixloops, analyse key, build "minisets". — [DDJT Radio Edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/)
- Mixxx: SYNC needs accurate BPM and beatgrids. "Sync Lock will only make sure the rate sliders are set correctly", so use QUANTIZE to align beats. Sync Lock handles half/double tempo. The drift symptom is the "double bass kick" sound. Intro/outro markers are placed at -60 dBFS. — [Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx)
- Success criteria: n/a.

**D16. Harmonic mixing (Camelot) [reference]**
- "If your current track is 8A, try mixing into 8A, 7A, 9A, or 8B. Those are the safest starting points for harmonic mixing." These moves "do not guarantee every pair will blend". Energy boost is two numbers up on the same letter (from search summary of the same page). — [Mixed In Key: How to use the Camelot Wheel](https://mixedinkey.com/workflows/how-to-use-the-camelot-wheel/)
- Mixxx: key detection plus key lock. — [Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx)
- Avoid vocal over vocal (mistake #3). — [DDJT 10 Mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/)
- Success criteria: none stated in source.

**D17. Scratching basics on a controller jog [published technique with practice advice]**
- Source: [Crossfader: DJ Controller Scratching step-by-step](https://wearecrossfader.co.uk/blog/scratching-for-beginners/)
- Setup: calibrate jog and crossfader sensitivity (entry-level controllers have fixed jog tension). Set the crossfader to the tightest cut-in.
- Baby scratch: hand on the jog with the crossfader open, move forward and back to a beat or metronome, then vary to half and double speed.
- Transformer: baby scratch plus quick crossfader open and close.
- Crab: finger taps against thumb resistance.
- Practice advice: slow before fast, use a metronome, record and listen back.
- Success criteria: none formal in source.
- Conflict: DJ Class teaches the baby scratch one-handed with no crossfader and uses separate sessions for baby, forward and chirp. — [DJ Class](https://djclass.net/learn/scratching-for-beginners); [Hercules: learn to scratch](https://hercules.com/en/so-you-want-to-learn-how-to-scratch) (search snippets only)

**D18. Record, run-through, review [published practice method]**
- DDJT names three practice areas: technical transitions until consistent; full-set run-throughs, "mistakes and all"; and "Record every set and listen back – This is the single best way to hear your own sets as everyone else hears them". — [DDJT Where To Transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)
- Mixxx records the main output to WAV (`Mixxx/Recordings`), and the manual recommends listening back. — [Mixxx manual](https://manual.mixxx.org/2.5/en/chapters/djing_with_mixxx)

**D19. Track selection, energy, crowd [reference]**
- DDJT mistakes: peak tracks at warm-up, overusing FX, rigid playlists, mixing the easy track instead of the right one, back-to-back pre-mixed edits. — [DDJT 10 Mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/)
- "You ALWAYS choose the song first, then decide how to mix". Consider genre, floor fit and energy. — [DDJT Radio Edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/)
- Warm-up versus peak play length, and let the key moment play before leaving. — [DDJT Where To Transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)

### Inferences
- The richest source of *genuine drills with repetition counts* is Digital DJ Pool (D6, D8–D13). VirtualDJ (D5) and DDJT (D2, D4) follow. These can be used directly as the teacher's EDM exercise bank.
- Any numeric criteria the AI teacher applies (ms offset, bars held, peak dBFS) are **the system's own design**, not school standards, and should be labelled that way to the user.

### Gaps
- No Point Blank, Pyramind or Scratch Academy lesson-by-lesson syllabus was retrievable. The Crossfader curriculum page has no sequence.
- No published numeric beatmatch tolerance (for example ±X ms) was found as a teaching criterion.
- Hercules DJ Academy lesson content could not be read (hercules.com returned 403).
- The Native Instruments pages cited by Digital DJ Pool were not fetched directly.

---

## 2. Measuring mastery objectively

### Takeaway
Perception research suggests listeners detect timing differences on the order of 10–30 ms. The paper-to-number mapping below is unverified, and these are *not* DJ tolerances. One commercial product (Coach DJ Pro) scores recorded transitions on beat alignment, tempo, phrasing, harmony and EQ bands.

### Cited Findings
- Auditory temporal-order/asynchrony thresholds of roughly 15–20 ms for trained listeners, around 20–30 ms for pure versus piano-like tones, and about 10 ms in the easiest conditions. **These figures came from a search-engine summary. Which paper reports which figure was not verified.** Candidate papers: [PMC4315665](https://pmc.ncbi.nlm.nih.gov/articles/PMC4315665); [PMC2674495](https://pmc.ncbi.nlm.nih.gov/articles/PMC2674495); [PMC3574076](https://pmc.ncbi.nlm.nih.gov/articles/PMC3574076).
- Coach DJ Pro (macOS/Windows) takes a playlist and a recording, fingerprints the tracks, and scores each transition out of 100 on 7 axes: Beat Alignment, Tempo Consistency, Structure & Phrasing, Harmony (Camelot), Bass (crossover), Mids (clarity), Highs (balance). It shows kick alignment "down to the millisecond", energy curves and section detection, and per-skill progress. Pricing: free (3 analyses/30 days), €27, €89 or €7.99/month. Libraries supported: Rekordbox and Serato. No Mixxx support listed, and no published accuracy data. — [Coach DJ Pro](https://coachdj.net/en/)
- DJ Trainer rates moves PERFECT, GOOD, LATE or MISS by beats off. 90% of points earns 3 stars, 60% earns 2, and 2 stars unlock the next lesson. — [GitHub dj-trainer](https://github.com/kodog2008/dj-trainer)
- Digital DJ Pool's measurable criterion for the bass swap: "Your channel meters should remain stable through the swap." — [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)

### Inferences
- Mixxx engine state (beat positions, rates, EQ, peaks, recording) would allow scoring of phase offset, bars held without nudging, phrase-aligned starts, clip events and full-bass overlap. This is an engineering proposal, not sourced pedagogy.

### Gaps
- No validation study of automatic DJ-transition scoring against expert judgement was found.

---

## 3. Pedagogy and time-to-learn

### Takeaway
The sources recommend short, focused, repeated sessions with one target each, recording and review, full-set run-throughs, and gradually removing visual aids. Time-to-learn figures for beatmatching are anecdotal and range from hours to weeks.

### Cited Findings
- "Practice in focused 15-minute sessions." VirtualDJ also says practice can move "from a fully assisted workflow to a stripped-back setup that makes your ears lead the mix." — [VirtualDJ](https://virtualdj.com/articles/how-to-beatmatch-by-ear)
- "our brains aren't really wired for it" (beatmatching). — [DDJT Learn To Beatmatch](https://www.digitaldjtips.com/learn-to-beatmatch/)
- "Speed arrives after repetition." DDJP also says: "You need two or three [transitions] that you can perform without staring at the waveform." — [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/)
- Crossfader claims beatmatching basics take hours to a few days. — [Crossfader beginners guide](https://wearecrossfader.co.uk/blog/every-beginner-dj-needs-to-learn/) (search snippet). A forum user claims "a week or two" on CDJs. — [DJ TechTools forum](https://forum.djtechtools.com/t/beatmatching-by-ear/39873?page=2) (anecdotal)
- DDJT argues ear beatmatching is important but only a small part of DJing. — [DDJT: Is beatmatching by ear still important?](https://www.digitaldjtips.com/is-dj-beatmatching-by-ear-important/)
- "You simply cannot learn the right place to transition in your tracks at home." DDJT advises DJing in public. — [DDJT Where To Transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)
- Point Blank runs beginner DJ skills as an approximately 3-month course. — [Point Blank LA](https://dev.pointblankmusicschool.com/courses/la/dj-courses/dj-skills-level-1)
- Hercules suggests switching the Beatmatch Guide off once the basics are learned, a scaffold-then-fade approach. — [Hercules datasheet](https://www.fullcompass.com/common/files/34101-HerculesDJDJControlInpulse200Datasheet.pdf); [zZounds listing](https://www.zzounds.com/adid--lp_30_sku_1/item--HERDJCINPLS200M3)

### Inferences
- Short targeted reps, immediate feedback, recording and review, and fading out assists are consistent across sources and fit deliberate-practice principles.

### Gaps
- No peer-reviewed study of DJ skill acquisition or of spaced repetition for DJing was found.

---

## 4. Survey of existing DJ teaching tools

### Takeaway
The market consists of video courses (Crossfader, DDJT, Hercules DJ Academy, Algoriddim DJ School), hardware aids (Hercules Beatmatch Guide), and a 2025–2026 wave of scored tools (DJ Life Simulator, DJ Trainer, Coach DJ Pro). Some score live controller input (DJ Trainer with rekordbox; DJ Life Simulator inside its own engine). **None found works with Mixxx or the Inpulse 200 MK3 out of the box**, and none combines live scoring with the user's own library in Mixxx.

### Cited Findings
- **Hercules DJ Academy:** free YouTube videos covering controller basics, counting beats and first transitions. The MK3 page lists lessons such as "Importing Music" and "Transitions". It is also built into DJUCED. — [Hercules MK3 DJ Academy](https://www.hercules.com/en/djcontrol-inpulse-200-mk3-dj-academy/); [DJUCED manual](https://de.juno.co.uk/downloads/manual/712908-01U.pdf/) (hercules.com returned 403; these come from search snippets)
- **Hercules Beatmatch Guide:** a light guide beside each tempo fader and below each jog. Works in DJUCED and Serato DJ Lite. In Serato it toggles "BEAT ALIGN & TEMPO MATCH", "TEMPO" lights green when matched, and it relies on accurate BPM. — [Hercules datasheet](https://www.fullcompass.com/common/files/34101-HerculesDJDJControlInpulse200Datasheet.pdf); [Serato support](https://support.serato.com/hc/en-us/articles/15825252424463)
- **In Mixxx (original Inpulse 200 mapping):** the Beatmatch Guide is listed as not mapped. The Beat Align LED is repurposed as a track-end warning. Sync = Sync Lock. Pads trigger samplers. No MK3-specific Mixxx page was found. — [Mixxx manual: Inpulse 200](https://manual.mixxx.org/2.4/en/hardware/controllers/hercules_djcontrol_inpulse_200); [Mixxx wiki](https://github.com/mixxxdj/mixxx/wiki/Hercules-Djcontrol-Inpulse-200)
- **Algoriddim djay DJ School:** in-app video lessons with DJ Angelo (scratch/performance) and DJ Hapa (mixing). Requires PRO; free users get the first episode. — [Algoriddim help](https://help.algoriddim.com/user-manual/djay-ios/tips/tutorials); [Algoriddim DJ School](https://algoriddim.com/djschool)
- **rekordbox:** no in-app tutorial mode was found. Pioneer posted DDJ-RB videos in 2016, and courses are third-party. — [Pioneer DJ 2016](https://www.pioneerdj.com/ja/news/2016/take-control-of-your-ddj-rb-with-these-tutorial-videos/); [Crossfader rekordbox beginner](https://wearecrossfader.co.uk/online-dj-courses/rekordbox-beginner)
- **Serato Practice mode:** mix two decks without hardware, with bend/nudge. It is a sandbox, not lessons. — [Serato support](https://support.serato.com/hc/en-us/articles/360001274635-Practice-mode)
- **Crossfader:** controller-specific video courses, an app, and a Transitions Library by genre, BPM and level. — [Crossfader](https://wearecrossfader.co.uk/); [Crossfader Complete Package](https://wearecrossfader.co.uk/complete-curriculum/); [App Store](https://apps.apple.com/us/app/crossfader-learn-dj-skills/id1578307176)
- **edjing Mix:** in-app DJ School. — [edjing](https://edjing.com/guides/best-dj-apps-with-controller)
- **DJ Life Simulator (Steam):** Early Access 21 Jul 2026, full release 3 Nov 2026. 26 lessons. Post-set breakdown includes technique score, mistakes, and crowd reaction (it flags clipping and empty floors). Pioneer controllers are plug-and-play; Hercules needs a one-time MIDI mapping. 94% positive of 91 reviews. — [Steam](https://store.steampowered.com/app/3994790)
- **DJ Trainer (GitHub):** Web MIDI mirror, 7 scored lessons, and a coach overlay that counts in and rates live FLX4 moves while rekordbox plays. FLX4 only, Chrome/Edge. — [GitHub dj-trainer](https://github.com/kodog2008/dj-trainer)
- **Backspin:** 21 browser lessons. — [Product Hunt](https://producthunt.com/products/backspin)
- **"onset":** a search snippet claimed 30 lessons, real-time MIDI scoring and spaced repetition, but onsetdj.com returned 404. **Unverified.** — [onsetdj.com](https://onsetdj.com/)
- **AI coaching apps:**
  - DJ Carlo's app combines AI-adapted lessons with the founder's video feedback. — [studio.com](https://studio.com/apps/dj/dj)
  - Jenova's coach is text-only; its FAQ says it cannot listen to audio. — [Jenova](https://www.jenova.ai/en/resources/ai-dj-coach)
  - MixMentor and EchoJay claim AI mix feedback (not fetched). — [MixMentor](https://www.mixmentor.ai/); [EchoJay](https://www.echojay.ai/)
  - BeatAdvisor and GroovixLab target producers. — [BeatAdvisor](https://beatadvisor.ai/); [GroovixLab](https://groovixlab.com/)
- **YouTube channels from an r/Beatmatch thread (2020):** DJ Carlo Attendido, Digital DJ Tips, Crossfader, DJ TLM, Sound of Arman. — [r/Beatmatch mirror](https://lr.us.psf.lt/r/Beatmatch/comments/elanlf/best_tutorials_to_start_with)

### What is missing / complaints
- Video courses don't score you. Text AI coaches can't hear you. Coach DJ Pro is offline-only, and Rekordbox/Serato-only. — sources above.
- Beginner failure modes to catch: levels in the red, sync dependence, a stale library, playing for yourself. — [Digital DJ Pool: mistakes](https://digitaldjpool.com/blog/dj-mistakes-beginners-make/); [DDJT 10 Mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/)
- No independent user complaints were found for Coach DJ Pro, DJ Life Simulator or the AI apps.

### Inferences
- The open niche is live scoring and adaptive drills in Mixxx with Inpulse MIDI input on the user's own library.

### Gaps
- No Melodics/Yousician-style DJ app was confirmed beyond the unverified onset.
- Pioneer "DJ Academy" was not found as a current product.
- DJ Hero and Fuser were not researched.

---

## 5. Genre track 2: Bollywood / Punjabi / Hindi pop (wedding, party, open format)

### Takeaway
**Sourced, step-by-step Bollywood/Punjabi drills with success criteria are thin.** I found technique principles from a working desi wedding DJ blog (Lunarkal / "DJ Sid") and phrase conventions from an Indian DJ school's YouTube channel (Destiny School of DJ). I found no graded drills. The closest **sourced drills** are the open-format, pop and hip-hop ones: cut on the one (D9), dropmix on the one or the four (B1/B2), end-to-end and stop/start (D14), spinback (D13), loop blend (D12), echo out (D11), and the radio-edit workflow (B3). The teacher should present these as open-format drills applied to Bollywood, not as a published Bollywood curriculum.

### Cited Findings: Bollywood/desi-specific principles (verified against page text)
- Phrase conventions from Destiny School of DJ (an Indian DJ school), stated in its video descriptions:
  - "4 Beats = 1 Bar"
  - "8 Bars = 1 Phrase (EDM Music)"
  - "4 Bars = 1 Phrase (Pop, Hip Hop, Bollywood Down Tempo & Original Music)"
  - "16 Bars = 1 Phrase (Techno Related Genres)"
  - Basic structure: "Intro - Breakdown (1st Verse Lyrics) - Buildup - Drop - 2nd Break (2nd Verse) - Buildup - 2nd Drop - Outro."
  — [YouTube: How Club DJs Mix Bollywood Original Songs (Destiny School of DJ, 16 Feb 2026)](https://www.youtube.com/watch?v=-0_8zeA8VXA); [YouTube: Bollywood Secret DJ Transitions (24 Feb 2026)](https://www.youtube.com/watch?v=E6BkFKf7Y7I); [YouTube: Bollywood DJ Tutorial (15 Feb 2025)](https://www.youtube.com/watch?v=fpC43ETKoBc); [Short: "Stop ruining Bollywood transitions with messy loops!"](https://www.youtube.com/shorts/rN6RRec3hrM); [Destiny School of DJ](https://www.destinyschoolofdj.com/)
  - Note that the 4-bar phrase claim for Bollywood originals conflicts with DDJT's general "phrases of eight" rule. A teacher should verify phrase length per track by ear.
- Half-time: "Tracks at 64 and 128 BPM can share the same underlying pulse. Thinking in half-time can help connect slower and faster sections without applying a large pitch change to either song. Confirm the phrasing by ear rather than relying only on the numbers." — [Lunarkal: Bollywood DJ Edits for Desi Weddings](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)
- "Pitching every song toward a single BPM can make the music sound strained." — [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)
- Variable tempo: "Check the beginning and ending of older or variable-tempo tracks instead of trusting the first analyzed grid. If the markers move away from the drums, correct the grid or prepare a shorter section that you know is dependable." For tempo-changing edits, "mark where the tempo begins to move, because the displayed BPM may describe only part of the file." — [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)
- Cut on a downbeat: "A direct cut can sound cleaner than a long blend when both tracks have dense vocals or percussion. Set a hot cue on the first strong downbeat of the incoming track, then make the switch at the end of a phrase in the outgoing song." When an edit has a usable rhythmic intro, bring it in under the current track and control the low end. — [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)
- Prep: "Mark the first dependable downbeat, vocal entry, hook, performance start, and safe exit where relevant." Check grids and gain on the shortlist. — [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)
- Edit types, event-moment playlists, 1–5 energy ratings, dhol-led Baraat blocks, and must-play and do-not-play lists. — [Lunarkal](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)
- "many songs have non-standard intros, live-feeling percussion, tempo changes, or dramatic breakdowns. You can mark the first beat of a dhol section, jump to a hook, or loop an instrumental bar to stretch a transition." — [Dance Mania Dubai: Bollywood DJ Remix Setup Guide](https://www.dancemaniadubai.com/post/bollywood-dj-remix-setup-guide-for-beginners)
- Sumit Sethi on remixes: "you need a vibing beat to the song to mix… remixes adapt the song for different environments like parties and weddings. A mid-tempo song may not exactly be dance-friendly… but with a little tweaking, people get to enjoy their favorite tracks across tempos". No technique steps are given. — [Rolling Stone India: Sumit Sethi](https://rollingstoneindia.com/sumit-sethi-wedding-dj-producer-interview/)
- Bollywood and Punjabi sit alongside hip-hop, Afro house, house and Latin if transitions respect momentum. A "BPM bridge" uses transition tracks or live looping. — [DJ Ronak](https://djronak.com/blog/bollywood-top-40-indian-wedding-reception-dance-floor/); [DNA Events](https://dnaeventsusa.com/bollywood-and-hip-hop-wedding-dj-the-art-of-the-multicultural-mix/) (search snippets only)
- Dhol loop packs are typically 100–120 BPM, with one spanning 100–160. A free kit has bhangra dhol at 100, 105 and 110 BPM. — [Platinum Loops](https://www.platinumloops.com/downloads/dhol-loops/); [Producer Loops](https://www.producerloops.com/Download-Mango-Loops-Indian-Percussion-Series-Dhol.html); [Swarasound](https://swarasound.com/free-downloads/indian-percussion-kit)
- DJ Chetas built his career on Bollywood mash-ups and remixes. — [Wikipedia](https://en.wikipedia.org/wiki/DJ_Chetas)

### Closest sourced drills for this track

**B1. Dropmix: dropping on the one [published technique]**
- Source: [DDJT: How To Dropmix Like A Pro Hip Hop DJ](https://www.digitaldjtips.com/dropmix-like-a-pro-hip-hop-dj/)
- Steps: cue the incoming track at a phrase start. Raise both channel faders. Set the crossfader opposite the incoming deck. At the end of the outgoing phrase, "at the beginning of the next bar you will hit play on the deck you are transitioning to and quickly move the crossfader to that side."
- Success criterion in source: "If timed correctly the transition, while being very fast, should sound pretty seamless."
- Limitation: it does not work "if the vocals start before the beginning of the bar".

**B2. Dropmix: dropping on the four [published technique]**
- Same source. Steps: find the 2 and 4 snares. Cue on the "four", one beat before the next 1. Press play on the four and move the crossfader more slowly so the songs briefly overlap.
- Use when vocals start just before the 1. The source says it feels awkward to beginners.
- Success criteria: none stated in source.

**B3. Radio-edit / party workflow [published technique]**
- Source: [DDJT: How To DJ With Radio Edits](https://www.digitaldjtips.com/2022/11/how-to-dj-with-radio-edits/)
- Steps: prep (grids, hot cues, mixloops, key, minisets). Count and map sections. Mix at section boundaries into a recognisable "big" part.
- BPM rule: if the new track is faster or slower "by some margin, you can't beatmix it – and so you need to use one of the many techniques that don't require beatmixing, or execute an obvious, synced, BPM shift."
- The quick cut is "obvious, clean, functional mixing."
- Per-transition check: volume matched and EQ adjusted.
- Success criteria: "The new song has to be as loud as the old one!" (volume). Otherwise none.

**B4. DJ edits as tools [reference]**
- Short, intro/outro, acapella-first and mashup edits from pools (DJcity, BPM Supreme, ZipDJ). — [DDJT Where To Transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)
- Do not just play pre-mixed edits back to back. — [DDJT 10 Mistakes](https://www.digitaldjtips.com/2021/09/10-things-beginner-djs-do-that-pros-dont/)

Also directly applicable: **D9** (cut on the one, explicitly for "hip-hop, pop, open-format sets, large BPM changes"), **D13** (spinback/brake, for "high-energy open-format changes, throwbacks, and large BPM jumps"), **D12** (loop blend), **D11** (echo out for "tempo changes and tracks without a clean outro"), and **D14**. — [Digital DJ Pool](https://digitaldjpool.com/blog/dj-transitions-for-beginners/); [DDJT Only Five](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)

### Inferences
- For Bollywood/Punjabi, the transferable skill set is grid checking on variable-tempo tracks, hot-cue downbeat cuts and dropmixes, loops to stretch dhol or instrumental bars, half-time bridges, and event-block programming. Long EQ blends matter relatively less than in house or techno (consistent with Lunarkal's "cut when dense" and DDJT's pop guidance).

### Gaps
- **No established school or published course with graded Bollywood/Punjabi drills and success criteria was found.**
- Destiny School of DJ's actual video steps could not be extracted. Auto-captions exist (Hindi ASR), but the caption download returned empty, and yt-dlp is not installed. Only the descriptions were read.
- Lunarkal and Dance Mania Dubai are small commercial sites. DJ Ronak and DNA Events are search snippets only.
- Typical BPM ranges for Bollywood or bhangra *songs* (not loop packs) were not found in an authoritative source.
