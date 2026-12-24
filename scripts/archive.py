"""Fabrique l'archive de livraison depuis le dernier commit : ni données locales, ni caches, ni outils de construction.

    python scripts/archive.py [dossier_de_sortie]
"""
import hashlib, subprocess, sys, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT) / "macroflow-v2.3.zip"
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        print("Attention : des modifications non enregistrées ne seront pas dans l'archive.")
    subprocess.run(["git", "archive", "--format=zip", "-9", "--prefix=macroflow/", "-o", str(out), "HEAD"], cwd=ROOT, check=True)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        n = z.namelist()
        assert not [x for x in n if any(k in x for k in ("node_modules/", "/var/", ".venv/", "__pycache__", ".env"))]
    print(f"{out}  {out.stat().st_size / 1e6:.1f} Mo, {sum(not x.endswith('/') for x in n)} fichiers\nSHA-256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
