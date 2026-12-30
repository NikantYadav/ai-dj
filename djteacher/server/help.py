"""Static text for the UI: doctor guidance and lesson titles."""
from __future__ import annotations

SOUND_DEVICE_HINT = (
    "If Mixxx shows a sound-device dialog (for example because Bluetooth headphones are not "
    "connected), controllers stay offline until you dismiss it."
)

DOCTOR_HELP = {
    "mixxx_version": "Upgrade Mixxx to 2.5.7 or later when you can. Older versions can report a "
                     "wrong beat position just after a seek. You can still practise meanwhile.",
    "mixxx_running": "Start Mixxx after this teacher app is running (Mixxx only finds the "
                     "teacher's virtual controller at startup). " + SOUND_DEVICE_HINT,
    "controller_port": "Plug in the Hercules Inpulse with its USB cable, then restart the teacher "
                       "app. Without it your button timing can't be measured.",
    "telemetry_mapping": "Quit Mixxx, press the Install button here, then start Mixxx again.",
    "inpulse_mapping": "Run djteacher/mixxx/install_mk3_community_mapping.sh, then pick the "
                       "DJControl Inpulse 200 MK3 mapping in Mixxx under "
                       "Preferences > Controllers.",
    "virtual_port_name": "The teacher's virtual MIDI port has a name Mixxx hides. This is a bug "
                         "in the teacher's configuration, not something to change in Mixxx.",
    "rate_range": "In Mixxx, open Preferences > Decks and set the pitch (tempo) slider range to "
                  "10% or more. The beatmatching drills need it.",
    "recording_dir": "In Mixxx, open Preferences > Recording and choose a folder that exists, so "
                     "you can listen back to your attempts.",
    "telemetry_live": "The teacher hears nothing from Mixxx. Check that Mixxx was started after "
                      "this app and that the telemetry mapping is installed. " + SOUND_DEVICE_HINT,
    "sound_device": SOUND_DEVICE_HINT,
}

# Teaching order, titles from the section headings of reports/AI DJ teacher with Mixxx.md
LESSONS: tuple[tuple[str, str], ...] = (
    ("L0", "L0 — Keep the meters green and match loudness"),
    ("L1", "L1 — Count, map and cue: beats, bars, phrases"),
    ("L2", "L2 — The fade and the basic beatmix"),
    ("L3", "L3 — Cuts: cut on the one, dropmix, end-to-end"),
    ("L4", "L4 — Bass swap"),
    ("SB", "Strand B — Beatmatching by ear, alongside Lessons 2–8"),
    ("L5", "L5 — Filter fade"),
    ("L6", "L6 — Echo out"),
    ("L7", "L7 — Loop blend: stretch a short intro or outro"),
    ("L8", "L8 — Spinback and brake"),
    ("L9", "L9 — Bollywood-grade prep: variable-tempo grids, BPM gaps and half-time"),
    ("L10", "L10 — Harmonic choices"),
    ("L11", "L11 — Selection, energy, full run-throughs and record-and-review"),
    ("OPT", "Optional — Scratching basics"),
)
