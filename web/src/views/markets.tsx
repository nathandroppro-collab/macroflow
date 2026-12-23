import { useEffect, useMemo, useRef, useState } from "react";
import { Any, api, go, Inst, INSTS, InstState, saveUi, set, use, useApi, bot } from "../store";
import { Chart, ChartOpts, DEF, Spark } from "../chart";
import { cls, day, dur, EXIT, ny, num, usd } from "../fmt";
import { Btn, Chg, Cond, Dl, Empty, frs, GexTag, JRow, Lead, Modal, Panel, Scores, Seg, Table, Usd, useSaved } from "../ui";

const ST: Record<string, string> = { "EN POSITION": "up", "ORDRE EN ATTENTE": "am", "ZONE TOUCHÉE": "am", CONFIRMATION: "am", BLOQUÉ: "dn", PAUSE: "am", SORTIE: "am" };
/** Données graphiques : rechargées à chaque barre close ou changement de contexte, jamais recalculées ici. */
export function useChart(inst: Inst, tf: number, n = 420) {
  const mode = use((s) => s.mode), run = use((s) => s.s?.run), bars = use((s) => s.s?.insts[inst]?.bars), cl = use((s) => `${s.s?.closed_n}-${s.s?.positions.length}-${s.s?.config}`), t = use((s) => (s.s ? Math.floor(s.s.now / 60e6) < 0 : 0));
  const [d, set_] = useState<Any>(null), busy = useRef(false), again = useRef(false);
  useEffect(() => {
    let dead = false;
    const load = () => { if (busy.current) { again.current = true; return; } busy.current = true; api(`/chart?mode=${mode}&inst=${inst}&tf=${tf}&n=${n}`).then((x) => !dead && set_(x)).catch(() => 0).finally(() => { busy.current = false; if (again.current && !dead) { again.current = false; setTimeout(load, 60); } }); };
    if (run) load(); return () => { dead = true; busy.current = false; };
  }, [mode, run, inst, tf, n, bars, cl, t]);
  return d?.inst === inst && d?.tf === tf ? d : null;
}

function Tile({ i }: { i: Inst }) {
  const s = use((x) => x.s!.insts[i]), sel = use((x) => x.inst === i), a = use((x) => x.analysis), c = useChart(i, 1, 130), now = use((x) => x.s!.now);
  if (!s) return <div className="tile off"><h2>{i}</h2><Empty>Actif absent de ce jeu de données.</Empty></div>;
  const rows = (a?.rows ?? []).filter((r: Any) => r.inst === i), old = rows.some((r: Any) => r.p0_time && s.bars && now - r.p0_time > 121e6) || (a && a.t_ref > now);
  const pick = () => { set({ inst: i }); saveUi({ inst: i }); };
  return <article className={cls("tile", sel && "sel")} onClick={pick}>
    <header><button className="tk" onClick={pick} aria-pressed={sel}>{i}</button><span className="ct">{s.contract}</span><span className={cls("sta", ST[s.state])}>{s.state}</span></header>
    <div className="px"><b>{num(s.last, s.decimals)}</b><span><Chg v={s.change} d={s.decimals} /> <Chg v={s.change_pct} d={2} u=" %" /></span>{c && <Spark rows={c.rows} live={s.live} w={150} h={40} />}</div>
    <div className="ba"><span>{num(s.bid, s.decimals)}<small>×{s.bid_size ?? "—"}</small></span><i className={s.spread != null && s.spread > 1 ? "am" : ""}>{s.spread ?? "—"} tick{(s.spread ?? 0) > 1 ? "s" : ""}</i><span>{num(s.ask, s.decimals)}<small>×{s.ask_size ?? "—"}</small></span></div>
    <Dl items={[["VWAP", <span className="vw">{num(s.vwap, s.decimals)}</span>], ["Pente S", <Chg v={s.slope} d={2} />, "Variation du VWAP sur trois barres 5 min, en ATR"], ["D3", <Chg v={s.d3} d={2} />, "Pression nette des trois dernières minutes closes"], ["RVOL", num(s.rvol), "Barre / même créneau historique"], ["RVOL cum.", num(s.rvol_cum)], ["ATR 5", num(s.atr5, s.decimals)], [s.level?.name ?? "Niveau", s.level ? <Chg v={s.level.ticks} d={0} u=" t" /> : "N/D", "Niveau le plus proche, distance en ticks"], ["Reçu", ny(s.updated, true)]]} />
    <p className="why" title={s.why}>{s.why}</p>
    <div className="an">{rows.length ? <>{old && <div className="old">À actualiser · analyse de {ny(a.t_ref)}</div>}<div className="anr">{rows.map((r: Any) => <button key={r.horizon} className="hz" onClick={(e) => { e.stopPropagation(); pick(); set({ detail: { inst: i, h: r.horizon } }); }} aria-label={`Pourquoi ce résultat, ${i} ${r.horizon} minutes`}><div className="hh"><b>{r.horizon} min</b><Lead r={r} /></div><Scores r={r} dense /><div className="hf"><span>{r.available}/6</span><span>{r.quality?.level ?? ""}</span>{r.end_time && <span>→ {ny(r.end_time)}</span>}<GexTag r={r} /></div></button>)}</div>{a.notes?.[i] && <p className="nt">{a.notes[i]}</p>}</> : <span className="ph">Aucune analyse. « Analyser maintenant » lit les six indicateurs, même bot arrêté.</span>}</div>
  </article>;
}

