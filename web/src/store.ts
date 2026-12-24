import { useSyncExternalStore, useEffect, useState, useCallback, useRef } from "react";
import { frs } from "./fmt";
/* eslint-disable @typescript-eslint/no-explicit-any */
export type Any = any;
export type Inst = "MES" | "MNQ" | "MGC";
export type Mode = "demo" | "replay" | "paper";
export const INSTS: Inst[] = ["MES", "MNQ", "MGC"];

export interface InstState { inst: Inst; name: string; contract: string; last: number | null; bid: number | null; ask: number | null; bid_size: number | null; ask_size: number | null; spread: number | null; change: number | null; change_pct: number | null; vwap: number | null; sigma: number | null; slope: number | null; level: { name: string; price: number; ticks: number } | null; d3: number | null; rvol: number | null; rvol_cum: number | null; atr1: number | null; atr5: number | null; cvd: number | null; coverage: number | null; feed: string; updated: number | null; quote_time: number | null; state: string; why: string; session: boolean; bars: number; live: number[] | null; tick: number; decimals: number; issues: Record<string, number>; macro: Any; auto_blocked: string | null; group: string; exposure: { side: number; qty: number; risk: number } | null }
export interface State { mode: Mode; mode_label: string; run: string; source: Any; badge: { text: string; kind: string }; fictive: boolean; title: string; now: number; t0: number; t1: number; day: string; playing: boolean; speed: number; bot: { running: boolean; paused: boolean; killed: boolean; policy: string; status: string }; equity: number; start_equity: number; day_pnl: number; realized: number; risk: Any; insts: Partial<Record<Inst, InstState>>; positions: Any[]; orders: Any[]; proposals: Any[]; journal_n: number; closed_n: number; config: string; prep: Any; error: string | null; incomplete: boolean; macro_known: boolean; advice: { key: string; label: string; value: Any }[]; horizons: Record<string, number> }
export interface Entry { n: number; t: number; type: string; inst: Inst | null; msg: string; data: Any; has_conditions: boolean }

/** Version navigateur : le moteur tourne dans la page. Fourni par navigateur/pont.js, absent de la version installée. */
export const NAV: { oublier: () => Promise<void> } | undefined = (window as Any).MACROFLOW_NAVIGATEUR;
type Store = { ask: { text: string; end: (ok: boolean) => void } | null; stopped: boolean;  mode: Mode; s: State | null; journal: Entry[]; link: "ok" | "off" | "wait"; inst: Inst; view: string; analysis: Any | null; analysing: boolean; gex: boolean; showGex: boolean; ainst: "all" | Inst; ahor: "5" | "30" | "both"; cross: number | null; toast: { id: number; text: string; kind: "ok" | "err" } | null; detail: { inst: Inst; h: number } | null; focusT: number | null; cal: boolean; rate: number; lat: Any; ui: Any; cfgRev: number; prep: Any };
let st: Store = { ask: null, stopped: false,  mode: "demo", s: null, journal: [], link: "wait", inst: "MES", view: location.hash.slice(2) || "marches", analysis: null, analysing: false, gex: false, showGex: false, ainst: "all", ahor: "both", cross: null, toast: null, detail: null, focusT: null, cal: false, rate: 50, lat: null, ui: null, cfgRev: 0, prep: null };
const L = new Set<() => void>();
export const get = () => st;
export const set = (p: Partial<Store>) => { st = { ...st, ...p }; L.forEach((f) => f()); };
export function use<T>(sel: (s: Store) => T): T {
  return useSyncExternalStore((f) => (L.add(f), () => L.delete(f)), () => sel(st));
}
export const go = (v: string) => { location.hash = `/${v}`; set({ view: v }); };
addEventListener("hashchange", () => set({ view: location.hash.slice(2) || "marches" }));
let tid = 0;
export const toast = (text: string, kind: "ok" | "err" = "ok") => { const id = ++tid; set({ toast: { id, text, kind } }); setTimeout(() => st.toast?.id === id && set({ toast: null }), kind === "err" ? 7000 : 3200); };

