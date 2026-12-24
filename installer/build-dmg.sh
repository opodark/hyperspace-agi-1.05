#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# HyperSpace Node v1.06 — macOS Native .app + .dmg Builder (Zero Docker)
#
# Genera:
#   installer/dist/HyperSpace-Node.app
#   installer/dist/HyperSpace-Node-v1.06-macos.dmg
#
# Uso:
#   ./installer/build-dmg.sh
set -euo pipefail

VERSION="1.06"
APP_NAME="HyperSpace-Node"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST_DIR="$SCRIPT_DIR/dist"
STAGE_DIR="$DIST_DIR/dmg-stage"
APP_DIR="$STAGE_DIR/${APP_NAME}.app"
DMG_PATH="$DIST_DIR/${APP_NAME}-v${VERSION}-macos.dmg"

echo "=== HyperSpace Node v${VERSION} — Build macOS .app / .dmg ==="

rm -rf "$STAGE_DIR" "$DIST_DIR/${APP_NAME}.app" "$DMG_PATH"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources/app/onboarding" "$APP_DIR/Contents/Resources/app/scripts" "$APP_DIR/Contents/Resources/app/installer" "$APP_DIR/Contents/Resources/app/config" "$APP_DIR/Contents/Resources/app/.agents"

# Bundle lightweight native onboarding + copilot + catalog + tray + router + hub launcher
cp "$REPO_ROOT/onboarding/catalog.py" "$APP_DIR/Contents/Resources/app/onboarding/"
cp "$REPO_ROOT/onboarding/tray_monitor.py" "$APP_DIR/Contents/Resources/app/onboarding/"
cp "$REPO_ROOT/onboarding/node_copilot.py" "$APP_DIR/Contents/Resources/app/onboarding/"
cp "$REPO_ROOT/onboarding/server.py" "$APP_DIR/Contents/Resources/app/onboarding/"
cp "$REPO_ROOT/onboarding/wizard.html" "$APP_DIR/Contents/Resources/app/onboarding/"
cp "$REPO_ROOT/onboarding/requirements.txt" "$APP_DIR/Contents/Resources/app/onboarding/"
cp "$REPO_ROOT/scripts/start-hub-native.sh" "$APP_DIR/Contents/Resources/app/scripts/"
cp "$REPO_ROOT/scripts/node_v1_router.py" "$APP_DIR/Contents/Resources/app/scripts/"
cp "$REPO_ROOT/installer/hyperspace-tray.py" "$APP_DIR/Contents/Resources/app/installer/"
if [[ -d "$REPO_ROOT/config" ]]; then
  cp -R "$REPO_ROOT/config/"* "$APP_DIR/Contents/Resources/app/config/" 2>/dev/null || true
fi
if [[ -d "$REPO_ROOT/.agents/skills" ]]; then
  cp -RL "$REPO_ROOT/.agents/skills" "$APP_DIR/Contents/Resources/app/.agents/skills" 2>/dev/null || true
fi
chmod +x "$APP_DIR/Contents/Resources/app/scripts/start-hub-native.sh" "$APP_DIR/Contents/Resources/app/installer/hyperspace-tray.py"

# Info.plist
cat > "$APP_DIR/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>${APP_NAME}</string>
  <key>CFBundleDisplayName</key>
  <string>HyperSpace Node</string>
  <key>CFBundleIdentifier</key>
  <string>ai.hyperspace.node</string>
  <key>CFBundleVersion</key>
  <string>${VERSION}</string>
  <key>CFBundleShortVersionString</key>
  <string>${VERSION}</string>
  <key>CFBundleExecutable</key>
  <string>${APP_NAME}</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

# Native launcher executable (starts dockerless Onboarding + Copilot, opens browser)
cat > "$APP_DIR/Contents/MacOS/${APP_NAME}" <<'LAUNCHER'
#!/usr/bin/env bash
set -euo pipefail

CONTENTS_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RES_APP="$CONTENTS_DIR/Resources/app"
PORT="${HYPERSPACE_ONBOARDING_PORT:-8088}"
URL="http://127.0.0.1:${PORT}"

# If launched inside a HyperSpace workspace, start the full native Hub too
DEFAULT_REPO="${HYPERSPACE_REPO_DIR:-$HOME/hyperspace-agi-1.04}"
PY=""
if [[ -x "$DEFAULT_REPO/.venv/bin/python" ]]; then
  PY="$DEFAULT_REPO/.venv/bin/python"
else
  PY="$(command -v python3 || command -v python || true)"
fi

if [[ -x "$DEFAULT_REPO/scripts/start-hub-native.sh" ]]; then
  "$DEFAULT_REPO/scripts/start-hub-native.sh" start >/tmp/hyperspace-node.log 2>&1 || true
else
  # Standalone lightweight mode: run bundled Onboarding + Dynamic /v1 Router on loopback
  if [[ -n "$PY" ]]; then
    if ! lsof -nP -iTCP:8889 -sTCP:LISTEN >/dev/null 2>&1; then
      nohup "$PY" "$RES_APP/scripts/node_v1_router.py" --host 0.0.0.0 --port 8889 >/tmp/hyperspace-router.log 2>&1 &
    fi
    if ! lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
      (
        cd "$RES_APP/onboarding"
        nohup "$PY" -m uvicorn server:app --host 127.0.0.1 --port "$PORT" --workers 1 >/tmp/hyperspace-onboarding.log 2>&1 &
      )
    fi
  fi
fi

# Start Menu Bar Tray Monitor if pystray + pillow are installed
if [[ -n "$PY" ]] && "$PY" -c "import pystray, PIL" >/dev/null 2>&1; then
  if ! pgrep -f "hyperspace-tray.py" >/dev/null 2>&1; then
    nohup "$PY" "$RES_APP/installer/hyperspace-tray.py" >/tmp/hyperspace-tray.log 2>&1 &
  fi
fi

# Wait briefly for Onboarding UI then open default browser
for _ in $(seq 1 20); do
  if curl -sSf --max-time 1 "${URL}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.3
done
open "$URL"
LAUNCHER
chmod +x "$APP_DIR/Contents/MacOS/${APP_NAME}"

# Copy .app directly to dist/ for quick testing
cp -R "$APP_DIR" "$DIST_DIR/${APP_NAME}.app"

# Add Applications symlink for drag-and-drop DMG install
ln -s /Applications "$STAGE_DIR/Applications"

# Build compressed macOS DMG with built-in hdiutil
hdiutil create -volname "HyperSpace Node v${VERSION}" -srcfolder "$STAGE_DIR" -ov -format UDZO "$DMG_PATH" >/dev/null
rm -rf "$STAGE_DIR"

echo "[OK] App : $DIST_DIR/${APP_NAME}.app"
echo "[OK] DMG : $DMG_PATH ($(du -h "$DMG_PATH" | cut -f1))"
