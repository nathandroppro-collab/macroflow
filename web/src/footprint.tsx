/** Footprint et carte des volumes exécutés. Ce sont des transactions, jamais des ordres en attente dans le carnet. */
import { useEffect, useRef, useState } from "react";
import { C, FONT, rgba } from "./theme";
import { Any } from "./store";
import { ny, num, sgn, big } from "./fmt";

function useCanvas(draw: (g: CanvasRenderingContext2D, w: number, h: number) => void, deps: Any[]) {
  const box = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), [sz, setSz] = useState([600, 300]);
  useEffect(() => { const r = new ResizeObserver(([e]) => setSz([e.contentRect.width, e.contentRect.height])); r.observe(box.current!); return () => r.disconnect(); }, []);
  useEffect(() => { const c = cv.current!, k = devicePixelRatio || 1, [w, h] = sz; c.width = w * k; c.height = h * k; c.style.width = `${w}px`; c.style.height = `${h}px`; const g = c.getContext("2d")!; g.setTransform(k, 0, 0, k, 0, 0); g.fillStyle = C.panel; g.fillRect(0, 0, w, h); draw(g, w, h); }, [sz, ...deps]);
  return { box, cv };
}

export function Footprint({ data, sel }: { data: Any; sel: (x: Any) => void }) {
  const geo = useRef<Any>(null), [panY, setPanY] = useState(0), drag = useRef<number | null>(null);
  const { box, cv } = useCanvas((g, w, h) => {
    const B = data?.bars?.filter((b: Any) => b.rows) ?? [];
    g.font = `13px ${FONT}`; g.fillStyle = C.mute;
    if (!B.length) { g.fillText("Footprint indisponible : il faut des transactions avec le sens de l'agresseur.", 16, 28); return; }
    const AX = 66, HD = 20, FT = 40, cw = Math.max(86, Math.min(150, (w - AX) / Math.min(B.length, Math.floor((w - AX) / 92)))), n = Math.floor((w - AX) / cw), S = B.slice(-n), step = data.row;
    const top = Math.max(...S.map((b: Any) => b.rows[0][0])), bot = Math.min(...S.map((b: Any) => b.rows[b.rows.length - 1][0]));
    const rh = Math.max(13, Math.min(22, (h - HD - FT) / ((top - bot) / step + 1))), base = HD + panY, Y = (p: number) => base + ((top - p) / step) * rh;
    const mx = Math.max(...S.flatMap((b: Any) => b.rows.map((r: Any) => r[1] + r[2])));
    g.textBaseline = "middle"; geo.current = { S, cw, rh, Y, top, step, base, AX, w };
    g.save(); g.beginPath(); g.rect(0, HD, w, h - HD - FT); g.clip();
    for (let p = top; p >= bot - 1e-9; p -= step) { const y = Y(p); if (y < 0 || y > h) continue; g.strokeStyle = C.grid; g.beginPath(); g.moveTo(0, Math.round(y) + 0.5); g.lineTo(w - AX, Math.round(y) + 0.5); g.stroke(); g.fillStyle = C.dim; g.font = `11px ${FONT}`; g.textAlign = "left"; g.fillText(num(p, data.decimals), w - AX + 6, y + rh / 2); }
    S.forEach((b: Any, i: number) => {
      const x = i * cw, m = x + cw / 2, up = b.c >= b.o;
      for (const [p, s, a, u, ib, is] of b.rows) {
        const y = Y(p), hw = cw / 2 - 5;
        g.fillStyle = rgba(C.dn, 0.1 + 0.42 * (s / mx)); g.fillRect(m - 1 - hw, y + 1, hw, rh - 1); g.fillStyle = rgba(C.up, 0.1 + 0.42 * (a / mx)); g.fillRect(m + 2, y + 1, hw, rh - 1);
        if (p === b.poc) { g.strokeStyle = C.vwap; g.strokeRect(m - 0.5 - hw, y + 1.5, hw * 2 + 2, rh - 2); }
        if (is) { g.fillStyle = C.dn; g.fillRect(m - 1 - hw, y + 1, is === 2 ? 4 : 2, rh - 1); } if (ib) { g.fillStyle = C.up; g.fillRect(m + hw + (ib === 2 ? -2 : 0), y + 1, ib === 2 ? 4 : 2, rh - 1); }
        g.font = `${ib === 2 || is === 2 ? 600 : 400} ${Math.min(12, rh - 3)}px ${FONT}`; g.fillStyle = is ? "#FFB3AA" : C.text; g.textAlign = "right"; g.fillText(String(s), m - 6, y + rh / 2 + 0.5); g.textAlign = "left"; g.fillStyle = ib ? "#8FF0DC" : C.text; g.fillText(String(a), m + 7, y + rh / 2 + 0.5);
        if (u && rh > 15) { g.fillStyle = C.dim; g.font = `9px ${FONT}`; g.textAlign = "center"; }
      }
      if (b.ex?.[0] || b.ex?.[1]) { g.fillStyle = C.amber; g.font = `12px ${FONT}`; g.textAlign = "center"; if (b.ex[0]) g.fillText("▽", m, Y(b.rows[0][0]) - 7); if (b.ex[1]) g.fillText("△", m, Y(b.rows[b.rows.length - 1][0]) + rh + 8); }
      g.strokeStyle = up ? C.up : C.dn; g.lineWidth = 2; g.beginPath(); g.moveTo(m + 0.5, Y(b.h) + rh / 2 - ((b.h % step) / step) * 0); g.lineTo(m + 0.5, Y(b.l) + rh / 2); g.stroke(); g.lineWidth = 1;
    });
    g.restore();
    g.fillStyle = C.panel; g.fillRect(0, 0, w, HD); g.fillRect(0, h - FT, w, FT); g.strokeStyle = C.line; g.beginPath(); g.moveTo(0, h - FT + 0.5); g.lineTo(w, h - FT + 0.5); g.moveTo(w - AX + 0.5, 0); g.lineTo(w - AX + 0.5, h); g.stroke();
    S.forEach((b: Any, i: number) => { const m = i * cw + cw / 2; g.textAlign = "center"; g.font = `11px ${FONT}`; g.fillStyle = b.live ? C.amber : C.mute; g.fillText(`${ny(b.t)}${b.live ? " en cours" : ""}${b.abc ? " ● abs. conf." : b.ab ? " ○ abs. poss." : ""}${b.ex?.[0] ? " ▽" : ""}${b.ex?.[1] ? " △" : ""}`, m, HD / 2); g.fillStyle = b.delta >= 0 ? C.up : C.dn; g.font = `600 12px ${FONT}`; g.fillText(`Δ ${sgn(b.delta, 0)}`, m, h - FT + 12); g.fillStyle = C.mute; g.font = `11px ${FONT}`; g.fillText(`Vol ${big(b.v)}${b.unk ? ` · ? ${b.unk}` : ""}`, m, h - FT + 28); });
  }, [data, panY]);
  const pick = (e: React.PointerEvent) => {
    if (drag.current != null) { setPanY((p) => p + e.movementY); return; }
    const G = geo.current; if (!G) return; const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, b = G.S[Math.floor(x / G.cw)]; if (!b || x > G.w - G.AX) return sel(null);
    const p = G.top - Math.floor((y - G.base) / G.rh) * G.step, near = (q: number) => b.rows.find((k: Any) => Math.abs(k[0] - q) < 1e-6), row = near(p); sel(row ? { b, row, below: near(p - G.step), above: near(p + G.step) } : null);
  };
  return <div ref={box} className="fill grab" onPointerMove={pick} onPointerDown={(e) => { drag.current = e.clientY; e.currentTarget.setPointerCapture(e.pointerId); }} onPointerUp={() => (drag.current = null)} onPointerLeave={() => sel(null)} onDoubleClick={() => setPanY(0)}><canvas ref={cv} role="img" aria-label="Footprint par minute" /></div>;
}