/** Calcul de plusieurs secondes : dit ce qui se passe s'il dure plus d'une demi-seconde. */
export async function busy<T>(text: string, p: Promise<T>): Promise<T> {
  const id = ++tid, t = setTimeout(() => set({ toast: { id, text, kind: "ok" } }), 500);
  try { return await p; } finally { clearTimeout(t); if (st.toast?.id === id) set({ toast: null }); }
}
export const RECALCUL = "Recalcul des séances de référence avec ce réglage…";
/** Confirmation dans l'interface. Fermer la fenêtre vaut refus. */
export const ask = (text: string) => new Promise<boolean>((ok) => set({ ask: { text, end: (r) => { set({ ask: null }); ok(r); } } }));

export class ApiError extends Error { constructor(m: string, public body: Any, public status: number) { super(m); } }
export async function api<T = Any>(path: string, body?: Any, method?: string): Promise<T> {
  const r = await fetch(path, body === undefined && !method ? {} : { method: method || "POST", headers: { ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }), "X-Request-Id": crypto.randomUUID() }, body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(j.error || (Array.isArray(j.detail) ? j.detail.map((d: Any) => d.msg).join(" ; ") : "Requête refusée"), j, r.status);
  return j;
}
export async function act<T>(f: () => Promise<T>, ok?: string): Promise<T | undefined> {
  try { const r = await f(); if (ok) toast(ok); return r; } catch (e) { toast((e as Error).message, "err"); return undefined; }
}
export function useApi<T = Any>(path: string | null, deps: Any[] = [], every = 0): [T | null, () => void, string | null] {
  const [d, setD] = useState<T | null>(null), [e, setE] = useState<string | null>(null), n = useRef(0);
  const load = useCallback(() => {
    if (!path) return;
    const k = ++n.current;
    api<T>(path).then((x) => k === n.current && (setD(x), setE(null))).catch((x) => k === n.current && setE(x.message));
  }, [path]);
  useEffect(() => { load(); if (!every) return; const i = setInterval(load, every); return () => clearInterval(i); }, [load, every, ...deps]);
  return [d, load, e];
}

