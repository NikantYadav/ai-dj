# Track Selection, Set Sequencing, and Real-Time Agent Architecture for an AI DJ (Mixxx)

Source-quality note: items marked **[abstract/search summary only]** came from search snippets or abstract pages, not a full read. Everything else was fetched and read directly. Architecture designs under "Inferences" are my own synthesis from the cited facts. No source presents them.

---

## 1. Track-compatibility scoring: BPM, key, energy, style/embedding, vocals, language, era, and compatibility learned from real DJ mixes

### Takeaway
In practice, compatibility scorers are hand-built pairwise functions, mostly Camelot key distance and BPM delta (with half/double-time checks), combined multiplicatively so that one zero vetoes the pair. Compatibility learned from real DJ mixes is still immature. The largest public analysis covers about 1.5k mixes, mostly House/Trance, and a 2025 survey says no public mix-plus-audio corpus exists. For a multi-genre Bollywood/Punjabi library, plan on a hand-tuned scorer that you calibrate over time against your own logged ratings (see section 6).

### Cited Findings
**Hand-tuned pairwise scorers (open source/commercial)**
- The `setlist` tool (AndrewBarba) normalizes keys to the Camelot wheel 1A–12B, treated as circular, and scores harmonic compatibility from a lookup table of wheel distance × mode swap. Same mode: distance 0 = 1.00, 1 = 0.90, 2 = 0.45, 3 = 0.25, 4 = 0.10, 5 = 0.05, 6 = 0.00. Mode swap: 0.90, 0.55, 0.25, 0.10, 0.05, 0.02, 0.00. Upward "energy boost" moves (+2 steps, or −5/+7) on the same ring score 0.70. — [setlist README](https://github.com/AndrewBarba/setlist)
- `setlist` tempo scoring is asymmetric. A delta of 0 to +2 BPM scores 1.0. Negative deltas fall linearly to 0 over 4 BPM, and positive deltas beyond +2 fall to 0 over 7 BPM. It checks the target BPM at 1×, 2× and ½× and takes whichever is closest; a half/double match is multiplied by 0.85. — [setlist README](https://github.com/AndrewBarba/setlist)
- `setlist` combines dimensions as a geometric mean, √(harmonic × tempo), with no separate weights, so a zero in either dimension zeroes the transition. If the incoming track is an "extended" mix, its harmonic score is softened to 0.5 + 0.5 × raw. — [setlist README](https://github.com/AndrewBarba/setlist)
- DJ.Studio "Harmonize" orders only by BPM and key. It explicitly does *not* use its own analyzed "perceived energy" for ordering. A BPM/Key slider sets the priority between them. "Fuzzy" mode keeps transitions in closely related Camelot keys, while "Mood" mode allows bolder key changes. — [DJ.Studio Harmonize](https://dj.studio/harmonize)
- The Camelot wheel is a recoding of the circle of fifths used for harmonic mixing. — [Wikipedia: Harmonic mixing](https://en.wikipedia.org/wiki/Harmonic_mixing)
- For house, one DJ guide suggests looking for tracks within about ±5 BPM of the current one for beatmixing. — [Digital DJ Tips, tempo changes](https://www.digitaldjtips.com/7-insider-tips-making-exciting-tempo-changes-djing/) [search summary only]

**What real DJs actually do (empirical, from mixes)**
- Kim et al. analyzed 1,557 real mixes from 1001Tracklists: about 1,570 h, 13,728 unique tracks, 24,202 played tracks, and 20,765 transitions, with an average mix of 60.5 min and 15.5 tracks. The corpus is **mostly House and Trance**. — [djmix-analysis project page](https://mir-aidj.github.io/djmix-analysis); paper [arXiv 2008.10267](https://arxiv.org/abs/2008.10267v1)
- Tempo adjustments were small: 86.1% of tracks were changed by less than 5%, 94.5% by less than 10%, and 98.6% by less than 20%. Only 2.5% of played tracks were transposed, and 94.3% of those by one semitone, so DJs mostly keep "master tempo"/keylock on. — [djmix-analysis](https://mir-aidj.github.io/djmix-analysis)
- Transition lengths peak at multiples of 32 beats (a phrase). Cue-point agreement between DJs was 23.6% exact, 40.4% within 4 beats, 73.6% within 8 measures, and 86.2% within 16 measures, which suggests shared rules for where to mix. — [djmix-analysis](https://mir-aidj.github.io/djmix-analysis)
- Tracklists on 1001Tracklists contain user annotation errors, and tracks often appear in multiple versions. — [arXiv 2008.10267](https://arxiv.org/abs/2008.10267v1) [search summary only]
- A 2025 survey (Williams, Meehan, Lattner, Pauwels, Barthet; TIME 2025) describes DJ track selection as driven by curatorial interest, mix context, and "mixability" (tempo, rhythm, harmony). It says transition-level factors are not modelled by generic sequential recommenders. It runs **no experiments** and notes that "no such corpus is currently publicly available" (DJ mixes with audio and track labels). — [Dagstuhl LIPIcs TIME 2025](https://drops.dagstuhl.de/storage/00lipics/lipics-vol355-time2025/html/LIPIcs.TIME.2025.20/LIPIcs.TIME.2025.20.html)
- A Princeton thesis trains a CNN on 1001Tracklists mixes to predict volume/EQ control curves for transitions. This is learned *mixing*, not selection. — [Princeton thesis](https://theses-dissertations.princeton.edu/entities/publication/86237923-6f8a-4172-a6e7-d639e97d38d1) [search summary only]

**Audio-feature transition models**
- DJ-MC represents each song as 34 audio descriptors from the Million Song Dataset (tempo, loudness, pitch-class dominance, and timbre statistics), each quantized to 10 percentile bins, giving 340 binary features. Transition features pair bins of the *same* descriptor (34 × 100 = 3,400 features), so cross-descriptor interactions are not modelled. — [DJ-MC, arXiv 1401.1880](https://arxiv.org/html/1401.1880)
- Vande Veire & De Bie built an open-source end-to-end auto-DJ for Drum and Bass. It selects songs on the fly using style descriptors (computed for 513 DnB songs), and a subjective test with 18 DnB fans evaluated mix quality. — [EURASIP JASMP 2018](https://link.springer.com/article/10.1186/s13636-018-0134-8); [code](https://github.com/lenvdv/dnb-autodj-3) [search summary only; the full text could not be fetched (HTTP 503), so the details of the selection algorithm and any vocal-clash handling are unverified]
- Choi et al. (2016) propose RNNs to model track-to-track transitions in playlists. — [arXiv 1606.02096](https://arxiv.org/abs/1606.02096) [search summary only]
- A 2013 ISMIR paper found statistically significant differences between the transitions in playlists' original order and in shuffled versions, so order carries information. — [ISMIR 2013](https://archives.ismir.net/ismir2013/paper/000210.pdf) [search summary only]

### Inferences
- **Score per transition type, not as one number.** `setlist`'s veto behaviour (zero at −4 or +9 BPM; zero at Camelot distance 6) is fine for a beatmatched house set. For open-format it would block most genre jumps, and the wedding sources treat beatmatching as a "bonus" (see section 7). A better design computes `compat(A, B, technique)` for each technique: long beatmatched blend (needs |ΔBPM| ≤ ~6% after half/double check and key distance ≤ 1–2), bass-swap/short blend (looser key tolerance), echo-out/filter-out into a hard start (key and tempo nearly irrelevant), and drop-cut on a phrase boundary. The planner then picks the max-scoring (technique, score) pair.
- **Proposed feature vector per candidate pair:** ΔBPM (best of 1×/2×/½×, as a percentage); Camelot distance + mode swap; Δenergy (signed, compared with the target curve); style-embedding cosine (e.g., CLAP/MERT/Essentia embeddings; not researched here, see Gaps); vocal-overlap risk (vocal activity in A's outro × B's intro); language/genre-cluster match; era distance; artist/title repetition penalties; and phrase-alignability (both tracks have a clean 16/32-beat intro/outro). Combine with a weighted log-linear score (so weights are learnable later; see section 6), with hard vetoes only for safety rules such as "same song" or "artist played in the last N tracks".
- **Keylock should be on by default.** The 2.5% transposition statistic suggests key-shifting is not worth building early.
- Mix on 32-beat (phrase) boundaries by default. This matches the empirical peak in transition length.

### Gaps
- I found no public model trained on DJ-mix transitions that outputs a *next-track compatibility* score and covers non-EDM genres. All learned-compatibility evidence is House/Trance/DnB.
- No source validated weights for combining BPM, key, energy, and style. Every system found uses hand-tuned or unweighted combinations.
- I found no sources on language or era as explicit compatibility features, nor on detecting vocal overlap for transition scoring.
- Audio-embedding models for style similarity (CLAP, MERT, Essentia, etc.) were out of scope for my searches. Another researcher may cover them.
- I could not read the Bittner et al. ISMIR 2017 paper "Automatic Playlist Sequencing and Transitions" (Spotify-affiliated authors). It exists in the [dblp record](https://dblp1.uni-trier.de/rec/conf/ismir/BittnerGHHJMM17.html), but its method is unknown to me. A related Spotify patent describes finding desirable transition points between track pairs ([patent 10803118](https://patents.justia.com/patent/10803118)) [search summary only].

---

## 2. Set ordering as optimization: TSP/graph, energy curves, beam search, DP, simulated annealing, RL (DJ-MC), sequence models, LLM planning

### Takeaway
Whole-set ordering is a TSP-like (path, not cycle) problem with side objectives. It is solved in practice by greedy construction plus local search (simulated annealing with 2-opt and swap moves) or by receding-horizon search. DJ-MC, the best-known RL approach, plans by sampling random trajectories and replans after every song. None of the shipping tools found optimizes for an energy-curve target, so that objective must be added explicitly.

### Cited Findings
- Pohle, Pampalk & Widmer (DAFx 2005) cast playlist ordering as a Traveling Salesman Problem with timbral-similarity distances, producing a circular order. They evaluated runtime, route length, and genre-distribution entropy. — [DAFx archive](https://dafx.de/paper-archive/details/-3ycOXFs0-fhZK8sNxoqCQ); [JKU](https://research.jku.at/en/publications/generating-similarity-based-playlists-using-traveling-salesman-al/) [search summary only]
- Schnitzer et al. (MUM 2007) first cluster artists using Last.fm data, which avoids solving a TSP on the full collection. — [MUM 2007 PDF](https://www.cp.jku.at/research/papers/schnitzer_etal_MUM_2007.pdf) [search summary only]
- `setlist` builds a greedy initial order (a weighted-random start biased toward low BPM, then the best next track at each step). It then refines with simulated annealing using these moves: 25% swap, 25% single relocate, 35% 2-opt segment reversal, and 15% block relocate (2–4 tracks). Regressions are accepted with probability exp(Δ/T), and T cools geometrically from 0.5 to 0.001. There are 3 restarts, a budget of max(200000, n² × 6000) iterations, and incremental move scoring. A `--drop-below` option removes endpoints of the worst transitions. It does **no** energy-curve targeting. — [setlist README](https://github.com/AndrewBarba/setlist)
- DJ.Studio Harmonize scores many candidate orders and returns the one with the most strong matches. It supports locking the first and last tracks and keeping locked tracks and transitions across re-runs. A "Solve" button suggests library tracks to bridge a transition with no harmonic match. — [DJ.Studio Harmonize](https://dj.studio/harmonize)
- A 2024 operations-research paper formulates playlist generation under harmonic rules as a mixed-integer model, solved with a greedy heuristic, that also weighs popularity, tempo changes, and duration. — [DergiPark PDF](https://dergipark.org.tr/en/download/article-file/3522145) [search summary only]
- An older project, IntelliDJ, reorders Spotify playlists with a genetic algorithm. — [IntelliDJ README](https://github.com/OhmGeek/IntelliDJ/blob/master/README.md) [search summary only]
- **DJ-MC (Liebman, Saar-Tsechansky, Stone; AAMAS 2015, extended in MISQ 2019):**
  - **Formulation.** An episodic MDP: the state is the ordered history, the action is the next song, transitions are deterministic, and the reward R(s, a) = song reward + transition reward is learned per listener. Transition reward sums over earlier songs weighted by 1/i², a memory-decay model.
  - **Planning.** Restrict candidates to the top 50% by song reward, sample random trajectories of length q (horizon 10, 100 trajectories), score each by summed reward, play only the first song, and replan every step. The paper calls this tree search/MCTS, but it is random rollouts with no tree statistics.
  - **Results.** In a human study (47 graduate students, 25 exploration songs then 25 exploitation songs, 60 s per song with crossfade), DJ-MC had significantly higher *transition* reward than a greedy song-only agent (p < 0.01), while song rewards were comparable.
  - **Limitations.** Baselines were weak (random and greedy), and transitions were modelled only within the same descriptor.
  - Sources: [arXiv 1401.1880](https://arxiv.org/html/1401.1880); [Stone publication page](https://www.cs.utexas.edu/~pstone/Papers/bib2html/b2hd-AAMAS2015-eladlieb.html); [MISQ 2019 PDF](https://www.cs.utexas.edu/~pstone/Papers/bib2html-links/MISQ2019-eladlieb.pdf)
- The 2025 TIME survey notes that sequencing depends on long-term goals, such as lowering energy after several high-tempo tracks. It says existing sequential recommenders do not pursue such long-term DJ goals, and that it is unclear how to encourage that behaviour in training. — [Dagstuhl TIME 2025](https://drops.dagstuhl.de/storage/00lipics/lipics-vol355-time2025/html/LIPIcs.TIME.2025.20/LIPIcs.TIME.2025.20.html)
- Gabbolini & Bridge move ordering away from pure similarity: "Dave" generates interesting textual song-to-song *segues* (UMAP 2021 best student paper), and "Play It Again, Sam!" (RecSys 2021) builds "tours" in which songs alternate with segues. In a 2022 user study, participants preferred a Greedy tour construction and said that song arrangement matters as much as segue interest. — [arXiv 2105.14909](https://arxiv.org/abs/2105.14909v1); [UCC record](https://research.ucc.ie/en/publications/generating-interesting-song-to-song-segues-with-dave/); [Gabbolini research page](https://giovannigabbolini.github.io/research) [search summary only]
- **Playlist continuation at scale (RecSys Challenge 2018, Spotify Million Playlist Dataset).** The 1st-place solution (Layer6) was two-stage. WRMF retrieves 20K candidate songs per playlist, then CNN, item-item, and user-user models re-rank them. — [Layer6 project page](https://www.cs.toronto.edu/~cheng/projects/recsys_challenge_2018/); [paper](https://www.cs.toronto.edu/~mvolkovs/recsys2018_challenge.pdf); overview of 100+ teams in [Zamani et al., arXiv 1810.01520](https://arxiv.org/pdf/1810.01520) [search summary only]
- **LLM playlist generation.** Charolois-Pasqua et al. (RecSys 2025) assess LLMs generating playlists from a title alone, both zero-shot and as rankers of a pre-selected candidate set, with public code and data. — [EURECOM](https://www.eurecom.fr/fr/node/4899855) [search summary only]. A survey of LLM music-recommendation evaluation is [Epure et al., arXiv 2511.16478](https://arxiv.org/abs/2511.16478v1) [search summary only]. SongSage/PlaylistSense (arXiv 2601.01153, January 2026) introduces a dataset for testing LLM playlist understanding and reports limitations in playlist comprehension. — [arXiv 2601.01153](https://arxiv.org/html/2601.01153) [search summary only]
- Wedding/open-format practice uses an arc of warm-up, build, peak, and closer, or "beginning (warm-up), middle (peak-time), end (cool-down)". It recommends mini-arcs within each phase, with 3–5 backup tracks per section. — [ZipDJ set structure](https://zipdj.com/blog/how-to-structure-a-dj-set); [VirtualDJ set planning](https://virtualdj.com/articles/dj-set-planning-guide) [search summary only]

### Inferences
- **Recommended solver stack (receding horizon):**
  1. **Offline/pre-set.** Build a "skeleton" with phase blocks (e.g., Welcome/dinner → Bollywood warm-up → Punjabi/bhangra peak → romantic slow block → peak 2 → closer). Each block has a target energy range, genre mix, and duration. The LLM or user can author this as structured JSON.
  2. **Within each block.** Candidate pool = library filtered by block constraints. The objective is Σ pairwise compat(technique) − λ₁·|energy(t) − target(t)| − λ₂·repetition penalties + λ₃·must-play bonuses. Solve with greedy construction plus simulated annealing (the `setlist` move set) under locked start/end tracks (DJ.Studio-style), with block boundaries as locked anchors.
  3. **Live.** Keep the plan, but only *commit* the next 1–2 tracks. Replan the remaining horizon (beam search of width ~20–50 over the next 3–6 tracks) after each transition, on any request, or when feedback changes. This mirrors DJ-MC's "play first, replan" strategy, which it adopted because model error accumulates over long horizons.
- An exact TSP/DP solution is unnecessary. A block of 10–20 tracks is small, and annealing over hundreds of thousands of iterations takes milliseconds to seconds in compiled code.
- RL (DJ-MC-style) is better treated as the *learning* component (a learned reward over songs and transitions; section 6) than as the planner. Planning can stay as search over a learned score.
- The two-stage RecSys pattern (cheap retrieval, then expensive re-rank) maps directly onto the design: SQL/embedding prefilter → compatibility scorer → LLM or annealer for the final choice.

### Gaps
- I found no published head-to-head comparison of annealing, beam search, and RL for DJ-set ordering with energy-curve objectives.
- No transformer or sequence model trained specifically on DJ-set ordering was found (only general playlist RNNs and continuation models).
- No published evaluation was found of an LLM planning complete DJ sets end to end, and none of LLM music knowledge for Bollywood/Punjabi catalogs specifically.

---

## 3. Handling real-time context: requests, skips/feedback, crowd sensing, no-repeat rules, time constraints

### Takeaway
Most of the real-time context reduces to constraint updates on the receding-horizon planner: requests become must-play items with a time window, skips and ratings become reward updates, and crowd energy becomes a target-curve offset. Crowd sensing by camera is feasible but noisy, with no peer-reviewed off-the-shelf solution, so a manual "energy up/down" control from the user or host should be the primary signal.

### Cited Findings
- Pampalk, Pohle & Widmer (ISMIR 2005) combine audio similarity with the user's skipping behaviour to choose the next song. — [ISMIR 2005 PDF](https://archives.ismir.net/ismir2005/paper/000072.pdf) [search summary only]
- DJ-MC updates its model online after each song from a single scalar reward. It uses a relative signal, log(r / r̄) against the running mean, and splits credit between song and transition in proportion to their predicted shares. — [arXiv 1401.1880](https://arxiv.org/html/1401.1880)
- Wedding practice is to keep several small themed playlists (e.g., a 15-minute "90s Hip Hop" block): "if the crowd responds to a vibe, lean in; if not, switch quickly." — [VirtualDJ wedding playlists](https://virtualdj.com/articles/how-to-prepare-wedding-playlists) [search summary only]
- A clean instrumental loop under speeches can keep momentum without stopping the music. — [Mixmag: How to DJ a wedding](https://mixmag.net/feature/how-to-dj-a-wedding) [search summary only; quote attributed by search summary]
- **Crowd sensing:**
  - A UvA master's thesis surveyed 30 DJs and built a crowd-energy visualization so DJs can adapt to feedback. — [CWI thesis PDF](https://www.dis.cwi.nl/files/Masters-2017-Ronja.pdf) [search summary only]
  - A patent proposes summed motion trajectories from a video camera as a measure of dance-floor energy. — [US patent 8963722](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8963722) [search summary only]
  - A hackathon project used OpenCV optical flow on a grid and reported "misleading energy outputs" that needed a lot of calibration. It dropped phone accelerometers in favour of vision. — [Devpost Vibe Check](https://devpost.com/software/vibe-check-m9ujqd) [search summary only]
  - A study of contemporary-dance audiences found that collective *stillness* can signal engagement, a caution against treating motion as a proxy for approval. — [PMC6367272](https://pmc.ncbi.nlm.nih.gov/articles/PMC6367272) [search summary only]
- Mixxx exposes `[AutoDJ]` controls: `enabled`, `fade_now` (triggers the transition to the next track), `skip_next` (removes the next queued track), `shuffle_playlist`, and `add_random_track` (2.4+). It also has `[Library],AutoDjAddTop/AutoDjAddBottom/AutoDjAddReplace`, which are useful for injecting a request into the queue. — [Mixxx Controls manual 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)

### Inferences
- **Event types into the planner:**
  - `REQUEST(track_or_query, priority, deadline)` → resolve to a track ID (section 5), insert as a must-play in the next slot whose compatibility exceeds a threshold, or by the deadline using a "rescue" technique (echo-out/cut) if no smooth path exists.
  - `ENERGY_NUDGE(±k)` → shift the target curve for the next N minutes.
  - `SKIP_NOW` → immediately fade or echo-out into the already-armed backup track.
  - `RATING(track | transition, value)` → log and update the preference model.
  - `MOMENT(speech | first_dance | cake | last_song)` → switch to a pre-authored block, e.g., an instrumental loop under a speech using Mixxx `beatloop_activate`.
  - `TIME_CHECK` → recompute block durations so the set lands on its end time.
- **Hard constraints** (enforced in code, never left to the LLM): no track repeat; no artist within the last N tracks; explicit-lyrics filter by event type; do-not-play list; set end time.
- **Time budgeting:** remaining_time = Σ planned (play-length − overlap). If over budget, shorten playback (mix out at an earlier phrase) or drop low-priority tracks rather than speeding tempo.
- If camera crowd sensing is ever added, treat it as a slowly varying signal (minutes, smoothed), weight it below explicit host input, and log it for offline calibration. The noise reported above argues against acting on it beat by beat.

### Gaps
- I found no peer-reviewed, validated crowd-energy estimator for real venues, and nothing specific to weddings or South Asian events.
- I found no research on handling natural-language requests in live DJ sets (only conversational recommendation; see section 5).

---

## 4. Agent architecture: slow planning vs fast execution, scheduler/event loop, clock sync with Mixxx play position, safety fallbacks, deck state machine, preload queue, logging/replay

### Takeaway
Use a two-loop architecture. A slow planner (LLM and/or optimizer, seconds) writes a *transition plan* well ahead of time. A deterministic executor (tens of ms) runs it against Mixxx's beat-domain controls (`beat_distance`, `playposition`, `bpm`, `beatsync`, `crossfader`, `volume`, `beatloop_*`). Mixxx has no native OSC/network API (only a long-standing wishlist bug), and controller-script timers have only about 20 ms resolution. So the fast loop must schedule in *beats*, triggering on phrase boundaries computed ahead of time, not on wall-clock sleeps. A default fallback transition must always be armed so that a failure anywhere in the slow path never produces silence.

### Cited Findings
**Mixxx control surface relevant to timing**
- `[ChannelN]` deck controls: `beat_distance` (0.0–1.0, position between the previous and next beat), `beat_active`, `beat_closest` (sample position), `bpm` (rate-adjusted), `file_bpm`, `local_bpm`, `beatsync`/`beatsync_phase`/`beatsync_tempo`, `beatjump_*`, `beatloop_*` (incl. `beatlooproll_*`), `loop_*`, `hotcue_X_position`, `cue_point`, `duration` (seconds), `end_of_track` (1 inside the warning range), `eject`, `LoadSelectedTrack`, `keylock`. Mixer: `crossfader` (−1..1), `volume`, `orientation`. — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `playposition` is the absolute position, range −0.14..1.14 (0 = start, 1 = end). Also: `track_samples`, `track_samplerate` (read-only), `sync_enabled` (holding for ≥1 s activates sync lock), `sync_leader` (2.4+), `sync_mode` (0 off / 1 follower / 2 leader), `quantize`, `play_latched` (2.3+), `rate` (−1..1), `rateRange`, `outro_start_position`/`outro_end_position` (samples, −1 if unset). — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `[App]` timing: `audio_latency_usage`, `audio_latency_overload`, `audio_latency_overload_count` (an underrun counter, useful as a health metric), `samplerate`. `[Master],latency` is the buffer size in ms (default 64). — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- `[Library]` Move/Scroll controls emulate keypresses and need the Mixxx window focused. Use `[Playlist],LoadSelectedIntoFirstStopped` or the AutoDJ queue controls instead of UI navigation where possible. — [Mixxx Controls 2.5](https://manual.mixxx.org/2.5/en/chapters/appendix/mixxx_controls)
- **Controller scripting:** `engine.beginTimer(ms, fn, oneShot)` has "20ms resolution". Performance degrades with many or frequent timers, and busy-wait loops are forbidden. `engine.makeConnection(group, control, cb)` fires the callback whenever the control changes and returns an object with `disconnect()`/`trigger()`. The documented external output is MIDI (`midi.sendShortMsg`/`sendSysexMsg`), and the wiki does not mention sockets. — [Mixxx MIDI scripting wiki](https://github.com/mixxxdj/mixxx/wiki/Midi-Scripting)
- Native OSC remains a feature request (Launchpad bug #319386, "Parameter access via OSC", Wishlist). A third-party "mixxx-mcp" server reads state via OSC, but relies on a controller script that forwards values over UDP in a Mixxx build with liblo. — [Launchpad #319386](https://bugs.launchpad.net/bugs/319386); [mixxx-mcp on Glama](https://glama.ai/mcp/servers/cloudygetty-ai/mixxx-mcp) [search summary only for both; Mixxx 2.6/2.7 release notes not checked]

**Scheduling precedents from music systems**
- Sonic Pi v2.0 separates "virtual/logical time" from wall-clock time. Its formal temporal semantics (Aaron, Orchard, Blackwell, FARM 2014) schedule events ahead with a schedule-ahead time (0.5 s in the paper's diagram). — [FARM 2014 paper](https://www.cs.kent.ac.uk/people/staff/dao7/publ/farm14-sonicpi.pdf); [slides](https://www.cs.kent.ac.uk/people/staff/dao7/talks/farm2014-aaron-orchard-time.pdf) [search summary only]
- Sam Aaron: "the general solution … is to run your language ahead of the synthesiser and schedule the synth with high-resolution timestamps". On the Raspberry Pi 1 it was necessary to schedule 500 ms ahead for reliable timing. — [Patreon: Clockwork](https://www.patreon.com/samaaron/posts/clockwork-152119887) [search summary only]
- **Ableton Link model.**
  - **Shared beat timeline.** Peers share a beat timeline with tempo, beat alignment (integer beats line up), and phase relative to a *quantum*, e.g., 4 beats = 1 bar.
  - **Phase.** `phase = fmod(beatAtTime(t, q), q)`.
  - **Transport.** Most apps start transport with a *quantized launch* on the next phase boundary.
  - Sources: [Ableton Link docs](https://ableton.github.io/link); [Link FAQ](https://help.ableton.com/hc/articles/209776125) [search summary only]
- Traktor users sometimes need "Reset Downbeat" when Link phase drifts after tempo offsets, so phase can slip in practice. — [Native Instruments support](https://support.native-instruments.com/hc/en-us/articles/214423065) [search summary only]

**Agent-design guidance**
- Anthropic separates *workflows* ("LLMs and tools orchestrated through predefined code paths") from *agents* (LLM-directed loops). It recommends "the simplest solution possible", warns of "compounding errors" in agents, and advises poka-yoke tool design: change the arguments so that mistakes are harder. — [Anthropic: Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Melo (NetEase Cloud Music, arXiv July 2026, RecSys '26) is a production LLM music agent built as a **deterministic five-node state graph** with prompt-driven orchestration. Its retrieval verifies entities against the production index, and a "reflective retry" fires on 5.8% of sessions with 59% recovery. Its authors argue "the bottleneck is not how smart the brain is" but detecting and recovering from model mistakes. A one-month A/B test showed a lift of over 2 percentage points in playlist retention. — [arXiv 2607.23718](https://arxiv.org/abs/2607.23718) [abstract page only]

### Inferences (proposed design, not sourced as such)
**Process layout**
- **(a) Mixxx** with a custom controller-script "bridge" mapping.
- **(b) An external Python/Rust "conductor" process.** It contains the executor (fast loop), planner (optimizer), LLM client, analysis/preload worker, and logger.
- **(c) Transport between them.** Bridging options: a virtual MIDI port (ALSA/JACK on Linux) carrying CC/NRPN/SysEx in both directions, which is documented and needs no custom build; or OSC/UDP via a liblo-enabled build, as mixxx-mcp does. MIDI is the supported path. The script sends deck state out with `midi.sendShortMsg`/SysEx from `makeConnection` callbacks and applies incoming commands with `engine.setValue`.

**Clock sync**
- Mixxx is the master clock; never trust the conductor's wall clock for musical time.
- The bridge streams, per deck, `beat_distance`, `bpm`, `playposition`, and `play`, either on change or throttled to about 20–50 Hz. The conductor maintains `beat_index_est(t) = last_beat_index + beat_distance + (t_now − t_rx)·bpm/60`, re-anchored on every `beat_active` rising edge. This is the Link "beat timeline + quantum" idea applied locally (quantum = 32 beats for phrase).
- Beat indices come from the analyzed beatgrid (first-beat offset + BPM, or hotcue positions converted from samples using `track_samplerate`).

**Scheduling**
- Transition plans are expressed in **beat time relative to the outgoing track's phrase grid**. Example: "at A.beat 256 start B; ramp crossfader −1→0 over 16 beats; at A.beat 272 swap bass EQ; at A.beat 288 fade A to 0; eject A at 296."
- The executor converts each step to "fire when `beat_index_est ≥ target − lookahead`". Lookahead covers MIDI transport plus the ~20 ms script-timer granularity plus the `[Master],latency` buffer (default 64 ms). Start actions are snapped by Mixxx `quantize` = 1 so a late `play` still lands on a beat.
- **Use Mixxx-native operations wherever possible:** `beatsync`/`sync_enabled` for tempo/phase, `quantize` + hotcue/cue for on-beat starts, `beatloop_*` for loops. Only interpolated ramps (crossfader, volume, EQ, filter) are driven step-wise at ~20–50 Hz, where a 20 ms jitter is inaudible on a 16-beat ramp.
- The LLM is **never in the timing path**.

**Deck state machine (per deck)**
- `EMPTY → LOADING → ANALYZED(beatgrid ok?) → CUED(at planned cue, synced, gain-staged) → PLAYING_BACKGROUND (transition in progress) → LIVE (sole audible deck) → OUTGOING → STOPPED → EMPTY`.
- Guard conditions:
  - Can't enter `CUED` without a valid BPM/beatgrid and verified load. If BPM is 0 or the beatgrid is missing, mark the track "non-beatmatchable" and allow only cut/echo techniques.
  - Can't start a transition unless the incoming deck is `CUED` by `T_transition − margin`, e.g., 32 beats before.

**Fallback ladder (always armed)**
- (L0) Planned transition.
- (L1) If the plan is invalid, the incoming deck isn't `CUED`, or sync fails, use a simple 8–16-beat crossfade on the next phrase boundary into the backup track.
- (L2) If the backup isn't loaded, trigger Mixxx Auto DJ `fade_now` with a pre-filled AutoDJ queue, keeping the queue ≥2 tracks deep at all times via `AutoDjAddTop`.
- (L3) If the outgoing track approaches its end (`end_of_track` = 1, or remaining beats < threshold) with nothing ready, loop the last clean 8/16-beat phrase (`beatloop_activate`) until the incoming deck is ready.
- A watchdog checks that ≥1 deck is playing with volume > 0 and that the audio-underrun counter is stable.

**Preload/analysis queue**
- All library tracks are analyzed offline (BPM, key, beatgrid, intro/outro/phrase points, energy, vocal activity, embeddings), so nothing is analyzed live.
- Keep the next planned track **and** one fallback track loaded and `CUED` on alternating decks (with 4 decks: 2 live + 2 standby). Load as soon as a deck becomes `EMPTY`, at least one full transition ahead.

**Planning cadence**
- Re-plan on the events in section 3 and after each committed transition.
- Commit the next transition plan at least 32–64 beats before it starts (about 15–35 s at 110–128 BPM) and freeze it inside that window, except for an explicit `SKIP_NOW`.

**Logging/replay**
- Write an append-only event log (JSONL) of every inbound Mixxx state message, every command sent, every planner decision (candidates, scores, chosen technique, LLM prompt hash/response), and every user or crowd event, each with conductor monotonic time and estimated beat index.
- A replay harness feeds a recorded log into the planner/executor with a simulated Mixxx clock. This supports deterministic reproduction of a bad transition and regression tests of scorer changes. It is the same idea as game-AI or robotics log replay, and Melo's emphasis on observable, ablatable runtime components supports it.

### Gaps
- I did not verify whether Mixxx 2.6/2.7 added OSC, a network API, or script networking. Check the changelogs; this decides whether the bridge is MIDI or OSC.
- The thread on which `makeConnection` callbacks run, and their latency relative to the audio callback, is undocumented on the wiki page I read.
- The Mixxx controls reference was only partly read (the last ~49k characters were not), so `time_remaining` and `intro_*_position` are unconfirmed rather than absent.
- I found no published latency measurement for Mixxx MIDI loopback round trips.

---

## 5. LLMs as the "DJ persona": reading the room, set narrative, natural-language requests, tool calling to a deterministic engine, cost/latency, prompting and structured output

### Takeaway
The supported pattern is an LLM that calls *retrieval/filter tools* and returns *structured, schema-validated* decisions (block plans, candidate rankings, request resolutions) referencing track IDs from a pre-filtered candidate list. Deterministic code validates every decision and executes it. Production music agents (TalkPlay-Tools, Melo) show that the main failure mode is entity hallucination, so grounding and validation matter more than model size. Costs are small per set (cents to about $2 at current Claude prices), and latency is irrelevant as long as the LLM stays out of the timing loop.

### Cited Findings
- TalkPlay-Tools (Doh, Choi, Nam; KAIST/talkpl.ai; arXiv 2510.01698, Oct 2025; NeurIPS 2025 AI4Music workshop) has the LLM choose tool *types, order and arguments* from the user profile and dialogue context. Its tools are SQL boolean filtering, BM25, dense text-to-item retrieval, item-to-item similarity (CLAP/SigLIP2/BPR), user-to-item personalization, and generative retrieval over semantic IDs. "Each tool filters and refines the track pool for downstream tools", so tool order matters. — [arXiv 2510.01698](https://arxiv.org/html/2510.01698v3); [NeurIPS page](https://neurips.cc/virtual/2025/123751) [search summary only; exact Hit@K numbers not retrieved]
- Melo names two production failure modes: entity hallucination (interpretations not supported by the catalog) and long-tail degradation (over-constrained requests collapsing to generic popular results). Its grounding stack cut entity misidentification by 7.8 percentage points. — [arXiv 2607.23718](https://arxiv.org/abs/2607.23718) [abstract page only]
- Spotify's AI DJ combines existing personalization (track selection), generative AI via OpenAI technology (commentary), and a Sonantic-built TTS voice. Track picks come from listening data, not the LLM. — [Spotify Newsroom](https://newsroom.spotify.com/2023-02-22/spotify-debuts-a-new-ai-dj-right-in-your-pocket/); [TechCrunch](https://techcrunch.com/2023/02/22/spotify-launches-dj-a-new-personalized-music-lineup-that-includes-ai-powered-commentary/) [search summary only]
- Other music tool-calling agents: LLM2Fx-Tools (tool calling for music post-production, arXiv 2512.01559) and WeMusic-Agent (conversational recommendation, arXiv 2512.18056, evaluated offline). — [search summary only; details unverified]
- **Claude structured outputs** (current docs, Dec 2026):
  - JSON outputs are set with `output_config.format` (`type: "json_schema"`), and strict tool use with `strict: true` on tools. The two can be combined; with both, Claude may emit either a `tool_use` block or a JSON `text` block. The SDKs offer `messages.parse()` with Pydantic/Zod.
  - The API compiles the schema into a grammar, which can add latency for large schemas; the schema is cached up to 24 h.
  - Changing `output_config.format` invalidates the prompt cache.
  - String lengths and some keywords are not enforced, so validate in code.
  - Check `stop_reason` before parsing.
  - JSON outputs cannot be combined with message prefill or citations.
  - The old `output_format` field is deprecated (beta header `structured-outputs-2025-11-13`).
  - Source: [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- **Claude pricing (per MTok, input/output, as of the fetched page):**
  - Opus 5.5/5.6: $4/$20. Sonnet 5.5/5.6: $2/$10. Haiku 5.5: $0.10/$0.50 for prompts ≤100k tokens, rising to $0.50/$2.50 above 100k. Haiku 4.5: $1/$5.
  - Prompt-cache hits are 0.05× base on Opus/Sonnet 5.5–5.6 and 0.1× on most others. 5-minute cache writes are 1.25×, 1-hour writes 2×. Batch API: −50%.
  - Tool use adds about 285–290 system-prompt tokens on 5.x models.
  - Claude 4.7+ uses a tokenizer that yields about 30% more tokens for the same text.
  - Source: [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- Anthropic recommends routing easy queries to smaller models and hard ones to more capable models, and treating tool descriptions with the care of "a great docstring for a junior developer". — [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)

### Inferences
- **Role split:**
  - LLM: (i) pre-set narrative and block skeleton authoring; (ii) resolving natural-language requests ("something more upbeat Punjabi") into structured filters such as `{genre_cluster: "punjabi", energy_delta: +1, bpm_range: [95, 110], language: "pa"}`, executed by SQL/embedding tools, followed by a re-rank of ≤30 prefiltered candidates by ID; (iii) optional MC/commentary text for TTS; (iv) post-set reflection or summarization of logs.
  - Deterministic engine: compatibility scoring, ordering, all timing, all hard constraints.
- **Grounding rule (poka-yoke):** the LLM may only output `track_id`s present in the candidate list given in that call, enforced via a JSON-schema `enum` of IDs or by validating after parsing. Unknown IDs trigger one reflective retry, as in Melo, then fall back to the optimizer's top choice.
- **Suggested tools to expose:** `search_library(filters, text_query, k)`, `get_candidates(next_slot, technique_constraints)`, `get_set_state()`, `propose_block_plan(schema)`, `queue_request(track_id, deadline)`, `nudge_energy(delta, minutes)`. Do **not** expose raw `crossfader`/`play` controls to the LLM.
- **Model routing:** Haiku 5.5 for request parsing and next-track re-ranking (cheap, and fast enough off the critical path); Sonnet/Opus for pre-set narrative planning, where seconds of latency don't matter. Keep each prompt well under 100k tokens (to avoid the Haiku long-context price jump) by never sending the whole library, only prefiltered candidates with compact features.
- **Cost estimate (my calculation, not sourced).**
  - Assumptions: a 3-hour set, about 50 tracks, one LLM call per track, ~8k input tokens per call (of which ~4k is a cached static system prompt and tool definitions) and ~500 output tokens.
  - Uncached per-set cost: Haiku 5.5 ≈ 50 × (8k × $0.10 + 0.5k × $0.50)/1M ≈ **$0.05**; Sonnet 5.6 ≈ 50 × (8k × $2 + 0.5k × $10)/1M ≈ **$1.05**; Opus 5.5 ≈ 50 × (8k × $4 + 0.5k × $20)/1M ≈ **$2.10**.
  - Prompt caching of the static 4k portion cuts input cost by roughly 45% on Sonnet/Opus. Request-handling calls add proportionally.
- **Latency:** a planner call that takes 2–10 s is acceptable if requested at least 60 s before the commit window (section 4). Precompute the next decision as soon as the previous transition completes, so there is always a fallback.
- **Local LLMs** are attractive for offline venues (wedding halls often have bad internet). The same tool/schema contract lets the conductor swap backends; if the network drops, it falls back to optimizer-only mode.

### Gaps
- I found no measured latency figures for Claude models (time-to-first-token or full response) to cite.
- Local-LLM options (e.g., grammar-constrained JSON via llama.cpp or Ollama) were not researched; I have no sources.
- I found no evaluation of LLM knowledge of Bollywood/Punjabi catalogs (artists, eras, which songs are "wedding staples"). Expect hallucination risk on long-tail regional tracks, which reinforces ID-grounded selection.
- I found no published system where an LLM runs a live DJ set end to end against DJ software.

---

## 6. Evaluation and learning loop: logging transitions, ratings, preference models, bandits

### Takeaway
Log every transition with its features and outcome, collect cheap explicit ratings (thumbs up/down per transition and per track, from the user or host), and learn the weights of the log-linear compatibility score over time. DJ-MC's online song + transition reward and Spotify's bandit approach (BaRT) are the two relevant precedents. A contextual bandit over the *top-k candidates* is a practical way to keep exploring without risking the floor.

### Cited Findings
- DJ-MC learns about 3,740 weights per listener (340 song + 3,400 transition) from a short initialization (favorite songs plus a few "pick the next song" queries over δ-medoid-diverse candidates), then updates online after every song. The human study found the transition model, not the song model, produced the significant gain. — [arXiv 1401.1880](https://arxiv.org/html/1401.1880)
- Spotify's BaRT ("Explore, Exploit, and Explain", McInerney et al., RecSys 2018) uses multi-armed bandits to rank Home shelves with explanations, reporting significant engagement gains in offline log experiments and live production tests. — [BaRT PDF](https://static1.squarespace.com/static/5ae0d0b48ab7227d232c2bea/t/5ba85dac7817f764cdda68f4/1537760712983/bart_recsys.pdf); [US patent 11301513](https://patents.google.com/patent/US11301513) [abstract/search summary only]
- Contextual bandits have been applied to carousel personalization in music streaming. — [arXiv 2009.06546](https://ar5iv.labs.arxiv.org/html/2009.06546) [search summary only]
- The TIME 2025 survey notes that rule-based transitions are predictable and that listeners may identify computer-generated transitions on repeated exposure. It also says "no automatic DJ transition generation system has matched the performance of human DJs". — [Dagstuhl TIME 2025](https://drops.dagstuhl.de/storage/00lipics/lipics-vol355-time2025/html/LIPIcs.TIME.2025.20/LIPIcs.TIME.2025.20.html)
- Vande Veire & De Bie evaluated with a subjective listening test (18 DnB fans). — [EURASIP 2018](https://link.springer.com/article/10.1186/s13636-018-0134-8) [search summary only]
- Kim et al.'s mix-to-track alignment gives a method for extracting *real* cue points, tempo changes and transition lengths from recorded mixes. — [djmix-analysis](https://mir-aidj.github.io/djmix-analysis); [transition-analysis code](https://www.github.com/mir-aidj/transition-analysis)

### Inferences
- **Log schema per transition:** set_id, slot, A_id, B_id, technique, all pair features (ΔBPM, Camelot distance, Δenergy, embedding cosine, vocal-overlap risk, genre/language clusters), the planned vs actual start beat (timing error), sync success, fallback level used (L0–L3), user/host rating, skip flag, crowd-signal snapshot, and the LLM call ID.
- **Learning:**
  - Stage 1: hand-tuned weights.
  - Stage 2: fit a logistic or Bradley–Terry preference model on rated transitions, using pairwise "A→B preferred over A→C" judgements gathered by occasionally offering two candidates in a practice/rehearsal UI.
  - Stage 3: a contextual bandit (Thompson sampling or LinUCB on the same features) choosing among the top-k candidates that the optimizer already ranked safe, which caps exploration risk.
- **Offline evaluation:**
  - Replay logged sets through the scorer and measure agreement with ratings.
  - Run "mix quality" listening tests on rendered transitions, in A/B pairs against Mixxx's default Auto DJ crossfade as a baseline.
  - Track operational metrics: fallback rate, timing error in ms or beats, underrun count (`[App],audio_latency_overload_count`), and silence incidents, which should be zero.
- **Learn from real mixes:** apply the djmix-analysis method to recorded Bollywood/Punjabi DJ mixes (e.g., YouTube wedding sets) to estimate genre-appropriate transition lengths and tempo-change tolerances, since the published statistics are House/Trance only.

### Gaps
- I found no standard benchmark or metric for DJ-set quality, and the survey confirms the absence of a public corpus.
- I found no published preference-learning study on DJ transitions specifically (DJ-MC is the closest).
- I read only the BaRT abstract and slides, so its algorithmic details are not verified.

---

## 7. Open-format / multi-genre (Bollywood, Punjabi, romantic Hindi pop, electronic) party and wedding sequencing

### Takeaway
For weddings and parties, crowd-pleasing flow and fast genre switching matter more than seamless beatmatching. Practitioners recommend themed mini-blocks, hybrid "bridge" tracks between genres, and generational variety. Published research on sequencing South Asian or open-format sets is effectively absent, so the system should encode practitioner heuristics as block templates and a technique-aware scorer.

### Cited Findings
- "Beatmatched, club-style transitions are a bonus at a wedding, not the point." Flow and reading the crowd come first. — [VirtualDJ wedding playlists](https://virtualdj.com/articles/how-to-prepare-wedding-playlists) [search summary only; quote attributed by search summary to a wedding-DJ guide among these results]
- When moving between genres, "find a transitional song that has elements of both styles". — [Mixmag: How to DJ a wedding](https://mixmag.net/feature/how-to-dj-a-wedding) [search summary only; attribution approximate]
- A South Asian wedding DJ guide recommends layering Bollywood and Western music with transitions that "feel like a journey rather than a jarring channel flip". It says Western tracks are needed to keep every generation dancing, and suggests "Bollywood for the final hour". — [DEV Community: South Asian wedding DJ guide](https://dev.to/cloudpeaklabs/south-asian-wedding-dj-guide-music-and-culture-for-your-big-day-48g1) [search summary only; this is a blog of uncertain authority]
- DJing bhangra parties is described as "fundamentally an exercise in hybridity", mixing slower traditional bhangra with remixed club beats. — [Lehigh AMSP: Evolving Hybridities](https://www.lehigh.edu/~amsp/2004/11/evolving-hybridities-further-dj-notes.html) [search summary only]
- Bollywood and bhangra edits and remixes, including an emerging "Indo House" style, are produced for open-format and club sets. — [DJcity: South Asian music](https://support.djcity.com/hc/en-us/articles/38198105735188-South-Asian-Music-Is-the-Global-Sound-DJs-Can-t-Ignore) [search summary only]
- Tempo reference ranges: house about 100–130 BPM, breaks 125–135, trance 130–150. Slowing an original a few BPM can make a half/double-time relationship workable. — [Berklee Online: remixing](https://online.berklee.edu/takenote/so-you-want-to-remix/) [search summary only]
- For gradual tempo moves, one guide recommends blending at the midpoint tempo (e.g., 120 → 126 BPM blended at 123). For large genre-to-genre tempo jumps, shift quickly rather than with a slow pitch-fader ride. — [Digital DJ Tips: tempo changes](https://www.digitaldjtips.com/7-insider-tips-making-exciting-tempo-changes-djing/) [search summary only]
- Hot cues are used to mark phrase boundaries and align songs for transitions. — [ZipDJ](https://zipdj.com/blog/how-to-structure-a-dj-set) [search summary only]
- Djmix statistics (tempo changes under 5% for 86% of tracks, 32-beat phrasing) come from a House/Trance corpus. — [djmix-analysis](https://mir-aidj.github.io/djmix-analysis)

### Inferences
- **Technique-aware genre switching:** within a genre cluster (e.g., Punjabi bhangra-pop at a consistent tempo, or electronic/house), use beatmatched phrase blends. Across clusters (romantic Hindi pop → bhangra → EDM), prefer (a) a bridge track (a Bollywood house remix or an Indo-house edit) scored as compatible with both sides, (b) echo-out/filter-out into a strong hook or intro, or (c) a clean cut on a phrase boundary. The `compat(A, B, technique)` design in section 1 handles this naturally.
- **Library tagging needed beyond BPM/key:** genre cluster, language (hi/pa/en/...), era/decade, "wedding staple" flag, "romantic/slow" flag, original vs remix/edit, and vocal-heavy intro/outro flags. Many Bollywood originals have tempo drift or no clean beatgrid, so a "beatgrid reliability" flag should route such tracks to cut or echo techniques only.
- **Block template for a wedding sangeet or reception:** cocktail/dinner (low energy, romantic Hindi, mixed eras) → opening dance (recognizable Bollywood hits, mid energy) → Punjabi/bhangra peak (high energy) → Western/EDM crossover block (generational variety) → romantic slow-dance interlude → final-hour Bollywood/Punjabi peak → closer. Each block has a target energy range, and the LLM tailors the template to the event brief.
- **Half/double-time:** check half/double-time relationships (e.g., an 85–95 BPM Punjabi track against a 170+ BPM or about 128 BPM track) via the 1×/2×/½× check from `setlist`, but treat such matches with a penalty (`setlist` uses ×0.85) and prefer cut or echo techniques unless both tracks have clean percussive sections.

### Gaps
- I found no source with typical BPM or key distributions for Bollywood, Punjabi or bhangra tracks, nor research on half-time mixing in South Asian sets. Measure this from the user's own library analysis.
- I found no academic work on sequencing multi-genre, open-format, or wedding sets. All guidance here is from practitioner blogs of varying authority.
- Whether LLMs know which Bollywood or Punjabi tracks are crowd staples by era or region is unevaluated.
