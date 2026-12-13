#!/opt/python3/bin/python3
"""palmdb-hildon on a made-up site, for the emulator and screenshots: no network, fictional applications."""
import io
import os
import runpy
import sys
import time
import urllib.parse
import zipfile
import zlib
import struct

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import palmdb  # noqa: E402

APPS = [("paper-boat", "Paper Boat", "Fold a boat and sail it across the pond. A made-up game."),
        ("tin-robot", "Tin Robot", "Wind it up and watch it walk. A made-up toy."),
        ("glass-owl", "Glass Owl", "A night clock with an owl that blinks. Made up as well."),
        ("moss-notes", "Moss Notes", "Notes that stay where you left them."),
        ("kettle-timer", "Kettle Timer", "Tea without forgetting it."),
        ("star-ledger", "Star Ledger", "Counts the things you want to count.")]


def database(name):
    header = bytearray(78)
    header[:len(name)] = name.encode()
    header[33] = 1
    header[60:68] = b"applDEMO"
    header[76:78] = (1).to_bytes(2, "big")
    return bytes(header) + bytes(10) + b"demo"


def png(width, height, color):
    """A plain made-up preview: a coloured screen with a darker title bar."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + bytes(c // 2 if y < height // 8 else c for c in color) * width for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def heading(slug, name, description):
    return ('<h1 class="excerpt-title"><a href="https://palmdb.net/app/%s">%s</a></h1>'
            '<div class="excerpt-content"><p>%s</p></div>' % (slug, name, description))


def opener(request, timeout):
    path = request.full_url[len(palmdb.SITE):]
    time.sleep(float(os.environ.get("PALMDB_DEMO_DELAY", "0.3")))
    if path == "/sitemap.post.xml":
        body = "".join("<url><loc>https://palmdb.net/app/%s</loc></url>" % a[0] for a in APPS)
    elif path == "/sitemap.category.xml":
        body = "".join("<loc>https://palmdb.net/category/%s</loc>" % c for c in ("games-puzzle", "prod-time"))
    elif path.startswith("/category/") or path.startswith("/search/"):
        body = "".join(heading(*a) for a in (APPS[:3] if "games" in path else APPS[3:]))
    elif path.startswith("/app/"):
        slug, name, description = next(a for a in APPS if a[0] == path[5:])
        body = ('<meta property="og:title" content="%s"><meta property="og:description" content="%s">'
                '<meta property="og:image" content="https://palmdb.net/content/files/demo/%s.png"><table class="files">'
                '<tr><td class="version">1.0</td><td class="file"><a href="/content/files/demo/%s.prc">x</a></td><td>12K</td></tr>'
                '<tr><td class="version">1.0 extra</td><td class="file"><a href="/content/files/demo/%s-levels.zip">x</a></td><td>30K</td></tr></table>'
                % (name, description, slug, slug, slug))
    elif path.startswith("/content/files/demo/"):
        name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
        if name.endswith(".png"):
            return Response(png(320, 480, (60 + 30 * (len(name) % 5), 110, 165)))
        if name.endswith(".zip"):
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as z:
                for n in ("Level One.pdb", "Level Two.pdb"):
                    z.writestr(n, database(n[:-4]))
            return Response(archive.getvalue())
        return Response(database(name[:-4]))
    else:
        raise OSError("not in the demo: " + path)
    return Response(body.encode())


palmdb.CACHE_SECONDS = 0             # the made-up pages change with this file: nothing is kept from an earlier run
real = palmdb.Client.__init__


def demo_init(self, cache_dir=None, opener_=None):
    real(self, cache_dir, opener)


palmdb.Client.__init__ = demo_init
runpy.run_path(os.path.join(os.path.dirname(HERE), "palmdb-hildon"), run_name="__main__")
