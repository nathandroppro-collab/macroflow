// Relie l'interface de MACROFLOW, inchangée, au moteur Python qui tourne dans un fil de calcul de ce navigateur. Aucune donnée ne sort de la page.
const fil = new Worker("./moteur.js", { type: "module" });
const attente = new Map(), canaux = new Map();
let n = 0;
const natif = { fetch: window.fetch.bind(window), WebSocket: window.WebSocket };

fil.onmessage = ({ data: m }) => {
  if (m.t === "rep") { attente.get(m.n)?.(new Response([204, 304].includes(m.statut) ? null : m.corps, { status: m.statut, headers: m.entetes })); attente.delete(m.n); }
  else if (m.t === "ws") canaux.get(m.n)?._recu(m.ev, m.texte);
  else if (m.t === "calcul") { travaux.push(m); repartir(); }
  else if (m.t === "jeu") jeux.set(m.cle, m.octets);
  else window.dispatchEvent(new CustomEvent("moteur", { detail: m }));
};
fil.onerror = (e) => window.dispatchEvent(new CustomEvent("moteur", { detail: { t: "echec", texte: e.message || "le fil de calcul n'a pas démarré" } }));

// Études du Laboratoire : un à trois fils de calcul, ouverts au premier besoin et refermés après deux minutes sans travail.
const labos = [], travaux = [], jeux = new Map(), MAX = (navigator.deviceMemory ?? 8) < 4 ? 1 : Math.max(1, Math.min(3, (navigator.hardwareConcurrency || 2) - 1));
function ouvrirLabo() {
  const l = { fil: new Worker("./moteur.js", { type: "module", name: "labo" }), vus: new Set(), travail: null };
  const fini = (m, copie) => { const n = l.travail; l.travail = null; if (n != null) fil.postMessage({ ...m, t: "calcule", n }, copie); };
  const rompu = (texte) => { fini({ ok: false, octets: new TextEncoder().encode(texte) }); labos.splice(labos.indexOf(l), 1); l.fil.terminate(); repartir(); };
  l.fil.onmessage = ({ data: m }) => {
    if (m.t === "echec") return rompu(m.texte);
    fini(m, [m.octets.buffer]);
    clearTimeout(l.repos); l.repos = setTimeout(() => { if (l.travail == null) { labos.splice(labos.indexOf(l), 1); l.fil.terminate(); } }, 120000);
    repartir();
  };
  l.fil.onerror = (e) => rompu(e.message || "le fil de calcul s'est arrêté");
  labos.push(l);
  return l;
}
function repartir() {
  while (travaux.length) {
    const l = labos.find((x) => x.travail == null) ?? (labos.length < MAX ? ouvrirLabo() : null);
    if (!l) return;
    const { n, octets, jeu } = travaux.shift();
    l.travail = n;
    if (jeu && !l.vus.has(jeu)) { l.vus.add(jeu); l.fil.postMessage({ t: "jeu", octets: jeux.get(jeu) }); }
    l.fil.postMessage({ t: "calcul", n, octets }, [octets.buffer]);
  }
}

const serveur = (u) => typeof u === "string" && u.startsWith("/") && !u.startsWith("//");
window.fetch = async (u, o = {}) => {
  if (!serveur(u)) return natif.fetch(u, o);
  const k = ++n, entetes = new Headers(o.headers);
  let corps = null;
  if (o.body != null) { const r = new Response(o.body); if (!entetes.has("content-type") && r.headers.get("content-type")) entetes.set("content-type", r.headers.get("content-type")); corps = new Uint8Array(await r.arrayBuffer()); }
  return new Promise((ok) => { attente.set(k, ok); fil.postMessage({ t: "req", n: k, methode: (o.method || "GET").toUpperCase(), chemin: u, entetes: [...entetes], corps }); });
};

class Canal extends EventTarget {
  constructor(url) {
    super(); this.url = url; this.readyState = 0; this.n = ++n; canaux.set(this.n, this);
    const u = new URL(url); fil.postMessage({ t: "ouvrir", n: this.n, chemin: u.pathname + u.search });
  }
  _recu(ev, texte) {
    if (this.readyState === 3) return;
    this.readyState = ev === "close" ? 3 : 1;
    if (ev === "close") canaux.delete(this.n);
    const e = ev === "message" ? new MessageEvent("message", { data: texte }) : new Event(ev);
    this["on" + ev]?.(e); this.dispatchEvent(e);
  }
  send(texte) { if (this.readyState === 1) fil.postMessage({ t: "envoyer", n: this.n, texte }); }
  close() { if (this.readyState < 2) { fil.postMessage({ t: "fermer", n: this.n }); this._recu("close", ""); } }
}
window.WebSocket = new Proxy(natif.WebSocket, { construct: (C, [url, p]) => (new URL(url, location.href).pathname.startsWith("/stream") ? new Canal(url) : new C(url, p)) });

// Un fichier exporté passe par la fenêtre d'enregistrement de la page quand elle existe, sinon par celle du navigateur.
const telecharger = async (chemin) => {
  const r = await window.fetch(chemin);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "Export refusé");
  const nom = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? "macroflow.txt", data = await r.blob();
  const d = await Promise.race([window.claude?.use?.("downloads") ?? null, new Promise((ok) => setTimeout(ok, 4000, null))]);
  if (d) return d.save({ filename: nom, data });
  const a = document.createElement("a"); a.href = URL.createObjectURL(data); a.download = nom; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
};
document.addEventListener("click", (e) => {
  const a = e.target.closest?.("a[download]"), u = a?.getAttribute("href");
  if (u && serveur(u)) { e.preventDefault(); telecharger(u).catch((x) => window.dispatchEvent(new CustomEvent("moteur", { detail: { t: "avis", texte: x.message || "Enregistrement refusé" } }))); }
}, true);

window.MACROFLOW_NAVIGATEUR = { oublier: () => new Promise((ok) => { window.addEventListener("moteur", (e) => e.detail.t === "oublie" && ok()); fil.postMessage({ t: "oublier" }); }) };
