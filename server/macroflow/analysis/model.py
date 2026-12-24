"""Mode « Probabilités estimées » : régression logistique multinomiale locale, calibrée et vérifiée.

Entraînement hors du clic. Séparation chronologique 60/20/20, température ajustée sur la validation,
seuils de publication fixés avant le test final. Jamais de probabilités issues de données fictives.
"""
from __future__ import annotations
import hashlib, json
import numpy as np
from ..config import MODEL_FAMILIES, digest
from .scoring import SCEN, pct_tenths

FEATURES = ("V", "P", "C", "F", "act", "vol", "R1", "R2", "R3", "R4")
GEX_FEATURES = ("gex_ratio", "gex_flip_dist", "gex_call_dist", "gex_put_dist", "gex_dte0", "gex_x_dir")
CRITERIA = dict(min_sessions=60, min_obs=300, min_class=30, max_ece=.08, min_bin=30, bins=5)


def feature_vector(k: dict) -> list[float] | None:
    return None if k.get("missing") else [k["V"], k["P"], k["C"], k["F"], k["act"], k["vol"], *map(float, k["R_parts"])]


def softmax(Z):
    Z = Z - Z.max(1, keepdims=True)
    e = np.exp(Z)
    return e / e.sum(1, keepdims=True)


def fit_softmax(X, y, l2=1.0, K=3, it=60):
    """Newton régularisé (perte convexe). Renvoie les coefficients K x (d+1), constante en dernier."""
    n, d = X.shape
    A = np.c_[X, np.ones(n)]
    Y = np.eye(K)[y]
    W = np.zeros((K, d + 1))
    reg = np.r_[np.full(d, l2), 1e-6]
    f = lambda W: -np.log(np.clip(softmax(A @ W.T)[np.arange(n), y], 1e-300, 1)).sum() + .5 * (reg * W * W).sum()
    cur = f(W)
    for _ in range(it):
        P = softmax(A @ W.T)
        G = (P - Y).T @ A + reg * W
        H = np.zeros((K * (d + 1),) * 2)
        for a in range(K):
            for b in range(K):
                w = P[:, a] * ((a == b) - P[:, b])
                H[a * (d + 1):(a + 1) * (d + 1), b * (d + 1):(b + 1) * (d + 1)] = (A * w[:, None]).T @ A
        H[np.diag_indices_from(H)] += np.tile(reg, K) + 1e-8
        step = np.linalg.solve(H, G.ravel()).reshape(K, d + 1)
        s = 1.0
        while s > 1e-6 and (new := f(W - s * step)) > cur:
            s /= 2
        if s <= 1e-6:
            break
        W = W - s * step
        if cur - new < 1e-9 * max(1, abs(cur)):
            cur = new
            break
        cur = new
    return W


def log_loss(P, y):
    return float(-np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1)).mean())


def brier(P, y):
    """Moyenne par observation de la somme des trois erreurs quadratiques."""
    return float(((P - np.eye(P.shape[1])[y]) ** 2).sum(1).mean())


def fit_temperature(Z, y):
    f = lambda lt: log_loss(softmax(Z / np.exp(lt)), y)
    a, b, g = -3.0, 3.0, (5 ** .5 - 1) / 2
    c, d = b - g * (b - a), a + g * (b - a)
    for _ in range(60):
        if f(c) < f(d):
            b, d = d, c; c = b - g * (b - a)
        else:
            a, c = c, d; d = a + g * (b - a)
    return float(np.exp((a + b) / 2))


