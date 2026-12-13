TEST_NAME=palmdb
need_pkg palmdb
ok in-path sh -c 'command -v palmget && command -v palmdb-hildon'
contains runs "palmget" sh -c 'palmget --help'
ok desktop-entry test -r /usr/share/applications/hildon/palmdb.desktop
ok modules sh -c '/opt/python3/bin/python3 -c "import sqlite3, hildonlite; hildonlite.PannableArea, hildonlite.PickerButton, hildonlite.AppMenu"'
ok gui-syntax /opt/python3/bin/python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" /opt/palmdb/palmdb-hildon
contains unit-tests "OK" sh -c 'cd /opt/palmdb && /opt/python3/bin/python3 -B -m unittest discover -s . 2>&1 | tail -3'
# needs the network: the real site answers over HTTPS and its category list is understood
contains site "games-board" sh -c 'palmget categories'
summary