/* --- Flux WebSocket : instantané puis différences ------------------------------------------- */
let ws: WebSocket | null = null, retry = 0, timer: Any = 0, gen = 0;
const samples: number[] = [], recvd: number[] = [];
let prepT: Any = 0;
/** Pendant une préparation à froid, l'avancement se lit sur un canal qui n'attend pas le moteur. */
const watchPrep = (mode: Mode, g: number) => { clearInterval(prepT); prepT = setInterval(() => { if (g !== gen || st.s) { clearInterval(prepT); set({ prep: null }); return; } api(`/prep?mode=${mode}`).then((x) => g === gen && !st.s && set({ prep: x })).catch(() => 0); }, 350); };
/** Retrouve la dernière analyse de la session affichée, par exemple après une actualisation de la page. */
async function lastAnalysis(run: string) {
  try { const [a] = await api(`/analyses?mode=${st.mode}&limit=1`); if (a && a.run === run && !st.analysis) { const r = await api(`/analyses/${a.id}?mode=${st.mode}`); if (st.s?.run === run && !st.analysis) set({ analysis: r }); } } catch { /* aucune analyse archivée */ }
}
let audio: AudioContext | null = null;
export const beep = () => { try { audio ??= new AudioContext(); const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime; o.frequency.value = 740; g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.12, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.35); o.connect(g).connect(audio.destination); o.start(t); o.stop(t + 0.4); } catch { /* son indisponible */ } };
const clock = { off: null as number | null, rtt: Infinity };
export function connect(mode = st.mode) {
  const g = ++gen;
  ws?.close(); clearInterval(timer);
  watchPrep(mode, g);
  set({ mode, link: "wait", ...(mode !== st.mode ? { s: null, journal: [], analysis: null, detail: null } : {}) });
  const w = (ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/stream?mode=${mode}`));
  w.onopen = () => {
    retry = 0; clock.off = null; clock.rtt = Infinity;
    w.send(JSON.stringify({ type: "rate", ms: st.rate }));
    const ping = () => w.readyState === 1 && w.send(JSON.stringify({ type: "ping", c0: Date.now() }));
    ping(); setTimeout(ping, 300);
    timer = setInterval(() => {
      ping();
      if (w.readyState === 1 && clock.off != null) {
        const x = samples.splice(0), y = recvd.splice(0);
        w.send(JSON.stringify({ type: "lat", rtt_ms: clock.rtt, offset_ms: clock.off, uncertainty_ms: clock.rtt / 2, samples: x.slice(0, 200), received: y.slice(0, 200), at: Date.now() }));
        if (x.length) { x.sort((a, b) => a - b); set({ lat: { p50: x[x.length >> 1], p95: x[Math.floor(x.length * 0.95)], rtt: clock.rtt, n: x.length } }); }
      }
    }, 3000);
  };
  w.onmessage = (ev) => {
    if (g !== gen) return;
    const m = JSON.parse(ev.data);
    if (m.ch === "pong") {
      const c1 = Date.now(), rtt = Math.max(0.5, c1 - m.c0);
      if (rtt <= clock.rtt || clock.off == null) { clock.rtt = rtt; clock.off = m.s1 - (m.c0 + rtt / 2); }
      return;
    }
    let s = st.s;
    const first = !s || m.ch === "snapshot" && s.run !== m.d.run;
    if (m.ch === "snapshot") s = m.d;
    else if (s) {
      const { insts, ...rest } = m.d;
      s = { ...s, ...rest };
      if (insts) { const I: Any = { ...s!.insts }; for (const k in insts) I[k] = { ...I[k], ...insts[k] }; s!.insts = I; }
    }
    const j = m.journal.length || m.journal_reset ? (m.journal_reset ? m.journal : [...st.journal, ...m.journal]).slice(-600) : st.journal;
    set({ s, journal: j, link: "ok", ...(first && st.analysis && st.analysis.run !== s?.run ? { analysis: null, detail: null } : {}) });
    if (first && s) lastAnalysis(s.run);
    if (!m.journal_reset) for (const x of m.journal) if (x.type === "ALERTE") { toast(frs(x.msg)); if (st.ui?.sound) beep(); }
    if (clock.off != null) {
      const ts = m.ts, r = Date.now() + clock.off - ts;
      if (r > -clock.rtt) recvd.push(Math.max(0, r));
      requestAnimationFrame(() => { const d = Date.now() + clock.off! - ts; if (d > -clock.rtt) samples.push(Math.max(0, d)); if (samples.length > 400) samples.shift(); if (recvd.length > 400) recvd.shift(); });
    }
  };
  w.onclose = () => { if (g !== gen) return; clearInterval(timer); set({ link: "off" }); setTimeout(() => g === gen && connect(st.mode), Math.min(8000, 400 * 2 ** retry++)); };
}
export const setRate = (ms: number) => { set({ rate: ms }); saveUi({ rate: ms }); ws?.readyState === 1 && ws.send(JSON.stringify({ type: "rate", ms })); };

/* --- Commandes -------------------------------------------------------------------------------- */
const ASK: Record<string, string> = { start: "Démarrer le bot en simulation continue ? Il placera des ordres simulés au rythme de l'horloge, même interface fermée.", resume: "Reprendre les entrées simulées en simulation continue ?", reconcile: "Réarmer le bot après l'arrêt d'urgence ? Vérifiez d'abord les positions et le journal.", policy: "Changer la politique du bot en simulation continue ?" };
/** Commande du bot. En simulation continue, réarmer ou démarrer demande une confirmation ; arrêter ou mettre en pause, jamais. */
export const bot = (a: string, extra: Any = {}) => act(async () => {
  if (st.mode === "paper" && ASK[a] && !(await ask(ASK[a]))) return null; const r = await api(`/bot/${a}`, { mode: st.mode, ...extra }); if (!r.ok) throw new Error(r.message); return r; });
export const replay = (action: string, extra: Any = {}) => act(async () => { const r = await api("/replay", { mode: st.mode, action, ...extra }); if (r.message) toast(r.message); return r; });
/** Active les réglages qu'un scénario étudie, puis le recharge. L'ancien profil reste dans la liste des versions. */
export const applyAdvice = () => act(async () => {
  const L = st.s!.advice, { active } = await api("/configs"), d = structuredClone(active.doc);
  for (const a of L) { d.global[a.key] = a.value; for (const i of INSTS) delete d.overrides?.[i]?.[a.key]; }
  d.name = `${d.name} + ${L.map((a) => a.label).join(", ")}`.slice(0, 60);
  await busy(RECALCUL, api("/configs", { doc: d, activate: true }));
  await api("/replay", { mode: st.mode, action: "reset" });
  set({ cfgRev: st.cfgRev + 1 });
}, "Réglage activé, scénario rechargé");
let aid = "";
/** Suit une analyse sur son canal dédié ; se rabat sur des lectures simples si ce canal est coupé. */
function follow(id: string, on: (a: Any) => void): Promise<void> {
  const done = (a: Any) => a.status !== "en cours" && (!a.include_gex || a.status === "annulée" || a.rows.every((r: Any) => r.gex_status !== "en attente"));
  return new Promise((ok, ko) => {
    let end = false;
    const poll = async () => { try { for (;;) { const a = await api(`/analyses/${id}`); on(a); if (done(a)) return ok(); await new Promise((r) => setTimeout(r, 60)); } } catch (e) { ko(e); } };
    const w = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/stream/analysis?id=${id}`);
    w.onmessage = (e) => { const a = JSON.parse(e.data); if (a.error) { end = true; return ko(new Error(a.error)); } on(a); if (done(a)) { end = true; ok(); } };
    w.onclose = () => { if (!end) { end = true; poll(); } };
  });
}
export async function analyse(only?: { insts: Inst[]; horizons: number[] }) {
  if (st.analysing || !st.s) return;
  set({ analysing: true });
  const body = { mode: st.mode, instruments: only?.insts ?? (st.ainst === "all" ? INSTS.filter((i) => st.s?.insts[i]) : [st.ainst]), horizons: only?.horizons ?? (st.ahor === "both" ? [5, 30] : [Number(st.ahor)]), include_gex: st.gex };
  const c0 = performance.now(), prev = st.analysis;
  try {
    const { id } = await api("/analyses", body);
    aid = id;
    await follow(id, (a) => {
      if (aid !== id) return;
      a.click_ms = performance.now() - c0;
      if (only && prev) { const k = (r: Any) => `${r.inst}${r.horizon}`, m = new Map(a.rows.map((r: Any) => [k(r), r])); a.rows = prev.rows.map((r: Any) => m.get(k(r)) ?? r); a.notes = { ...prev.notes, ...a.notes }; }
      set({ analysis: a });
    });
  } catch (e) { toast((e as Error).message, "err"); } finally { set({ analysing: false }); }
}
export const cancelAnalysis = () => st.analysis && api(`/analyses/${st.analysis.id}/cancel`, {});
export async function toggleGex(on: boolean) {
  set({ gex: on });
  api("/profile", { include_gex: on }).catch(() => 0);
  const a = st.analysis;
  if (!a) return;
  if (!on) set({ analysis: { ...a, include_gex: false, rows: a.rows.map((r: Any) => ({ ...r, gex: null, gex_status: "exclu", gex_used_in_model: false })) } });
  try {
    let r = await api(`/analyses/${a.id}/gex`, { include_gex: on });
    for (let i = 0; i < 60 && st.gex === on && on && r.rows.some((x: Any) => x.gex_status === "en attente"); i++) { await new Promise((q) => setTimeout(q, 60)); r = await api(`/analyses/${a.id}`); }
    if (st.gex === on && st.analysis?.id === a.id) set({ analysis: { ...r, click_ms: a.click_ms } });
  } catch { if (on) toast("Analyse trop ancienne : relancez « Analyser maintenant » pour la comparaison GEX", "err"); }
}
/** Arrête le serveur local : l'état est enregistré, la page l'annonce et cesse de se reconnecter. */
export const shutdown = () => act(async () => { await api("/shutdown", {}); gen++; clearInterval(timer); clearInterval(prepT); ws?.close(); set({ stopped: true }); });
export const saveUi = (p: Any) => { set({ ui: { ...st.ui, ...p } }); api("/profile", p).catch(() => 0); };
