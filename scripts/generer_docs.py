"""Écrit la documentation factuelle depuis le code : paramètres, sources, licences, traçabilité des exigences, API avec exemples réels.

    python scripts/generer_docs.py
"""
from __future__ import annotations
import importlib.metadata as md, json, re, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
DOCS = ROOT / "docs"
HEAD = "> Page écrite par `python scripts/generer_docs.py` à partir du code. Ne la modifiez pas à la main.\n"
esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
fr = lambda v: "oui" if v is True else "non" if v is False else "aucun" if v == "" else f"{v:g}".replace(".", ",") if isinstance(v, (int, float)) else str(v)


def parametres():
    from macroflow.config import PARAMS, FAMILIES, STRUCT, EXIT_RULES, MODEL_FAMILIES
    from macroflow.instruments import ROOTS
    fam = dict(FAMILIES) if not isinstance(FAMILIES, dict) else FAMILIES
    L = ["# Dictionnaire des paramètres", "", HEAD,
         f"{len(PARAMS)} paramètres. Chacun se règle dans l'**Atelier de stratégie**, globalement ou par actif. Le profil de premier démarrage est dans `config/global.json`, `config/MES.json`, `config/MNQ.json` et `config/MGC.json`.", "",
         "**Quand un changement prend effet**", "",
         "- Un nouveau réglage s'applique au prochain cycle. Un trade ouvert garde les règles de sortie de la version qui l'a créé.",
         "- Un durcissement du risque s'applique tout de suite.",
         f"- Les réglages de structure recalculent les séances depuis les mêmes événements : {', '.join(f'`{k}`' for k in STRUCT)}.",
         f"- Figés dans chaque trade à l'ouverture : {', '.join(f'`{k}`' for k in EXIT_RULES)}.",
         f"- Un changement dans les familles {', '.join(fam[f].lower() for f in MODEL_FAMILIES)} invalide les modèles de probabilités déjà validés.", "",
         "Les valeurs initiales sont des hypothèses de recherche, ni optimales ni promesses de gain.", ""]
    for f, lab in fam.items():
        P = [p for p in PARAMS if p.family == f]
        if not P:
            continue
        L += [f"## {lab}", "", "| Paramètre | Libellé | " + " | ".join(ROOTS) + " | Bornes | Unité | Aide |", "|---|---|" + "---|" * len(ROOTS) + "---|---|---|"]
        for p in P:
            v = [fr(p.default[r]) for r in ROOTS] if isinstance(p.default, dict) else [fr(p.default)] * len(ROOTS)
            b = " / ".join(fr(c[0] if isinstance(c, (tuple, list)) else c) for c in p.choices) if p.choices else f"{fr(p.lo)} à {fr(p.hi)}" if p.lo is not None else "—"
            h = " ".join(x for x in (p.help, f"Formule : `{p.formula}`." if p.formula else "", f"Préchauffage : {p.warmup}." if p.warmup else "", "Commun aux trois actifs." if p.scope == "global" else "") if x)
            L.append(f"| `{p.key}` | {esc(p.label)} | " + " | ".join(v) + f" | {esc(b)} | {esc(p.unit) or '—'} | {esc(h)} |")
        L.append("")
    (DOCS / "PARAMETRES.md").write_text("\n".join(L), "utf-8")


