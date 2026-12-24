/** Graphique Canvas : toutes les valeurs viennent du moteur, le navigateur ne fait que les dessiner. */
import { useEffect, useRef, useState } from "react";
import { C, FONT, rgba } from "./theme";
import { Any, get, set, use } from "./store";
import { ny, num, sgn, dayTime, big } from "./fmt";

export interface ChartOpts { vwap: boolean; bands: boolean; profile: boolean; prevProfile: boolean; levels: boolean; dev: boolean; comp: boolean; week: boolean; fills: boolean; macro: boolean; div: boolean; cvd: boolean; rvol: boolean; atr: boolean; notes: boolean }
export const DEF: ChartOpts = { vwap: true, bands: true, profile: true, prevProfile: false, levels: true, dev: false, comp: false, week: false, fills: true, macro: true, div: true, cvd: true, rvol: true, atr: true, notes: true };
const AX = 66, TOP = 8, BOT = 20;
const nice = (r: number, n: number) => { const p = 10 ** Math.floor(Math.log10(r / n || 1)), f = r / n / p; return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p; };

class View {
  w = 0; h = 0; bar = 7; off = 0; follow = true; mx = -1; my = -1; drag: null | { x: number; o: number } = null; dirty = true;
  zoomY = 1; panY = 0; dragY: null | { y: number; z: number } = null;
  d: Any = null; live: number[] | null = null; o: ChartOpts = DEF; last: number | null = null; gex: Any = null; notes: Any[] = []; drawing = false; focus: number | null = null; key = "";
  constructor(public cv: HTMLCanvasElement, public onNote: (p: number, t: number) => void) {}
  rows(): number[][] {
    if (!this.d) return [];
    const R = this.d.rows as number[][], l = this.live;
    if (!l || !R.length) return R;
    const step = this.d.tf * 60e6, a = R[R.length - 1];
    if (l[0] >= a[0] + step || this.d.tf === 1) return l[0] > a[0] ? [...R, [l[0], l[1], l[2], l[3], l[4], l[5]] as number[]] : R;
    return R;
  }
  draw() {
    const g = this.cv.getContext("2d")!, dpr = devicePixelRatio || 1, { w, h, o, d } = this;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = C.panel; g.fillRect(0, 0, w, h);
    const R = this.rows();
    if (!d || !R.length) { g.fillStyle = C.dim; g.font = `13px ${FONT}`; g.fillText("Aucune barre close pour l'instant.", 16, 28); return; }
    const subs = [o.cvd && "cvd", o.rvol && "rvol", o.atr && "atr"].filter(Boolean) as string[];
    const sh = subs.length ? Math.min(84, Math.max(44, (h - BOT) * 0.17)) : 0, ph = h - BOT - sh * subs.length, pw = w - AX;
    const vis = Math.max(4, Math.floor((pw - 40) / this.bar));
    if (this.follow) this.off = R.length;
    this.off = Math.max(Math.min(vis * 0.3, R.length), Math.min(this.off, R.length + vis * 0.6));
    const end = Math.ceil(this.off), beg = Math.max(0, Math.floor(this.off - vis - 1));
    const X = (i: number) => pw - 40 - (this.off - i - 0.5) * this.bar;
    const S = R.slice(beg, end);
    if (!S.length) return;
    let lo = Infinity, hi = -Infinity;
    for (const r of S) { if (r[3] < lo) lo = r[3]; if (r[2] > hi) hi = r[2]; if (o.vwap && r[6] != null) { lo = Math.min(lo, r[6]); hi = Math.max(hi, r[6]); } }
    const c0 = (lo + hi) / 2, rg = Math.max(hi - lo, d.tick * 12) * 1.14 / this.zoomY;
    lo = c0 - rg / 2 + this.panY * rg; hi = c0 + rg / 2 + this.panY * rg;
    const Y = (p: number) => TOP + (1 - (p - lo) / (hi - lo)) * (ph - TOP - 6);
    const P = (y: number) => lo + (1 - (y - TOP) / (ph - TOP - 6)) * (hi - lo);
    g.font = `11px ${FONT}`; g.textBaseline = "middle"; g.lineWidth = 1;
    // grille
    const st = nice(hi - lo, Math.max(3, ph / 46));
    g.strokeStyle = C.grid; g.fillStyle = C.dim; g.textAlign = "left";
    for (let p = Math.ceil(lo / st) * st; p <= hi; p += st) { const y = Math.round(Y(p)) + 0.5; g.beginPath(); g.moveTo(0, y); g.lineTo(pw, y); g.stroke(); g.fillText(num(p, d.decimals), pw + 6, y); }
    const every = [5, 10, 15, 30, 60, 120, 240, 390, 780].map((m) => m / d.tf).find((k) => k >= 1 && k * this.bar > 62) ?? 390;
    g.textAlign = "center";
    for (let i = beg; i < end; i++) {
      const m = Math.round(R[i][0] / 60e6), nd = i > 0 && R[i][0] - R[i - 1][0] > 4 * 3600e6;
      if (nd) { const x = Math.round(X(i) - this.bar / 2) + 0.5; g.strokeStyle = rgba(C.mute, 0.35); g.setLineDash([2, 3]); g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h - BOT); g.stroke(); g.setLineDash([]); }
      if (m % (every * d.tf) < d.tf) { const x = X(i); g.strokeStyle = C.grid; g.beginPath(); g.moveTo(Math.round(x) + 0.5, 0); g.lineTo(Math.round(x) + 0.5, h - BOT); g.stroke(); g.fillStyle = C.dim; g.fillText(ny(R[i][0]), x, h - BOT / 2); }
    }
    g.save(); g.beginPath(); g.rect(0, 0, pw, ph); g.clip();
    // profil horizontal, ancré à droite
    const prof = (P0: number[][], col: string, L: Any, width: number, right: number) => {
      const mx = Math.max(...P0.map((x) => x[1])), rh = Math.max(1, Y(0) - Y(d.row) - (Y(0) - Y(d.row) > 3 ? 1 : 0));
      for (const [p, v] of P0) { const y = Y(p + d.row - d.tick / 2); if (y > ph || y < -rh) continue; const l = (v / mx) * width; const inside = L && p >= L.val - 1e-6 && p <= L.vah + 1e-6, poc = L && Math.abs(p - L.poc_lo) < 1e-6; g.fillStyle = rgba(col, poc ? 0.75 : inside ? 0.34 : 0.17); g.fillRect(right - l, y, l, rh); }
    };
    if (o.prevProfile && d.profile_prev.length) prof(d.profile_prev, C.prev, d.levels.prev, pw * 0.12, pw - (o.profile ? pw * 0.17 : 0));
    if (o.profile && d.profile.length) prof(d.profile, C.vwap, d.levels.dev, pw * 0.16, pw);
    // bandes puis VWAP
    const line = (f: (r: number[]) => number | null, col: string, lw = 1, dash: number[] = []) => { g.strokeStyle = col; g.lineWidth = lw; g.setLineDash(dash); g.beginPath(); let on = false; for (let i = beg; i < end; i++) { const v = f(R[i]); if (v == null || (i > beg && R[i][0] - R[i - 1][0] > 4 * 3600e6)) { on = false; if (v == null) continue; } const x = X(i), y = Y(v); on ? g.lineTo(x, y) : g.moveTo(x, y); on = true; } g.stroke(); g.setLineDash([]); g.lineWidth = 1; };
    if (o.bands) d.bands.forEach((k: number, i: number) => { for (const s of [1, -1]) line((r) => (r[6] == null || r[7] == null ? null : r[6] + s * k * r[7]), rgba(C.vwap, 0.5 - i * 0.13), 1, i ? [3, 3] : []); });
    // chandeliers
    const bw = Math.max(1, Math.floor(this.bar * 0.68)) | 1;
    for (let i = beg; i < end; i++) {
      const r = R[i], x = Math.round(X(i)), up = r[4] >= r[1], col = r[17] ? C.dim : up ? C.up : C.dn, liveBar = i === R.length - 1 && r.length < 8;
      g.strokeStyle = col; g.fillStyle = col; g.globalAlpha = liveBar ? 0.65 : 1;
      g.beginPath(); g.moveTo(x + 0.5, Y(r[2])); g.lineTo(x + 0.5, Y(r[3])); g.stroke();
      const a = Y(Math.max(r[1], r[4])), b = Y(Math.min(r[1], r[4]));
      if (up && this.bar > 5) { g.fillStyle = C.panel; g.fillRect(x - (bw >> 1), a, bw, Math.max(1, b - a)); g.strokeRect(x - (bw >> 1) + 0.5, Math.round(a) + 0.5, bw - 1, Math.max(1, Math.round(b - a) - 1)); } else g.fillRect(x - (bw >> 1), a, bw, Math.max(1, b - a));
      g.globalAlpha = 1;
      if (r[15] || r[16]) { g.strokeStyle = C.amber; g.lineWidth = 1.5; g.beginPath(); const s = r[15] || r[16]; g.arc(x, s > 0 ? Y(r[3]) + 9 : Y(r[2]) - 9, 4, 0, 7); g.stroke(); if (r[16]) { g.fillStyle = C.amber; g.fill(); } g.lineWidth = 1; }
      else if (r[14] && this.bar > 3) { g.fillStyle = r[14] > 0 ? C.up : C.dn; const y = r[14] > 0 ? Y(r[3]) + 7 : Y(r[2]) - 7; g.beginPath(); g.rect(x - 2, y - 2, 4, 4); g.fill(); }
    }
    if (o.vwap) line((r) => r[6] ?? null, C.vwap, 2);
    // niveaux horizontaux
    const tags: { y: number; t: string; c: string; p: number }[] = [];
    const hl = (p: Any, t: string, c: string, dash: number[] = [], lw = 1) => { if (p == null || p < lo || p > hi) return; const y = Math.round(Y(p)) + 0.5; g.strokeStyle = rgba(c, 0.8); g.lineWidth = lw; g.setLineDash(dash); g.beginPath(); g.moveTo(0, y); g.lineTo(pw, y); g.stroke(); g.setLineDash([]); g.lineWidth = 1; tags.push({ y, t, c, p }); };
    const L = d.levels;
    if (o.levels && L.prev) { hl(L.prev.vah, "VAH veille", C.prev, [6, 4]); hl(L.prev.poc, "POC veille", C.prev); hl(L.prev.val, "VAL veille", C.prev, [6, 4]); }
    if (o.dev && L.dev) { hl(L.dev.vah, "VAH jour", C.vwap, [2, 3]); hl(L.dev.poc, "POC jour", C.vwap, [2, 3]); hl(L.dev.val, "VAL jour", C.vwap, [2, 3]); }
    if (o.comp && L.comp) { hl(L.comp.vah, "VAH 5 s.", C.amber, [1, 4]); hl(L.comp.poc, "POC 5 s.", C.amber, [1, 4]); hl(L.comp.val, "VAL 5 s.", C.amber, [1, 4]); }
    if (o.week) hl(d.week_vwap, "VWAP semaine", C.vwap, [8, 4]);
    if (this.gex) { const s = this.gex; for (const x of s.call_wall ?? []) hl(x.strike, "Call Wall", C.gex, [4, 3]); for (const x of s.put_wall ?? []) hl(x.strike, "Put Wall", C.gex, [4, 3]); hl(s.flip?.nearest, "Gamma Flip", C.gex); }
    for (const x of this.d.nodes?.hvn ?? []) hl(x, "HVN", C.dim, [1, 3]);
    for (const x of this.d.nodes?.lvn ?? []) hl(x, "LVN", C.dim, [1, 5]);
    if (o.notes) for (const n of this.notes) hl(n.p, n.t || "Repère", C.amber, [], 1);
    const T0 = R[beg][0], ix = (t: number) => { let a = 0, b = R.length - 1; while (a < b) { const m = (a + b + 1) >> 1; R[m][0] <= t ? (a = m) : (b = m - 1); } return a + Math.min(1, Math.max(0, (t - R[a][0]) / (d.tf * 60e6))) - 0.5; };
    for (const a of d.anchors) { g.strokeStyle = C.amber; g.beginPath(); a.line.forEach(([t, v]: number[], i: number) => { const x = X(ix(t)), y = Y(v); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }
    if (o.macro) for (const m of d.macro) {
      // heure prévue : tirets et triangle creux. Réception réelle : trait plein et triangle plein.
      for (const got of [false, true]) {
        const t = got ? m.recv : m.t; if (!t || t < T0 || t > R[R.length - 1][0] + d.tf * 60e6) continue;
        const x = Math.round(X(ix(t))) + 0.5; g.strokeStyle = rgba(C.amber, got ? 0.85 : 0.6); g.setLineDash(got ? [] : [4, 4]); g.beginPath(); g.moveTo(x, 0); g.lineTo(x, ph); g.stroke(); g.setLineDash([]);
        g.beginPath(); g.moveTo(x - 5, 1); g.lineTo(x + 5, 1); g.lineTo(x, 9); g.closePath(); g.strokeStyle = C.amber; g.fillStyle = got ? C.amber : C.bg; g.fill(); g.stroke();
        g.fillStyle = C.amber; g.textAlign = "left"; g.fillText(got ? `${m.title}, reçu ${ny(t, true)}` : `${m.recv ? "" : `${m.title}, `}prévu ${ny(t)}`, x + 6, ph - (got || !m.recv ? 10 : 23));
      }
    }
    if (o.div) for (const v of d.divergences) { if (v.to < T0) continue; g.strokeStyle = v.sens === "haussière" ? C.up : C.dn; g.setLineDash([2, 2]); g.beginPath(); g.moveTo(X(ix(v.from) + 0.5), Y(v.p1)); g.lineTo(X(ix(v.to) + 0.5), Y(v.p2)); g.stroke(); g.setLineDash([]); }
    // positions ouvertes : entrée, stop, objectifs
    const s0 = get().s;
    for (const p of s0?.positions ?? []) if (p.inst === d.inst) { hl(p.avg, `Entrée ${p.side > 0 ? "+" : "−"}${p.qty}`, C.text); hl(p.stop, "Stop", C.dn, [], 1.5); for (const t of p.tps) hl(t.price, `${t.role.toUpperCase()} ×${t.qty}`, C.up, [5, 3]); }
    for (const p of s0?.orders ?? []) if (p.inst === d.inst && p.role === "entry") hl(p.price, `Stop d'entrée ×${p.rem}`, C.amber, [3, 3]);
    if (o.fills) for (const f of d.fills) {
      if (f.t < T0) continue; const x = X(ix(f.t)), y = Y(f.price), up = f.side > 0;
      g.fillStyle = f.kind === "entry" ? (up ? C.up : C.dn) : C.text; g.strokeStyle = C.bg; g.lineWidth = 1.5; g.beginPath(); g.moveTo(x, y); g.lineTo(x - 6, y + (up ? 10 : -10)); g.lineTo(x + 6, y + (up ? 10 : -10)); g.closePath(); g.fill(); g.stroke(); g.lineWidth = 1;
    }
    if (this.focus) { const x = X(ix(this.focus)); g.fillStyle = rgba(C.amber, 0.12); g.fillRect(x - this.bar, 0, this.bar * 2, ph); }
    g.restore();
    // étiquettes de niveaux sans chevauchement
    tags.sort((a, b) => a.y - b.y); let py = -99; g.font = `10.5px ${FONT}`; g.textAlign = "left";
    for (const t of tags) { const y = Math.max(t.y, py + 13); if (y > ph - 4) break; py = y; const tw = g.measureText(t.t).width + 8; g.fillStyle = rgba(C.bg, 0.86); g.fillRect(4, y - 6.5, tw, 13); g.fillStyle = t.c; g.fillText(t.t, 8, y + 0.5); }
    // dernier prix
    g.font = `600 11.5px ${FONT}`;
    const tag = (y: number, t: string, bg: string, fg: string) => { g.fillStyle = bg; g.fillRect(pw + 1, y - 9, AX - 2, 18); g.fillStyle = fg; g.textAlign = "left"; g.fillText(t, pw + 6, y + 0.5); };
    const lr = R[R.length - 1], lp = this.last ?? lr[4];
    if (lp >= lo && lp <= hi) { const y = Y(lp); g.strokeStyle = rgba(C.text, 0.4); g.setLineDash([1, 3]); g.beginPath(); g.moveTo(0, y); g.lineTo(pw, y); g.stroke(); g.setLineDash([]); tag(y, num(lp, d.decimals), C.text, C.bg); }
    const vw = [...R].reverse().find((r) => r[6] != null)?.[6];
    if (o.vwap && vw && vw > lo && vw < hi && Math.abs(Y(vw) - Y(lp)) > 17) tag(Y(vw), num(vw, d.decimals), C.vwap, C.bg);
    // panneaux inférieurs
    subs.forEach((k, n) => {
      const y0 = ph + n * sh, col = k === "cvd" ? 8 : k === "rvol" ? 11 : 12;
      g.save(); g.beginPath(); g.rect(0, y0, w, sh); g.clip(); g.strokeStyle = C.line; g.beginPath(); g.moveTo(0, y0 + 0.5); g.lineTo(w, y0 + 0.5); g.stroke();
      const V = S.map((r) => r[col]).filter((v) => v != null) as number[];
      g.font = `10.5px ${FONT}`; g.textAlign = "left"; g.fillStyle = C.mute;
      if (!V.length) { g.fillText(`${k.toUpperCase()} : N/D`, 8, y0 + 11); g.restore(); return; }
      let a = Math.min(...V), b = Math.max(...V);
      if (k === "cvd") for (const r of S) { if (r[18] != null) b = Math.max(b, r[18]); if (r[19] != null) a = Math.min(a, r[19]); }
      if (k === "rvol") { a = 0; b = Math.max(b, 1.6); } if (a === b) { a -= 1; b += 1; }
      const YS = (v: number) => y0 + sh - 5 - ((v - a) / (b - a)) * (sh - 22);
      if (k === "cvd") for (let i = beg; i < end; i++) {                       // chandeliers CVD : ouverture = CVD - delta, mèches = extrêmes intra-barre
        const c = R[i][8], dl = R[i][9]; if (c == null || dl == null) continue;
        const x = Math.round(X(i)), op = c - dl; g.strokeStyle = g.fillStyle = dl >= 0 ? C.up : C.dn;
        g.beginPath(); g.moveTo(x + 0.5, YS(R[i][18] ?? Math.max(op, c))); g.lineTo(x + 0.5, YS(R[i][19] ?? Math.min(op, c))); g.stroke();
        const t = Math.min(YS(op), YS(c)); g.fillRect(x - (bw >> 1), t, bw, Math.max(1, Math.abs(YS(op) - YS(c))));
      }
      if (k === "rvol") { for (let i = beg; i < end; i++) { const v = R[i][10]; if (v == null) continue; const y = Math.max(y0 + 15, YS(Math.min(v, b))); g.fillStyle = rgba(v >= 1 ? C.amber : C.dim, 0.5); g.fillRect(X(i) - bw / 2, y, bw, y0 + sh - 5 - y); } g.strokeStyle = rgba(C.mute, 0.5); g.setLineDash([3, 3]); g.beginPath(); g.moveTo(0, YS(1)); g.lineTo(pw, YS(1)); g.stroke(); g.setLineDash([]); }
      if (k !== "cvd") {
        g.strokeStyle = k === "rvol" ? C.amber : C.mute; g.lineWidth = 1.4; g.beginPath(); let on = false;
        for (let i = beg; i < end; i++) { const v = R[i][col]; if (v == null || (i > beg && R[i][0] - R[i - 1][0] > 4 * 3600e6)) { on = false; if (v == null) continue; } on ? g.lineTo(X(i), YS(v)) : g.moveTo(X(i), YS(v)); on = true; }
        g.stroke(); g.lineWidth = 1;
      }
      const hr = this.hover(R, X), r = hr != null ? R[hr] : S[S.length - 1].length > 8 ? S[S.length - 1] : S[S.length - 2] ?? S[S.length - 1];
      g.fillStyle = C.mute; g.fillText(k === "cvd" ? `CVD ${big(r[8])}   delta ${sgn(r[9], 0)}   D3 ${sgn(r[13], 3)}   volume classé ${r[20] == null ? "N/D" : `${num(r[20], 0)} %`}` : k === "rvol" ? `RVOL barre ${num(r[10])}   cumulé ${num(r[11])}` : `ATR ${d.tf} min ${num(r[12])} points`, 8, y0 + 10);
      g.fillStyle = C.dim; g.fillText(k === "cvd" ? big(b) : num(b, 2), pw + 6, y0 + 14); g.fillText(k === "cvd" ? big(a) : num(a, 2), pw + 6, y0 + sh - 7);
      g.restore();
    });
    // curseur
    const hi_ = this.hover(R, X);
    if (hi_ != null) {
      const x = Math.round(X(hi_)) + 0.5, r = R[hi_];
      g.strokeStyle = rgba(C.text, 0.45); g.setLineDash([3, 3]); g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h - BOT); if (this.mx >= 0 && this.my < ph) { g.moveTo(0, this.my + 0.5); g.lineTo(pw, this.my + 0.5); } g.stroke(); g.setLineDash([]);
      if (this.mx >= 0 && this.my < ph) { g.font = `600 11.5px ${FONT}`; tag(this.my, num(Math.round(P(this.my) / d.tick) * d.tick, d.decimals), C.raise, C.text); }
      g.font = `11px ${FONT}`; const tt = dayTime(r[0]), tw = g.measureText(tt).width + 12; g.fillStyle = C.raise; g.fillRect(x - tw / 2, h - BOT, tw, BOT); g.fillStyle = C.text; g.textAlign = "center"; g.fillText(tt, x, h - BOT / 2);
      const s = pw < 520 ? `C ${num(r[4], d.decimals)}  VWAP ${num(r[6], d.decimals)}` : `O ${num(r[1], d.decimals)}  H ${num(r[2], d.decimals)}  B ${num(r[3], d.decimals)}  C ${num(r[4], d.decimals)}  Vol ${big(r[5])}  VWAP ${num(r[6], d.decimals)}`;
      g.textAlign = "right"; const say = (q: string, y: number) => { const sw = g.measureText(q).width; g.fillStyle = rgba(C.bg, 0.85); g.fillRect(pw - sw - 16, y, sw + 12, 17); g.fillStyle = C.text; g.fillText(q, pw - 10, y + 9); };
      say(s, 4);
      if (o.profile && d.profile.length && this.mx >= 0 && this.my < ph) {                 // volume échangé à ce prix et part de la séance
        const p = P(this.my), q = d.profile.find((z: number[]) => p >= z[0] - d.tick / 2 && p < z[0] + d.row - d.tick / 2); let tot = 0; for (const z of d.profile) tot += z[1];
        say(q ? `Volume ${d.row > d.tick ? `de ${num(q[0], d.decimals)} à ${num(q[0] + d.row - d.tick, d.decimals)}` : `à ${num(q[0], d.decimals)}`} : ${num(q[1], 0)}, ${num((100 * q[1]) / tot, 1)} % de la séance` : "Aucun volume échangé à ce prix", 22);
      }
    }
    g.strokeStyle = C.line; g.beginPath(); g.moveTo(pw + 0.5, 0); g.lineTo(pw + 0.5, h); g.stroke();
    this.X = X; this.P = P; this.R = R; this.ph = ph; this.pw = pw;
  }
  X: (i: number) => number = () => 0; P: (y: number) => number = () => 0; R: number[][] = []; ph = 0; pw = 0;
  hover(R: number[][], X: (i: number) => number): number | null {
    if (this.mx >= 0 && !this.drag) { const i = Math.round(R.length - 1 - (X(R.length - 1) - this.mx) / this.bar); return i >= 0 && i < R.length ? i : null; }
    const t = get().cross; if (t == null || t < R[0][0]) return null;
    let a = 0, b = R.length - 1; while (a < b) { const m = (a + b + 1) >> 1; R[m][0] <= t ? (a = m) : (b = m - 1); } return a;
  }
}