def reliability(P, y, days, bins=5, seed=7, B=300):
    """Par classe : tranches fixes, fréquence observée, effectif, intervalle par rééchantillonnage de journées."""
    r = np.random.default_rng(seed)
    ud, di = np.unique(days, return_inverse=True)
    draws = r.integers(0, len(ud), (B, len(ud))).astype(np.intp)
    cnt = np.stack([np.bincount(x, minlength=len(ud)) for x in draws])
    out = {}
    for c, name in enumerate(SCEN):
        b = np.minimum((P[:, c] * bins).astype(int), bins - 1)
        rows, ece = [], 0.0
        for i in range(bins):
            m = b == i
            n = int(m.sum())
            if not n:
                rows.append({"bin": i, "lo": i / bins, "hi": (i + 1) / bins, "n": 0}); continue
            hit = (y[m] == c)
            num = np.bincount(di[m], hit, len(ud)); den = np.bincount(di[m], minlength=len(ud))
            fr = (cnt @ num) / np.maximum(1e-9, cnt @ den)
            fr = fr[(cnt @ den) > 0]
            o, p = float(hit.mean()), float(P[m, c].mean())
            ece += n * abs(o - p)
            rows.append({"bin": i, "lo": i / bins, "hi": (i + 1) / bins, "n": n, "predicted": p, "observed": o, "ci": [float(np.quantile(fr, .025)), float(np.quantile(fr, .975))]})
        out[name] = {"bins": rows, "ece": ece / len(y)}
    return out


def day_scores(P, y, days):
    """{jour: [n, somme perte log, somme Brier]} pour comparer deux modèles journée par journée."""
    ll = -np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1))
    b = ((P - np.eye(P.shape[1])[y]) ** 2).sum(1)
    return {d: [int((days == d).sum()), float(ll[days == d].sum()), float(b[days == d].sum())] for d in np.unique(days).tolist()}


def gain_floor(new: dict, ref: dict, B=1000, seed=13):
    """Borne basse à 95 % du gain moyen (perte log, Brier) de `new` sur `ref`, par rééchantillonnage de journées."""
    ds = sorted(new.keys() & ref.keys())
    a, b = np.array([new[d] for d in ds]), np.array([ref[d] for d in ds])
    ix = np.random.default_rng(seed).integers(0, len(ds), (B, len(ds)))
    n = a[:, 0][ix].sum(1)
    return tuple(float(np.quantile((b[:, k][ix].sum(1) - a[:, k][ix].sum(1)) / n, .05)) for k in (1, 2))


def split_days(days):
    """Journées triées -> (développement, validation, test) 60/20/20, sans mélange."""
    u = sorted(set(days))
    a, b = int(len(u) * .6), int(len(u) * .8)
    return u[:a], u[a:b], u[b:]


def criteria_of(doc: dict) -> dict:
    """Critères de recherche de l'atelier, figés dans la fiche du modèle avant la lecture du test final."""
    return CRITERIA | {k: doc["global"].get("model_" + k, v) for k, v in CRITERIA.items()}