function Why({ i }: { i: Inst }) {
  const mode = use((s) => s.mode), k = use((s) => `${s.s!.insts[i]?.bars}${s.s!.insts[i]?.state}${s.s!.insts[i]?.spread}${s.s!.bot.status}${s.s!.run}`), playing = use((s) => s.s!.playing);
  const [d] = useApi(`/conditions?mode=${mode}&inst=${i}`, [k], playing ? 700 : 0), [all, setAll] = useState(false);
  if (!d || d.inst !== i) return <Panel title="Pourquoi le bot attend-il ?" className="whyp"><Empty>Lecture des conditions…</Empty></Panel>;
  const block = [...d.gates, ...d.risk], ko = block.filter((c: Any) => !c.ok), su = d.setup as Any[], nk = su.filter((c) => !c.ok).length;
  return <Panel title="Pourquoi le bot attend-il ?" className="whyp" pad={false}><div className={cls("wst", ST[d.state])}><b>{d.state}</b><span>{d.why}</span></div>
    <h4>Règles d'entrée · {d.side > 0 ? "achat" : "vente"} <em>{su.length - nk} sur {su.length} remplies</em></h4><ul className="conds">{su.length ? su.map((c) => <Cond key={c.key + c.label} c={c} />) : <li className="ph">Aucune minute évaluée dans cette séance.</li>}</ul>
    <h4>Contrôles obligatoires <em>{ko.length ? `${ko.length} à lever` : "tous conformes"}</em></h4><ul className="conds">{(all ? block : ko).map((c: Any) => <Cond key={c.key} c={c} />)}</ul>
    <Btn sm kind="ghost" onClick={() => setAll(!all)}>{all ? "Masquer les contrôles conformes" : `Voir les ${block.length} contrôles`}</Btn>
    <Dl items={[["Budget disponible", usd(Math.max(0, d.budget.budget))], ["Budget par trade", usd(d.budget.per_trade)], ["Risque global restant", usd(d.budget.global_left)], ["Avant limite du jour", usd(d.budget.daily_left)], ["Version des réglages", d.config]]} />
    {d.last_transition && <p className="lt">{ny(d.last_transition.t, true)} · {frs(d.last_transition.msg)}</p>}</Panel>;
}

export function DecisionModal({ j, close }: { j: Any; close: () => void }) {
  const mode = use((s) => s.mode), [d] = useApi(`/decisions/${j.n}?mode=${mode}`);
  return <Modal title={`${j.inst ?? "Portefeuille"} · ${ny(j.t, true)} New York`} close={close} wide><p className="wl">{frs(j.msg)}</p>{d?.data?.conditions ? <ul className="conds two">{d.data.conditions.map((c: Any, i: number) => <Cond key={i} c={c} />)}</ul> : null}<div className="row"><Btn kind="on" onClick={() => { set({ focusT: j.t, ...(j.inst ? { inst: j.inst } : {}) }); go("marches"); close(); }}>Voir sur le graphique</Btn><Btn onClick={() => { close(); api("/replay", { mode, action: "seek", t: j.t - 5 * 60e6 }).then(() => set({ focusT: j.t })); go("marches"); }}>Rejouer 5 minutes avant</Btn></div></Modal>;
}

