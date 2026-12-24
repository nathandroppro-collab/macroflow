/* Imports depuis l'interface, avec les fichiers fournis. Usage : node imports.cjs http://127.0.0.1:PORT dossier_samples [captures] */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const [, , BASE, S, OUT] = process.argv;
(async () => {
  const b = await chromium.launch(), p = await (await b.newContext({ viewport: { width: 1600, height: 1000 } })).newPage(); p.setDefaultTimeout(9000);
  const errs = [], ok = (n) => console.log(`ok  ${n}`); p.on("pageerror", (e) => errs.push(e.message)); p.on("console", (m) => m.type() === "error" && errs.push(m.text()));
  const nav = (n) => p.locator(`nav.rail button[title="${n}"]`).click(), shot = (n) => OUT && p.screenshot({ path: `${OUT}/${n}.png` });
  await p.goto(BASE); await p.getByRole("button", { name: /Importer mes données/ }).click();
  const send = async (f) => { await p.locator(".drop input").setInputFiles(`${S}/${f}`); await p.getByText("Colonnes", { exact: true }).waitFor(); await p.getByLabel("Ce sont des données fictives").check(); };
  await send("petit/transactions.csv"); assert.equal(await p.locator(".maps select").first().inputValue(), "event_time_utc"); await shot("i1-colonnes");
  await p.getByRole("button", { name: "Contrôler et importer" }).click(); await p.getByText("12 ligne(s) valides sur 12").waitFor(); ok("transactions importées");
  await send("petit/cotations.csv"); assert.notEqual(await p.getByLabel("Ajouter à").inputValue(), ""); await p.getByRole("button", { name: "Contrôler et importer" }).click(); await p.locator("table", { hasText: "Exécution simulée" }).getByText("à la transaction").waitFor(); ok("cotations ajoutées, niveau A");
  await p.getByText("Attacher un calendrier historique (CSV)").locator("input").setInputFiles(`${S}/macro/calendrier-historique-fictif.csv`); await p.getByText("2 annonce(s) attachée(s), 0 ligne(s) rejetée(s)").waitFor(); ok("calendrier historique attaché"); await shot("i2-jeu");
  await p.getByRole("button", { name: "Rejouer cette séance" }).click(); await p.locator(".badge", { hasText: "REPLAY DU 17/03/2026 · FICTIF" }).waitFor(); await p.getByText("Actif absent de ce jeu de données.").first().waitFor(); ok("séance rejouée, actifs absents signalés");
  await nav("Macro et calendrier"); await p.getByText("IPC mensuel (fictif)").first().waitFor(); ok("calendrier du jeu affiché");
  await nav("Conjoncture"); const pick = p.locator(".panel", { hasText: "Importer une série" }).locator("input[type=file]");
  await pick.setInputFiles(`${S}/macro/tableau-bea-fictif.csv`); await p.getByLabel(/Personal consumption expenditures \(FICTIF\)/).check(); await p.getByRole("button", { name: "Importer 1 ligne(s)" }).click(); await p.locator(".legend", { hasText: "FICTIF" }).waitFor(); ok("tableau au format BEA");
  await pick.setInputFiles(`${S}/macro/serie-fictive.csv`); await p.getByText(/PCE mensuel \(FICTIF\) : dernière valeur en 2025-12/).waitFor(); await p.getByRole("button", { name: "Afficher 5 ans" }).click(); await p.locator(".legend", { hasText: "PCE mensuel (FICTIF)" }).waitFor(); ok("série CSV, hors période signalée"); await shot("i3-conjoncture");
  await nav("Options · GEX"); await p.getByRole("button", { name: "MES", exact: true }).click(); await p.locator(".panel", { hasText: "Importer une chaîne" }).getByLabel("Données fictives").check(); await p.getByLabel(/J'ai vérifié échéance/).check(); await p.locator(".panel", { hasText: "Importer une chaîne" }).locator("input[type=file]").setInputFiles(`${S}/options/chaine-MES-fictive.csv`); await p.getByText("210 série(s) valides, 0 rejetée(s)").waitFor(); await p.getByText(/publiée après l'instant étudié : 210/).waitFor(); ok("relevé d'options postérieur ignoré en replay");
  await p.getByLabel("Mode de données").selectOption("demo"); await p.locator("header.top .badge", { hasText: "DONNÉES FICTIVES" }).waitFor(); await p.locator(".panel", { hasText: "Importer une chaîne" }).locator("input[type=file]").setInputFiles(`${S}/options/chaine-MES-fictive.csv`); await p.locator(".ghist").waitFor(); ok("chaîne d'options"); await shot("i4-gex");
  assert.deepEqual(errs, []); ok("aucune erreur"); await b.close();
})().catch((e) => { console.error("ÉCHEC", e.message); process.exit(1); });
