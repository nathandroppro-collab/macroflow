"""Lancé dans un processus à part par test_94 : le serveur sur un seul fil et sans processus, tel qu'il tourne dans la version navigateur.

    python tests/navigateur_local.py DOSSIER_DE_DONNEES < demandes.json > reponses.json
"""
import asyncio, json, sys, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "navigateur")]
import adaptateur
adaptateur.installer(lambda: 196_000_000)
from macroflow.adapters import files
adaptateur.jeux_locaux(files)
from macroflow.api.app import create_app


async def main():
    app = create_app(Path(sys.argv[1]))
    hub, loop, out, pont = app.state.hub, asyncio.get_running_loop(), [], adaptateur.Pont(app)
    adaptateur.preparer(hub, {"date": "24/12/2026", "series": [["ESSAI", "2026-11", 1, 2.5, 1.0, "Série d'essai", "essai"]]})

    def confier(n, octets, jeu):                       # dans la page, un autre fil de calcul ; ici, la même fonction un instant plus tard
        loop.call_soon(lambda: etudes.recevoir(n, *adaptateur.calculer(octets)))
    etudes = adaptateur.etudes(hub, confier, lambda cle, octets: adaptateur.ranger(hub.var, octets))
    horloge = loop.create_task(adaptateur.boucle(hub))

    async def appel(methode, chemin, corps=None, fichier=None):
        h, b = [], b""
        if fichier:
            h = [("content-type", "multipart/form-data; boundary=essai")]
            b = b"--essai\r\nContent-Disposition: form-data; name=\"file\"; filename=\"" + Path(fichier).name.encode() + b"\"\r\nContent-Type: text/csv\r\n\r\n" + Path(fichier).read_bytes() + b"\r\n--essai--\r\n"
        elif corps is not None:
            h, b = [("content-type", "application/json")], json.dumps(corps).encode()
        s, _, r = await pont.requete(methode, chemin, h, b)
        return s, json.loads(r) if r[:1] in (b"{", b"[") else r.decode("utf-8")
    from suite_commune import derouler
    out = await derouler(appel, asyncio.sleep)

    canal = []                                         # canal WebSocket : premier état, réponse au ping, fermeture
    pont.ouvrir(1, "/stream?mode=demo", lambda n, ev, x: canal.append((ev, x)))
    pont.message(1, json.dumps({"type": "ping", "c0": 1}))
    for _ in range(200):
        await asyncio.sleep(.01)
        if any('"pong"' in x for _, x in canal) and any('"snapshot"' in x for _, x in canal):
            break
    pont.fermer(1)
    await asyncio.sleep(.05)
    e = adaptateur.etat(hub.var)
    fin = {"canal": [canal[0][0], any('"pong"' in x for _, x in canal), any('"snapshot"' in x for _, x in canal), 1 in pont.canaux], "fils": threading.active_count(), "garde": sorted(e), "inchange": adaptateur.etat(hub.var), "synchro": (await appel("POST", "/macro/sync", {}))[1],
           "serie": (await appel("GET", "/macro/series?ids=ESSAI"))[1]["data"]["ESSAI"], "parquet": (await appel("POST", "/imports/validate", fichier=ROOT / "samples" / "long" / "transactions-fictives.parquet"))[1]}
    horloge.cancel()
    json.dump({"suite": out, "fin": fin}, sys.stdout, ensure_ascii=False, default=str)

asyncio.run(main())
