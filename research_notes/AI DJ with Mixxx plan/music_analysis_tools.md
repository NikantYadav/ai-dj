# Open-Source Music Analysis (MIR) Tools for an AI DJ (state as of Dec 2026)

Scope: track-analysis tools for an AI DJ that mixes in Mixxx 2.6. The user's library is mostly Bollywood, Punjabi, romantic Hindi pop and electronic music. Research date: 2026-12-28. Any claim marked "(search summary)" came from a search-result summary and was not checked against the full text.

## 1. Beat and downbeat tracking (madmom, Beat This!, BeatNet, All-In-One, Essentia, librosa; tempo octave errors)

### Takeaway
Beat This! (CPJKU, ISMIR 2024, MIT code and weights) is the best general-purpose offline beat and downbeat tracker available. It reaches 89.1 beat F1 and 78.3 downbeat F1 on GTZAN without a DBN, has a CLI and Python API, and installs with pip. All-In-One (MIT) gives slightly weaker beats but adds structure labels in the same pass. madmom is still the reference DBN and key toolkit, but its PyPI release (0.16.1) breaks on Python 3.10+ and NumPy 1.24+. For DJ beatgrids, continuity matters more than F1. Beat This! without a DBN has lower continuity (CMLt) than DBN systems, so a grid-fitting post-process is needed.

