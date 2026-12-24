"""Assemble la version navigateur de MACROFLOW : la même interface et le même moteur, sans installation.

    python scripts/page_navigateur.py DOSSIER [--var DOSSIER] [--cache DOSSIER]

Python tourne dans la page grâce à Pyodide (licence MPL-2.0, gratuit). Les fichiers écrits sont lisibles : sources Python en texte, modules WebAssembly tels quels.
Avec --var, la page emporte les séries macro publiques et les études de ce dossier de données ; aucun jeu importé, réglage ni trade n'est copié.
Chaque téléchargement est contrôlé par son empreinte SHA-256. À lancer avec le Python du projet : les bibliothèques sont copiées depuis son environnement.
"""
from __future__ import annotations
import argparse, base64, hashlib, importlib.metadata as md, io, json, os, re, shutil, sqlite3, subprocess, sys, tarfile, time, urllib.request, zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
PYODIDE = "314.0.8"
TELECHARGER = {
    f"pyodide-core-{PYODIDE}.tar.bz2": (f"https://github.com/pyodide/pyodide/releases/download/{PYODIDE}/pyodide-core-{PYODIDE}.tar.bz2", "ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37"),
    "numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl": (f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl", "a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf"),
    "pydantic_core-2.50.5-cp314-cp314-pyemscripten_2026_0_wasm32.whl": ("https://files.pythonhosted.org/packages/83/47/375ab34f3907a0f40cebe2c3cea3e2c25dcf58e0f591991b85604b7258fc/pydantic_core-2.50.5-cp314-cp314-pyemscripten_2026_0_wasm32.whl", "b2910ec0fa5aeb9bef70156f2b79f4783978fdcfaa7b2f1b5d1814458d2e79a1"),
}
PURS = ("fastapi", "starlette", "pydantic", "anyio", "idna", "annotated-types", "annotated-doc", "typing_extensions", "typing-inspection", "opentelemetry-api", "python-multipart", "defusedxml")
FUSEAUX = ("America/New_York", "America/Chicago", "Europe/Paris", "Europe/London", "Asia/Tokyo", "UTC", "Etc/UTC")
# Parties de la bibliothèque standard sans usage ici : tests, consoles, protocoles de messagerie.
INUTILES = re.compile(r"^(unittest|_pyrepl|xmlrpc|wsgiref|pydoc_data|curses|dbm|ensurepip|venv|idlelib|tkinter|turtledemo|test|lib2to3)/|^(pdb|bdb|doctest|pydoc|mailbox|imaplib|smtplib|poplib|ftplib|turtle|pickletools|webbrowser|_pydatetime|antigravity|this|cProfile|pstats|trace|tabnanny|pyclbr|modulefinder|zipapp|netrc|plistlib|wave|optparse|cmd|rlcompleter|sndhdr)\.py$")
CODAGES = {"__init__", "aliases", "ascii", "base64_codec", "charmap", "cp1252", "cp437", "hex_codec", "idna", "iso8859_1", "iso8859_15", "latin_1", "punycode", "raw_unicode_escape", "undefined", "unicode_escape", "utf_16", "utf_16_be", "utf_16_le", "utf_32", "utf_8", "utf_8_sig"}


def obtenir(cache, nom):
    url, sha = TELECHARGER[nom]
    p = cache / nom
    if not p.exists():
        print("téléchargement", url, flush=True)
        with urllib.request.urlopen(url, timeout=120) as r:
            p.write_bytes(r.read())
    b = p.read_bytes()
    if hashlib.sha256(b).hexdigest() != sha:
        sys.exit(f"{p} : empreinte inattendue, rien n'est utilisé. Supprimez ce fichier et relancez.")
    return b


def donnees(var):
    """Séries, messages officiels et études d'une base locale. Lecture seule."""
    if not var:
        return {}
    c = sqlite3.connect(f"file:{Path(var).resolve().as_posix()}/commun.sqlite?mode=ro", uri=True)
    q = lambda t, o: [list(r) for r in c.execute(f"SELECT * FROM {t} ORDER BY {o}")]
    d = {"series": q("series", "id, period, version"), "news": q("news", "published"), "series_meta": q("series_meta", "id"), "jobs": [j for j in q("jobs", "created") if json.loads(j[3])["status"] == "terminé"]}
    d["date"] = time.strftime("%d/%m/%Y", time.localtime(max((r[4] for r in d["series"]), default=time.time())))
    return d


def licences(roues):
    """Texte de licence de chaque composant embarqué, dans un seul fichier lisible."""
    L = [f"MACROFLOW, version navigateur : composants libres embarqués.\n\nPyodide {PYODIDE}, licence MPL-2.0, code source : https://github.com/pyodide/pyodide\nPython 3.14, licence PSF : https://docs.python.org/3/license.html\nSQLite, domaine public : https://www.sqlite.org/copyright.html\nInterface : voir ui/licences-tiers.txt"]
    for z in roues:
        L += [f"{n}\n\n{z.read(n).decode('utf-8', 'replace')}" for n in z.namelist() if re.search(r"dist-info/(licenses/)?.*(LICEN[SC]E|COPYING|NOTICE)", n)]
    for p in (*PURS, "tzdata"):
        d = md.distribution(p)
        T = [f for f in d.files if re.search(r"dist-info/(licenses/)?.*(LICEN[SC]E|COPYING|NOTICE)", f.as_posix())]
        L += [f"{p} {d.version} · {f.name}\n\n{f.locate().read_text('utf-8', 'replace')}" for f in T] or [f"{p} {d.version} · licence {d.metadata.get('License-Expression') or d.metadata.get('License') or 'indiquée dans ses métadonnées'}"]
    return ("\n\n" + "=" * 100 + "\n\n").join(L)


def assembler(sortie: Path, cache: Path, var: Path | None):
    cache.mkdir(parents=True, exist_ok=True)
    if sortie.exists() and any(sortie.iterdir()) and not (sortie / "python" / "plan.json").exists():
        sys.exit(f"{sortie} contient autre chose : choisissez un dossier vide")
    for d in ("python", "pyodide", "ui"):
        shutil.rmtree(sortie / d, ignore_errors=True)
        (sortie / d).mkdir(parents=True)
    core, numpy, pyd = (obtenir(cache, n) for n in TELECHARGER)
    texte, binaire, modules, std = {}, {}, [], {}
    with tarfile.open(fileobj=io.BytesIO(core)) as t:
        lire = lambda n: t.extractfile(f"pyodide/{n}").read()
        for n in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json"):
            (sortie / "pyodide" / n).write_bytes(lire(n))
        with zipfile.ZipFile(io.BytesIO(lire("python_stdlib.zip"))) as z:
            for n in z.namelist():
                if n.endswith("/") or INUTILES.search(n) or n.startswith("encodings/") and Path(n).stem not in CODAGES:
                    continue
                std[n] = z.read(n).decode("utf-8")
    for roue in (numpy, pyd):
        with zipfile.ZipFile(io.BytesIO(roue)) as z:
            for n in z.namelist():
                if n.endswith(".so"):
                    f = re.sub(r"\.cpython-.*", "", n).replace("/", ".") + ".wasm"
                    (sortie / "python" / f).write_bytes(z.read(n))
                    modules.append({"fichier": f, "chemin": n})
                elif n.endswith(".py") and not re.search(r"/(tests|f2py|distutils|_pyinstaller)/|/conftest\.py$", n) or n.endswith(("dist-info/METADATA", "dist-info/entry_points.txt")):
                    texte[n] = z.read(n).decode("utf-8")
    for p in PURS:
        for f in md.distribution(p).files:
            n = f.as_posix()
            if n.startswith("..") or "__pycache__" in n:
                continue
            if n.endswith((".py", "dist-info/METADATA", "dist-info/entry_points.txt")) and not re.search(r"(^|/)(tests?|_docs)/", n):
                texte[n] = f.locate().read_text("utf-8")
    for n in texte:
        if n.endswith("METADATA"):
            texte[n] = texte[n].split("\n\n")[0] + "\n"      # l'en-tête suffit ; la présentation du paquet n'est pas utile ici
    base = Path(md.distribution("tzdata").locate_file("tzdata"))
    texte["tzdata/__init__.py"] = texte["tzdata/zoneinfo/__init__.py"] = ""
    for z in FUSEAUX:
        for i in range(1, len(z.split("/"))):
            texte[f"tzdata/zoneinfo/{'/'.join(z.split('/')[:i])}/__init__.py"] = ""
        binaire[f"tzdata/zoneinfo/{z}"] = base64.b64encode((base / "zoneinfo" / z).read_bytes()).decode()
    app = {f"/macroflow/server/{f.relative_to(RACINE / 'server').as_posix()}": f.read_text("utf-8") for f in sorted((RACINE / "server").rglob("*.py"))}
    app["adaptateur.py"] = (RACINE / "navigateur" / "adaptateur.py").read_text("utf-8")
    for extra in ("config", "samples"):
        for f in sorted((RACINE / extra).rglob("*")):
            if f.is_file() and f.suffix in (".json", ".csv", ".md", ".txt"):
                app[f"/macroflow/{f.relative_to(RACINE).as_posix()}"] = f.read_text("utf-8")
    ecrire = lambda n, d: (sortie / "python" / n).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), "utf-8")
    ecrire("bibliotheque.json", std); ecrire("paquets.json", {"texte": texte, "binaire": binaire}); ecrire("macroflow.json", {"texte": app}); ecrire("donnees.json", donnees(var))
    env = {**os.environ, "BROWSER": "none"}
    subprocess.run(["npx", "vite", "build", "--base", "./", "--outDir", str((sortie / "ui").resolve()), "--emptyOutDir", "--logLevel", "warn"], cwd=RACINE / "web", check=True, env=env, shell=os.name == "nt")
    for f in (sortie / "ui" / "assets").glob("*.woff"):
        f.unlink()                                 # les navigateurs capables de WebAssembly lisent tous le woff2
    h = (sortie / "ui" / "index.html").read_text("utf-8")
    js, css = re.search(r'src="\./(assets/[^"]+\.js)"', h)[1], re.search(r'href="\./(assets/[^"]+\.css)"', h)[1]
    (sortie / "ui" / "index.html").unlink()
    for n in ("moteur.js", "pont.js", "apercu.jpg"):
        shutil.copy(RACINE / "navigateur" / n, sortie / n)
    page = (RACINE / "navigateur" / "index.html").read_text("utf-8").replace("@CSS@", f"./ui/{css}").replace("@JS@", f"./ui/{js}")
    (sortie / "index.html").write_text(page, "utf-8")
    poids = sum(f.stat().st_size for f in (sortie / "python").iterdir())
    ecrire("plan.json", {"octets": poids, "modules": modules})
    (sortie / "licences.txt").write_text(licences([zipfile.ZipFile(io.BytesIO(r)) for r in (numpy, pyd)]), "utf-8")
    tout = [f for f in sortie.rglob("*") if f.is_file()]
    print(f"{sortie} : {len(tout)} fichiers, {sum(f.stat().st_size for f in tout) / 1e6:.1f} Mo")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="Version navigateur de MACROFLOW")
    a.add_argument("dossier", type=Path)
    a.add_argument("--cache", type=Path, default=RACINE / "var" / "cache" / "navigateur")
    a.add_argument("--var", type=Path, help="dossier de données dont on reprend les séries publiques et les études")
    o = a.parse_args()
    assembler(o.dossier, o.cache, o.var)
