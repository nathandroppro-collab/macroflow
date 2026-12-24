import { CSSProperties, useEffect, useMemo, useRef, useState } from "react";
import { Any, api, go, Inst, INSTS, InstState, saveUi, set, use, useApi } from "../store";
import { Chart, ChartOpts, DEF, Spark } from "../chart";
import { cls, day, dur, EXIT, mins, ny, num, usd } from "../fmt";
import { Btn, Chg, Cond, Dl, Empty, frs, GexTag, JRow, Lead, Modal, Panel, Scores, Seg, Table, Usd, useSaved } from "../ui";

const ST: Record<string, string> = { "EN POSITION": "up", "ORDRE EN ATTENTE": "am", "ZONE TOUCHÉE": "am", CONFIRMATION: "am", BLOQUÉ: "dn", PAUSE: "am", SORTIE: "am" };
/** Données graphiques : rechargées à chaque barre close ou changement de contexte, jamais recalculées ici. */
export function useChart(inst: Inst | null, tf: number, n = 420) {
  const mode = use((s) => s.mode), run = use((s) => s.s?.run), bars = use((s) => (inst ? s.s?.insts[inst]?.bars : 0)), cl = use((s) => `${s.s?.closed_n}-${s.s?.positions.length}-${s.s?.config}`);
  const [d, set_] = useState<Any>(null), busy = useRef(false), again = useRef(false);
  useEffect(() => {
    if (!inst) return;
    let dead = false;
    const load = () => { if (busy.current) { again.current = true; return; } busy.current = true; api(`/chart?mode=${mode}&inst=${inst}&tf=${tf}&n=${n}`).then((x) => !dead && set_(x)).catch(() => 0).finally(() => { busy.current = false; if (again.current && !dead) { again.current = false; setTimeout(load, 60); } }); };
    if (run) load(); return () => { dead = true; busy.current = false; };
  }, [mode, run, inst, tf, n, bars, cl]);
  return d?.inst === inst && d?.tf === tf ? d : null;
}

function Tile({ i }: { i: Inst }) {
  const s = use((x) => x.s!.insts[i]), sel = use((x) => x.inst === i), a = use((x) => x.analysis), busy = use((x) => x.analysing), c = useChart(s ? i : null, 1, 130), now = use((x) => x.s!.now);
  if (!s) return <div className="tile off"><h2>{i}</h2><Empty>Actif absent de ce jeu de données.</Empty></div>;
  const rows = (a?.rows ?? []).filter((r: Any) => r.inst === i), ref = Math.max(0, ...rows.map((r: Any) => r.p0_time ?? 0)), old = rows.length > 0 && ((ref > 0 && now - ref >= 60.1e6) || a.t_ref > now);
  const pick = () => { set({ inst: i }); saveUi({ inst: i }); };
  return <article className={cls("tile", sel && "sel")} onClick={pick}>
    <header><button className="tk" onClick={pick} aria-pressed={sel}>{i}</button><span className="ct">{s.contract}</span>{s.group === "INDICES_US" && <span className="tag grp" title="MES et MNQ partagent une limite de risque : une seule exposition ou intention à la fois."><i>Groupe </i>indices US</span>}<span className={cls("sta", ST[s.state])}>{s.state}</span></header>
    <div className="px"><b>{num(s.last, s.decimals)}</b><span><Chg v={s.change} d={s.decimals} /> <Chg v={s.change_pct} d={2} u=" %" /></span>{c && <Spark rows={c.rows} live={s.live} w={150} h={40} />}</div>
    <div className="ba"><span>{num(s.bid, s.decimals)}<small>×{s.bid_size ?? "—"}</small></span><i className={s.spread != null && s.spread > 1 ? "am" : ""}>{s.spread ?? "—"} tick{(s.spread ?? 0) > 1 ? "s" : ""}</i><span>{num(s.ask, s.decimals)}<small>×{s.ask_size ?? "—"}</small></span></div>
    <Dl items={[["VWAP", <span className="vw">{num(s.vwap, s.decimals)}</span>], ["Pente S", <Chg v={s.slope} d={2} />, "Variation du VWAP sur trois barres 5 min, en ATR"], ["D3", <Chg v={s.d3} d={2} />, "Pression nette des trois dernières minutes closes"], ["RVOL", num(s.rvol), "Dernière barre close / même créneau historique"], ["RVOL cum.", num(s.rvol_cum), "Volume cumulé / cumul habituel à la même heure"], ["ATR 5", num(s.atr5, s.decimals), "Amplitude moyenne d'une barre 5 min, en points"], [s.level?.name ?? "Niveau", s.level ? <Chg v={s.level.ticks} d={0} u=" t" /> : "N/D", "Niveau le plus proche, distance en ticks"], ["Reçu", ny(s.updated, true), "Dernière transaction reçue, heure de New York"]]} />
    <p className="why" title={frs(s.why)}>{frs(s.why)}{s.exposure && ` · risque initial ${usd(s.exposure.risk)}`}</p>
    <div className="an">{rows.length ? <>{old && <div className="old">À actualiser · analyse de {ny(a.t_ref)}</div>}<div className="anr">{rows.map((r: Any) => <button key={r.horizon} className="hz" onClick={(e) => { e.stopPropagation(); pick(); set({ detail: { inst: i, h: r.horizon } }); }} aria-label={`Pourquoi ce résultat, ${i} ${mins(r)} minutes`}><div className="hh"><b>{mins(r)} min</b><Lead r={r} /></div><Scores r={r} dense /><div className="hf"><span>{r.available}/6</span><span>{r.quality?.level ?? ""}</span>{r.end_time && <span>→ {ny(r.end_time)}</span>}<GexTag r={r} /></div></button>)}</div>{a.notes?.[i] && <p className="nt">{a.notes[i]}</p>}</> : busy ? <span className="ph">{a?.stages?.[a.stage] ?? "Préparation de l'analyse"}…</span> : <span className="ph">Aucune analyse. « Analyser maintenant » lit les six indicateurs, même bot arrêté.</span>}</div>
  </article>;
}

