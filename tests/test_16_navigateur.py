"""Assertion 16 : bout en bout dans Chromium, avec le vrai serveur dans un processus séparé."""
import os, shutil, socket, subprocess, sys, time, urllib.request
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]


def browse(tmp_path, script, *args, minimum):
    node = shutil.which("node")
    if not node or subprocess.run([node, "-e", "require('playwright')"], capture_output=True, cwd=ROOT / "tests" / "e2e").returncode:
        pytest.skip("Node.js et Playwright absents : installez-les pour ce test (npm install playwright)")
    assert (ROOT / "web/dist/index.html").exists(), "construire l'interface : npm run build"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    env = {**os.environ, "MACROFLOW_VAR": str(tmp_path), "PYTHONPATH": str(ROOT / "server")}
    srv = subprocess.Popen([sys.executable, "-m", "macroflow", "--no-browser", "--port", str(port)], env=env)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/state", timeout=20); break
            except OSError:
                time.sleep(.1)
        out = os.environ.get("MACROFLOW_CAPTURES", "")
        r = subprocess.run([node, script, f"http://127.0.0.1:{port}", *args, *([out] if out else [])], cwd=ROOT / "tests" / "e2e", capture_output=True, text=True, encoding="utf-8", timeout=170, env={**os.environ, "LANG": os.environ.get("LANG") or "C.UTF-8"})      # sans langue définie, Chromium ne lit pas un chemin accentué
        print(r.stdout, r.stderr)
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.count("ok  ") >= minimum
    finally:
        srv.terminate(); srv.wait(10)


def test_16_parcours_navigateur(tmp_path):
    browse(tmp_path, "parcours.cjs", minimum=16)


def test_16_guide_navigateur(tmp_path):
    browse(tmp_path, "guide.cjs", minimum=13)


def test_16_imports_navigateur(tmp_path):
    browse(tmp_path, "imports.cjs", str(ROOT / "samples"), minimum=9)


def test_16_ecrans_completes(tmp_path):
    from test_90_relecture import fed_zip
    browse(tmp_path / "var", "ecrans.cjs", str(fed_zip(tmp_path / "FRB_H15.zip")), minimum=12)


def test_16_interactions_navigateur(tmp_path):
    browse(tmp_path, "interactions.cjs", minimum=14)