export function Chart({ data, live, last, opts, gex, notes, onNote, drawing, focus }: { data: Any; live: number[] | null; last: number | null; opts: ChartOpts; gex?: Any; notes?: Any[]; onNote?: (p: number, t: number) => void; drawing?: boolean; focus?: number | null }) {
  const cv = useRef<HTMLCanvasElement>(null), v = useRef<View>(null), [away, setAway] = useState(false);
  const nr = useRef(onNote); nr.current = onNote;
  const cross = use((s) => s.cross), pos = use((s) => s.s?.positions), ord = use((s) => s.s?.orders);
  useEffect(() => {
    const c = cv.current!, V = (v.current = new View(c, (p, t) => nr.current?.(p, t)));
    let raf = 0;
    const loop = () => { if (V.dirty) { V.dirty = false; V.draw(); } raf = requestAnimationFrame(loop); };
    const ro = new ResizeObserver(() => { const r = c.parentElement!.getBoundingClientRect(), k = devicePixelRatio || 1; V.w = r.width; V.h = r.height; c.width = r.width * k; c.height = r.height * k; c.style.width = `${r.width}px`; c.style.height = `${r.height}px`; V.dirty = true; });
    ro.observe(c.parentElement!); loop();
    const xy = (e: PointerEvent) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    const upd = () => { setAway(!V.follow || V.zoomY !== 1 || V.panY !== 0); V.dirty = true; };
    const mv = (e: PointerEvent) => { const [x, y] = xy(e); V.mx = x < V.pw ? x : -1; V.my = y; if (V.drag) { V.follow = false; V.off = V.drag.o - (x - V.drag.x) / V.bar; if (V.off >= V.R.length) V.follow = true; upd(); } else if (V.dragY) { V.zoomY = Math.max(0.2, Math.min(12, V.dragY.z * Math.exp((V.dragY.y - y) / 160))); upd(); } else { const i = V.R.length ? V.hover(V.R, V.X) : null; set({ cross: i != null ? V.R[i][0] : null }); } V.dirty = true; };
    const dn = (e: PointerEvent) => { const [x, y] = xy(e); c.setPointerCapture(e.pointerId); if (V.drawing && y < V.ph) { V.onNote(Math.round(V.P(y) / V.d.tick) * V.d.tick, 0); return; } if (x > V.pw) V.dragY = { y, z: V.zoomY }; else V.drag = { x, o: V.off }; };
    const up = () => { V.drag = V.dragY = null; };
    const lv = () => { V.mx = -1; set({ cross: null }); V.dirty = true; };
    const wh = (e: WheelEvent) => { e.preventDefault(); if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) { V.off += (e.deltaX || e.deltaY) / V.bar / 2; V.follow = V.off >= V.R.length; } else { const f = Math.exp(-e.deltaY / 500), nb = Math.max(1.2, Math.min(40, V.bar * f)); if (!V.follow && V.mx >= 0) { const k = V.pw - 40 - V.mx; V.off -= k / V.bar - k / nb; } V.bar = nb; } upd(); };
    const db = () => { V.follow = true; V.zoomY = 1; V.panY = 0; upd(); };
    c.addEventListener("pointermove", mv); c.addEventListener("pointerdown", dn); c.addEventListener("pointerup", up); c.addEventListener("pointerleave", lv); c.addEventListener("wheel", wh, { passive: false }); c.addEventListener("dblclick", db);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); };
  }, []);
  useEffect(() => { const V = v.current!; const k = data ? `${data.inst}${data.tf}` : ""; if (k !== V.key) { V.key = k; V.follow = true; V.zoomY = 1; V.panY = 0; setAway(false); } Object.assign(V, { d: data, live: data && live && data.inst ? live : null, last, o: opts, gex, notes: notes ?? [], drawing: !!drawing }); if (focus !== V.focus) { V.focus = focus ?? null; if (focus && data) { const i = data.rows.findIndex((r: number[]) => r[0] > focus); if (i > 0) { V.off = i + 20; V.follow = i + 20 >= data.rows.length; } } } V.dirty = true; }, [data, live, last, opts, gex, notes, drawing, focus]);
  useEffect(() => { if (v.current) v.current.dirty = true; }, [cross, pos, ord]);
  return <div className={`chart${drawing ? " draw" : ""}`}><canvas ref={cv} role="img" aria-label={data ? `Graphique ${data.inst} ${data.tf} minutes avec VWAP et profil de volume` : "Graphique"} />
    {away && <button className="btn sm back" onClick={() => { const V = v.current!; V.follow = true; V.zoomY = 1; V.panY = 0; V.dirty = true; setAway(false); }}>Dernière bougie</button>}</div>;
}

