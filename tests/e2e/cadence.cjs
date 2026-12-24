/* Processeur consommé en mode fluide et en mode économe : même machine, même extrait, ordre alterné.
   Usage : node cadence.cjs http://127.0.0.1:PORT [secondes] [tours]. Écrit une ligne JSON par mesure. */
const { chromium } = require("playwright");
const [, , BASE, SEC = "6", TOURS = "2"] = process.argv;
(async () => {
  const b = await chromium.launch(), cdp = await b.newBrowserCDPSession(), p = await (await b.newContext({ viewport: { width: 1920, height: 1080 } })).newPage();
  let frames = 0, bytes = 0; p.on("websocket", (w) => w.on("framereceived", (f) => { frames++; bytes += f.payload.length; }));
  const post = (u, d) => p.evaluate(([u, d]) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }).then((r) => r.json()), [u, d]);
  const cpu = async () => ({ nav: (await cdp.send("SystemInfo.getProcessInfo")).processInfo.reduce((a, x) => a + x.cpuTime, 0), srv: await p.evaluate(() => fetch("/health").then((r) => r.json()).then((h) => h.cpu_s)), t: performance.now(), frames, bytes });
  await p.goto(BASE); await post("/profile", { seen: true });
  for (let i = 0; i < +TOURS; i++) for (const ms of i % 2 ? [250, 50] : [50, 250]) {
    await post("/profile", { rate: ms }); await post("/replay", { action: "load", source: { type: "scenario", key: "demo" } });
    await p.goto(`${BASE}/#/marches`); await p.reload(); await p.locator(".tile").nth(2).waitFor(); await p.waitForTimeout(700);
    await post("/replay", { action: "play", speed: 20 }); await p.waitForTimeout(400);
    const a = await cpu(); await p.waitForTimeout(+SEC * 1000); const z = await cpu(); await post("/replay", { action: "pause" });
    const s = (z.t - a.t) / 1000; console.log(JSON.stringify({ ms, seconds: s, nav: (z.nav - a.nav) / s, srv: (z.srv - a.srv) / s, frames: (z.frames - a.frames) / s, kb: (z.bytes - a.bytes) / 1024 / s }));
  }
  await post("/profile", { rate: 50 }); await b.close();
})().catch((e) => { console.error(e.message); process.exit(1); });
