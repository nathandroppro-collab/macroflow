"""Fait tourner le serveur de MACROFLOW, inchangé, dans un navigateur (Pyodide).

Un navigateur n'offre à Python ni fils, ni processus, ni DuckDB, ni accès libre aux autres sites. Ce module remplace ces points de contact, et rien d'autre :
les fils courts s'exécutent à la suite, les boucles sans fin sont cadencées par `boucle()`, les études partent vers d'autres fils de calcul de la page,
les jeux importés sont interrogés avec SQLite, et ce qui demande Parquet ou le réseau l'annonce au lieu de faire semblant.
"""
import asyncio, concurrent.futures as cf, json, pickle, re, sqlite3, sys, threading, time, types
from pathlib import Path

SANS_FIN = {"_macro_loop", "_gex_loop", "_loop"}
ABSENT = "Fonction réservée à la version installée sur votre ordinateur"


class SurPlace:
    """Exécuteur sans fil : chaque tâche est calculée dès son dépôt."""
    _processes = None

    def __init__(self, *a, **k):
        pass

    def submit(self, fn, /, *a, **k):
        f = cf.Future()
        try:
            f.set_result(fn(*a, **k))
        except Exception as ex:
            f.set_exception(ex)
        return f

    def shutdown(self, *a, **k):
        pass


class Distant:
    """Études du Laboratoire : chaque calcul part vers un autre fil de la page, le cockpit reste fluide.

    confier(numéro, octets, jeu) dépose un calcul ; deposer(jeu, octets) fournit une seule fois les fichiers du jeu importé qu'il utilise."""
    _processes = None

    def __init__(self, confier, deposer, var):
        self.confier, self.deposer, self.var, self.attente, self.jeux, self.n = confier, deposer, Path(var), {}, set(), 0

    def _jeu(self, a):
        ds = a[1] if isinstance(a[0], str) else a[0].get("source")
        d = self.var / "datasets" / str(ds)
        if ds in (None, "synthetic") or not d.is_dir():
            return ""
        F = [p for p in d.iterdir() if p.is_file()]
        cle = f"{ds}@{max(p.stat().st_mtime_ns for p in F)}"
        if cle not in self.jeux:
            self.jeux.add(cle)
            self.deposer(cle, pickle.dumps({p.relative_to(self.var).as_posix(): p.read_bytes() for p in F}, protocol=5))
        return cle

    def submit(self, fn, /, *a):
        self.n += 1
        f = self.attente[self.n] = cf.Future()
        self.confier(self.n, pickle.dumps((fn, a), protocol=5), self._jeu(a))
        return f

    def recevoir(self, n, ok, octets):
        if (f := self.attente.pop(n, None)) is not None:
            f.set_result(pickle.loads(octets)) if ok else f.set_exception(RuntimeError(octets.decode("utf-8")))

    def shutdown(self, *a, **k):
        pass


def calculer(octets):
    """Dans un fil de calcul : (réussite, octets du résultat ou du message d'erreur)."""
    try:
        fn, a = pickle.loads(octets)
        return True, pickle.dumps(fn(*a), protocol=5)
    except Exception as ex:
        return False, f"{type(ex).__name__} : {ex}".encode()


def ranger(var, octets):
    """Dans un fil de calcul : fichiers d'un jeu importé, déposés par le cockpit."""
    for n, b in pickle.loads(octets).items():
        p = Path(var) / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)


def _mener(self, steps, end):
    async def go():
        try:
            for fs in steps:
                await asyncio.wait([asyncio.wrap_future(f) for f in fs])
        except Exception as ex:
            return end(ex)
        end(None)
    self._encours = getattr(self, "_encours", set())
    t = asyncio.get_running_loop().create_task(go())
    self._encours.add(t)
    t.add_done_callback(self._encours.discard)


def etudes(hub, confier, deposer):
    """Branche le Laboratoire sur les fils de calcul de la page."""
    type(hub.jobs)._lead = _mener
    hub.jobs.pool = Distant(confier, deposer, hub.var)
    return hub.jobs.pool


def _demarrer(fil):
    if getattr(fil._target, "__name__", "") not in SANS_FIN:
        asyncio.get_running_loop().call_soon(fil.run)


async def _direct(fn, /, *a, **k):
    return fn(*a, **k)


