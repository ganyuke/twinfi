#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 /path/to/appimagetool /path/to/type2-runtime" >&2
    exit 2
fi
tool=$(realpath "$1")
runtime=$(realpath "$2")
cd -- "$(dirname -- "$0")/.."

appdir=$(mktemp -d)
trap 'rm -rf -- "$appdir"' EXIT
payload="$appdir/usr/lib/twinfi"
app_id=com.github.twinfi.Gtk

install -d "$payload/twinfi_cli" "$appdir/usr/share/metainfo" dist
install -m 755 packaging/appimage/AppRun "$appdir/AppRun"
install -m 644 LICENSE "$payload/LICENSE"
install -m 644 twinfi_cli/__init__.py "$payload/twinfi_cli/__init__.py"
cp -R twinfi_gui "$payload/"
find "$payload" -name __pycache__ -type d -prune -exec rm -rf -- {} +
install -m 644 "twinfi_gui/data/$app_id.desktop" "$appdir/$app_id.desktop"
install -m 644 "twinfi_gui/data/icons/hicolor/scalable/apps/$app_id.svg" "$appdir/$app_id.svg"
install -m 644 "twinfi_gui/data/$app_id.metainfo.xml" "$appdir/usr/share/metainfo/$app_id.appdata.xml"

arch=$(uname -m)
version=$("$appdir/AppRun" --version)
ARCH="$arch" APPIMAGE_EXTRACT_AND_RUN=1 "$tool" --runtime-file "$runtime" \
    "$appdir" "$PWD/dist/twinfi-$version-$arch.AppImage"
