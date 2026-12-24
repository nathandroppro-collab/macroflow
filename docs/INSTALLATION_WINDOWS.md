# Installer MACROFLOW sous Windows

Comptez environ 60 Mo de téléchargement, 300 Mo d'espace disque et 500 Mo de mémoire. Aucun droit administrateur, aucun compte, aucun coût.

## 1. Installer Python (une seule fois)

1. Ouvrez https://www.python.org/downloads/ et prenez l'installateur Windows **64 bits** de Python 3.12, 3.13 ou 3.14.
2. Lancez-le et cochez **Add python.exe to PATH**.

*PC avec processeur ARM (Snapdragon) :* prenez aussi la version **64-bit** (x64), pas la version ARM64. Une des dépendances n'existe pas encore pour Windows ARM64.

## 2. Décompresser l'archive

Clic droit sur `macroflow-v2.3.zip`, **Extraire tout**, puis choisissez un dossier à vous, par exemple `C:\Users\vous\macroflow`. Les espaces et les accents sont acceptés dans le chemin.

## 3. Démarrer

Double-cliquez sur **`MACROFLOW.cmd`**.

Au premier lancement, la fenêtre installe les dépendances dans le dossier `.venv` du projet (Internet nécessaire, une à trois minutes). Ensuite, tout fonctionne hors ligne et le navigateur s'ouvre sur http://127.0.0.1:8230.

Windows peut afficher un avertissement, car le fichier vient d'une archive téléchargée et n'est pas signé. Vous pouvez l'ouvrir et le lire dans le Bloc-notes avant de l'autoriser. Si vous préférez ne pas l'autoriser, utilisez les commandes manuelles ci-dessous.

## Commandes exactes

Ouvrez un terminal dans le dossier du projet : dans l'Explorateur, clic droit puis **Ouvrir dans le Terminal**.

| Action | Avec `MACROFLOW.cmd` | Avec les scripts PowerShell |
|---|---|---|
| Installer | `.\MACROFLOW.cmd` (au premier lancement) | `.\scripts\installer.ps1` |
| Démarrer | `.\MACROFLOW.cmd` | `.\scripts\demarrer.ps1` |
| Arrêter | `Ctrl+C` dans la fenêtre, ou `.\MACROFLOW.cmd --stop` | `.\scripts\arreter.ps1` |
| Réinitialiser la démo | `.\MACROFLOW.cmd --reset-demo` | `.\scripts\reinitialiser-demo.ps1` |
| Exécuter les tests | voir la solution manuelle | `.\scripts\tester.ps1` |
| Changer de port | `.\MACROFLOW.cmd --port 8300` | `.\scripts\demarrer.ps1 -Port 8300` |

On peut aussi arrêter depuis l'application : **Sources et latence**, panneau **Moteur**, bouton **Arrêter MACROFLOW**.

**Si PowerShell refuse les scripts**, ne changez aucun réglage de sécurité. `MACROFLOW.cmd` et les commandes manuelles font la même chose.

## Solution manuelle

Dans un terminal **PowerShell**, depuis le dossier du projet :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH = "$PWD\server"
.\.venv\Scripts\python.exe -m macroflow
```

Si `py` est introuvable, remplacez `py -3.12` par `python`. Dans l'invite de commandes classique, remplacez la troisième ligne par `set PYTHONPATH=%CD%\server`.

Pour les fois suivantes, seules les deux dernières lignes sont nécessaires.

**Tests :**

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -n auto
```

**Contrôle rapide**, MACROFLOW étant lancé : analyse des trois actifs, bot simulé, export, aucune adresse externe contactée.

```powershell
.\.venv\Scripts\python.exe scripts\controle.py
```

Les quatre tests dans un navigateur demandent en plus Node.js et Playwright, gratuits eux aussi. Sans eux, ils sont marqués « non exécutés » et les autres tournent normalement :

```powershell
cd tests\e2e
npm install playwright
npx playwright install chromium
```

## Sauvegarder, déplacer, désinstaller

- Vos imports, réglages, journaux et analyses sont dans le dossier `var`. Copiez-le, MACROFLOW arrêté, pour les sauvegarder.
- Pour déplacer le projet, déplacez le dossier, supprimez `.venv`, puis relancez `MACROFLOW.cmd`.
- Pour désinstaller, supprimez le dossier du projet. Rien n'est écrit ailleurs.

## Ce qui a été vérifié

| Élément | Vérification |
|---|---|
| `MACROFLOW.cmd` : installation, démarrage, `--stop` | exécuté depuis l'archive avec Python 3.12.10 pour Windows et les paquets Windows, sous **Wine 9.0** (couche de compatibilité Windows sur Linux), dans un dossier avec espace et accent |
| Suite Python sur cette version Windows | 95 tests réussis, 0 échec |
| Trois parcours dans un navigateur contre ce serveur Windows | 39 contrôles réussis |
| Scripts `.ps1` | exécutés avec **PowerShell 7.7 sous Linux** : installation, démarrage, second démarrage, arrêt, réinitialisation, tests |
| Un PC Windows 10 ou 11 réel, Windows PowerShell 5.1 | **non essayés** : aucun n'était disponible |

En cas de message inattendu, voyez [ERREURS.md](ERREURS.md).

## Linux et macOS

`./scripts/macroflow.sh` installe au premier lancement puis démarre. Mêmes options que ci-dessus. Vérifié sous Linux seulement.
