import { useState } from "react";
import { Any, INSTS, set, use, useApi } from "../store";
import { Footprint, VolumeMap } from "../footprint";
import { cls, ny, num } from "../fmt";
import { Field, Panel, Seg } from "../ui";
/** Transactions du marché, la plus récente en haut. Ce ne sont ni des ordres ni des exécutions du bot. */
function Tape({ inst, mode }: { inst: string; mode: string }) {
  const s = use((x) => x.s!), [least, setLeast] = useState(1), [d] = useApi(`/tape?mode=${mode}&inst=${inst}&n=80&least=${least}`, [Math.floor(s.now / 1e6), s.run], s.playing ? 400 : 0);
  return <><h4>Transactions du marché</h4><Field label={`Taille minimale ${least}`}><input type="range" min={1} max={100} value={least} onChange={(e) => setLeast(+e.target.value)} /></Field><div className="tape" role="table" aria-label="Transactions du marché">{(d?.rows ?? []).map(([t, p, q, a]: number[], i: number) => <div role="row" key={`${t}-${i}`} className={cls(a > 0 ? "up" : a < 0 ? "dn" : "mut", q >= 50 && "big")}><time>{ny(t, true)}</time><b>{num(p, d.decimals)}</b><span>{q}</span><small>{a > 0 ? "achat" : a < 0 ? "vente" : "inconnu"}</small></div>)}{!d?.rows.length && <p className="mut">Aucune transaction reçue.</p>}</div></>;
}
export default function Flow() {
  const inst = use((s) => s.inst), mode = use((s) => s.mode), I = use((s) => s.s!.insts[inst]), playing = use((s) => s.s!.playing), [t, setT] = useState<"fp" | "map">("fp"), [h, setH] = useState<Any>(null), [k, setK] = useState({ gain: 1, min: 0, bubbles: true, abs: true });
  const [d] = useApi(I ? `/footprint?mode=${mode}&inst=${inst}&n=${t === "fp" ? 16 : 60}` : null, [I?.bars, use((s) => s.s!.run)], playing ? 500 : 0);
  return <Panel className="tall" pad={false} title={<><Seg label="Actif" v={inst} set={(v) => set({ inst: v })} items={INSTS.map((i) => [i, i])} /><Seg label="Vue" v={t} set={setT} items={[["fp", "Footprint"], ["map", "Carte des volumes"]]} /></>} right={d && <span className="mut">Rangée {num(d.row, d.decimals)} · ratio {num(d.ratio, 1)} · dominant {d.min_dom} · empilement {d.stack}</span>}>
    <div className="flow"><div className="fw">{t === "fp" ? <Footprint data={d} sel={setH} /> : <VolumeMap data={d} k={k} />}</div>
      <aside>{t === "fp" ? <><h4>Lecture</h4><p>À gauche, ventes agressives au bid. À droite, achats agressifs à l'ask. Le contour cyan marque le POC de la barre.</p><ul className="keys"><li><i className="k1" />Déséquilibre acheteur <em>buy imbalance</em></li><li><i className="k2" />Déséquilibre vendeur <em>sell imbalance</em></li><li>Trait épais : empilement <em>stacked imbalance</em></li><li>○ possible, ● confirmée : absorption</li><li>▽ sommet, △ creux : épuisement possible <em>exhaustion</em></li><li>Δ delta, Vol volume, ? agresseur inconnu</li></ul>
        <h4>Calcul exact</h4>{h ? <div className="calcb"><b>{num(h.row[0], d.decimals)}</b><p>Ventes {h.row[1]}, achats {h.row[2]}, inconnus {h.row[3]}</p><p>Achat diagonal : {h.below ? (h.below[1] ? `${h.row[2]} / ${h.below[1]} = ${num(h.row[2] / h.below[1])}` : "dénominateur nul, ignoré") : "bord de grille, ignoré"}</p><p>Vente diagonale : {h.above ? (h.above[2] ? `${h.row[1]} / ${h.above[2]} = ${num(h.row[1] / h.above[2])}` : "dénominateur nul, ignoré") : "bord de grille, ignoré"}</p></div> : <p className="mut">Survolez une rangée.</p>}</>
        : <><h4>Réglages</h4><Field label={`Intensité ${num(k.gain, 1)}`}><input type="range" min={0.3} max={4} step={0.1} value={k.gain} onChange={(e) => setK({ ...k, gain: +e.target.value })} /></Field><Field label={`Volume minimal ${k.min}`}><input type="range" min={0} max={200} value={k.min} onChange={(e) => setK({ ...k, min: +e.target.value })} /></Field><label className="chk"><input type="checkbox" checked={k.bubbles} onChange={(e) => setK({ ...k, bubbles: e.target.checked })} />Bulles de delta</label><label className="chk"><input type="checkbox" checked={k.abs} onChange={(e) => setK({ ...k, abs: e.target.checked })} />Cercles d'absorption</label>
          <p>La couleur montre le volume réellement échangé à chaque prix, minute par minute. Ce n'est pas la liquidité en attente : aucune profondeur de carnet n'est disponible gratuitement.</p></>}
        {I && <Tape inst={inst} mode={mode} />}
        <h4>Couverture</h4><p>{num(I?.coverage, 1)} % du volume de la dernière barre a un agresseur connu.</p></aside></div></Panel>;
}