export function Positions() {
  const s = use((x) => x.s!);
  return <Table head={["Actif", "Sens", "Qté", "Prix moyen", "Stop", "Protégé", "Objectifs", "Durée", "Latent net", "Réalisé", "R", "Gestion"]} empty="Aucune position simulée." rows={s.positions.map((p) => ({ k: p.trade_id, c: [<b>{p.inst}</b>, <span className={p.side > 0 ? "up" : "dn"}>{p.side > 0 ? "Achat" : "Vente"}</span>, `${p.qty} / ${p.initial_qty}`, num(p.avg), num(p.stop), <span className={p.protected === p.qty ? "up" : "dn"}>{p.protected} / {p.qty}</span>, p.tps.map((t: Any) => `${num(t.price)} ×${t.qty}`).join(" · ") || "suivi seul", dur((s.now - p.opened) / 1e6), <Usd v={p.unrealized} />, <Usd v={p.realized} />, num(p.r), p.waiting ? <span className="am">Sortie en attente de prix fiable</span> : p.exiting ? "Sortie demandée" : `${EXIT[p.mode]}${p.label ? ` (${p.label})` : ""}${p.trail ? " · suivi actif" : ""}`] }))} />;
}
function Dock() {
  const [t, setT] = useSaved("dock", "journal"), s = use((x) => x.s!), J = use((x) => x.journal), [f, setF] = useState(""), [d, setD] = useState<Any>(null);
  const L = useMemo(() => J.filter((j) => !f || j.type === f).slice(-160).reverse(), [J, f]);
  return <Panel className="dock" pad={false} title={<Seg label="Panneau" v={t} set={setT} items={[["positions", `Positions (${s.positions.length})`], ["ordres", `Ordres (${s.orders.length})`], ["journal", "Journal"]]} />} right={<>{t === "journal" && <select aria-label="Filtrer le journal" value={f} onChange={(e) => setF(e.target.value)}><option value="">Tout</option><option value="SIGNAL">Signaux</option><option value="REFUS">Refus</option><option value="EXEC">Exécutions</option><option value="TRADE">Trades</option><option value="RISQUE">Risque</option><option value="MACRO">Macro</option></select>}<div className="eq"><span>Capital fictif</span><b>{usd(s.equity)}</b><span>Jour</span><Usd v={s.day_pnl} /><span>Limite</span><b>{usd(-s.risk.daily_limit, false, 0)}</b></div></>}>
    {t === "positions" ? <Positions /> : t === "ordres" ? <Table head={["Actif", "Rôle", "Type", "Sens", "Reste", "Prix", "État", "Expire"]} empty="Aucun ordre simulé en cours." rows={s.orders.map((o) => ({ k: o.order_id, c: [o.inst, o.role, o.type, o.side > 0 ? "Achat" : "Vente", `${o.rem} / ${o.qty}`, num(o.price), o.status, o.expires ? ny(o.expires, true) : "—"] }))} /> : <div className="jl">{L.length ? L.map((j) => <JRow key={j.n} j={j} open={setD} />) : <Empty>Le journal se remplit quand le scénario avance.</Empty>}</div>}
    {d && <DecisionModal j={d} close={() => setD(null)} />}</Panel>;
}

const LAY: [keyof ChartOpts, string][] = [["vwap", "VWAP"], ["bands", "Bandes"], ["profile", "Profil du jour"], ["prevProfile", "Profil veille"], ["levels", "Niveaux veille"], ["dev", "Niveaux jour"], ["comp", "Composite"], ["week", "VWAP semaine"], ["fills", "Exécutions"], ["macro", "Annonces"], ["div", "Divergences"], ["notes", "Repères"], ["cvd", "CVD"], ["rvol", "RVOL"], ["atr", "ATR"]];
export function Markets() {
  const inst = use((x) => x.inst), s = use((x) => x.s!), focus = use((x) => x.focusT), showGex = use((x) => x.showGex), mode = use((x) => x.mode);
  const [tf, setTf] = useSaved<number>("tf", 1), [o, setO] = useSaved<ChartOpts>("chart", DEF), [draw, setDraw] = useState(false), [notes, setNotes] = useSaved<Record<string, Any[]>>("notes", {}), [menu, setMenu] = useState(false);
  const d = useChart(inst, tf), I = s.insts[inst] as InstState | undefined, [gx] = useApi(showGex ? `/gex?mode=${mode}&inst=${inst}` : null, [Math.floor(s.now / 10e6)]), key = `${s.source.key ?? ""}-${inst}`;
  return <div className="mk"><div className="tiles">{INSTS.map((i) => <Tile key={i} i={i} />)}</div>
    <Panel className="cp" pad={false} title={<><b className="tk">{inst}</b> <span className="mut">{day(s.now)}</span></>} right={<><Seg label="Unité de temps" v={tf} set={setTf} items={[[1, "1 min"], [5, "5"], [15, "15"], [60, "60"]]} />
      <div className="pop"><Btn sm onClick={() => setMenu(!menu)} aria-expanded={menu}>Calques</Btn>{menu && <div className="menu">{LAY.map(([k, l]) => <label key={k}><input type="checkbox" checked={o[k]} onChange={(e) => setO({ ...o, [k]: e.target.checked })} />{l}</label>)}<label><input type="checkbox" checked={showGex} onChange={(e) => { set({ showGex: e.target.checked }); saveUi({ show_gex_levels: e.target.checked }); }} />Niveaux gamma (sans effet sur l'analyse)</label></div>}</div>
      <Btn sm kind={draw ? "on" : undefined} aria-pressed={draw} onClick={() => setDraw(!draw)} title="Cliquer sur le graphique pour poser un repère horizontal">Repère</Btn>{(notes[key]?.length ?? 0) > 0 && <Btn sm kind="ghost" onClick={() => setNotes({ ...notes, [key]: [] })}>Effacer les repères</Btn>}<Btn sm onClick={() => go("flux")}>Footprint</Btn>{focus && <Btn sm kind="ghost" onClick={() => set({ focusT: null })}>Quitter {ny(focus)}</Btn>}</>}>
      <Chart data={d} live={I?.live ?? null} last={I?.last ?? null} opts={o} gex={showGex && gx?.snapshot?.ok ? gx.snapshot : null} notes={notes[key]} drawing={draw} onNote={(p) => { setNotes({ ...notes, [key]: [...(notes[key] ?? []), { p, t: "Repère" }] }); setDraw(false); }} focus={focus} />
      {d?.approx && <div className="ov">Bougies seules : VWAP approché par HLC3, profil réparti, CVD et Footprint indisponibles.</div>}</Panel>
    <Why i={inst} /><Dock /></div>;
}
export { bot };
