"""Client of https://palmdb.net: list categories, search, read an application page, download files and take the Palm databases out of them.

Only the Python 3 standard library is used, so it runs on a PC and on the N900 (/opt/python3). The site has no API: the pages are read as HTML.
PalmDB calls its files abandonware; download only what you want to use and do not redistribute it.
"""
import hashlib
import html.parser
import io
import os
import re
import time
import urllib.parse
import urllib.request
import zipfile
import zlib

SITE = "https://palmdb.net"
USER_AGENT = "palmget/0.1"
CACHE_SECONDS = 24 * 3600
REQUEST_GAP = 1.0                      # seconds between two requests to the site
MAX_DOWNLOAD = 100 * 1024 * 1024
MAX_MEMBER = 64 * 1024 * 1024
DATABASE_SUFFIXES = (".prc", ".pdb", ".pqa")
MAX_IMAGE = 1024 * 1024                # one preview
MAX_PREVIEWS = 20 * 1024 * 1024        # all previews that are kept
IMAGE_MAGIC = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"), (b"GIF8", ".gif"))


class PalmDBError(Exception):
    pass


class App:
    def __init__(self, slug, name, description="", image=""):
        self.slug, self.name, self.description, self.image = slug, name, description, image


class File:
    def __init__(self, url, name, version="", size=""):
        self.url, self.name, self.version, self.size = url, name, version, size


def slug_of(text):
    """'https://palmdb.net/app/acid-freecell' or 'acid-freecell' -> 'acid-freecell'"""
    slug = text.strip().rstrip("/").rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", slug):
        raise PalmDBError("not an application name: %r" % text)
    return slug


def safe_name(name):
    """The last part of a path from the outside, without anything that could leave the target directory."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f/:*?\"<>|]", "_", name).strip()
    if name in ("", ".", ".."):
        raise PalmDBError("unusable file name")
    return name


class _Listing(html.parser.HTMLParser):
    """Category and search pages: <h1 class="excerpt-title"><a href=".../app/SLUG">Name</a></h1>, then the first paragraph; ?page=N links."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.apps, self.pages = [], 1
        self._title = self._link = self._content = self._paragraph = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        href = attrs.get("href") or ""
        if tag == "h1" and "excerpt-title" in classes:
            self._title = True
        elif tag == "a" and self._title and "/app/" in href:
            self.apps.append(App(href.rstrip("/").rsplit("/", 1)[-1], ""))
            self._link = True
        elif tag == "div" and "excerpt-content" in classes:
            self._content = True
        elif tag == "p" and self._content:
            self._paragraph = True
        elif tag == "a":
            m = re.fullmatch(r"\?page=(\d+)", href)
            if m:
                self.pages = max(self.pages, int(m.group(1)))

    def handle_endtag(self, tag):
        if tag == "h1":
            self._title = False
        elif tag == "a":
            self._link = False
        elif tag == "p" and self._paragraph:
            self._paragraph = self._content = False

    def handle_data(self, data):
        if self._link:
            self.apps[-1].name += data.strip()
        elif self._paragraph and self.apps:
            self.apps[-1].description += data