def sources():
    from macroflow.macro_releases.sources import REGISTRY, UNAVAILABLE, LINKS, ALLOWED, NYFED_NOTICE
    from macroflow.economic_series.series import SERIES, TREASURY, FED, BEA, NYFED, ECB, CENSUS
    L = ["# Inventaire des sources gratuites", "", HEAD, "Aucune source ne demande de compte, de clé ou de moyen de paiement. Aucune n'est contactée sans votre action : bouton « Synchroniser les sources gratuites », « Tester » ou rafraîchissement automatique que vous activez.", "",
         f"Domaines autorisés dans le code, et aucun autre : {', '.join(f'`{d}`' for d in sorted(ALLOWED))}.", "", "## Sources interrogeables", ""]
    for r in REGISTRY:
        L += [f"### {r['name']}", "", *(["- **En option, éteinte par défaut** : à activer dans « Sources et latence »."] if r.get("optional") else []), f"- Adresse : `{r['url']}`", f"- Accès : {r['mode']}. Coût : {r['cost']} €", f"- Limites : {r['limit']}. Quota appliqué ici : {r['quota'][0]} requêtes par jour, {r['min_gap'] // 60} minutes au moins entre deux requêtes identiques", f"- Fréquence officielle : {r['frequency']}. Statut affiché : {r['kind']}",
              f"- Droits : {r['rights']}", f"- Vérification des conditions : {r['verified'] or 'NON RELUE directement'}. {r['check']}", f"- Conditions : {r['docs']}", ""]
    L += ["## Séries récupérées", "", "| Série | Libellé | Thème | Unité publiée | Rythme | Corrigée des variations saisonnières |", "|---|---|---|---|---|---|"]
    L += [f"| `{k}` | {v[0]} | {v[1]} | {v[2]} | {v[3]} | {'oui' if v[4] else 'non'} |" for k, v in SERIES.items()] + [f"| `{k}` | {v[0]} | {v[1]} | % | quotidien | sans objet |" for k, v in TREASURY.items()] + [f"| `{k}` | {v[0]} | Fed | % | quotidien | sans objet |" for k, v in NYFED.items()] + [f"| `{k}` | {v[0]} | activité | millions USD | mensuel | {'oui' if v[2] else 'non'} |" for k, v in CENSUS.items()] + [f"| `{k}` | {v} (option) | autres banques centrales | % | quotidien | sans objet |" for k, v in ECB.items()]
    L += ["", f"Mention demandée par la Fed de New York, affichée sous ses courbes : « {NYFED_NOTICE} »"]
    L += ["", "Un indice de niveau n'est jamais présenté comme un taux : les variations mensuelle et annuelle sont calculées à la demande et étiquetées. Grandeurs dérivées : écart 10 ans moins 2 ans en points de base, compensation d'inflation approchée (10 ans nominal moins 10 ans réel, à même date).", "",
          "## Séries sans accès automatique gratuit", "", "| Série | Solution prévue | Lien |", "|---|---|---|"] + [f"| {a} | {c} | {d or '—'} |" for a, _, c, d, _ in UNAVAILABLE]
    L += ["", "## Fichiers officiels lus par import", "", "La Réserve fédérale met ces fichiers XML zippés à disposition pour un téléchargement manuel, gratuitement et sans compte. MACROFLOW ne les télécharge pas lui-même : vous les récupérez avec votre navigateur (lien « XML » de chaque page), puis vous les importez dans **Conjoncture**. Leur outil « Data Download Program » ferme en 2027 et n'est pas utilisé.", "", "| Série du fichier | Libellé | Unité | Rythme | Page |", "|---|---|---|---|---|"] + [f"| `{k}` | {v[0]} | {v[2]} | {v[3]} | https://www.federalreserve.gov/releases/{v[5]}/ |" for k, v in FED.items()] + ["", "Le BEA publie ses comptes nationaux complets, gratuitement et sans compte, dans la rubrique « Flat Files » de ses données interactives : https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles. Son site interdit la collecte automatique de ces fichiers : téléchargez-les vous-même (données mensuelles pour le PCE, trimestrielles pour le PIB), puis importez-les. Ses tableaux interactifs exportés en CSV sont acceptés aussi.", "", "| Série du BEA | Libellé | Unité | Rythme |", "|---|---|---|---|"] + [f"| `{k}` | {v[0]} | {v[2]} | {v[3]} |" for k, v in BEA.items()]
    L += ["", "## Pages de consultation manuelle", ""] + [f"- {a} : {b}" for a, b in LINKS]
    L += ["", "## Données de marché", "", "Aucune interface officielle, durablement gratuite et autorisée de transactions CME ou COMEX en temps réel n'a été identifiée. Aucune n'est donc branchée. Les cotations différées du CME restent une page à consulter soi-même : MACROFLOW n'en extrait rien.", "",
          "Les trois actifs restent complets avec les données synthétiques, vos fichiers importés et le replay.", ""]
    (DOCS / "SOURCES.md").write_text("\n".join(L), "utf-8")


