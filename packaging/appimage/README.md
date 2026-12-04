# Twinfi desktop AppImage

The AppImage packages the Twinfi GTK frontend. Install the matching Twinfi
CLI on the host in a system binary directory, with its usual networking
dependencies, `twinfi-manage` helper, and polkit policy. Rebuild and install
the host package from this checkout if your existing CLI lacks the helper.
The frontend also needs system Python 3.10+,
PyGObject, GTK 4, and libadwaita. Install the system Python qrcode package
to enable QR code display.

Run the image as your desktop user. If FUSE is unavailable, use
`./twinfi-0.13.4-x86_64.AppImage --appimage-extract-and-run`.

Build from the repository root with
`scripts/build_appimage.sh /path/to/appimagetool /path/to/type2-runtime`.
Use an official AppImage type-2 runtime matching the build machine's
architecture. The resulting executable is written to `dist/`.
