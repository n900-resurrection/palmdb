"""Unit tests on made-up pages (no network): python3 -m unittest discover -s apps/palmdb"""
import gzip
import io
import os
import tempfile
import unittest
import zipfile

import catalog
import palmdb

LISTING = """<div class="excerpt-header"><h1 class="excerpt-title"><a href="https://palmdb.net/app/paper-boat">Paper Boat</a></h1></div>
<div class="excerpt-content"><article><p>A made-up game &amp; nothing else.</p><p>Second paragraph.</p></article></div>
<a href="?page=2">2</a>"""
PAGE2 = """<h1 class="excerpt-title"><a href="https://palmdb.net/app/tin-robot">Tin Robot</a></h1><a href="?page=2">2</a>"""
APP = """<meta property="og:title" content="Paper Boat"><meta property="og:description" content="A made-up game.">
<table class="files"><th>Version</th><th>File</th><th>Size</th>
<tr><td class="version">1.0</td><td class="file"><i></i> <a href="/content/files/games/paper-boat/Paper Boat.prc">x</a></td><td>12K </td></tr>
<tr><td class="version">evil</td><td class="file"><a href="https://elsewhere.example/a.prc">a.prc</a></td><td>1K</td></tr>
</table>"""


def database(name=b"Boat", records=1):
    header = bytearray(78)
    header[:len(name)] = name
    header[33] = 1
    header[60:68] = b"applTEST"
    header[76:78] = records.to_bytes(2, "big")
    return bytes(header) + bytes(10 * records) + b"data"


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestClient(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pages = {"/category/games": LISTING, "/category/games?page=2": PAGE2, "/app/paper-boat": APP}
        self.asked = []
        palmdb.REQUEST_GAP = 0

        def opener(request, timeout):
            path = request.full_url[len(palmdb.SITE):]
            self.asked.append(path)
            return Response(self.pages[path].encode())

        self.client = palmdb.Client(cache_dir=self.tmp.name, opener=opener)

    def test_category_follows_pages_and_caches(self):
        apps = self.client.category("games")
        self.assertEqual([a.slug for a in apps], ["paper-boat", "tin-robot"])
        self.assertEqual(apps[0].description, "A made-up game & nothing else.")
        self.client.category("games")
        self.assertEqual(len(self.asked), 2)

    def test_app_lists_only_files_of_the_site(self):
        app, files = self.client.app("https://palmdb.net/app/paper-boat")
        self.assertEqual(app.name, "Paper Boat")
        self.assertEqual([(f.name, f.version, f.size) for f in files], [("Paper Boat.prc", "1.0", "12K")])
        self.assertEqual(files[0].url, palmdb.SITE + "/content/files/games/paper-boat/Paper%20Boat.prc")

    def test_refuses_other_hosts_and_odd_names(self):
        with self.assertRaises(palmdb.PalmDBError):
            self.client.download(palmdb.File("https://elsewhere.example/a.prc", "a.prc"), self.tmp.name)
        with self.assertRaises(palmdb.PalmDBError):
            palmdb.slug_of("..")
        self.assertEqual(palmdb.safe_name("../../etc/passwd"), "passwd")


class TestCatalog(TestClient):
    def test_index_category_pages_and_search(self):
        self.pages["/sitemap.post.xml"] = ("<urlset><url><loc>https://palmdb.net/app/paper-boat</loc><lastmod>2020-01-02</lastmod></url>"
                                           "<url><loc>https://palmdb.net/app/glass-owl</loc></url>"
                                           "<url><loc>https://elsewhere.example/app/no</loc></url></urlset>")
        store = catalog.Catalog(self.client)
        self.assertEqual(store.sync_index(), 2)
        self.assertEqual([r[1] for r in store.search("")], ["Glass Owl", "Paper Boat"])
        self.assertEqual(store.category_apps("games"), ([], True))
        store.load_page("games")
        self.assertEqual(([r[0] for r in store.category_apps("games")[0]], store.category_apps("games")[1]), (["paper-boat"], True))
        store.load_page("games")
        rows, more = store.category_apps("games")
        self.assertEqual(([r[0] for r in rows], more), (["paper-boat", "tin-robot"], False))
        self.assertEqual([r[0] for r in store.search("made game")], ["paper-boat"])
        self.assertEqual(store.search("100%"), [])

    def test_gzip_answer_is_unpacked(self):
        class Packed(Response):
            headers = {"Content-Encoding": "gzip"}
        self.client._open = lambda request, timeout: Packed(gzip.compress(APP.encode()))
        self.assertEqual(self.client.app("paper-boat")[0].name, "Paper Boat")


class TestInstalledAndPreviews(TestClient):
    def test_installed_follows_the_files(self):
        store = catalog.Catalog(self.client)
        target = os.path.join(self.tmp.name, "palm")
        os.makedirs(target)
        open(os.path.join(target, "Boat.prc"), "wb").close()
        store.record_installed("paper-boat", ["Boat.prc", "Gone.pdb"])
        self.assertEqual(store.installed_files(target), {"Boat.prc": "paper-boat"})
        self.assertEqual(store.installed_apps(target), [("paper-boat", "Paper Boat", "")])
        os.remove(os.path.join(target, "Boat.prc"))
        self.assertEqual(store.installed_apps(target), [])

    def test_preview_is_fetched_once_checked_and_limited(self):
        folder = os.path.join(self.tmp.name, "previews")
        asked = []

        def opener(request, timeout):
            asked.append(request.full_url)
            return Response(b"<html>" if request.full_url.endswith("x.jpg") else b"\xff\xd8\xff" + bytes(1000))
        self.client._open = opener
        one = self.client.preview(palmdb.SITE + "/content/files/a b.jpg", folder, keep=1500)
        self.assertEqual(self.client.preview(palmdb.SITE + "/content/files/a b.jpg", folder, keep=1500), one)
        self.assertEqual(asked, [palmdb.SITE + "/content/files/a%20b.jpg"])
        os.utime(one, (1, 1))
        two = self.client.preview(palmdb.SITE + "/content/files/two.jpg", folder, keep=1500)
        self.assertEqual(os.listdir(folder), [os.path.basename(two)])
        with self.assertRaises(palmdb.PalmDBError):
            self.client.preview(palmdb.SITE + "/content/files/x.jpg", folder)


class TestDatabases(unittest.TestCase):
    def test_only_real_databases_leave_an_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("Palm/Boat.prc", database())
                z.writestr("../escape.pdb", database(b"Escape"))
                z.writestr("junk.prc", b"not a database")
                z.writestr("setup.exe", database())
            found = palmdb.databases(path)
            self.assertEqual(sorted(found), ["../escape.pdb", "Palm/Boat.prc"])
            out = os.path.join(tmp, "out")
            palmdb.save_databases(found, sorted(found), out)
            self.assertEqual(sorted(os.listdir(out)), ["Boat.prc", "escape.pdb"])
            self.assertFalse(os.path.exists(os.path.join(tmp, "escape.pdb")))

    def test_header_check(self):
        self.assertTrue(palmdb.looks_like_database(database()))
        self.assertFalse(palmdb.looks_like_database(database(records=1)[:80]))
        self.assertFalse(palmdb.looks_like_database(b"PK\x03\x04" + bytes(100)))


if __name__ == "__main__":
    unittest.main()