def tracabilite():
    """Une ligne par exigence du cahier des charges, reliée à ses preuves. Source : scripts/exigences.txt, contrôlée par tests/test_93_conformite.py."""
    import ast
    where = {n.name: f.name for f in sorted((ROOT / "tests").glob("test_*.py")) for n in ast.parse(f.read_text("utf-8")).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
    nav = {"parcours": "parcours complet", "guide": "guide en cinq minutes", "imports": "imports", "ecrans": "écrans complétés", "interactions": "interactions"}

    def proof(p):
        if re.fullmatch(r"\d+", p):
            return f"[n° {int(p):02d}](../tests/{next(f for t, f in where.items() if t.startswith(f'test_{int(p):02d}_'))})"
        if p.startswith("nav:"):
            return f"[navigateur, {nav[p[4:]]}](../tests/e2e/{p[4:]}.cjs)"
        if p.startswith("doc:"):
            return f"[{p[4:]}]({p[4:]})"
        if p.startswith("reel:"):
            return f"essai réel du {p[5:]}"
        return "[machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md)" if p == "ci" else f"[{p.replace('_', ' ')}](../tests/{where['test_' + p]})"
    ST = {"": "exécuté et vérifié", "~": "**dépend d'un accès externe**", "-": "**implémenté mais non exécuté**", "!": "**à faire**", "+": "**en plus du cahier**, exécuté et vérifié"}
    B, n = [], dict.fromkeys(ST, 0)
    for line in (ROOT / "scripts/exigences.txt").read_text("utf-8").splitlines():
        if line.startswith("## "):
            a, b = line[3:].split(" | "); B += ["", f"## {a} · {b}", "", "| Exigence | Où | Preuve | État |", "|---|---|---|---|"]
        elif "::" in line and not line.startswith("#"):
            a, b, c = (x.strip() for x in line.split("::")); k = a[0] if a[0] in "~-!+" else ""; n[k] += 1
            B.append(f"| {esc(a.lstrip('~-!+ '))} | {esc(b)} | {', '.join(proof(p) for p in c.split())} | {ST[k]} |")
    L = ["# Traçabilité des exigences", "", HEAD, "Chaque exigence du [cahier des charges](CAHIER_DES_CHARGES.md), l'endroit où la voir et ce qui la prouve. « n° 12 » désigne l'une des 40 assertions du chapitre 13. Les autres liens mènent au test qui vérifie la règle.", "",
         f"**{sum(n.values()) - n['+']} exigences** : {n['']} exécutées et vérifiées, {n['-']} implémentées mais non exécutées, {n['!']} à faire, {n['~']} dépendent d'un accès externe. S'y ajoutent {n['+']} fonctions hors cahier.", "",
         "« Exécuté et vérifié » veut dire que les tests cités passent dans la dernière exécution du [rapport de validation](RAPPORT_VALIDATION.md), sur données fictives sauf mention d'un essai réel. Cela ne dit rien d'un gain sur un marché réel : voir [LIMITES.md](LIMITES.md)."]
    (DOCS / "TRACABILITE.md").write_text("\n".join(L + B) + "\n", "utf-8")
    return n


def licences():
    def py(name):
        try:
            m = md.metadata(name)
        except md.PackageNotFoundError:
            return None
        lic = m.get("License-Expression") or next((c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License")), None) or (m.get("License") or "").split("\n")[0][:60] or "voir le projet"
        url = m.get("Home-page") or next((u.split(",", 1)[1].strip() for u in m.get_all("Project-URL") or [] if "," in u), "") or f"https://pypi.org/project/{name}/"
        return m["Version"], lic, url
    names = lambda f: [re.split(r"[=<>;\s]", x.strip())[0] for x in (ROOT / f).read_text("utf-8").splitlines() if x.strip() and not x.startswith(("#", "-r"))]
    L = ["# Licences des composants", "", HEAD, "Tous les composants sont libres et gratuits. Les textes complets des licences redistribuées avec l'interface sont dans `web/dist/licences-tiers.txt`.", "", "## Python, à l'exécution", "", "| Paquet | Version | Licence | Projet |", "|---|---|---|---|"]
    pin = {re.split(r"[=<>;\s]", x.strip())[0]: re.split(r"[=;\s]+", x.strip())[1] for f in ("requirements.txt", "requirements-dev.txt") for x in (ROOT / f).read_text("utf-8").splitlines() if "==" in x}
    old = (DOCS / "LICENCES.md").read_text("utf-8") if (DOCS / "LICENCES.md").exists() else ""
    row = lambda n: (f"| {n} | {x[0]} | {esc(x[1])} | {x[2]} |" if (x := py(n)) else next((l for l in old.splitlines() if l.startswith(f"| {n} |")), f"| {n} | {pin.get(n, '—')} | BSD-3-Clause | https://pypi.org/project/{n}/ |"))
    L += [row(n) for n in names("requirements.txt")] + ["", "## Python, pour les tests seulement", "", "| Paquet | Version | Licence | Projet |", "|---|---|---|---|"] + [row(n) for n in names("requirements-dev.txt")]
    P = json.loads((ROOT / "web/package-lock.json").read_text("utf-8"))["packages"]
    J = sorted((k.split("node_modules/")[-1], v["version"], v.get("license", "voir le projet"), bool(v.get("dev"))) for k, v in P.items() if k)
    L += ["", "## Interface, distribuée dans `web/dist`", "", "| Paquet | Version | Licence |", "|---|---|---|"] + [f"| {n} | {v} | {l} |" for n, v, l, d in J if not d]
    dev = [x for x in J if x[3]]
    L += ["", f"## Outils de construction de l'interface ({len(dev)} paquets, non distribués)", "", "Nécessaires seulement pour reconstruire l'interface avec Node.js. Répartition par licence :", ""]
    by: dict = {}
    for n, v, l, _ in dev:
        by.setdefault(l, []).append(n)
    L += [f"- {l} : {len(n)} paquet{'s, dont ' if len(n) > 1 else ', '}{', '.join(n[:4])}" for l, n in sorted(by.items(), key=lambda x: -len(x[1]))]
    L += ["", "## Polices", "", "IBM Plex Sans, IBM Plex Sans Condensed et IBM Plex Mono, © IBM Corp., licence SIL Open Font License 1.1. Fichiers servis localement, sans CDN.", "", "## Données d'exemple", "", "Toutes les données de `samples/` et de la démo sont fictives, produites par MACROFLOW. Les exemples de décodage de `tests/exemples/` reproduisent la forme des fichiers publics avec des valeurs inventées.", ""]
    (DOCS / "LICENCES.md").write_text("\n".join(L), "utf-8")
    nm, out = ROOT / "web/node_modules", ["Licences des composants distribués avec l'interface de MACROFLOW", ""]
    if nm.exists():
        for n in ("react", "react-dom", "scheduler", "@fontsource/ibm-plex-sans", "@fontsource/ibm-plex-sans-condensed", "@fontsource/ibm-plex-mono"):
            out += ["=" * 90, f"{n} {json.loads((nm / n / 'package.json').read_text('utf-8'))['version']}", "=" * 90, (nm / n / "LICENSE").read_text("utf-8").strip(), ""]
        (ROOT / "web/public/licences-tiers.txt").write_text("\n".join(out), "utf-8")


def trim(x, d=0):
    """Exemple lisible : listes et textes raccourcis, structure intacte."""
    if isinstance(x, dict):
        k = list(x)
        lim = 14 if d < 2 else 8
        return {a: trim(x[a], d + 1) for a in k[:lim]} | ({"…": f"{len(k) - lim} autres champs"} if len(k) > lim else {})
    if isinstance(x, list):
        return [trim(a, d + 1) for a in x[:1 if d else 2]] + ([f"… {len(x) - (1 if d else 2)} autres"] if len(x) > (1 if d else 2) else [])
    if isinstance(x, float):
        return round(x, 4)
    return x[:110] + "…" if isinstance(x, str) and len(x) > 110 else x


def api():
    from fastapi.testclient import TestClient
    from macroflow.api.app import create_app
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, TestClient(create_app(Path(tmp))) as c:
        S = c.app.openapi()
        C = S["components"]["schemas"]

        def typ(s):
            if "$ref" in s:
                return s["$ref"].split("/")[-1]
            if "anyOf" in s:
                return " ou ".join(typ(x) for x in s["anyOf"])
            if "enum" in s:
                return " \\| ".join(f"`{x}`" for x in s["enum"])
            if "const" in s:
                return f"`{s['const']}`"
            if s.get("type") == "array":
                return f"liste de {typ(s.get('items', {}))}"
            return {"string": "texte", "integer": "entier", "number": "nombre", "boolean": "booléen", "object": "objet", "null": "nul"}.get(s.get("type"), "valeur libre") + "".join(f", {n} {s[k]:g}" for k, n in (("minimum", "min."), ("maximum", "max.")) if k in s)
        up = lambda f, **kw: c.post("/imports/validate", files={"file": (Path(f).name, (ROOT / f).read_bytes())}).json()
        # --- exemples réels, exécutés maintenant
        ex: list = []

        def go(meth, path, body=None, note="", keep=True):
            r = c.request(meth, path, json=body)
            try:
                j = r.json()
            except ValueError:
                j = r.text[:300]
            if keep:
                ex.append((meth, path, body, r.status_code, trim(j), note))
            return j
        c.get("/state")
        go("GET", "/health"); go("GET", "/state"); go("GET", "/instruments")
        a = go("POST", "/analyses", {"mode": "demo", "instruments": ["MES"], "horizons": [5, 30], "include_gex": False}, "Démarre une analyse. Sans `include_gex`, le GEX est exclu.")
        for _ in range(500):
            if c.get(f"/analyses/{a['id']}").json()["status"] != "en cours":
                break
            time.sleep(.02)
        go("GET", f"/analyses/{a['id']}", note="Lecture du résultat")
        go("POST", "/bot/start", {"mode": "demo"}, "Démarre la simulation. Aucun ordre réel n'existe dans MACROFLOW.")
        go("POST", "/replay", {"mode": "demo", "action": "step", "step": "signal"}, "Avance jusqu'au prochain signal")
        go("GET", "/orders"); go("GET", "/signals")
        u = up("samples/petit/transactions.csv")
        go("POST", "/imports", {"token": u["token"], "kind": "trades", "mapping": u.get("mapping") or {k: k for k in ("event_time_utc", "received_at_utc", "instrument_id", "price", "quantity", "aggressor_side", "trade_id", "sequence")}, "timezone": "UTC", "name": "petit jeu", "source": "Exemple MACROFLOW", "rights": True, "signed_by_source": True, "fictive": True}, "Après `POST /imports/validate`, qui renvoie `token` et l'association proposée des colonnes")
        go("POST", "/configs/validate", {"doc": {"name": "essai", "global": {"risk_trade_pct": 50}, "overrides": {}}}, "Erreur 422 : chaque réglage refusé est nommé avec sa borne")
        go("GET", "/macro/events/DEMO-IPC/reaction?anchor=official", note="Réaction des trois actifs, ici avant la publication")
        go("GET", "/feeds/status")
        go("GET", "/chart?inst=MES&tf=7", note="Erreur 400 : valeur non admise")
        go("GET", "/analyses/inconnue", note="Erreur 404")
        r = c.post("/bot/start", json={}, headers={"origin": "null"})
        ex.append(("POST", "/bot/start", {}, r.status_code, r.json(), "Page ouverte hors de MACROFLOW (origine `null`) : refusée"))
        L = ["# API locale", "", HEAD, "Le serveur n'écoute que sur `127.0.0.1`. Hôte et origine étrangers sont refusés (403). Un en-tête `X-Request-Id` répété renvoie la première réponse sans rejouer l'action. Heures en microsecondes UTC, montants en cents USD sauf mention contraire.", "",
             "## Erreurs", "", "| Code | Sens | Forme |", "|---|---|---|", "| 400 | valeur refusée, message en français | `{\"error\": \"…\"}` |", "| 403 | hôte ou origine non local | `{\"error\": \"…\"}` |", "| 404 | identifiant inconnu | `{\"error\": \"…\"}` |", "| 422 | champ manquant, de mauvais type ou inconnu ; réglages refusés | `{\"detail\": […]}` ou `{\"error\": \"…\", \"errors\": [{\"key\", \"message\"}]}` |", "", "## Points d'accès", ""]
        groups: dict = {}
        for p, ops in S["paths"].items():
            groups.setdefault(p.split("/")[1] or "/", []).append((p, ops))
        for g, items in groups.items():
            L += [f"### /{g}", ""]
            for p, ops in items:
                for m, o in ops.items():
                    d = (o.get("description") or "").strip().split("\n")[0]
                    L.append(f"**{m.upper()} {p}**" + (f" : {d}" if d else ""))
                    q = [f"`{x['name']}` ({typ(x['schema'])}{', obligatoire' if x.get('required') else ''})" for x in o.get("parameters", [])]
                    b = (o.get("requestBody") or {}).get("content", {}).get("application/json", {}).get("schema", {})
                    if q:
                        L.append("  \nParamètres : " + ", ".join(q))
                    if "$ref" in b:
                        L.append(f"  \nCorps : [{typ(b)}](#{typ(b).lower()})")
                    L.append("")
        L += ["## Flux WebSocket", "", "```json", json.dumps(c.get("/channels").json(), ensure_ascii=False, indent=2), "```", "", "`/stream` envoie un instantané, puis des différences numérotées (`seq`) sur quatre canaux. Le client peut envoyer `{\"type\":\"rate\",\"ms\":250}` pour changer le rythme, `{\"type\":\"resync\"}` pour recevoir un nouvel instantané et `{\"type\":\"ping\",\"c0\":…}` pour l'échange d'horloge.", "", "## Corps des requêtes", ""]
        used = sorted({typ((o.get("requestBody") or {}).get("content", {}).get("application/json", {}).get("schema", {})) for ops in S["paths"].values() for o in ops.values()} & set(C))
        for n in used:
            s = C[n]
            L += [f"### {n}", "", "| Champ | Type | Défaut |", "|---|---|---|"] + [f"| `{k}` | {typ(v)} | {'obligatoire' if k in s.get('required', []) else '`' + json.dumps(v.get('default'), ensure_ascii=False) + '`'} |" for k, v in s["properties"].items()] + ["", "Un champ inconnu est refusé.", ""]
        L += ["## Exemples réels", "", "Appels exécutés pendant l'écriture de cette page sur la démo fictive. Les longues réponses sont raccourcies.", ""]
        for m, p, b, code, j, note in ex:
            L += [f"### {m} {p}", ""] + ([note + ".", ""] if note else []) + (["Requête :", "", "```json", json.dumps(b, ensure_ascii=False, indent=1), "```", ""] if b is not None else []) + [f"Réponse {code} :", "", "```json", json.dumps(j, ensure_ascii=False, indent=1), "```", ""]
        (DOCS / "API.md").write_text("\n".join(L), "utf-8")


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    for f in (parametres, sources, licences, tracabilite, api):
        f()
        print(f"{f.__name__} : écrit")
