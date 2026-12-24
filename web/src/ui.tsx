import { ReactNode, useEffect, useId, useRef, useState } from "react";
import { cls, num, sgn, usd, ny, SCN, Scn } from "./fmt";
import { Any, get, saveUi, use } from "./store";

export const Panel = ({ title, right, children, className, pad = true }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) => <section className={cls("panel", className)}>{(title || right) && <header><h2>{title}</h2><div className="hr">{right}</div></header>}<div className={cls("body", pad && "pad")}>{children}</div></section>;
export const Btn = ({ kind, sm, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { kind?: "main" | "danger" | "ghost" | "on"; sm?: boolean }) => <button type="button" {...p} className={cls("btn", kind, sm && "sm", p.className)} />;
export const Switch = ({ on, set, children, title }: { on: boolean; set: (b: boolean) => void; children: ReactNode; title?: string }) => <button type="button" role="switch" aria-checked={on} className="switch" title={title} onClick={() => set(!on)}><i /><span>{children}</span></button>;
export function Seg<T extends string | number>({ v, set, items, label }: { v: T; set: (v: T) => void; items: [T, ReactNode][]; label: string }) { return <div className="seg" role="group" aria-label={label}>{items.map(([k, t]) => <button type="button" key={k} aria-pressed={v === k} onClick={() => set(k)}>{t}</button>)}</div>; }
export const Chg = ({ v, d = 2, u = "" }: { v: number | null | undefined; d?: number; u?: string }) => <span className={v == null || v === 0 ? "" : v > 0 ? "up" : "dn"}>{sgn(v, d)}{v != null && u}</span>;
export const Usd = ({ v }: { v: number | null | undefined }) => <span className={!v ? "" : v > 0 ? "up" : "dn"}>{usd(v, true)}</span>;
export const Empty = ({ children }: { children: ReactNode }) => <div className="empty">{children}</div>;
const ARW: Record<string, string> = { hausse: "▲", baisse: "▼", range: "◆", haussier: "▲", baissier: "▼", latéral: "◆", neutre: "•", contradictoire: "⇄", indisponible: "—" };
export const Tone = ({ s, children }: { s: string; children?: ReactNode }) => <span className={cls("tone", ({ hausse: "up", haussier: "up", baisse: "dn", baissier: "dn", range: "rg", latéral: "rg", contradictoire: "am" } as Any)[s])}><b aria-hidden>{ARW[s]}</b> {children ?? s}</span>;

/** Trois barres graduées. Les scores portent /100, jamais %. */
export function Scores({ r, dense }: { r: Any; dense?: boolean }) {
  const p = r.probabilities, sc = r.scores;
  if (!sc && r.status === "bloqué") return <div className="nd"><span className="am">Actualisation impossible</span><small>{r.missing?.[0]}</small>{r.previous && <small>Dernier résultat, {ny(r.previous.t_ref)} : {(Object.keys(SCN) as Scn[]).map((k) => `${SCN[k]} ${r.previous.scores[k]}`).join(", ")} sur 100</small>}</div>;
  if (!sc) return <div className="nd">{r.status === "hors_seance" ? "Horizon hors séance" : r.status === "en attente" ? "En attente" : "Scores N/D"}<small>{r.missing?.[0] ?? r.text}</small></div>;
  return <div className={cls("scores", dense && "dense")}>{(Object.keys(SCN) as Scn[]).map((k) => { const v = p ? p.pct[k] : sc[k]; return <div key={k} className={cls("sc", k, r.dominant === k && !r.undecided && "best")}><span className="l"><b aria-hidden>{ARW[k]}</b>{SCN[k]}</span><span className="t" aria-hidden><i style={{ width: `${v}%` }} /></span><span className="v">{p ? `${num(v, 1)} %` : v}<small>{p ? "" : "/100"}</small></span></div>; })}</div>;
}
export const Lead = ({ r }: { r: Any }) => r.scores ? <span className="lead">{r.contradictory ? <Tone s="contradictoire">Contradictoire</Tone> : r.undecided ? <span className="tone am">Indécis</span> : <Tone s={r.dominant}>{SCN[r.dominant as Scn]}</Tone>}<em>{r.tie ? "ex æquo" : `+${r.gap_points} pts`}</em></span> : null;
export const GexTag = ({ r }: { r: Any }) => { const s = r.gex_status; return <span className={cls("tag", s === "intégré" ? "gx" : s === "informatif" ? "gi" : "")} title={r.gex_reason}>GEX {s}</span>; };

type Sv = string | number | null | undefined;
/** Tableau dense. Avec `s` (valeurs brutes par colonne), un clic sur un en-tête trie les lignes. */
export function Table({ head, rows, empty, onRow, cls: c, foot }: { head: ReactNode[]; rows: { k: string | number; c: ReactNode[]; cls?: string; s?: Sv[] }[]; empty?: string; onRow?: (k: Any) => void; cls?: string; foot?: ReactNode }) {
  const [o, setO] = useState<{ i: number; d: 1 | -1 } | null>(null), can = rows.some((r) => r.s);
  const L = !o || !can ? rows : [...rows].sort((a, b) => { const x = a.s?.[o.i], y = b.s?.[o.i]; if (x == null) return 1; if (y == null) return -1; return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "fr")) * o.d; });
  const hd = (i: number) => setO(!o || o.i !== i ? { i, d: -1 } : o.d === -1 ? { i, d: 1 } : null);
  return <div className={cls("tw", c)}><table><thead><tr>{head.map((h, i) => <th key={i} aria-sort={o?.i === i ? (o.d > 0 ? "ascending" : "descending") : undefined}>{can && h !== "" ? <button type="button" onClick={() => hd(i)}>{h}{o?.i === i ? (o.d > 0 ? " ▴" : " ▾") : ""}</button> : h}</th>)}</tr></thead><tbody>{L.map((r) => <tr key={r.k} className={cls(r.cls, onRow && "rowc")} tabIndex={onRow ? 0 : undefined} onClick={onRow && (() => onRow(r.k))} onKeyDown={onRow && ((e) => e.key === "Enter" && onRow(r.k))}>{r.c.map((x, i) => <td key={i}>{x}</td>)}</tr>)}</tbody></table>{!rows.length && <Empty>{empty ?? "Aucune ligne."}</Empty>}{foot}</div>;
}
export function Modal({ title, close, children, wide }: { title: string; close: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null), id = useId();
  useEffect(() => { const d = ref.current!; d.showModal(); return () => d.close(); }, []);
  return <dialog ref={ref} className={cls("modal", wide && "wide")} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); close(); }} onClick={(e) => e.target === ref.current && close()}><header><h2 id={id}>{title}</h2><Btn sm kind="ghost" onClick={close} aria-label="Fermer">Fermer</Btn></header><div className="mb">{children}</div></dialog>;
}
export const frs = (x: Any) => String(x).replace(/(\d)\.(\d)/g, "$1,$2").replace(">=", "≥").replace("<=", "≤");
/** Une condition du moteur : valeur reçue, seuil, et date de sa dernière transition. */
export const Cond = ({ c }: { c: Any }) => <li className={cls("cond", c.ok ? "ok" : "ko")} title={c.at ? `Mesuré à ${ny(c.at, true)} New York` : undefined}><b aria-label={c.ok ? "rempli" : "non rempli"}>{c.ok ? "✓" : "✕"}</b><div><span>{c.label}</span>{!c.ok && c.action && <small>{c.action}</small>}{c.since && <small className="sc2">{c.ok ? "rempli" : "non rempli"} depuis {ny(c.since)}</small>}</div><div className="cv"><span>{typeof c.value === "number" ? num(c.value, Number.isInteger(c.value) ? 0 : 3).replace(/0$/, "") : frs(c.value ?? "N/D")}</span><small>{frs(c.threshold)} {c.unit}</small></div></li>;
export const Dl = ({ items }: { items: [ReactNode, ReactNode, string?][] }) => <dl className="dl">{items.map(([a, b, t], i) => <div key={i} title={t}><dt>{a}</dt><dd>{b}</dd></div>)}</dl>;
export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) { return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>; }
export function useSaved<T>(key: string, def: T): [T, (v: T) => void] { const ui = use((s) => s.ui); const [v, setV] = useState<T>(ui?.[key] ?? def); return [v, (x) => { setV(x); if (get().ui) saveUi({ [key]: x }); }]; }
export const J_LABEL: Record<string, string> = { SIGNAL: "Signal", REFUS: "Refus", ORDRE: "Ordre", EXEC: "Exécution", TRADE: "Trade", ALERTE: "Alerte", ETAT: "État", RISQUE: "Risque", MACRO: "Macro", FLUX: "Flux" };
export const JRow = ({ j, open }: { j: Any; open?: (j: Any) => void }) => <button type="button" className={cls("jr", j.type)} onClick={() => open?.(j)}><time>{ny(j.t, true)}</time><b>{J_LABEL[j.type] ?? j.type}</b><i>{j.inst ?? "Tous"}</i><span>{frs(j.msg)}</span></button>;
export const download = (url: string) => { const a = document.createElement("a"); a.href = url; a.download = ""; document.body.append(a); a.click(); a.remove(); };

/** Saisie décimale française : la virgule et le point sont acceptés, le texte en cours n'est pas réécrit. */
export function NumIn({ v, on, ph, label }: { v: number | null | undefined; on: (n: number | null | undefined) => void; ph?: number; label?: string }) {
  const f = (x: Any) => (x == null ? "" : String(x).replace(".", ",")), [t, setT] = useState(f(v)), last = useRef(v);
  useEffect(() => { if (v !== last.current) { last.current = v; setT(f(v)); } }, [v]);
  return <input inputMode="decimal" aria-label={label} value={t} placeholder={ph === undefined ? "" : f(ph)} onChange={(e) => { const s = e.target.value; setT(s); const n = s.trim() === "" ? (ph === undefined ? null : undefined) : Number(s.replace(",", ".")); last.current = n as Any; on(n as Any); }} />;
}
