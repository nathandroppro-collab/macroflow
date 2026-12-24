// Version navigateur dans un vrai navigateur, comparée au serveur installé.
//   node tests/e2e/navigateur.cjs DOSSIER_DE_LA_PAGE http://127.0.0.1:8231
// Le serveur installé doit tourner sur un dossier de données vierge.
const http = require("http"), fs = require("fs"), path = require("path"), assert = require("node:assert/strict"), { chromium } = require("playwright");
const [, , PAGE, SERVEUR] = process.argv, t0 = Date.now(), ok = (x) => console.log(`ok  ${((Date.now() - t0) / 1000).toFixed(1).padStart(5)} s  ${x}`);
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".wasm": "application/wasm", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain" };
// Mêmes restrictions que l'hébergement de la page : aucun appel vers un autre site.
const CSP = "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; style-src 'self' 'unsafe-inline'; connect-src 'self' blob:; worker-src 'self' blob:; img-src 'self' data: blob:; font-src 'self' data:";
const LIBRES = new Set(["run", "id", "created", "at", "analysis_id", "seconds", "cache", "first_ms", "total_ms", "elapsed_ms", "ms", "received", "started"]);
const neutre = (x) => Array.isArray(x) ? x.map(neutre) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).filter(([k]) => !LIBRES.has(k)).map(([k, v]) => [k, neutre(v)])) : typeof x === "string" ? x.replace(/\b(demo-demo|essai|ninja|IMP)-[0-9a-f]{6}\b/g, "$1") : x;

/** Premier écart entre deux réponses. Les nombres peuvent différer d'un milliardième : exp et log n'arrondissent pas pareil sur tous les processeurs. */
function ecart(a, b, ou = "") {
  if (typeof a === "number" && typeof b === "number") return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b)) ? null : `${ou} : ${a} au lieu de ${b}`;
  if (a && b && typeof a === "object" && typeof b === "object") { for (const k of new Set([...Object.keys(a), ...Object.keys(b)])) { const e = ecart(a[k], b[k], `${ou}.${k}`); if (e) return e; } return null; }
  return a === b ? null : `${ou} : ${JSON.stringify(a)?.slice(0, 90)} au lieu de ${JSON.stringify(b)?.slice(0, 90)}`;
}

/** Mêmes demandes des deux côtés. Écrite pour tourner telle quelle dans la page et dans Node. */
async function suite({ base, fichiers }) {
  const J = async (u, b) => (await fetch(base + u, b === undefined ? {} : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(b) })).json(), dormir = (n) => new Promise((r) => setTimeout(r, n)), out = {};
  const suivre = async (u) => { for (;;) { const r = await J(u); if (r.status !== "en cours") return r; await dormir(100); } };
  const s = await J("/state?mode=demo"); out.etat = s;
  await J("/bot/start", { mode: "demo" }); await J("/replay", { mode: "demo", action: "step", step: "bar" });
  out.analyse = (await suivre("/analyses/" + (await J("/analyses", { mode: "demo" })).id)).rows;
  await J("/replay", { mode: "demo", action: "seek", t: s.now + 45 * 60e6 });
  for (const u of ["/state", "/chart?inst=MES", "/chart?inst=MNQ&tf=5", "/footprint?inst=MGC", "/conditions?inst=MES", "/journal", "/trades", "/executions", "/equity"]) out[u] = await J(u + (u.includes("?") ? "&" : "?") + "mode=demo");
  await J("/gex/demo", { mode: "demo", inst: "MES" }); out.gex = await J("/gex?mode=demo&inst=MES");
  let ds;
  for (const [kind, nom] of [["trades", "transactions.csv"], ["quotes", "cotations.csv"]]) {
    const f = new FormData(); f.append("file", new File([fichiers[nom]], nom, { type: "text/csv" }));
    const v = await (await fetch(base + "/imports/validate", { method: "POST", body: f })).json(), r = await J("/imports", { token: v.token, name: "Essai", kind, mapping: v.mapping, timezone: "UTC", rights: true, fictive: true, source: "exemple", dataset: ds ?? null });
    ds = r.dataset.id; out["import " + kind] = [r.report.rows, r.report.valid, r.report.errors, r.dataset.level];
  }
  out.seances = await J(`/datasets/${ds}/plan`);
  const g = new FormData(); g.append("file", new File([fichiers["MES 06-26.Last.txt"]], "MES 06-26.Last.txt")); const v = await (await fetch(base + "/imports/validate", { method: "POST", body: g })).json(), corps = { token: v.token, name: "Ninja", kind: v.kind, mapping: v.mapping, rights: true, source: "exemple", signed_by_source: false, contracts: { "MES 06-26": { month: "2026-06", last_trade: v.contracts["MES 06-26"].last_trade } }, calendar: { name: "règles", rules: true } };
  const non = await J("/imports", { ...corps, timezone: "UTC" }), oui = await J("/imports", { ...corps, timezone: non.timezone.suggestion }); out.ninja = [v.format, v.contracts, non, oui.report, oui.dataset.level, oui.dataset.capabilities, await J(`/datasets/${oui.dataset.id}/plan`)];
  const e = await suivre("/backtests/" + (await J("/backtests", { plan: "exits", sessions: 5 })).id); out.etude = [e.status, e.error, e.done, e.results.map((r) => [r.label, r.metrics, r.trades])];
  return out;
}

