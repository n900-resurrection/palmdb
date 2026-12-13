#!/bin/bash
# Pure Python: the syntax and the unit tests (made-up pages, no network); nothing is compiled.
set -euo pipefail
cd /project/apps/palmdb
for f in palmget palmdb-hildon palmdb.py catalog.py tests/demo.py; do
    python3 -I -c "import ast; ast.parse(open('$f').read())"
done
python3 -B -m unittest discover -s . > /tmp/palmdb-test.log 2>&1 || { cat /tmp/palmdb-test.log; exit 1; }
echo "palmdb: syntax ok, $(grep -o 'Ran [0-9]* tests' /tmp/palmdb-test.log) passed"