const ROLE: Record<string, string> = { tp1: "TP1", tp2: "TP2", tp3: "Final" };
function Why({ i }: { i: Inst }) {
  const mode = use((s) => s.mode), k = use((s) => `${s.s!.insts[i]?.bars}${s.s!.insts[i]?.state}${s.s!.insts[i]?.spread}${s.s!.bot.status}${s.s!.run}${s.s!.config}`), playing = use((s) => s.s!.playing);
  const here = use((s) => !!s.s!.insts[i]), [d] = useApi(here ? `/conditions?mode=${mode}&inst=${i}` : null, [k], playing ? 700 : 0), [all, setAll] = useState(false);
  if (!d || d.inst !== i) return <Panel title="Pourquoi le bot attend-il ?" className="whyp"><Empty>{here ? "Lecture des conditions…" : "Cet actif est absent du jeu de données affiché."}</Empty></Panel>;
  const block = [...d.gates, ...d.risk], ko = block.filter((c: Any) => !c.ok), su = d.setup as Any[], nk = su.filter((c) => !c.ok).length, p = d.plan;
  return <Panel title="Pourquoi le bot attend-il ?" className="whyp" pad={false}><div className={cls("wst", ST[d.state])}><b>{d.state}</b><span>{frs(d.why)}</span></div>
    {p && <><h4>{p.kind === "position" ? "Position en cours" : "Ordre en attente"} <em>réglages {p.config}</em></h4><Dl items={[["Contrats", p.qty], ["Risque", usd(p.risk)], ["Stop", num(p.stop)], ["Distance", `${num(p.stop_points)} pts`]]} /><p className="plan">{EXIT[p.mode]}{p.label ? `, ${p.label}` : ""} : {p.lots.map((l: Any) => `${ROLE[l[0]] ?? l[0]} ${l[2]} à ${num(l[3])} (+${num(l[1], l[1] % 1 ? 1 : 0)}R)`).join(", ")}</p></>}
    <h4>Règles d'entrée · {d.side > 0 ? "achat" : "vente"} <em>{su.length - nk} sur {su.length} remplies</em></h4><ul className="conds">{su.length ? su.map((c) => <Cond key={c.key + c.label} c={c} />) : <li className="ph">Aucune minute évaluée dans cette séance.</li>}</ul>
    <h4>Contrôles obligatoires <em>{ko.length ? `${ko.length} à lever` : "tous conformes"}</em></h4><ul className="conds">{(all ? block : ko).map((c: Any) => <Cond key={c.key} c={c} />)}</ul>
    <Btn sm kind="ghost" onClick={() => setAll(!all)}>{all ? "Masquer les contrôles conformes" : `Voir les ${block.length} contrôles`}</Btn>
    <h4>Mesures facultatives <em>sans effet sur la décision</em></h4><ul className="inf">{d.info.map((x: Any) => <li key={x.label}><span>{x.label}</span><b>{frs(x.value)}</b></li>)}</ul>
    <h4>Budget de risque</h4><Dl items={[["Disponible", usd(Math.max(0, d.budget.budget))], ["Par trade", usd(d.budget.per_trade)], ["Global restant", usd(d.budget.global_left)], ["Avant limite", usd(d.budget.daily_left)]]} />
    {d.last_transition && <p className="lt">{ny(d.last_transition.t, true)} · {frs(d.last_transition.msg)}</p>}</Panel>;
}

