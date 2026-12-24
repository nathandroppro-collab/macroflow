// Fil de calcul : charge Python (WebAssembly), y écrit les fichiers lisibles de MACROFLOW, puis sert les requêtes de l'interface.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const dire = (texte, part, detail) => self.name === "labo" || postMessage({ t: "etape", texte, part, detail });
const file = [];                       // demandes reçues avant la fin de la préparation
onmessage = (e) => file.push(e.data);

async function lire(url, suivi) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} : HTTP ${r.status}`);
  const L = [], it = r.body.getReader();
  for (;;) {
    const { done, value } = await it.read();
    if (done) break;
    L.push(value); suivi(value.length);
  }
  return new Blob(L);
}

// Python attend sa bibliothèque standard dans un fichier zip. Il est fabriqué ici, en mémoire et sans compression, depuis les fichiers texte livrés.
const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
const crc = (b) => { let c = -1; for (let i = 0; i < b.length; i++) c = TABLE[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ -1) >>> 0; };
function zip(fichiers) {
  const enc = new TextEncoder(), corps = [], index = [];
  let pos = 0, taille = 0;
  const bloc = (n, f) => { const b = new Uint8Array(n); f(new DataView(b.buffer)); return b; };
  for (const [nom, texte] of Object.entries(fichiers)) {
    const n = enc.encode(nom), d = enc.encode(texte), s = crc(d);
    const tete = (v, o) => { v.setUint16(o, 20, true); v.setUint16(o + 2, 0x800, true); v.setUint16(o + 8, 0x5a21, true); v.setUint32(o + 10, s, true); v.setUint32(o + 14, d.length, true); v.setUint32(o + 18, d.length, true); v.setUint16(o + 22, n.length, true); };
    const a = bloc(30, (v) => { v.setUint32(0, 0x04034b50, true); tete(v, 4); });
    const b = bloc(46, (v) => { v.setUint32(0, 0x02014b50, true); v.setUint16(4, 20, true); tete(v, 6); v.setUint32(42, pos, true); });
    corps.push(a, n, d); index.push(b, n); pos += 30 + n.length + d.length; taille += 46 + n.length;
  }
  const nb = Object.keys(fichiers).length;
  return new Blob([...corps, ...index, bloc(22, (v) => { v.setUint32(0, 0x06054b50, true); v.setUint16(8, nb, true); v.setUint16(10, nb, true); v.setUint32(12, taille, true); v.setUint32(16, pos, true); })]);
}

function ecrire(FS, chemin, donnees) {
  const d = chemin.slice(0, chemin.lastIndexOf("/"));
  if (!ecrire.vus.has(d)) { FS.mkdirTree(d); ecrire.vus.add(d); }
  FS.writeFile(chemin, donnees);
}
ecrire.vus = new Set();

// Gardés dans ce navigateur, et nulle part ailleurs : les séances préparées, les réglages, le journal et les fichiers importés.
let ouverte;
const base = () => (ouverte ??= new Promise((ok, ko) => { const r = indexedDB.open("macroflow", 1); r.onupgradeneeded = () => r.result.createObjectStore("garde"); r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); }));
const action = async (mode, f) => { try { const q = f((await base()).transaction("garde", mode).objectStore("garde")); return await new Promise((ok) => { q.onsuccess = () => ok(q.result); q.onerror = () => ok(null); }); } catch { return null; /* navigation privée : rien n'est gardé */ } };
const garder = (k, v) => action("readwrite", (s) => s.put(v, k)), retrouver = (k) => action("readonly", (s) => s.get(k)), oublier = () => action("readwrite", (s) => s.clear());

/** Python prêt, avec le code de MACROFLOW. `extra` : fichiers lus en plus, rendus en Blob. */
async function charger(...extra) {
  const plan = await (await fetch("./python/plan.json")).json();
  let recu = 0;
  const suivi = (n) => { recu += n; dire("Téléchargement du moteur", Math.min(1, recu / plan.octets) * .35, `${(recu / 1e6).toFixed(0)} Mo sur ${(plan.octets / 1e6).toFixed(0)}`); };
  const L = (n) => lire(`./python/${n}`, suivi), nb = 3 + extra.length;
  const [std, paquets, app, ...reste] = await Promise.all([...["bibliotheque.json", "paquets.json", "macroflow.json"], ...extra, ...plan.modules.map((m) => m.fichier)].map(L));
  dire("Démarrage de Python", .37, "");
  const url = URL.createObjectURL(zip(JSON.parse(await std.text())));
  const py = await loadPyodide({ indexURL: new URL("./pyodide/", location.href).href, stdLibURL: url });
  URL.revokeObjectURL(url);
  const site = py.runPython("import site; site.getsitepackages()[0]");
  for (const x of [paquets, app]) {
    const d = JSON.parse(await x.text());
    for (const [nom, texte] of Object.entries(d.texte)) ecrire(py.FS, nom.startsWith("/") ? nom : `${site}/${nom}`, texte);
    for (const [nom, b64] of Object.entries(d.binaire ?? {})) ecrire(py.FS, `${site}/${nom}`, Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)));
  }
  for (let i = 0; i < plan.modules.length; i++) ecrire(py.FS, `${site}/${plan.modules[i].chemin}`, new Uint8Array(await reste[nb - 3 + i].arrayBuffer()));
  dire("Chargement de MACROFLOW", .45, "");
  await new Promise((r) => setTimeout(r));
  py.globals.set("_memoire", () => py._module.HEAPU8.length);
  await py.runPythonAsync(`
