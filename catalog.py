"""The list of PalmDB applications kept in SQLite, so that browsing and searching are instant and work without the network.

The names of all applications come from the sitemap (one request). The pages of a category add the real names and descriptions, one page
(10 applications) at a time, because a whole synchronisation takes over ten minutes on the N900.
"""
import os
import sqlite3
import time

INDEX_SECONDS = 24 * 3600
CATEGORY_SECONDS = 7 * 24 * 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS apps (slug TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                                 lastmod TEXT NOT NULL DEFAULT '', named INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS listed (category TEXT, page INTEGER, pos INTEGER, slug TEXT, PRIMARY KEY (category, page, pos));
CREATE TABLE IF NOT EXISTS categories (name TEXT PRIMARY KEY, pages INTEGER NOT NULL DEFAULT 0, loaded INTEGER NOT NULL DEFAULT 0,
                                       fetched REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS installed (file TEXT PRIMARY KEY, slug TEXT NOT NULL);
"""


def name_of(slug):
    """'acid-freecell' -> 'Acid Freecell', until a page tells the real name"""
    return " ".join(w[:1].upper() + w[1:] for w in slug.replace("_", "-").split("-") if w)


class Catalog:
    """Every method opens its own connection, so it can be called from a worker thread."""

    def __init__(self, client, path=None):
        self.client = client
        self.path = path or os.path.join(client.cache_dir, "catalog.sqlite")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)

    def _db(self):
        return _Connection(self.path)

    def _meta(self, db, key, default=None):
        row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def count(self):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM apps").fetchone()[0]

    def index_is_old(self):
        with self._db() as db:
            return time.time() - float(self._meta(db, "index", 0)) > INDEX_SECONDS

    def sync_index(self):
        """Read the sitemap; returns the number of applications."""
        found = self.client.sitemap_apps()
        with self._db() as db:
            for slug, lastmod in found:
                db.execute("INSERT OR IGNORE INTO apps (slug, name) VALUES (?, ?)", (slug, name_of(slug)))
                db.execute("UPDATE apps SET lastmod = ? WHERE slug = ?", (lastmod, slug))
            if found:
                db.execute("INSERT OR REPLACE INTO meta VALUES ('index', ?)", (str(time.time()),))
        return len(found)

    def categories(self):
        with self._db() as db:
            names = [r[0] for r in db.execute("SELECT name FROM categories ORDER BY name")]
        return names

    def sync_categories(self):
        names = self.client.categories()
        with self._db() as db:
            for name in names:
                db.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
        return names

    def _store(self, db, apps):
        for app in apps:
            db.execute("INSERT OR IGNORE INTO apps (slug, name) VALUES (?, ?)", (app.slug, name_of(app.slug)))
            db.execute("UPDATE apps SET name = ?, description = ?, named = 1 WHERE slug = ?",
                       (app.name or name_of(app.slug), app.description, app.slug))

    def category_apps(self, category):
        """([(slug, name, description)], True when the site has more pages)"""
        with self._db() as db:
            rows = db.execute("SELECT a.slug, a.name, a.description FROM listed l JOIN apps a ON a.slug = l.slug "
                              "WHERE l.category = ? ORDER BY l.page, l.pos", (category,)).fetchall()
            state = db.execute("SELECT pages, loaded, fetched FROM categories WHERE name = ?", (category,)).fetchone()
        more = not state or state[1] == 0 or state[1] < state[0] or time.time() - state[2] > CATEGORY_SECONDS
        return rows, more

    def load_page(self, category):
        """Fetch the next page of a category (the first one again when the stored ones are old)."""
        with self._db() as db:
            state = db.execute("SELECT loaded, fetched FROM categories WHERE name = ?", (category,)).fetchone()
        loaded = state[0] if state and time.time() - state[1] <= CATEGORY_SECONDS else 0
        apps, pages = self.client.listing_page("/category/" + category, loaded + 1)
        with self._db() as db:
            db.execute("DELETE FROM listed WHERE category = ? AND page > ?", (category, loaded))
            self._store(db, apps)
            for pos, app in enumerate(apps):
                db.execute("INSERT OR REPLACE INTO listed VALUES (?, ?, ?, ?)", (category, loaded + 1, pos, app.slug))
            db.execute("INSERT OR REPLACE INTO categories VALUES (?, ?, ?, ?)",
                       (category, max(pages, loaded + 1) if apps else loaded, loaded + 1 if apps else loaded, time.time()))

    def search(self, words="", limit=50, offset=0):
        """[(slug, name, description)] that contain every word; all applications for an empty text"""
        where, values = [], []
        for word in words.lower().split():
            pattern = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("lower(name || ' ' || slug || ' ' || description) LIKE ? ESCAPE '\\'")
            values.append(pattern)
        sql = "SELECT slug, name, description FROM apps %s ORDER BY name COLLATE NOCASE LIMIT ? OFFSET ?" % (
            "WHERE " + " AND ".join(where) if where else "")
        with self._db() as db:
            return db.execute(sql, values + [limit, offset]).fetchall()

    def record_installed(self, slug, files):
        """Remember which application the database files in the target directory came from."""
        with self._db() as db:
            for name in files:
                db.execute("INSERT OR REPLACE INTO installed VALUES (?, ?)", (name, slug))

    def installed_files(self, directory):
        """{file name: slug} of the recorded files that are still there; a deleted file is not installed any more."""
        try:
            present = set(os.listdir(directory))
        except OSError:
            return {}
        with self._db() as db:
            return {f: s for f, s in db.execute("SELECT file, slug FROM installed") if f in present}

    def installed_apps(self, directory):
        """[(slug, name, description)] of the installed applications"""
        slugs = sorted(set(self.installed_files(directory).values()))
        with self._db() as db:
            rows = [db.execute("SELECT slug, name, description FROM apps WHERE slug = ?", (s,)).fetchone() or (s, name_of(s), "") for s in slugs]
        return sorted(rows, key=lambda r: r[1].lower())

    def search_site(self, words):
        """Ask the site, which also looks into the full descriptions; what it finds is stored."""
        apps = self.client.search(words)
        with self._db() as db:
            self._store(db, apps)
        return [(a.slug, a.name, a.description) for a in apps]


class _Connection:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.db = sqlite3.connect(self.path, timeout=30)
        return self.db

    def __exit__(self, kind, value, traceback):
        if kind is None:
            self.db.commit()
        self.db.close()
        return False
