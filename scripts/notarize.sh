#!/bin/bash
# Sign, notarize and staple the app so macOS opens it with no warning.
#
# Needs a paid Apple Developer account. One-time setup:
#   xcrun notarytool store-credentials fable \
#     --apple-id "you@example.com" --team-id TEAMID --password "app-specific-password"
#
# Then: ./scripts/notarize.sh
set -euo pipefail
cd "$(dirname "$0")/.."

APP="dist/Fable.app"
DMG="$(ls -t dist/Fable-*-arm64.dmg | head -1)"
IDENTITY="${FABLE_SIGN_IDENTITY:-Developer ID Application}"
PROFILE="${FABLE_NOTARY_PROFILE:-fable}"

if [ ! -d "$APP" ]; then
  echo "Build the app first: pyinstaller Fable.spec --noconfirm --clean"
  exit 1
fi

if ! security find-identity -v -p codesigning | grep -q "$IDENTITY"; then
  echo "No \"$IDENTITY\" certificate in the keychain."
  echo "Enroll at https://developer.apple.com/programs/ (99 USD/year), then"
  echo "create the certificate in Xcode → Settings → Accounts → Manage Certificates."
  exit 1
fi

echo "Signing $APP"
codesign --deep --force --options runtime --timestamp \
  --sign "$IDENTITY" "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"

echo "Rebuilding the installer"
./scripts/build_dmg.sh

echo "Notarizing $DMG (this takes a few minutes)"
xcrun notarytool submit "$DMG" --keychain-profile "$PROFILE" --wait
xcrun stapler staple "$DMG"
xcrun stapler validate "$DMG"

echo
echo "Done. On any Mac, $DMG now opens with no warning."
