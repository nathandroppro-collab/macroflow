"""Exécute les tests et écrit docs/RAPPORT_VALIDATION.md à partir des résultats obtenus, réussis ou non.

    python scripts/rapport.py                                  exécute tout, puis écrit le rapport
    python scripts/rapport.py --junit f.xml --etiquette "..."   ajoute une exécution faite ailleurs
"""
from __future__ import annotations
import argparse, ast, json, os, platform, subprocess, sys, tempfile, time
import xml.etree.ElementTree as ET
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
DOCS, HIST = ROOT / "docs", ROOT / "docs" / "executions.json"

ASSERTIONS = {
    1: "VWAP 101,60 et variance 0,44 ; remise à zéro et dénominateur nul", 2: "Delta +40, D 0,40, couverture 83,33 % ; blocage strict à 90 %", 3: "RVOL 1,50 ; le volume du lendemain ne change rien", 4: "ATR 29/14 ; gap", 5: "POC 102, VAL 101, VAH 103 ; règle d'égalité",
    6: "Empilement de trois diagonales ; disparition avec un dénominateur nul", 7: "8 ticks : 10, 4 et 8 USD, dans les deux sens", 8: "Risque unitaire 14,50 USD ; 2 contrats pour 40 USD, aucun pour 14 USD", 9: "Sorties 2/1/1 : 2,25 fois le risque ; aucun reliquat ni fraction", 10: "Miroir achat / vente ; barre inachevée ; stop suiveur sans recul",
    11: "Aucune fuite du futur ; frontières de barres, jours fériés, changement d'heure, échéance MGC", 12: "Doublon sans effet ; reprise après exécution partielle ; double arrêt d'urgence ; rejet d'un ordre invalide", 13: "Limite du groupe MES + MNQ ; perte journalière conservée après redémarrage", 14: "OHLCV seul : pas de Footprint, refus expliqué ; source retardée étiquetée", 15: "Même replay à toute vitesse ; journal et portefeuille au centime",
    16: "Parcours complet dans un navigateur, vues compactes, persistance, export", 17: "Transactions comptées une seule fois ; navigateur lent sans effet", 18: "Coupure, rattrapage, doublons ; protections actives, aucun ordre rétroactif", 19: "Démo complète sans clé ni compte ; rien n'est dit « en direct »", 20: "Annonce de 08:30 en semaine de décalage d'heure ; retard de deux minutes ; position MGC protégée",
    21: "Surprise +0,1 point figée ; prévision tardive et révision sans effet ; N/D sans consensus", 22: "Annonces simultanées, annulation, report, conférence prolongée", 23: "Réaction à 1 s : N/D sur données minute ; heure officielle et réception distinctes", 24: "Rapport de charge : p50, p95, p99, pertes, files, dérive d'horloge", 25: "Réseau coupé : scénarios, macro fictive, comparaison et export",
    26: "Quota, HTTP 429, conditions changées ; décodage BLS, Fed et Trésor", 27: "Audit des dépendances, des domaines et des coûts", 28: "« Analyser maintenant » : 3 actifs × 2 horizons, six fiches, aucun ordre, double clic", 29: "Scores 16 / 16 / 68 ; indécision ; symétrie ; total de 100", 30: "Classes hausse, baisse et range ; bornes incluses ; rapport initial figé",
    31: "Données manquantes : N/D ; aucun pourcentage sans modèle valable", 32: "Délai global de 20 s ; réponse tardive ignorée ; 30 lancements mesurés", 33: "Entraînement, calibration et test chronologiques ; refus d'un modèle moins bon", 34: "Effet des paramètres de chaque famille ; annonce prioritaire ; horizon hors séance", 35: "GEX désactivé par défaut ; ON puis OFF sans effet ; aucune lecture en mode OFF",
    36: "Chaîne absente, ancienne ou incomplète : motif propre à chaque actif", 37: "GEX brut 1 000 USD et net −200 USD ; N/D sans position nette ; put acheté positif", 38: "Gamma Flip : une, plusieurs ou aucune racine ; aucun rajeunissement des entrées", 39: "Sélection entre les deux modèles ; apport non démontré ; horizons indépendants", 40: "Désactivation pendant une analyse lente ; exports ; aucun effet sur les ordres"}


def docs_of():
    """nom du test -> (fichier, première phrase de sa description)."""
    out = {}
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        for n in ast.parse(f.read_text("utf-8")).body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                d = (ast.get_docstring(n) or "").strip().split("\n")[0]
                out[n.name] = (f.name, d or n.name[5:].replace("_", " ").strip().capitalize() + ".")
    return out


def read(junit):
    """nom -> [nombre, durée, statut, message]."""
    R: dict = {}
    for c in ET.parse(junit).getroot().iter("testcase"):
        n = c.get("name").split("[")[0]
        s = "échec" if c.find("failure") is not None or c.find("error") is not None else "non exécuté" if c.find("skipped") is not None else "réussi"
        x = next((c.find(k) for k in ("failure", "error", "skipped") if c.find(k) is not None), None)
        r = R.setdefault(n, [0, 0.0, "réussi", ""])
        r[0] += 1
        r[1] += float(c.get("time") or 0)
        if s != "réussi":
            r[2], r[3] = s, (x.get("message") or "")[:160]
    return R


