import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { analyse, api, ask, bot, cancelAnalysis, connect, get, go, INSTS, Mode, NAV, replay, set, toggleGex, toast, applyAdvice, use, useApi, Any, act, saveUi } from "./store";
import { cls, dur, ny, num, paris, day, sgn, when } from "./fmt";
import { Btn, Dl, Modal, Seg, Switch } from "./ui";
import { Markets } from "./views/markets";
import { AnalysisView, Detail } from "./views/analysis";
const Lab = lazy(() => import("./views/lab")), Strategy = lazy(() => import("./views/strategy")), Macro = lazy(() => import("./views/macro")), Gex = lazy(() => import("./views/gex")), Data = lazy(() => import("./views/data")), Journal = lazy(() => import("./views/journal")), Flow = lazy(() => import("./views/flow")), Help = lazy(() => import("./views/help"));

export const VIEWS: [string, string, string, string][] = [
  ["Trading", "marches", "MKT", "Marchés"], ["Trading", "analyse", "ANA", "Analyse"], ["Trading", "flux", "FLX", "Footprint"], ["Trading", "gex", "GEX", "Options · GEX"],
  ["Bot", "journal", "ORD", "Ordres et journal"], ["Bot", "atelier", "STR", "Atelier de stratégie"], ["Bot", "labo", "LAB", "Laboratoire"],
  ["Macro", "calendrier", "CAL", "Macro et calendrier"], ["Macro", "reactions", "RCT", "Réaction des marchés"], ["Macro", "conjoncture", "ECO", "Conjoncture"],
  ["Système", "donnees", "IMP", "Imports"], ["Système", "sources", "SRC", "Sources et latence"], ["Système", "aide", "AID", "Guide"]];

function Clock() {
  const s = use((x) => x.s)!, live = s.insts[get().inst] ?? Object.values(s.insts)[0]!;
  const age = live.quote_time ? Math.max(0, (s.now - live.quote_time) / 1e6) : null, lat = use((x) => x.lat), link = use((x) => x.link);
  const shown = link !== "ok" ? "coupé" : lat ? `${num(lat.p50, 0)} ms` : s.playing ? "délai inconnu" : "au repos";
  return <><div className="clk2" title="Heures du scénario, date de séance, âge de la dernière cotation, délai serveur vers affichage"><b>NY {ny(s.now, true)} · Paris {paris(s.now, true)}</b><span>{day(s.now)} · cotation <i className={age != null && age > 2 ? "am" : ""}>{age == null ? "N/D" : `${num(age, 1)} s`}</i> · <i className={link === "ok" ? "" : "am"}>{shown}</i></span></div><div className="clk"><div><span>New York</span><b>{ny(s.now, true)}</b></div><div><span>Paris</span><b>{paris(s.now, true)}</b></div><div className="opt"><span>Séance</span><b>{day(s.now)}</b></div>
    <div className="opt" title="Âge de la dernière cotation, sur l'horloge du scénario"><span>Cotation</span><b className={age != null && age > 2 ? "am" : ""}>{age == null ? "N/D" : `${num(age, 1)} s`}</b></div>
    <div className="opt2" title="Serveur vers affichage, estimé sur ce poste"><span>Affichage</span><b className={link === "ok" ? "" : "am"}>{shown}</b></div></div></>;
}

/** Compteur de l'analyse en cours, depuis le clic. */
function Tick() {
  const [t0] = useState(() => performance.now()), [n, up] = useState(0);
  useEffect(() => { const i = setInterval(() => up((x) => x + 1), 100); return () => clearInterval(i); }, []);
  return <span data-n={n}>{num((performance.now() - t0) / 1000, 1)} s</span>;
}

