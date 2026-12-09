#!/bin/bash
# Build the drag-to-Applications installer from dist/Fable.app.
set -euo pipefail
cd "$(dirname "$0")/.."

APP="dist/Fable.app"
VERSION="0.3.1"
DMG="dist/Fable-${VERSION}-arm64.dmg"
STAGE="build/dmg"

if [ ! -d "$APP" ]; then
  echo "Build the app first:  pyinstaller Fable.spec --noconfirm --clean"
  exit 1
fi

# Ad-hoc signature so the bundle is internally consistent on this Mac.
codesign --deep --force --sign - "$APP"

rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

hdiutil create \
  -volname "Fable" \
  -srcfolder "$STAGE" \
  -ov -format UDZO \
  "$DMG"

rm -rf "$STAGE"
echo "Installer ready: $DMG"
