# palmget: Palm OS applications from PalmDB

A small library (`palmdb.py`) and terminal tool (`palmget`) for [palmdb.net](https://palmdb.net): browse the categories, search, download and install
applications into [PumpkinOS](../pumpkinos/README.md). Python 3 standard library only; it runs on a PC and on the N900 (`/opt/python3`).
Step 1 to 3 of [issue #19](https://github.com/n900-resurrection/nokia-n900-apps/issues/19); the Hildon GUI is still to come.

```bash
./palmget categories
./palmget list games-board
./palmget search freecell
./palmget show ereader
./palmget install ereader --file Palm_eReader_EN_2.6.3.prc --ssh n900
./palmget install ereader --file eReader-samples.zip --pick '*' --ssh n900
```

`install --ssh HOST` copies the Palm databases to `MyDocs/palm/` on the phone, where the `pumpkinos` package picks them up at its next start;
`--to DIRECTORY` writes them anywhere else. From an archive only real `.prc`, `.pdb` and `.pqa` files are taken, never the desktop installers.

PalmDB calls its files abandonware, which is not a licence. The tool downloads only what you ask for; no application files belong into this repository.

Tests (made-up pages, no network): `python3 -B -m unittest discover -s apps/palmdb`