class _AppPage(html.parser.HTMLParser):
    """An application page: og:title, og:description and <table class="files"> with the cells version, file (a link), size."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.name = self.description = self.image = ""
        self.files = []
        self._table = False
        self._cell = None
        self._row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "meta" and attrs.get("property") == "og:title":
            self.name = attrs.get("content") or ""
        elif tag == "meta" and attrs.get("property") == "og:description":
            self.description = attrs.get("content") or ""
        elif tag == "meta" and attrs.get("property") == "og:image":
            self.image = attrs.get("content") or ""
        elif tag == "table" and "files" in classes:
            self._table = True
        elif self._table and tag == "tr":
            self._finish()
            self._row = {"version": "", "size": "", "href": ""}
        elif self._table and tag == "td" and self._row is not None:
            self._cell = classes[0] if classes else "size"
        elif self._table and tag == "a" and self._cell == "file":
            self._row["href"] = attrs.get("href") or ""

    def handle_endtag(self, tag):
        if tag == "table" and self._table:
            self._finish()
            self._table = False
        elif tag == "td":
            self._cell = None

    def handle_data(self, data):
        if self._row is not None and self._cell in ("version", "size"):
            self._row[self._cell] += data.strip()

    def _finish(self):
        row, self._row = self._row, None
        if not row or not row["href"].startswith("/content/files/"):
            return                                  # only files the site itself serves
        url = SITE + urllib.parse.quote(row["href"], safe="/%()!',;=+&-._~")
        name = safe_name(urllib.parse.unquote(row["href"]))
        self.files.append(File(url, name, row["version"], row["size"]))


class Client:
    def __init__(self, cache_dir=None, opener=None):
        self.cache_dir = cache_dir or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "palmdb")
        self._open = opener or urllib.request.urlopen
        self._last = 0.0

    def _fetch(self, url, limit=MAX_DOWNLOAD):
        if not url.startswith(SITE + "/"):
            raise PalmDBError("refusing to fetch outside of %s: %s" % (SITE, url))
        wait = self._last + REQUEST_GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        # compressed pages are about a fifth of the size, which counts on the phone
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
        try:
            with self._open(request, timeout=60) as response:
                data = response.read(limit + 1)
                headers = getattr(response, "headers", None)
            if headers is not None and headers.get("Content-Encoding") == "gzip":
                data = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, limit + 1)       # stops at the limit
        except (OSError, zlib.error) as error:
            raise PalmDBError("%s: %s" % (url, error)) from None
        finally:
            self._last = time.monotonic()
        if len(data) > limit:
            raise PalmDBError("%s is larger than %d MB" % (url, limit // (1024 * 1024)))
        return data

    def _page(self, path):
        cached = os.path.join(self.cache_dir, hashlib.sha256(path.encode()).hexdigest() + ".html")
        try:
            if time.time() - os.path.getmtime(cached) < CACHE_SECONDS:
                with open(cached, "rb") as f:
                    return f.read().decode("utf-8", "replace")
        except OSError:
            pass
        data = self._fetch(SITE + path, 8 * 1024 * 1024)
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(cached + ".part", "wb") as f:
            f.write(data)
        os.replace(cached + ".part", cached)
        return data.decode("utf-8", "replace")

    def categories(self):
        found = re.findall(r"<loc>%s/category/([a-z0-9-]+)</loc>" % re.escape(SITE), self._page("/sitemap.category.xml"))
        return sorted(set(found))

    def listing_page(self, path, page=1):
        """([App], number of pages) of one page of a category or a search"""
        parser = _Listing()
        parser.feed(self._page(path if page == 1 else "%s?page=%d" % (path, page)))
        for app in parser.apps:
            app.description = " ".join(app.description.split())
        return parser.apps, parser.pages

    def _listing(self, path, all_pages):
        apps, page, pages = [], 1, 1
        while page <= pages:
            found, last = self.listing_page(path, page)
            apps += found
            pages = max(pages, last) if all_pages else 1
            page += 1
        return apps

    def sitemap_apps(self):
        """[(slug, date of the last change)] of every application, from one request"""
        xml = self._page("/sitemap.post.xml")
        found = []
        for url in re.findall(r"<url>(.*?)</url>", xml, re.S):
            slug = re.search(r"<loc>%s/app/([A-Za-z0-9][A-Za-z0-9._-]*)</loc>" % re.escape(SITE), url)
            if slug:
                date = re.search(r"<lastmod>([0-9-]{10})", url)
                found.append((slug.group(1), date.group(1) if date else ""))
        return found

    def category(self, name, all_pages=True):
        return self._listing("/category/" + slug_of(name), all_pages)

    def search(self, words, all_pages=False):
        return self._listing("/search/" + urllib.parse.quote(words.strip(), safe=""), all_pages)

    def app(self, name):
        """(App, [File])"""
        slug = slug_of(name)
        parser = _AppPage()
        parser.feed(self._page("/app/" + slug))
        if not parser.name:
            raise PalmDBError("no application page: %s" % slug)
        image = parser.image if parser.image.startswith(SITE + "/content/files/") else ""     # only pictures the site itself serves
        return App(slug, parser.name, " ".join(parser.description.split()), image), parser.files

    def preview(self, url, directory, keep=MAX_PREVIEWS):
        """The path of the picture of an application, downloaded once. The directory is kept under `keep` bytes, the longest unused go first."""
        stem = hashlib.sha256(url.encode()).hexdigest()[:32]
        os.makedirs(directory, exist_ok=True)
        for _magic, suffix in IMAGE_MAGIC:
            path = os.path.join(directory, stem + suffix)
            if os.path.exists(path):
                os.utime(path)
                return path
        data = self._fetch(urllib.parse.quote(url, safe=":/%()!',;=+&-._~"), MAX_IMAGE)
        suffix = next((s for magic, s in IMAGE_MAGIC if data.startswith(magic)), None)
        if not suffix:
            raise PalmDBError("not a picture: %s" % url)
        path = os.path.join(directory, stem + suffix)
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
        prune(directory, keep, keep_path=path)
        return path

    def prune_pages(self):
        """Remove the stored pages that are too old to be used again."""
        try:
            names = os.listdir(self.cache_dir)
        except OSError:
            return
        for name in names:
            if re.fullmatch(r"[0-9a-f]{64}\.html", name):
                path = os.path.join(self.cache_dir, name)
                try:
                    if time.time() - os.path.getmtime(path) >= CACHE_SECONDS:
                        os.remove(path)
                except OSError:
                    pass

    def download(self, file, directory):
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, safe_name(file.name))
        data = self._fetch(file.url)
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
        return path


def prune(directory, keep, keep_path=None):
    """Delete the oldest pictures of the directory until they take at most `keep` bytes. Only files named like ours are touched."""
    found = []
    for name in os.listdir(directory):
        if re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|gif)", name):
            path = os.path.join(directory, name)
            st = os.stat(path)
            found.append((st.st_mtime, path, st.st_size))
    total = sum(size for _t, _p, size in found)
    for _t, path, size in sorted(found):
        if total <= keep:
            break
        if path != keep_path:
            os.remove(path)
            total -= size


def looks_like_database(data):
    """A PRC or PDB file: 78 bytes of header with a zero terminated name, a type and a creator, then a list of records or resources that fits into the file."""
    # offsets 60 and 64: type and creator, four characters each
    if len(data) < 80 or b"\0" not in data[:32] or data[0] == 0 or not all(data[60:68]):
        return False
    is_resource = data[33] & 0x01
    count = int.from_bytes(data[76:78], "big")
    return 78 + count * (10 if is_resource else 8) <= len(data)


def databases(path):
    """{name in the download: bytes} of the Palm databases in a .prc/.pdb file or a ZIP archive. Nothing is written."""
    found = {}
    if zipfile.is_zipfile(path) and not path.lower().endswith(DATABASE_SUFFIXES):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir() or not info.filename.lower().endswith(DATABASE_SUFFIXES) or "__MACOSX/" in info.filename:
                    continue
                if info.file_size > MAX_MEMBER:
                    continue
                with archive.open(info) as member:
                    data = member.read(MAX_MEMBER + 1)
                if len(data) <= MAX_MEMBER and looks_like_database(data):
                    found[info.filename] = data
    elif path.lower().endswith(DATABASE_SUFFIXES):
        with open(path, "rb") as f:
            data = f.read(MAX_MEMBER + 1)
        if len(data) <= MAX_MEMBER and looks_like_database(data):
            found[os.path.basename(path)] = data
    return found


def save_databases(found, names, directory):
    """Write the chosen databases into a flat directory, return the paths."""
    os.makedirs(directory, exist_ok=True)
    paths = []
    for name in names:
        path = os.path.join(directory, safe_name(name))
        with open(path + ".part", "wb") as f:
            f.write(found[name])
        os.replace(path + ".part", path)
        paths.append(path)
    return paths
