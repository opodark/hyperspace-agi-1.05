#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home}"
export ANDROID_HOME="${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}"
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/cmdline-tools/latest/bin:$JAVA_HOME/bin:$PATH"

echo "Building Wear OS Watch APK (:app), WFF Watch Face APK (:watchface) & Phone Companion APK (:mobile)..."
cd "$SCRIPT_DIR"
./gradlew assembleDebug

WEAR_APK="$SCRIPT_DIR/app/build/outputs/apk/debug/app-debug.apk"
PHONE_APK="$SCRIPT_DIR/mobile/build/outputs/apk/debug/mobile-debug.apk"
WATCHFACE_APK="$SCRIPT_DIR/watchface/build/outputs/apk/debug/watchface-debug.apk"
RELEASES_DIR="$SCRIPT_DIR/../releases"

if [[ -f "$WEAR_APK" ]]; then
  echo "✔ Wear OS Watch APK: $WEAR_APK"
  ls -lh "$WEAR_APK"
  [[ -d "$RELEASES_DIR" ]] && cp "$WEAR_APK" "$RELEASES_DIR/neuropulse-wear-debug.apk"
fi

if [[ -f "$WATCHFACE_APK" ]]; then
  echo "✔ WFF Watch Face APK: $WATCHFACE_APK"
  ls -lh "$WATCHFACE_APK"
  [[ -d "$RELEASES_DIR" ]] && cp "$WATCHFACE_APK" "$RELEASES_DIR/neuropulse-watchface-debug.apk"
fi

if [[ -f "$PHONE_APK" ]]; then
  echo "✔ Android Phone Companion APK: $PHONE_APK"
  ls -lh "$PHONE_APK"
  [[ -d "$RELEASES_DIR" ]] && cp "$PHONE_APK" "$RELEASES_DIR/neuropulse-mobile-debug.apk"
fi