/** Carte thermique du volume réellement échangé, bulles de delta et cercles d'absorption. */
export function VolumeMap({ data, k }: { data: Any; k: { gain: number; min: number; bubbles: boolean; abs: boolean } }) {
  const { box, cv } = useCanvas((g, w, h) => {
    const B = data?.bars?.filter((b: Any) => b.rows) ?? []; g.font = `13px ${FONT}`; g.fillStyle = C.mute; if (!B.length) { g.fillText("Carte indisponible sans transactions signées.", 16, 28); return; }
    const AX = 66, FT = 20, top = Math.max(...B.map((b: Any) => b.rows[0][0])) + data.row * 3, bot = Math.min(...B.map((b: Any) => b.rows[b.rows.length - 1][0])) - data.row * 3, cw = (w - AX) / B.length, Y = (p: number) => ((top - p) / (top - bot)) * (h - FT), rh = Y(0) - Y(data.row);
    const all = B.flatMap((b: Any) => b.rows.map((r: Any) => r[1] + r[2] + r[3])).sort((a: number, b: number) => a - b), hi = all[Math.floor(all.length * 0.985)] || 1;
    const col = (v: number) => { const x = Math.min(1, (v / hi) * k.gain); const st = [[11, 16, 23], [17, 48, 78], [24, 106, 150], [68, 200, 255], [255, 214, 120], [255, 255, 240]]; const f = x * (st.length - 1), i = Math.min(st.length - 2, Math.floor(f)), t = f - i; return `rgb(${st[i].map((c, j) => Math.round(c + (st[i + 1][j] - c) * t)).join(",")})`; };
    g.fillStyle = "#0B1017"; g.fillRect(0, 0, w - AX, h - FT);
    B.forEach((b: Any, i: number) => { for (const r of b.rows) { const v = r[1] + r[2] + r[3]; if (v < k.min) continue; g.fillStyle = col(v); g.fillRect(i * cw, Y(r[0] + data.row), cw + 0.6, rh + 0.6); } });
    g.strokeStyle = C.text; g.lineWidth = 1.6; g.beginPath(); B.forEach((b: Any, i: number) => (i ? g.lineTo((i + 0.5) * cw, Y(b.c)) : g.moveTo((i + 0.5) * cw, Y(b.c)))); g.stroke(); g.lineWidth = 1;
    const md = Math.max(1, ...B.map((b: Any) => Math.abs(b.delta)));
    B.forEach((b: Any, i: number) => {
      const x = (i + 0.5) * cw, s = Math.sqrt(Math.abs(b.delta) / md);
      if (k.bubbles && s > 0.35) { g.fillStyle = rgba(b.delta > 0 ? C.up : C.dn, 0.62); g.strokeStyle = C.bg; g.beginPath(); g.arc(x, Y(b.poc + data.row / 2), 3 + s * 13, 0, 7); g.fill(); g.stroke(); }
      if (k.abs && (b.ab || b.abc)) { g.strokeStyle = C.amber; g.lineWidth = 2; const y = (b.ab || b.abc) > 0 ? Y(b.l) : Y(b.h); g.beginPath(); g.arc(x, y, 11, 0, 7); g.stroke(); if (b.abc) { g.fillStyle = rgba(C.amber, 0.6); g.fill(); } g.lineWidth = 1; }
    });
    g.fillStyle = C.dim; g.font = `11px ${FONT}`; g.textBaseline = "middle"; const n = Math.max(3, Math.floor(h / 48)); for (let i = 0; i <= n; i++) { const p = bot + ((top - bot) * i) / n; g.textAlign = "left"; g.fillText(num(p, data.decimals), w - AX + 6, Math.min(h - FT - 8, Math.max(8, Y(p)))); }
    const e = Math.ceil(70 / cw); g.textAlign = "center"; B.forEach((b: Any, i: number) => i % e === 0 && g.fillText(ny(b.t), Math.max(18, (i + 0.5) * cw), h - FT / 2));
  }, [data, k]);
  return <div ref={box} className="fill"><canvas ref={cv} role="img" aria-label="Carte des volumes exécutés" /></div>;
}
