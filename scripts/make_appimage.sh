#!/usr/bin/env bash
# Build a portable x86_64 AppImage for qllabel.
#
#   ./scripts/make_appimage.sh
#
# The build uses a private virtualenv under build/appimage-build, freezes the
# application with PyInstaller, wraps it in an AppDir and finally packs it with
# appimagetool. No root is needed; the udev rule is installed separately by the
# user because AppImages cannot modify the host system.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
VER="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"
ARCH="$(uname -m)"
BUILD="$ROOT/build/appimage-build"
APPDIR="$BUILD/qllabel.AppDir"
DIST="$ROOT/dist"
TOOL="$BUILD/appimagetool-$ARCH.AppImage"
mkdir -p "$BUILD" "$DIST"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }

if [ ! -x "$BUILD/venv/bin/python" ]; then
  say "Creating build virtualenv"
  python3 -m venv "$BUILD/venv"
fi
PY="$BUILD/venv/bin/python"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -e "$ROOT" pyinstaller

say "Freezing the application with PyInstaller"
rm -rf "$BUILD/pyinstaller" "$APPDIR"
"$PY" -m PyInstaller --noconfirm --clean --onedir --name qllabel \
  --paths "$ROOT/src" \
  --add-data "$ROOT/src/qllabel/data:qllabel/data" \
  --distpath "$BUILD/pyinstaller/dist" \
  --workpath "$BUILD/pyinstaller/work" \
  --specpath "$BUILD/pyinstaller" \
  "$ROOT/scripts/appimage_entry.py"

say "Assembling the AppDir"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/lib/qllabel" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps" "$APPDIR/usr/share/metainfo"
cp -a "$BUILD/pyinstaller/dist/qllabel/." "$APPDIR/usr/lib/qllabel/"
ln -s ../lib/qllabel/qllabel "$APPDIR/usr/bin/qllabel"

# Bundled dependency that PyInstaller does not collect automatically.
for lib in /usr/lib/"$ARCH"-linux-gnu/libusb-1.0.so.0 /usr/lib/libusb-1.0.so.0; do
  if [ -f "$lib" ]; then
    cp -L "$lib" "$APPDIR/usr/lib/libusb-1.0.so.0"
    break
  fi
done

cp "$ROOT/packaging/qllabel.desktop" "$APPDIR/qllabel.desktop"
sed -i 's|^Exec=.*|Exec=qllabel|' "$APPDIR/qllabel.desktop"
cp "$APPDIR/qllabel.desktop" "$APPDIR/usr/share/applications/qllabel.desktop"

"$PY" - "$ROOT/src/qllabel/data/qllabel.svg" "$APPDIR/qllabel.png" \
  "$APPDIR/usr/share/icons/hicolor/256x256/apps/qllabel.png" <<'PY'
import sys
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
app = QGuiApplication([])
renderer = QSvgRenderer(QByteArray(open(sys.argv[1], "rb").read()))
for target in sys.argv[2:]:
    image = QImage(256, 256, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    image.save(target)
PY

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export PATH="$HERE/usr/bin:$PATH"
export LD_LIBRARY_PATH="$HERE/usr/lib:$HERE/usr/lib/qllabel/_internal:${LD_LIBRARY_PATH:-}"
exec "$HERE/usr/lib/qllabel/qllabel" "$@"
EOF
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/usr/share/metainfo/qllabel.appdata.xml" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>io.github.qllabel.qllabel</id>
  <name>qllabel</name>
  <summary>Native Linux label designer for Brother QL printers</summary>
  <metadata_license>MIT</metadata_license>
  <project_license>MIT</project_license>
  <description>
    <p>Design and print labels on a Brother QL-700 directly over USB, without
    P-touch Editor, Wine, a CUPS queue or a proprietary driver.</p>
  </description>
  <launchable type="desktop-id">qllabel.desktop</launchable>
  <provides><binary>qllabel</binary></provides>
  <developer><name>qllabel contributors</name></developer>
  <content_rating type="oars-1.1"/>
  <releases><release version="$VER" date="$(date +%F)"/></releases>
</component>
EOF

if [ ! -x "$TOOL" ]; then
  say "Downloading appimagetool"
  curl -L --fail --silent --show-error \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage" \
    -o "$TOOL"
  chmod +x "$TOOL"
fi

say "Packing the AppImage"
OUT="$DIST/qllabel-$VER-$ARCH.AppImage"
rm -f "$OUT"
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$TOOL" -n "$APPDIR" "$OUT"
chmod +x "$OUT"
mkdir -p "$ROOT/site/download"
cp "$OUT" "$ROOT/site/download/"
(cd "$ROOT/site/download" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
echo "built $OUT ($(du -h "$OUT" | cut -f1))"
echo "copied to site/download/ with SHA-256"