function Top() {
  const s = use((x) => x.s), an = use((x) => x.analysing), gex = use((x) => x.gex), ai = use((x) => x.ainst), ah = use((x) => x.ahor), mode = use((x) => x.mode), a = use((x) => x.analysis);
  const b = s?.bot, hz = s?.horizons ?? { 5: 5, 30: 30 };
  return <header className="top">
    <button className="logo" onClick={() => go("marches")} aria-label="MACROFLOW, retour aux marchés"><svg viewBox="0 0 32 32" aria-hidden><path d="M3 20c5 0 4-11 9-11s4 9 8 9 3-7 9-7" fill="none" stroke="#44C8FF" strokeWidth="2.6" strokeLinecap="round" /><path d="M3 26h26" stroke="#2EC4A6" strokeWidth="2" strokeLinecap="round" /></svg>MACROFLOW</button>
    <div className="ana"><Btn kind="main" onClick={() => (an ? cancelAnalysis() : analyse())} disabled={!s}>{an ? <>Annuler<span className="stg"> · {a?.stages?.[a.stage] ?? "Préparation"}</span> · <Tick /></> : "Analyser maintenant"}</Btn>
      <select aria-label="Actifs à analyser" value={ai} onChange={(e) => set({ ainst: e.target.value as Any })}><option value="all">Les 3 actifs</option>{INSTS.map((i) => <option key={i}>{i}</option>)}</select>
      <select aria-label="Horizons" value={ah} onChange={(e) => set({ ahor: e.target.value as Any })}><option value="both">Les deux</option><option value="5">Scalping · {hz[5]} min</option><option value="30">Day trading · {hz[30]} min</option></select>
      <Switch on={gex} set={toggleGex} title="N'agit que sur l'analyse. Aucun ordre, aucun stop, aucune limite n'est modifié.">Inclure le GEX dans l'analyse</Switch></div>
    {s && <Clock />}
    <div className="mode"><select aria-label="Mode de données" value={mode} onChange={(e) => connect(e.target.value as Mode)}><option value="demo">Démo</option><option value="replay">Replay</option><option value="paper">Simulation continue</option></select>{s && <span className={cls("badge", s.badge.kind)} title={s.badge.text}>{s.mode === "demo" ? "DONNÉES FICTIVES" : s.badge.text}</span>}</div>
    <div className="botc">{b && <><span className={cls("st", b.killed ? "dn" : b.running && !b.paused ? "up" : "am")}>{b.killed ? "Arrêt d'urgence" : !b.running ? "Bot arrêté" : b.paused ? "Bot en pause" : "Bot actif"}</span>
      {b.killed ? <Btn onClick={() => bot("reconcile")}>Réconcilier</Btn> : !b.running || b.paused ? <Btn kind="on" onClick={() => bot(b.running ? "resume" : "start")}>{b.running ? "Reprendre" : "Démarrer le bot"}</Btn> : <Btn onClick={() => bot("pause")}>Pause</Btn>}
      <Btn kind="danger" onClick={() => bot("kill")} title="Bloque les entrées et demande la clôture de toutes les positions simulées">Arrêt d'urgence</Btn></>}</div>
  </header>;
}

const SP = [1, 5, 20, 100];
export function Player() {
  const s = use((x) => x.s), [sc] = useState<{ v: Any[] }>({ v: [] }), [, up] = useState(0), jr = use((x) => x.journal);
  useEffect(() => { api("/scenarios").then((x) => { sc.v = x; up(1); }).catch(() => 0); }, [sc]);
  if (!s) return null;
  const pos = (s.now - s.t0) / Math.max(1, s.t1 - s.t0), paper = s.mode === "paper", cur = sc.v.find((x) => x.key === s.source.key);
  const seek = (e: React.PointerEvent<HTMLDivElement>) => { const r = e.currentTarget.getBoundingClientRect(); replay("seek", { t: Math.round(s.t0 + ((e.clientX - r.left) / r.width) * (s.t1 - s.t0)) }); };
  return <div className="player" role="group" aria-label="Lecture du scénario">
    {s.source.type === "scenario" ? <select aria-label="Scénario" title={cur?.desc} value={s.source.key} onChange={async (e) => { const k = e.target.value; if (await replay("load", { source: { type: "scenario", key: k } })) toast(sc.v.find((x) => x.key === k)?.desc ?? ""); }}>{sc.v.map((x) => <option key={x.key} value={x.key}>{x.title}</option>)}</select> : <span className="src">{s.title}</span>}
    <Btn kind="on" onClick={() => replay(s.playing ? "pause" : "play")} aria-label={s.playing ? "Pause de la lecture" : "Lecture"}>{s.playing ? "❚❚ Pause" : "► Lecture"}</Btn>
    {!paper && <><Seg label="Vitesse" v={s.speed} set={(v) => replay("speed", { speed: v })} items={SP.map((x) => [x, `${x}×`])} />
      <Btn sm onClick={() => replay("seek", { t: s.now - 60e6 })} title="Restaure l'état une minute plus tôt et relit à l'identique">− 1 min</Btn><Btn sm onClick={() => replay("step", { step: "tick" })}>+ 1 tick</Btn><Btn sm onClick={() => replay("step", { step: "bar" })}>+ 1 bougie</Btn>
      <Btn sm onClick={() => replay("step", { step: "signal" })}>Prochain signal</Btn><Btn sm onClick={() => replay("step", { step: "refusal" })}>Prochain refus</Btn>
      <div className="track" onPointerDown={seek} title="Cliquer pour se déplacer. La suite du scénario n'est jamais affichée."><i style={{ width: `${pos * 100}%` }} />{jr.filter((j) => j.type === "TRADE" || j.type === "SIGNAL" || (j.type === "MACRO" && !j.inst)).slice(-60).map((j) => <u key={j.n} className={j.type} style={{ left: `${((j.t - s.t0) / (s.t1 - s.t0)) * 100}%` }} title={j.msg} />)}</div></>}
    {paper && <span className="hint">Horloge à 1×, au rythme réel. {s.fictive ? "Les données restent synthétiques." : ""}</span>}
    {s.incomplete && <span className="badge file">Position non soldée : test incomplet</span>}
    <Btn sm kind="ghost" className="rs" aria-label="Recommencer" title="Recharge la source avec les réglages actifs" onClick={() => replay("reset")}><span className="lg">Recommencer</span><span className="ic" aria-hidden>↺</span></Btn>
  </div>;
}

function Palette({ close }: { close: () => void }) {
  const [q, setQ] = useState(""), [i, setI] = useState(0);
  const cmds: [string, string, () => void][] = [...VIEWS.map(([, k, c, l]) => [c, l, () => go(k)] as [string, string, () => void]), ["RUN", "Analyser maintenant", () => analyse()], ["PLAY", "Lecture ou pause", () => replay(get().s?.playing ? "pause" : "play")], ["PAUSE", "Mettre le bot en pause", () => bot("pause")], ...INSTS.map((x) => [x, `Afficher ${x}`, () => { set({ inst: x }); go("marches"); }] as [string, string, () => void])];
  const L = cmds.filter(([a, b]) => `${a} ${b}`.toLowerCase().includes(q.toLowerCase()));
  const run = (k: number) => { L[k]?.[2](); close(); };
  return <Modal title="Commande" close={close}><input autoFocus className="cmd" placeholder="Code ou nom : GEX, LAB, MNQ…" value={q} onChange={(e) => { setQ(e.target.value); setI(0); }} onKeyDown={(e) => { if (e.key === "Enter") run(i); if (e.key === "ArrowDown") { e.preventDefault(); setI(Math.min(L.length - 1, i + 1)); } if (e.key === "ArrowUp") { e.preventDefault(); setI(Math.max(0, i - 1)); } }} />
    <ul className="cmds">{L.map(([a, b], k) => <li key={a}><button className={k === i ? "sel" : ""} onClick={() => run(k)}><b>{a}</b>{b}</button></li>)}</ul></Modal>;
}

function Welcome({ close }: { close: () => void }) {
  const [step, setStep] = useState(false);
  const demo = async () => { close(); go("marches"); await analyse(); };
  return <Modal title="MACROFLOW" close={close} wide><p className="wl">Simulation de scalping et de day trading sur MES, MNQ et MGC. {NAV ? "Tout est calculé dans cette page" : "Tout tourne sur ce poste"}, sans compte, sans clé et sans ordre réel.</p>
    <div className="wc"><button onClick={demo}><b>Explorer la démo</b><span>Séance fictive préchauffée, arrêtée avant une annonce. L'analyse des trois actifs se lance aussitôt.</span></button><button onClick={() => { close(); go("donnees"); }}><b>Importer mes données</b><span>Transactions, cotations ou bougies en CSV{!NAV && " ou Parquet"}. Les fichiers restent sur ce poste.</span></button><button onClick={() => { close(); go("conjoncture"); }}><b>Consulter la macro gratuite</b><span>{NAV ? "Séries officielles du BLS, du Census, de la Réserve fédérale et du Trésor américain, livrées avec la page." : "BLS, Census, Réserve fédérale et Trésor américain, seulement quand vous lancez la synchronisation."}</span></button></div>
    <Btn sm kind="ghost" onClick={() => setStep(!step)}>Ce que la démo ne prouve pas</Btn>{step && <p className="note">Les prix, volumes et annonces de la démo sont inventés par un générateur. Ils servent à vérifier les calculs et le comportement du bot. Aucun gain affiché ne dit quoi que ce soit d'un marché réel.</p>}</Modal>;
}

/** Une question à la fois ; le bouton prudent reçoit le focus. */
function Ask() {
  const q = use((x) => x.ask);
  return q && <Modal title="Confirmer" close={() => q.end(false)}><p className="wl">{q.text}</p><div className="row end"><Btn onClick={() => q.end(false)}>Annuler</Btn><Btn kind="on" onClick={() => q.end(true)}>Continuer</Btn></div></Modal>;
}

function Web({ close }: { close: () => void }) {
  const zero = async () => { if (await ask("Effacer les réglages, le journal et les fichiers gardés par cette page, puis repartir de la démo ?")) { await NAV!.oublier(); location.reload(); } };
  return <Modal title="Version navigateur" close={close}><p className="wl">Le moteur Python de MACROFLOW calcule ici, dans cette page. Mêmes règles et mêmes résultats que la version installée. Rien n'est envoyé ailleurs.</p>
    <Dl items={[["Fonctionne ici", "Démo, replay, analyse, footprint, options, atelier, laboratoire, journal, imports CSV"], ["Gardé dans ce navigateur", "Réglages, journal et fichiers importés, jusqu'à ce que vous les effaciez"], ["Version installée seulement", "Synchronisation des sources publiques, lecture d'un fichier qui grandit, fichiers Parquet"]]} />
    <div className="row"><a className="btn" href="https://github.com/nathandroppro-collab/macroflow#readme" target="_blank" rel="noreferrer">Installer sur un ordinateur</a><Btn kind="ghost" onClick={zero}>Repartir de zéro</Btn></div></Modal>;
}

const KIND: Record<string, string> = { major: "Majeure", fomc: "FOMC", high: "Élevée", low: "Secondaire" };
/** Calendrier du jeu en tiroir, pour garder le graphique sous les yeux. */
function CalDrawer() {
  const mode = use((x) => x.mode), s = use((x) => x.s!), [d] = useApi(`/macro/calendar?mode=${mode}`, [Math.floor(s.now / 5e6), s.run]), v = (x: Any, u: string) => (x == null ? "N/D" : u === "%" ? `${num(x, 1)} %` : num(x, 0));
  return <aside className="drawer cal" aria-label="Calendrier économique"><header><div><h2>Calendrier du jeu</h2><p>{s.badge.text}</p></div><div className="row"><Btn sm onClick={() => { set({ cal: false }); go("calendrier"); }}>Onglet complet</Btn><Btn sm kind="ghost" onClick={() => set({ cal: false })}>Fermer</Btn></div></header><div className="db">
    {INSTS.filter((i) => s.insts[i]).map((i) => { const m = s.insts[i]!.macro; return <p key={i} className={m.blocked ? "am" : "mut"}><b>{i}</b> {m.blocked ? `entrées suspendues${m.until ? ` jusqu'à ${ny(m.until, true)}` : ", fin non confirmée"}` : "entrées autorisées par le calendrier"}</p>; })}
    <ul className="cl">{(d?.events ?? []).map((e: Any) => <li key={e.event_id} className={e.scheduled < s.now ? "past" : ""}><time><b>{when(e)}</b>{e.precision !== "jour" && <small>{paris(e.scheduled)} Paris</small>}</time><div><b>{e.title}</b> <span className={cls("tag", e.kind !== "low" && "gi")}>{KIND[e.kind]}</span><small>Attendu {v(e.consensus, e.unit)}{e.consensus_label === "estimation personnelle" ? " (estimation personnelle)" : ""} · précédent {v(e.prev_initial, e.unit)}{e.received_at ? <> · publié <b>{v(e.first_value, e.unit)}</b>{e.surprise != null && `, surprise ${sgn(e.surprise, e.unit === "%" ? 1 : 0)}${e.unit === "%" ? " pt" : ""}`}</> : e.precision === "jour" ? " · heure inconnue" : e.scheduled > s.now ? ` · dans ${dur((e.scheduled - s.now) / 1e6)}` : " · en attente de réception"}</small><button className="lk" onClick={() => { set({ focusT: e.official_at ?? e.scheduled, cal: false }); go("marches"); }}>Voir sur le graphique</button></div></li>)}</ul>{!d?.events.length && <p className="mut">Aucune annonce dans ce jeu.</p>}</div></aside>;
}

function Boot() {
  const p = use((x) => x.prep), pc = Math.round((p?.progress ?? 0) * 100);
  return <div className="boot"><b>Préparation des séances de référence</b><div className="prog"><i style={{ width: `${pc}%` }} /></div><small>{p?.state === "préparation" ? `${pc} %. Cache : ${p.cache}. ${p.wanted} séances antérieures nécessaires au RVOL et à l'ATR.` : "Connexion au serveur local…"}</small></div>;
}

function Proposals() {
  const s = use((x) => x.s);
  if (!s?.proposals.length) return null;
  return <div className="props">{s.proposals.map((p) => <div key={p.signal_id}><b>{p.inst}</b> {p.side > 0 ? "Achat" : "Vente"} stop {p.qty} à {num(p.trigger)}, stop {num(p.stop)}<em>expire dans {dur((p.expires - s.now) / 1e6)}</em><Btn kind="on" onClick={() => bot("confirm", { signal_id: p.signal_id })}>Confirmer l'ordre simulé</Btn></div>)}</div>;
}

export function App() {
  const s = use((x) => x.s), view = use((x) => x.view), t = use((x) => x.toast), detail = use((x) => x.detail), cal = use((x) => x.cal), link = use((x) => x.link), stopped = use((x) => x.stopped);
  const [pal, setPal] = useState(false), [wel, setWel] = useState(false), [web, setWeb] = useState(false), booted = useRef(false);
  useEffect(() => {
    if (booted.current) return; booted.current = true;
    api("/profile").then((p) => { set({ ui: p, gex: !!p.include_gex, showGex: !!p.show_gex_levels, inst: p.inst ?? "MES", rate: p.rate ?? 50 }); if (!p.seen) setWel(true); connect(p.mode ?? "demo"); }).catch(() => connect("demo"));
    const k = (e: KeyboardEvent) => {
      const f = e.target as HTMLElement; if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPal(true); return; }
      if (/INPUT|SELECT|TEXTAREA/.test(f.tagName) || e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
      if (e.key === "Escape") { set({ detail: null, cal: false }); return; }
      if (e.key === "a") analyse(); else if (e.key === " " && f.tagName !== "BUTTON") { e.preventDefault(); replay(get().s?.playing ? "pause" : "play"); } else if (e.key === "ArrowRight" && f.tagName !== "CANVAS") replay("step", { step: "bar" }); else if (["1", "2", "3"].includes(e.key)) set({ inst: INSTS[+e.key - 1] });
    };
    addEventListener("keydown", k);
  }, []);
  const V = view === "analyse" ? <AnalysisView /> : view === "atelier" ? <Strategy /> : view === "labo" ? <Lab /> : ["calendrier", "reactions", "conjoncture"].includes(view) ? <Macro tab={view} /> : view === "gex" ? <Gex /> : view === "donnees" || view === "sources" ? <Data tab={view} /> : view === "journal" ? <Journal /> : view === "flux" ? <Flow /> : view === "aide" ? <Help /> : <Markets />;
  const groups = [...new Set(VIEWS.map((v) => v[0]))];
  const m = s?.insts.MES?.macro ?? Object.values(s?.insts ?? {})[0]?.macro, nx = m?.next;
  if (stopped) return <div className="boot off"><h1>MACROFLOW est arrêté</h1><p>Votre état est enregistré. Fermez cet onglet, puis relancez <b>MACROFLOW.cmd</b> pour reprendre au même endroit.</p></div>;
  return <div className="app"><Top />
    <nav className="rail" aria-label="Fonctions">{groups.map((g) => <div key={g}><h3>{g}</h3>{VIEWS.filter((v) => v[0] === g).map(([, k, c, l]) => <button key={k} aria-current={view === k ? "page" : undefined} onClick={() => go(k)} title={l}><b>{c}</b><span>{l}</span></button>)}</div>)}<button className="kb" onClick={() => setPal(true)}><b>Ctrl K</b><span>Commande</span></button>{NAV && <button className="web" onClick={() => setWeb(true)}><b>WEB</b><span>Version navigateur</span></button>}</nav>
    <main className={cls(link === "off" && "stale")}>
      {link === "off" && !stopped && <div className="ban">Serveur local injoignable. Les chiffres affichés sont figés ; nouvelle tentative en cours.</div>}
      {s?.error && <div className="ban">Incident du moteur : {s.error}. Entrées bloquées. Rechargez le scénario ou consultez le journal.</div>}
      {s && <div className="mbar"><Player /><button className={cls("nxt", m?.blocked && "blk")} onClick={() => set({ cal: true })} title="Ouvrir le calendrier sans quitter l'écran">{m?.blocked ? <><b>Entrées suspendues</b> {m.reason}{m.until ? `, reprise à ${ny(m.until, true)} New York, ${paris(m.until, true)} Paris` : ""}</> : nx ? nx.precision === "jour" ? <><b>{nx.title}</b> le {day(nx.scheduled)}, heure inconnue</> : <><b>{nx.title}</b> {when(nx)} New York, {paris(nx.scheduled)} Paris, dans {dur((nx.scheduled - s.now) / 1e6)}</> : s.macro_known ? "Aucune annonce à venir dans ce jeu" : "Aucun calendrier macro pour ce jeu"}</button></div>}
      {!!s?.advice?.length && <div className="ban tip">Ce scénario étudie un réglage absent de votre profil : {s.advice.map((a) => a.label.toLowerCase()).join(", ")}. <Btn sm onClick={applyAdvice}>Activer et recharger</Btn></div>}
      <Proposals />
      {!s ? <Boot /> : <Suspense fallback={<div className="boot">Chargement…</div>}>{V}</Suspense>}
    </main>
    {detail && <Detail />}{cal && s && <CalDrawer />}{pal && <Palette close={() => setPal(false)} />}{wel && s && <Welcome close={() => { setWel(false); saveUi({ seen: true }); }} />}
    {web && <Web close={() => setWeb(false)} />}<Ask /><div className="toast" role="status" aria-live="polite">{t && <div className={t.kind}>{t.text}</div>}</div></div>;
}
export { act };
