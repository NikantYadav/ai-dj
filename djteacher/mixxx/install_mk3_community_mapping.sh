#!/usr/bin/env bash
# Install the community Inpulse 200 MK3 mapping into ~/.mixxx. Run with Mixxx closed.
set -euo pipefail

REPO=https://github.com/dusan-ivanco/Mixxx_Hercules_DJControl_Inpulse_200_MK3
SRC="$HOME/src/inpulse200mk3"
FILES=(Hercules-DJControl-Inpulse-200-MK3.midi.xml Hercules-DJControl-Inpulse-200-MK3.scripts.js)

if pgrep -x mixxx >/dev/null; then
    echo "Mixxx is running. Quit it first." >&2
    exit 1
fi

if [ -d "$HOME/.mixxx" ]; then
    BACKUP="$HOME/.mixxx.bak-$(date +%F-%H%M%S)"
    cp -a "$HOME/.mixxx" "$BACKUP"
    echo "Backed up ~/.mixxx to $BACKUP"
fi

if [ ! -d "$SRC/.git" ]; then
    mkdir -p "$(dirname "$SRC")"
    git clone "$REPO" "$SRC"
fi

mkdir -p "$HOME/.mixxx/controllers"
for f in "${FILES[@]}"; do
    cp "$SRC/$f" "$HOME/.mixxx/controllers/"
done

cat <<'MSG'
Mapping files installed. Now, in Mixxx:
  1. Preferences > Controllers > select "DJControl Inpulse 200 Mk3 MIDI"
  2. Load mapping "DJControl Inpulse 200 MK3"
  3. Tick "Enabled" and apply
Then press every control once: the mapping is untested on Linux.
MSG
