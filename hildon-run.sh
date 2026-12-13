# Name: PalmDB
# Sourced by scripts/hildon-run.sh (INSIDE the Workshop) for: make hildon-run APP=palmdb. A made-up site (tests/demo.py): fictional applications, no network.
# PALMDB_LIVE=1 uses the real palmdb.net instead. The data is kept in build/emu-palmdb.
RUN_SCRIPT=/project/apps/palmdb/palmdb-hildon
[ -n "${PALMDB_LIVE:-}" ] || RUN_SCRIPT=/project/apps/palmdb/tests/demo.py
DEMO=/project/build/emu-palmdb/${PALMDB_LIVE:+live}
[ -n "${PALMDB_LIVE:-}" ] || DEMO=/project/build/emu-palmdb/demo
mkdir -p "$DEMO"
export XDG_CACHE_HOME=$DEMO/cache PALMDB_TARGET=$DEMO/palm
export PYTHONPATH=/project/apps/hildonlite${PYTHONPATH:+:$PYTHONPATH}      # the hildonlite of this repository
