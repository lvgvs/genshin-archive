#!/usr/bin/env bash
# Turn the PyInstaller folder (dist/genshin-archive-desktop) into an AppImage.
#   desktop/build_appimage.sh x86_64|aarch64 OUTPUT
# appimagetool embeds the static type-2 runtime, so the AppImage doesn't need libfuse2 on the target system.
set -euo pipefail
ARCH="$1"
OUT="$2"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="${BUILD_DIR:-$ROOT/build}"
APPDIR="$BUILD/AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
cp -a "${DIST_DIR:-$ROOT/dist}/genshin-archive-desktop/." "$APPDIR/usr/bin/"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/genshin-archive-desktop" "$@"
EOF
chmod +x "$APPDIR/AppRun"
cat > "$APPDIR/genshin-archive.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Genshin Archive
Comment=Dated archive of Genshin Impact character builds
Exec=genshin-archive-desktop
Icon=genshin-archive
Categories=Utility;
Terminal=false
EOF
cp "$ROOT/src/genshin_archive/desktop/icon.png" "$APPDIR/genshin-archive.png"
cp "$ROOT/src/genshin_archive/desktop/icon.png" "$APPDIR/.DirIcon"
chmod -R a+rX "$APPDIR"
TOOL="$BUILD/appimagetool-$ARCH.AppImage"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
  chmod +x "$TOOL"
fi
ARCH="$ARCH" APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT"
