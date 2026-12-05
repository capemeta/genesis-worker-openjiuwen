#!/bin/bash
# genesis WorkPal - macOS DMG Builder (Apple Silicon arm64)
# Double-click on macOS Finder or run: bash build-macos.command [--test] [--frontend-only]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=================================================="
echo "  genesis WorkPal - macOS DMG Builder"
echo "=================================================="
echo ""

if [ "$(uname -s)" != "Darwin" ]; then
    echo "[ERROR] macOS DMG can only be built on macOS." >&2
    exit 1
fi

if [ "$(uname -m)" != "arm64" ]; then
    echo "[ERROR] Only Apple Silicon (arm64) macOS builds are supported." >&2
    exit 1
fi

echo "Running: NOSIGN=${NOSIGN:-1} bash scripts/build-electron-exe.sh $*"
echo ""

NOSIGN="${NOSIGN:-1}" bash "$SCRIPT_DIR/scripts/build-electron-exe.sh" "$@"

echo ""
echo "=================================================="
echo "  [OK] Build succeeded! Output is in dist/"
echo "=================================================="