(async () => {
  const srv = http.createServer((q, r) => { const u = new URL(q.url, "http://x").pathname, f = path.join(PAGE, u.startsWith("/page/") ? u.slice(6) || "index.html" : "absent"); fs.readFile(f, (e, b) => { r.writeHead(e ? 404 : 200, { "content-type": TYPES[path.extname(f)] ?? "application/octet-stream", "content-security-policy": CSP }); r.end(e ? "" : b); }); });
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const b = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {}), p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage(), err = [], dehors = [];
  p.on("pageerror", (e) => err.push(String(e))); p.on("console", (m) => m.type() === "error" && err.push(m.text())); p.on("request", (q) => { const h = new URL(q.url()).hostname; if (h && h !== "127.0.0.1") dehors.push(q.url()); });
  await p.goto(`http://127.0.0.1:${srv.address().port}/page/index.html`);
  await p.waitForFunction(() => window.mesures || document.querySelector("#accueil.rate"), null, { timeout: 170000 });
  const m = await p.evaluate(() => window.mesures ?? { echec: document.getElementById("etape").textContent }); assert.ok(m.total_ms, m.echec); ok(`moteur Python prêt dans la page en ${(m.total_ms / 1000).toFixed(1)} s, ${m.memoire_mo} Mo`);
  await p.getByRole("button", { name: "Explorer la démo" }).click(); await p.locator(".tile .sc, .tile").first().waitFor(); await p.waitForFunction(() => /\d+\/100/.test(document.querySelector(".tile").innerText)); ok("analyse affichée par l'interface");
  const exporter = async (nom) => { const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: nom, exact: true }).first().click()]); return d.suggestedFilename(); };
  await p.getByRole("button", { name: "Ordres et journal" }).click(); assert.match(await exporter("CSV"), /^macroflow.*\.csv$/); ok("export enregistré par le navigateur");
  for (let i = 0; ; i++) { if (await fetch(SERVEUR + "/health").then((r) => r.ok, () => false)) break; assert.ok(i < 120, "serveur installé injoignable"); await new Promise((r) => setTimeout(r, 500)); }
  const fichiers = Object.fromEntries(["petit/transactions.csv", "petit/cotations.csv", "plateformes/MES 06-26.Last.txt"].map((f) => [path.basename(f), fs.readFileSync(path.join(__dirname, "../../samples", f), "utf8")]));
  await p.evaluate(async () => { await fetch("/replay", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ mode: "demo", action: "reset" }) }); });
  await fetch(SERVEUR + "/replay", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ mode: "demo", action: "reset" }) });
  const [ici, la] = (await Promise.all([p.evaluate(suite, { base: "", fichiers }), suite({ base: SERVEUR, fichiers })])).map(neutre);
  assert.deepEqual(Object.keys(ici), Object.keys(la)); for (const k of Object.keys(la)) assert.equal(ecart(ici[k], la[k], k), null); ok(`${Object.keys(la).length} réponses identiques à celles du serveur installé`);
  await p.waitForTimeout(5000); await p.reload(); await p.waitForFunction(() => window.mesures, null, { timeout: 120000 }); const n = await p.evaluate(async () => [window.mesures, (await (await fetch("/datasets")).json()).length, (await (await fetch("/executions?mode=demo")).json()).length]);
  assert.ok(n[0].reprise && n[0].cache && n[1] === 2 && n[2] === la["/executions"].length); ok(`actualisation : état, bot et import retrouvés en ${(n[0].total_ms / 1000).toFixed(1)} s`);
  assert.deepEqual(err, []); assert.deepEqual(dehors, []); ok("aucune erreur, aucun appel vers un autre site");
  await b.close(); srv.close();
})().catch((e) => { console.error(String(e.stack || e).slice(0, 3000)); process.exit(1); });
