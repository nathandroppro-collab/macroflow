/* Écrans complétés à la relecture : laboratoire, horizons, liste macro, exécutions, bande des transactions, contrats, conjoncture.
   Usage : node ecrans.cjs http://127.0.0.1:PORT fichier_fed.zip [captures] */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const [, , BASE, FED, OUT] = process.argv;
(async () => {
  const b = await chromium.launch(), p = await (await b.newContext({ viewport: { width: 1600, height: 1000 }, acceptDownloads: true })).newPage(); p.setDefaultTimeout(30000);
  const errs = [], ok = (n) => console.log(`ok  ${n}`); p.on("pageerror", (e) => errs.push(e.message)); p.on("console", (m) => m.type() === "error" && errs.push(m.text()));
  const nav = (n) => p.locator(`nav.rail button[title="${n}"]`).click(), shot = (n) => OUT && p.screenshot({ path: `${OUT}/${n}.png` }), panel = (t) => p.locator(".panel", { hasText: t });
  const get = (u) => p.evaluate((u) => fetch(u).then((r) => r.json()), u), post = (u, d) => p.evaluate(([u, d]) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }).then((r) => r.json()), [u, d]);
  const NY = (h, m) => Date.UTC(2026, 2, 17, h + 4, m) * 1000, seek = (h, m) => post("/replay", { action: "seek", t: NY(h, m) });
  await p.goto(BASE); await p.getByRole("button", { name: /Explorer la démo/ }).click(); await p.locator(".tile .hz").nth(5).waitFor();
  // compteur pendant l'analyse, annulation possible
  await p.route("**/analyses", async (r) => { if (r.request().method() === "POST") await new Promise((f) => setTimeout(f, 1400)); await r.continue(); });
  await p.getByRole("button", { name: "Analyser maintenant" }).click(); const run = p.locator("header.top button", { hasText: "Annuler" }); await run.waitFor();
  const n1 = await run.innerText(); await p.waitForTimeout(500); const n2 = await run.innerText(); const sec = (s) => Number(s.match(/(\d+,\d) s/)[1].replace(",", ".")); assert.ok(sec(n2) > sec(n1), `${n1} puis ${n2}`);
  await p.getByRole("button", { name: "Analyser maintenant" }).waitFor(); await p.unroute("**/analyses"); ok("compteur pendant l'analyse");
  await p.locator(".tile .hz").first().click(); await p.locator(".drawer").getByText(/^\d+ ticks?, maximum \d+$/).waitFor(); ok("spread et maximum dans la fiche"); await p.getByRole("button", { name: "Fermer" }).click();
  // horizons et liste d'annonces depuis l'atelier
  const fam = (n) => p.getByRole("navigation", { name: "Familles de réglages" }).getByRole("button", { name: n }).click(), save = async () => { await p.getByRole("button", { name: "Enregistrer et activer" }).click(); await p.getByText("Réglages enregistrés").first().waitFor(); };
  await nav("Atelier de stratégie"); await fam(/^Analyse/); await p.locator("#p-horizon_scalp input").first().fill("3"); await fam("Filtre macro"); await p.locator("#p-macro_add input").nth(3).fill("stocks"); await save();
  await p.getByRole("button", { name: "Recommencer" }).click(); await p.locator("header.top option", { hasText: "Scalping · 3 min" }).waitFor({ state: "attached" });
  await nav("Marchés"); await p.getByRole("button", { name: "Analyser maintenant" }).click(); await p.locator(".tile .hz", { hasText: "3 min" }).nth(2).waitFor(); ok("horizon court réglé à 3 minutes"); await shot("e1-horizon");
  await post("/bot/start", {}); await seek(11, 12); await nav("Macro et calendrier"); const row = p.getByRole("row", { name: /Stocks des grossistes/ }); await row.getByText("suspendu MGC").waitFor();
  for (const h of ["Unité", "Source", "État, délai"]) await p.getByRole("columnheader", { name: h, exact: true }).waitFor(); await row.getByText("Calendrier fictif MACROFLOW").waitFor(); assert.match(await panel("État par actif").innerText(), /MGC\s+Suspendu : Stocks/); ok("annonce ajoutée au filtre du seul MGC"); await shot("e2-calendrier");
  // exécutions, distinctes des ordres et des transactions de marché
  await nav("Ordres et journal"); await p.getByRole("button", { name: "Exécutions du bot" }).click(); const X = await get("/executions"); assert.ok(X.length > 2); await p.locator("tr code").nth(X.length - 1).waitFor();
  const ids = await p.locator("tr code").allInnerTexts(); assert.deepEqual([...ids].sort(), X.map((x) => x.exec_id).sort()); assert.equal(new Set(ids).size, ids.length); await p.locator("tr.rowc", { hasText: ids.at(-1) }).click(); await p.getByText("Conditions à l'entrée").waitFor();
  const [d] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: "CSV" }).click()]); assert.match(fs.readFileSync(await d.path(), "utf8"), /execution;ordre;trade/); ok(`${ids.length} exécutions identifiées`); await shot("e3-executions");
  await nav("Footprint"); await p.locator(".tape [role=row]").nth(20).waitFor(); await p.locator(".tape").locator("xpath=preceding::input[@type='range'][1]").fill("30"); await p.waitForFunction(() => { const L = [...document.querySelectorAll(".tape span")]; return L.length > 5 && L.every((x) => Number(x.textContent) >= 30); }); ok("bande des transactions filtrée par taille");
  // fiche des contrats et état des flux
  await nav("Sources et latence"); const C = panel("Contrats suivis"); await C.getByText("COMEX, USD").waitFor(); for (const t of ["1,25 $, 5,00 $", "0,50 $, 2,00 $", "1,00 $, 10,00 $", "référentiel complet"]) await C.getByText(t).first().waitFor(); await panel("Flux de marché").getByRole("columnheader", { name: "Rattrapage" }).waitFor(); ok("référentiel des trois contrats"); await shot("e4-contrats");
  // conjoncture : fichier de la Réserve fédérale, variation, résumé du matin
  await nav("Conjoncture"); await panel("Importer une série").locator("input[type=file]").setInputFiles(FED); await p.getByRole("button", { name: "Importer 2 ligne(s)" }).click(); await p.locator(".ths label", { hasText: "Production industrielle" }).waitFor(); assert.equal(await p.locator(".ths p", { hasText: /^Production industrielle/ }).count(), 0);
  await p.getByLabel("Transformation").selectOption("annuel"); await p.locator(".legend", { hasText: "Production industrielle, indice total CVS (variation annuelle, %)" }).waitFor(); ok("série de la Réserve fédérale importée et transformée");
  await p.getByRole("button", { name: "Établir le résumé" }).click(); const M = panel("Résumé du matin"); await M.getByText("Production industrielle CVS : +1,0 % sur un mois en novembre 2026").waitFor(); await M.getByText(/Non reçu à ce jour : calendrier public, séries du BLS, taux du Trésor/).waitFor(); ok("résumé du matin sans invention"); await shot("e5-conjoncture");
  // laboratoire : actif, version, période, drawdown, exports
  const c = await post("/configs", { doc: { ...(await get("/configs")).active.doc, name: "Achats seuls", global: { ...(await get("/configs")).active.doc.global, allow_short: false } }, activate: false }), per = await get("/lab/period?sessions=8");
  await nav("Laboratoire"); await p.getByLabel("Étude", { exact: false }).first().selectOption("single"); await p.getByLabel("Version des réglages").selectOption(String(c.id)); await p.locator('.labv input[type="range"]').fill("8"); for (const i of ["MES", "MGC"]) await p.getByRole("group", { name: "Actifs à étudier" }).getByRole("button", { name: i }).click();
  assert.ok(await p.getByRole("group", { name: "Actifs à étudier" }).getByRole("button", { name: "MNQ" }).isDisabled()); await p.getByLabel("Du", { exact: true }).fill(per.days[1]); await p.getByText("7 séance(s) retenue(s)").waitFor(); await p.getByRole("button", { name: "Lancer l'étude" }).click();
  await p.getByText("7 séance(s), du").waitFor({ timeout: 90000 }); await p.getByText("Drawdown", { exact: false }).first().waitFor(); const J = await get(`/backtests/${(await get("/backtests"))[0].id}`), T = J.results[0].trades; assert.ok(T.every((t) => t.inst === "MNQ" && t.side === 1)); assert.deepEqual(J.results[0].days, per.days.slice(1));
  await p.getByText("Gain moyen / perte moyenne").waitFor(); const [z] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: "Étude JSON" }).click()]); assert.equal(JSON.parse(fs.readFileSync(await z.path(), "utf8")).etude.id, J.id); ok(`étude ciblée : MNQ, achats, 7 séances, ${T.length} trade(s)`); await shot("e6-laboratoire");
  // retour aux six indicateurs depuis la famille GEX
  const sw = p.locator("header.top").getByRole("switch"); await sw.click(); await nav("Atelier de stratégie"); await fam(/GEX/); await p.getByRole("button", { name: "Revenir aux six indicateurs" }).click(); assert.equal(await sw.getAttribute("aria-checked"), "false"); ok("retour aux six indicateurs depuis l'atelier");
  for (const [v] of [["Laboratoire"], ["Macro et calendrier"], ["Ordres et journal"], ["Sources et latence"], ["Conjoncture"], ["Footprint"]]) { await nav(v); for (const [w, h] of [[1366, 768], [390, 844], [1600, 1000]]) { await p.setViewportSize({ width: w, height: h }); await p.waitForTimeout(150); const o = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); assert.ok(o <= 1, `${v} à ${w} px : débordement de ${o} px`); } } ok("nouveaux écrans en petit format");
  assert.deepEqual(errs, []); ok("aucune erreur"); await b.close();
})().catch((e) => { console.error("ÉCHEC", e.message); process.exit(1); });