/** Courbes simples : séries [[x, y]], survol avec valeurs. */
export function Lines({ series, height = 200, x = (v: number) => String(v), y = (v: number) => num(v), zero, marks, step, legend = true }: { series: { name: string; color: string; data: [number, number][]; axis?: 1 | 2 }[]; height?: number; x?: (v: number) => string; y?: (v: number, i: number) => string; zero?: boolean; marks?: { x: number; t: string }[]; step?: boolean; legend?: boolean }) {
  const cv = useRef<HTMLCanvasElement>(null), [m, setM] = useState<number | null>(null), box = useRef<HTMLDivElement>(null), [w, setW] = useState(600);
  useEffect(() => { const r = new ResizeObserver(([e]) => setW(e.contentRect.width)); r.observe(box.current!); return () => r.disconnect(); }, []);
  useEffect(() => {
    const c = cv.current!, k = devicePixelRatio || 1; c.width = w * k; c.height = height * k;
    const g = c.getContext("2d")!; g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, height);
    const S = series.filter((s) => s.data.length); if (!S.length) return;
    const two = S.some((s) => s.axis === 2), pl = 6, pr = 58, pw = w - pl - pr - (two ? 50 : 0), ph = height - 24;
    let a = Infinity, b = -Infinity; for (const s of S) { a = Math.min(a, s.data[0][0]); b = Math.max(b, s.data[s.data.length - 1][0]); } if (a === b) b = a + 1;
    const X = (v: number) => pl + ((v - a) / (b - a)) * pw;
    const rng = (ax: number) => { let l = Infinity, h = -Infinity; for (const s of S) if ((s.axis ?? 1) === ax) for (const [, v] of s.data) { if (v < l) l = v; if (v > h) h = v; } if (zero && ax === 1) { l = Math.min(l, 0); h = Math.max(h, 0); } if (l === h) { l -= 1; h += 1; } const p = (h - l) * 0.07; return [l - p, h + p]; };
    const r1 = rng(1), r2 = two ? rng(2) : r1, Y = (v: number, ax = 1) => { const [l, h] = ax === 2 ? r2 : r1; return 8 + (1 - (v - l) / (h - l)) * (ph - 12); };
    g.font = `11px ${FONT}`; g.textBaseline = "middle"; g.strokeStyle = C.line; g.fillStyle = C.dim;
    const st = nice(r1[1] - r1[0], 4); for (let v = Math.ceil(r1[0] / st) * st; v <= r1[1]; v += st) { const yy = Math.round(Y(v)) + 0.5; g.globalAlpha = Math.abs(v) < 1e-9 ? 1 : 0.55; g.beginPath(); g.moveTo(pl, yy); g.lineTo(pl + pw, yy); g.stroke(); g.globalAlpha = 1; g.textAlign = "left"; g.fillText(y(v, 0), pl + pw + 6, yy); }
    if (two) { const s2 = nice(r2[1] - r2[0], 4); for (let v = Math.ceil(r2[0] / s2) * s2; v <= r2[1]; v += s2) g.fillText(num(v, 2), pl + pw + 56, Y(v, 2)); }
    g.textAlign = "center"; const n = Math.max(2, Math.floor(pw / 110)); for (let i = 0; i <= n; i++) { const v = a + ((b - a) * i) / n; g.textAlign = i === 0 ? "left" : i === n ? "right" : "center"; g.fillText(x(v), X(v), height - 9); }
    for (const q of marks ?? []) if (q.x >= a && q.x <= b) { g.strokeStyle = C.amber; g.setLineDash([4, 4]); g.beginPath(); g.moveTo(X(q.x), 0); g.lineTo(X(q.x), ph); g.stroke(); g.setLineDash([]); g.fillStyle = C.amber; g.textAlign = "left"; g.fillText(q.t, X(q.x) + 5, 9); }
    for (const s of S) { g.strokeStyle = s.color; g.lineWidth = 1.8; g.beginPath(); s.data.forEach(([p, v], i) => { const yy = Y(v, s.axis); if (!i) g.moveTo(X(p), yy); else { if (step) g.lineTo(X(p), Y(s.data[i - 1][1], s.axis)); g.lineTo(X(p), yy); } }); g.stroke(); g.lineWidth = 1; }
    if (m != null) {
      const v = a + ((m - pl) / pw) * (b - a); if (v >= a && v <= b) {
        g.strokeStyle = rgba(C.text, 0.4); g.beginPath(); g.moveTo(m, 0); g.lineTo(m, ph); g.stroke();
        const T: [string, string][] = S.map((s) => { let i = s.data.findIndex((q) => q[0] > v); i = i < 0 ? s.data.length - 1 : Math.max(0, i - 1); const q = s.data[i]; g.fillStyle = s.color; g.beginPath(); g.arc(X(q[0]), Y(q[1], s.axis), 3, 0, 7); g.fill(); return [`${s.name}  ${y(q[1], series.indexOf(s))}`, s.color]; });
        const hd = x(v), tw = Math.max(g.measureText(hd).width, ...T.map((t) => g.measureText(t[0]).width)) + 16, tx = m + tw + 14 > w ? m - tw - 10 : m + 10; g.fillStyle = C.raise; g.fillRect(tx, 10, tw, 20 + T.length * 16); g.textAlign = "left"; g.fillStyle = C.mute; g.fillText(hd, tx + 8, 20); T.forEach((t, i) => { g.fillStyle = t[1]; g.fillText(t[0], tx + 8, 37 + i * 16); });
      }
    }
  }, [series, w, height, m, marks]);
  return <div ref={box} className="lines"><canvas ref={cv} style={{ width: "100%", height }} onPointerMove={(e) => setM(e.nativeEvent.offsetX)} onPointerLeave={() => setM(null)} role="img" aria-label={series.map((s) => s.name).join(", ")} />
    {legend && <div className="legend">{series.map((s) => <span key={s.name}><i style={{ background: s.color }} />{s.name}</span>)}</div>}</div>;
}

