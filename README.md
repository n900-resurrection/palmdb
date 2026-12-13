# palmget: Palm OS applications from PalmDB

A small library (`palmdb.py`) and terminal tool (`palmget`) for [palmdb.net](https://palmdb.net): browse the categories, search, download and install
applications into [PumpkinOS](https://github.com/n900-resurrection/nokia-n900-apps/tree/master/apps/pumpkinos). Python 3 standard library only; it runs on a PC and on the N900 (`/opt/python3`).
The touch application `palmdb-hildon` does the same in a window ([issue #19](https://github.com/n900-resurrection/nokia-n900-apps/issues/19)). Package: `make -C apps/palmdb deb` / `install` / `test`.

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

## palmdb-hildon

A list of all applications with search, categories, the page of an application and its files; a tapped file is downloaded and its Palm databases go to
`MyDocs/palm/`. `catalog.py` keeps the list in SQLite (`~/.cache/palmdb/catalog.sqlite`): the names of all applications come from the sitemap in one request,
descriptions are added by the pages of a category as you open them. Measured on the N900 over Wi-Fi (1672 applications):

| What | Time |
|---|---|
| all names (sitemap, stored in SQLite), once a day | 9 s |
| one page of a category (10 applications) | about 4 s |
| list or search from SQLite | under 0.1 s |

This repository is the folder `apps/palmdb` of [nokia-n900-apps](https://github.com/n900-resurrection/nokia-n900-apps), which holds the build tools.
Try it on the PC: `make hildon-run APP=palmdb` (a made-up site, no network); inside the Workshop `PALMDB_LIVE=1 APP=palmdb scripts/hildon-run.sh` uses the real one.

PalmDB calls its files abandonware, which is not a licence. The tool downloads only what you ask for; no application files belong into this repository.

Tests of the library and the catalogue (made-up pages, no network): `python3 -B -m unittest discover -s apps/palmdb` (in nokia-n900-apps). Licence: MIT ([LICENSE](LICENSE)).
