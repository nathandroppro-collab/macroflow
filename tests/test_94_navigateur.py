"""Version navigateur : même serveur sur un seul fil, mêmes résultats. Le contrôle dans un vrai navigateur est tests/e2e/navigateur.cjs."""
import asyncio, importlib.util, json, os, re, subprocess, sys, time
from pathlib import Path
import numpy as np
import pytest
from macroflow.adapters import files as FL
from macroflow.config import default_doc, effective
from macroflow.timeutil import MIN
from suite_commune import derouler
ROOT = Path(__file__).resolve().parents[1]


def adaptateur():
    s = importlib.util.spec_from_file_location("adaptateur", ROOT / "navigateur" / "adaptateur.py")
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


def ecart(a, b, ou=""):
    """Premier endroit où deux réponses diffèrent."""
    if isinstance(a, dict) and isinstance(b, dict):
        return next((e for k in {**a, **b} if (e := ecart(a.get(k, "absent"), b.get(k, "absent"), f"{ou}.{k}"))), None)
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return next((e for i, (x, y) in enumerate(zip(a, b)) if (e := ecart(x, y, f"{ou}[{i}]"))), None)
    return None if a == b else (ou, str(a)[:120], str(b)[:120])


def test_un_seul_fil_memes_resultats(client, tmp_path):
    """Démo, analyse, bot, options, import, étude : réponses identiques à celles du serveur habituel. Un seul fil, aucun processus, aucune synchronisation simulée."""
    async def appel(methode, chemin, corps=None, fichier=None):
        r = client.post(chemin, files={"file": (Path(fichier).name, Path(fichier).read_bytes(), "text/csv")}) if fichier else client.get(chemin) if methode == "GET" else client.post(chemin, json=corps)
        return r.status_code, r.json() if r.text[:1] in "{[" else r.text

    async def attendre(s):
        time.sleep(s)
    la = subprocess.Popen([sys.executable, str(ROOT / "tests" / "navigateur_local.py"), str(tmp_path / "page")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    ici = asyncio.run(derouler(appel, attendre)); brut, err = la.communicate(timeout=240); assert la.returncode == 0, err.decode("utf-8", "replace")[-2500:]
    d = json.loads(brut.decode("utf-8")); ici = json.loads(json.dumps(ici, ensure_ascii=False, default=str))
    assert [x[0] for x in d["suite"]] == [x[0] for x in ici]
    for a, b in zip(d["suite"], ici):
        assert a == b, (a[0], ecart(a, b))
    f = d["fin"]; assert f["canal"] == ["open", True, True, False] and f["fils"] == 1 and [(x["period"], x["value"]) for x in f["serie"]] == [("2026-11", 2.5)] and "24/12/2026" in f["synchro"]["error"] and "Parquet" in f["parquet"]["error"]
    assert f["inchange"] is None and {"commun.sqlite", "demo.sqlite"} <= set(f["garde"]) and not any(x.startswith(("cache", "tmp")) for x in f["garde"])


def test_jeux_importes_sans_duckdb(tmp_path, monkeypatch):
    """Séances, transactions, événements, bougies et contrôle des agresseurs : SQLite rend exactement ce que rend DuckDB sur 10 séances d'exemple."""
    src = ROOT / "samples" / "long"; lus = {k: FL.read_rows(src / f)[0] for k, f in (("trades", "transactions-fictives.parquet"), ("quotes", "cotations-fictives.parquet"))}
    cols = {}
    for k, f in (("trades", "transactions-fictives.parquet"), ("quotes", "cotations-fictives.parquet")):
        c, rep = FL.parse(src / f, k, FL.detect(lus[k])["mapping"], "UTC"); assert rep["valid"] > 1000; cols[k] = (c, rep)

    def lire(base):
        D = FL.Datasets(base); ds = None
        for k, (c, rep) in cols.items():
            ds = D.save("Essai", k, c, json.loads(json.dumps(rep, default=str)), {"fictive": True, "rights": True}, ds=ds)["id"]
        p = D.plan(ds); r, m = next(iter(p["contracts"].items())); d = p["days"][-1]; w = D.calendar(ds)[0].window(d, effective(default_doc(), r)); T = D.ticks(ds, r, m[d], w.start, w.end)
        return {"plan": str(p), "ticks": [getattr(T, a).tolist() for a in ("tt", "tp", "tq", "ts")], "events": D.events(ds, {r: m[d]}, w.start, w.start + 90 * MIN), "accord": D.check_sides(ds), "bougies": D.bars(ds, r, m[d], w.start, w.end)}
    a = lire(tmp_path / "duckdb"); assert len(a["ticks"][0]) > 1000 and len(a["events"]) > 1000
    for nom in ("pa", "pq"):
        monkeypatch.setattr(FL, nom, getattr(FL, nom))
    monkeypatch.setattr(FL.Datasets, "table", FL.Datasets.table)
    adaptateur().jeux_locaux(FL); b = lire(tmp_path / "sqlite")
    for k in a:
        assert a[k] == b[k], k


def test_entiers_64_bits_partout():
    """Un navigateur calcule en 32 bits par défaut : les microsecondes exigent un type explicite dans le générateur et les agrégats."""
    S = (ROOT / "server" / "macroflow" / "adapters" / "synthetic.py").read_text("utf-8")
    assert not [x for x in re.findall(r"np\.arange\([^)]*\)", S) if "int64" not in x and "1, 61" not in x]
    from macroflow.engine.factory import last_session, synth_history
    T = synth_history()[-1][1]; L = last_session(); assert all((getattr(T[r], a) == getattr(L[r], a)).all() for r in T for a in ("tt", "tp", "tq", "ts")) and T["MES"].tt.dtype == np.int64


def test_page_sans_secret_ni_dependance_cachee():
    """La page n'appelle aucun autre site, refuse un téléchargement dont l'empreinte a changé et n'emporte ni jeu importé, ni réglage, ni trade."""
    J = "".join((ROOT / "navigateur" / f).read_text("utf-8") for f in ("index.html", "pont.js", "moteur.js")); assert not re.findall(r"https?://", J)
    s = importlib.util.spec_from_file_location("page", ROOT / "scripts" / "page_navigateur.py"); P = importlib.util.module_from_spec(s); s.loader.exec_module(P)
    assert all(len(h) == 64 and u.startswith("https://") for u, h in P.TELECHARGER.values()) and P.donnees(None) == {}
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        n = next(iter(P.TELECHARGER)); (Path(d) / n).write_bytes(b"autre chose")
        with pytest.raises(SystemExit, match="empreinte"):
            P.obtenir(Path(d), n)
