/* Assertion 16 : parcours complet dans un vrai navigateur. Usage : node parcours.cjs http://127.0.0.1:PORT [dossier_captures] */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const [, , BASE, OUT] = process.argv;
(async () => {
  const b = await chromium.launch(), ctx = await b.newContext({ viewport: { width: 1920, height: 1080 }, acceptDownloads: true }), p = await ctx.newPage();
  p.setDefaultTimeout(30000);
  const errs = [], ext = [], ok = (n) => console.log(`ok  ${n}`);
  p.on("pageerror", (e) => errs.push(e.message)); p.on("console", (m) => m.type() === "error" && errs.push(m.text()));
  p.on("request", (r) => { const h = new URL(r.url()); if (/^(http|ws)/.test(h.protocol) && h.hostname !== "127.0.0.1") ext.push(r.url()); });
  const shot = (n) => OUT && p.screenshot({ path: `${OUT}/${n}.png` });
  const st = () => p.evaluate(() => fetch("/state").then((r) => r.json()));
  const nav = (n) => p.locator(`nav.rail button[title="${n}"]`).click();
  await p.goto(BASE);
  await p.getByRole("button", { name: /Explorer la démo/ }).click();
  await p.locator(".tile .hz").nth(5).waitFor();
  assert.equal(await p.locator(".tile .hz").count(), 6); assert.equal(await p.locator("header.top .badge", { hasText: "DONNÉES FICTIVES" }).count(), 1);
  assert.equal(await p.locator(".tiles").getByText("%", { exact: false }).filter({ hasText: /\d+ %\/100/ }).count(), 0);
  ok("un clic : trois actifs, deux horizons"); await shot("1-analyse");
  await p.locator(".tile .hz").first().click(); assert.equal(await p.locator(".drawer .card").count(), 6);
  await p.locator(".drawer .card button").nth(0).click(); await p.getByText("V = 0,5 x clip").waitFor(); ok("six fiches et calcul détaillé"); await shot("2-pourquoi");
  await p.getByRole("button", { name: "Fermer" }).click();
  // chaque nombre affiché est celui du moteur, sur les trois actifs et à plusieurs instants
  const fr = (s) => Number(s.replace(/[\s\u00a0\u202f]/g, "").replace(",", ".").replace("−", "-")), seek = (t) => p.evaluate((t) => fetch("/replay", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "seek", t }) }), t);
  const t0 = (await st()).now; let seen = 0;
  for (const m of [3, 8, 9, 14, 20]) {
    await seek(t0 + m * 60e6); await p.waitForTimeout(350);
    const S = (await st()).insts;
    for (const i of ["MES", "MNQ", "MGC"]) {
      const T = p.locator(".tile", { hasText: `${i}-DEMO` }), d = S[i].decimals, near = (a, b, e, k) => { assert.ok(Math.abs(fr(a) - b) <= e, `${i} ${k} : affiché ${a}, moteur ${b}`); seen++; };
      near(await T.locator(".px > b").innerText(), S[i].last, 1e-9, "dernier prix"); near((await T.locator(".ba > span").first().innerText()).split("×")[0], S[i].bid, 1e-9, "bid"); near((await T.locator(".ba > span").nth(1).innerText()).split("×")[0], S[i].ask, 1e-9, "ask");
      const V = await T.locator(".dl > div").evaluateAll((L) => L.map((x) => x.querySelector("dd").textContent)); for (const [k, q, e] of [[0, "vwap", 0.5 * 10 ** -d + 1e-9], [1, "slope", 0.00501], [2, "d3", 0.00501], [3, "rvol", 0.00501], [4, "rvol_cum", 0.00501], [5, "atr5", 0.5 * 10 ** -d + 1e-9]]) if (S[i][q] != null) near(V[k], S[i][q], e, q);
      await T.locator(".tk").click(); await p.waitForTimeout(250); const all = p.getByRole("button", { name: /Voir les \d+ contrôles/ }); if (await all.count()) await all.click();
      const c = await p.evaluate((i) => fetch(`/conditions?inst=${i}`).then((r) => r.json()), i), A = new Map([...c.setup, ...c.gates, ...c.risk].filter((x) => typeof x.value === "number").map((x) => [x.label, x.value]));
      for (const [k, v] of await p.locator(".whyp .cond").evaluateAll((L) => L.map((x) => [x.querySelector("div > span").textContent, x.querySelector(".cv > span").textContent]))) if (A.has(k)) near(v, A.get(k), 0.00051, k);
    }
  }
  assert.ok(seen > 200); ok(`${seen} valeurs affichées égales à celles du moteur`); await p.locator(".tile .tk").first().click();
  // scénario de rebond
  await p.getByLabel("Scénario", { exact: true }).selectOption("rebond"); await p.waitForFunction(() => fetch("/state").then((r) => r.json()).then((s) => s.source.key === "rebond"));
  await p.getByRole("button", { name: "Démarrer le bot" }).click(); await p.getByText("Bot actif").waitFor();
  const c0 = (await st()).now;
  for (let i = 0; i < 3; i++) await p.getByRole("button", { name: "+ 1 bougie" }).click();
  await p.waitForFunction((n) => fetch("/state").then((r) => r.json()).then((s) => s.now >= n + 170e6), c0); ok("pas à pas");
  assert.ok(await p.locator(".whyp .cond").count() >= 6); assert.match(await p.locator(".whyp").innerText(), /Pente S du VWAP/); ok("chaque condition est affichée");
  await p.getByRole("button", { name: "Prochain signal" }).click(); await p.locator(".jr.SIGNAL").first().waitFor();
  await p.locator(".sta", { hasText: "ORDRE EN ATTENTE" }).waitFor(); ok("signal confirmé, ordre stop en attente"); await shot("3-signal");
  await p.locator(".jr.SIGNAL").first().click(); await p.locator("dialog .cond").first().waitFor(); assert.ok(await p.locator("dialog .cond").count() > 15); await p.locator("dialog").getByRole("button", { name: "Fermer" }).click();
  await p.getByRole("button", { name: "100×" }).click(); await p.getByRole("button", { name: "Lecture" }).click();
  await p.locator(".sta", { hasText: "EN POSITION" }).waitFor(); ok("position protégée visible"); await shot("4-position");
  await p.locator(".jr.TRADE").first().waitFor({ timeout: 60000 }); await p.getByRole("button", { name: "Pause de la lecture" }).click();
  await nav("Ordres et journal"); await p.locator("tr.rowc").first().click(); await p.getByText("Conditions à l'entrée").waitFor();
  await p.locator("textarea").fill("Entrée conforme"); await p.getByRole("button", { name: "Enregistrer le commentaire" }).click(); await p.getByText("Commentaire enregistré").waitFor(); ok("trade puis journal"); await shot("5-journal");
  const net1 = (await st()).realized;
  // limite durcie, refus, puis retour
  await nav("Atelier de stratégie"); await p.getByRole("navigation", { name: "Familles de réglages" }).getByRole("button", { name: "Risque" }).click();
  await p.locator("#p-risk_trade_pct input").fill("0,01"); await p.getByRole("button", { name: "Enregistrer et activer" }).click(); await p.getByText("Réglages enregistrés").waitFor();
  await p.getByRole("button", { name: "Recommencer" }).click(); await p.getByRole("button", { name: "Démarrer le bot" }).click(); await nav("Marchés");
  await p.waitForTimeout(300);
  for (let i = 0; i < 6 && !(await p.locator(".jr.REFUS", { hasText: "Quantité admissible" }).count()); i++) { await p.getByRole("button", { name: "Prochain refus" }).click(); await p.waitForTimeout(500); }
  assert.ok(await p.locator(".jr.REFUS", { hasText: "Quantité admissible" }).count()); assert.equal((await st()).realized, 0); ok("limite changée, entrée refusée avec motif"); await shot("6-refus");
  await nav("Atelier de stratégie"); await p.getByRole("button", { name: "Profil initial" }).click(); await p.getByRole("button", { name: "Enregistrer et activer" }).click(); await p.waitForTimeout(400);
  await p.getByRole("button", { name: "Recommencer" }).click(); await p.getByRole("button", { name: "Démarrer le bot" }).click(); await p.waitForTimeout(200);
  const s = await st(); await p.evaluate((t) => fetch("/replay", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "seek", t }) }), s.now + 60 * 60e6);
  assert.equal((await st()).realized, net1); ok("paramètres rétablis, même résultat net");
  await nav("Ordres et journal"); await p.locator("tr.rowc").first().waitFor();
  const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: "CSV" }).click()]); const t = fs.readFileSync(await d.path(), "utf8"); assert.match(t, /trade;actif;sens/); assert.match(t, /MES/); ok("export CSV");
  // GEX
  await nav("Options · GEX"); await p.getByRole("button", { name: "Charger l'exemple fictif" }).click(); await p.locator(".kp").waitFor(); await shot("7-gex");
  const sw = p.locator("header.top").getByRole("switch"); await sw.click(); assert.equal(await sw.getAttribute("aria-checked"), "true"); await nav("Marchés"); await p.getByRole("button", { name: "Analyser maintenant" }).click(); await p.getByText("GEX informatif").first().waitFor(); await sw.click(); await p.getByText("GEX exclu").first().waitFor(); assert.equal(await p.getByText("GEX informatif").count(), 0); ok("GEX activé puis retiré en un clic");
  for (const [v, sel] of [["Footprint", ".flow canvas"], ["Macro et calendrier", ".stt"], ["Réaction des marchés", ".panel"], ["Conjoncture", ".ths"], ["Imports", ".drop"], ["Sources et latence", "table"], ["Laboratoire", ".labv"], ["Guide", ".steps"], ["Analyse", ".ac"], ["Analyse", ".badge.big"]]) { await nav(v); await p.locator(sel).first().waitFor(); } ok("tous les onglets s'ouvrent");
  // vues compactes et persistance
  await nav("Marchés"); await p.getByRole("button", { name: "MGC", exact: true }).first().click(); const before = await st(); await p.waitForTimeout(300); await p.reload(); await p.locator(".tile.sel", { hasText: "MGC" }).waitFor(); assert.equal((await st()).now, before.now); assert.equal(await p.locator("dialog").count(), 0); ok("persistance après actualisation");
  for (const [w, h] of [[1366, 768], [820, 1180], [390, 844]]) { await p.setViewportSize({ width: w, height: h }); await p.waitForTimeout(250); const o = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); assert.ok(o <= 1, `débordement ${w} : ${o}`); assert.ok(await p.getByRole("button", { name: "Analyser maintenant" }).isVisible()); assert.ok(await p.getByRole("button", { name: "Arrêt d'urgence" }).isVisible()); await shot(`8-vue-${w}`); } ok("vues 1366, tablette et mobile");
  assert.deepEqual(errs, []); assert.deepEqual(ext, []); ok("aucune erreur, aucune requête externe");
  await b.close();
})().catch((e) => { console.error("ÉCHEC", e.message); process.exit(1); });
