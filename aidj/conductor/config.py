"""Tunables of the conductor in one place (every value is a default; tests override some)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class ConductorConfig:
    # --- timing
    tick_s: float = 0.01                 # live loop period (100 Hz)
    half_tick_s: float = 0.005           # fire when the target is closer than lookahead + this
    play_lookahead_beats: float = 0.125  # start_b fires this early so quantize snaps forward
    late_play_after_s: float = 0.015     # B has no pre-roll (position ~ 0): fire this long AFTER the beat
    latency_s: float = 0.0               # extra position extrapolation for transport latency
    max_extrapolate_s: float = 2.0       # never extrapolate a snapshot further than this
    stale_s: float = 0.5                 # snapshot older than this -> "stale" (logged, counted)
    jump_tol_s: float = 0.10             # observed-vs-extrapolated difference that counts as a seek
    snap_to_mixxx_grid: bool = True      # refine start_b against Mixxx's own beat_distance
    state_settle_s: float = 0.06         # a snapshot must be this much newer than a command to prove it
    # --- loading
    early_prep: bool = True              # run load/cue_b as soon as the plan is armed
    load_timeout_s: float = 6.0
    load_gap_s: float = 0.55             # never load one deck twice within 0.5 s
    max_load_attempts: int = 2           # one retry
    eject_timeout_s: float = 1.5
    eject_margin_s: float = 0.25         # re-eject only on a snapshot this much newer than the last eject
    duration_tol_s: float = 0.5
    cue_tolerance_s: float = 0.08
    cue_timeout_s: float = 2.0
    # --- executor / fallbacks
    cue_deadline_beats: float = 32.0     # B must be CUED this long before start_b, else L1
    late_arm_grace_s: float = 6.0        # plans armed inside that window get this long to cue
    start_confirm_s: float = 0.8         # B must report play=1 this long after start_b
    l1_fade_beats: int = 16              # crossfade length (8-16), shorter when A has no room
    l1_min_lead_s: float = 1.5
    l1_on_plan_error_min_play_s: float = 30.0
    max_retargets: int = 2               # B failed to load with lots of runway: try another track this often
    l3_beats: float = 24.0               # A this close to its end with nothing ready -> loop
    l3_loop_beats: int = 8
    enable_l2: bool = False              # [AutoDJ] fade_now: implemented, UNTESTED live -> off
    # --- watchdog
    silence_vu: float = 0.01
    silence_s: float = 1.5
    silence_warmup_s: float = 3.0
    underrun_log_interval_s: float = 1.0
    # --- tempo
    restore_gap: float = 0.04            # restore native tempo when |bpm/file_bpm - 1| <= this
    restore_beats: int = 64
    # --- effects
    echo: Literal["off", "auto", "on"] = "off"   # "off": degrade echo_out to a cut (safe default)
    echo_mix: float = 0.6
    # --- session
    start_s: float = 0.0                 # where the first track starts (analysis seconds)
    min_play_s: float = 0.0              # 0 -> read the planner's weights
    backup_energy: int = 5
    planner_threaded: bool = False       # live: planner calls run on a worker thread
    planner_warn_ms: float = 50.0
