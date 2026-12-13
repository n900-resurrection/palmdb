#!/bin/bash
# Package palmdb as a .deb for Maemo 5: make -C apps/palmdb deb
# Output: /project/build/deb/palmdb_<VERSION>-<REV>_armel.deb
set -euo pipefail
PROJ=/project
. "$PROJ/scripts/debpack.sh"
PY_CONTENT_MTIME=1      # the date of every .py depends on its content: a stale .pyc is never used after an upgrade (see debpack.sh)

PKG=palmdb
VERSION="${VERSION:-0.1.0}"
STAGE="$PROJ/build/deb/stage-$PKG"
HERE="$PROJ/apps/$PKG"

rm -rf "$PROJ/build/deb/stage-palmdb"
mkdir -p "$STAGE/opt/$PKG" "$STAGE/usr/bin" "$STAGE/usr/share/applications/hildon" "$STAGE/DEBIAN"
install -m 755 "$HERE/palmget" "$HERE/palmdb-hildon" "$STAGE/opt/$PKG/"
install -m 644 "$HERE/palmdb.py" "$HERE/catalog.py" "$HERE/test_palmdb.py" "$HERE/README.md" "$HERE/LICENSE" "$STAGE/opt/$PKG/"
# the Python of the phone is not the system one
sed -i '1s|.*|#!/opt/python3/bin/python3|' "$STAGE/opt/$PKG/palmget"       # (palmdb-hildon has it already)
for sz in 48 64; do
    mkdir -p "$STAGE/usr/share/icons/hicolor/${sz}x${sz}/apps"
    install -m 644 "$HERE/icons/$sz.png" "$STAGE/usr/share/icons/hicolor/${sz}x${sz}/apps/$PKG.png"
done
ln -s ../../opt/$PKG/palmget "$STAGE/usr/bin/palmget"
ln -s ../../opt/$PKG/palmdb-hildon "$STAGE/usr/bin/palmdb-hildon"
cat > "$STAGE/usr/share/applications/hildon/$PKG.desktop" <<'EOT'
[Desktop Entry]
Encoding=UTF-8
Version=1.0
Type=Application
Name=PalmDB
Icon=palmdb
Exec=/usr/bin/palmdb-hildon
X-Osso-Type=application/x-executable
EOT

SECTION=user/utilities
DEPENDS="python3.11, python3-hildonlite (>= 0.5.0)"
DISPLAY_NAME="PalmDB (Palm OS applications)"
SHORT_DESC="Find, download and install Palm OS applications from palmdb.net for PumpkinOS"
LONG_DESC="PalmDB (a touch window in the menu) and palmget (the terminal) browse palmdb.net: the list of all applications with search and categories, the page of an
application and its files. A chosen file is downloaded and its Palm databases are put into MyDocs/palm, where the pumpkinos package installs them at its next
start. The list is kept in SQLite, so it is there at once and can be searched without the network. PalmDB calls its files abandonware, which is not a licence:
download only what you want to use. Python only, the standard library and hildonlite. MIT."
debpack_build