import os, sys
os.environ["MACROFLOW_VAR"] = "/var/macroflow"
sys.path.insert(0, "/macroflow/server")
from pyodide.ffi import to_js
import adaptateur
adaptateur.installer(_memoire)
from macroflow.adapters import files
adaptateur.jeux_locaux(files)
`);
  return [py, ...reste.slice(0, extra.length)];
}

/** Fil de calcul du Laboratoire : reçoit une étude, rend son résultat. */
async function labo() {
  const [py] = await charger();
  await py.runPythonAsync(`
from macroflow.api import jobs
def _calculer(x):
    ok, b = adaptateur.calculer(x.to_bytes())
    return to_js([ok, b])
def _ranger(x):
    adaptateur.ranger("/var/macroflow", x.to_bytes())
`);
  const calculer = py.globals.get("_calculer"), ranger = py.globals.get("_ranger");
  const traiter = (m) => {
    if (m.t === "jeu") return ranger(m.octets);
    const [ok, octets] = calculer(m.octets);
    postMessage({ t: "calcule", n: m.n, ok, octets }, [octets.buffer]);
  };
  onmessage = (e) => traiter(e.data);
  file.splice(0).forEach(traiter);
}

async function cockpit() {
  const t0 = performance.now(), [py, livre] = await charger("donnees.json");
  py.globals.set("_vers_page", (n, ev, texte) => postMessage({ t: "ws", n, ev, texte }));
  py.globals.set("_progres", (p) => dire("Préparation des 25 séances fictives", .5 + .4 * p, `${Math.round(100 * p)} %`));
  py.globals.set("_confier", (n, octets, jeu) => postMessage({ t: "calcul", n, octets, jeu }, [octets.buffer]));
  py.globals.set("_deposer", (cle, octets) => postMessage({ t: "jeu", cle, octets }, [octets.buffer]));
  await py.runPythonAsync(`
from macroflow.engine import factory as F
from macroflow.api.app import create_app
from macroflow.config import default_doc
`);
  const garde = await retrouver("etat");
  for (const [n, b] of Object.entries(garde ?? {})) ecrire(py.FS, `/var/macroflow/${n}`, b);
  const cle = py.runPython("F.warm_key(default_doc(), 25, 'demo', F.syn.DEMO_DAY)"), dossier = "/var/macroflow/cache";
  const vieux = await retrouver("seances"), connu = vieux?.cle === cle;
  if (connu) for (const [n, b] of Object.entries(vieux.fichiers)) ecrire(py.FS, `${dossier}/${n}`, b);
  const t1 = performance.now();
  await py.runPythonAsync("F.warm_states(default_doc(), progress=_progres)");
  const t2 = performance.now();
  dire("Ouverture de la séance", .92, "");
  await new Promise((r) => setTimeout(r));
  py.globals.set("_livre", await livre.text());
  await py.runPythonAsync(`
import asyncio, json
app = create_app()
hub = app.state.hub
adaptateur.preparer(hub, json.loads(_livre))
del _livre
etudes = adaptateur.etudes(hub, lambda n, b, j: _confier(n, to_js(b), j), lambda c, b: _deposer(c, to_js(b)))
def _calcule(n, ok, x):
    etudes.recevoir(n, ok, x.to_bytes())
pont = adaptateur.Pont(app)
hub.rt("demo")
_boucle = asyncio.ensure_future(adaptateur.boucle(hub))
async def _requete(methode, chemin, entetes, corps):
    s, h, b = await pont.requete(methode, chemin, entetes.to_py(), corps.to_bytes() if corps else b"")
    return to_js([s, h, b])
def _etat():
    e = adaptateur.etat("/var/macroflow")
    from js import Object
    return e and to_js(e, dict_converter=Object.fromEntries)
`);
  if (!connu) garder("seances", { cle, fichiers: Object.fromEntries(py.FS.readdir(dossier).filter((n) => n.endsWith(".pkl")).map((n) => [n, py.FS.readFile(`${dossier}/${n}`)])) });
  const requete = py.globals.get("_requete"), pont = py.globals.get("pont"), page = py.globals.get("_vers_page"), calcule = py.globals.get("_calcule");
  const traiter = async (m) => {
    if (m.t === "req") {
      try {
        const [s, h, b] = await requete(m.methode, m.chemin, m.entetes, m.corps ?? null);
        postMessage({ t: "rep", n: m.n, statut: s, entetes: h, corps: b.buffer }, [b.buffer]);
      } catch (e) { postMessage({ t: "rep", n: m.n, statut: 500, entetes: [["content-type", "application/json"]], corps: new TextEncoder().encode(JSON.stringify({ error: String(e).split("\n").filter(Boolean).pop() })).buffer }); }
    } else if (m.t === "ouvrir") pont.ouvrir(m.n, m.chemin, page);
    else if (m.t === "envoyer") pont.message(m.n, m.texte);
    else if (m.t === "fermer") pont.fermer(m.n);
    else if (m.t === "calcule") calcule(m.n, m.ok, m.octets);
    else if (m.t === "oublier") { arrete = true; await oublier(); postMessage({ t: "oublie" }); }
  };
  let arrete = false;
  const etat = py.globals.get("_etat"), sauver = async () => { const e = arrete ? null : etat(); if (e) await garder("etat", e); setTimeout(sauver, 4000); };
  setTimeout(sauver, 1500);
  onmessage = (e) => traiter(e.data);
  postMessage({ t: "pret", mesures: { total_ms: Math.round(performance.now() - t0), seances_ms: Math.round(t2 - t1), cache: connu, reprise: !!garde, memoire_mo: Math.round(py._module.HEAPU8.length / 1e6) } });
  file.splice(0).forEach(traiter);
}
(self.name === "labo" ? labo() : cockpit()).catch((e) => postMessage({ t: "echec", texte: String(e && e.message || e) }));
