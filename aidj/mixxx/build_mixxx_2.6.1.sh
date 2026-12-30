#!/usr/bin/env bash
# Build Mixxx 2.6.1 with engine.loadTrack(group, path) into a user prefix (no sudo).
# Needs the Arch mixxx build dependencies except benchmark and microsoft-gsl,
# plus git, cmake, ninja and network access (GSL and libdjinterop are downloaded).
# Override: WORK (build tree), PREFIX (install dir), JOBS (default 4).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${WORK:-$HOME/.cache/aidj-mixxx-build}
PREFIX=${PREFIX:-$HOME/.local/opt/mixxx-2.6.1-aidj}
JOBS=${JOBS:-4}
PATCH=$HERE/patches/0001-engine-loadTrack.patch
mkdir -p "$WORK"

[ -d "$WORK/src" ] || git clone --depth 1 --branch 2.6.1 https://github.com/mixxxdj/mixxx "$WORK/src"
[ -d "$WORK/gsl-src" ] || git clone --depth 1 --branch v5.0.1 https://github.com/microsoft/GSL "$WORK/gsl-src"

cmake -S "$WORK/gsl-src" -B "$WORK/gsl-build" -DGSL_TEST=OFF -DCMAKE_INSTALL_PREFIX="$WORK/gsl-prefix"
cmake --install "$WORK/gsl-build"

# Apply the patch once (a successful reverse check means it is already applied).
git -C "$WORK/src" apply --reverse --check "$PATCH" 2>/dev/null || git -C "$WORK/src" apply "$PATCH"

[ -d /usr/lib/taglib1/pkgconfig ] && export PKG_CONFIG_PATH=/usr/lib/taglib1/pkgconfig
cmake -S "$WORK/src" -B "$WORK/build" -G Ninja -W no-dev \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_PREFIX_PATH="$WORK/gsl-prefix" \
    -DBUILD_TESTING=OFF -DBUILD_BENCH=OFF
cmake --build "$WORK/build" -j"$JOBS"
cmake --install "$WORK/build"
echo "Installed: $PREFIX/bin/mixxx"
