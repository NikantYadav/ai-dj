# Mixxx split audio output on Arch Linux + PipeWire

**Goal:** Master output → laptop speakers, Headphones (pre-listen/cue) output → Bluetooth headphones, at the same time.

**Hardware:** Hercules DJControl Inpulse 200 Mk3 (USB, MIDI + its own 4-ch soundcard, unused for this setup), laptop speakers (`C-Media(R) Audio Analog Stereo`), Bluetooth headphones "Airdopes 301".

**Stack:** Mixxx 2.5.6, PipeWire 1.6.8, WirePlumber.

## Root causes (two separate problems)

1. **Mixxx's Sound Hardware preferences were never configured.** `~/.mixxx/mixxx.cfg` had no `output_*` keys at all, so Mixxx just used whatever single default PipeWire sink it fell back to for everything — Master and Headphones collapsed onto one device.
2. **Bluetooth wasn't selectable as an output in Mixxx even after configuring it**, because:
   - Mixxx's Sound API is PortAudio's **ALSA** backend (avoids a known unresolved PipeWire+JACK multi-soundcard clock/sync bug — [mixxxdj/mixxx#13908](https://github.com/mixxxdj/mixxx/issues/13908) — which doesn't apply here since these are output-only devices anyway).
   - `pipewire-alsa` (the package that lets ALSA apps talk to PipeWire at all) was **not installed**.
   - Even after installing it, PipeWire's ALSA compat only registers one **generic** `pcm.pipewire` PCM tied to whatever the *current default* sink is, plus an override of `pcm.!default` — it does **not** auto-generate a named ALSA PCM per PipeWire node/sink. Bluetooth has no real ALSA hardware card (it's a PipeWire-only virtual node), so it structurally never appears in ALSA's device list without an explicit alias.

## Fix

### 1. Install `pipewire-alsa` (and keep the system in sync)

```bash
sudo pacman -Syu pipewire-alsa
```

Use `-Syu` (full sync/upgrade), not a bare `-S` — a partially-updated PipeWire stack (mismatched `pipewire` vs `pipewire-pulse` versions) will block the install with dependency conflicts.

Also install `alsa-utils` for `aplay -L`, useful for verifying device visibility:

```bash
sudo pacman -S alsa-utils
```

### 2. Add named ALSA PCM aliases for specific PipeWire sinks

Get the exact PipeWire node names:

```bash
pactl list sinks | grep Name
```

Create `~/.asoundrc`:

```
pcm.airdopes {
    type pipewire
    playback_node "bluez_output.5F_A2_11_F5_52_9A.1"
    hint {
        show on
        description "Airdopes 301 (Bluetooth headphones)"
    }
}
ctl.airdopes {
    type pipewire
}

pcm.laptop_speakers {
    type pipewire
    playback_node "alsa_output.usb-ASUSTeK_COMPUTER_INC._C-Media_R__Audio-00.analog-stereo"
    hint {
        show on
        description "Laptop Speakers (C-Media Analog Stereo)"
    }
}
ctl.laptop_speakers {
    type pipewire
}
```

Verify with `aplay -L` — you should see `airdopes` and `laptop_speakers` listed alongside `default`/`pipewire`/hardware cards.

The Bluetooth `playback_node` is addressed by the paired device's **MAC address** (`5F_A2_11_F5_52_9A`), which is stable across reboots and reconnects. It only needs updating if you pair a *different* Bluetooth device.

### 3. Configure Mixxx: Preferences → Sound Hardware

- **Sound API:** ALSA
- **Master** output → device `laptop_speakers`, Channels 1-2
- **Headphones** output → device `airdopes`, Channels 1-2
- Apply

Mixxx opens both as independent PortAudio streams; PipeWire handles per-device clocking/resampling automatically (no manual buffer/rate matching needed for output-only devices).

### 4. Reusable launcher: pin the Bluetooth profile before every session

Bluetooth headsets can silently renegotiate from **A2DP** (stereo, hi-fi — what this setup needs) to **HSP/HFP** (mono, call-quality) if something requests a microphone, which would break the headphone cue with no obvious error in Mixxx. `~/.local/bin/mixxx-dj` force-pins A2DP before launch:

```bash
#!/usr/bin/env bash
# Reusable Mixxx launcher: pins Bluetooth headphones to A2DP (stereo hi-fi)
# before starting Mixxx, so pre-listening cue never silently drops to
# mono call-quality audio if something switched the profile.
set -euo pipefail

BT_CARD="bluez_card.5F_A2_11_F5_52_9A"
BT_PROFILE="a2dp-sink"

if pactl list cards short | grep -q "$BT_CARD"; then
    current_profile=$(pactl list cards | awk -v card="$BT_CARD" '
        $0 ~ "Name: "card {found=1}
        found && /Active Profile:/ {print $3; exit}
    ')
    if [[ "$current_profile" != "$BT_PROFILE" ]]; then
        echo "mixxx-dj: switching $BT_CARD to $BT_PROFILE (was: ${current_profile:-unknown})"
        pactl set-card-profile "$BT_CARD" "$BT_PROFILE"
        sleep 1
    fi
else
    echo "mixxx-dj: warning - Bluetooth card $BT_CARD not found (headphones not connected?)" >&2
fi

exec mixxx "$@"
```

```bash
chmod +x ~/.local/bin/mixxx-dj
```

`~/.local/bin` is already on PATH on this machine. Launch Mixxx with `mixxx-dj`, not plain `mixxx`, going forward (or point a desktop launcher/shortcut at it).

## What persists across reboot (nothing needs redoing)

| Piece | Persists? |
|---|---|
| `pipewire-alsa` package | Yes — system package |
| `~/.asoundrc` | Yes — config file |
| Mixxx Master/Headphones device assignment | Yes — `~/.mixxx/mixxx.cfg` |
| `~/.local/bin/mixxx-dj` | Yes — file on disk |
| Bluetooth pairing | Yes, but needs reconnect each session (normal BT behavior — turn headphones on, let them reconnect) |

Routine each session: turn on/reconnect headphones → launch via `mixxx-dj` → Master/Headphones routing works automatically.

## Behavior note (not a bug)

PFL/cue (headphone pre-listen) is **additive** with Master, not exclusive. A deck that's live on Master *and* PFL'd plays in both speakers and headphones simultaneously — that's intentional (cueing up the next track while the current one plays for everyone). To hear a deck in headphones only, pull it off Master first (channel fader down / crossfader away from it), then enable PFL.

## Troubleshooting

- **Device missing from Mixxx dropdown:** check `aplay -L` first — if it's not there, ALSA doesn't see it and Mixxx can't either. Re-check `~/.asoundrc` node name against `pactl list sinks`.
- **Headphones silent after reboot:** headphones probably haven't reconnected yet, or reconnected in HSP/HFP mode. Run `mixxx-dj` (not `mixxx`) — it auto-fixes the profile. Or manually: `pactl set-card-profile bluez_card.5F_A2_11_F5_52_9A a2dp-sink`.
- **Crackle/distortion with multiple soundcards:** make sure Sound API is set to ALSA, not JACK ([mixxxdj/mixxx#13908](https://github.com/mixxxdj/mixxx/issues/13908) is a JACK-specific clock sync bug).
