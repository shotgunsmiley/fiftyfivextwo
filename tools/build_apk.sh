#!/bin/sh
# Builds and signs the release APK without a full Android SDK (used for 1.1.0).
#   KS_PASS=... [KEY_PASS=...] tools/build_apk.sh /path/to/fiftyfivextwo-release.jks 1.1.0
# Needs: Godot 4.4.1 (GODOT env, default "godot") with its export templates installed, a JDK,
# and apksig 2.3.0 from Maven Central. Godot only checks that an SDK folder exists, so
# a stub SDK with an 'adb' and an 'apksigner' file is enough for an unsigned export;
# tools/apksign/Sign.java then signs it (APK Signature Scheme v2, Android 7+) and verifies it.
# Never commit the keystore or its password.
set -e
KS="$1"; VER="$2"
GODOT="${GODOT:-godot}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
W="${TMPDIR:-/tmp}/fxt_build"
rm -rf "$W"; mkdir -p "$W/sdk/platform-tools" "$W/sdk/build-tools/34.0.0" "$W/classes"
printf '#!/bin/sh\necho "Android Debug Bridge version 1.0.41"\n' > "$W/sdk/platform-tools/adb"
printf '#!/bin/sh\nexit 1\n' > "$W/sdk/build-tools/34.0.0/apksigner"
chmod +x "$W/sdk/platform-tools/adb" "$W/sdk/build-tools/34.0.0/apksigner"
# APKSIG_JAR=/path/to/apksig-2.3.0.jar skips the download (Maven Central is sometimes flaky); else retry a few times
if [ -n "$APKSIG_JAR" ] && [ -f "$APKSIG_JAR" ]; then
  cp "$APKSIG_JAR" "$W/apksig.jar"
else
  for i in 1 2 3 4; do
    curl -sfLo "$W/apksig.jar" https://repo1.maven.org/maven2/com/android/tools/build/apksig/2.3.0/apksig-2.3.0.jar && break
    echo "apksig download failed, retrying ($i)" >&2; sleep $((i * 3))
  done
  [ -s "$W/apksig.jar" ] || { echo "could not download apksig" >&2; exit 1; }
fi
cp -r "$ROOT/app" "$W/app"
sed -i 's/package\/signed=true/package\/signed=false/' "$W/app/export_presets.cfg"
CFG="$HOME/.config/godot/editor_settings-4.4.tres"
[ -f "$CFG" ] && sed -i "s#export/android/android_sdk_path = \".*\"#export/android/android_sdk_path = \"$W/sdk\"#" "$CFG"
(cd "$W/app" && "$GODOT" --headless --path . --import >/dev/null 2>&1 || true)
(cd "$W/app" && "$GODOT" --headless --path . --export-release "Android" "$W/unsigned.apk")
javac -cp "$W/apksig.jar" -d "$W/classes" "$ROOT/tools/apksign/Sign.java"
OUT="$ROOT/docs/download/fiftyfiveXtwo_v$VER.apk"
java --add-exports java.base/sun.security.x509=ALL-UNNAMED --add-exports java.base/sun.security.pkcs=ALL-UNNAMED \
  -cp "$W/classes:$W/apksig.jar" Sign "$W/unsigned.apk" "$OUT" "$KS" fiftyfivextwo
echo "signed: $OUT"
