"""Offline audio analysis (runs inside .venv-analysis): songs -> FeatureStore.

  python -m aidj.analysis run [--only PATH] [--force]
  python -m aidj.analysis report
  python -m aidj.analysis audit-sheet

Keep this module free of heavy imports: torch / demucs / beat_this are imported lazily.

Times in the JSON are in the ANALYSIS timebase (ffmpeg decode, which trims MP3 encoder
delay). Add decoder_offset_s to get Mixxx time.
"""
ANALYSIS_VERSION = "3"
