"""SQLite local. Un fichier par mode (démo, replay, simulation) et un fichier commun pour la configuration et la macro."""
from __future__ import annotations
import json, sqlite3, threading, time
from pathlib import Path
from ..config import default_doc, validate, digest, read_files, ConfigError

J = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"), default=str)


class DB:
    DDL = ""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.lock = path, threading.RLock()
        self.c = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=NORMAL")
        self.c.executescript("CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);" + self.DDL)

    def q(self, sql, *a):
        with self.lock:
            return self.c.execute(sql, a).fetchall()

    def many(self, sql, rows):
        with self.lock:
            self.c.execute("BEGIN")
            try:
                self.c.executemany(sql, rows)
                self.c.execute("COMMIT")
            except Exception:
                self.c.execute("ROLLBACK"); raise

    def get(self, k, d=None):
        r = self.q("SELECT v FROM kv WHERE k=?", k)
        return json.loads(r[0][0]) if r else d

    def set(self, k, v):
        self.q("INSERT INTO kv VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, J(v))

    def close(self):
        with self.lock:
            self.c.close()


class ModeDB(DB):
    """Journal, trades et analyses d'un seul mode : aucun mélange possible entre démo, replay et simulation."""
    DDL = """CREATE TABLE IF NOT EXISTS journal(run TEXT, n INTEGER, t INTEGER, type TEXT, inst TEXT, msg TEXT, data TEXT, PRIMARY KEY(run, n));
    CREATE TABLE IF NOT EXISTS trades(run TEXT, id TEXT, t INTEGER, data TEXT, PRIMARY KEY(run, id));
    CREATE TABLE IF NOT EXISTS analyses(id TEXT PRIMARY KEY, run TEXT, t INTEGER, created REAL, data TEXT);
    CREATE TABLE IF NOT EXISTS runs(run TEXT PRIMARY KEY, created REAL, data TEXT);"""

    def journal_add(self, run, rows):
        if rows:
            self.many("INSERT OR REPLACE INTO journal VALUES(?,?,?,?,?,?,?)", [(run, r["n"], r["t"], r["type"], r["inst"], r["msg"], J(r["data"])) for r in rows])

    def journal_cut(self, run, n):
        self.q("DELETE FROM journal WHERE run=? AND n>=?", run, n)

    def trade_put(self, run, d):
        self.q("INSERT OR REPLACE INTO trades VALUES(?,?,?,?)", run, d["trade_id"], d["t_open"], J(d))

    def trades(self, run=None):
        r = self.q("SELECT run,data FROM trades WHERE run=? ORDER BY t", run) if run else self.q("SELECT run,data FROM trades ORDER BY t")
        return [json.loads(x[1]) | {"run": x[0]} for x in r]

    def analysis_put(self, a):
        self.q("INSERT OR REPLACE INTO analyses VALUES(?,?,?,?,?)", a["id"], a["run"], a["t_ref"], a["created"], J(a))

    def analyses(self, limit=200):
        return [json.loads(x[0]) for x in self.q("SELECT data FROM analyses ORDER BY created DESC LIMIT ?", limit)]

    def analysis(self, i):
        r = self.q("SELECT data FROM analyses WHERE id=?", i)
        return json.loads(r[0][0]) if r else None


class CommonDB(DB):
    DDL = """CREATE TABLE IF NOT EXISTS configs(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, version TEXT, created REAL, doc TEXT);
    CREATE TABLE IF NOT EXISTS series(id TEXT, period TEXT, version INTEGER, value REAL, received REAL, label TEXT, source TEXT, PRIMARY KEY(id, period, version));
    CREATE TABLE IF NOT EXISTS news(feed TEXT, id TEXT, title TEXT, link TEXT, published INTEGER, received REAL, summary TEXT, shown REAL, PRIMARY KEY(feed, id));
    CREATE TABLE IF NOT EXISTS series_meta(id TEXT PRIMARY KEY, label TEXT, theme TEXT, unit TEXT, source TEXT);
    CREATE TABLE IF NOT EXISTS cal(id TEXT, version INTEGER, received REAL, source TEXT, data TEXT, PRIMARY KEY(id, version));
    CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY, inst TEXT, horizon INTEGER, name TEXT, created REAL, data TEXT);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, kind TEXT, created REAL, data TEXT);"""

    def __init__(self, path):
        super().__init__(path)
        if not self.q("SELECT 1 FROM configs LIMIT 1"):
            self.set("active", self.config_add(self._first()))

    @staticmethod
    def _first():
        """Profil initial lu dans config/ ; à défaut, valeurs du registre."""
        d = Path(__file__).resolve().parents[3] / "config"
        try:
            return read_files(d)
        except FileNotFoundError:
            return default_doc()
        except (ConfigError, ValueError, KeyError) as e:
            print(f"Profil du dossier config/ ignoré : {e}")
            return default_doc()

    # configurations versionnées, jamais réécrites
    def config_add(self, doc):
        doc = validate(doc)
        v = digest(doc)
        with self.lock:
            r = self.q("SELECT id FROM configs WHERE version=? AND name=?", v, doc["name"])
            if r:
                return r[0][0]
            self.q("INSERT INTO configs(name,version,created,doc) VALUES(?,?,?,?)", doc["name"], v, time.time(), J(doc))
            return self.q("SELECT last_insert_rowid()")[0][0]

    def configs(self):
        a = self.get("active")
        return [{"id": i, "name": n, "version": v, "created": c, "active": i == a} for i, n, v, c in self.q("SELECT id,name,version,created FROM configs ORDER BY id DESC")]

    def config(self, i=None):
        r = self.q("SELECT id,doc,version FROM configs WHERE id=?", i or self.get("active"))
        if not r:
            raise KeyError("configuration inconnue")
        return {"id": r[0][0], "doc": json.loads(r[0][1]), "version": r[0][2]}

    # séries économiques : chaque révision garde sa date de réception
    def series_put(self, sid, rows, label, source):
        cur = {p: (v, n) for p, v, n in self.q("SELECT period,value,MAX(version) FROM series WHERE id=? GROUP BY period", sid)}
        now = time.time()
        new = [(sid, r["period"], cur[r["period"]][1] + 1 if r["period"] in cur else 1, r["value"], now, label, source) for r in rows if r["period"] not in cur or abs(cur[r["period"]][0] - r["value"]) > 1e-9]
        if new:
            self.many("INSERT INTO series VALUES(?,?,?,?,?,?,?)", new)
        return len(new)

    def series_has(self, sid, prefix):
        return bool(self.q("SELECT 1 FROM series WHERE id=? AND period LIKE ? LIMIT 1", sid, prefix + "%"))

    def series_get(self, sid):
        return [{"period": p, "value": v, "version": n, "received": r} for p, v, n, r in self.q("SELECT period,value,MAX(version),received FROM series WHERE id=? GROUP BY period ORDER BY period", sid)]

    def series_list(self):
        return [dict(zip(("id", "label", "source", "n", "last", "received", "revisions"), r)) for r in self.q("SELECT id,MAX(label),MAX(source),COUNT(DISTINCT period),MAX(period),MAX(received),SUM(version>1) FROM series GROUP BY id ORDER BY id")]

    def news_put(self, feed, items):
        have = {r[0] for r in self.q("SELECT id FROM news WHERE feed=?", feed)}
        new = [(feed, x["id"], x["title"], x["link"], x["published"], time.time(), x["summary"]) for x in items if x["id"] not in have]
        if new:
            self.many("INSERT OR IGNORE INTO news(feed,id,title,link,published,received,summary) VALUES(?,?,?,?,?,?,?)", new)
        return len(new)

    def news(self, limit=60):
        """Le premier affichage est daté une seule fois, séparément de la publication et de la réception."""
        self.q("UPDATE news SET shown=? WHERE shown IS NULL AND rowid IN (SELECT rowid FROM news ORDER BY published DESC LIMIT ?)", time.time(), limit)
        return [dict(zip(("feed", "id", "title", "link", "published", "received", "summary", "shown"), r)) for r in self.q("SELECT feed,id,title,link,published,received,summary,shown FROM news ORDER BY published DESC LIMIT ?", limit)]

    def series_revisions(self, since: float):
        """Valeurs révisées reçues depuis `since`, avec la valeur qu'elles remplacent."""
        q = "SELECT b.id,b.label,b.source,b.period,a.value,b.value,b.received FROM series b JOIN series a ON a.id=b.id AND a.period=b.period AND a.version=b.version-1 WHERE b.received>=? ORDER BY b.received DESC,b.period DESC"
        return [dict(zip(("id", "label", "source", "period", "old", "value", "received"), r)) for r in self.q(q, since)]

    def news_recent(self, since: int):
        return [dict(zip(("feed", "title", "link", "published"), r)) for r in self.q("SELECT feed,title,link,published FROM news WHERE published>=? ORDER BY published DESC LIMIT 300", since)]

    def series_import(self, sid, d):
        self.q("INSERT OR REPLACE INTO series_meta VALUES(?,?,?,?,?)", sid, d["label"], d["theme"], d["unit"], d["source"])
        return self.series_put(sid, d["rows"], d["label"], d["source"])

    def series_meta(self):
        return {r[0]: {"label": r[1], "theme": r[2], "unit": r[3], "source": r[4], "freq": "import", "sa": None, "link": ""} for r in self.q("SELECT id,label,theme,unit,source FROM series_meta")}

    def calendar_put(self, source, evs):
        from ..macro_calendar.ics import classify
        n = 0
        cur = {i: (v, json.loads(d)) for i, v, d in self.q("SELECT id,MAX(version),data FROM cal WHERE source=? GROUP BY id", source)}
        rows = []
        for e in evs:
            fam, kind = e.get("family"), e.get("kind")
            if not fam:
                fam, kind = classify(e["title"])
            d = {**e, "family": fam, "kind": kind or "low", "source": source}
            old = cur.get(e["uid"])
            if old is None or old[1] != d:
                rows.append((e["uid"], (old[0] if old else 0) + 1, time.time(), source, J(d)))
                n += 1
        if rows:
            self.many("INSERT INTO cal VALUES(?,?,?,?,?)", rows)
        return n

    def calendar(self):
        return [json.loads(d) | {"version": v, "received": r} for v, r, d in self.q("SELECT MAX(version),received,data FROM cal GROUP BY id")]

    def model_put(self, m):
        self.q("INSERT OR REPLACE INTO models VALUES(?,?,?,?,?,?)", m.get("model_id") or f"{m['name']}-{m['inst']}-{m['horizon']}-refus", m["inst"], m["horizon"], m["name"], time.time(), J(m))

    def models(self):
        return [json.loads(d) | {"created": c} for c, d in self.q("SELECT created,data FROM models ORDER BY created DESC")]

    def model(self, inst, h, name="base"):
        r = self.q("SELECT data FROM models WHERE inst=? AND horizon=? AND name=? ORDER BY created DESC LIMIT 1", inst, h, name)
        return json.loads(r[0][0]) if r else None

    def job_put(self, i, kind, d):
        self.q("INSERT OR REPLACE INTO jobs VALUES(?,?,?,?)", i, kind, time.time(), J(d))

    def job(self, i):
        r = self.q("SELECT data FROM jobs WHERE id=?", i)
        return json.loads(r[0][0]) if r else None

    def job_status(self, i):
        r = self.q("SELECT json_extract(data,'$.status') FROM jobs WHERE id=?", i)
        return r[0][0] if r else None

    def jobs(self, limit=40):
        return [dict(zip(("id", "kind", "created"), r)) for r in self.q("SELECT id,kind,created FROM jobs ORDER BY created DESC LIMIT ?", limit)]