def main():
    a = argparse.ArgumentParser(description="Rapport de validation")
    a.add_argument("--junit", help="résultats pytest déjà produits, au format JUnit")
    a.add_argument("--etiquette", default="", help="nom de la machine ou du système, tel qu'il figurera au rapport")
    a.add_argument("--python", default="N/D", help="version de Python de cette exécution, avec --junit")
    o = a.parse_args()
    t = time.time()
    code = 0
    if o.junit:
        R = read(o.junit)
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            f = Path(d) / "r.xml"
            code = subprocess.run([sys.executable, "-m", "pytest", "-n", str(min(4, os.cpu_count() or 2)), f"--junitxml={f}"], cwd=ROOT).returncode
            R = read(f)
    sec = time.time() - t if not o.junit else sum(r[1] for r in R.values())
    n = lambda s: sum(r[0] for r in R.values() if r[2] == s)
    label = o.etiquette or f"{platform.system()} {platform.release()}"
    E = json.loads(HIST.read_text("utf-8")) if HIST.exists() else []
    E = [e for e in E if e["ou"] != label] + [{"ou": label, "date": time.strftime("%d/%m/%Y %H:%M"), "python": platform.python_version() if not o.junit else o.python, "reussis": n("réussi"), "echecs": n("échec"), "non_executes": n("non exécuté"), "secondes": round(sec), "externe": bool(o.junit), "motifs": sorted({r[3] for r in R.values() if r[2] == "non exécuté"}), "tests": {k: v[2] for k, v in R.items()}}]
    HIST.write_text(json.dumps(E, ensure_ascii=False, indent=1) + "\n", "utf-8")
    runs = lambda: ["| Système | Date | Python | Réussis | Échecs | Non exécutés |", "|---|---|---|---|---|---|"] + [f"| {e['ou']} | {e['date']} | {e['python']} | {e['reussis']} | {e['echecs']} | {e['non_executes']} |" for e in E] + [""] + [f"Non exécutés, {e['ou']} : {m.rstrip('.')}." for e in E for m in e.get("motifs", [])]
    if o.junit:                                       # seule la liste des exécutions change ; le détail reste celui de la dernière exécution complète
        f = DOCS / "RAPPORT_VALIDATION.md"
        if f.exists():
            a_, b_ = f.read_text("utf-8").split("## Exécutions\n", 1)
            f.write_text(a_ + "## Exécutions\n\n" + "\n".join(runs()) + "\n## Les 40" + b_.split("## Les 40", 1)[1], "utf-8")
        return print(f"{label} : {n('réussi')} réussis, {n('échec')} échecs, {n('non exécuté')} non exécutés. Ajouté au rapport.")
    D = docs_of()
    num = lambda k: int(k[5:7]) if k[5:7].isdigit() and k[7:8] == "_" else None
    mark = {"réussi": "réussi", "échec": "**ÉCHEC**", "non exécuté": "non exécuté"}
    dur = lambda x: f"{x:.1f}".replace(".", ",")
    L = ["# Rapport de validation", "", "> Écrit par `python scripts/rapport.py` à partir d'une exécution réelle. Un échec ou un test non exécuté y figure tel quel.", "", f"MACROFLOW, {time.strftime('%d/%m/%Y %H:%M')}. {os.cpu_count()} cœurs, {platform.machine()}, {label}, Python {platform.python_version()}. Durée : {round(sec)} s.", "",
         f"**{n('réussi')} tests réussis, {n('échec')} en échec, {n('non exécuté')} non exécutés.**", "", "## Exécutions", ""]
    L += runs() + ["", "## Les 40 assertions obligatoires", "", "| N° | Ce qui est vérifié | Test | Durée s | Résultat |", "|---|---|---|---|---|"]
    ok40 = 0
    for i, txt in ASSERTIONS.items():
        T = [k for k in R if num(k) == i]
        s = "non exécuté" if not T else next((x for x in ("échec", "non exécuté") if any(R[k][2] == x for k in T)), "réussi")
        ok40 += s == "réussi"
        L.append(f"| {i:02d} | {txt} | {', '.join(f'`{D[k][0]}` {k}' for k in T) or '—'} | {dur(sum(R[k][1] for k in T))} | {mark[s]} |")
    L += ["", f"Assertions réussies : {ok40} sur 40.", "", "## Contrôles supplémentaires", "", "| Ce qui est vérifié | Test | Cas | Durée s | Résultat |", "|---|---|---|---|---|"]
    L += [f"| {D[k][1]} | `{D[k][0]}` {k} | {r[0]} | {dur(r[1])} | {mark[r[2]]} |" for k, r in sorted(R.items(), key=lambda x: (D[x[0]][0], x[0])) if num(k) is None]
    bad = [(k, r) for k, r in R.items() if r[2] != "réussi"]
    if bad:
        L += ["", "## Échecs et tests non exécutés", ""] + [f"- `{k}` : {r[2]}. {r[3]}" for k, r in bad]
    L += ["", "## Ce que ces tests ne prouvent pas", "", "- Aucune rentabilité : les données de la démo sont fabriquées et suivent des scénarios choisis.", "- Aucune qualité de prévision sur un marché réel : le mode probabilités a été vérifié sur des données artificielles isolées, et reste refusé dans l'application.", "- Aucune vitesse de marché réel : les latences mesurent ce poste, sur des événements locaux.", "- Les limites connues et les résultats négatifs sont conservés dans [LIMITES.md](LIMITES.md).", ""]
    (DOCS / "RAPPORT_VALIDATION.md").write_text("\n".join(L), "utf-8")
    print(f"{n('réussi')} réussis, {n('échec')} échecs, {n('non exécuté')} non exécutés ; assertions {ok40}/40. Rapport : docs/RAPPORT_VALIDATION.md")
    return code


if __name__ == "__main__":
    sys.exit(main())