export function DecisionModal({ j, close }: { j: Any; close: () => void }) {
  const mode = use((s) => s.mode), [d] = useApi(`/decisions/${j.n}?mode=${mode}`);
  return <Modal title={`${j.inst ?? "Portefeuille"} · ${ny(j.t, true)} New York`} close={close} wide><p className="wl">{frs(j.msg)}</p>{d?.data?.conditions ? <ul className="conds two">{d.data.conditions.map((c: Any, i: number) => <Cond key={i} c={c} />)}</ul> : null}<div className="row"><Btn kind="on" onClick={() => { set({ focusT: j.t, ...(j.inst ? { inst: j.inst } : {}) }); go("marches"); close(); }}>Voir sur le graphique</Btn><Btn onClick={() => { close(); api("/replay", { mode, action: "seek", t: j.t - 5 * 60e6 }).then(() => set({ focusT: j.t })); go("marches"); }}>Rejouer 5 minutes avant</Btn></div></Modal>;
}

export function Positions() {
  const s = use((x) => x.s!);
  return <Table head={["Actif", "Sens", "Qté", "Prix moyen", "Stop, protégés", "Objectifs", "Durée", "Latent net", "Réalisé", "Frais", "Exposition, risque", "R", "Gestion"]} cls="two2" empty="Aucune position simulée." foot={s.positions.length > 0 && <p className="note pad">Exposition cumulée : {s.positions.reduce((q, p) => q + p.qty, 0)} contrat(s), notionnel {usd(s.positions.reduce((q, p) => q + p.notional, 0), false, 0)}, risque restant jusqu'aux stops {usd(s.positions.reduce((q, p) => q + p.risk_open, 0))} frais et glissement compris, frais déjà payés {usd(s.positions.reduce((q, p) => q + p.fees, 0))}.</p>} rows={s.positions.map((p) => ({ k: p.trade_id, c: [<b>{p.inst}</b>, <span className={p.side > 0 ? "up" : "dn"}>{p.side > 0 ? "Achat" : "Vente"}</span>, `${p.qty} / ${p.initial_qty}`, num(p.avg), <>{num(p.stop)}<small className={p.protected === p.qty ? "up" : "dn"}>{p.protected} / {p.qty}</small></>, p.tps.map((t: Any) => `${num(t.price)} ×${t.qty}`).join(" · ") || "suivi seul", dur((s.now - p.opened) / 1e6), <Usd v={p.unrealized} />, <Usd v={p.realized} />, usd(p.fees), <>{usd(p.notional, false, 0)}<small>{usd(p.risk_open)}</small></>, num(p.r), p.waiting ? <span className="am">Sortie en attente de prix fiable</span> : p.exiting ? "Sortie demandée" : `${EXIT[p.mode]}${p.label ? ` (${p.label})` : ""}${p.trail ? " · suivi actif" : ""}`] }))} />;
}
const RL: Record<string, string> = { entry: "Entrée", stop: "Protection", tp1: "TP1", tp2: "TP2", tp3: "Objectif final", exit: "Sortie", reduce: "Réduction" }, TL: Record<string, string> = { market: "Marché", limit: "Limite", stop: "Stop" };
export { RL, TL };
function Dock() {
  const [t, setT] = useSaved("dock", "journal"), s = use((x) => x.s!), J = use((x) => x.journal), [f, setF] = useState(""), [d, setD] = useState<Any>(null);
  const L = useMemo(() => J.filter((j) => !f || j.type === f).slice(-160).reverse(), [J, f]);
  return <Panel className="dock" pad={false} title={<Seg label="Panneau" v={t} set={setT} items={[["positions", `Positions (${s.positions.length})`], ["ordres", `Ordres (${s.orders.length})`], ["journal", "Journal"]]} />} right={<>{t === "journal" && <select aria-label="Filtrer le journal" value={f} onChange={(e) => setF(e.target.value)}><option value="">Tout</option><option value="SIGNAL">Signaux</option><option value="REFUS">Refus</option><option value="EXEC">Exécutions</option><option value="TRADE">Trades</option><option value="RISQUE">Risque</option><option value="MACRO">Macro</option><option value="ALERTE">Alertes</option><option value="FLUX">Flux</option></select>}<div className="eq"><span>Capital fictif</span><b>{usd(s.equity)}</b><span>Jour</span><Usd v={s.day_pnl} /><span>Limite</span><b>{usd(-s.risk.daily_limit, false, 0)}</b></div></>}>
    {t === "positions" ? <Positions /> : t === "ordres" ? <Table head={["Actif", "Rôle", "Type", "Sens", "Reste", "Prix", "État", "Expire"]} empty="Aucun ordre simulé en cours." rows={s.orders.map((o) => ({ k: o.order_id, c: [o.inst, RL[o.role] ?? o.role, TL[o.type] ?? o.type, o.side > 0 ? "Achat" : "Vente", `${o.rem} / ${o.qty}`, num(o.price), o.status, o.expires ? ny(o.expires, true) : "—"] }))} /> : <div className="jl">{L.length ? L.map((j) => <JRow key={j.n} j={j} open={setD} />) : <Empty>Le journal se remplit quand le scénario avance.</Empty>}</div>}
    {d && <DecisionModal j={d} close={() => setD(null)} />}</Panel>;
}

/** Séparateur : glisser, ou flèches du clavier. */
function Split({ dir, on, label }: { dir: "x" | "y"; on: (d: number, end: boolean) => void; label: string }) {
  const p = useRef<number | null>(null);
  return <div className={`split ${dir}`} role="separator" aria-orientation={dir === "x" ? "vertical" : "horizontal"} aria-label={label} tabIndex={0}
    onPointerDown={(e) => { p.current = dir === "x" ? e.clientX : e.clientY; e.currentTarget.setPointerCapture(e.pointerId); }} onPointerMove={(e) => { if (p.current == null) return; const v = dir === "x" ? e.clientX : e.clientY; on(p.current - v, false); p.current = v; }} onPointerUp={() => { p.current = null; on(0, true); }}
    onKeyDown={(e) => { const k = { ArrowLeft: 24, ArrowRight: -24, ArrowUp: 24, ArrowDown: -24 }[e.key]; if (k && (dir === "x") === /Left|Right/.test(e.key)) { e.preventDefault(); on(k, true); } }} />;
}

const LAY: [keyof ChartOpts, string][] = [["vwap", "VWAP"], ["bands", "Bandes"], ["profile", "Profil du jour"], ["prevProfile", "Profil veille"], ["levels", "Niveaux veille"], ["dev", "Niveaux jour"], ["comp", "Composite"], ["week", "VWAP semaine"], ["fills", "Exécutions"], ["macro", "Annonces"], ["div", "Divergences"], ["notes", "Repères"], ["cvd", "CVD"], ["rvol", "RVOL"], ["atr", "ATR"]];
type Layout = { three: boolean; why: boolean; dock: boolean; wr: number; dh: number };
const L0: Layout = { three: false, why: true, dock: true, wr: 340, dh: 208 };
const PRE: [string, string, Partial<Layout>][] = [["eq", "Équilibrée", { three: false, why: true, dock: true }], ["3g", "Trois graphiques", { three: true, why: false, dock: true }], ["gr", "Graphique seul", { three: false, why: false, dock: false }]];

function One({ i, tf, o, mini, gex, notes, drawing, onNote }: { i: Inst; tf: number; o: ChartOpts; mini?: boolean; gex: Any; notes?: Any[]; drawing: boolean; onNote: (i: Inst, p: number) => void }) {
  const I = use((x) => x.s!.insts[i]) as InstState | undefined, d = useChart(I ? i : null, tf), focus = use((x) => x.focusT), sel = use((x) => x.inst === i);
  return <div className={cls("one", mini && sel && "sel")} onPointerDown={mini ? () => set({ inst: i }) : undefined}>{mini && <div className="ot"><b>{i}</b> {num(I?.last, I?.decimals)} <Chg v={I?.change_pct} u=" %" /></div>}
    <Chart data={d} live={I?.live ?? null} last={I?.last ?? null} opts={o} gex={gex} notes={notes} drawing={drawing} onNote={(p) => onNote(i, p)} focus={focus} />
    {d?.approx && <div className="ov">Bougies seules : VWAP approché par HLC3, profil réparti, CVD et Footprint indisponibles.</div>}</div>;
}

export function Markets() {
  const inst = use((x) => x.inst), s = use((x) => x.s!), focus = use((x) => x.focusT), showGex = use((x) => x.showGex), mode = use((x) => x.mode);
  const [tf, setTf] = useSaved<number>("tf", 1), [o, setO] = useSaved<ChartOpts>("chart", DEF), [draw, setDraw] = useState(false), [notes, setNotes] = useSaved<Record<string, Any[]>>("notes", {}), [menu, setMenu] = useState(false), [ly, setLy] = useSaved<Layout>("layout", L0), [tmp, setTmp] = useState<Layout | null>(null);
  const [gx] = useApi(showGex && s.insts[inst] ? `/gex?mode=${mode}&inst=${inst}` : null, [Math.floor(s.now / 10e6)]), src = s.source.key ?? "", key = `${src}-${inst}`, v = tmp ?? ly, pop = useRef<HTMLDivElement>(null);
  useEffect(() => { if (!menu) return; const f = (e: Event) => { if (!pop.current?.contains(e.target as Node)) setMenu(false); }, k = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false); addEventListener("pointerdown", f); addEventListener("keydown", k); return () => { removeEventListener("pointerdown", f); removeEventListener("keydown", k); }; }, [menu]);
  const size = (k: "wr" | "dh", lo: number, hi: number) => (d: number, end: boolean) => { const n = { ...v, [k]: Math.max(lo, Math.min(hi, v[k] + d)) }; if (end) { setLy(n); setTmp(null); } else setTmp(n); };
  const cur = PRE.find(([, , p]) => (Object.keys(p) as (keyof Layout)[]).every((k) => ly[k] === p[k]))?.[0] ?? "", list = INSTS.filter((i) => s.insts[i]);
  const note = (i: Inst, p: number) => { const k = `${src}-${i}`; setNotes({ ...notes, [k]: [...(notes[k] ?? []), { p, t: "Repère" }] }); setDraw(false); };
  const g = showGex && gx?.snapshot?.ok ? gx.snapshot : null, opt = useMemo(() => (v.three ? { ...o, prevProfile: false, atr: false } : o), [o, v.three]);
  return <div className={cls("mk", !v.why && "now", !v.dock && "nod")} style={{ "--wr": `${v.wr}px`, "--dh": `${v.dh}px` } as CSSProperties}><div className="tiles">{INSTS.map((i) => <Tile key={i} i={i} />)}</div>
    <Panel className="cp" pad={false} title={<>{v.three ? <b className="tk">Trois actifs</b> : <b className="tk">{inst}</b>} <span className="mut">{day(s.now)}</span></>} right={<><Seg label="Unité de temps" v={tf} set={setTf} items={[[1, "1 min"], [5, "5"], [15, "15"], [60, "60"]]} />
      <select aria-label="Disposition" value={cur} onChange={(e) => { const p = PRE.find((x) => x[0] === e.target.value); if (p) setLy({ ...ly, ...p[2] }); }}>{!cur && <option value="">Personnalisée</option>}{PRE.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      <div className="pop" ref={pop}><Btn sm onClick={() => setMenu(!menu)} aria-expanded={menu}>Calques et panneaux</Btn>{menu && <div className="menu">{LAY.map(([k, l]) => <label key={k}><input type="checkbox" checked={o[k]} onChange={(e) => setO({ ...o, [k]: e.target.checked })} />{l}</label>)}<label><input type="checkbox" checked={showGex} onChange={(e) => { set({ showGex: e.target.checked }); saveUi({ show_gex_levels: e.target.checked }); }} />Niveaux gamma, sans effet sur l'analyse</label><hr /><label><input type="checkbox" checked={ly.why} onChange={(e) => setLy({ ...ly, why: e.target.checked })} />Colonne « Pourquoi »</label><label><input type="checkbox" checked={ly.dock} onChange={(e) => setLy({ ...ly, dock: e.target.checked })} />Journal et ordres</label></div>}</div>
      <Btn sm kind={draw ? "on" : undefined} aria-pressed={draw} onClick={() => setDraw(!draw)} title="Cliquer sur le graphique pour poser un repère horizontal">Repère</Btn>{(notes[key]?.length ?? 0) > 0 && <Btn sm kind="ghost" onClick={() => setNotes({ ...notes, [key]: [] })}>Effacer les repères</Btn>}<Btn sm onClick={() => go("flux")}>Footprint</Btn>{focus && <Btn sm kind="ghost" onClick={() => set({ focusT: null })}>Quitter {ny(focus)}</Btn>}</>}>
      <div className={cls("charts", v.three && "three")}>{(v.three ? list : [inst]).map((i) => <One key={v.three ? i : "un"} i={i} tf={tf} o={opt} mini={v.three} gex={i === inst ? g : null} notes={notes[`${src}-${i}`]} drawing={draw} onNote={note} />)}</div></Panel>
    {v.why && <><Split dir="x" label="Largeur de la colonne" on={size("wr", 250, 620)} /><Why i={inst} /></>}{v.dock && <><Split dir="y" label="Hauteur du journal" on={size("dh", 110, 520)} /><Dock /></>}</div>;
}