def validate(rows: list[dict], *, inst, horizon, doc, origin: dict, features=FEATURES, criteria=None, name="base") -> dict:
    """rows : {t, end, day, x, y}. origin : {fictive, aggressor, rights, dataset}. Renvoie la fiche du modèle."""
    criteria = criteria or criteria_of(doc)
    rows = sorted(rows, key=lambda r: r["t"])
    # Fenêtres non chevauchantes
    keep, last = [], -1
    for r in rows:
        if r["t"] >= last:
            keep.append(r); last = r["end"]
    rows = keep
    D = split_days([r["day"] for r in rows])
    start = {i: min((r["t"] for r in rows if r["day"] in set(D[i])), default=None) for i in (1, 2)}
    blk = [[r for r in rows if r["day"] in set(ds)] for ds in D]
    blk[0] = [r for r in blk[0] if start[1] is None or r["end"] <= start[1]]          # purge aux frontières
    blk[1] = [r for r in blk[1] if start[2] is None or r["end"] <= start[2]]
    mod = {"name": name, "inst": inst, "horizon": horizon, "features": list(features), "config": digest(doc, MODEL_FAMILIES), "origin": origin, "criteria": dict(criteria),
           "n": [len(b) for b in blk], "sessions": [len(d) for d in D], "eligible": False, "reasons": []}
    no = mod["reasons"].append
    if min(len(b) for b in blk) < 20 or len({r["y"] for r in blk[0]}) < 3:
        no("échantillon trop petit pour estimer un modèle à trois classes")
        return mod
    X = [np.array([r["x"] for r in b], float) for b in blk]
    y = [np.array([r["y"] for r in b]) for b in blk]
    mu, sd = X[0].mean(0), X[0].std(0)
    sd[sd < 1e-9] = 1
    Z = [(x - mu) / sd for x in X]                       # standardisation apprise sur le seul développement
    k = int(len(y[0]) * .75)
    best = min((1e-1, 1, 10, 100), key=lambda l: log_loss(softmax(np.c_[Z[0][k:], np.ones(len(y[0]) - k)] @ fit_softmax(Z[0][:k], y[0][:k], l).T), y[0][k:]))
    W = fit_softmax(Z[0], y[0], best)
    lg = [np.c_[z, np.ones(len(z))] @ W.T for z in Z]
    T = fit_temperature(lg[1], y[1])
    P = softmax(lg[2] / T)
    base = np.bincount(y[0], minlength=3) / len(y[0])
    B = np.tile(base, (len(y[2]), 1))
    rel = reliability(P, y[2], np.array([r["day"] for r in blk[2]]), criteria["bins"])
    cls = np.bincount(y[2], minlength=3)
    mod.update(coef=W.tolist(), mean=mu.tolist(), std=sd.tolist(), temperature=T, l2=best, baseline=base.tolist(), brier=brier(P, y[2]), brier_ref=brier(B, y[2]), logloss=log_loss(P, y[2]), logloss_ref=log_loss(B, y[2]),
               reliability=rel, classes=dict(zip(SCEN, cls.tolist())), test_start=D[2][0], test_end=D[2][-1], dev_end=D[0][-1], software={"numpy": np.__version__})
    dt = np.array([r["day"] for r in blk[2]])
    mod["day_scores"] = day_scores(P, y[2], dt)
    mod["gain_floor"] = gain_floor(mod["day_scores"], day_scores(B, y[2], dt))
    if origin.get("fictive"):
        no("données fictives : aucune probabilité de marché ne peut en être tirée")
    if origin.get("aggressor") != "signé":
        no("transactions non signées par la source")
    if not origin.get("rights"):
        no("droits d'utilisation des données non confirmés")
    if len(D[2]) < criteria["min_sessions"]:
        no(f"{len(D[2])} séances de test, {criteria['min_sessions']} exigées")
    if len(y[2]) < criteria["min_obs"]:
        no(f"{len(y[2])} observations de test, {criteria['min_obs']} exigées")
    if cls.min() < criteria["min_class"]:
        no(f"classe la moins fréquente : {cls.min()} cas, {criteria['min_class']} exigés")
    if mod["brier"] >= mod["brier_ref"]:
        no(f"Brier {mod['brier']:.4f} non meilleur que la référence {mod['brier_ref']:.4f}")
    if mod["logloss"] >= mod["logloss_ref"]:
        no(f"perte logarithmique {mod['logloss']:.4f} non meilleure que la référence {mod['logloss_ref']:.4f}")
    if not mod["reasons"] and min(mod["gain_floor"]) <= 0:
        no("gain sur la référence non distinguable du hasard (rééchantillonnage de journées, 95 %)")
    for s in SCEN:
        if rel[s]["ece"] > criteria["max_ece"]:
            no(f"calibration {s} : écart {rel[s]['ece']:.3f} au-dessus de {criteria['max_ece']}")
    mod["eligible"] = not mod["reasons"]
    mod["model_id"] = f"{name}-{inst}-{horizon}-" + hashlib.sha256(json.dumps([mod["coef"], mod["config"], T]).encode()).hexdigest()[:8]
    return mod


