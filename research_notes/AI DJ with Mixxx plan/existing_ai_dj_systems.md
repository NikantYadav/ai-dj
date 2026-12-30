# Existing AI DJ / Automix Systems: survey and lessons for building on Mixxx (as of Dec 2026)

Source-quality note: many 2026 "best AI DJ software" pages are SEO or vendor blogs (DJ.Studio, cortexdj, grooveline, beatport-downloader). They contradict each other on dates, stem counts, and platform support. Claims that come only from those pages are marked [low-confidence]. Research budget limited this pass to about 20 searches and fetches, so GitHub star counts and commit dates are mostly missing (see Gaps).

## Q1. Commercial systems: what they do and what reviewers say

### Takeaway
Commercial automix has converged on a few things: analysis of the song's sections (phrases), beat-synced crossfades, a menu of FX or stem transition presets, and, for streaming apps, natural-language "requests" and a TTS host voice. Reviewers praise the polish and stem quality. Their main complaints are predictable, repetitive transition styles, odd song pairings, transitions that fire too early, and walled-garden limits (stems or automix only work with certain catalogs).

### Cited Findings
**Algoriddim djay Pro (Automix AI, Neural Mix, Crossfader FX)**
- Official Automix docs: Automix analyzes tracks and selects smooth transition points. The transition menu includes Filter, Echo, Tremolo, Riser, Neural Mix and more — [Algoriddim help: Using Automix (Mac)](https://help.algoriddim.com/user-manual/djay-pro-mac/mixing-basics/using-automix); [Automix settings](https://help.algoriddim.com/user-manual/djay-pro-mac/settings/automix)
- Crossfader FX (CFX) turns the crossfader into a transition-effect trigger with a selectable length in bars, and can override Sync mode — [Algoriddim help: Crossfader FX (iOS)](https://help.algoriddim.com/user-manual/djay-ios/dj-tools/effects/crossfader-fx); [Mac](https://help.algoriddim.com/user-manual/djay-pro-mac/dj-tools/effects/crossfader-fx)
- When CFX and Automix are both on, how they interact is confusing and under-documented. Staff say CFX takes priority. Users report the transition type "keeps going back to Automatic", a fixed roughly 2-bar duration when a controller is connected, and bugs with hardware connected — [community thread 1](https://community.algoriddim.com/t/automix-neural-mix-transition-type-keeps-going-back-to-automatic/26199); [thread 2](https://community.algoriddim.com/t/automix-transition-style-automatic-is-faulty-with-hardware-connected/33961); [thread 3](https://community.algoriddim.com/t/transition-fx-automix-vs-mix-now/32467)
- djay Pro 5 (Dec 6, 2023) introduced "Crossfader Fusion", which combines stems, automation and beatgrids. One mode, "Neural Mix (Harmonic Sustain)", automates stem levels and fades out the outgoing vocals. The release also added tempo blending across different BPMs and "Fluid Beatgrid", an AI beatgrid for tracks with variable tempo — [Engadget, 2023-12-06](https://www.engadget.com/ai-joins-you-in-the-dj-booth-with-algoriddims-djay-pro-5-150007224.html)
- Reviewers call Neural Mix the cleanest real-time stems in any DJ app and Automix the most polished auto-mix, though "better for background streams than a featured live set". Main criticism: Neural Mix does not work on Apple Music or Spotify tracks, and library management lags behind Serato and rekordbox — [djtechreviews](https://djtechreviews.com/reviews/software/algoriddim-djay-pro-ai); [offbeatinc](https://offbeatinc.com/djay-pro-review.html); [grooveline, 2026](https://grooveline.org/blog/ai-tools-djs-live-streaming-2026/) [low-confidence]
- Pricing is about $6.99 a month or $49.99 a year for Pro, with a free base app — [beatport-downloader blog](https://beatport-downloader.com/blog/djay-pro-6-vs-rekordbox-serato-traktor-virtualdj-2026-guide) [low-confidence]

**Apple Music AutoMix (iOS 26, 2025)**
- Announced at WWDC June 2025 as DJ-like song transitions using time-stretching and beat-matching — [MacRumors, 2025-06-12](https://www.macrumors.com/2025/06/12/ios-26-automix-apple-music/); [9to5Mac, 2025-06-16](https://9to5mac.com/2025/06/16/automix-apple-music-ios-26/)
- It works only with Apple Music catalog tracks, is on by default, and albums and some genres play without transitions — [Apple Support](https://support.apple.com/guide/iphone/aside/iphcba31c44b/ios); [Yahoo/Tom's Guide](https://www.tomsguide.com/phones/iphones/automix-gets-the-hype-in-ios-26s-music-app-but-theres-another-change-thats-even-better)
- Criticisms: it sometimes transitions too early ([9to5Mac](https://9to5mac.com/2025/06/16/automix-apple-music-ios-26/)) and makes strange blends, such as Kate Bush's "Running Up That Hill" into Limp Bizkit ([heise](https://heise.de/-11139247)). Per a later 9to5Mac piece (via search summary), the iOS 26 transitions were "very similar and predictable" with a default "underwater" filter sound that iOS 27 replaced with smoother blends — [9to5Mac](https://9to5mac.com/2025/09/24/heres-everything-new-for-apple-music-in-ios-26/) (exact iOS 27 article URL not retrieved)
- Praise: TechRadar called it "the feature that made me love listening on iPhone again", and Applesfera after months of use said it is "here to stay" — [TechRadar](https://www.techradar.com/audio/apple-music/automix-is-the-apple-music-feature-that-made-me-love-listening-to-music-on-my-iphone-again); [Applesfera](https://www.applesfera.com/aplicaciones-ios/llevo-meses-probando-nuevas-transiciones-apple-music-ios-26-tengo-clara-cosa-automix-ha-venido-para-quedarse)

**Spotify DJ (AI host voice) and Spotify Mix (playlist transitions)**
- DJ started taking voice requests (English, beta, 60+ markets) on 2025-05-13, for example "electronic beats for a midday run". Text and Spanish requests came later — [Spotify Newsroom, 2025-05-13](https://newsroom.spotify.com/2025-05-13/dj-voice-requests/); [TechCrunch](https://techcrunch.com/?p=3037491)
- On 2026-11-10 Spotify added seven new English voices and two Spanish voices, plus a setting that turns off most between-song commentary ("for a dinner party"). Brief acknowledgements remain. The update includes no mixing features — [Spotify Newsroom, 2026-11-10](https://newsroom.spotify.com/2026-11-10/dj-new-voices-controls/); [9to5Mac, 2026-11-10](https://9to5mac.com/2026/11/10/spotifys-ai-dj-adds-nine-voices-and-a-setting-to-reduce-interruptions/)
- On 2025-08-19 Spotify launched playlist mixing (Premium): automatic transitions or presets (fade, rise, blend) with editable transition points. Spotify itself says it works best with music produced for seamless mixing, such as house and techno — [TechCrunch, 2025-08-19](https://techcrunch.com/2025/08/19/spotifys-latest-feature-lets-you-add-your-own-transitions-to-playlists)
- Lesson from user demand: a frequent complaint about chatty hosts led Spotify to add a "less commentary" option, which suggests the MC voice should be optional and sparse — [Spotify Newsroom, 2026-11-10](https://newsroom.spotify.com/2026-11-10/dj-new-voices-controls/)

**VirtualDJ, rekordbox, Serato, Engine DJ** (only secondary sources found)
- VirtualDJ has real-time stems with stem-level EQ and an automix that plays playlists with transitions. Secondary sources mention an "Intelligent Automix" arriving in 2026 alongside Spotify support, with conflicting dates and scope — [DJ.Studio blog](https://dj.studio/blog/best-ai-dj-software-live-sets); [cortexdj](https://cortexdj.com/best-ai-dj-software-2026.html) [low-confidence, vendor/SEO]
- rekordbox: Automix runs in Performance mode and loads decks 1 and 2 automatically. Phrase analysis suggests where transitions start and end, there is AI vocal-position detection, and stems were added (sources disagree on 3 vs 4 parts) — [DJ.Studio blog](https://dj.studio/blog/ai-dj-workflow-programs-tools); [edjing guide](https://edjing.com/guides/best-dj-apps-pro-features) [low-confidence]
- Digital DJ Tips articles about crowd-reading features (VirtualDJ "VibeCheck", djay "Neural Crowd") are April Fool's jokes and should not be cited as real features — [Digital DJ Tips](https://www.digitaldjtips.com/dj-software-read-the-crowd/)

### Inferences
- What sets the best systems apart is mainly where they cut (phrase and section-aware cue placement) and vocal handling through stems, not the crossfade curve itself. Users notice when the same FX recipe is reused every time, which Apple's "underwater" default shows.
- None of the commercial products expose an open API for an external "brain". An open-source Mixxx-based AI DJ can stand out by being scriptable, using a local library, and planning set narrative with an LLM.

### Gaps
- Official primary-source details on rekordbox 7.x AI features, Serato Stems automix behaviour, Engine DJ automix, and VirtualDJ 2026 "Intelligent Automix" were not retrieved; only vendor and SEO blogs covered them.
- Not researched in this pass: Pacemaker (status), Mixonset, RaveDJ, Tidal and Amazon DJ features, and robot or AI club DJ events in 2025–2026.

## Q2. Open-source and research AI DJ systems (including Mixxx + LLM/MCP)

### Takeaway
A wave of Mixxx MCP servers appeared in 2025–2026, using three control paths: virtual MIDI plus a controller script, OSC, or an HTTP API added in a Mixxx fork. Most are young or low-star. They all use the same split: the LLM plans and deterministic code times the crossfade. The strongest research systems (Vande Veire 2018, Mosaikbox ISMIR 2024, DJustify 2026) show that structure and phrase-aware cueing plus stem rules beat plain crossfades in listening tests.

### Cited Findings
**Mixxx + LLM/MCP projects**
- **cloudygetty-ai/mixxx-mcp** is the original MIDI-based MCP lineage. It lets agents control transport, EQ, loops, hotcues and FX through a virtual MIDI port — [Glama listing](https://glama.ai/mcp/servers/cloudygetty-ai/mixxx-mcp). According to the visterion fork, upstream is broken on Mixxx 2.5: bare key names, a script that calls an unavailable `setTimeout`, no `XMLHttpRequest` for read-back, and overlapping CC numbers — [visterion/mixxx-mcp-bridge](https://github.com/visterion/mixxx-mcp-bridge)
- **visterion/mixxx-mcp-bridge** (MIT; 0 stars, 1 fork, 3 commits when fetched in Dec 2026) is Linux-only and targets Mixxx 2.5. Its three layers are an MCP stdio server, a JSON-over-Unix-socket link, and a long-lived bridge that owns the MIDI ports. Commands go out as MIDI CC (14-bit for continuous values). A JS controller script subscribes to 122 controls and streams state back as SysEx text frames (`S|group|key|value`) with a heartbeat every 2 s. Tools cover play, cue, sync, EQ, tempo, loops, hotcues, FX, `load_track`, and a deterministic `crossfade` that ramps over `bars×4×60/bpm` seconds after checking that BPMs are within 10%. Limitations: Mixxx must start after the bridge because it has no MIDI hot-plug, a 16-bar fade blocks for about 41 s and can exceed MCP client timeouts, and there is no volume cap — [GitHub](https://github.com/visterion/mixxx-mcp-bridge)
- **serrebidev/mixxx-mcp** is a Python MCP server for real-time Mixxx control (transport, mixing, EQ, loops, hotcues, FX). Its author also contributed the upstream bug-fix PRs — [GitHub](https://github.com/serrebidev/mixxx-mcp)
- **JonGerhardson/Most-LLMs-are-DJs** is a Mixxx "skill" plus MCP server for coding agents, forked from the cloudygetty lineage — [GitHub](https://github.com/JonGerhardson/Most-LLMs-are-DJs)
- **sandraschi/mixx-dj-mcp** is a FastMCP server that its repo describes as having "40+ tools" while its README says "80+ operations" (inconsistent): decks, Demucs stems, video decks, crates, and an OSC bridge. It pairs with the author's "mixxxxx" fork, which adds FFmpeg video, and uses a local Ollama LLM to recommend transitions. The landscape doc states many goals (NL control, set sequencing, voice via speech-mcp) without confirming they are implemented, and it gives unsourced user-count estimates — [GitHub](https://github.com/sandraschi/mixx-dj-mcp); [AI_TRANSITIONS.md](https://github.com/sandraschi/mixx-dj-mcp/blob/master/docs/AI_TRANSITIONS.md); [DJ_LANDSCAPE.md](https://github.com/sandraschi/mixx-dj-mcp/blob/master/docs/DJ_LANDSCAPE.md)
- **VeltriaAI/dj-treta** is an MCP DJ engine with about 28 tools (load, play, crossfade, EQ, filter, blend, bass-swap transitions), DJ knowledge, library tools and a Chrome UI. It pairs with the **VeltriaAI/mixxx** fork (branch `feature/http-api`), which adds a C++ HTTP API on port 7778. A companion "dj-treta-being" repo runs the autonomous brain on smolagents plus Gemini. All of this comes from third-party listings only — [awesome.ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Fveltriaai%2Fdj-treta); [skills.cat](https://skills.cat/skills/veltriaai/dj-treta)
- A search snippet mentioned "Jitheandra98/djkit", described as an LLM-driven autonomous DJ for Mixxx with a 17-tool MCP server, a virtual-MIDI bridge, a beam-search set planner and on-beat transitions. A follow-up search could not confirm the repo exists, so treat it as unverified — (search result only; no URL retrieved)
- A DEV.to article on "Harmonic mixing over MCP: the DJ set builder Spotify never shipped" is another MCP set-builder example — [DEV Community](https://dev.to/birrings/harmonic-mixing-over-mcp-the-dj-set-builder-spotify-never-shipped-2dgo). An `engine-dj-mcp` npm package also exists for Engine DJ — [socket.dev](https://socket.dev/npm/package/engine-dj-mcp)

**Mixxx native Auto DJ**
- Mixxx 2.6 Auto DJ changes were minor fixes, such as a reset on deck-orientation change and a queue-replace confirm dialog. The 2.6 headline features were stem track control and moving cues — [Mixxx 2.6 changelog](https://manual.mixxx.org/2.6/en/chapters/appendix/changelog); [Mixxx 2.6 beta news, 2025-05-11](https://mixxx.org/news/2025-05-11-mixxx-2_6_beta-released)
- The 2.7 changelog adds the Auto DJ transition mode "Skip Silence, Start with Xfader centered" — [Mixxx 2.7 changelog](https://manual.mixxx.org/2.7/it/chapters/appendix/changelog)
- A long-standing Launchpad blueprint of Auto DJ requests notes that better transitions need the Auto DJ processor to calculate transition times ahead of time. It also suggests cue points that trigger actions (fade-in, bass EQ, FX) — [Launchpad blueprint](https://blueprints.launchpad.net/mixxx/+spec/autodj-requirements)
- Community scripts include rdircio/autodj (beatgrid alignment, BPM and key based transitions) and byronxu99/AutoDJ — [rdircio/autodj](https://github.com/rdircio/autodj); [byronxu99/AutoDJ](https://github.com/byronxu99/AutoDJ)

**Research-grade automatic DJ systems**
- **Vande Veire & De Bie (2018)**, "From raw audio to a seamless mix", is a fully automatic drum and bass DJ that performs downbeat and structure (phrase) detection, song selection and transitions. In a listening test with 18 drum and bass fans the mixes were rated high quality. The original code is Python 2.7, AGPL-3.0, using Essentia and librosa — [EURASIP JASMP 2018, DOI 10.1186/s13636-018-0134-8](https://asmp-eurasipjournals.springeropen.com/articles/10.1186/s13636-018-0134-8); [aida-ugent/dnb-autodj](https://github.com/aida-ugent/dnb-autodj); Python 3 port [lenvdv/dnb-autodj-3](https://github.com/lenvdv/dnb-autodj-3); [author blog](https://lenvdv.github.io/2018-03-20-autodj)
- **Mosaikbox (Sowula & Knees, TU Wien, ISMIR 2024)** is aimed at EDM. It combines rule-based stem modification (removing clashing stems during transitions) with precise beat-grid and tempo estimation and beat a state-of-the-art baseline in a listening test. Lyrics-derived mood did not improve its similarity measure — [Zenodo 10.5281/zenodo.14877463](https://zenodo.org/records/14877463); [ISMIR poster](https://ismir2024program.ismir.net/poster_261.html); [thesis](https://repositum.tuwien.at/handle/20.500.12708/197485)
- **DJustify (Hsu et al., arXiv 2610.33434, 2026-10-24, submitted to ICASSP 2027)** targets vocal-rich pop. An LLM runs a "reason–propose–verify–repair" loop that picks the next track, cue points and technique together and samples several plans. An external acoustic checker scores the rendered audio and triggers repairs. In blind tests it beat Mosaikbox and a crossfade baseline, and most of the margin came from cue placement. Emotion-arc planning improved story coherence, and ratings showed "no measurable gap from a human DJ". The checker mainly improves reliability (catching cut vocals). No code link was given — [arXiv](https://arxiv.org/abs/2610.33434)
- Other work includes the Sabancı Univ. 2025 "DJ AI" paper (embedding-based playlist ordering plus generative transitions; it claims to beat crossfades) and the mir-aidj DJ mix transition analysis (mining real DJ mixes) — [Sabancı paper](https://research.sabanciuniv.edu/id/eprint/52373/); [mir-aidj/transition-analysis](https://www.github.com/mir-aidj/transition-analysis)
- Hobby and hackathon stacks commonly use librosa, Essentia and Demucs: Chunduri-Aditya/ai-remixmate (Python, Demucs, transition planner, React UI) and Devpost projects (MIXR AI, DJ AI with Camelot scoring, graph path optimization) — [ai-remixmate](https://github.com/Chunduri-Aditya/ai-remixmate); [Devpost DJ AI](https://devpost.com/software/dj-ai-3nwr2a); [MIXR AI](https://devpost.com/software/mixr-ai)

### Inferences
- The proven quality recipe is beatgrid plus downbeat plus phrase or structure analysis, then cue placement aligned to phrases, then stem rules (no two vocals, bass swap). DJustify suggests an LLM adds the most value in choosing cues and techniques jointly and in arcing the set, provided it is paired with a verifier.
- On Mixxx, the most robust control path today seems to be a MIDI controller script (official extension point, works on stock Mixxx) with SysEx or another return channel for state. An HTTP or OSC fork is cleaner but means maintaining a fork. Long transitions should be non-blocking jobs, not single blocking MCP calls, because of client timeouts.
- None of the Mixxx MCP projects is mature or popular yet. There is room for a well-engineered one.

### Gaps
- GitHub star counts and last-commit dates for serrebidev, sandraschi, dj-treta, JonGerhardson and dnb-autodj were not retrieved (the GitHub MCP connection failed, and budget was limited).
- No projects literally named "pyCrossfade" or "dj-gpt" were found in this pass, and their status was not checked.
- No Mixxx Discourse forum thread on "Mixxx AI" was retrieved.

## Q3. Features that matter for quality (transitions, stems, energy, requests, crowd reading, MC, visuals)

### Takeaway
Listening-test evidence ranks cue and phrase placement first, then stem conflict avoidance (vocals, bass). Energy and emotion arc planning helps set coherence. Crowd reading is mostly patents, research and unverified vendor claims. An MC voice is valued but should be optional and sparse.

### Cited Findings
- Cue placement drives most of the transition-quality gain over crossfades — [DJustify, arXiv 2026](https://arxiv.org/abs/2610.33434)
- Rule-based stem removal during transitions significantly improves perceived mix quality, and precise beat-grid estimation matters — [Mosaikbox ISMIR 2024](https://zenodo.org/records/14877463); [poster](https://ismir2024program.ismir.net/poster_261.html)
- Commercial stem transitions fade out the outgoing vocals ("Harmonic Sustain") and handle tempo blending across different BPMs — [Engadget, 2023](https://www.engadget.com/ai-joins-you-in-the-dj-booth-with-algoriddims-djay-pro-5-150007224.html)
- Rule-based mixing is easier for EDM, and pop needs joint track, cue and technique choice. Spotify likewise says its transitions work best for house and techno — [DJustify](https://arxiv.org/abs/2610.33434); [TechCrunch 2025-08-19](https://techcrunch.com/2025/08/19/spotifys-latest-feature-lets-you-add-your-own-transitions-to-playlists)
- Failure modes to avoid: transitions that come too early, nonsensical genre pairings, and a single repetitive FX style — [9to5Mac](https://9to5mac.com/2025/06/16/automix-apple-music-ios-26/); [heise](https://heise.de/-11139247)
- Request handling: natural-language mood, genre and activity requests by voice or text are now standard in Spotify DJ — [Spotify 2025-05-13](https://newsroom.spotify.com/2025-05-13/dj-voice-requests/)
- MC/TTS: Spotify added nine voices and a "less commentary" option, an implicit admission that constant chatter annoys people — [Spotify 2026-11-10](https://newsroom.spotify.com/2026-11-10/dj-new-voices-controls/)
- Crowd reading, research and patents: a patent describes camera-based "dance energy" estimation from summed motion trajectories using action recognition, with mmWave suggested for dark rooms — [USPTO 8963722](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8963722). A CWI 2017 master's thesis used audience wristband sensors to visualize crowd energy for DJs — [CWI thesis](https://www.dis.cwi.nl/files/Masters-2017-Ronja.pdf). Other patents cover monitoring crowd response — [USPTO 6885304](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6885304)
- Crowd reading, products: djOS (2026) claims patent-pending real-time crowd energy from optical-flow camera analysis plus ambient microphone, with no facial recognition. These are unverified vendor claims — [AI Musicpreneur](https://www.aimusicpreneur.com/ai-tools-news/djos-ai-co-pilot-live-dj-performance-2026/)
- A Mixxx news post asks DJs to join an "Observe & Serve the Audience" AI research project using heat cameras, a regular camera and a microphone. Note the 2025-04-01 publication date, so it could be an April Fool's post; verify before citing — [mixxx.org, 2025-04-01](https://mixxx.org/news/2025-04-01-Mixxx_cooperation_AIResearch)
- Visuals: the sandraschi "mixxxxx" fork adds FFmpeg video decks to Mixxx, and VirtualDJ has built-in video — [DJ_LANDSCAPE.md](https://github.com/sandraschi/mixx-dj-mcp/blob/master/docs/DJ_LANDSCAPE.md)
- Even a 2025 paper concludes that no automatic transition system has matched human DJs (contrast DJustify's 2026 "no measurable gap" claim on pop) — [Dagstuhl TIME 2025](https://drops.dagstuhl.de/storage/00lipics/lipics-vol355-time2025/html/LIPIcs.TIME.2025.20/LIPIcs.TIME.2025.20.html); [DJustify](https://arxiv.org/abs/2610.33434)

### Inferences
- Suggested priority for the Mixxx AI DJ: (1) accurate beatgrid, downbeat and phrase analysis; (2) phrase-aligned cue selection; (3) stem rules (vocal clash avoidance, bass swap) using Mixxx 2.6 stem support; (4) a varied library of transition techniques; (5) energy-arc set planning; (6) requests; (7) optional sparse TTS MC; (8) crowd sensing as an experimental add-on, with a simple microphone loudness or optical-flow motion proxy.

### Gaps
- No peer-reviewed validation was found that camera-based crowd sensing improves DJ outcomes in real venues.
- No objective quality metrics or benchmarks shared across commercial automix products were found.

## Q4. LLM / natural-language control: how work is split

### Takeaway
Every credible system keeps the LLM out of the real-time audio loop. The LLM handles track choice, set narrative, technique selection and request interpretation. Deterministic code handles beat-locked timing, ramps and safety checks, and optionally a verifier checks the LLM's plans.

### Cited Findings
- visterion bridge: the LLM calls a high-level `crossfade(bars)` tool. Code enforces preconditions (BPM within 10%), syncs, starts the incoming deck and ramps over a computed duration. Writes return old/new/confirmed, while triggers are only "sent" — [GitHub](https://github.com/visterion/mixxx-mcp-bridge)
- dj-treta: a Python "brain" (smolagents plus Gemini) talks to the Mixxx fork's HTTP API, and transitions (blend, bass swap) are pre-built tools — [skills.cat](https://skills.cat/skills/veltriaai/dj-treta)
- sandraschi: a local Ollama LLM recommends the transition type from track metadata, and the MCP tools execute it — [AI_TRANSITIONS.md](https://github.com/sandraschi/mixx-dj-mcp/blob/master/docs/AI_TRANSITIONS.md)
- DJustify: the LLM proposes plans (track, cues, technique) and an acoustic checker verifies the rendered audio and triggers repair. The planner stays non-deterministic — [arXiv 2610.33434](https://arxiv.org/abs/2610.33434)
- A beam-search set planner with section-aware candidate scoring (AiJockey, a lablab.ai hackathon entry) and graph path optimization (a Devpost project) are examples of deterministic set planning that could sit under an LLM — [lablab.ai](https://lablab.ai/u/@architagrawal00080508); [Devpost Translations AI](https://devpost.com/software/translations-ai)
- A search summary mentioned a setup "where the language model never hears a second of audio", meaning it works only from metadata and analysis features (LinkedIn, not retrieved) — gap

### Inferences
- Recommended architecture: an analysis pipeline (beats, key, phrases, stems, energy) writes to a feature database. A planner (LLM plus deterministic scoring and beam search) produces a set plan and transition specs (cue-in, cue-out, technique, bars). A real-time executor in code, or a Mixxx controller script, carries out the spec at beat-quantized times. A verifier or monitor reads back Mixxx state and aborts or repairs. MCP is a good outer interface, but long operations must be asynchronous.

### Gaps
- No public example was found of an LLM DJ that has played a long unattended public set with reported reliability metrics.

## Q5. Legal and licensing (brief)

### Takeaway
An AI DJ is treated like any DJ for public performance. The venue usually holds the PRO licenses (ASCAP, BMI, SESAC, GMR in the US), consumer streaming and purchases do not grant public-performance rights, and livestreams need separate rights. Personal or home use of your own files with Mixxx (GPL) is straightforward.

### Cited Findings
- The venue typically obtains the public performance license, so the DJ should confirm it. For private halls or warehouses the DJ may need their own PRO license — [Ticket Fairy 2026](https://www.ticketfairy.com/blog/music-licensing-royalties-in-2026-keeping-your-venue-legal-and-creators-paid/); [Musosoup](https://musosoup.com/blog/dj-license)
- Buying tracks or holding a streaming subscription does not equal a public-performance license, and livestreaming needs separate composition, recording and (for video) sync rights — [DJ.Studio guide](https://dj.studio/blog/dj-licence); [D.C. Bar](https://dcbar.org/news-events/news/copyright-‘wild-west’-dj-livestreaming-during-quar)
- US PROs: ASCAP, BMI, SESAC, Global Music Rights — [Insurance Canopy](https://www.insurancecanopy.com/blog/what-is-a-dj-license); [US Copyright Office letter on PROs](https://www.copyright.gov/policy/pro-issues/usco-letter-on-issues-related-to-performing-rights-organizations.pdf)
- Mixxx is GPL open source, and the Vande Veire code is AGPL-3.0, which has copyleft implications if you reuse its code in a networked service — [DJ_LANDSCAPE.md](https://github.com/sandraschi/mixx-dj-mcp/blob/master/docs/DJ_LANDSCAPE.md); [aida-ugent/dnb-autodj](https://github.com/aida-ugent/dnb-autodj)

### Inferences
- Streaming-service tracks generally cannot be loaded into Mixxx (and djay blocks stems on Spotify and Apple Music tracks), so a Mixxx AI DJ will rely on locally owned files. That fits personal use; public gigs still depend on venue licensing.

### Gaps
- Not researched: the legal status of AI-generated stem edits or remixes played publicly, EU and UK specifics (PRS/PPL, GEMA), and whether any rule treats an "AI performer" differently.