async def _anyio(fn, *a, abandon_on_cancel=False, cancellable=None, limiter=None):
    return fn(*a)


def _module(nom, **k):
    m = types.ModuleType(nom)
    m.__dict__.update(k)
    sys.modules[nom] = m
    return m


def _refus(nom):
    def lire(attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        raise ValueError(ABSENT)
    m = _module(nom)
    m.__getattr__ = lire
    return m


def installer(memoire):
    """À appeler avant d'importer macroflow. memoire() rend la taille de la mémoire WebAssembly, en octets."""
    cf.ThreadPoolExecutor = cf.ProcessPoolExecutor = SurPlace
    threading.Thread.start, threading.Thread.join = _demarrer, lambda fil, timeout=None: None
    asyncio.to_thread = _direct
    import anyio.to_thread
    anyio.to_thread.run_sync = _anyio

    class Process:
        def memory_info(self):
            return types.SimpleNamespace(rss=memoire())

        def cpu_times(self):
            return time.process_time(), 0.0
    _module("psutil", Process=Process)
    pa = _refus("pyarrow")
    pa.parquet = _refus("pyarrow.parquet")
    _refus("duckdb")


class Valeur:
    def __init__(self, v):
        self.as_py = lambda: v


class Colonne:
    def __init__(self, v):
        self.v = v

    def __getitem__(self, i):
        return Valeur(self.v[i])

    def to_numpy(self, zero_copy_only=True):
        import numpy as np
        return np.array(self.v, np.int64 if not self.v or isinstance(self.v[0], int) else None)


class Table:
    """Résultat d'une requête, avec les seules lectures dont le serveur se sert."""

    def __init__(self, noms, lignes):
        self.noms, self.lignes, self.num_rows = noms, lignes, len(lignes)

    def column(self, nom):
        i = self.noms.index(nom)
        return Colonne([x[i] for x in self.lignes])

    def to_pylist(self):
        return [dict(zip(self.noms, x)) for x in self.lignes]


def jeux_locaux(FL):
    """Jeux importés : mêmes requêtes que la version installée, posées à SQLite au lieu de DuckDB."""
    bases = {}

    def ecrire(cols, chemin, **_):
        Path(chemin).write_bytes(pickle.dumps(cols, protocol=5))

    def parquet(_):
        raise ValueError("Fichier Parquet : version installée seulement. Dans cette page, importez un CSV.")

    def base(fichiers):
        cle = tuple((f, Path(f).stat().st_mtime_ns) for f in fichiers)
        if cle not in bases:
            while len(bases) > 3:
                bases.pop(next(iter(bases))).close()
            c = sqlite3.connect(":memory:")
            for i, f in enumerate(fichiers):
                d = pickle.loads(Path(f).read_bytes())          # écrit par cette page
                if not i:
                    c.execute(f"CREATE TABLE d({', '.join(d)})")
                c.executemany(f"INSERT INTO d({', '.join(d)}) VALUES({', '.join('?' * len(d))})", zip(*d.values()))
            c.execute("CREATE INDEX dx ON d(root, contract, t)")
            bases[cle] = c
        return bases[cle]

    def table(self, ds, kind, where="", cols="*"):
        fs = [str(self.path(ds) / x["file"]) for x in self.meta(ds)["files"].get(kind, [])]
        if not fs:
            return None
        q = f"SELECT {cols} FROM d {where}".replace("//", "/").replace("::BIGINT", "")
        q = re.sub(r"ORDER BY ([\w, ]+?)( LIMIT|$)", lambda m: "ORDER BY " + ", ".join(f"{x.strip()} NULLS LAST" for x in m[1].split(",")) + m[2], q)
        r = base(fs).execute(q)
        return Table([x[0] for x in r.description], r.fetchall())
    FL.pa, FL.pq = types.SimpleNamespace(table=lambda c: c), types.SimpleNamespace(write_table=ecrire, ParquetFile=parquet)
    FL.Datasets.table = table


def preparer(hub, livre):
    """Données livrées avec la page : séries et messages publics, études déjà calculées. Aucune requête vers un autre site."""
    c = hub.common
    if livre and not c.get("livre"):
        for t, n in (("series", 7), ("news", 8), ("series_meta", 5), ("jobs", 4)):
            if livre.get(t):
                c.many(f"INSERT OR IGNORE INTO {t} VALUES({','.join('?' * n)})", livre[t])
        c.set("livre", livre.get("date"))
    jour = c.get("livre")

    def synchroniser(only=None):
        raise ValueError("Cette page ne peut pas appeler d'autres sites." + (f" Elle contient les données officielles reçues le {jour}." if jour else "") + " La version installée se synchronise.")
    hub.do_sync = synchroniser


def etat(var, vu={}):
    """Fichiers à garder dans le navigateur, ou None si rien n'a changé depuis le dernier appel."""
    var = Path(var)
    f = {p.relative_to(var).as_posix(): p for p in var.rglob("*") if p.is_file() and p.relative_to(var).parts[0] not in ("cache", "tmp")}
    cle = {n: (p.stat().st_mtime_ns, p.stat().st_size) for n, p in f.items()}
    if cle == vu.get("cle"):
        return None
    vu["cle"] = cle
    return {n: p.read_bytes() for n, p in f.items()}


class Pont:
    """Appelle l'application ASGI sans serveur ni port : une requête ou un canal à la fois, dans la boucle du navigateur."""

    def __init__(self, app):
        self.app, self.canaux = app, {}

    def _portee(self, genre, chemin, methode=None, entetes=()):
        p, _, q = chemin.partition("?")
        from urllib.parse import unquote
        s = {"type": genre, "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1", "scheme": "http" if genre == "http" else "ws", "path": unquote(p), "raw_path": p.encode(), "query_string": q.encode(), "root_path": "",
             "headers": [(b"host", b"127.0.0.1"), *((a.lower().encode(), b.encode()) for a, b in entetes)], "client": ("127.0.0.1", 0), "server": ("127.0.0.1", 0), "state": {}}
        return s | ({"method": methode} if genre == "http" else {"subprotocols": []})

    async def requete(self, methode, chemin, entetes, corps):
        """(statut, en-têtes, octets) de la réponse."""
        lu, out, fin = False, {"statut": 500, "entetes": [], "corps": []}, asyncio.Event()

        async def receive():
            nonlocal lu
            if not lu:
                lu = True
                return {"type": "http.request", "body": corps, "more_body": False}
            await fin.wait()
            return {"type": "http.disconnect"}

        async def send(m):
            if m["type"] == "http.response.start":
                out["statut"], out["entetes"] = m["status"], [(a.decode("latin-1"), b.decode("latin-1")) for a, b in m.get("headers", [])]
            elif m["type"] == "http.response.body":
                out["corps"].append(bytes(m.get("body", b"")))
                if not m.get("more_body"):
                    fin.set()
        await self.app(self._portee("http", chemin, methode, entetes), receive, send)
        return out["statut"], out["entetes"], b"".join(out["corps"])

    def ouvrir(self, num, chemin, vers_page):
        """Canal WebSocket. vers_page(num, événement, texte) transmet à l'interface."""
        file = asyncio.Queue()
        self.canaux[num] = file
        file.put_nowait({"type": "websocket.connect"})

        async def send(m):
            if m["type"] == "websocket.accept":
                vers_page(num, "open", "")
            elif m["type"] == "websocket.send":
                vers_page(num, "message", m["text"] if m.get("text") is not None else m["bytes"].decode())
            elif m["type"] == "websocket.close":
                vers_page(num, "close", "")

        async def go():
            try:
                await self.app(self._portee("websocket", chemin), file.get, send)
            finally:
                if self.canaux.pop(num, None) is not None:
                    vers_page(num, "close", "")
        asyncio.get_running_loop().create_task(go())

    def message(self, num, texte):
        if num in self.canaux:
            self.canaux[num].put_nowait({"type": "websocket.receive", "text": texte})

    def fermer(self, num):
        if (f := self.canaux.pop(num, None)) is not None:
            f.put_nowait({"type": "websocket.disconnect", "code": 1000})


async def boucle(hub):
    """Horloge des moteurs : même cadence que le fil de la version installée."""
    gex = 0.0
    while not hub.closing:
        a = time.perf_counter()
        for rt in list(hub.rts.values()):
            if rt.playing and rt.eng is not None:
                rt.beat(a)
        if a - gex > 1:
            gex = a
            hub.gex_beat()
        await asyncio.sleep(max(.002, .015 - (time.perf_counter() - a)))