export function Spark({ rows, live, w = 220, h = 46 }: { rows: number[][]; live: number[] | null; w?: number; h?: number }) {
  const cv = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = cv.current!, k = devicePixelRatio || 1; c.width = w * k; c.height = h * k; const g = c.getContext("2d")!; g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h);
    const last = rows[rows.length - 1]; if (!last) return;
    let i = rows.length - 1; while (i > 0 && rows[i][0] - rows[i - 1][0] < 4 * 3600e6 && rows.length - i < 110) i--;
    const R = rows.slice(i), P = R.map((r) => r[4]); if (live && live[0] > last[0]) P.push(live[4]);
    const V = R.map((r) => r[6]), all = [...P, ...V.filter((x) => x != null)], lo = Math.min(...all), hi = Math.max(...all), n = Math.max(P.length - 1, 20), X = (j: number) => (j / n) * (w - 4) + 2, Y = (v: number) => 3 + (1 - (v - lo) / (hi - lo || 1)) * (h - 6);
    g.strokeStyle = C.vwap; g.lineWidth = 1.3; g.beginPath(); V.forEach((v, j) => v != null && (j ? g.lineTo(X(j), Y(v)) : g.moveTo(X(j), Y(v)))); g.stroke();
    g.strokeStyle = C.text; g.lineWidth = 1.4; g.beginPath(); P.forEach((v, j) => (j ? g.lineTo(X(j), Y(v)) : g.moveTo(X(j), Y(v)))); g.stroke();
  }, [rows, live, w, h]);
  return <canvas ref={cv} style={{ width: w, height: h }} aria-hidden />;
}