### Cited Findings
**Beat This! (Foscarin, Schlüter, Widmer, ISMIR 2024)**
- Code and published weights are MIT. Some training files are copyrighted or under limited CC licenses, and users must judge whether that affects them. — [GitHub CPJKU/beat_this](https://github.com/CPJKU/beat_this)
- Install: PyTorch 2.0+, then `pip install tqdm einops soxr rotary-embedding-torch` and `pip install beat-this`. ffmpeg is needed for non-WAV input. — [GitHub](https://github.com/CPJKU/beat_this)
- Python: `File2Beats(checkpoint_path="final0", device="cuda", dbn=False)(path)` returns beats and downbeats. `Audio2Beats` takes tensors and `Audio2Frames` returns logits. CLI: `beat_this in.mp3 -o out.beats`. It accepts directories, `--gpu=-1` forces CPU, `--float16` may speed up recent GPUs, and `--touch-first --skip-existing` allows parallel batch runs. `--dbn` enables optional DBN post-processing and needs a madmom fork. — [GitHub](https://github.com/CPJKU/beat_this)
- Checkpoints: `final0` is the default (about 78 MB). The `small*` variants are about 8.1 MB. The main model has about 20M parameters and the small one about 2M. — [GitHub](https://github.com/CPJKU/beat_this); [paper HTML](https://arxiv.org/html/2407.21658)
- Training data is multi-dataset and includes solo instruments, pieces with time-signature changes, and classical music with high tempo variation. The authors say the model "can still fail on difficult and underrepresented genres" and "performs worse on continuity metrics". — [arXiv abstract 2407.21658](https://arxiv.org/abs/2407.21658)

GTZAN test set (Table 2 of the paper):

| System | Beat F1 | Beat CMLt | Beat AMLt | Downbeat F1 | Downbeat CMLt | Downbeat AMLt | Source |
|---|---|---|---|---|---|---|---|
| Hung et al. (with DBN) | 88.7 | 81.2 | 92.0 | 75.6 | 71.5 | 88.1 | [paper](https://arxiv.org/html/2407.21658) |
| Beat This! main (no DBN) | 89.1 | 79.8 | 89.8 | 78.3 | 67.3 | 79.1 | [paper](https://arxiv.org/html/2407.21658) |
| Beat This! small (~2M params) | 88.8 | 79.4 | 89.0 | 77.2 | 65.3 | 78.0 | [paper](https://arxiv.org/html/2407.21658) |
| Beat This! with DBN | 88.1 | 80.5 | 91.1 | 77.4 | 73.3 | 87.8 | [paper](https://arxiv.org/html/2407.21658) |

- 8-fold cross-validation, beat F1 / downbeat F1: Ballroom 97.5/95.3, Harmonix 95.8/90.7, RWC Pop 96.1/93.7, Beatles 94.5/88.8, HJDB 98.2/96.6, Candombe 99.7/99.7, RWC Classical 77.1/66.3, SMC 62.7/–, ASAP 76.3/61.2. Results are weakest on classical, piano (ASAP) and the hard SMC set. — [paper HTML](https://arxiv.org/html/2407.21658)
- Removing shift-tolerant loss and positive weights drops validation beat/downbeat F1 from 92.6/85.4 to 79.5/68.7. — [paper HTML](https://arxiv.org/html/2407.21658)
- The paper does not report octave-error rates. AMLt accepts half- or double-time predictions, and the authors question whether AMLt fairly captures these errors. — [paper HTML](https://arxiv.org/html/2407.21658)
- The paper gives no inference speed, only training time (4–8 h). — [paper HTML](https://arxiv.org/html/2407.21658)
- Evaluating on files from the training datasets gives unfairly high results. Use GTZAN or held-out folds. — [GitHub](https://github.com/CPJKU/beat_this)

**All-In-One (Kim & Nam, WASPAA 2023, `allin1`)**
- Outputs tempo (BPM), beats, downbeats, beat positions within the bar, and segments labelled start/end/intro/outro/break/bridge/inst/solo/verse/chorus. It can also output 100 FPS activations and embeddings. License: MIT. — [GitHub mir-aidj/all-in-one](https://github.com/mir-aidj/all-in-one)
- Install: PyTorch, then NATTEN (manual download on Linux, build from source on Windows), madmom from git, then `pip install allin1`. Audio is read through Demucs (it source-separates internally). The default model `harmonix-all` is an 8-model ensemble. — [GitHub](https://github.com/mir-aidj/all-in-one)
- Speed: 10 songs (33 min of audio) took 73 s on an RTX 4090 with an i9-10940X. — [GitHub](https://github.com/mir-aidj/all-in-one)
- Failure mode: MP3 decoding can shift timing by about 20–40 ms depending on the decoder, against a 70 ms beat tolerance. The authors recommend converting to WAV first. — [GitHub](https://github.com/mir-aidj/all-in-one)
- Harmonix results from its own paper: beat F1 .958, downbeat F1 .915, segment HR.5F .660, PWF .738, Sf .769. For comparison, SpecTNT-TCN scored .953/.908 and Beat Transformer .954/.898. — [arXiv HTML 2307.16425](https://arxiv.org/html/2307.16425v1)
- Python: `allin1.analyze('file.wav', out_dir='./struct')` writes JSON. — [GitHub](https://github.com/mir-aidj/all-in-one)

**BeatNet (Heydari et al., 2021)**
- A CRNN with particle filtering. It supports streaming (microphone), real-time and online (causal) modes, plus an offline mode that uses madmom's DBN. Input must be 22,050 Hz. License: CC-BY-4.0. It depends on librosa and madmom. The README says madmom 0.16.1 breaks with Python ≥3.10 and NumPy ≥1.24, and suggests Python 3.9 or patching madmom. — [GitHub mjhydri/BeatNet](https://github.com/mjhydri/BeatNet)
- The README gives no accuracy numbers. — [GitHub](https://github.com/mjhydri/BeatNet)

**madmom**
- `pip install madmom` gives 0.16.1, which fails on newer Python (a `collections` import error). Workarounds are pinning NumPy below 2 (for example 1.19.5 on Py3.8) or installing from git (`pip install git+https://github.com/CPJKU/madmom`). — [madmom-users group](https://groups.google.com/g/madmom-users/c/uDTvNLXYHbI); [issue #469 mirror](https://git.tdem.in/CPJKU/madmom/issues/469); [madmom-onnx PyPI](https://pypi.org/project/madmom-onnx/)
- Other projects patch madmom for `np.float` aliases. — [HF BeatNet commit](https://huggingface.co/spaces/teamup-tech/BeatNet/commit/a52103d6198d4e5a414f934b792ff2b6837f9b3e)
- **madmom licensing:** source code is BSD, but **model and data files are CC BY-NC-SA 4.0**. For commercial use, contact Gerhard Widmer. This covers the DBN beat models and the CNN key model. Dependencies: numpy, scipy, cython, mido; ffmpeg for non-WAV input. — [madmom README](https://raw.githubusercontent.com/CPJKU/madmom/main/README.rst)

**Other GTZAN figures (search summaries; protocols differ, so not like-for-like)**
- Online/causal beat F-measure on GTZAN (from the 1D state-space paper's Table 1): BeatNet 75.44, Böck FF 74.18, Böck ACF 64.63, Aubio 57.09. BeatNet's downbeat F is 46.49. — [arXiv 2111.00704](https://arxiv.org/pdf/2111.00704) (search summary)
- Offline beat F on GTZAN (BeatFM paper, Table I): TCN 88.5, Beat Transformer 88.5, Beat This 88.9, MERT-based 87.3, MusicFM-based 86.1. The snippet table was garbled, so treat the column assignments as tentative. — [arXiv 2508.09790](https://arxiv.org/pdf/2508.09790) (search summary)
- A 2026 crowdsourced, globally diverse beat-tracking benchmark (GlobalTap) exists and may cover non-Western music. I did not read it. — [arXiv 2611.11137](https://arxiv.org/pdf/2611.11137) (search summary, unread)

**Essentia TempoCNN (global and local tempo)**
- Classifies tempo into 256 classes from 30 to 286 BPM. It outputs global tempo, local tempo and local tempo probabilities from 11,025 Hz audio. It was trained on Extended Ballroom, LMDTempo and MTGTempo. Variants are deepsquare-k16, deeptemp-k4 and deeptemp-k16 (Schreiber & Müller, ISMIR 2018). — [Essentia models](https://essentia.upf.edu/models.html)
- Essentia models are CC BY-NC-SA 4.0 (non-commercial). The library is AGPLv3, and commercial licences come from MTG/UPF. — [Essentia licensing](https://essentia.upf.edu/licensing_information.html)

**Mixxx's own analyzer (the baseline the AI DJ replaces or supplements)**
- Settings are "Assume constant tempo (Recommended)" (on forces a constant grid; off shows the raw grid for variable-tempo tracks), "Fast Analysis" (first minute only), and re-analysis options. — [Mixxx 2.6 manual: Beat Detection](https://manual.mixxx.org/2.6/en/chapters/preferences/beat_detection)
- "Even a 0.02 BPM error can make the grid drift on long tracks." If the detected BPM is close to an integer, the manual advises setting it to that integer. — [Mixxx manual](https://manual.mixxx.org/2.6/en/chapters/preferences/beat_detection)
- The track context menu can rescale BPM to 50/66/75/133/150/200% to fix octave errors by hand. — [Mixxx 2.6 manual: Library](https://manual.mixxx.org/2.6/en/chapters/library.html)
- Mixxx imports Serato beatgrids and cues from file tags, and rekordbox beatgrids, cues and loops from a USB export. These are possible injection paths for externally computed grids. The library is stored in `mixxxdb.sqlite`. — [Mixxx 2.6 manual: Library](https://manual.mixxx.org/2.6/en/chapters/library.html)

### Inferences
- **Recommended:** Beat This! `final0` on GPU, or `small0` on CPU, as the primary beat and downbeat source. Store the raw beat list. Then fit a constant-tempo grid by linear regression of beat index against time, and measure residual drift. If the residual stays within about ±20 ms over the track, write a constant grid with the BPM rounded to the nearest 0.01, or to an integer when within 0.02 (per Mixxx's advice). Otherwise mark the track "variable tempo" and keep the raw beats. This covers live-played older Bollywood songs.
- The DBN raises downbeat CMLt from 67.3 to 73.3 and AMLt from 79.1 to 87.8, at a cost of about 1 F1 point. For DJ grids, continuity is the property that matters. A reasonable rule is to run with `dbn=True` (or your own constant-tempo fit) for 4/4 dance tracks, and without it for rubato or tempo-varying tracks.
- **Octave errors:** none of the sources give octave-error rates for these models. Practical mitigation is to compare Beat This!'s BPM with TempoCNN's global estimate and All-In-One's tempo. Then apply genre priors (EDM 120–130, Bhangra and Punjabi often faster, romantic Hindi slow) and finally a pairwise check during mixing: if two tracks' BPMs are close to a 2:1 ratio, treat them as compatible at half or double time.
- Running both All-In-One and Beat This! gives two independent beat estimates. Where they disagree on BPM or downbeat phase, flag the track for review.
- Use Mixxx's own analysis only as a fallback. Its BPM-multiplier menu shows that octave errors are common enough to need a UI fix.

### Gaps
- I found no like-for-like offline GTZAN F-measure for madmom's DBN tracker, Essentia (RhythmExtractor2013 / BeatTrackerMultiFeature) or librosa `beat_track`. BeatNet has only an online figure (75.44, search summary). Hung et al. (88.7/75.6) is the only offline DBN baseline from primary text. GlobalTap (arXiv 2611.11137) should be checked for non-Western results.
- No inference speed is published for Beat This!, on CPU or GPU.
- No octave-error statistics exist for any model on pop or dance music.
- Whether Mixxx 2.6's built-in beat detector is still Queen Mary DSP was not confirmed in the 2.6 manual. The manual only says "ultra-precise BPM and beat detector".

## 2. Structure / phrase / section segmentation and cue-point detection

### Takeaway
SongFormer (ASLP-lab, 2025) is now the strongest open structure model. On SongFormBench-Harmonix it scores HR.5F 0.703 and label accuracy 0.807, against All-In-One's 0.596 and 0.740 on the same benchmark. All-In-One is easier to install and gives beats and sections together. Neither model has a "drop" label. For DJ cue points, CUE-DETR (ETH, ISMIR 2024, MIT) is the only learned open model, and it is trained on EDM only. Phrase boundaries (8/16/32 bars) are best derived by counting downbeats and snapping section boundaries and cues to the bar grid.

### Cited Findings
**SongFormer (Hao et al., arXiv 2510.02797, 2025; v3 April 2026)**
- It fuses short (30 s) and long (420 s) window self-supervised features from MuQ and MusicFM. A learned source embedding lets it train on heterogeneous, noisy labels. The authors find that Gemini 2.5 Pro's temporal resolution is too coarse for precise boundaries. — [arXiv HTML](https://arxiv.org/html/2510.02797v2) (search summary)
- Labels: intro, verse, chorus, bridge, inst, outro, silence, and pre-chorus (mapped to verse in evaluation). There is no "drop" label. — [GitHub aslp-lab/songformer](https://github.com/aslp-lab/songformer)
- Code is CC-BY-4.0. No licence is stated for the weights, and it depends on MuQ and MusicFM submodules with their own licences. — [GitHub](https://github.com/aslp-lab/songformer)
- Install: clone with submodules, Python 3.10 conda environment, `pip install -r requirements.txt`, then `python utils/fetch_pretrained.py`. A `weights_only=False` patch may be needed in MusicFM. It offers a Gradio app, batch `infer.sh`, an HF Space and `from_pretrained`. It was tested on Ubuntu 22.04 and "runs locally on single GPU". The authors report 2–4 s per song on an NVIDIA L40, excluding model load. — [GitHub](https://github.com/aslp-lab/songformer)

| Method | Harmonix ACC | Harmonix HR.5F | Harmonix HR3F | CN ACC | CN HR.5F | CN HR3F | Source |
|---|---|---|---|---|---|---|---|
| All-In-One | 0.740 | 0.596 | 0.730 | 0.834 | 0.563 | 0.771 | [SongFormer GitHub](https://github.com/aslp-lab/songformer) |
| LinkSeg-7Labels | 0.780 | 0.630 | 0.762 | 0.828 | 0.518 | 0.757 | [same](https://github.com/aslp-lab/songformer) |
| Gemini 2.5 Pro | 0.748 | 0.423 | 0.813 | 0.806 | 0.412 | 0.833 | [same](https://github.com/aslp-lab/songformer) |
| SongFormer (HX+E+H+G) | 0.807 | 0.696 | 0.780 | 0.891 | 0.688 | 0.851 | [same](https://github.com/aslp-lab/songformer) |

- These are the authors' own benchmark numbers. All-In-One's own paper reports HR.5F .660 on Harmonix ([arXiv 2307.16425](https://arxiv.org/html/2307.16425v1)), against 0.596 on SongFormBench-Harmonix. The evaluation setups differ, so the numbers are not directly comparable.
- SongFormBench includes a 100-song Chinese MSA set ("CN" columns), which is the first non-Western pop structure benchmark found. — [HF SongFormBench](https://huggingface.co/datasets/ASLP-lab/SongFormBench/blob/main/README.md?code=true) (search summary)
- The HeartMuLa music foundation model (2026) used SongFormer to annotate structure. — [arXiv 2601.10547](https://arxiv.org/pdf/2601.10547) (search summary)

**MSAF (Music Structure Analysis Framework)**
- Classic, non-deep boundary algorithms: sf, foote, olda, scluster, cnmf, cc, siplca, vmo, cbm and cnn. Labelling: fmc2d, scluster, cnmf, cc, siplca, vmo. MIT licence, `pip install msaf`, `msaf.process("song.mp3", labels_id="fmc2d")`. The GitHub page shows no releases. — [GitHub urinieto/msaf](https://github.com/urinieto/msaf)

**Cue-point detection**
- Zehren, Alunno & Bientinesi (2020) use a rule-based method built from interviews with professional DJs. Their points were evaluated against a curated manually annotated dataset and judged individually. "About 96% of the points generated by our methodology are of good quality for use in a DJ mix." That is a judged-acceptability figure, not F1. — [arXiv 2007.08411](https://arxiv.org/abs/2007.08411)
- CUE-DETR (Argüello, Lanzendörfer, Wattenhofer, ISMIR 2024) is a fine-tuned DETR object detector on mel spectrograms (128 mels, 22.05 kHz, about 11 s windows). Its EDM-CUE dataset has 4,710 EDM tracks, 21,461 cues (4.6 per track) and tempos of 95–190 BPM, taken from four professional DJs' rekordbox libraries. — [arXiv HTML 2407.06823](https://arxiv.org/html/2407.06823v1)
- Results at one-beat tolerance (F1): CUE-DETR r8 0.39 and r16 0.36, against Mixed In Key 10 at 0.22 and Automix at 0.13. With 16-bar phrase alignment, CUE-DETR scores 0.46 against MIK's 0.16. — [arXiv HTML](https://arxiv.org/html/2407.06823v1)
- Limitations: EDM only, club-DJ annotations, a suppression radius fixed to the median tempo, and extra high-scoring predictions at 4-bar intervals. — [arXiv HTML](https://arxiv.org/html/2407.06823v1)
- Code is MIT, with the checkpoint on HF `disco-eth/cue-detr`. Run `python cue_points.py -t audio_dir` (flags `-s` sensitivity, `-r` minimum cue distance). It needs Python 3.11.9, accepts **only MP3** input, and writes `_cue_points.txt`. — [GitHub ETH-DISCO/cue-detr](https://github.com/ETH-DISCO/cue-detr)
- A related paper does zero-shot DJ-tool retrieval with speech activity, music structure and CLAP embeddings. — [arXiv 2411.12209](https://arxiv.org/pdf/2411.12209) (search summary)

### Inferences
- **Phrase grid recipe:** take downbeats from Beat This! or All-In-One. Choose the phrase anchor as the downbeat nearest the first strong onset or the first SongFormer/All-In-One boundary. Then number the bars, which puts phrase boundaries every 8, 16 or 32 bars from the anchor. Snap every predicted section boundary and cue to the nearest bar and prefer multiples of 8 bars. Where a model boundary lands 1–2 bars away from a 16-bar line, trust the grid for EDM and trust the model for Bollywood, where verses are often irregular.
- **Intro and outro:** use the SongFormer or All-In-One `intro` and `outro` segments as mix-in and mix-out regions. Cross-check them with the vocal-activity curve (section 4) for a "beat-only, no vocals" property.
- **"Drop" or "chorus energy peak":** no open model labels drops. Derive them from an energy curve (RMS or loudness per bar, low-frequency energy from the drums and bass stems) combined with a chorus or inst label after a low-energy break.
- **CUE-DETR fits the electronic part of the library.** For Bollywood, expect weaker output and use structure-plus-grid rules (a Zehren-style rule base). CUE-DETR's MP3-only input conflicts with a WAV analysis cache, so keep the original MP3 path or transcode.
- **Licence chain:** SongFormer's code is CC-BY, but it loads MuQ, whose weights are CC-BY-NC 4.0 (section 5). That makes SongFormer effectively non-commercial.

### Gaps
- I found no structure or cue benchmark on Indian film music.
- SongFormer's CPU speed and VRAM needs are not published.
- The full Zehren rule set was not extracted; only the abstract was verified.
- I did not find whether newer 2026 structure models beyond SongFormer exist with public weights.

## 3. Key detection (Essentia profiles, KeyFinder, madmom CNN, newer models; Camelot)

### Takeaway
The best open key estimators are the madmom CNN (Korzeniowski) and Deezer's self-supervised S-KEY (2025), both at about 71–74% MIREX weighted score on GiantSteps (EDM). Essentia's EDM profiles are close behind on EDM but can collapse on pop. `edmm` scores 70.1 on GiantSteps but 28.9 on Billboard pop because it effectively disables major keys. For a mixed Bollywood and electronic library, use a genre-robust model (madmom CNN or S-KEY) or Essentia `bgate`/`edma`, never `edmm` as a global default. Also expect Western key labels to fit raga-based melodies only loosely.

### Cited Findings
Korzeniowski & Widmer CNN (EUSIPCO 2017; shipped in madmom), MIREX weighted score / % correct:

| Test set | CNN trained on EDM (GS-MTG) | CNN trained on pop (Billboard) | CNN both | EDM^A (Essentia edma-style) | EDM^M (edmm-style) | EDM^T | QM (Queen Mary) | Source |
|---|---|---|---|---|---|---|---|---|
| GiantSteps (EDM) | 74.3 / 67.9 | 57.3 / 47.0 | 69.2 / 61.9 | 65.6 / 57.8 | 70.1 / 63.7 | 44.6 / 33.6 | 50.4 / 39.6 | [arXiv 1706.02921](https://arxiv.org/pdf/1706.02921) |
| Billboard test (pop/rock) | 72.8 / 62.5 | 83.9 / 77.1 | 79.7 / 70.8 | 78.7 / 70.8 | 28.9 / 14.6 | 75.4 / 66.7 | 60.9 / 52.1 | [arXiv 1706.02921](https://arxiv.org/pdf/1706.02921) |

- Cross-genre errors are mostly relative and parallel-key (mode) confusion. — [arXiv 1706.02921](https://arxiv.org/pdf/1706.02921)
- S-KEY (Deezer, 2025, self-supervised) MIREX scores: FMAKv2 72.1 (60k songs) / 73.2 (1M songs), GTZAN 70.9 / 74.4, GiantSteps 71.7 / 72.1. The madmom CNN on the same sets scores 73.1 / 67.9 / 71.0. madmom's GiantSteps result is lower than its original paper (74.6). — [arXiv HTML 2501.12907](https://arxiv.org/html/2501.12907v2)
- S-KEY code is MIT, but the bundled weights `skey/models/skey.pt` are for **non-commercial research only**. It is not on PyPI yet: install with `poetry install`, then run `poetry skey path/to/audio --device cpu|cuda|mps` (a directory gives a CSV), or call `from skey import detect_key`. — [GitHub deezer/s-key](https://github.com/deezer/s-key)
- STONE (ISMIR 2024) is a self-supervised key-signature model, and 24-STONE scores 57.9 MIREX on FMAKv2. It is insensitive to modulations within a key signature. — [arXiv 2501.12907](https://arxiv.org/html/2501.12907v2); [STONE arXiv](https://arxiv.org/html/2407.07408v3)
- Essentia `KeyExtractor` defaults to `profileType='bgate'`. Options include krumhansl, temperley, shaath, noland, edma, edmm, braw, bgate, diatonic and more. — [Essentia KeyExtractor](https://essentia.upf.edu/reference/std_KeyExtractor.html)
- Profile semantics: krumhansl "should work generally well for pop"; shaath is Krumhansl tuned for popular and electronic music (the KeyFinder lineage); edma is derived from an EDM corpus and "normally outperform[s] Shaath's"; edmm is manually tuned and "tends to label major-mode tracks as minor"; braw and bgate come from a Beatport subset, with bgate zeroing the four least relevant elements; diatonic suits ambient and non-functional music. Outputs are key, scale, strength and `firstToSecondRelativeStrength`, usable as a confidence value. — [Essentia Key](https://essentia.upf.edu/reference/std_Key.html)
- Faraldo's EDM key scripts (Essentia-based) are public. — [GitHub angelfaraldo/edmkey](https://www.github.com/angelfaraldo/edmkey)
- Mixxx added libKeyFinder (by Ibrahim Sha'ath, GPL) in 2.3. The 2.3 announcement says it outperformed the Queen Mary key analyzer. — [Mixxx news 2021](https://mixxx.org/news/2021-04-08-new-in-2-3-keyfinder) (search summary)
- Mixxx supports a Lancelot (Camelot-like) key column sort and a fuzzy `~key:` search for harmonically compatible keys. — [Mixxx 2.6 manual: Library](https://manual.mixxx.org/2.6/en/chapters/library.html)
- For Indian art music, tonic identification is a separate task. Multi-pitch plus machine-learning methods reach about 90% average accuracy across six datasets (Gulati et al., 2014). Essentia ships `TonicIndianArtMusic` with a default search range of 100–375 Hz. — [CompMusic Gulati et al.](https://compmusic.upf.edu/node/323) (search summary); [Essentia TonicIndianArtMusic](https://essentia.upf.edu/reference/std_TonicIndianArtMusic.html)

### Inferences
- **Recommended:** run the madmom CNN key (`madmom.features.key.CNNKeyRecognitionProcessor`) and Essentia `KeyExtractor(profileType='bgate')` and/or `edma`. Accept the key when they agree, or agree up to relative major/minor, which maps to the same Camelot number. Where they disagree, mark the key "low confidence" and down-weight harmonic rules for that track. S-KEY is an alternative. Licence note: madmom's key model is CC BY-NC-SA and the S-KEY weights are non-commercial research only. For a commercial product, the only permissive options found are the GPL KeyFinder and Essentia profiles, where the Essentia library is AGPL unless licensed from MTG.
- **Camelot conversion** is a fixed 24-entry lookup: 8B = C major, 5A = C minor, and so on. Relative major/minor share a number. Compatible moves are ±1 on the number in the same letter, or a switch of letter on the same number. The mapping is standard music theory; I fetched no source for it.
- Bollywood and Hindi pop often use modal or raga-derived melodies (for example Phrygian- or harmonic-minor-like scales). A major/minor label may be a loose fit, so the tonic matters more than the mode. Because relative and parallel confusions dominate errors, a "same tonic, or ±1 Camelot" rule is more robust than strict mode matching.
- Pitch shifts from tempo changes (Mixxx keylock off) change the effective key. Compute the key-after-tempo-change at mix time.

### Gaps
- I found no primary-source accuracy numbers for libKeyFinder, Essentia `bgate`, or Mixxx's current default key analyzer in 2.6.
- No key-detection benchmark on Bollywood or Punjabi music exists in the sources found.
- The STONE ISMIR numbers per dataset were not extracted.

## 4. Energy / loudness / mood / danceability / vocal presence

### Takeaway
Essentia's TensorFlow model zoo (Discogs-EffNet, MAEST and MusiCNN backbones with heads) covers danceability, mood (happy, sad, aggressive, relaxed, party, acoustic, electronic), arousal/valence, voice/instrumental, voice gender, approachability, engagement, and 400/519 Discogs styles. All of it is CC BY-NC-SA 4.0, so free only for non-commercial use. Loudness should use ITU-R BS.1770 / EBU R128 via pyloudnorm (MIT). Frame-level energy and vocal presence are best computed from separated stems (section 6).

### Cited Findings
- Essentia models: Discogs-EffNet (several contrastive variants), MAEST (5/10/20/30 s; `discogs-maest-30s-pw-519l`), MSD-MusiCNN, AudioSet-VGGish, OpenL3. Classifier heads: Discogs400/519 genre, MTG-Jamendo genre (87) and mood/theme (56), danceability, the 2-class moods (aggressive, happy, party, relaxed, sad), MIREX 5-cluster moods, approachability, engagement, and arousal/valence regression (DEAM, emoMusic, MuSe; 1–9 scale). — [Essentia models](https://essentia.upf.edu/models.html)
- Voice/instrumental, voice gender (female/male), mood acoustic, mood electronic and tonal/atonal are 2-class softmax heads, each available on VGGish, YAMNet, Discogs-EffNet, MusiCNN and OpenL3 backbones. — [Essentia models](https://essentia.upf.edu/models.html)
- The models page gives no accuracy figures. — [Essentia models](https://essentia.upf.edu/models.html)
- Licences: models are CC BY-NC-SA 4.0, the library is AGPLv3, and a proprietary licence is available from MTG. — [Essentia licensing](https://essentia.upf.edu/licensing_information.html)
- Install: `pip install essentia` (Linux). The `essentia-tensorflow` PyPI latest is 2.1b6.dev1438 (May 19, 2026, pre-release), with wheels listed only for CPython 3.14 on Linux x86-64 and macOS 15+. There are no Windows wheels, and the page does not mention GPU. — [PyPI essentia-tensorflow](https://pypi.org/project/essentia-tensorflow/); [Essentia install](https://essentia.upf.edu/installing.html)
- Windows Python bindings are "not supported yet", so use WSL. — [Essentia install](https://essentia.upf.edu/installing.html)
- pyloudnorm implements ITU-R BS.1770-4 integrated loudness, normalisation, and an "attempt" at EBU Tech 3342 loudness range (LRA). MIT licence, `pip install pyloudnorm`. Usage: `pyln.Meter(rate).integrated_loudness(data)`. — [GitHub pyloudnorm](https://github.com/csteinmetz1/pyloudnorm)

### Inferences
- Per-track features to store: integrated LUFS, loudness range and true peak (the Mixxx gain trim target), per-bar RMS and LUFS-short-term curves, a low-band (<150 Hz) energy curve, and spectral centroid per bar as a "brightness" proxy. Add Essentia heads: danceability, the mood 2-class probabilities, arousal/valence, voice/instrumental, and Discogs style top-k.
- A per-bar "energy level 1–10" (like Mixed In Key's energy) can be built from normalised loudness plus arousal plus danceability. Calibrate it on the user's own library, because the heads were trained on Western catalogues.
- For **vocal activity per bar**, a separated vocal stem with an RMS threshold is more reliable and time-precise than the clip-level voice/instrumental head. That head works on several-second patches and gives presence but not exact boundaries.
- The CPython-3.14-only wheel listing for the latest essentia-tensorflow suggests pinning an older release or using a dedicated environment. I did not verify which older versions ship wheels for 3.10–3.12.

### Gaps
- No accuracy numbers for the Essentia danceability, mood or voice heads were found.
- I found no evaluation of these heads on Indian music.
- Microsoft CLAP or text-prompted zero-shot mood tagging was not researched.
- No dedicated open singing-voice activity detection model (frame-level) was researched beyond stem-energy thresholding.

## 5. Audio embeddings for similarity / "does this track mix well after that one"

### Takeaway
No benchmark directly ranks embeddings for DJ transition compatibility. Options are Discogs-EffNet or MAEST (Essentia, style-aware, cheap, CC BY-NC-SA), MERT-v1-330M (CC BY-NC 4.0), MuQ (MIT code, CC-BY-NC weights), and LAION-CLAP (CC0 code, adds text-audio queries). The only DJ-specific study found used MERT for transition paths. In practice, combine an embedding similarity with hard musical constraints (BPM, key, energy) and learn weights from the user's own mixes.

### Cited Findings
- MERT-v1-330M is CC BY-NC 4.0, 24 kHz, 330M parameters, 24 layers with 1024-dimensional features, 75 Hz frame rate, pre-trained on 5 s segments, and loaded with HF `AutoModel(..., trust_remote_code=True)`. — [HF m-a-p/MERT-v1-330M](https://huggingface.co/m-a-p/MERT-v1-330M)
- MuQ-large-msd-iter has MIT code and **CC-BY-NC 4.0 weights**, about 300M parameters, 24 kHz, and installs with `pip install muq`. The open checkpoint (trained on MSD) "may not match the performance reported in the paper". MuQ-MuLan (about 700M) is the text-audio variant. — [HF OpenMuQ](https://huggingface.co/OpenMuQ/MuQ-large-msd-iter)
- LAION-CLAP code is CC0-1.0, `pip install laion-clap`, 48 kHz. Music checkpoints include `music_audioset_epoch_15_esc_90.14.pt` (HTSAT-base). The checkpoint licence is not stated on GitHub. — [GitHub LAION-AI/CLAP](https://github.com/LAION-AI/CLAP)
- Essentia Discogs-EffNet and MAEST embeddings are trained on Discogs style metadata, including artist, label and release contrastive variants. They are CC BY-NC-SA. — [Essentia models](https://essentia.upf.edu/models.html)
- A 2025 Audio Mostly paper (Sabancı University) used MERT embeddings with graph-based playlist arrangement to find transition paths, and reports beating plain crossfades. Those are the authors' own results. — [Sabancı repository](https://research.sabanciuniv.edu/52373/1/AI_DJ_AM2025.pdf) (search summary)
- An AES study used OpenL3 and a complex autoencoder on DJ mixes with transition timestamps. It notes DJs rely on audition to pick complementary tracks. — [QMUL DJ Timbre Tool](https://comma.eecs.qmul.ac.uk/assets/pdf/DJ_Timbre_Tool_AES_Paper.pdf) (search summary)
- DJ track selection can be framed as sequential recommendation, and no automatic transition system has matched human DJs. — [TIME 2025, Dagstuhl](https://drops.dagstuhl.de/storage/00lipics/lipics-vol355-time2025/html/LIPIcs.TIME.2025.20/LIPIcs.TIME.2025.20.html) (search summary)
- CLAP has been used for zero-shot DJ-tool retrieval via text prompts. — [arXiv 2411.12209](https://arxiv.org/pdf/2411.12209) (search summary)

### Inferences
- **Embedding choice:** Discogs-EffNet (track-mean embedding) for style similarity, since it is cheap and already in the Essentia pipeline. Add CLAP for text queries ("romantic acoustic Hindi", "dhol-heavy bhangra") that an LLM-driven DJ agent can issue. MERT or MuQ are worth it only if you fine-tune a transition-compatibility head on mixes. All of these except LAION-CLAP code are non-commercial.
- Compute embeddings on the **intro and outro windows** (for example the last and first 16 bars), not only track-level means. Transition compatibility depends on the overlapping sections.
- A learned scorer (logistic or GBDT) over features (|ΔBPM| with octave folding, Camelot distance, Δenergy, embedding cosine of outro→intro, vocal-overlap flags) can be trained from the user's own historical Mixxx play history (`mixxxdb.sqlite` play counts and sessions) or from public DJ-mix datasets.

### Gaps
- I found no benchmark comparing MERT, MuQ, MusicFM, CLAP, OpenL3 or EffNet on a transition-compatibility task.
- MuQ, MERT and MusicFM MARBLE scores were not extracted.
- MusicFM, Microsoft CLAP and OpenL3 licences and details were not researched.
- I found no evaluation of any embedding on Indian music similarity.

## 6. Source separation / stems (Demucs, RoFormers, audio-separator, SCNet) and NI STEM files for Mixxx 2.6

### Takeaway
For vocal/instrumental splits, BS-RoFormer and Mel-RoFormer checkpoints (run through `audio-separator`, MIT wrapper) are the best open models. For full 4-stem output (drums/bass/other/vocals, which NI Stems need), Demucs `htdemucs` / `htdemucs_ft` (MIT, about 9.0 dB SDR on MUSDB-HQ) is still the standard, though the official repo has been archived since Jan 2025. CPU separation runs at about 1.5× track duration, so separate selectively. Mixxx 2.6.0 (released 21 Dec 2026) plays `.stem.mp4` files with per-stem mute, volume and quick-effects but cannot create them. `stemgen` builds them.

### Cited Findings
**Demucs**
- The repo has been archived since 1 Jan 2025 and is "not maintained anymore". Fixes go to the adefossez/demucs fork. License: MIT. — [GitHub facebookresearch/demucs](https://github.com/facebookresearch/demucs)
- htdemucs scores 9.00 dB SDR on MUSDB-HQ (4-stem average). htdemucs_ft is about 4× slower and "might be a bit better" (9.0 in the table). The 9.20 sparse model is unreleased. htdemucs_6s adds guitar and piano, with piano "heavy bleeding". — [GitHub](https://github.com/facebookresearch/demucs)
- Speed and memory: CPU takes about 1.5× the track duration. GPU needs at least 3 GB, about 7 GB with defaults. `--segment` is capped at 7.8 s for HT models, `--shifts` multiplies runtime, and `--two-stems=vocals` gives karaoke mode. — [GitHub](https://github.com/facebookresearch/demucs)
- Mixxx GSoC 2025 work converted Demucs v4 (HT) to ONNX. — [Mixxx news (Anmol Mishra)](https://mixxx.org/news/author/anmol-mishra) (search summary)

**RoFormer family and audio-separator**
- `audio-separator` (nomadkaraoke) supports MDX-Net (ONNX), VR, Demucs and MDXC/RoFormer, with BS-RoFormer as the default. Install `pip install "audio-separator[gpu]"` (CUDA 11.8/12.2) or `[cpu]`; Apple Silicon uses MPS/CoreML. Python ≥3.10, ffmpeg needed. The wrapper is MIT and asks users to credit UVR for UVR-trained models. — [GitHub python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
- Listed scores: `model_bs_roformer_ep_317_sdr_12.9755.ckpt` vocals 12.9 / instrumental 17.0, `vocals_mel_band_roformer.ckpt` 12.6, `melband_roformer_big_beta4.ckpt` 12.5, and drums via `htdemucs_ft` 10.1. The test set behind these listing numbers is not stated. — [GitHub](https://github.com/nomadkaraoke/python-audio-separator)
- RoFormer overlap defaults changed in 0.47.0 to 4–6× more passes, so `--mdxc_overlap` trades quality for speed. `--chunk_duration` limits memory. — [GitHub](https://github.com/nomadkaraoke/python-audio-separator)
- The Mel-Band RoFormer paper (MUSDB18-HQ, no extra data) reports vocal SDR of 11.21 for Mel-RoFormer against 10.78 for BS-RoFormer at L=6, and 11.60 against 11.02 at L=9. Mel-RoFormer is weaker on bass (9.64 against 11.43). — [arXiv 2310.01809](https://arxiv.org/html/2310.01809v1) (search summary)
- SCNet scores 9.89 dB vocals (10.08M parameters) and SCNet-large 10.86 (41.2M), per a third-party table in the SubRoformer paper. — [arXiv 2611.08130](https://arxiv.org/pdf/2611.08130) (search summary)
- Note: SDR figures above come from different test protocols. Demucs is a 4-stem average, the RoFormer paper figures are vocals only, and the audio-separator figures are listing scores. Do not rank them in one column.

**NI Stems and Mixxx 2.6**
- Mixxx 2.6.0 was released 21 Dec 2026 with stable stem support. Stems load like normal tracks, with per-stem Mute, Volume and Quick Effect controls, controller mapping, and stacked or overlapping stem waveforms. There is no built-in separation. — [UbuntuHandbook](https://ubuntuhandbook.org/index.php/2026/12/mixxx-2-6-0-released-with-stem-mixing-support/)
- Mixxx reads NI `.stem.mp4` (AAC or ALAC via FFmpeg) holding the full mix plus drums, bass, melody and vocals. NI Stem Creator's own mastering option is reported as unsupported. — [DigitalDJTips](https://www.digitaldjtips.com/mixxx-2-6-stems/) (search summary); [Mixxx GSoC 2024 STEM post](https://mixxx.org/news/2024-08-26-STEM-Mixing)
- `jclsn/stemgen` is a Python CLI that runs Demucs (`generate`, with `--model htdemucs_ft` suggested) or builds a stem file from existing stems (`create --mastered --drum --bass --other --vocal`). `axeldelafosse/stemgen` uses Demucs v4 plus ni-stem and needs ffmpeg, sox and mutagen. There is also a Docker image `aclmb/stemgen` and the Windows StemMaker (MIT). — [GitHub jclsn/stemgen](https://github.com/jclsn/stemgen); [GitHub axeldelafosse/stemgen](https://github.com/axeldelafosse/stemgen); [NI forum StemMaker](https://community.native-instruments.com/discussion/52182/stemmaker-free-open-source-windows-tool-to-batch-convert-your-music-into-traktor-stem-files) (search summary)

### Inferences
- **Hybrid recipe:** use a RoFormer for vocals (best vocal SDR) and Demucs `htdemucs_ft` for drums, bass and other from the instrumental. Pack the result with `stemgen create` into `.stem.mp4`. This gives Mixxx 2.6 per-stem control for "acapella over instrumental" and for muting vocals of the outgoing track during an overlap, which avoids vocal clashes.
- Analysis uses of stems: a vocal-activity map per bar from the vocal stem's RMS, a drum-only onset envelope for more robust beat tracking on dense Bollywood arrangements (an option, not benchmarked), and bass energy for drop and energy curves. Even when you do not export stems, these features can be cached.
- **Compute budget (inference):** Demucs on CPU at 1.5× realtime is about 6 min per 4-min track. That is about 100 h per 1,000 tracks and about 1,000 h per 10,000 tracks. Separating the whole library on CPU is impractical. Separate only tracks shortlisted for a set, or do it on a GPU.

### Gaps
- No primary-source GPU throughput (tracks/min) for RoFormer or Demucs on consumer GPUs was found.
- SCNet code and licence were not checked.
- The exact NI stem metadata that Mixxx needs was not verified beyond `.stem.mp4` with 4 stems.
- The current status and licence of the stemgen forks was not verified.

## 7. Lyrics / vocal transcription (Whisper) for vocal sections and language

### Takeaway
Whisper is a usable but unreliable tool for lyrics and language ID on songs. Its automatic language detection on music is often wrong, it hallucinates on non-speech and music, and the large-v3 model did not beat v2 on lyrics. For vocal-section detection, stem energy is better. Whisper (run on the separated vocal stem with the language forced) is useful mainly for language tags (Hindi, Punjabi, English) and lyric keywords.

### Cited Findings
- On a lyrics benchmark, Whisper performs "relatively well" despite not being designed for lyrics. Supplying the known language yields a sizeable WER drop, which implies Whisper's own language detection is often wrong on songs, especially non-English. Whisper v3 did not beat v2 (WER 27.9 → 32.6 in the +lang setting). — [arXiv 2408.06370 (Jam-ALT readability benchmark)](https://arxiv.org/pdf/2408.06370) (search summary)
- One 2025 paper reports state-of-the-art open-source results on Jam-ALT by using source separation with Whisper. Another study found separated vocals can significantly degrade long-form transcription. The sources conflict on whether separation helps. — [arXiv 2506.15514](https://arxiv.org/html/2506.15514v1) (search summary)
- Whisper hallucinations are common on non-speech audio. A 2026 paper reports a hallucination rate of 86.88% for large-v3 on its non-speech test set, reduced to 27.33% with SAE steering. — [arXiv 2606.07473](https://arxiv.org/pdf/2606.07473) (search summary); [arXiv 2501.11378](https://arxiv.org/pdf/2501.11378) (search summary)
- LyricWhiz combines Whisper with GPT-4 for multilingual zero-shot lyrics transcription. — [arXiv 2306.17103](https://arxiv.org/html/2306.17103v1) (search summary)

### Inferences
- Use Whisper only on vocal-stem regions that stem RMS has already marked as vocal. This limits hallucination. Get the language from metadata or ID3 tags when available, and fall back to Whisper language-ID by majority vote over several vocal chunks.
- Lyrics keywords ("dil", "ishq", "nachle") could feed mood and theme tags for an LLM-driven set planner. That is optional and low priority.

### Gaps
- No evaluation of Whisper on Hindi or Punjabi sung vocals was found.
- Whisper speed figures were not researched (faster-whisper, whisper.cpp).

## 8. Performance on Indian music (Bollywood, Punjabi/Bhangra, Hindi pop)

### Takeaway
No benchmark exists for beat, tempo, key or structure on Bollywood or Bhangra. The closest evidence is from Carnatic classical music. There, off-the-shelf Beat This! dropped to 71.3 beat F and 27.6 downbeat F, but fine-tuning on Carnatic data lifted it to 90.3 and 66.8. Western-trained trackers mostly get beats right but miss downbeats and the meter in Indian rhythms. Expect to audit downbeats and grids on the user's library, and consider fine-tuning Beat This! on a few hundred hand-corrected Bollywood tracks.

### Cited Findings
Carnatic Music Rhythm dataset (CMR_f), F-measure % (Prabhu, arXiv 2509.11241, Sept 2025):

| Model | Beat F | Downbeat F | Source |
|---|---|---|---|
| DBN baseline BP-HMM | 71.8 | 44.0 | [arXiv HTML](https://arxiv.org/html/2509.11241) |
| DBN baseline BP-AMPF | 82.5 | 57.4 | [arXiv HTML](https://arxiv.org/html/2509.11241) |
| TCN off-the-shelf | 77.1 | 28.9 | [arXiv HTML](https://arxiv.org/html/2509.11241) |
| TCN fine-tuned | 80.7 | 52.9 | [arXiv HTML](https://arxiv.org/html/2509.11241) |
| TCN from scratch | 84.6 | 63.9 | [arXiv HTML](https://arxiv.org/html/2509.11241) |
| Beat This! off-the-shelf | 71.3 | 27.6 | [arXiv HTML](https://arxiv.org/html/2509.11241) |
| Beat This! fine-tuned | 90.3 | 66.8 | [arXiv HTML](https://arxiv.org/html/2509.11241) |

- Reasons given: rhythmic structure differs from Western music. Long cycles matter (ādi cycle median 5.4 s). Most ādi and rūpaka tracks fall between 50 and 100 BPM, and possible half-tempo annotation was raised but not resolved. Percussion phase offsets (eḍupu) cause half-beat errors. Metric modulation and double-tempo percussion also cause failures. The paper found "no conclusive evidence" linking performance to tempo or cycle length. — [arXiv HTML](https://arxiv.org/html/2509.11241)
- Earlier CompMusic work (Srinivasamurthy, Holzapfel, Serra, 2014) evaluated state-of-the-art beat, meter and downbeat methods on annotated Turkish and Indian datasets. Bayesian meter trackers were later generalised to long cycles for Hindustani music (ICASSP 2016). Informed tracking with tāla or tempo priors improves downbeats most (ISMIR 2017). — [UPF repository](https://repositori.upf.edu/items/f04e3ccb-1030-4f68-be17-9519e78aa2dd) (search summary); [CompMusic informed meter tracking](https://compmusic.upf.edu/ar/informed-meter-tracking) (search summary); [ISMIR 2017 paper](https://archives.ismir.net/ismir2017/paper/000093.pdf) (search summary)
- The Hindustani Music Rhythm dataset (CompMusic, IIT Bombay/UPF) covers 10–370 MPM and suits taal, sama, beat and tempo tasks. Access is restricted and must be requested. — [Zenodo HMR](https://zenodo.org/records/1264742) (search summary)
- A 2022 ISMIR late-breaking paper on Indian song hit prediction had to build its own dataset with Spotify API features (key, mode, tempo), because no Indian popular-music collection was available. — [ISMIR 2022 LBD](https://archives.ismir.net/ismir2022/latebreaking/000001.pdf) (search summary)
- SongFormBench-CN (Chinese pop) is the only non-Western pop structure benchmark found. On it, All-In-One scores ACC 0.834 and SongFormer 0.891. — [SongFormer GitHub](https://github.com/aslp-lab/songformer)
- Tonic identification for Indian art music reaches about 90% average (Gulati et al.). — [CompMusic](https://compmusic.upf.edu/node/323) (search summary)

### Inferences
- Bollywood and Punjabi pop produced since about 2000 is mostly DAW-produced on a click, often in 4/4 with dhol or tabla loops. Western-trained trackers should do reasonably well there. The weaker cases are likely older (pre-2000) film songs played live without a click (tempo drift), tracks with rubato ālāp intros, and tracks in 6/8 or dadra/keherwa feels. That is a hypothesis, not a measured result.
- **Mitigations:**
  - Store per-track tempo-stability metrics (residual from the constant-grid fit, and TempoCNN local tempo variance).
  - Never force a constant grid on high-residual tracks.
  - For those tracks, use mixing styles that do not need beat-sync: cuts on phrase ends, echo-out, or a filter fade.
  - Allow half and double tempo for Bhangra against EDM, since a 2:1 ratio is common.
- **Fine-tuning path:** Beat This! publishes its training code, and fine-tuning gave +19 beat F and +39 downbeat F on Carnatic data. A few hundred hand-corrected Bollywood/Punjabi tracks (correct the grids in Mixxx, then export) could give a similar gain.
- Key detection on raga-based film songs: rely on the tonic, and treat the mode as uncertain (see section 3).

### Gaps
- No beat, tempo, key or structure benchmark on Bollywood, Punjabi or Bhangra music exists in the sources found. This is the largest evidence gap.
- I found no Hindustani or film-music fine-tuned public beat model.
- No measured data on tempo drift in older Bollywood recordings was found.

## 9. Batch-processing pipeline design, caching and runtime for 1,000–10,000 tracks

### Takeaway
Use a staged, cached pipeline: decode once, then run cheap features on all tracks and expensive ones (stems, SongFormer, Whisper) only on tracks that need them. Give each tool its own Python environment, because their Python version needs conflict. On a consumer laptop with an NVIDIA GPU, beats, key, Essentia heads and structure for 10k tracks is a matter of hours to about a day. Full-library stem separation on CPU is not feasible, at roughly 1,000 h.

### Cited Findings
- Python version and dependency constraints differ by tool:
  - BeatNet/madmom: Python 3.9, or a patched madmom on newer versions. — [BeatNet](https://github.com/mjhydri/BeatNet)
  - SongFormer: Python 3.10. — [SongFormer](https://github.com/aslp-lab/songformer)
  - CUE-DETR: Python 3.11.9, MP3 input only. — [cue-detr](https://github.com/ETH-DISCO/cue-detr)
  - audio-separator: Python ≥3.10. — [audio-separator](https://github.com/nomadkaraoke/python-audio-separator)
  - Latest essentia-tensorflow wheels: CPython 3.14 only. — [PyPI](https://pypi.org/project/essentia-tensorflow/)
  - All-In-One: NATTEN plus madmom from git. — [all-in-one](https://github.com/mir-aidj/all-in-one)
- Published speed figures:
  - All-In-One: 33 min of audio in 73 s on an RTX 4090. — [all-in-one](https://github.com/mir-aidj/all-in-one)
  - SongFormer: 2–4 s/song on an L40, excluding model load. — [SongFormer](https://github.com/aslp-lab/songformer)
  - Demucs: about 1.5× duration on CPU, 3–7 GB VRAM on GPU. — [Demucs](https://github.com/facebookresearch/demucs)
- Beat This! supports parallel batch processing via `--touch-first --skip-existing`, plus `--float16`. — [beat_this](https://github.com/CPJKU/beat_this)
- MP3 decoder offsets of 20–40 ms affect beat timing. — [all-in-one](https://github.com/mir-aidj/all-in-one)
- Mixxx analysis is CPU-heavy and should run before a set. — [Mixxx manual](https://manual.mixxx.org/2.6/en/chapters/library.html)

### Inferences
**Runtime estimates.** These are inferences, assuming 4-min tracks and extrapolating from published figures on server or desktop GPUs. A laptop GPU (RTX 3060/4060 class) is likely 2–4× slower than an RTX 4090 or L40.

| Stage | Basis | 1,000 tracks | 10,000 tracks |
|---|---|---|---|
| All-In-One (beats + sections) | 7.3 s/song on RTX 4090 | ~2 h (4090) / ~4–8 h laptop GPU | ~20 h / ~40–80 h |
| SongFormer | 2–4 s/song on L40 | ~0.6–1.1 h (L40) | ~6–11 h |
| Demucs 4-stem, CPU | 1.5× duration ≈ 6 min/track | ~100 h | ~1,000 h |
| Beat This!, Essentia heads, key, loudness | no published speed | Gap | Gap |

**Recommended pipeline**
1. **Decode stage:** use ffmpeg to produce 44.1 kHz WAV (or float32 .npy) once per file. Key it by audio-content hash (for example a hash of decoded PCM, or a Chromaprint fingerprint) so renames and retags do not trigger re-analysis. Check the decoded beat offset against Mixxx's own decoder on a few files, because of the MP3 offset issue.
2. **Tier 1, all tracks:**
   - Beat This! for beats and downbeats.
   - Constant-grid fit plus a drift metric.
   - TempoCNN global and local tempo for the octave cross-check.
   - madmom CNN key plus Essentia `bgate` key, with agreement used as confidence.
   - pyloudnorm LUFS and LRA, and per-bar energy curves.
   - Essentia Discogs-EffNet embedding with heads (danceability, moods, arousal/valence, voice/instrumental, genre).
   - All-In-One sections, which also gives a second beat estimate.
3. **Tier 2, on demand:**
   - SongFormer structure, for better boundaries.
   - CUE-DETR for electronic tracks.
   - RoFormer vocal stem plus Demucs stems, then `stemgen` to `.stem.mp4`, for tracks in upcoming sets.
   - Vocal-activity per bar from stems.
   - Whisper language ID on vocal regions.
   - CLAP, MERT or MuQ embeddings, if needed.
4. **Storage:** keep an SQLite or Parquet feature store keyed by `(audio_hash, tool, tool_version, params)`. Save per-bar arrays as .npy. Record tool versions so you can re-run selectively when a better model appears.
5. **Write-back to Mixxx:** write BPM, key and grid into `mixxxdb.sqlite` with Mixxx closed, or inject through Serato or rekordbox-format tags, which Mixxx imports. Also lock the BPM in Mixxx so its re-analysis does not overwrite the AI grid. Mixxx's "re-analyse beatgrids imported from other DJ software" setting must stay off.
6. **Environments:** one environment per tool family, for example a `py39-madmom/beatnet` environment, a `py310-songformer/allin1` environment, a `py311-cue-detr` environment, and an `essentia-tf` environment. Orchestrate them with a job queue that reads and writes the shared feature store.

**Licence summary for a commercial path:**
- Safe (MIT, CC0 or CC-BY code and weights): Beat This!, Demucs, audio-separator wrapper, pyloudnorm, MSAF, CUE-DETR (MIT code), LAION-CLAP code, BeatNet code (CC-BY).
- Caveat: All-In-One (MIT) and BeatNet both depend on madmom. Their own weights are permissive, but any madmom model files they load (for example the DBN) are CC BY-NC-SA. Beat This! with `dbn=False` avoids madmom entirely.
- Non-commercial: madmom models, including the CNN key (CC BY-NC-SA). Essentia models (CC BY-NC-SA). MERT (CC BY-NC). MuQ weights (CC-BY-NC), and therefore SongFormer. S-KEY weights (non-commercial research only).
- Essentia library: AGPL. KeyFinder: GPL. Checkpoint licences for community RoFormer models vary.

### Gaps
- No published throughput exists for Beat This!, Essentia TF heads, the madmom key CNN or RoFormer on laptop CPUs or GPUs. Benchmark on the target machine with 20–50 tracks before planning.
- I did not verify how Mixxx 2.6 handles direct database writes of beats (my unverified prior understanding is that beats are stored as a serialised protobuf blob in `mixxxdb.sqlite`). That is the integration risk to check in the Mixxx source.
