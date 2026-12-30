# DJ Transitions: Research on Real Mixes, Automatic Mixing Systems, Professional Technique, and Implementable Templates

Scope: (a) what makes a good DJ transition, from analysis of real DJ mixes and from professional practice; (b) published methods for generating transitions and mixes automatically, with concrete parameters (lengths, EQ curves, cue rules) that an AI DJ could run on top of Mixxx (tempo sync, 3-band EQ, filter, loops, effects, crossfader). Research covered through December 2026.

**Terminology warning: papers use "cue-in" and "cue-out" in opposite senses.**
- **Kim et al. (ISMIR 2020):**
  - *Cue-out* is when the previous track **starts** fading out and the next track starts fading in.
  - *Cue-in* is when the previous track is **fully gone** and only the next track plays.
  - *Cue-mid* is the midpoint between them.
  - Source: [arXiv 2008.10267](https://arxiv.org/abs/2008.10267).
- **DJtransGAN (ICASSP 2022):**
  - *Cout* is when the first track becomes **inaudible**.
  - *Cin* is when the second track becomes **audible**.
  - Source: [arXiv 2110.06525](https://arxiv.org/abs/2110.06525).
- **These notes** use "transition start" and "transition end" for the overlap region wherever the two could be confused.

---

## 1. What analysis of real-world DJ mixes shows (Kim et al. 2020, djmix dataset, UnmixDB, other datasets)

### Takeaway
The largest statistical analysis of DJ practice I found (Kim et al. 2020) analysed 1,557 mixes and 20,765 transitions, mostly House and Trance. It found four things:
- Transition lengths cluster at multiples of 32 beats (8-bar phrases).
- DJs rarely stretch tempo much: 86.1% of tracks are changed by less than 5%.
- DJs almost never transpose key: only 2.5% of tracks are transposed, and 94.3% of those by one semitone.
- Different DJs place cue points on the same track at similar positions: 73.6% of pairs fall within 8 bars of each other.

No large-scale statistics exist on population-level EQ usage, or on the key relationship between adjacent tracks.

### Cited Findings
**Kim, Choi, Sacks, Yang, Nam, "A Computational Analysis of Real-World DJ Mixes using Mix-To-Track Subsequence Alignment," ISMIR 2020** ([arXiv 2008.10267](https://arxiv.org/abs/2008.10267); code at [github.com/mir-aidj/djmix-analysis](https://github.com/mir-aidj/djmix-analysis); companion site [mir-aidj.github.io/djmix-analysis](https://mir-aidj.github.io/djmix-analysis/)):
- **Dataset:**
  - Metadata came from 1001Tracklists through personal communication.
  - After match-rate filtering: 1,557 mixes, 13,728 unique tracks, 24,202 played tracks, 20,765 transitions and 1,570 hours of mixes.
  - Average mix length is 60.5 min, with 15.5 tracks and 12.9 transitions per mix.
  - Genres are "mostly House and Trance."
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Method:**
  - Beat-synchronous chroma (CENS) and 12-dim MFCC features, aligned with subsequence DTW from librosa.
  - A key-invariant variant tries all 12 circular chroma shifts, which also yields the transposition amount.
  - The match rate is the fraction of diagonal moves. Tracks below 0.4 were filtered out.
  - The cue-out (transition start) is the last beat preceded by 32 diagonal beats. The cue-in (transition end) is the first beat followed by 32 diagonal beats.
  - DTW worked poorly for drum- and ambience-only genres such as Techno.
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Tempo adjustment:**
  - The distribution is double-exponential and centred on 0.
  - 86.1% of tracks are tempo-adjusted by less than 5%, 94.5% by less than 10% and 98.6% by less than 20%.
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Key transposition:**
  - Only 2.5% of 24,202 played tracks were transposed. Of those, 94.3% were shifted by one semitone.
  - The authors conclude that DJs mostly leave master tempo/keylock on and rarely transpose.
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Transition length:**
  - The histogram of transition lengths in beats "has peaks at every phrase", meaning every 32 beats (8 bars of 4/4).
  - The x-axis spans 0–224 beats (0–56 bars).
  - The authors read this as DJs respecting the repetitive phrase structure.
  - **The paper does not give a mean or median transition length.**
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Cue-point agreement across DJs playing the same track:**
  - 23.6% of cue-point pairs have zero deviation.
  - 40.4% fall within 1 bar (4 beats), 73.6% within 8 bars and 86.2% within 16 bars.
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Where human annotators place a "track boundary":**
  - The next track's full arrival (Kim's cue-in) was closest to the annotation in 52% of cases, the transition start in 30% and the midpoint in 18%.
  - Cue-in hit rate is 80.4% within 30 s and 92.9% within 60 s.
  - The average tempo in the dataset is 127 BPM.
  - [arXiv 2008.10267](https://arxiv.org/abs/2008.10267)
- **Human disagreement:** Earlier work cited in the paper puts the standard deviation of human disagreement on track boundaries at about 9 s ([arXiv 2008.10267](https://arxiv.org/abs/2008.10267), citing Scarfe et al.).

**The DJ Mix Dataset (mir-aidj/djmix-dataset)** ([github.com/mir-aidj/djmix-dataset](https://github.com/mir-aidj/djmix-dataset)):
- It contains metadata of human DJ mixes and the tracks played in them, plus a pip package (`pip install djmix`). The package downloads mix and track audio from the linked media (`dj.download()`, `dj.mixes[i].download()`).
- The README says it was introduced in the DAFx 2022 paper "Joint Estimation of Fader and Equalizer Gains of DJ Mixers using Convex Optimization."
- That paper describes 5,040 real-world mixes with 50,742 transitions collected from MixesDB ([Kim, Yang, Nam, DAFx 2022 PDF](https://mac.kaist.ac.kr/pubs/KimYangNam-dafx2022.pdf)).

**Kim, Yang, Nam, "Joint Estimation of Fader and Equalizer Gains of DJ Mixers," DAFx 2022** ([PDF](https://mac.kaist.ac.kr/pubs/KimYangNam-dafx2022.pdf); code at [github.com/mir-aidj/djmixer-estimation](https://github.com/mir-aidj/djmixer-estimation)):
- It estimates time-varying fader and 3-band EQ gains from a mix and its two source tracks, using convex optimization (CVXPY/ECOS).
- The EQ model follows the Allen & Heath Xone:96 mixer:
  - Low shelf at 180 Hz, Q = 1/√2.
  - Mid peak at 1 kHz, Q = 3.
  - High shelf at 3 kHz.
  - Minimum gains of −80 / −27 / −80 dB.
  - [DAFx 2022 PDF](https://mac.kaist.ac.kr/pubs/KimYangNam-dafx2022.pdf)
- It assumes the next track's gains only ever increase across a transition, which reflects how DJs normally work.
- It reports lower reconstruction error than baselines and earlier methods. **It is an estimation method and does not report aggregate statistics on how DJs use EQ.**
- [DAFx 2022 PDF](https://mac.kaist.ac.kr/pubs/KimYangNam-dafx2022.pdf)

**Kim, Yang, Nam, "Reverse-Engineering the Transition Regions of Real-World DJ Mixes using Sub-band Analysis with Convex Optimization," NIME 2021** ([NIME proceedings](https://nime.org/proc/nime21_87); code at [github.com/mir-aidj/transition-analysis](https://www.github.com/mir-aidj/transition-analysis)):
- It estimates per-sub-band gain trajectories in transitions.
- It reportedly outperforms linear crossfading and single-band analysis. I saw this only in a search summary of the abstract.

**UnmixDB and Schwarz & Fourer, "Methods and Datasets for DJ-Mix Reverse Engineering"** ([HAL hal-03184436](https://hal-univ-evry.archives-ouvertes.fr/hal-03184436); [UnmixDB HAL hal-02010431](https://hal.archives-ouvertes.fr/hal-02010431); [Zenodo](https://dx.doi.org/10.5281/zenodo.1422385)):
- UnmixDB contains automatically generated, beat-synchronous mixes of Creative Commons tracks, with ground truth.
- Its cue-in region starts on a measure boundary and lasts 4 measures (from a search summary of the UnmixDB paper).
- The method has three stages: rough alignment (start time and stretch factor), sample-precise alignment, then time-frequency estimation of cue points and fade curves.

**André, Fourer, Schwarz, "DJ Mix Transcription with Multi-Pass NMF"** ([arXiv 2410.04198](https://arxiv.org/abs/2410.04198v1), 2024, submitted to ICASSP 2025):
- The NMF dictionary is built from spectrogram slices of the source tracks, replacing the DTW-plus-fade-estimation pipeline.
- It is evaluated on a public dataset against a DTW baseline, with results described as "promising."
- No code link is given.

**Other datasets:**
- **EDM-CUE** (cue points):
  - 4,710 EDM tracks (about 380 h) from four professional DJs' private rekordbox collections.
  - 21,461 cue annotations, an average of 4.6 per track, at 95–190 BPM.
  - Released publicly with CUE-DETR.
  - [arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)
- **M-DJCue:** the earlier cue dataset of 145 tracks ([arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)).
- **DJtransGAN's real-mix set:** 284 mixes crawled from livetracklist, segmented into 7,064 two-track sections ([arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)).
- **Medley2K:** a dataset of medley transitions, treated as music inpainting on symbolic data, using 12-bar contexts ([arXiv 2008.11159](https://arxiv.org/html/2008.11159)).

### Inferences
- **Lengths:** Quantise every transition length to whole phrases: 8, 16 or 32 bars for EDM-style blends. Real DJs' lengths peak at those multiples.
- **Tempo:** Keep the default stretch budget at 5% or less. Allow up to about 10% only with justification: 94.5% of real tracks stay within 10%.
- **Keylock and transposition:** Keylock should be on by default. Pitch-shifting for harmonic fit should be rare and limited to ±1 semitone.
- **Cue priors:** The high agreement between DJs on cue positions suggests cue points can be learned or predicted per track. Phrase-aligned positions are strong priors.
- **No EQ ground truth from real mixes yet:** There is no published distribution of how real DJs move the EQ, so EQ templates must come from practitioner knowledge or open-source systems (sections 3 and 6). The djmix dataset plus djmixer-estimation code could be used to derive such statistics; nobody appears to have published them.

### Gaps
- No published mean or median transition length in seconds or bars from Kim et al., only the 32-beat-periodic histogram.
- No large-scale statistics on the key relationship between adjacent tracks in real mixes (for example, the share that are Camelot-adjacent). Kim et al. report only within-track transposition.
- No population-level EQ-usage statistics from real mixes, such as how often bass swaps happen or their timing within a transition. The DAFx 2022 and NIME 2021 papers give per-transition estimates only.
- I did not search for the "Mixotic" dataset in this pass.
- Real-mix analyses cover EDM (House/Trance) almost exclusively. **I found no comparable analysis of pop, hip-hop or Bollywood mixes.**

---

## 2. Automatic DJ systems in research: what each does, how well it works, and code

### Takeaway
Rule-based full pipelines are still the most practical base for an AI DJ:
- Vande Veire & De Bie for drum & bass (open source).
- Mosaikbox for EDM with stems (open source).

Learned EQ/fader curves (DJtransGAN) did not significantly beat a linear crossfade or rules in listening tests. The newest and strongest result for vocal pop is DJustify (Oct 2026). It uses an LLM to plan the next track, cue points and technique jointly, then checks the rendered audio and repairs failures. It beat Mosaikbox and a beat-matched crossfade but stayed below a human DJ on single transitions. Across studies, cue placement and track pairing matter more than how sophisticated the fader or EQ curve is.

### Cited Findings
**Vande Veire & De Bie, "From raw audio to a seamless mix: creating an automated DJ system for Drum and Bass," EURASIP JASMP 2018** ([Springer](https://link.springer.com/article/10.1186/s13636-018-0134-8); [DOAJ](https://doaj.org/article/5cd07351eb6f4beba2c26048a3fe516d); code at [github.com/lenvdv/auto-dj](https://github.com/lenvdv/auto-dj)):
- **Claimed results (from the abstract; I could not read the full text, the server returned 503):**
  - The authors call it "the first fully automatic and comprehensive DJ system."
  - Its MIR stage fully correctly annotated 91% of songs (tempo, beats, downbeats, structure for cue points) on 160 songs plus a 220-song hold-out.
  - Mixes were rated high quality in a listening test with 18 drum & bass fans.
  - [Springer](https://link.springer.com/article/10.1186/s13636-018-0134-8)
- **The paper defines a seamless mix** as having no silences and being "structurally coherent on beat, downbeat, and phrase level" (quoted in a search summary of the [Springer page](https://link.springer.com/article/10.1186/s13636-018-0134-8)).
- **Concrete parameters, read directly from the open-source code.**
  - Source files: [tracklister.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/tracklister.py) and [songtransitions.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/songtransitions.py).
  - Units are *downbeats* (bars).
  - **Transition types:** `double drop`, `rolling`, `relaxed` (chill).
  - **Lengths (bars):**

    | Type | Fade-in | Fade-out |
    |---|---|---|
    | Rolling | 16 | 16 |
    | Double drop | 16 | 32 |
    | Relaxed | 16 | 16 |

  - **Type transition probabilities, [relaxed, rolling, double-drop]:**
    - After a relaxed transition: [0.0, 0.7, 0.3].
    - After a rolling transition: [0.2, 0.8, 0.0].
    - After a double drop: [0.2, 0.8, 0.0].
    - So the system never does two double drops in a row. Two relaxed transitions in a row are not chosen deliberately, but can happen through the fallback described under cue logic.
  - **Song selection:**
    - The next-song pool is built from songs as close in key as possible. It tries for at least 15 candidates and caps runs in the same key at 6.
    - Onset-detection-function matching is done against 6 candidates.
    - A theme-vector weight of 0.4 keeps style consistent.
  - **Cue logic:**
    - The planner first aligns its earliest possible start to an 8-downbeat phrase boundary.
    - Double drop: the switch point is 1 bar before the outgoing song's next low-to-high (drop) boundary, aligned with 1 bar before the incoming song's low-to-high boundary. The fade-in begins up to 16 bars (15 in the code) before that switch point.
    - Rolling: the switch (crossover) point is 33 bars before the outgoing song's high-to-low boundary (16 + 16 + 1). The incoming song is cued 1 bar before one of its own low-to-high boundaries. The fade-in starts up to about 16 bars earlier than the switch.
    - Relaxed: the switch point is at a high-to-low boundary of the outgoing song. The incoming song starts from its beginning, with the switch 16 bars in. Relaxed is also the fallback when no double-drop or rolling cue exists, so two relaxed transitions in a row can still occur despite the 0.0 probability.
  - **EQ implementation:**
    - Biquad **low shelf at 70 Hz** and **high shelf at 13 kHz**.
    - Gain is `−int(26·(1−p))` dB, where p is the profile value. So p = 1 gives 0 dB, 0.3 gives −18 dB, 0.2 gives −20 dB, 0 gives −26 dB and −1 gives −52 dB (effectively a kill).
    - There is no mid band.
    - The volume fade is the square root of a linear ramp, roughly equal-power. So the volume values in the tables below are not fader amplitudes: 0.8 is about 0.89 amplitude (−1 dB), 0.7 about 0.84 (−1.5 dB) and 0.2 about 0.45 (−7 dB).
  - **Rolling and double-drop profile.** P is the crossover bar and L the total length. Breakpoints are bars [0, 1, P/2, P, P+1, P+(L−P)/2, L].

    | Channel | Values at the breakpoints | What happens |
    |---|---|---|
    | Outgoing volume | 1, 1, 1, 1, 0.8, 0.8, 0 | Stays up until P, dips slightly, fades out at the end |
    | Outgoing low | 1, 1, 1, 1, −1, −1, −1 | Bass is killed within the bar after P |
    | Outgoing high | 1, 1, 1, 1, 0.2, −1, −1 | Highs drop to −20 dB after P, killed by mid fade-out |
    | Incoming volume | 0, 0.2, 0.8, 0.8, 1, 1, 1 | Rises over the first half of the fade-in |
    | Incoming low | −1, −1, −1, −1, 1, 1, 1 | Bass is killed until P, full at P+1 |
    | Incoming high | −1, −1, −1, 0.2, 1, 1, 1 | Highs killed until P/2, −20 dB at P, full at P+1 |

    In short, a hard **bass swap within one bar at the crossover**, with highs swapped just around it.
  - **Relaxed profile.** Breakpoints are bars [0, P/2, P, P, P+(L−P)/2, L].
    - Outgoing volume goes 1, 1, 1, 1, 0.7, 0.
    - Outgoing low and high go 1, 1, 1, 0.3, −1, −1: they drop to −18 dB at P, then are killed.
    - Incoming volume goes 0, 0.7, 1, 1, 1, 1.
    - Incoming low and high go −1, −1, 0.3, 1, 1, 1.
- The shelving frequencies and dB scaling are specific to this code. **They do not map one-to-one onto Mixxx's 3-band EQ**, whose crossover frequencies and gain law differ.

**Mosaikbox: Sowula & Knees, "Improving Fully Automatic DJ Mixing Through Rule-based Stem Modification and Precise Beat-Grid Estimation," ISMIR 2024** ([TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf); [ISMIR poster](https://ismir2024program.ismir.net/poster_261.html); code at [github.com/robaerd/mosaikbox](https://github.com/robaerd/mosaikbox)):
- **Pipeline:**
  - BeatNet beats feed a fixed 4/4 beat grid, refined by a 2-D constrained minimization over tempo and first-downbeat offset.
  - Structural segment boundaries are quantised to downbeats.
  - Rhythmic similarity comes from kick/snare/hi-hat transcription on a 12-subdivision beat grid.
  - Keys are found with KeyFinder, with pitch-shifting to a compatible key allowed.
  - Mixability is computed over the 64 beats after the phrase.
  - The paper notes that "transitions sound most pleasing when performed at downbeats." It also found that choosing transition points freely produced unnatural downbeat intervals (7, 9, 15, 17), so cues were restricted to segment boundaries.
  - [TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)
- **Mixing parameters:**
  - Loudness is normalised to **−14 LUFS**.
  - Tempo change is capped at **±8%**, and only songs within ±8% are considered.
  - **Transition length is 16 downbeats**: 8 before the excerpt end and 8 after the transition point.
  - The EQ is a "bass-swap" extended to the high band.
  - Mids of the playing song are reduced when timbral similarity is below 0.95.
  - When rhythmic similarity is 0.95 or higher, bass attenuation is reduced.
  - When drums are attenuated, the high band needs less EQ.
  - [TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)
- **Stem rules:**
  - Four stems are used: vocals, drums, bass, other.
  - The drum stem is modified when rhythmic compatibility is below 0.95.
  - Vocal activity is defined as segments above −40 dBFS. Segments shorter than 400 ms are dropped.
  - When vocals overlap for **more than 2 s** in the transition, the current song's vocals are attenuated.
  - [TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)
- **Results:**
  - 30 participants rated drum & bass mixes. All Mosaikbox variants significantly beat the AutoMashUpper baseline.
  - Stem modification significantly improved perceived mix quality.
  - Contextual (mood) information gave no improvement.
  - The tempo estimator is exact for only about 25% of songs, which is why the rhythmic-compatibility check matters.
  - [TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)

**DJtransGAN: Chen, Hsu, Liao, Martínez Ramírez, Mitsufuji, Yang, "Automatic DJ Transitions with Differentiable Audio Effects and Generative Adversarial Networks," ICASSP 2022** ([arXiv 2110.06525](https://arxiv.org/abs/2110.06525); code and demos at [paulyuchen.com/djtransgan-icassp2022](https://paulyuchen.com/djtransgan-icassp2022/)):
- **Model:**
  - The generator sets the parameters of differentiable faders and EQs. The EQ is built from ReLU-based fade curves applied in the time-frequency domain.
  - It has k = 4 bands (low, mid, high-mid, high). The signal is divided by three learned cutoff frequencies, constrained to 20–300 Hz, 300–5,000 Hz and 5,000–20,000 Hz respectively.
  - That gives 24 learned parameters. A discriminator compares the output with real DJ mixes.
  - [arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)
- **Data:**
  - 7,064 real transition sections from 284 livetracklist mixes.
  - The input pairs come from MTG-Jamendo "electronic" songs: 8,318 training pairs and 830 test pairs.
  - Pairs are restricted to a BPM difference of 5 or less and a key difference of 2 semitones or less, then ranked by a mixability model.
  - **The transition region is fixed at 8 bars**: from the first downbeat of the last 8 bars of x1 to the last downbeat of the first 8 bars of x2.
  - [arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)
- **Listening test:**
  - 136 valid participants out of 188, 46 of them with DJ experience. Ratings were 5-point Preference/Smoothness and 3-point Melodious.
  - Conditions were Sum, Linear crossfade, Rule (4 EQ presets by vocal/non-vocal combination: V-V, NV-V, V-NV, NV-NV), GAN and Human.
  - Human was best. **There was no significant difference among GAN, Linear and Rule.**
  - Experienced listeners blamed bad pairing and poor cue or structure choices.
  - They praised the GAN's high-pass use on vocal-to-non-vocal transitions, but criticised transitions that were too fast, especially vocal-to-vocal.
  - [arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)

**DJustify: Hsu, Lin, Lai, Huang, Liu, Su, Yang, "Reason-and-Verify DJ Planning for Pop Transitions and Story-Driven Sets," arXiv 2610.33434, Oct 2026, submitted to ICASSP 2027** ([arXiv](https://arxiv.org/abs/2610.33434); code and demos at github.com/ddman1101/DJustify per the PDF footnote, [PDF](https://arxiv.org/pdf/2610.33434)):
- **Target:** vocal-rich pop: English, Mandarin, Korean and Japanese, 400 tracks at 75–140 BPM. The authors argue that fixed rules work for EDM because of its regular phrases and instrumental intros and outros, but fail for pop because track choice, cue and technique are coupled ([PDF](https://arxiv.org/pdf/2610.33434)).
- **Model and features:**
  - It uses Qwen3.6-35B-A3B, 4-bit, run locally on one 48 GB GPU.
  - Preprocessing gives a beat/downbeat grid, structure segmentation, chords, a singing-voice-activity CRNN, and valence/arousal from MuQ-MuLan embeddings.
  - **Cue anchors** are restricted to phrase ends, section boundaries, harmonic restarts and low-frequency onsets.
  - [PDF](https://arxiv.org/pdf/2610.33434)
- **Plan and techniques:**
  - The LLM proposes the next track, a cue-out, a cue-in, an overlap length and a technique.
  - Techniques span a continuum: "blend moves (long overlap, e.g. a chorus riding over an outgoing outro)" through "cut moves (abrupt handover with an effect: echo, brake, backspin, filter)."
  - [PDF](https://arxiv.org/pdf/2610.33434)
- **Deterministic acoustic checker gates and their repairs (Table 1):**

  | Detected failure | Repair |
  |---|---|
  | Cut mid-phrase | Shift the cue to the phrase end |
  | Vocals collide in the overlap | Shorten the overlap or cut |
  | Silent gap or energy hole | Adjust the length or technique |
  | Early cut in A or late entry in B | Move the cue |
  | Entry stays in B's intro | Re-cue to the verse or chorus |
  | Valence–arousal mismatch | Re-select B |

  The repair loop runs up to 4 rounds ([PDF](https://arxiv.org/pdf/2610.33434)).
- **Transition results (Test 1, N = 103, 1–10 scale):**

  | System | Mean rating |
  |---|---|
  | Human DJ | 6.7 |
  | DJustify | 5.6 |
  | DJustify with Bittner-style cues | 4.8 |
  | Spotify-style crossfade (after Bittner et al.) | 4.7 |
  | Mosaikbox | 4.0 |

  - DJustify beat Mosaikbox (p < 10⁻⁴), the crossfade (p = .001) and its own Bittner-cue variant (p = .013).
  - It stayed below the human DJ (p = .0003).
  - **Swapping only the cue source dropped the score from 5.6 to 4.8: "most of the margin comes from cue placement."**
  - [PDF](https://arxiv.org/pdf/2610.33434)
- **Set results (Test 2, N = 99):**
  - Story planning improved story coherence by about 1.9 points over no-story (p = .002).
  - There was no detectable gap from the human DJ on story (p = .95) or on transition rating within sets (p = .42).
  - [PDF](https://arxiv.org/pdf/2610.33434)
- **What the checker did:**
  - The checker added reliability, not a higher mean rating (5.7, 5.5 and 5.6 across ablations, p > .3).
  - It fixed rare audible errors such as cutting a lead vocal mid-phrase: experienced-listener ratings rose from 2.0 and 1.8 to 5.0 and 4.8.
- **Renderability** (plans executable without violating timing or effect windows) rose from 91% with neither mechanism to 98% with reasoning and 99% with reasoning plus the checker. Most of the gain came from reasoning, not the checker.
  - The full system produced a median of 6.5 distinct transitions per pair over 10 samples at temperature 0.6.
  - [PDF](https://arxiv.org/pdf/2610.33434)

**Cue-point estimation:**
- **Zehren, Alunno, Bientinesi:**
  - "Automatic Detection of Cue Points for DJ Mixing" ([arXiv 2007.08411](https://arxiv.org/abs/2007.08411), 2020).
  - Journal version: "...for the Emulation of DJ Mixing," Computer Music Journal 46(3):67–82 ([DBLP](https://dblp.dagstuhl.de/rec/journals/comj/ZehrenAB22.html)).
  - The approach uses rules from interviews with professional DJs, implemented with feature extraction and novelty analysis. A second approach models a manually annotated dataset.
  - **Reported usability:** about 96% of generated points were "of good quality" in the preprint (134 expert-annotated tracks), and about 90% "can be reliably used" in the journal version ([Umeå group page](https://hpac.cs.umu.se/publications/author/Zehren)).
- **Argüello, Lanzendörfer, Wattenhofer, "Cue Point Estimation using Object Detection" (CUE-DETR), ISMIR 2024** ([arXiv 2407.06823](https://arxiv.org/html/2407.06823v1); code, checkpoints and data at [github.com/ETH-DISCO/cue-detr](https://github.com/ETH-DISCO/cue-detr)):
  - Method: DETR fine-tuned on 128-band mel-spectrogram windows of about 11 s, with a confidence threshold of 0.9 or more and peak suppression radius r = 8 or 16 bars. It needs no beat tracking.
  - Results at one-beat tolerance, with 16-bar phrasing:

    | Method | F1 | Precision |
    |---|---|---|
    | CUE-DETR (r = 8 bars) | 0.46 | — |
    | CUE-DETR (r = 16 bars) | — | 0.62 |
    | Mixed In Key 10 | 0.16 | — |
    | "Automix" (the earlier rule-based system) | 0.15 | — |

  - Most EDM-CUE tracks use **16-bar phrases**, then 8-bar phrases, and cues cluster on multiples of 8 and 16 bars. DJs put cues at the starts of "irregular" sections.
  - The authors expect scratch and mobile DJs to cue around vocals and pickups rather than phrase downbeats.
  - [arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)
- **The two cue-point results are not comparable.** CUE-DETR treats the 145-track M-DJCue set and its rule-based "Automix" system as the earlier benchmark, and these appear to be Zehren et al.'s. Zehren's 90–96% is an expert judgement of whether a point is *usable*. CUE-DETR's F1 measures whether a point *matches* specific DJs' annotations within 1 beat.

**Playlist and sequence learning:**
- **DJ-MC: Liebman, Saar-Tsechansky, Stone, AAMAS 2015** ([arXiv 1401.1880](https://arxiv.org/abs/1401.1880); [Stone's publication page](https://www.cs.utexas.edu/~pstone/Papers/bib2html/b2hd-AAMAS2015-eladlieb.html)):
  - Playlist building is framed as an RL sequential decision problem that learns preferences over songs *and transitions*. It plans ahead like a DJ.
  - It personalises within one 25–50 song session.
  - The lab study compared Greedy (24 subjects) with DJ-MC (23 subjects) and found a significant improvement ([slides](https://www.cs.utexas.edu/~pstone/Papers/bib2html-links/AAMAS2015-eladlieb.slides.pdf)).
  - A later journal version appeared in MIS Quarterly in 2019 ([PDF](https://www.cs.utexas.edu/~pstone/Papers/bib2html-links/MISQ2019-eladlieb.pdf)).
  - It does not do audio mixing.
- **Bittner et al., "Automatic Playlist Sequencing and Transitions," ISMIR 2017 (Spotify)** ([ISMIR anthology](https://ir.webis.de/anthology/2017.ismir_conference-2017.55)):
  - DJ AI describes it as a shortest-Hamiltonian-path sequencing over key, tempo and timbre ([DJ AI, AM 2025](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf)).
  - DJustify uses it as the "Spotify-style crossfade" baseline and its cue detector ([PDF](https://arxiv.org/pdf/2610.33434)).
  - I could not retrieve the full text to verify its parameters.

**Generative and other transition methods:**
- **DJ AI: Kınay et al., Audio Mostly 2025** ([PDF](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf)):
  - **Compatibility rules:** Camelot keys identical, adjacent or harmonically related; tempo difference **±2 BPM**; energy should generally increase, by no more than 0.2 RMS units.
  - Sequencing uses a directed graph and DFS longest path.
  - The transition segment is chosen from the last 30 s (10 s windows, 2 s hop) using MFCC, chroma and similar features plus MERT embeddings.
  - Audio is phase-vocoder time-stretched, then a cosine-shaped crossfade is applied, plus MusicGen-generated bridge audio. MusicGen output is twice the crossfade length and only the latter half is used. A Butterworth low-pass removes artifacts.
  - **Results:** on a curated playlist, chroma cosine distance was 0.3735 for DJ AI vs 0.3888 for a 15 s crossfade, and DTW distance 4.31 vs 4.50. These are small differences. The paper says the advantage was larger on random pairs.
- **Robinson & Brown, "Automated Time-frequency Domain Audio Crossfades using Graph Cuts," ISMIR 2019 Late-Breaking/Demo** ([arXiv 2301.13380](https://arxiv.org/abs/2301.13380)): picks a separate switch time per frequency bin via min-cut, which generalises the bass swap.
- **Inpainting and latent approaches (experimental, not peer-reviewed):**
  - ThirdDeck, a CMU course project, uses Stable Audio inpainting seeded with a crossfade, plus a LoRA trained on DJ transitions ([GitHub](https://github.com/jiaweil6/ThirdDeck)).
  - neural-crossfader uses inpainting over a short linear crossfade of beat-matched regions ([GitHub](https://github.com/briansugrue/neural-crossfader)).
  - A Lund University 2026 master's thesis on latent-space interpolation for transitions found codec-latent blending a "viable alternative" to an equal-power crossfade ([LUP](https://lup.lub.lu.se/luur/download?func=downloadFile&recordOId=9225409&fileOId=9225410)). I saw this only in a search summary.
- **Diff-MST: Vanka et al., ISMIR 2024** ([arXiv 2407.08889](https://arxiv.org/abs/2407.08889)): differentiable *multitrack studio mixing* style transfer from a reference song. **It is not a DJ transition method.** It is relevant only as an example of a differentiable mixing console.
- **Commercial:**
  - **Spotify "Mix"** (Aug 2025 Premium beta): playlist transitions with presets that set Volume, EQ and Filter curves automatically, and shows key and BPM ([Spotify newsroom](https://newsroom.spotify.com/2025-08-19/mix-your-favorite-playlists-seamlessly-by-adding-your-own-transitions/); [TechCrunch](https://techcrunch.com/2025/08/19/spotifys-latest-feature-lets-you-add-your-own-transitions-to-playlists)).
  - **Algoriddim djay Automix AI** uses stem separation for transitions ([DJ Mag](https://djmag.com/news/new-djay-ai-ios-adds-improved-ai-mixing)).

**Other LLM work:** The only other LLM-agent papers found were for studio post-production, such as MixAgent ([arXiv 2610.29093](https://arxiv.org/pdf/2610.29093)), not DJ sets.

### Inferences
- **Cue placement and pairing matter more than curve sophistication.** This is a cross-paper generalisation:
  - DJtransGAN's learned curves did not beat linear or rule-based curves, and listeners blamed pairing and cue choice.
  - DJustify lost most of its margin when only the cue source changed (5.6 to 4.8).
  - So for Mixxx, effort should go into structure, phrase and vocal-aware cue selection and pair selection. A small library of well-tuned parametric EQ and fader templates is likely enough.
- **A practical Mixxx architecture follows the DJustify pattern.** A planner (an LLM or a rule search) proposes a structured plan: next track, cue-out bar, cue-in bar, overlap in bars, technique template. A deterministic validator then checks it against the analysed audio: vocal activity, phrase grid, energy envelope. A pre-render is possible offline, and live it can use predicted overlaps.
- **Base the EQ templates on the auto-dj and Mosaikbox profiles, then retune by ear.** auto-dj's shelving frequencies (70 Hz, 13 kHz) and Mosaikbox's bass-swap-plus-high-swap are a reasonable starting point. They will need retuning to Mixxx's EQ crossover points.
- **Generative bridges are not yet reliable** (MusicGen and Stable Audio inpainting). They are risky for live use and add little over well-placed crossfades on curated pairs.

### Gaps
- I could not read the full text of Vande Veire & De Bie (Springer returned 503). The listening-test protocol and numbers beyond the abstract are unverified; parameters above come from the code.
- Bittner et al. 2017: full text not retrieved (the ISMIR 2017 site and archives.ismir.net PDF links failed), so its cue detector and crossfade parameters are unverified.
- DJustify: the repository github.com/ddman1101/DJustify returns HTTP 200 (public). I did not inspect its contents, and I found no published version beyond the arXiv preprint.
- No 2023–2026 peer-reviewed diffusion-based *DJ transition* paper was found. Activity is mostly preprints and student projects.
- I found no follow-up to DJtransGAN that learns cue points jointly with curves.

---

## 3. Professional DJ technique (mainly EDM and house)

### Takeaway
Practitioner consensus:
- Align phrases, not just beats. Mix the incoming intro over the outgoing outro, starting both on phrase boundaries (8-bar phrases of 32 beats).
- Never let two basslines or kicks play at full level together: do a bass swap on a phrase or half-phrase boundary.
- Use filters and echo for exits and tension.
- Move keys in small steps on the Camelot wheel.
- Change energy gradually across a set.

Practitioner tempo limits (keylock artifacts above about 4–6%; vocals degrade above about 6–8%) agree with Kim et al.'s finding that 86% of real stretches are under 5%.

### Cited Findings
**Phrasing:**
- Digital DJ Tips states that a bar is 4 beats and a phrase is 8 bars ([Digital DJ Tips, five transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)).
- Audible changes in dance tracks typically occur every 32 beats, so DJ TechTools sets its phrase counter to 8 bars per phrase ([DJ TechTools on phrasing](https://djtechtools.com/2014/11/16/how-to-dj-101-why-you-must-understand-phrasing/)). A search summary also said hip-hop and pop often use shorter phrasing, but I could not confirm that on the page.
- Start the incoming track's first beat at a phrase start, and start the mix at the beginning of a phrase in the playing track ([Native Instruments phrase mixing](https://blog.native-instruments.com/phrase-mixing/); search summary).
- EDM cues cluster at multiples of 8 and 16 bars, and 16-bar phrases dominate in EDM-CUE ([arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)).

**Basic beatmix** ([Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)):
- Cue on beat 1 of the incoming track's first phrase.
- Start it at the start of a phrase of the outgoing track.
- Bring it in gradually, with the EQs at 12 o'clock and the crossfader centred.
- It works best with similar genres.

**Bass swap** ([Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)):
- The incoming bass EQ starts cut.
- **4 bars into an 8-bar transition**, cut the outgoing bass and restore the incoming bass at the same moment.
- Two kicks or basslines together "sound worse, not better."
- It is the most commonly used mix.

**Where to mix in dance tracks** ([Digital DJ Tips, where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)):
- Once the first section, breakdown, build and drop have played, you can usually mix out, because the second half largely repeats.
- A beatmix almost always works if one of the two tracks is drums-only at that point.
- Finish the blend before a bassline, vocal or melody enters.

**Echo-out** ([Digital DJ Tips, echo out at any BPM](https://www.digitaldjtips.com/echo-out-any-bpm/)):
- Set the echo to **1 beat** with high feedback.
- Tap the *incoming* track's BPM into the FX unit so the repeats match the new tempo.
- At the exit point, trigger the echo and cut the old track.
- Let **4 repeats** play and start the new track on the **5th**: one bar of echo alone. With a faster echo, wait 8 repeats and come in on the 9th.
- Use it when BPMs differ; their example goes from about 149 to 117 BPM.
- Digital DJ Tips also warns that echo-out is overused and that you lose control once it is triggered ([Digital DJ Tips, stop using echo out](https://www.digitaldjtips.com/?p=2797993); search summary).

**Filter and FX** (practitioner guidance, from search summaries):
- A high-pass filter strips the bass, and small-room reverb pushes the track back ([DJ TechTools, effects for transitions](https://djtechtools.com/2014/05/25/how-to-use-effects-for-transitions-in-traktor/)).
- A filter LFO with a one- or two-bar sweep combined with a 1/4- or 1/2-note gater adds motion ([DJ TechTools](https://djtechtools.com/2014/05/25/how-to-use-effects-for-transitions-in-traktor/)).
- A high-pass sweep over a few bars builds tension; reset it on the drop ([DJ Class](https://djclass.net/learn/filters-and-fx)).
- Loop rolls that get progressively shorter into a drop, such as 1/4 beat then shorter ([Thomann](https://www.thomann.de/blog/en/inspire/dj-effects-chasing-the-dramatic-drop/)).
- Use restraint: one filter sweep into a drop may be enough (paraphrase from a search summary of [DJ Class](https://djclass.net/learn/filters-and-fx)).
- DJtransGAN listeners praised high-pass use when mixing vocals over instrumental material ([arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)).

**Loops:** Adjust a loop's out point, then exit the loop so the track drops into a familiar section. DJ TechTools uses this as a BPM transition trick ([DJ TechTools](https://djtechtools.com/2015/04/05/bpm-transition-trick-using-loop-out-move/); search summary).

**Double drop:**
- auto-dj aligns the drops of both tracks, with a 16-bar fade-in and a 32-bar fade-out.
- It never chains two double drops; at most 30% follow a relaxed transition.
- [tracklister.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/tracklister.py)

**Harmonic mixing on the Camelot wheel:**
- **Mixed In Key's harmonic mixing guide** ([guide](https://mixedinkey.com/harmonic-mixing-guide/)):
  - Compatible moves: same key; ±1 number with the same letter (8A to 7A or 9A); same number, switching A and B (relative major/minor, 8A to 8B).
  - Circling around the wheel keeps sets "fresh and dynamic."
  - Large jumps such as 3A to 9A should be used "with extreme caution."
- **Energy boost** ([Mixed In Key energy boost tutorial](https://mixedinkey.com/?p=188); [DJ TechTools, advanced key mixing](https://djtechtools.com/2013/12/20/advanced-key-mixing-techniques-for-djs/); search summaries):
  - +7 on the Camelot wheel is one semitone up. +2 is two semitones up, and is described as "a bit safer" than +1 semitone.
  - Use it in short transitions, because it is more likely to clash in long overlaps.
- **Psychoacoustic alternative:** "Psychoacoustic Approaches for Harmonic Music Mixing" (Applied Sciences 6(5):123, 2016) replaced key-circle matching with a psychoacoustic consonance measure for choosing pitch shifts. Per a search summary of its abstract, listeners preferred its most consonant alignments over those suggested by a commercial DJ-mixing system ([MDPI](https://www.mdpi.com/2076-3417/6/5/123)).
- **Real practice:** DJs rarely pitch-shift. Only 2.5% of tracks are transposed, mostly by ±1 semitone ([arXiv 2008.10267](https://arxiv.org/abs/2008.10267)).

**Tempo limits:**
- **Data:**
  - 86.1% of real stretches are under 5%, 94.5% under 10% ([arXiv 2008.10267](https://arxiv.org/abs/2008.10267)).
  - Mosaikbox caps changes at ±8% ([TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)).
  - DJtransGAN pairs differ by at most 5 BPM ([arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)).
  - DJ AI allows ±2 BPM ([DJ AI](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf)).
- **Practitioner rules of thumb:**
  - Keylock artifacts traditionally appear beyond about 5% ([DJ TechTools keylock comparison](https://djtechtools.com/2014/03/16/keylock-in-dj-softwares-compared-serato-dj-traktor-pro-virtual-dj/); search summary).
  - Forum advice ranges from ±4% to ±6% ([DJ TechTools forum](https://forum.djtechtools.com/t/tempo-adjust-with-keylock-on/54201)).
  - Techno and minimal show metallic artifacts more easily (forum anecdote, same search).
  - NaJade (a Bangkok club and wedding DJ) says vocals degrade past about 6–8% even with Master Tempo on, and recommends keeping vocals within ±4–6% ([djnajade.com](https://djnajade.com/how-to-mix-different-bpms/)).

**Different BPMs (NaJade, practitioner)** ([djnajade.com](https://djnajade.com/how-to-mix-different-bpms/)):

| BPM gap | Technique |
|---|---|
| 0–6 BPM | Normal blend |
| 6–12 BPM | Gradual pitch ride over 8–16 bars, ideally in a breakdown or a percussion-only outro |
| 12–20 BPM | Acapella bridge, drum-loop bridge (loop 4 bars of kick and percussion, run it solo 4 bars while nudging tempo, then bring in B), or stem swap |
| Over 20 BPM | Halftime/double-time switch (64↔128, 70↔140, 85↔170, 87↔174) or a hard cut on beat 1 |

**Energy management:**
- Mixed In Key rates tracks for energy on a 1–10 scale and advises moving one level at a time ([Mixed In Key, control energy](https://mixedinkey.com/book/control-the-energy-level-of-your-dj-sets/)).
- Don't open a club set at level 9 ([Mixed In Key](https://mixedinkey.com/book/control-the-energy-level-of-your-dj-sets/); search summary).
- **Third-party guides** (rules of thumb, vendor or blog sources):
  - Level 7 builds, level 8 is the peak, and dips to 6 give rest ([mp3poolonline](https://www.mp3poolonline.com/blog/?p=10754)).
  - In a 90-minute set, the peak falls at about 55–70 minutes ([Mixgraph](https://www.mixgraph.io/learn/energy-flow-guide)).
- **Research:**
  - DJustify orders sets along a valence–arousal arc (opening, build, close) under tempo and key gates. That improved story coherence by about 1.9 points ([PDF](https://arxiv.org/pdf/2610.33434)).
  - Mosaikbox found no benefit from mood context ([TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)).

**Vocal clashes:**
- Mosaikbox attenuates the current song's vocals when vocals overlap for more than 2 s ([TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)).
- DJustify shortens the overlap or switches to a cut when vocals collide ([PDF](https://arxiv.org/pdf/2610.33434)).
- Vande Veire & De Bie include vocal-clash detection, as described by DJustify ([PDF](https://arxiv.org/pdf/2610.33434)).
- DJtransGAN listeners found fast vocal-to-vocal transitions especially unpleasant ([arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)).

**Other cut-style moves:**
- End-to-end: let track A finish, then start B on its next phrase's 1 ([Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)).
- Fade-out timed so A is silent exactly when B starts on a phrase's beat 1 ([Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)).
- Stop/start: stop A dead and start B on a phrase change with a recognisable or dramatic opening ([Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)).

### Inferences
- **Default stretch budget:** at most ±5% (±4% when either track has prominent vocals), with a hard ceiling of ±8%. Beyond that, switch technique: tempo ride in a breakdown, echo-out, halftime, or cut.
- **Default key policy:** allow same key, ±1 and relative A/B. Allow +2 or +7 only for short or cut transitions. Use key shift (±1 semitone) as a rare fallback.
- **Make the bass swap the core EQ primitive:** one hard swap on a bar boundary, at the half-phrase (bar 4 of 8) or at the crossover.
- **Highs:** Swapping highs slightly before or with the bass (auto-dj, Mosaikbox) reduces hi-hat clutter.

### Gaps
- I did not retrieve dedicated DJ TechTools or Pioneer DJ pages on double-drop technique, or on echo-out beat divisions other than 1 beat.
- There is no authoritative, research-backed number for the keylock artifact threshold. Figures come from forums and single articles, and depend on the algorithm. Mixxx's own keylock engines (Rubber Band and SoundTouch) were not evaluated here.
- Energy-curve numbers (peak at about 60–75% of set length) come from vendor and blog sources, not research.

---

## 4. Transitions for non-electronic music (pop, hip-hop, Bollywood, Punjabi/Bhangra, wedding and open format)

### Takeaway
Pop and open-format DJs use **shorter transitions and more cuts**. They:
- Let songs reach their chorus or hook before leaving.
- Start incoming tracks "on the one."
- Use echo, filter or brake exits, and DJ edits with intros and outros.
- Lean on halftime (2:1) tempo relationships.

Vocal-rich pop is where fixed EDM rules break. The only rigorous study (DJustify, 2026) shows that vocal-aware, phrase-anchored cue selection is the main quality driver. Bollywood and Bhangra guidance comes from practitioners and vendors only. None of the research I found covers Bollywood or Bhangra transitions, though I did not run a dedicated academic search for them.

### Cited Findings
**Research on pop:**
- Fixed EDM rules fail on pop because pop has variable functional structure, dense vocals and diverse styles ([DJustify PDF](https://arxiv.org/pdf/2610.33434)).
- Cue anchors are phrase ends, section boundaries, harmonic restarts and low-frequency onsets.
- Techniques span blend moves ("chorus riding over an outgoing outro") to cut moves (echo, brake, backspin, filter).
- Repair rules: never cut mid-phrase; don't enter while still in B's intro, but re-cue to the verse or chorus; shorten or cut when vocals collide.
- Lyric-hook landing points inform cue placement within a set.
- [DJustify PDF](https://arxiv.org/pdf/2610.33434)
- CUE-DETR's authors expect mobile and scratch DJs to cue around vocals and pickups rather than phrase downbeats ([arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)).
- Mosaikbox describes a lyric-based transition: repeat a phrase of song A, then bring in song B on a similar vocal phrase ([TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)).

**Practitioner guidance on pop and hip-hop** ([Digital DJ Tips, where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/)):
- It "wouldn't make sense to mix out of a pop song before it's even hit the chorus."
- Don't cut before the vocal starts.
- Play roughly 2.5-minute radio pop to the end.
- Let famous moments land before mixing out.
- A fade lowers A by about two-thirds over a few seconds, then B comes in.
- For echo or reverb exits, start B before the tail fades.
- The "cheat" is DJ edits: short edits, intro/outro edits, and acapella-first edits.

**Shorter mixes and cuts:**
- Hip-hop, pop, rock and funk often have no long beat-only sections, so use end-to-end mixes or cuts ([Digital DJ Tips, five transitions](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/)).
- "Hip hop, drum'n'bass, open format and urban DJs tend to use shorter mixes, cut in tracks 'on the one' (the downbeat)", while techno and house DJs prefer smooth blends ([Native Instruments, DJ transitions](https://www.native-instruments.com/blogs/blog/dj-transitions), verified on the page).
- **Hard swap:** instantly cut one track and start the other at the same moment. It is useful after a long build-up to hard-drop the next track ([dj.studio, basic transitions](https://dj.studio/blog/basic-transition-techniques), verified on the page).
- **Cut on beat 1:** stop track A cleanly on beat 4 of a bar and start track B on beat 1 of a recognisable intro, at an exact phrase downbeat ([djnajade.com](https://djnajade.com/how-to-mix-different-bpms/)).

**Open format:** A set should move between genres with a clear through-line, bridging genres so the set tells a story (paraphrase from a search summary of the [Mixcloud DJ88 interview](https://www.mixcloud.com/blog/2025/11/14/how-to-master-open-format-dj-sets-with-dj88)).

**Bollywood and Bhangra** (vendor and practitioner sources):
- **Lunarkal** ([edit guide](https://lunarkal.com/bollywood-dj-edits-desi-weddings/)). It sells DJ edit packs; the byline is Rajalpavan, and DJ Sid is credited as a Canada-based open-format DJ.
  - **Beatgrid drift:** automatic analysis can give a usable BPM while beat markers drift off the drums in variable-tempo recordings. Check the start and end of the track, fix the grid, or use a trusted shorter section.
  - **Halftime:** 64 and 128 BPM share one pulse.
  - **Transition menu:**
    - A prepared tempo-transition edit toward the next block's BPM.
    - Halftime/double-time linking.
    - A direct cut on a clear downbeat. It is cleaner than a long blend when both tracks are dense.
    - An intro-based blend with controlled low end and a low-end swap near a phrase change.
    - Short thematic blocks joined by one flexible bridge track.
    - A prepared exit (loop, instrumental, follow-up track) for every special moment.
  - **Mark per track:** vocal entry, hook, performance start and a safe exit.
  - **Energy scale:** 1 (background), 3 (steady floor), 5 (reserved peaks).
  - **Dhol:** dhol-led selections and strong downbeats for the Baraat.
- **Other wedding DJ sources** (search summaries of DJ business pages):
  - Keep Baraat segues within about 10 BPM, for example 124–128 BPM blends. A sudden mid-phrase jump from 90 to 130 BPM breaks energy ([sitarrajib.com](https://sitarrajib.com/uncategorized/baraat-music-ideas/)).
  - Use "bridge" tracks matched in BPM and key to link Bhangra and hip-hop ([dnaeventsusa.com](https://dnaeventsusa.com/bollywood-and-hip-hop-wedding-dj-the-art-of-the-multicultural-mix/)).
  - Don't abruptly change track mid-song into a different BPM ([DJ KP](https://www.dj-kp.com/blog/2019/10/13/pointofview)).
  - Garba and raas have their own rhythmic structure. The three-step garba pattern is not interchangeable with bhangra, and the wrong tempo clears the floor ([weddingdjfinder](https://weddingdjfinder.com/blog/south-asian-wedding-dj-guide), verified on the page).
  - A typical crowd pattern is Bhangra early in the evening, then hip-hop and EDM later ([DJ KP](https://www.dj-kp.com/blog/2019/10/13/pointofview)).

### Inferences
- For a Bollywood/Punjabi/pop AI DJ, the transition mix should lean toward short overlaps (1–4 bars or less), cuts on the 1, echo or filter exits, and tempo bridges. Long 16–32 bar blends should be reserved for tracks with beat-only intros or outros, such as DJ edits and remixes.
- **Mixability depends on structure analysis.** Chorus or hook detection, vocal-activity detection and phrase-end detection are essential. An all-in-one structure analyser of the kind DJustify uses ([Kim & Nam, WASPAA 2023](https://github.com/mir-aidj/all-in-one)) plus a vocal-activity detector could supply these.
- **Bollywood and older Punjabi recordings with tempo drift** need either per-segment beat grids or a strategy limited to cuts and echo-outs. A long blend on a drifting grid will flam.
- Halftime linking is recommended for this repertoire (see Lunarkal above), so the BPM-compatibility check should also test 2:1 and 1:2 ratios.

### Gaps
- My searches for Bollywood, Bhangra and Punjabi targeted practitioner tips; I ran no dedicated academic-literature search, and none of the research papers found covers this repertoire. Typical BPM ranges per sub-genre were not found in a reliable source.
- No quantitative data on transition length in real pop or open-format mixes, because real-mix analyses are EDM-dominated.
- Dhol-specific mixing technique beyond "strong downbeats" was not found.

---

## 5. How to evaluate an AI DJ, objectively and subjectively

### Takeaway
I found **no standard objective benchmark** for DJ transitions. Published systems are validated mainly by blind listening tests (MOS on 1–5 or 1–10 scales, paired permutation or Wilcoxon tests) against these baselines:
- A plain sum.
- A linear or Spotify-style crossfade.
- Prior systems such as Mosaikbox and AutoMashUpper.
- A human DJ upper bound.

Listener DJ experience changes ratings and must be stratified. Objective proxies used so far are weak: chroma cosine distance, DTW distance, renderability and diversity counts.

### Cited Findings
- **DJtransGAN:**
  - Ratings: 5-point Preference and Smoothness, 3-point Melodious.
  - Participants had to locate the transition timestamp; attention and consistency checks excluded 52 of 188.
  - Wilcoxon signed-rank tests were used, with Cronbach's α = 0.799.
  - Experienced DJs rated lower and were swayed by genre taste.
  - Free-text comments were analysed.
  - [arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)
- **DJustify:**
  - Two blind tests: a transition test on fixed pairs (N = 103, 28 with DJ experience) and a set test (N = 99) rating story coherence and transition quality separately.
  - Ratings on 1–10 MOS with 95% bootstrap CIs; paired permutation tests with Holm correction.
  - Baselines: a human DJ, Mosaikbox, a crossfade, and a controlled cue-source ablation.
  - All stimuli loudness-normalised.
  - Objective metrics: **renderability** (plans executable without violating timing or effect windows) and **output diversity** (distinct transitions per 10 samples).
  - [PDF](https://arxiv.org/pdf/2610.33434)
- **Mosaikbox:**
  - Web listening test with 30 participants, stratified by musical background.
  - Rated per-transition quality and Song-Pair Compatibility (timbre, harmony, rhythm, mixability).
  - [TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)
- **DJ AI:**
  - Chroma cosine distance and chroma DTW distance between transition segments, compared with a 15 s crossfade.
  - It rejected Mel-cepstral distortion as ignoring rhythm and harmony, and FAD as biased because MERT drives selection.
  - [DJ AI PDF](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf)
- **Vande Veire & De Bie:**
  - MIR annotation accuracy: 91% of songs fully correct for tempo, beats, downbeats and structure.
  - A listening test with 18 genre fans.
  - [Springer](https://link.springer.com/article/10.1186/s13636-018-0134-8)
- **Cue estimation:** precision, recall and F1 at a one-beat tolerance against DJ-annotated cues, plus cosine similarity of predicted vs true cue distributions quantised to bars ([arXiv 2407.06823](https://arxiv.org/html/2407.06823v1)).
- **Mix reverse-engineering:**
  - Kim et al. use boundary hit rate at 15/30/60 s tolerances ([arXiv 2008.10267](https://arxiv.org/abs/2008.10267)).
  - Mix reconstruction MAE is used for gain estimation ([DAFx 2022](https://mac.kaist.ac.kr/pubs/KimYangNam-dafx2022.pdf)).
- **Template from related generation work:** madmom beat-F1 for rhythmic alignment, FAD for audio quality, then a 24-person listening study validating the metrics with Wilcoxon and Bonferroni ([arXiv 2510.22105](https://arxiv.org/pdf/2510.22105); search summary).
- **Psychoacoustic consonance** has been validated by listening tests as a harmonic-compatibility measure ([MDPI, Applied Sciences 2016](https://www.mdpi.com/2076-3417/6/5/123); search summary).

### Inferences
**Proposed metric set (synthesis, not from any one source):**
- *Beat/phrase alignment:*
  - Downbeat-offset error between decks during overlap, in milliseconds. Re-run beat tracking on the rendered mix.
  - Percentage of transitions starting and ending on phrase boundaries (8- or 16-bar grid).
- *Harmonic:*
  - Key-clash rate: percentage of overlaps outside the Camelot same, ±1 or A/B relationship.
  - Optionally, a consonance score over the overlap.
- *Vocal:* vocal-overlap seconds per transition (Mosaikbox's 2 s threshold), and the count of mid-phrase vocal cuts.
- *Loudness continuity:*
  - Short-term LUFS trajectory across the transition. Flag dips (an "energy hole") or bumps beyond a few LU.
  - Integrated loudness per track matched to a target (Mosaikbox uses −14 LUFS).
- *Tempo:* percentage of tracks stretched beyond 5% and 8%.
- *Set level:* energy-curve smoothness (level changes of 1 or less per step), repetition of keys and artists, and renderability.

**Subjective protocol (synthesis):**
- Blind MOS against a crossfade baseline, a human DJ and an ablation.
- Stratify listeners by DJ experience.
- Use fixed pairs to isolate transition quality from track selection.
- Rate set coherence separately.

### Gaps
- No published, validated objective metric for DJ transition quality. No published research on loudness-continuity metrics for DJ mixes.
- No evaluation of any AI DJ on Bollywood or Punjabi repertoire, or with wedding or party audiences.

---

## 6. Rule sets and heuristics to encode as parameterised transition templates

### Takeaway
A small library of templates covers the techniques found in these sources:
- Phrase-aligned blends (rolling, relaxed, double drop, 8-bar bass swap).
- Cut-type moves (cut on the 1, echo-out, filter exit, end-to-end or fade).
- Tempo bridges (tempo ride, drum-loop bridge, halftime, acapella bridge).

Template selection should be driven by tempo gap, key relationship, vocal activity and structure. A DJustify-style validator should check every plan for phrase alignment, vocal collision, energy holes, and loudness and stretch limits.

### Cited Findings

**Phrase-aligned blends**

| Template | Use when | Length | Fader, EQ and FX automation | Cue rule | Abort or repair | Source |
|---|---|---|---|---|---|---|
| Rolling blend | EDM, compatible key and tempo | 16 bars in + 16 bars out | Incoming volume 0 → 0.2 (bar 1) → 0.8 (P/2) → 1 (P+1), on a square-root curve. At crossover P, a hard bass swap within 1 bar (out low cut, in low restored). Highs: in from kill to −20 dB at P, full at P+1; out to −20 dB at P+1, killed by mid fade-out. Out volume 0.8 then to 0 at the end | Crossover 33 bars before A's high-to-low energy boundary; fade-in starts up to 16 bars earlier; B cued 1 bar before its low-to-high boundary | — | [auto-dj code](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/songtransitions.py) |
| Relaxed blend | Calmer sections | 16 + 16 bars | Both low and high go to about −18 dB on both decks at P, then the outgoing low and high are killed by mid fade-out. Incoming volume reaches 0.7 at P/2 and 1 at P | — | — | [auto-dj code](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/songtransitions.py) |
| Double drop | Both tracks have drops; high energy | 16 bars in, 32 bars out | Rolling-style profile, with the drops aligned | Switch 1 bar before both songs' low-to-high (drop) boundaries | Never two in a row | [tracklister.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/tracklister.py) |
| 8-bar bass swap | General EDM and house | 8 bars | EQs at 12 o'clock; incoming low cut; swap lows at bar 4 | Both tracks on phrase starts | — | [Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/) |
| Mosaikbox 16-downbeat | EDM | 16 downbeats | Bass swap plus high swap. Reduce mids of A when timbre similarity < 0.95. Use a softer bass cut when rhythm similarity ≥ 0.95. Attenuate A's vocals when vocal overlap exceeds 2 s | 8 downbeats before A's excerpt end, 8 after | — | [TU Wien PDF](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf) |

The Mosaikbox template also sets −14 LUFS loudness and a ±8% tempo cap.

**Cut and exit moves**

| Template | Use when | Automation | Source |
|---|---|---|---|
| Echo-out | Different BPMs; exit point | Echo at 1 beat, high feedback, synced to the incoming BPM. Trigger it and cut A; B enters on the 5th repeat (1 bar of echo alone), or the 9th repeat with a faster echo | [Digital DJ Tips](https://www.digitaldjtips.com/echo-out-any-bpm/) |
| Hard cut on the 1 | Pop, hip-hop, dense tracks, BPM gap > 20 | A stops on beat 4; B starts on beat 1 of a recognisable intro at a phrase downbeat | [djnajade.com](https://djnajade.com/how-to-mix-different-bpms/); [Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/) |
| End-to-end / fade | Pop and radio edits | A plays to its end, or fades to silence timed to B's phrase beat 1 | [Digital DJ Tips](https://www.digitaldjtips.com/the-only-five-dj-transitions-youll-ever-need/) |
| Quick fade (pop) | Pop | Lower A by about two-thirds over a few seconds, then bring in B | [Digital DJ Tips, where to transition](https://www.digitaldjtips.com/how-pro-djs-know-where-to-transition-plus-a-big-cheat/) |

**Tempo bridges** ([djnajade.com](https://djnajade.com/how-to-mix-different-bpms/))

| Template | Use when | Steps |
|---|---|---|
| Tempo ride | BPM gap of 6–12 | Walk the tempo over 8–16 bars, during a breakdown or percussion-only outro |
| Drum-loop bridge | BPM gap of 12–20 | Loop 4 bars of A's drums, play them solo for 4 bars while nudging the tempo, bring in B |
| Halftime switch | 2:1 tempo ratios | No stretch needed; B's snare pattern sets the new feel |
| Acapella bridge | Stems available | Mute A's drums and bass, reset the tempo under A's vocal, drop B on beat 1 |

**Selection and gating rules from systems:**
- **DJtransGAN pairing:** BPM difference of 5 or less, key difference of 2 semitones or less, and segments over 30 bars ([arXiv 2110.06525](https://arxiv.org/pdf/2110.06525)).
- **DJ AI:** Camelot same or adjacent; ±2 BPM; energy rising by no more than 0.2 RMS units ([DJ AI](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf)).
- **auto-dj:** at most 6 consecutive songs in the same key; key-proximal candidate pool of 15 or more ([tracklister.py](https://raw.githubusercontent.com/lenvdv/auto-dj/master/Application/tracklister.py)).
- **Mixed In Key:** move one energy level at a time ([Mixed In Key](https://mixedinkey.com/book/control-the-energy-level-of-your-dj-sets/)).

**Validator gates and repairs (DJustify Table 1)** ([PDF](https://arxiv.org/pdf/2610.33434)):
- Mid-phrase cut: move the cue to the phrase end.
- Vocal collision: shorten the overlap or cut.
- Silent gap or energy hole: change the length or technique.
- Early exit or late entry: move the cue.
- Entry still in B's intro: re-cue to the verse or chorus.
- Valence–arousal mismatch: re-select B.

**Cue-anchor candidates:**
- Phrase ends, section boundaries, harmonic restarts and low-frequency onsets ([DJustify PDF](https://arxiv.org/pdf/2610.33434)).
- Segment boundaries quantised to downbeats. Avoid odd downbeat counts such as 7, 9, 15 and 17 ([Mosaikbox](https://repositum.tuwien.at/bitstream/20.500.12708/212628/1/Sowula-2024-Mosaikbox%20Improving%20Fully%20Automatic%20DJ%20Mixing%20Through%20Rule-ba...-vor.pdf)).
- Multiples of 8 and 16 bars ([CUE-DETR](https://arxiv.org/html/2407.06823v1)).

### Inferences
These are synthesised defaults for Mixxx. None is directly from a single source, and all need tuning by ear.

**Template choice, as a decision table:**

| Condition | Choose |
|---|---|
| BPM ratio near 2:1 | Halftime template |
| Stretch needed > 8% | Echo-out or hard cut |
| Stretch 5–8%, or vocal track with stretch > 4% | Tempo ride inside a breakdown or drum-only section, or a cut |
| Key not compatible (not same, ±1 or A/B) | Short overlap (≤ 1–2 bars), echo-out or filter exit; or ±1 semitone key shift, rarely |
| Vocals active in both tracks across the planned overlap | Cut on a phrase end, or echo-out; or a short overlap that ends before B's vocal entry |
| EDM with beat-only intro and outro | 16- or 32-bar rolling blend with a bass swap at the crossover (default P = L/2 on a phrase line) |
| Pop or Bollywood track with no beat-only intro | Let A pass its last chorus or hook, then cut or quick fade on A's phrase end into B's first strong downbeat, or into B's chorus when B's intro is weak |

**EQ automation on Mixxx's 3-band EQ:**
- Hold the incoming low fully cut during the first half of the overlap.
- Swap lows within one beat on a bar line at the crossover.
- Bring the incoming highs up gradually from around 1/4 of the overlap.
- Pull the outgoing highs down after the crossover.
- Optionally dip the outgoing mids about 6–12 dB when timbres clash, following Mosaikbox's mid-reduction rule. **The dB figure is my assumption.**
- auto-dj's −18, −20 and −52 dB levels are a reference. Mixxx's EQ range and kill behaviour need checking against its docs.

**Filter exit (synthesis):** sweep the outgoing deck's high-pass filter over 4–8 bars while fading it, end on a phrase line, then reset the filter.

**Loop extension (synthesis):** when A's outro is shorter than the planned overlap, loop A's last clean 4 or 8 bars (beat-only material) until the overlap completes. This is consistent with practitioner loop use, but **I found no source giving a specific rule.**

**Validator (synthesis):**
- Run DJustify-style gates on the planned overlap, using precomputed vocal activity and an energy envelope.
- Add Mosaikbox's 2 s vocal-overlap threshold, a phrase-grid check, and the tempo and key gates above.
- A planner (LLM or search) proposes; the validator accepts or repairs.

### Gaps
- No published mapping of these templates onto Mixxx-specific control values (EQ knob scale, filter knob range, echo parameters). That needs Mixxx documentation and listening.
- No research-derived "ideal" crossover position or curve shapes for pop. DJustify does not publish its technique parameters (lengths, effect settings) in the paper.
- The loop-extension and filter-exit timings above are synthesis without a primary source.
