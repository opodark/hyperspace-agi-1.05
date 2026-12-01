#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
APP_NAME="NeuroPulseMuse"
BUILD_DIR="$SCRIPT_DIR/build"
APP_BUNDLE="$BUILD_DIR/${APP_NAME}.app"
CONTENTS_DIR="$APP_BUNDLE/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
SERVER_DIR="$RESOURCES_DIR/server"

mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"
cp "$SCRIPT_DIR/Info.plist" "$CONTENTS_DIR/Info.plist"

# Bundle self-contained Python engine/HTTP/OSC server inside Resources/server/
rm -rf "$SERVER_DIR"
mkdir -p "$SERVER_DIR/scripts" "$SERVER_DIR/integrations/neuropulse/ui"
cp "$REPO_ROOT/scripts/neuropulse_service.py" "$SERVER_DIR/scripts/neuropulse_service.py"
touch "$SERVER_DIR/integrations/__init__.py"
cp "$REPO_ROOT/integrations/neuropulse/"*.py "$SERVER_DIR/integrations/neuropulse/"
cp "$REPO_ROOT/integrations/neuropulse/ui/index.html" "$SERVER_DIR/integrations/neuropulse/ui/index.html"

SDK_PATH="$(xcrun --show-sdk-path 2>/dev/null || true)"
SDK_FLAGS=()
if [[ -n "$SDK_PATH" ]]; then
  SDK_FLAGS=(-sdk "$SDK_PATH")
fi

swiftc \
  -O \
  -parse-as-library \
  -target arm64-apple-macos14.0 \
  "${SDK_FLAGS[@]}" \
  -framework SwiftUI \
  -framework AppKit \
  -framework CoreBluetooth \
  -framework Foundation \
  "$SCRIPT_DIR/Sources/NeuroPulseProtocol.swift" \
  "$SCRIPT_DIR/Sources/Muse2BluetoothManager.swift" \
  "$SCRIPT_DIR/Sources/WristbandBluetoothManager.swift" \
  "$SCRIPT_DIR/Sources/NeuroPulseMacApp.swift" \
  -o "$MACOS_DIR/$APP_NAME"

if command -v codesign >/dev/null 2>&1; then
  codesign --force --deep --sign - "$APP_BUNDLE" >/dev/null 2>&1 || true
fi

echo "Built Apple Silicon app bundle: $APP_BUNDLE"