def raw_probs(mod, x):
    z = (np.array(x, float) - np.array(mod["mean"])) / np.array(mod["std"])
    return softmax((np.r_[z, 1.0] @ np.array(mod["coef"]).T)[None] / mod["temperature"])[0], z


def predict(mod: dict | None, x, *, doc, day, sessions_since: int, fictive: bool, aggressor: str, validity: int = 30) -> tuple[dict | None, str]:
    """Trois probabilités, ou None et le motif précis du refus."""
    if fictive:
        return None, "données fictives : probabilités indisponibles, scores techniques seulement"
    if mod is None:
        return None, "aucun modèle validé pour cet actif et cet horizon"
    if not mod["eligible"]:
        return None, "modèle non validé : " + " ; ".join(mod["reasons"][:3])
    if mod["config"] != digest(doc, MODEL_FAMILIES):
        return None, "paramètres modifiés depuis la validation : nouvelle validation nécessaire"
    if str(day) <= mod["test_end"]:
        return None, f"modèle validé jusqu'au {mod['test_end']} : inutilisable pour une date antérieure ou égale"
    if sessions_since > validity:
        return None, f"validité dépassée : {sessions_since} séances depuis la validation, {validity} au plus"
    if aggressor != "signé":
        return None, "qualité des données différente de celle de la validation"
    if x is None:
        return None, "entrées incomplètes"
    p, z = raw_probs(mod, x)
    if np.abs(z).max() > 6:
        return None, "dérive : entrée très éloignée des données d'apprentissage"
    i = int(p.argmax())
    b = mod["reliability"][SCEN[i]]["bins"][min(int(p[i] * mod["criteria"]["bins"]), mod["criteria"]["bins"] - 1)]
    if b["n"] < mod["criteria"]["min_bin"]:
        return None, f"tranche du scénario dominant : {b['n']} exemples, {mod['criteria']['min_bin']} exigés"
    return {"exact": dict(zip(SCEN, map(float, p))), "pct": dict(zip(SCEN, pct_tenths(p))), "dominant": SCEN[i], "bin": b, "model_id": mod["model_id"], "validated_to": mod["test_end"], "n_test": mod["n"][2], "baseline": dict(zip(SCEN, mod["baseline"]))}, ""


def realized_drift(mod: dict, done: list[tuple[dict, str]], minimum=30, factor=1.25) -> str:
    """Contrôle de dérive : Brier réalisé des prévisions arrivées à échéance contre celui du test. Chaîne vide si tout va bien."""
    if len(done) < minimum:
        return ""
    b = sum(sum((p[s] - (s == c)) ** 2 for s in SCEN) for p, c in done) / len(done)
    return f"dérive : Brier réalisé {b:.3f} sur {len(done)} prévisions, {mod['brier']:.3f} à la validation" if b > factor * mod["brier"] else ""


def compare(base: dict, enr: dict) -> tuple[bool, str]:
    """Règle de sélection fixée avant le test : chacun éligible, Brier et perte logarithmique strictement meilleurs."""
    if not base.get("eligible"):
        return False, "modèle à six indicateurs non validé"
    if not enr.get("eligible"):
        return False, "modèle enrichi non validé : " + " ; ".join(enr["reasons"][:2])
    if (base["inst"], base["horizon"]) != (enr["inst"], enr["horizon"]) or base["n"][2] != enr["n"][2] or base["test_start"] != enr["test_start"]:
        return False, "échantillons de comparaison différents"
    if enr["brier"] < base["brier"] and enr["logloss"] < base["logloss"] and min(gain_floor(enr["day_scores"], base["day_scores"])) > 0:
        return True, f"Brier {base['brier']:.4f} -> {enr['brier']:.4f}, perte {base['logloss']:.4f} -> {enr['logloss']:.4f} sur {enr['n'][2]} observations communes"
    return False, "Apport du GEX non démontré"
