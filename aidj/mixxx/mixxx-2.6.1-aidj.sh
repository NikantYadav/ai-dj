#!/bin/sh
# Patched Mixxx 2.6.1 (adds engine.loadTrack). All arguments are passed through.
# WARNING: without --settings-path this opens and writes to the default
# profile ~/.mixxx.
exec "$HOME/.local/opt/mixxx-2.6.1-aidj/bin/mixxx" "$@"
